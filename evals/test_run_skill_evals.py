"""Tests for evals/run_skill_evals.py's git fixture builders.

Each builder runs real `git init`, `git add` and `git commit` inside a directory under `tmp_path`. No test launches `claude`.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import pytest
import run_skill_evals
from helpers import WORKTREE_OPTOUT_RELPATH


def _git_output(project: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=project, capture_output=True, text=True, check=check)


class TestFixtureProjectsOptOutOfWorktreeEnforcement:
    """Worktree enforcement is on by default, so a skill under test that writes in a fixture's main tree
    is denied unless the fixture carries the per-repo opt-out from its initial commit."""

    @pytest.mark.parametrize(
        "build_project",
        [run_skill_evals.build_temp_project, run_skill_evals.build_dispatch_project],
        ids=["temp_project", "dispatch_project"],
    )
    def test_the_opt_out_is_tracked_from_the_initial_commit_and_not_staged(
        self, build_project, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Both builders call tempfile.mkdtemp, and tempfile.gettempdir caches its first answer.
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        # The conftest fixture isolates git config but leaves git's default ignore file live, and a line there
        # listing the opt-out would leave it untracked.
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
        skills_dir = tmp_path / "skills"
        skills_dir.mkdir()

        project = build_project(skills_dir, tmp_path / "no-plugins")

        tracked = _git_output(project, "ls-files", "--error-unmatch", WORKTREE_OPTOUT_RELPATH, check=False)
        staged_names = _git_output(project, "diff", "--cached", "--name-only").stdout.splitlines()
        assert tracked.returncode == 0
        assert WORKTREE_OPTOUT_RELPATH not in staged_names
