"""Builders for the ways git's repository discovery fails, shared by the tests of every hook that must tell them apart.

The ownership-refusal, corrupt-`.git`-file, dangling-`.git`-file and deleted-cwd builders cause `git rev-parse --git-dir` to exit 128 without git's no-repository verdict, which `_lib_git_reports_no_repository` must not read as no repository.
The bare-repository and `.git`-directory-cwd builders leave `--git-dir` succeeding, so only the hooks' separate `--show-toplevel` call fails.
`arrange_git_missing` makes git exit 127.
The `build_*_head_git_directory` and `build_missing_objects_git_directory` builders make git word a corrupt `.git` directory like no repository, a known gap pinned in `test_lib_git_reports_no_repository.py`.
`build_empty_head_git_directory` is also used by a test where that directory sits inside another repository and the helper returns 1, which is not the gap.
"""
from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path

from helpers import build_path_without, init_git_repo_with_commit, isolated_git_config_env, write_prewarmed_stub

# Text the hooks' deny gives the agent so it asks the human instead of working around an ownership refusal.
STOP_AND_ASK_TEXT = "Stop and ask the human"
FORBIDDEN_WORKAROUND_TEXT = "Do not pass -c safe.directory"
# Text the hooks' deny gives the agent so it does not aim the command at another repository to get past the gate.
FORBIDDEN_RETARGETING_TEXT = "Do not retarget the command at another directory or work tree"
# The read-only command the hooks' deny names so the agent can see git's own error.
READ_ONLY_GIT_ERROR_COMMAND = "git rev-parse --show-toplevel"
# git's exit status for any fatal error, such as the ownership refusal, the corrupt `.git` file and a deleted cwd.
# A missing git exits 127 instead.
GIT_FATAL_STATUS = 128
# Exit statuses `deleted_cwd_shell_prefix` uses when it cannot enter or remove its directory.
# They match no status git or the helper returns.
PREFIX_CD_FAILED_STATUS = 97
PREFIX_RMDIR_FAILED_STATUS = 98
# Makes git read every repository as owned by someone else, so it refuses it as having "dubious ownership".
DUBIOUS_OWNERSHIP_ENV = {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}
# git rejects a `.git` file whose first line is not `gitdir: <path>`.
CORRUPT_GIT_FILE_CONTENT = "this is not a gitfile\n"
# A well-formed `.git` file whose target does not exist.
DANGLING_GIT_FILE_CONTENT = "gitdir: /nonexistent\n"
# A `HEAD` that git can parse as neither a symbolic ref nor an object id.
GARBAGE_HEAD_CONTENT = "garbage\n"
# A `GIT_DIR` value that names no repository.
MISSING_GIT_DIR = "/nonexistent"


def outside_any_repository_env(directory: Path) -> dict[str, str]:
    """Environment that stops git's upward search at `directory`, so an ancestor repository cannot be found.

    A directory in `GIT_CEILING_DIRECTORIES` is not searched, nor is anything above it.
    Naming the parent of `directory` therefore makes `directory` the last place git looks."""
    return {"GIT_CEILING_DIRECTORIES": str(directory.parent)}


def git_config_isolation_env(tmp_path: Path) -> dict[str, str]:
    """Keeps a developer's global `safe.directory` entry from letting a refused repository through."""
    return isolated_git_config_env(tmp_path / "git-config-home")


def arrange_ownership_refusal(tmp_path: Path, repository: Path) -> tuple[Path, dict[str, str]]:
    """The working directory and extra environment under which git refuses `repository` for its ownership."""
    return repository, {**git_config_isolation_env(tmp_path), **DUBIOUS_OWNERSHIP_ENV}


