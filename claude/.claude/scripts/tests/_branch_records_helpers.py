"""Shared scaffolding for every test that exercises the branch-records archive.

`run_lib` fails any call whose environment could resolve the engineer's real archive root.
`assert_lib_env_confined` states the rule.
"""
from __future__ import annotations

import calendar
import contextlib
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import HOOKS_DIR, SCRIPTS_DIR, ignore_agent_reviews, project_slug, real_binary_shim_env, write_prewarmed_stub

from ._git_worktree_helpers import (
    _INHERITED_GIT_VARIABLES,
    _clean_env,
    _commit,
    _git,
    _init_repo,
    _make_feature_branch,
    _make_worktree,
)

ARCHIVE_ROOT_RELATIVE_PATH = Path(".local") / "state" / "agent-branch-records"
SENTINEL_NAME = ".agent-branch-records-root"
ENABLING_LINE = "agent_branch_records = true"
STRICT_SHELL_OPTIONS = "set -euo pipefail"
STATUS_SHELL_OPTIONS = ("set -u", STRICT_SHELL_OPTIONS)
STATUS_SHELL_OPTION_IDS = ("set-u", "strict")
ARCHIVE_ARGUMENT_NAMES = ["worktree", "branch", "main_worktree", "trigger"]
STAMP_DATE_FORMAT = "%Y%m%dT%H%M%SZ"
# The first seeded mtime and its UTC stamp, shared by transcript beside copies and review-ledger copies.
# 23:30:00Z is the next local date in a zone ahead of UTC (08:30 the next day at UTC+9), so a test run under such a TZ can tell
# a UTC stamp from a local-time stamp.
TRANSCRIPT_MTIME_SECONDS = calendar.timegm((2024, 3, 1, 23, 30, 0))
TRANSCRIPT_STAMP = "20240301T233000Z"
# The notice that ends each cleanup script's transcripts line, spelled out here so a change to the lib's text fails the tests.
TRANSCRIPTS_SUFFIX = "(persists regardless of cleanupPeriodDays)"
STAGING_DIRECTORY_PREFIX = ".archiving."
SEEDED_SESSION_FILE = "session.jsonl"
SEEDED_SESSION_BYTES = b'{"turn":1}\n'
# Spelled out, not read from the writers: the review ledger's directory name, and a second ledger copy's stamp, which
# is the source file's UTC mtime.
LEDGER_DIRNAME = "review-narrative-ledger"
# The second seeded mtime and its UTC stamp, one hour after the first pair.
SECOND_MTIME = TRANSCRIPT_MTIME_SECONDS + 3600
SECOND_MTIME_STAMP = "20240302T003000Z"

LIB = SCRIPTS_DIR / "_branch-records-lib.sh"
HOOKS_LIB = HOOKS_DIR / "_lib.sh"
CALLER_UMASK = "0022"
_REPORT_DELIMITER = "@@CALL@@"
# Only has to exceed a call's normal latency under the parallel pass; no external document specifies it.
SUBPROCESS_TIMEOUT_SECONDS = 60
# A zombie in a container with no init never leaves the process table, so the wait for exit must end.
_PROCESS_EXIT_WAIT_SECONDS = 5
_PROCESS_EXIT_POLL_SECONDS = 0.01

# Each call runs with its stdout sent to a file, so the report can assert the call printed nothing.
_DRIVER = f"""
report_call() {{
  printf '%s\\n' '{_REPORT_DELIMITER}'
  printf 'rc=%s\\n' "$1"
  printf 'call_stdout_bytes=%s\\n' "$(wc -c <"$CALL_STDOUT_FILE" | tr -d ' ')"
  printf 'cwd=%s\\n' "$(pwd -P)"
  printf 'umask=%s\\n' "$(umask)"
  printf 'cdpath=%s\\n' "$CDPATH"
  printf 'state=%s\\n' "$BRANCH_RECORDS_STATE"
  printf 'reason=%s\\n' "$BRANCH_RECORDS_REASON"
  printf 'snapshot=%s\\n' "$BRANCH_RECORDS_SNAPSHOT"
  printf 'account_dir=%s\\n' "$BRANCH_RECORDS_ACCOUNT_DIR"
  printf 'transcripts=%s\\n' "$BRANCH_RECORDS_TRANSCRIPTS"
  printf 'config_dir=%s\\n' "$BRANCH_RECORDS_CONFIG_DIR"
}}
call_status() {{
  branch_records_status >"$CALL_STDOUT_FILE"
  report_call 0
}}
call_archive() {{
  local rc=0
  if branch_records_archive_worktree "$@" >"$CALL_STDOUT_FILE"; then rc=0; else rc=$?; fi
  report_call "$rc"
}}
call_archive_ledger() {{
  local rc=0
  if branch_records_archive_ledger_file "$@" >"$CALL_STDOUT_FILE"; then rc=0; else rc=$?; fi
  report_call "$rc"
}}
call_archive_ledger_in_ready_account() {{
  branch_records_status
  call_archive_ledger "$BRANCH_RECORDS_ACCOUNT_DIR" "$@"
}}
call_archive_transcripts() {{
  local rc=0
  BRANCH_RECORDS_REASON=''
  BRANCH_RECORDS_TRANSCRIPTS=''
  if _branch_records_archive_transcripts "$@" >"$CALL_STDOUT_FILE"; then rc=0; else rc=$?; fi
  report_call "$rc"
}}
"""

