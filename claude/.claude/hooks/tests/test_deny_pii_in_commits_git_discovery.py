"""Tests for how deny-pii-in-commits.sh treats a work-tree probe that exits 128 for a reason other than "no repository".

git exits 128 for a `safe.directory` refusal and a corrupt `.git` file as well as for a cwd outside any repository.
Skipping on every 128 would drop the always-on credential-value scan for the first two, so only git's own
"no repository here" text may skip; `test_commit_outside_work_tree_allowed` pins that benign case.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import bash_input, run_hook, run_hook_reason

from ._git_discovery_failures import (
    FORBIDDEN_RETARGETING_TEXT,
    FORBIDDEN_WORKAROUND_TEXT,
    READ_ONLY_GIT_ERROR_COMMAND,
    STOP_AND_ASK_TEXT,
    arrange_corrupt_git_file,
    arrange_ownership_refusal,
    git_config_isolation_env,
    write_deleted_cwd_launcher,
)
from .test_deny_pii_in_commits import DENY_PII_IN_COMMITS_HOOK


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(arrange_ownership_refusal, id="safe_directory_refusal"),
        pytest.param(arrange_corrupt_git_file, id="corrupt_git_file"),
    ],
)
def test_commit_denied_when_the_work_tree_probe_fails_for_a_reason_other_than_no_repository(
    isolated_home,
    tmp_path: Path,
    git_repo: Path,
    arrange: Callable[[Path, Path], tuple[Path, dict[str, str]]],
) -> None:
    """The staged content is clean, so only the probe's own deny can produce a reason."""
    cwd, extra_env = arrange(tmp_path, git_repo)

    reason = run_hook_reason(DENY_PII_IN_COMMITS_HOOK, bash_input("git commit -m wip"), cwd=cwd, extra_env=extra_env)

    assert reason is not None, "the hook skipped every scan for a repository git could not open"
    assert "rev-parse exit 128" in reason, reason
    assert STOP_AND_ASK_TEXT in reason, reason
    assert FORBIDDEN_WORKAROUND_TEXT in reason, reason
    assert FORBIDDEN_RETARGETING_TEXT in reason, reason
    assert READ_ONLY_GIT_ERROR_COMMAND in reason, reason


@pytest.mark.parametrize("ungated_command", [READ_ONLY_GIT_ERROR_COMMAND, "ls"])
def test_ungated_command_allowed_under_an_ownership_refusal(
    isolated_home, tmp_path: Path, git_repo: Path, ungated_command: str
) -> None:
    """The deny tells the agent to run the read-only git command, so that command must pass the refused repository.
    A command the hook does not scan passes there too."""
    cwd, extra_env = arrange_ownership_refusal(tmp_path, git_repo)

    decision = run_hook(DENY_PII_IN_COMMITS_HOOK, bash_input(ungated_command), cwd=cwd, extra_env=extra_env)

    assert decision == "allow"


def test_commit_denied_when_the_cwd_was_deleted(isolated_home, tmp_path: Path) -> None:
    """git cannot read a deleted cwd, so the probe exits 128 with no "no repository here" verdict and the hook denies."""
    launcher = write_deleted_cwd_launcher(tmp_path, DENY_PII_IN_COMMITS_HOOK)

    reason = run_hook_reason(
        launcher,
        bash_input("git commit -m wip"),
        cwd=tmp_path,
        extra_env=git_config_isolation_env(tmp_path),
    )

    assert reason is not None, "the hook skipped every scan from a deleted working directory"
    assert "rev-parse exit 128" in reason, reason
