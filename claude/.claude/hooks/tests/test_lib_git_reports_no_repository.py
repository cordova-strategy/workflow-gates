"""Unit tests for _lib.sh's _lib_git_reports_no_repository.

Most cases run against the real git, so a reworded "not a git repository" message turns the
outside-any-repository case red here instead of silently failing a hook open or closed.
Each real-git case also pins git's own raw exit status for the same setup, so a git that stops producing the
failure the case relies on cannot leave a case passing for the wrong reason.
The PATH stubs cover what real git cannot: a translated message, and the verdict text under a non-128 status.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import (
    assert_cap_engaged,
    init_git_repo_with_commit,
    write_prewarmed_stub,
)

from ._git_discovery_failures import (
    DUBIOUS_OWNERSHIP_ENV,
    GIT_FATAL_STATUS,
    MISSING_GIT_DIR,
    arrange_git_missing,
    build_bare_repository_directory,
    build_corrupt_git_file_directory,
    build_dangling_git_file_directory,
    build_dot_git_directory_cwd,
    build_empty_head_git_directory,
    build_garbage_head_git_directory,
    build_missing_objects_git_directory,
    deleted_cwd_shell_prefix,
    git_config_isolation_env,
    outside_any_repository_env,
)
from ._lib_sh_helpers import _run_lib_call

# The helper's own contract: 0 means "no repository here", 1 means anything else.
OUTSIDE_ANY_REPOSITORY = 0
NOT_OUTSIDE_ANY_REPOSITORY = 1
# A directory name carrying git's own verdict text, which git echoes into its other fatal messages.
VERDICT_TEXT_DIRECTORY_NAME = "not a git repository (or any parent)"
VERDICT_TEXT = "not a git repository (or any"
# The wording git uses when its upward search stops at a filesystem boundary, not at a ceiling.
MOUNT_POINT_WORDING = "mount point"
# Directories whose parent is usually a different filesystem.
MOUNT_BOUNDARY_CANDIDATES = [Path("/dev/shm"), Path("/proc"), Path("/sys")]
# What a `git` stub prints for the verdict, copied from git 2.43's C locale output for a directory outside any repository.
VERDICT_LINE = "fatal: not a git repository (or any of the parent directories): .git"
# What a `git` stub prints when the upward search stops at a filesystem boundary, copied from git 2.43's format strings.
MOUNT_POINT_VERDICT_LINES = [
    "fatal: not a git repository (or any parent up to mount point /dev/shm)",
    "Stopping at filesystem boundary (GIT_DISCOVERY_ACROSS_FILESYSTEM not set).",
]
# A directory name whose second line is the verdict, so git echoes it at a line start inside another refusal.
NEWLINE_VERDICT_DIRECTORY_NAME = f"x\nfatal: {VERDICT_TEXT} y"


def _discovery_env(tmp_path: Path, extra_env: dict[str, str] | None = None) -> dict[str, str]:
    """The parent environment with ambient git config isolated, plus `extra_env`."""
    env = dict(os.environ)
    env.update(git_config_isolation_env(tmp_path))
    env.update(extra_env or {})
    return env


def _raw_git_discovery(cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """The discovery call the helper wraps, run bare in `cwd` under the C locale so its text is untranslated."""
    return subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        cwd=cwd,
        env={**env, "LC_ALL": "C"},
        capture_output=True,
        text=True,
        check=False,
    )


def _git_discovery_status(cwd: Path, env: dict[str, str]) -> int:
    return _raw_git_discovery(cwd, env).returncode


def _helper_status(cwd: Path, env: dict[str, str]) -> int:
    """Exit status of the helper when sourced from _lib.sh and run in `cwd`."""
    return _run_lib_call(f"cd {shlex.quote(str(cwd))} && _lib_git_reports_no_repository", env=env).returncode


def _stub_git_on_path(tmp_path: Path, script_body: str) -> dict[str, str]:
    """A PATH, in front of the real one, whose `git` is a shell script running `script_body`."""
    stub_dir = tmp_path / "git-stub-bin"
    stub_dir.mkdir()
    write_prewarmed_stub(stub_dir / "git", f"#!/bin/sh\n{script_body}\n")
    return {"PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}"}


def test_returns_outside_when_no_repository_at_or_above_the_cwd(tmp_path: Path, non_repo_dir: Path) -> None:
    """git's own "not a git repository (or any ..." verdict is the one benign result."""
    env = _discovery_env(tmp_path, outside_any_repository_env(non_repo_dir))

    assert _git_discovery_status(non_repo_dir, env) == GIT_FATAL_STATUS
    assert _helper_status(non_repo_dir, env) == OUTSIDE_ANY_REPOSITORY