requires_non_root = pytest.mark.skipif(os.geteuid() == 0, reason="root ignores the read-only modes this case relies on")


def archive_root(env: dict[str, str]) -> Path:
    return Path(env["HOME"]) / ARCHIVE_ROOT_RELATIVE_PATH


def account_component(config_dir: Path) -> str:
    return str(config_dir.resolve()).replace("%", "%25").replace("/", "%2F")


def account_config_file(config_dir: Path) -> Path:
    return config_dir / "claude-config.toml"


def account_directory(env: dict[str, str]) -> Path:
    return archive_root(env) / account_component(Path(env["CLAUDE_CONFIG_DIR"]))


def ledger_copy_name(stem: str, stamp: str) -> str:
    return f"{stem}.{stamp}.jsonl"


def ledger_copy_path(env: dict[str, str], stem: str, stamp: str) -> Path:
    return account_directory(env) / LEDGER_DIRNAME / ledger_copy_name(stem, stamp)


def build_archive_env(
    tmp_path: Path,
    base_env: dict[str, str] | None = None,
    *,
    config_dir: Path | None = None,
    key_line: str | None = ENABLING_LINE,
    create_root: bool = True,
    create_sentinel: bool = True,
    root_symlink_target: Path | None = None,
    create_symlink_target: bool = True,
    root_ancestor_is_file: bool = False,
    home_name: str = "archive_home",
) -> dict[str, str]:
    """An environment whose HOME and CLAUDE_CONFIG_DIR sit under `tmp_path`.

    `root_symlink_target` holds the sentinel instead of the root.
    `create_symlink_target=False` leaves the root dangling, so no sentinel can exist.
    `root_ancestor_is_file=True` makes the top directory of the root's relative path a regular file.
    """
    home = tmp_path / home_name
    resolved_config_dir = config_dir if config_dir is not None else tmp_path / "archive_config"
    directories = [home, resolved_config_dir]
    if root_symlink_target is not None:
        directories.append(root_symlink_target)
    for directory in directories:
        assert tmp_path in directory.parents, f"{directory} is outside {tmp_path}"
    home.mkdir(exist_ok=True)
    resolved_config_dir.mkdir(parents=True, exist_ok=True)
    account_config_file(resolved_config_dir).write_text("" if key_line is None else key_line + "\n")

    env = dict(_clean_env() if base_env is None else base_env)
    env["HOME"] = str(home)
    env["CLAUDE_CONFIG_DIR"] = str(resolved_config_dir)
    root = archive_root(env)
    if root_ancestor_is_file:
        assert not create_root, "a root cannot exist beneath a regular file"
        (home / ARCHIVE_ROOT_RELATIVE_PATH.parts[0]).write_text("")
    if create_root:
        root_resolves = root_symlink_target is None or create_symlink_target
        if root_symlink_target is None:
            root.mkdir(parents=True, exist_ok=True)
        else:
            if create_symlink_target:
                root_symlink_target.mkdir(parents=True, exist_ok=True)
            root.parent.mkdir(parents=True, exist_ok=True)
            root.symlink_to(root_symlink_target)
        if create_sentinel and root_resolves:
            (root / SENTINEL_NAME).write_text("")
    return env


