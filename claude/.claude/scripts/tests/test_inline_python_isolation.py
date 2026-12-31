"""A shell script's inline Python does not import a module from the directory the script runs in."""
from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

from shadow_module import plant_shadow_module

from .conftest import _make_feature_branch, _make_repo_with_remote, _make_worktree, _shimmed_env

_SCRIPTS_DIR = Path(__file__).parent.parent
_BRANCH = "feat/shadowed"


def _gh_listing_env(tmp_path: Path, rows: list[dict]) -> dict[str, str]:
    """Env whose `gh` answers every call with `rows`."""
    return _shimmed_env(tmp_path, f"#!/bin/sh\nprintf '%s\\n' {shlex.quote(json.dumps(rows))}\n")


def _dry_run(script_name: str, repo: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(_SCRIPTS_DIR / script_name), "--dry-run"],
        cwd=repo, env=env, capture_output=True, text=True, check=False,
    )


def test_cleanup_merged_branches_does_not_import_the_repositorys_json_module(tmp_path: Path) -> None:
    local, _ = _make_repo_with_remote(tmp_path)
    _make_feature_branch(local, _BRANCH)
    tip = subprocess.run(
        ["git", "rev-parse", _BRANCH], cwd=local, capture_output=True, text=True, check=True,
    ).stdout.strip()
    import_record = plant_shadow_module(local, "json")
    env = _gh_listing_env(tmp_path, [
        {"number": 1, "headRefName": _BRANCH, "state": "MERGED", "mergedAt": "2026-05-01T00:00:00Z", "headRefOid": tip},
    ])

    result = _dry_run("cleanup-merged-branches.sh", local, env)

    assert not import_record.exists()
    assert result.returncode == 0, result.stderr
    assert "PR #1, merged 2026-05-01" in result.stdout


def test_cleanup_idle_open_pr_worktrees_does_not_import_the_repositorys_json_module(tmp_path: Path) -> None:
    local, _ = _make_repo_with_remote(tmp_path)
    _make_feature_branch(local, _BRANCH)
    _make_worktree(local, _BRANCH, tmp_path / "shadowed-tree")
    import_record = plant_shadow_module(local, "json")
    env = _gh_listing_env(tmp_path, [
        {"number": 1, "headRefName": _BRANCH, "isDraft": False, "updatedAt": "2020-01-01T00:00:00Z"},
    ])

    result = _dry_run("cleanup-idle-open-pr-worktrees.sh", local, env)

    assert not import_record.exists()
    assert result.returncode == 0, result.stderr
    assert "Summary: would-remove=1" in result.stdout


def test_stow_migration_regex_escape_does_not_import_the_working_directorys_re_module(tmp_path: Path) -> None:
    import_record = plant_shadow_module(tmp_path, "re")

    result = subprocess.run(
        ["bash", "-c", f'. "{_SCRIPTS_DIR / "_stow_migration_lib.sh"}"; _stow_migration_lib_regex_escape "$1"',
         "run_escape", "a.b"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )

    assert not import_record.exists()
    assert result.returncode == 0, result.stderr
    assert result.stdout == "a\\.b\n"
