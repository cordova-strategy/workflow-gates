"""Tests for how deny-private-project-refs.sh treats a git that cannot resolve the repository root,
and for the staged submodule pointer bump its whole-index read must still see.

The hook may stay silent only when git itself says there is no repository. Any other failure to resolve the
root denies, because the opt-in marker cannot be located and a silent exit would disarm the gate.
Fake placeholder WIDGET-123 is the invented tracker ID the sibling test module uses.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import (
    GITLINK_AFTER,
    GITLINK_BEFORE,
    REDACTION_OPTIN_MARKER_RELATIVE_PATH,
    bash_input,
    init_git_repo_with_commit,
    run_hook,
    run_hook_reason,
    set_gitlink,
    write_arming_marker,
)

from ._git_discovery_failures import (
    FORBIDDEN_RETARGETING_TEXT,
    FORBIDDEN_WORKAROUND_TEXT,
    GIT_FATAL_STATUS,
    READ_ONLY_GIT_ERROR_COMMAND,
    STOP_AND_ASK_TEXT,
    arrange_corrupt_git_file,
    arrange_git_missing,
    arrange_ownership_refusal,
    build_bare_repository_directory,
    build_dot_git_directory_cwd,
    git_config_isolation_env,
    outside_any_repository_env,
    write_deleted_cwd_launcher,
)
from .test_deny_private_project_refs import DENY_PRIVATE_PROJECT_REFS_HOOK

# A gated surface that needs no repository content, so the verdict depends only on resolving the root.
GH_ISSUE_CREATE_COMMAND = "gh issue create -R owner/repo --body 'clean'"
# A commit whose own `-c safe.directory` override would let git itself open the refused repository.
COMMIT_WITH_SAFE_DIRECTORY_OVERRIDE_TEMPLATE = "git -c safe.directory={git_repo} commit -m 'clean'"
# The remedy the deny gives for a cwd that is a bare repository, a `.git` directory or a deleted directory.
CD_INTO_WORK_TREE_TEXT = "run a cd into a work tree of this same repository as a command of its own"
# The shell's exit status for a command it cannot find.
COMMAND_NOT_FOUND_STATUS = 127

# Each cause as (arrangement, command template, git's status for the root lookup). The status appears in the deny reason.
_ROOT_LOOKUP_FAILURES = [
    pytest.param(arrange_ownership_refusal, GH_ISSUE_CREATE_COMMAND, GIT_FATAL_STATUS, id="safe_directory_refusal"),
    pytest.param(
        arrange_ownership_refusal,
        COMMIT_WITH_SAFE_DIRECTORY_OVERRIDE_TEMPLATE,
        GIT_FATAL_STATUS,
        id="safe_directory_override_in_command",
    ),
    pytest.param(arrange_corrupt_git_file, GH_ISSUE_CREATE_COMMAND, GIT_FATAL_STATUS, id="corrupt_git_file"),
    pytest.param(arrange_git_missing, GH_ISSUE_CREATE_COMMAND, COMMAND_NOT_FOUND_STATUS, id="git_missing"),
]


@pytest.mark.parametrize(("arrange", "command_template", "git_status"), _ROOT_LOOKUP_FAILURES)
def test_denied_when_the_repository_root_cannot_be_resolved(
    isolated_home,
    tmp_path: Path,
    git_repo: Path,
    arrange: Callable[[Path, Path], tuple[Path, dict[str, str]]],
    command_template: str,
    git_status: int,
) -> None:
    """Resolving the root failing for any cause but "no repository here" denies in every repo, armed or not.
    The deny tells the agent to stop and ask the human instead of working around git's refusal.
    A `git -c safe.directory=<repo>` override in the command does not help, because the hook's own root lookup
    carries no such override and still sees the refusal."""
    cwd, extra_env = arrange(tmp_path, git_repo)

    reason = run_hook_reason(
        DENY_PRIVATE_PROJECT_REFS_HOOK,
        bash_input(command_template.format(git_repo=git_repo)),
        cwd=cwd,
        extra_env=extra_env,
    )

    assert reason is not None, "the hook allowed a command whose repository root it could not resolve"
    assert f"--show-toplevel exit {git_status}" in reason, reason
    assert STOP_AND_ASK_TEXT in reason, reason
    assert FORBIDDEN_WORKAROUND_TEXT in reason, reason
    assert FORBIDDEN_RETARGETING_TEXT in reason, reason
    assert f"To see git's own error, run the read-only {READ_ONLY_GIT_ERROR_COMMAND}" in reason, reason


@pytest.mark.parametrize(
    "build_cwd",
    [
        pytest.param(build_bare_repository_directory, id="bare_repository"),
        pytest.param(build_dot_git_directory_cwd, id="dot_git_directory"),
    ],
)
def test_denied_when_the_cwd_has_no_work_tree(
    isolated_home, tmp_path: Path, build_cwd: Callable[[Path], Path]
) -> None:
    """git finds a repository from a bare repository or a `.git` directory but has no work tree there, so
    `--show-toplevel` fails and the gate denies with the cd remedy."""
    cwd = build_cwd(tmp_path / "no-work-tree")

    reason = run_hook_reason(
        DENY_PRIVATE_PROJECT_REFS_HOOK,
        bash_input(GH_ISSUE_CREATE_COMMAND),
        cwd=cwd,
        extra_env=git_config_isolation_env(tmp_path),
    )

    assert reason is not None, "the hook allowed a command from a directory with no work tree"
    assert f"--show-toplevel exit {GIT_FATAL_STATUS}" in reason, reason
    assert CD_INTO_WORK_TREE_TEXT in reason, reason


def test_denied_when_the_cwd_was_deleted(isolated_home, tmp_path: Path) -> None:
    """git cannot read a deleted cwd, so the root lookup fails with no "no repository here" verdict and the gate denies."""
    launcher = write_deleted_cwd_launcher(tmp_path, DENY_PRIVATE_PROJECT_REFS_HOOK)

    reason = run_hook_reason(
        launcher,
        bash_input(GH_ISSUE_CREATE_COMMAND),
        cwd=tmp_path,
        extra_env=git_config_isolation_env(tmp_path),
    )

    assert reason is not None, "the hook allowed a command from a deleted working directory"
    assert f"--show-toplevel exit {GIT_FATAL_STATUS}" in reason, reason
    assert CD_INTO_WORK_TREE_TEXT in reason, reason


def test_gh_issue_create_allowed_outside_any_repository(isolated_home, tmp_path: Path, non_repo_dir: Path) -> None:
    """git's own "no repository here" verdict leaves the gate nothing to scope, so the command passes.
    GIT_CEILING_DIRECTORIES keeps an ancestor repository from making the case pass for the wrong reason."""
    decision = run_hook(
        DENY_PRIVATE_PROJECT_REFS_HOOK,
        bash_input(GH_ISSUE_CREATE_COMMAND),
        cwd=non_repo_dir,
        extra_env={**git_config_isolation_env(tmp_path), **outside_any_repository_env(non_repo_dir)},
    )

    assert decision == "allow"


@pytest.mark.parametrize("ungated_command", [READ_ONLY_GIT_ERROR_COMMAND, "ls"])
def test_ungated_command_allowed_under_an_ownership_refusal(
    isolated_home, tmp_path: Path, git_repo: Path, ungated_command: str
) -> None:
    """The deny tells the agent to run the read-only git command, so that command must pass the refused repository.
    A command the gate does not scan passes there too."""
    cwd, extra_env = arrange_ownership_refusal(tmp_path, git_repo)

    decision = run_hook(DENY_PRIVATE_PROJECT_REFS_HOOK, bash_input(ungated_command), cwd=cwd, extra_env=extra_env)

    assert decision == "allow"


def _stage_submodule_pointer_bump_under_ignore_all(tmp_path: Path) -> Path:
    """Build a superproject whose only staged change is a submodule pointer bump that `.gitmodules` hides
    with `ignore = all`, and return it. The superproject carries the opt-in marker."""
    superproject = init_git_repo_with_commit(tmp_path / "superproject", branch="main")
    (superproject / ".gitmodules").write_text('[submodule "sub"]\n\tpath = sub\n\turl = ../sub\n\tignore = all\n')
    subprocess.run(["git", "add", ".gitmodules"], cwd=superproject, check=True)
    set_gitlink(superproject, "sub", GITLINK_BEFORE)
    subprocess.run(["git", "commit", "-q", "-m", "add submodule"], cwd=superproject, check=True)
    set_gitlink(superproject, "sub", GITLINK_AFTER)
    write_arming_marker(superproject, REDACTION_OPTIN_MARKER_RELATIVE_PATH)
    return superproject


def _staged_diff_quiet_status(repository: Path, *extra_args: str) -> int:
    return subprocess.run(
        ["git", "diff", "--cached", "--quiet", *extra_args], cwd=repository, check=False
    ).returncode


def test_commit_message_scanned_when_only_a_hidden_submodule_pointer_is_staged(
    isolated_home, tmp_path: Path
) -> None:
    """With `ignore = all` the staged pointer bump is invisible to a plain `git diff --cached`, so the
    whole-index read must pass `--ignore-submodules=none` to see the commit has content and scan its message."""
    superproject = _stage_submodule_pointer_bump_under_ignore_all(tmp_path)
    assert _staged_diff_quiet_status(superproject) == 0, "premise: a plain staged diff no longer hides the bump"
    assert _staged_diff_quiet_status(superproject, "--ignore-submodules=none") == 1, "premise: the bump is not staged"

    reason = run_hook_reason(
        DENY_PRIVATE_PROJECT_REFS_HOOK,
        bash_input("git commit -m 'Fix WIDGET-123 regression'"),
        cwd=superproject,
    )

    assert reason is not None, "the hook skipped the message scan of a commit that stages a submodule pointer"
    assert "WIDGET-123" in reason, reason