def isolate_test_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keeps a stray relative path and every setup git call inside the case's own `tmp_path`.

    The `_init_repo`, `_commit` and `_make_worktree` builders start git with the process
    environment, so an exported repository-selection variable would send them into the caller's repository.
    """
    monkeypatch.chdir(tmp_path)
    for variable in _INHERITED_GIT_VARIABLES:
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture()
def reason() -> dict[str, str]:
    return reason_variables()


@pytest.fixture(autouse=True)
def process_isolation(tmp_path, monkeypatch) -> None:
    isolate_test_process(tmp_path, monkeypatch)


@pytest.fixture(params=STATUS_SHELL_OPTIONS, ids=STATUS_SHELL_OPTION_IDS)
def status_shell_options(request) -> str:
    return request.param


@pytest.fixture()
def archive_worktree(tmp_path) -> ArchiveWorktree:
    return make_archive_worktree(tmp_path)


@dataclass(frozen=True)
class CallReport:
    rc: int
    state: str
    reason: str
    # None when the call produced no snapshot, so the report cannot be mistaken for a path (Path("") is the cwd).
    snapshot: Path | None
    account_dir: str
    # None when the call named no transcript destination, for the same reason as `snapshot`.
    transcripts: Path | None = None
    config_dir: str = ""


@dataclass(frozen=True)
class LibRun:
    calls: list[CallReport]
    stderr: str

    @property
    def only(self) -> CallReport:
        assert len(self.calls) == 1, f"expected one call report, got {len(self.calls)}"
        return self.calls[0]


@dataclass(frozen=True)
class ArchiveWorktree:
    main: Path
    worktree: Path
    branch: str


def _assert_variable_confined_to(base: Path, env: dict[str, str], variable: str, cwd: Path) -> None:
    value = env.get(variable)
    assert value, f"{variable} is unset in the environment handed to the subprocess"
    assert (cwd / value).resolve().is_relative_to(base.resolve()), f"{variable}={value} resolves outside {base}"


def assert_lib_env_confined(tmp_path: Path, env: dict[str, str], cwd: Path) -> None:
    """Fails unless `env`'s HOME and resolved config dir resolve under `tmp_path`, with a relative value taken from `cwd`.

    The lib falls back to `$HOME/.claude` when CLAUDE_CONFIG_DIR is unset or empty.
    That state is accepted when HOME is confined and `$HOME/.claude`, symlinks followed, resolves under `tmp_path`.
    """
    _assert_variable_confined_to(tmp_path, env, "HOME", cwd)
    if env.get("CLAUDE_CONFIG_DIR"):
        _assert_variable_confined_to(tmp_path, env, "CLAUDE_CONFIG_DIR", cwd)
    else:
        default_config_dir = Path(env["HOME"]) / ".claude"
        assert (cwd / default_config_dir).resolve().is_relative_to(tmp_path.resolve()), (
            f"the default config dir {default_config_dir} resolves outside {tmp_path}"
        )


# The cleanup-script cases inherit the real HOME.
# HOME is therefore held to `tmp_path` only for an account whose claude-config.toml names the key.
# That is the one state in which the scripts touch the archive root.
_script_env_base: Path | None = None


@pytest.fixture(autouse=True)
def pinned_script_env_base(tmp_path: Path) -> Iterator[None]:
    """Gives `assert_script_env_confined` the case's `tmp_path`, for a module whose `_run_script` calls it."""
    global _script_env_base
    _script_env_base = tmp_path
    yield
    _script_env_base = None


def assert_script_env_confined(env: dict[str, str], base: Path | None = None) -> None:
    """Fails unless a cleanup-script subprocess's account cannot reach the engineer's real archive.

    CLAUDE_CONFIG_DIR must resolve under the case's `tmp_path`. Without that, the script reads the real
    account's key. HOME must too when the account's claude-config.toml names `agent_branch_records`.
    """
    base = _script_env_base if base is None else base
    assert base is not None, "the module did not install the pinned_script_env_base fixture"
    _assert_variable_confined_to(base, env, "CLAUDE_CONFIG_DIR", base)
    config_file = account_config_file(Path(env["CLAUDE_CONFIG_DIR"]))
    if config_file.is_file() and "agent_branch_records" in config_file.read_text():
        _assert_variable_confined_to(base, env, "HOME", base)


def run_lib(
    tmp_path: Path, env: dict[str, str], body: str, shell_options: str = STRICT_SHELL_OPTIONS
) -> LibRun:
    caller_cwd = tmp_path / "caller_cwd"
    cdpath_dir = tmp_path / "cdpath_dir"
    caller_cwd.mkdir(exist_ok=True)
    cdpath_dir.mkdir(exist_ok=True)
    assert_lib_env_confined(tmp_path, env, caller_cwd)
    script = "\n".join([
        f"CDPATH={shlex.quote(str(cdpath_dir))}",
        f"umask {CALLER_UMASK}",
        f"cd {shlex.quote(str(caller_cwd))}",
        shell_options,
        f". {shlex.quote(str(HOOKS_LIB))}",
        f". {shlex.quote(str(LIB))}",
        _DRIVER,
        body,
    ])
    result = subprocess.run(
        ["bash", "-c", script],
        env={**env, "CALL_STDOUT_FILE": str(tmp_path / "call_stdout")},
        capture_output=True,
        text=True,
        check=False,
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
    )
    calls = []
    for block in result.stdout.split(_REPORT_DELIMITER + "\n")[1:]:
        fields = dict(line.split("=", 1) for line in block.splitlines())
        assert fields["call_stdout_bytes"] == "0", f"the call wrote to stdout: {result.stderr}"
        assert fields["cwd"] == str(caller_cwd.resolve()), "the call changed the caller's cwd"
        assert fields["umask"] == CALLER_UMASK, "the call changed the caller's umask"
        assert fields["cdpath"] == str(cdpath_dir), "the call changed the caller's CDPATH"
        calls.append(CallReport(
            rc=int(fields["rc"]),
            state=fields["state"],
            reason=fields["reason"],
            snapshot=Path(fields["snapshot"]) if fields["snapshot"] else None,
            account_dir=fields["account_dir"],
            transcripts=Path(fields["transcripts"]) if fields["transcripts"] else None,
            config_dir=fields["config_dir"],
        ))
    assert calls, f"no call reported (returncode {result.returncode}): {result.stderr}"
    return LibRun(calls=calls, stderr=result.stderr)


def run_status(tmp_path: Path, env: dict[str, str], shell_options: str = STRICT_SHELL_OPTIONS) -> CallReport:
    return run_lib(tmp_path, env, "call_status", shell_options).only