def arrange_corrupt_git_file(tmp_path: Path, repository: Path) -> tuple[Path, dict[str, str]]:
    """The working directory and extra environment of a directory whose `.git` file is garbage.

    `repository` is unused: the signature matches `arrange_ownership_refusal` so a parametrized test can swap them."""
    corrupt = build_corrupt_git_file_directory(tmp_path / "corrupt")
    return corrupt, {**git_config_isolation_env(tmp_path), **outside_any_repository_env(corrupt)}


def arrange_git_missing(tmp_path: Path, repository: Path) -> tuple[Path, dict[str, str]]:
    """The working directory and extra environment under which `git` is not on PATH, so any call to it exits 127."""
    path_farm = tmp_path / "path-without-git-farm"
    path_farm.mkdir()
    return repository, {**git_config_isolation_env(tmp_path), "PATH": build_path_without("git", path_farm)}


def build_bare_repository_directory(directory: Path) -> Path:
    """Create a bare repository at `directory`, and return it. git finds it from inside but has no work tree there."""
    subprocess.run(["git", "init", "-q", "--bare", str(directory)], check=True)
    return directory


def build_dot_git_directory_cwd(repository: Path) -> Path:
    """Create a repository at `repository`, and return its `.git` directory.

    git finds the repository from inside that directory but has no work tree there."""
    return init_git_repo_with_commit(repository) / ".git"


def deleted_cwd_shell_prefix(directory: Path) -> str:
    """Shell text that enters the existing `directory` and removes it, so the next command runs in a deleted cwd.

    A process spawned with a missing cwd fails to start, so only a shell that removes its own cwd reaches git with one.
    A failed `cd` or `rmdir` exits the shell with `PREFIX_CD_FAILED_STATUS` or `PREFIX_RMDIR_FAILED_STATUS`, so it cannot
    read as the helper's own status."""
    quoted = shlex.quote(str(directory))
    return f"cd {quoted} || exit {PREFIX_CD_FAILED_STATUS}; rmdir {quoted} || exit {PREFIX_RMDIR_FAILED_STATUS}; "


def write_deleted_cwd_launcher(tmp_path: Path, command: Path) -> Path:
    """Write an executable that enters a fresh directory under `tmp_path`, removes it, then execs `command`, and return it.

    `exec` passes stdin through, so the launcher stands in for the hook under `run_hook_reason`."""
    doomed = tmp_path / "doomed-cwd"
    doomed.mkdir()
    return write_prewarmed_stub(
        tmp_path / "deleted-cwd-launcher.sh",
        f"#!/bin/bash\n{deleted_cwd_shell_prefix(doomed)}exec {shlex.quote(str(command))}\n",
    )


def build_corrupt_git_file_directory(directory: Path) -> Path:
    """Create `directory` holding a `.git` file with garbage content, and return it."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".git").write_text(CORRUPT_GIT_FILE_CONTENT)
    return directory


def _build_git_directory_with_head_content(directory: Path, head_content: str) -> Path:
    subprocess.run(["git", "init", "-q", str(directory)], check=True)
    (directory / ".git" / "HEAD").write_text(head_content)
    return directory


def build_empty_head_git_directory(directory: Path) -> Path:
    """Create `directory` holding a `.git` directory whose `HEAD` file is empty, and return it."""
    return _build_git_directory_with_head_content(directory, "")


def build_garbage_head_git_directory(directory: Path) -> Path:
    """Create `directory` holding a `.git` directory whose `HEAD` file is neither a ref nor an object id, and return it."""
    return _build_git_directory_with_head_content(directory, GARBAGE_HEAD_CONTENT)


def build_missing_objects_git_directory(directory: Path) -> Path:
    """Create `directory` holding a `.git` directory with no `objects/` subdirectory, and return it."""
    subprocess.run(["git", "init", "-q", str(directory)], check=True)
    shutil.rmtree(directory / ".git" / "objects")
    return directory


def build_dangling_git_file_directory(directory: Path) -> Path:
    """Create `directory` holding a `.git` file that points at a missing path, and return it."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".git").write_text(DANGLING_GIT_FILE_CONTENT)
    return directory