def test_returns_outside_when_git_stops_searching_at_a_mount_point(tmp_path: Path) -> None:
    """Without a ceiling, git words the verdict "(or any parent up to mount point ...)" at a filesystem boundary."""
    mount_boundary = next(
        (
            candidate
            for candidate in MOUNT_BOUNDARY_CANDIDATES
            if candidate.is_dir() and candidate.stat().st_dev != candidate.parent.stat().st_dev
        ),
        None,
    )
    if mount_boundary is None:
        pytest.skip("none of /dev/shm, /proc, /sys sits on a different filesystem from its parent")
    env = _discovery_env(tmp_path)
    for search_limiting_variable in ("GIT_CEILING_DIRECTORIES", "GIT_DISCOVERY_ACROSS_FILESYSTEM"):
        env.pop(search_limiting_variable, None)
    raw_discovery = _raw_git_discovery(mount_boundary, env)
    if MOUNT_POINT_WORDING not in raw_discovery.stderr:
        pytest.skip(f"git did not word its verdict with a mount point in {mount_boundary}: {raw_discovery.stderr!r}")

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert _helper_status(mount_boundary, env) == OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_the_cwd_is_in_a_repository(tmp_path: Path) -> None:
    repo = init_git_repo_with_commit(tmp_path / "repo")
    env = _discovery_env(tmp_path)

    assert _git_discovery_status(repo, env) == 0
    assert _helper_status(repo, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_git_refuses_a_repository_over_ownership(tmp_path: Path) -> None:
    """git's `safe.directory` refusal exits 128 like "no repository", so the exit status alone cannot decide."""
    repo = init_git_repo_with_commit(tmp_path / "repo")
    env = _discovery_env(tmp_path, DUBIOUS_OWNERSHIP_ENV)

    assert _git_discovery_status(repo, env) == GIT_FATAL_STATUS
    assert _helper_status(repo, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_the_ownership_refusal_path_contains_the_verdict_text(tmp_path: Path) -> None:
    """git echoes the repository path into its refusal, so a path holding the verdict text must not read as one."""
    repo = init_git_repo_with_commit(tmp_path / VERDICT_TEXT_DIRECTORY_NAME)
    env = _discovery_env(tmp_path, DUBIOUS_OWNERSHIP_ENV)
    raw_discovery = _raw_git_discovery(repo, env)

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert VERDICT_TEXT in raw_discovery.stderr, raw_discovery.stderr
    assert _helper_status(repo, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_the_git_file_is_corrupt(tmp_path: Path) -> None:
    corrupt = build_corrupt_git_file_directory(tmp_path / "corrupt")
    env = _discovery_env(tmp_path, outside_any_repository_env(corrupt))

    assert _git_discovery_status(corrupt, env) == GIT_FATAL_STATUS
    assert _helper_status(corrupt, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_the_refused_path_contains_the_whole_verdict_line(tmp_path: Path) -> None:
    """git echoes the path mid-line, so a path holding the full `fatal: ...` text must not match the line-start anchor."""
    repo = init_git_repo_with_commit(tmp_path / f"fatal: {VERDICT_TEXT_DIRECTORY_NAME}")
    env = _discovery_env(tmp_path, DUBIOUS_OWNERSHIP_ENV)
    raw_discovery = _raw_git_discovery(repo, env)
    stderr_lines = raw_discovery.stderr.splitlines()

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert any(f"fatal: {VERDICT_TEXT}" in line for line in stderr_lines), raw_discovery.stderr
    assert not any(line.startswith(f"fatal: {VERDICT_TEXT}") for line in stderr_lines), raw_discovery.stderr
    assert _helper_status(repo, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_the_corrupt_git_file_path_contains_the_verdict_text(tmp_path: Path) -> None:
    """git echoes the `.git` file path into its "invalid gitfile format" message."""
    corrupt = build_corrupt_git_file_directory(tmp_path / VERDICT_TEXT_DIRECTORY_NAME)
    env = _discovery_env(tmp_path, outside_any_repository_env(corrupt))
    raw_discovery = _raw_git_discovery(corrupt, env)

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert VERDICT_TEXT in raw_discovery.stderr, raw_discovery.stderr
    assert _helper_status(corrupt, env) == NOT_OUTSIDE_ANY_REPOSITORY


@pytest.mark.parametrize(
    "build_corrupt_git_directory",
    [build_empty_head_git_directory, build_garbage_head_git_directory, build_missing_objects_git_directory],
    ids=["empty-head", "garbage-head", "missing-objects"],
)
def test_known_gap_returns_outside_when_the_git_directory_is_corrupt(
    tmp_path: Path, build_corrupt_git_directory: Callable[[Path], Path]
) -> None:
    """Pins a known fail-open gap: git words a corrupt `.git` directory exactly like "no repository here".

    The helper cannot tell the two apart, so both hooks allow the command.
    A fix that tells them apart flips this to `NOT_OUTSIDE_ANY_REPOSITORY` on purpose.
    """
    corrupt = build_corrupt_git_directory(tmp_path / "corrupt")
    env = _discovery_env(tmp_path, outside_any_repository_env(corrupt))
    raw_discovery = _raw_git_discovery(corrupt, env)

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert raw_discovery.stderr.startswith(f"fatal: {VERDICT_TEXT}"), raw_discovery.stderr
    assert _helper_status(corrupt, env) == OUTSIDE_ANY_REPOSITORY


def test_known_gap_returns_outside_when_a_directory_name_forges_the_verdict_line(tmp_path: Path) -> None:
    """Pins a known fail-open gap: grep anchors at every line start, so a directory name holding a newline and then
    the verdict text reads as git's own verdict once git echoes the name into a refusal.

    A fix that accepts the verdict only from text git emitted flips this to `NOT_OUTSIDE_ANY_REPOSITORY` on purpose.
    """
    corrupt = build_corrupt_git_file_directory(tmp_path / NEWLINE_VERDICT_DIRECTORY_NAME)
    env = _discovery_env(tmp_path, outside_any_repository_env(corrupt))
    raw_discovery = _raw_git_discovery(corrupt, env)

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert not raw_discovery.stderr.startswith(f"fatal: {VERDICT_TEXT}"), raw_discovery.stderr
    assert any(line.startswith(f"fatal: {VERDICT_TEXT}") for line in raw_discovery.stderr.splitlines()), raw_discovery.stderr
    assert _helper_status(corrupt, env) == OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_a_rejected_git_directory_sits_inside_another_repository(tmp_path: Path) -> None:
    """git skips a `.git` directory it rejects and uses the repository above it, so "no repository here" needs none above."""
    ancestor = init_git_repo_with_commit(tmp_path / "ancestor")
    rejected = build_empty_head_git_directory(ancestor / "rejected")
    env = _discovery_env(tmp_path, {"GIT_CEILING_DIRECTORIES": str(tmp_path)})
    raw_discovery = _raw_git_discovery(rejected, env)

    assert raw_discovery.returncode == 0, raw_discovery.stderr
    assert (rejected / raw_discovery.stdout.strip()).resolve() == (ancestor / ".git").resolve()
    assert _helper_status(rejected, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_known_gap_returns_outside_when_the_git_directory_is_unreadable(tmp_path: Path) -> None:
    """Pins a known fail-open gap: git words an unreadable `.git` directory exactly like "no repository here".

    A fix that tells them apart flips this to `NOT_OUTSIDE_ANY_REPOSITORY` on purpose.
    """
    repo = init_git_repo_with_commit(tmp_path / "unreadable")
    env = _discovery_env(tmp_path, outside_any_repository_env(repo))
    git_directory = repo / ".git"
    git_directory.chmod(0o000)
    try:
        if os.access(git_directory, os.R_OK):
            pytest.skip("the `.git` directory is still readable after chmod 000, so git would not reject it")
        raw_discovery = _raw_git_discovery(repo, env)
        helper_status = _helper_status(repo, env)
    finally:
        git_directory.chmod(0o700)

    assert raw_discovery.returncode == GIT_FATAL_STATUS
    assert raw_discovery.stderr.startswith(f"fatal: {VERDICT_TEXT}"), raw_discovery.stderr
    assert helper_status == OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_the_git_file_points_at_a_missing_directory(tmp_path: Path) -> None:
    dangling = build_dangling_git_file_directory(tmp_path / "dangling")
    env = _discovery_env(tmp_path, outside_any_repository_env(dangling))

    assert _git_discovery_status(dangling, env) == GIT_FATAL_STATUS
    assert _helper_status(dangling, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_git_dir_names_no_repository(tmp_path: Path, non_repo_dir: Path) -> None:
    env = _discovery_env(tmp_path, {**outside_any_repository_env(non_repo_dir), "GIT_DIR": MISSING_GIT_DIR})

    assert _git_discovery_status(non_repo_dir, env) == GIT_FATAL_STATUS
    assert _helper_status(non_repo_dir, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_in_a_bare_repository(tmp_path: Path) -> None:
    bare_repo = build_bare_repository_directory(tmp_path / "bare.git")
    env = _discovery_env(tmp_path)

    assert _git_discovery_status(bare_repo, env) == 0
    assert _helper_status(bare_repo, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_inside_the_dot_git_directory(tmp_path: Path) -> None:
    dot_git_directory = build_dot_git_directory_cwd(tmp_path / "repo")
    env = _discovery_env(tmp_path)

    assert _git_discovery_status(dot_git_directory, env) == 0
    assert _helper_status(dot_git_directory, env) == NOT_OUTSIDE_ANY_REPOSITORY


def _git_discovery_in_deleted_cwd(doomed_directory: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """The raw discovery call from the existing `doomed_directory`, which the shell enters and then removes."""
    return subprocess.run(
        ["bash", "-c", f"{deleted_cwd_shell_prefix(doomed_directory)}git rev-parse --git-dir"],
        env={**env, "LC_ALL": "C"},
        capture_output=True,
        text=True,
        check=False,
    )


def test_returns_not_outside_when_the_cwd_was_deleted(tmp_path: Path) -> None:
    """git cannot read a deleted cwd and exits 128 with no "no repository" verdict, so the cwd's repository is unknown."""
    env = _discovery_env(tmp_path)
    raw_directory = tmp_path / "doomed-raw"
    helper_directory = tmp_path / "doomed-helper"
    raw_directory.mkdir()
    helper_directory.mkdir()

    assert _git_discovery_in_deleted_cwd(raw_directory, env).returncode == GIT_FATAL_STATUS
    helper_call = f"{deleted_cwd_shell_prefix(helper_directory)}_lib_git_reports_no_repository"
    assert _run_lib_call(helper_call, env=env).returncode == NOT_OUTSIDE_ANY_REPOSITORY


def test_returns_not_outside_when_git_is_missing_from_path(tmp_path: Path) -> None:
    """A missing git exits 127, not 128, and the gate cannot scope without git."""
    repo = init_git_repo_with_commit(tmp_path / "repo")
    cwd, extra_env = arrange_git_missing(tmp_path, repo)
    env = _discovery_env(tmp_path, extra_env)

    assert _helper_status(cwd, env) == NOT_OUTSIDE_ANY_REPOSITORY


def test_runs_git_under_the_c_locale(tmp_path: Path, non_repo_dir: Path) -> None:
    """A git whose verdict is translated unless `LC_ALL=C` reaches it would deny every cwd outside a repository."""
    stub_env = _stub_git_on_path(
        tmp_path,
        f'if [ "${{LC_ALL:-}}" = C ]; then echo "{VERDICT_LINE}" >&2; '
        'else echo "fatal: kein Git-Repository (oder irgendein Elternverzeichnis): .git" >&2; fi; exit 128',
    )
    env = _discovery_env(tmp_path, {**stub_env, "LC_ALL": "de_DE.UTF-8"})

    assert _helper_status(non_repo_dir, env) == OUTSIDE_ANY_REPOSITORY


def test_returns_outside_for_the_mount_point_wording_without_a_mount_boundary(tmp_path: Path, non_repo_dir: Path) -> None:
    """The real-git mount point case skips on a machine with no mount boundary, so a stub keeps the wording pinned."""
    mount_point_echoes = "; ".join(f'echo "{line}" >&2' for line in MOUNT_POINT_VERDICT_LINES)
    stub_env = _stub_git_on_path(tmp_path, f"{mount_point_echoes}; exit {GIT_FATAL_STATUS}")
    env = _discovery_env(tmp_path, stub_env)

    assert _helper_status(non_repo_dir, env) == OUTSIDE_ANY_REPOSITORY


@pytest.mark.parametrize("non_fatal_status", [1, 124])
def test_returns_not_outside_when_the_verdict_text_comes_with_a_status_other_than_128(
    tmp_path: Path, non_repo_dir: Path, non_fatal_status: int
) -> None:
    """128 is the verdict's status, so the text under another status (124 is a cap kill) is no verdict."""
    stub_env = _stub_git_on_path(tmp_path, f'echo "{VERDICT_LINE}" >&2; exit {non_fatal_status}')
    env = _discovery_env(tmp_path, stub_env)

    assert _helper_status(non_repo_dir, env) == NOT_OUTSIDE_ANY_REPOSITORY


@pytest.mark.timing
def test_returns_not_outside_when_the_discovery_call_hits_the_cap(
    tmp_path: Path, non_repo_dir: Path, git_timeout_shim
) -> None:
    """A cap kill exits 124, which is no verdict, so the helper must not read it as "no repository"."""
    shim_env = git_timeout_shim('[ "$1" = "rev-parse" ] && [ "$2" = "--git-dir" ]')
    env = _discovery_env(tmp_path, {**outside_any_repository_env(non_repo_dir), **shim_env})

    with assert_cap_engaged(tmp_path, production_cap=5):
        status = _helper_status(non_repo_dir, env)

    assert status == NOT_OUTSIDE_ANY_REPOSITORY