def run_archive(
    tmp_path: Path,
    env: dict[str, str],
    target: ArchiveWorktree,
    trigger: str = "test-trigger.sh",
    shell_options: str = STRICT_SHELL_OPTIONS,
) -> CallReport:
    return run_lib(tmp_path, env, f"call_archive {quoted_archive_arguments(target, trigger=trigger)}", shell_options).only


def run_archive_ledger(
    tmp_path: Path,
    env: dict[str, str],
    *arguments: str,
    shell_options: str = STRICT_SHELL_OPTIONS,
    in_ready_account: bool = False,
) -> CallReport:
    """Calls `branch_records_archive_ledger_file` with `arguments` as given, so an absent argument and an empty one stay distinct.

    `in_ready_account` first resolves `branch_records_status` and passes its account directory as ACCOUNT_DIR,
    so `arguments` then holds FILE alone.
    """
    function = "call_archive_ledger_in_ready_account" if in_ready_account else "call_archive_ledger"
    quoted_arguments = " ".join(shlex.quote(argument) for argument in arguments)
    report = run_lib(tmp_path, env, f"{function} {quoted_arguments}", shell_options).only
    if in_ready_account:
        assert report.state == "ready", f"expected a ready account, got {report.state}"
    return report


def checked_snapshot(tmp_path: Path, env: dict[str, str], report: CallReport) -> Path:
    """A case modifies a snapshot only through this check, because an unproduced snapshot is None and a
    path outside the root is a sign the lib wrote somewhere unintended.
    """
    assert report.rc == 0, f"setup archive refused: {report.reason}"
    assert report.snapshot is not None, "setup archive returned no snapshot"
    root = archive_root(env)
    assert tmp_path in root.parents, f"the archive root {root} is outside {tmp_path}"
    assert report.snapshot.is_relative_to(root), f"{report.snapshot} is outside the archive root {root}"
    return report.snapshot


def archive_successfully(tmp_path: Path, env: dict[str, str], target: ArchiveWorktree) -> Path:
    return checked_snapshot(tmp_path, env, run_archive(tmp_path, env, target))


@functools.cache
def reason_variables() -> dict[str, str]:
    script = (
        f". {shlex.quote(str(HOOKS_LIB))}\n. {shlex.quote(str(LIB))}\n"
        'for name in "${!_BRANCH_RECORDS_REASON_@}"; do printf \'%s\\0%s\\0\' "$name" "${!name}"; done'
    )
    output = subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, check=True, timeout=SUBPROCESS_TIMEOUT_SECONDS
    ).stdout
    parts = output.split("\0")[:-1]
    prefix = "_BRANCH_RECORDS_REASON_"
    return {name.removeprefix(prefix): value for name, value in zip(parts[0::2], parts[1::2], strict=True)}


def make_archive_worktree(
    tmp_path: Path, branch: str = "feat/archive-me", worktree_name: str = "archived_worktree"
) -> ArchiveWorktree:
    main = tmp_path / "main_checkout"
    if not main.exists():
        _init_repo(main)
        _commit(main, "init")
    _git(main, "branch", branch)
    worktree = tmp_path / worktree_name
    _make_worktree(main, branch, worktree)
    return ArchiveWorktree(main=main, worktree=worktree, branch=branch)


def write_tree(directory: Path, files: dict[str, str]) -> None:
    for relative_name, text in files.items():
        file_path = directory / relative_name
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(text)


def read_tree(directory: Path) -> tuple[dict[str, str], set[str]]:
    files, directories = {}, set()
    for path in directory.rglob("*"):
        relative_name = str(path.relative_to(directory))
        if path.is_dir():
            directories.add(relative_name)
        else:
            files[relative_name] = path.read_text()
    return files, directories


def archived_files(destination: Path) -> dict[str, bytes]:
    """A FIFO entry is skipped, because reading it would block."""
    return {
        str(path.relative_to(destination)): path.read_bytes() for path in sorted(destination.rglob("*")) if path.is_file()
    }


def read_manifest(snapshot: str | Path) -> dict:
    return json.loads((Path(snapshot) / "manifest.json").read_text())


def expected_ledger_key(repo_root: str, branch: str) -> str:
    return f"{hashlib.sha256(repo_root.encode()).hexdigest()}.{hashlib.sha256(branch.encode()).hexdigest()}"


def key_directory(env: dict[str, str], ledger_key: str) -> Path:
    return account_directory(env) / "branches" / ledger_key


def list_tree(root: Path) -> list[str]:
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


@contextlib.contextmanager
def mode_restored(path: Path, mode: int) -> Iterator[None]:
    original_mode = stat.S_IMODE(path.stat().st_mode)
    path.chmod(mode)
    try:
        yield
    finally:
        path.chmod(original_mode)


def read_only(directory: Path) -> contextlib.AbstractContextManager[None]:
    return mode_restored(directory, 0o500)


def shim_path_env(env: dict[str, str], shim_dir: Path) -> dict[str, str]:
    return {**env, "PATH": f"{shim_dir}{os.pathsep}{env['PATH']}"}


def write_shim(shim_dir: Path, tool: str, body: str) -> None:
    shim_dir.mkdir(exist_ok=True)
    write_prewarmed_stub(shim_dir / tool, f"#!/bin/bash\n{body}\n")


def env_with_shims(env: dict[str, str], shim_dir: Path, bodies: dict[str, str]) -> dict[str, str]:
    """Each body runs with `$REAL` bound to the binary the test process's own PATH resolves for that tool."""
    real_binary_shim_env(shim_dir, bodies)
    return shim_path_env(env, shim_dir)


def write_cp_shim(shim_dir: Path, body: str) -> None:
    write_shim(shim_dir, "cp", f'REAL_CP={shlex.quote(shutil.which("cp"))}\n{body}')


def archive_then_change_worktree(tmp_path: Path, env: dict[str, str], target: ArchiveWorktree) -> Path:
    source_dir = target.worktree / "agent-reviews"
    write_tree(source_dir, {"finding.md": "text\n"})
    first_snapshot = archive_successfully(tmp_path, env, target)
    write_tree(source_dir, {"second.md": "more text\n"})
    return first_snapshot


def quoted_archive_arguments(
    target: ArchiveWorktree, empty_argument: str | None = None, trigger: str = "test.sh"
) -> str:
    arguments = {
        "worktree": str(target.worktree),
        "branch": target.branch,
        "main_worktree": str(target.main),
        "trigger": trigger,
    }
    if empty_argument is not None:
        arguments[empty_argument] = ""
    return " ".join(shlex.quote(value) for value in arguments.values())


REVIEW_FILES = {"round1/finding.md": "text\n", ".hidden": "dot\n"}


def worktree_holding_reviews(local: Path, branch: str, wt_path: Path) -> None:
    """A branch pushed to origin and checked out at `wt_path`, whose ignored agent-reviews/ holds REVIEW_FILES."""
    ignore_agent_reviews(local)
    _make_feature_branch(local, branch)
    _make_worktree(local, branch, wt_path)
    write_tree(wt_path / "agent-reviews", REVIEW_FILES)


def porcelain_paths(main: Path, branch: str) -> tuple[str, str]:
    """The main worktree's path and `branch`'s worktree path, as `git worktree list --porcelain` prints them."""
    records = [record.splitlines() for record in _git(main, "worktree", "list", "--porcelain").split("\n\n") if record]
    main_path = records[0][0].removeprefix("worktree ")
    for record in records:
        if f"branch refs/heads/{branch}" in record:
            return main_path, record[0].removeprefix("worktree ")
    raise AssertionError(f"no worktree is checked out on {branch}")


def complete_snapshots(env: dict[str, str], ledger_key: str) -> list[Path]:
    directory = key_directory(env, ledger_key)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.iterdir() if (path / "manifest.json").is_file())


def make_fifo_in_agent_reviews(worktree: Path) -> None:
    """Leaves an entry in agent-reviews/ that is neither a regular file nor a directory, which the archive refuses."""
    reviews_dir = worktree / "agent-reviews"
    reviews_dir.mkdir(exist_ok=True)
    os.mkfifo(reviews_dir / "pipe")


def assert_cleanup_manifest(
    snapshot: Path, *, trigger: str, branch: str, tip_sha: str, main_worktree_path: str, worktree_path: str
) -> None:
    """The caller reads the paths and tip before the run, because the script removes the worktree and its branch."""
    manifest = read_manifest(snapshot)
    assert manifest["trigger"] == trigger
    assert manifest["branch"] == branch
    assert manifest["tip_sha"] == tip_sha
    assert manifest["worktree_path"] == worktree_path
    assert manifest["main_worktree_path"] == main_worktree_path
    assert manifest["agent_reviews"] == "copied"


# Spelled out, not read from setup-branch-records-archive.py, so a change to what the script emits still fails a test.
SETUP_SCRIPT = SCRIPTS_DIR / "setup-branch-records-archive.py"
SETUP_KEY_NAME = "agent_branch_records"
SETUP_ACCOUNT_LABEL, SETUP_ROOT_LABEL, SETUP_FOLDER_LABEL, SETUP_ARCHIVE_LABEL = "Account:", "Root:", "Folder:", "Archive:"
SETUP_ACCOUNT_PREFIX = f"{SETUP_ACCOUNT_LABEL} "
SETUP_ROOT_NONE_LINE = "Root: none"
SETUP_ROOT_READY_PREFIX = "Root: ready ("
SETUP_ROOT_CREATED_PREFIX = "Root: created ("
SETUP_ROOT_UNUSABLE_PREFIX = "Root: unusable ("
SETUP_FOLDER_REFUSED_PREFIX = "Folder: refused ("
SETUP_ARCHIVE_READY_PREFIX = "Archive: ready ("
SETUP_ARCHIVE_UNAVAILABLE_PREFIX = "Archive: unavailable ("
SETUP_STDOUT_PREFIXES = (
    SETUP_ACCOUNT_PREFIX,
    f"{SETUP_ROOT_LABEL} ",
    f"{SETUP_FOLDER_LABEL} ",
    SETUP_ARCHIVE_READY_PREFIX,
    SETUP_ARCHIVE_UNAVAILABLE_PREFIX,
)
SETUP_STDERR_PREFIX = "setup-branch-records-archive.py: "
SETUP_KEY_LINE_MARKER = "asked config-set.sh to turn this account's archive setting on"
SETUP_INTERRUPT_MARKER = "the run was interrupted"
SETUP_SCRATCH_PREFIX = ".agent-branch-records-setup."
SETUP_DOC_PATH = "docs/agent-branch-records.md"
SETUP_CONFIRM_DISK_MISMATCH_TEXT = "--confirm-disk does not match the disk the named folder is on"
SETUP_FOLDER_MISSING_REASON = "the named folder is not an existing directory the running user can list"
SETUP_HOME_UNUSABLE_REASON = "HOME is unset, relative or not a directory this user can reach"
SETUP_CONFIG_UNUSABLE_REASON = "the config directory is not a directory this user can reach"
SETUP_ARCHIVE_ROW_NEXT_STEP = "see that Archive: line's row"
SETUP_NEXT_RERUN_CHECK_JOIN = "; rerun --check. "
SETUP_NEXT_HAND_FIX = "an agent stops, and the engineer fixes it by hand (step 5)"
SETUP_DID_NOT_END_READY_REASON = "the run did not end at an Archive: ready line"
# The stderr line config-set.sh prints on every run that replaces the config file. Spelled out, not read from config-set.sh.
CONFIG_WRITE_NOTICE = "config-set.sh: wrote"
SETUP_FOLDER_LINE = re.compile(r"Folder: (?P<folder>.*) \(disk mounted at (?P<mount_point>.*)\)")
KEY_OFF_LINE = "agent_branch_records = false"


def setup_line_labels(lines: list[str]) -> list[str]:
    """Lets a case pin the line order."""
    return [line.split(" ")[0] for line in lines]


def parse_folder_line(line: str) -> tuple[str, str]:
    match = SETUP_FOLDER_LINE.fullmatch(line)
    assert match, line
    return match["folder"], match["mount_point"]


def key_exit_status(env: dict[str, str]) -> int:
    """config-get.sh's exit status for the archive key: 0 when it reads on, 1 when it reads off or is unreadable."""
    return subprocess.run(
        [str(SCRIPTS_DIR / "config-get.sh"), SETUP_KEY_NAME],
        env=env,
        capture_output=True,
        check=False,
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
    ).returncode


def make_empty_folder(tmp_path: Path, name: str = "volume") -> Path:
    """A mode-700 folder as the engineer creates it for `--folder`: empty, on the volume's own path."""
    folder = tmp_path / name
    folder.mkdir(parents=True, mode=0o700)
    return folder


def real_form_arguments(folder: Path, named: bool, mount_point_of: Callable[[Path], str]) -> list[str]:
    """The real form's options: the confirmed named folder, or the default folder.

    `mount_point_of` is called only for a named folder, because each layer previews the folder its own way.
    """
    if not named:
        return ["--default-folder"]
    return ["--folder", str(folder), "--confirm-disk", mount_point_of(folder)]


def snapshot_tree(root: Path) -> dict[str, tuple]:
    """Equal snapshots mean no entry was added, removed or changed in kind, mode, link target or content.

    An entry created and then removed, or rewritten with the same bytes, leaves the snapshots equal.
    An absent `root` gives an empty snapshot.
    """
    entries: dict[str, tuple] = {}
    if not os.path.lexists(root):
        return entries
    for path in [root, *sorted(root.rglob("*"))]:
        status = path.lstat()
        kind = stat.S_IFMT(status.st_mode)
        link_target = os.readlink(path) if stat.S_ISLNK(status.st_mode) else None
        content = path.read_bytes() if stat.S_ISREG(status.st_mode) else None
        entries[str(path.relative_to(root))] = (kind, stat.S_IMODE(status.st_mode), link_target, content)
    return entries


def assert_setup_output_contract(
    stdout: str, stderr: str, *, returncode: int, is_check_run: bool, key_line_expected: bool = False
) -> None:
    """The output rules a `setup-branch-records-archive.py` run obeys, whatever the case asserts besides.

    The stdout rules hold only when no printed path holds a line break, which can split a stdout line into one with
    any prefix, `Archive:` included.
    """
    lines = stdout.splitlines()
    if not is_check_run:
        prefixed_stderr_lines = [line for line in stderr.splitlines() if line.startswith(SETUP_STDERR_PREFIX)]
        if returncode == 0:
            assert not prefixed_stderr_lines, f"a run that exited 0 printed a prefixed line: {stderr!r}"
        else:
            assert prefixed_stderr_lines, f"a run that exited {returncode} printed no prefixed line: {stderr!r}"
    for line in lines:
        assert line.startswith(SETUP_STDOUT_PREFIXES), f"unexpected stdout line: {line!r}"
    assert sum(line.startswith(SETUP_ARCHIVE_LABEL) for line in lines) <= 1, f"more than one Archive: line: {stdout!r}"
    for stream in (stdout, stderr):
        assert SENTINEL_NAME not in stream, f"a stream names the readiness file: {stream!r}"
        assert "Traceback" not in stream, f"a stream holds a traceback: {stream!r}"
    assert (SETUP_KEY_LINE_MARKER in stderr) == key_line_expected, f"key line expected={key_line_expected}: {stderr!r}"


def assert_output_never_mentions_the_archive(output: str, tmp_path: Path) -> None:
    """Fails when `output` says `archive` in any letter case, ignoring every occurrence of `tmp_path`.

    The stripping keeps the check independent of the test's own name, which pytest puts in `tmp_path`.
    """
    for prefix in sorted({str(tmp_path), str(tmp_path.resolve())}, key=len, reverse=True):
        output = output.replace(prefix, "")
    assert "archive" not in output.lower(), output


def date_shim_body(failing_format: str | None = None, fixed_stamp: str | None = None) -> str:
    real_date = shlex.quote(shutil.which("date"))
    if failing_format is not None:
        return f'case "$*" in *"+{failing_format}"*) echo "date: shim failure" >&2; exit 1;; esac\nexec {real_date} "$@"'
    return f'case "$*" in *"+{STAMP_DATE_FORMAT}"*) echo {fixed_stamp}; exit 0;; esac\nexec {real_date} "$@"'


def assert_no_group_or_other_permission_bits(directory: Path, *, must_exist: bool = True) -> None:
    """`must_exist=False` lets an absent directory pass, for a call that may legitimately create none.
    A link is skipped, because its own mode is 0777 on Linux and no call sets it.
    """
    if not must_exist and not os.path.lexists(directory):
        return
    for path in [directory, *directory.rglob("*")]:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            continue
        mode = stat.S_IMODE(info.st_mode)
        assert mode & 0o077 == 0, f"{path} has mode {oct(mode)}"


def seed_transcripts(config_dir: Path, worktree: str | Path, files: dict[str, bytes]) -> Path:
    slug_directory = config_dir / "projects" / project_slug(worktree)
    slug_directory.mkdir(parents=True, exist_ok=True)
    mtime_ns = TRANSCRIPT_MTIME_SECONDS * 1_000_000_000
    for relative_name, content in files.items():
        path = slug_directory / relative_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(0o644)
        os.utime(path, ns=(mtime_ns, mtime_ns))
    return slug_directory


def seed_session_transcript(env: dict[str, str], worktree: str | Path) -> Path:
    return seed_transcripts(Path(env["CLAUDE_CONFIG_DIR"]), worktree, {SEEDED_SESSION_FILE: SEEDED_SESSION_BYTES})


def plant_archive_directory(path: Path) -> Path:
    """Makes `path` and its missing parents owner-only, because the post-conditions ban group and other bits below `projects/`."""
    previous_umask = os.umask(0o077)
    try:
        path.mkdir(parents=True, exist_ok=True)
    finally:
        os.umask(previous_umask)
    return path


def plant_archive_file(path: Path, content: bytes) -> Path:
    plant_archive_directory(path.parent)
    path.write_bytes(content)
    path.chmod(0o600)
    return path


@dataclass(frozen=True)
class ArchiveState:
    files: dict[Path, tuple[bytes, int, int]]
    top_level_names: frozenset[str]


def capture_source_state(source_dir: Path) -> dict[str, tuple]:
    """Nothing is followed or opened except regular files, and a directory that cannot be listed is recorded as it is.
    """
    state: dict[str, tuple] = {}
    pending = [source_dir]
    while pending:
        path = pending.pop()
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        name = str(path.relative_to(source_dir))
        if stat.S_ISREG(info.st_mode):
            state[name] = ("file", path.read_bytes(), info.st_mtime_ns)
        elif stat.S_ISLNK(info.st_mode):
            state[name] = ("link", os.readlink(path))
        elif stat.S_ISDIR(info.st_mode):
            state[name] = ("directory", info.st_mtime_ns)
            with contextlib.suppress(PermissionError):
                pending.extend(path / entry for entry in os.listdir(path))
        else:
            state[name] = ("other", stat.S_IFMT(info.st_mode))
    return state


def capture_archive_state(account_dir: Path) -> ArchiveState:
    if not account_dir.is_dir():
        return ArchiveState(files={}, top_level_names=frozenset())
    files = {}
    for path in account_dir.rglob("*"):
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            files[path] = (path.read_bytes(), info.st_ino, info.st_mtime_ns)
    return ArchiveState(files=files, top_level_names=frozenset(entry.name for entry in account_dir.iterdir()))


def assert_archive_postconditions(account_dir: Path, before: ArchiveState, run: LibRun, replaced: frozenset[Path]) -> None:
    """A file in `replaced` is exempt from the intact check, since the case expects its bytes or inode to change."""
    assert run.stderr == "", run.stderr
    if not account_dir.is_dir():
        return
    new_staging_names = [
        entry.name for entry in account_dir.iterdir()
        if entry.name.startswith(STAGING_DIRECTORY_PREFIX) and entry.name not in before.top_level_names
    ]
    assert new_staging_names == [], f"a staging directory outlived the call: {new_staging_names}"
    for path, (content, inode, mtime_ns) in before.files.items():
        if path in replaced:
            continue
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode), f"{path} is no longer a regular file"
        assert path.read_bytes() == content, f"{path} changed bytes"
        assert (info.st_ino, info.st_mtime_ns) == (inode, mtime_ns), f"{path} was rewritten"
    assert_no_group_or_other_permission_bits(account_dir / "projects", must_exist=False)


def run_lib_checked(
    tmp_path: Path,
    env: dict[str, str],
    body: str,
    shell_options: str = STRICT_SHELL_OPTIONS,
    *,
    account_dir: Path | None = None,
    source_dir: Path | None = None,
    replaced: frozenset[Path] = frozenset(),
) -> LibRun:
    """A `source_dir` must come out of the call exactly as it went in, because the copy never writes under the config directory.
    """
    watched_account_dir = account_directory(env) if account_dir is None else account_dir
    before = capture_archive_state(watched_account_dir)
    source_before = None if source_dir is None else capture_source_state(source_dir)
    run = run_lib(tmp_path, env, body, shell_options)
    assert_archive_postconditions(watched_account_dir, before, run, replaced)
    if source_dir is not None:
        assert capture_source_state(source_dir) == source_before, f"{source_dir} changed during the call"
    return run


# The step copies the files this shim lists before it reads the shim's failing status.
FIND_FAILS_AFTER_LISTING_BODY = (
    'case "$*" in *-print0*) "$REAL" "$@"; echo "find: shim failure" >&2; exit 1;; esac\nexec "$REAL" "$@"'
)


def ordered_find_listing_body(listing: list[Path]) -> str:
    quoted_paths = " ".join(shlex.quote(str(path)) for path in listing)
    return f'case "$*" in *-print0*) printf \'%s\\0\' {quoted_paths}; exit 0;; esac\nexec "$REAL" "$@"'


def session_ready_file(pid_file: Path) -> Path:
    return Path(f"{pid_file}.ready")


def find_body_opening_a_session_in(worktree: Path, pid_file: Path) -> str:
    """The `sleep` process stands for a session that opens in the worktree while its transcripts are being copied.
    The shim returns only once the process has entered `worktree`, so the scan after the copy always sees it.
    It writes a ready file beside `pid_file` after the `cd` and before the `exec`, and `exec` keeps the working directory.
    """
    ready_file = shlex.quote(str(session_ready_file(pid_file)))
    poll_limit = int(_PROCESS_EXIT_WAIT_SECONDS / _PROCESS_EXIT_POLL_SECONDS)
    return (
        'case "$*" in *-print0*)\n'
        f'  if [ ! -e {shlex.quote(str(pid_file))} ]; then\n'
        f'    ( cd {shlex.quote(str(worktree))} && : > {ready_file} && exec sleep 120 ) </dev/null >/dev/null 2>&1 &\n'
        f'    echo $! > {shlex.quote(str(pid_file))}\n'
        '    polls=0\n'
        f'    while [ ! -e {ready_file} ] && [ "$polls" -lt {poll_limit} ]; do\n'
        f'      sleep {_PROCESS_EXIT_POLL_SECONDS}; polls=$((polls + 1))\n'
        '    done\n'
        f'    [ -e {ready_file} ] || exit 1\n'
        '  fi;;\nesac\nexec "$REAL" "$@"'
    )


@contextlib.contextmanager
def session_opening_in_worktree_during_copy(
    env: dict[str, str], tmp_path: Path, worktree: str | Path
) -> Iterator[dict[str, str]]:
    """A normal exit fails when the shim ran but its session never entered `worktree`,
    because the lib discards the shim's stderr and the failure would otherwise surface as a generic copy failure.
    """
    pid_file = tmp_path / "session.pid"
    shimmed_env = env_with_shims(
        env, tmp_path / "session_find", {"find": find_body_opening_a_session_in(Path(worktree), pid_file)}
    )
    try:
        yield shimmed_env
        if pid_file.exists():
            assert session_ready_file(pid_file).exists(), (
                f"the find shim started a session that never entered {worktree}, so the transcript copy failed"
            )
    finally:
        stop_recorded_process(pid_file)


def env_with_process_scan_failing_after_listing(env: dict[str, str], shim_dir: Path, flag_file: Path) -> dict[str, str]:
    """A scan before the archive succeeds and the scan after it reports that idleness cannot be verified.
    """
    flag = shlex.quote(str(flag_file))
    fail_once_flagged = f'if [ -e {flag} ]; then exit 1; fi\nexec "$REAL" "$@"'
    bodies = {
        "find": f'case "$*" in *-print0*) : > {flag};; esac\nexec "$REAL" "$@"',
        "readlink": fail_once_flagged,
        "lsof": fail_once_flagged if shutil.which("lsof") else "exit 1",
    }
    return env_with_shims(env, shim_dir, bodies)


def stop_recorded_process(pid_file: Path) -> None:
    if not pid_file.exists():
        return
    pid = int(pid_file.read_text())
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + _PROCESS_EXIT_WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(_PROCESS_EXIT_POLL_SECONDS)
