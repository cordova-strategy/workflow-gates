"""Shared pytest fixtures auto-discovered across the hook test suite.

Only fixtures used by two or more test files live here. Class-local
fixtures stay with their class in the per-hook test file. `_seed_session`
is a plain helper function rather than a fixture (matching
scripts/tests/conftest.py's convention) since callers need to pass a
per-test session id, not a fixed injected value; import it directly with
`from .conftest import _seed_session`.
"""
from __future__ import annotations

import functools
import hashlib
import os
import shlex
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from config_rows import append_config_rows
from helpers import (
    HOOKS_DIR,
    WORKTREE_OPTOUT_RELPATH,
    absolute_git_dir,
    add_linked_worktree,
    build_path_without,
    git_toplevel,
    init_git_repo,
    init_git_repo_with_commit,
    install_shell_exec_guard,
    install_unwarmed_stub_guard,
    live_process,
    require_shfmt,
    run_autonomous_shipping_statement,
    scaled_shim_sleep,
    symlink_hooks_lib_chain,
    write_prewarmed_stub,
    write_scaled_timeout_shim,
)

from ._cursor_identity_fixtures import clear_adapter_environment

# Shim sleep duration for the git/gh-timeout regression tests below: long
# enough that a broken (uncapped) call site never returns before the
# test's own timeout.
TIMEOUT_SHIM_SLEEP_SECONDS = 10

# The "Require jq" step in .github/workflows/tests.yml turns a missing jq into a CI failure instead of a skip.
requires_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="jq not found in PATH")


@pytest.fixture
def real_shfmt() -> None:
    """For a case whose verdict rests on real shfmt: skips without it, and fails under GITHUB_ACTIONS."""
    require_shfmt()


def pytest_report_header(config):
    """Name a missing shfmt once, so a skipped or failing test that needs it has a stated cause.

    pytest calls this hook only for initial conftests, so the line prints for a run that names a path under
    claude/.claude/hooks and not for the full-suite command, where `require_shfmt()`'s skip text names the cause.
    """
    if shutil.which("shfmt") is None:
        return (
            "shfmt: not on PATH; the shell-syntax-tree tests skip without it,"
            " and the hooks that parse Bash commands with it deny every command they parse."
            ' Install it by a route in the shfmt bullet of README.md § "Requirements".'
        )
    return None


@functools.cache
def _real_timeout_is_gnu_coreutils() -> bool:
    """True when the `timeout`/`gtimeout` that write_scaled_timeout_shim wraps
    is GNU coreutils. BusyBox's has no `--version`, so its usage text lacks
    the marker. Only the sigterm_immune cases depend on GNU behavior. This
    guard skips them under a non-GNU timeout rather than fail misleadingly.
    It does not make the rest of the suite BusyBox-supported."""
    real_timeout = shutil.which("timeout") or shutil.which("gtimeout")
    if real_timeout is None:
        return False
    result = subprocess.run([real_timeout, "--version"], capture_output=True, text=True, check=False)
    return "GNU coreutils" in result.stdout + result.stderr


def _seed_session(
    home: Path,
    session_id: str,
    pid: int | None = None,
    *,
    start_time: str | None = None,
    config_dir: Path | None = None,
) -> None:
    """Write <config_dir>/sessions/<pid> (default $HOME/.claude) in the two-line format
    capture-session-id.sh writes: the session id, then that pid's
    `TZ=UTC LC_ALL=C ps -o lstart=` start time. The start time is captured
    the same way the writer's `$(...)` does — trailing newline stripped,
    other trailing whitespace preserved — so a seeded entry round-trips
    through marker.sh's _walk_session comparison exactly like a real
    capture-session-id.sh write would.

    pid defaults to this test process's own pid: marker.sh resolves its
    session id by walking process ancestors, and when it runs as a
    subprocess of pytest, that walk reaches the pytest process itself.

    start_time=None captures the live start time. A string is written
    verbatim with no `ps` call, so an entry can name a dead pid (which `ps`
    cannot report on) or carry a chosen start time.
    """
    target_pid = os.getpid() if pid is None else pid
    sessions_dir = (home / ".claude" if config_dir is None else config_dir) / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    if start_time is None:
        start_time = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(target_pid)],
            env={**os.environ, "TZ": "UTC", "LC_ALL": "C"},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.rstrip("\n")
    (sessions_dir / str(target_pid)).write_text(f"{session_id}\n{start_time}\n")


def _dead_pid() -> int:
    """Return a pid that is guaranteed not to be running. Mirrors
    scripts/tests/conftest.py's helper of the same name, duplicated rather
    than shared so neither test tree's conftest imports the other's —
    spawns and reaps a real process so the returned pid is a genuine,
    just-exited one rather than a guessed high number that might collide
    with something still alive."""
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


def _run_sourced_library_function(library: Path, function_name: str, argument: str) -> subprocess.CompletedProcess:
    """Sources the library without _lib.sh, so one that depends on _lib.sh fails here."""
    return subprocess.run(
        ["bash", "-c", 'set -euo pipefail; . "$1"; "$2" "$3"', "bash", str(library), function_name, argument],
        capture_output=True,
        text=True,
        check=False,
    )


def _build_path_without_cap_binaries(farm_dir: Path) -> str:
    """Return a PATH mirroring the real one inside `farm_dir`, resolving neither cap binary.

    Creates `farm_dir` when it does not exist yet.
    `_lib_capped` probes both `timeout` and `gtimeout`, so a PATH that drops only one still caps.
    """
    farm_dir.mkdir(exist_ok=True)
    path_without_cap_binaries = build_path_without("timeout", farm_dir)
    (farm_dir / "gtimeout").unlink(missing_ok=True)
    assert shutil.which("timeout", path=path_without_cap_binaries) is None
    assert shutil.which("gtimeout", path=path_without_cap_binaries) is None
    return path_without_cap_binaries


def _build_path_with_stub_dir_ahead_of_cap_free_mirror(stub_dir: Path, farm_dir: Path) -> str:
    """Return `stub_dir` followed by the cap-free PATH mirror built in `farm_dir`."""
    return f"{stub_dir}:{_build_path_without_cap_binaries(farm_dir)}"


def _write_recording_timeout_stub(stub_dir: Path, binary_name: str) -> Callable[[], list[list[str]]]:
    """Write an argv-recording stand-in for `binary_name` into `stub_dir`; return a reader of its calls.

    `stub_dir` holds one recording stub: a second call for the same directory fails on its `recorded-calls` mkdir.
    The stub does not enforce the duration, and it accepts only an integer number of seconds as the duration.
    The reader returns one argv list per call, in call order.
    Each recorded argv is complete, including any `-k <grace>` pair the stub drops before it execs.
    """
    log_dir = stub_dir / "recorded-calls"
    log_dir.mkdir()
    write_prewarmed_stub(
        stub_dir / binary_name,
        "#!/bin/bash\n"
        f"log_dir={shlex.quote(str(log_dir))}\n"
        "call_index=0\n"
        'while [ -e "$log_dir/call-$call_index.argv" ]; do call_index=$((call_index + 1)); done\n'
        ': > "$log_dir/call-$call_index.argv"\n'
        'if [ "$#" -gt 0 ]; then printf \'%s\\0\' "$@" >> "$log_dir/call-$call_index.argv"; fi\n'
        'if [ "${1-}" = "-k" ]; then shift 2; fi\n'
        'case "${1-}" in\n'
        "  '' | *[!0-9]*)\n"
        '    printf \'recording timeout stub: expected a numeric duration, got "%s"\\n\' "${1-}" >&2\n'
        "    exit 125\n"
        "    ;;\n"
        "esac\n"
        "shift\n"
        'exec "$@"\n',
    )

    def read_calls() -> list[list[str]]:
        call_files = sorted(log_dir.glob("call-*.argv"), key=lambda call_file: int(call_file.stem.split("-")[1]))
        return [call_file.read_text().split("\0")[:-1] for call_file in call_files]

    return read_calls


_DEFAULT_BRANCH_CANDIDATES = ("main", "master", "develop")


def _git_stdout(repo: Path, *args: str) -> str:
    """Stripped stdout of `git *args` in `repo`, or "" when git exits nonzero."""
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def _review_ledger_path(home: Path, repo: Path, session_id: str) -> Path:
    """The file review-ledger.sh appends to for `repo`'s current HEAD, from
    the documented key rules alone (not _lib_review_ledger_path, so a test
    using this doesn't check that function against itself).

    Branch scope, `<sha256(toplevel)>.<sha256(branch)>.jsonl`, applies on a
    named branch other than the default. Session scope,
    `<sha256(toplevel)>.<session_id>.jsonl`, applies on a detached HEAD and
    on the default branch. The default branch is origin/HEAD's target when
    it resolves, else the first candidate with an origin ref, else any
    branch named like a candidate.
    """
    repo_hash = hashlib.sha256(git_toplevel(repo).encode()).hexdigest()
    ledger_dir = home / ".claude" / "review-narrative-ledger"
    branch = _git_stdout(repo, "symbolic-ref", "-q", "--short", "HEAD")
    if not branch:
        return ledger_dir / f"{repo_hash}.{session_id}.jsonl"
    origin_head = _git_stdout(repo, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    default_branch = None
    if origin_head and _git_stdout(repo, "rev-parse", "--verify", "--quiet", origin_head):
        default_branch = origin_head.removeprefix("refs/remotes/origin/")
    else:
        default_branch = next(
            (
                candidate for candidate in _DEFAULT_BRANCH_CANDIDATES
                if _git_stdout(repo, "rev-parse", "--verify", "--quiet", f"origin/{candidate}")
            ),
            None,
        )
    on_default_branch = branch == default_branch if default_branch else branch in _DEFAULT_BRANCH_CANDIDATES
    if on_default_branch:
        return ledger_dir / f"{repo_hash}.{session_id}.jsonl"
    branch_hash = hashlib.sha256(branch.encode()).hexdigest()
    return ledger_dir / f"{repo_hash}.{branch_hash}.jsonl"


@pytest.fixture
def live_pid():
    """Yield the pid of a real process this fixture owns for the test's
    duration, terminated on teardown. A safe stand-in for "some other live
    session" in a foreign-live-lock test; see helpers.live_process for why it
    spawns a real process instead of borrowing os.getppid()."""
    with live_process() as pid:
        yield pid


def _worktree_lock_reason(worktree: Path) -> str | None:
    """Return the `locked <reason>` porcelain line for `worktree`, or None
    when it is unlocked. Test-only companion to _lib_worktree_lock_pid
    (_lib.sh), which parses the same `git worktree list --porcelain` text
    inside the hook; kept independent (not shelling out to the library
    function) so a test using this to assert lock state isn't checking the
    function under test against itself."""
    porcelain = subprocess.run(
        ["git", "-C", str(worktree), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    in_target = False
    for line in porcelain.splitlines():
        if line.startswith("worktree "):
            in_target = line[len("worktree "):] == str(worktree)
        elif line.startswith("locked") and in_target:
            return line
    return None


def _worktree_lock_file(worktree: Path) -> Path:
    return absolute_git_dir(worktree) / "locked"


def _locked_file_bytes(worktree: Path) -> bytes:
    return _worktree_lock_file(worktree).read_bytes()


# Fixed text the worktree guard and hooks emit, spelled out rather than read from _lib.sh or the hooks.
_DEFER_TO_ENGINEER_TEXT = "ask the engineer in chat, and do not unlock it or edit or remove its lock file yourself"
_OPTOUT_DEFER_TO_ENGINEER_TEXT = (
    f"To exempt this repo, the engineer creates {WORKTREE_OPTOUT_RELPATH}, "
    "which has no effect while .claude/worktree-required exists. "
    "An opt-out counts only at the root of the session's working tree for a git write, "
    "and of the target file's working tree for a file write. Do not create it yourself."
)
# The sentence that tells the agent why enforcement is active, where the key's resolved value prints and where the
# engineer turns it off.
_ENFORCEMENT_EXPLANATION_TEXT = (
    "This is a repo where worktree discipline is active "
    "(the worktree_required config key, which is on by default, or a committed .claude/worktree-required; "
    "~/.claude/scripts/config-get.sh worktree_required prints the key's resolved value, "
    "or why it cannot resolve one, and any malformed-line warning, "
    "and the engineer turns enforcement off as claude-config README 'Worktree enforcement' describes)."
)
# The clause of the stray-marker hint that hands the commit-or-remove decision to the engineer rather than the agent.
_STRAY_MARKER_ENGINEER_DECISION_TEXT = "The engineer should commit it if intentional, or remove it if it was created by accident"
# The fragment of the stray-marker hint that says the marker is untracked.
_STRAY_MARKER_UNTRACKED_TEXT = "present but untracked"
# The sentence that sends a write to a git-ignored or untracked file back to the engineer instead of a worktree copy.
_LOCAL_ONLY_FILE_TEXT = (
    "A file that exists only in this checkout, because it is git-ignored or untracked, "
    "has no copy in a worktree, so ask the engineer instead of writing one there."
)
_GIT_WORKTREE_UNLOCK_TEXT = "git worktree unlock"
_WORKTREE_CREATE_CALL_TEXT = "~/.claude/scripts/worktree-ensure.sh '<branch>'"
_NO_SESSION_IDENTITY_TEXT = "could not resolve this session's own process identity to check the worktree lock"


def _quoted_unlock_command(worktree_root: Path) -> str:
    """The unlock command as the fresh-lock note quotes it. The closing quote keeps a path below the root from matching."""
    return f"'{_GIT_WORKTREE_UNLOCK_TEXT} {worktree_root}'"


def _live_claude_session_deny_text(pid: int) -> str:
    return f"live Claude Code session (pid {pid})"


_DIFFERENT_WORKTREE_HINT_TEXT = f"work in a different worktree, or {_DEFER_TO_ENGINEER_TEXT}"


def _held_by_live_process_deny_text(pid: int, session_id: str | None = None) -> str:
    """The deny text naming a live holder by pid, and by session id when the lock records one."""
    session_field = f", session {session_id}" if session_id else ""
    return f"held by a live process (pid {pid}{session_field})"


def _dead_holder_deny_text(pid: int) -> str:
    return f"locked by pid {pid}, which is no longer running"


def _names_unlock_outside_the_deferral(text: str, worktree_path: Path) -> bool:
    """Whether `text` mentions unlocking anywhere but the deferral instruction
    and `worktree_path` and its lock file, which are stripped because a temp path can contain "unlock"."""
    without_lock_file = text.replace(str(_worktree_lock_file(worktree_path)), "")
    without_path = without_lock_file.replace(str(worktree_path), "")
    return "unlock" in without_path.replace(_DEFER_TO_ENGINEER_TEXT, "").lower()


def _names_optout_outside_the_deferral(text: str, repo_path: Path) -> bool:
    """Whether `text` mentions the opt-out file name anywhere but the deferral
    sentence, after removing `repo_path`."""
    without_path = text.replace(str(repo_path), "")
    return Path(WORKTREE_OPTOUT_RELPATH).name in without_path.replace(_OPTOUT_DEFER_TO_ENGINEER_TEXT, "")


def _build_harness_lock_reason(
    pid: int | str, *, kind: str = "agent", name: str = "agent-a1b2c3d4e5f6a7b8c", start: str | None = "Mon Jan 01 00:00:00 2001"
) -> str:
    """The reason Claude Code 2.1.332 writes on an `isolation: worktree`
    subagent's worktree. `start=None` builds the form Claude Code writes when
    it lacks the process's start time. The guard parses only kind `agent`.
    Tests that use it guard the fix for GH-1621."""
    start_field = "" if start is None else f" start {start}"
    return f"claude {kind} {name} (pid {pid}{start_field})"


def _guard_lock_reason(pid: int | str, session_id: str | None = None) -> str:
    """The reason the worktree guard writes in a lock it takes, spelled out rather than read from _lib.sh."""
    session_field = f" session {session_id}" if session_id else ""
    return f"claude-code pid {pid}{session_field}"


def _lock_file_bytes(reason: str) -> bytes:
    return f"{reason}\n".encode()


def _guard_lock_file_bytes(pid: int | str, session_id: str | None = None) -> bytes:
    return _lock_file_bytes(_guard_lock_reason(pid, session_id))


def _evicted_lock_claim_name(pid: int | str, session_id: str | None = None) -> str:
    """The claim file the worktree guard creates in a worktree's git dir before it tries to evict a dead holder's lock,
    spelled out rather than read from _lib.sh. Passing "*" for both builds a glob matching every claim."""
    return f"claude-evicted-lock-{pid}-{session_id or 'nosession'}"


# A name review-pr-checkout.sh's worktree template could expand to.
REVIEW_WORKTREE_NAME = "review-pr-sess-1-42-abc123"


def _add_worktree_under_worktrees_dir(
    repo: Path, name: str, branch: str | None = None, worktrees_root: Path | None = None
) -> Path:
    """A worktree at <worktrees_root or repo>/.claude/worktrees/<name>: detached
    by default, as review-pr-checkout.sh creates one, or on a new branch."""
    worktree = (worktrees_root or repo) / ".claude" / "worktrees" / name
    worktree.parent.mkdir(parents=True, exist_ok=True)
    mode_args = ["-b", branch] if branch else ["--detach"]
    subprocess.run(
        ["git", "worktree", "add", *mode_args, str(worktree)],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    return worktree


def _write_conditional_sleep_shim(
    bin_dir: Path,
    binary_name: str,
    real_binary: str,
    match_condition: str,
    fake_output: str | None = None,
    sleep_seconds: int = TIMEOUT_SHIM_SLEEP_SECONDS,
    sigterm_immune: bool = False,
    exit_status: int | None = None,
) -> None:
    """Write a fake `binary_name` under bin_dir that sleeps sleep_seconds
    (a production-cap-scale duration, scaled down by write_scaled_timeout_shim
    before it is written) past the cap under test when `match_condition`
    matches, and execs `real_binary` otherwise. Shared conditional-sleep logic
    behind git_timeout_shim and gh_timeout_shim. sleep_seconds defaults to
    TIMEOUT_SHIM_SLEEP_SECONDS (calibrated for the shared 5s _lib_capped
    cap); a caller testing a wider cap (e.g. _lib_cumulative_diff_hash's 15s)
    must pass a larger value or the shim returns before that cap fires.

    When `fake_output` is set, it replaces the exec-real-binary fallback
    after the sleep completes, so a broken cap is observably distinct from
    a working one instead of both converging on the real binary's result.

    sigterm_immune writes `trap '' TERM; exec sleep <n>` in place of a plain
    `sleep <n>`.
    A TERM disposition ignored via `trap ''` propagates to every command the
    shell subsequently invokes, exec'd or not (bash(1)'s TRAP builtin).
    The exec'd `sleep` therefore ignores `timeout`'s SIGTERM, and only the
    `-k` grace-expiry SIGKILL can end it.
    It is off by default, so every existing caller stays byte-identical.
    It is mutually exclusive with fake_output, because the exec replaces this
    shim's own process before any post-sleep block could run.

    exit_status writes `exit <n>` in place of the sleep, so a matching call
    fails at once with an arbitrary status and never engages the cap. It is
    mutually exclusive with fake_output and sigterm_immune, which both
    assume the shim sleeps."""
    assert not (sigterm_immune and fake_output is not None), (
        "sigterm_immune's exec makes the post-sleep fake_output block unreachable"
    )
    assert exit_status is None or (fake_output is None and not sigterm_immune), (
        "exit_status replaces the sleep that fake_output and sigterm_immune both build on"
    )
    if exit_status is not None:
        sleep_line = f"  exit {int(exit_status)}\n"
    else:
        if sleep_seconds > 0 and write_scaled_timeout_shim(bin_dir):
            sleep_seconds = scaled_shim_sleep(sleep_seconds)
        sleep_line = (
            f"  trap '' TERM; exec sleep {sleep_seconds}\n"
            if sigterm_immune
            else f"  sleep {sleep_seconds}\n"
        )
    post_sleep = (
        f"  echo {shlex.quote(fake_output)}\n  exit 0\n" if fake_output is not None else ""
    )
    write_prewarmed_stub(
        bin_dir / binary_name,
        f"#!/bin/bash\n"
        f"if {match_condition}; then\n"
        f"{sleep_line}"
        f"{post_sleep}"
        f"fi\n"
        f'exec {real_binary} "$@"\n',
    )


@pytest.fixture
def git_timeout_shim(tmp_path):
    """`install(match_condition)` writes a `git` shim that sleeps past the 5s
    _lib_capped cap when `match_condition` matches, execs the real binary
    otherwise, and returns a PATH-override dict. Shared by
    test_deny_pii_in_commits.py and test_require_ready_for_review.py.

    `match_condition` is a `[ ... ]`/`[[ ... ]]` test expression, e.g.
    `[ "$1" = "diff" ]` or `[ "$1" = "rev-parse" ] && [ "$2" = "HEAD" ]`. A
    `$N`-pinned predicate is coupled to the target call site's argv shape
    (e.g. a `-C <dir>` prefix shifts every position) and must be re-audited
    whenever that call site's argv shape changes.

    Skips when `git` is absent. `install` also skips when neither
    `timeout(1)` nor `gtimeout(1)` is available (stock macOS ships neither
    without Homebrew coreutils), except with `exit_status`, which never
    engages the cap.

    The PATH dict is built inside `install`, not at fixture setup, so it
    reads `os.environ["PATH"]` at the test's own call time. A caller that
    prepends its own bin dir via `monkeypatch.setenv` beforehand (e.g.
    fake_gh_pr_exists) must call `monkeypatch.setenv` before calling
    `install`, so that ordering is preserved.

    `install`'s optional `fake_output` passes through to
    _write_conditional_sleep_shim, for a call site whose real, uncapped
    result would otherwise coincidentally match the timed-out result.

    `install`'s optional `sleep_seconds` is in production-cap units;
    `write_scaled_timeout_shim` scales it down when it writes the shim.
    Pass a larger value than `TIMEOUT_SHIM_SLEEP_SECONDS` to test a wider
    cap.

    `install`'s optional `sigterm_immune` passes through to
    _write_conditional_sleep_shim, for a regression test that needs the
    grace-expiry SIGKILL path (exit 137) rather than the ordinary
    SIGTERM-honored one (exit 124). It skips on a non-GNU `timeout`: the
    scaled shim hands the real binary a sub-second grace, which BusyBox
    truncates to 0 and treats as no kill-after.

    `install`'s optional `exit_status` passes through to
    _write_conditional_sleep_shim, for a regression test that needs a matching
    call to fail with an arbitrary status without engaging the cap.
    """
    real_git = shutil.which("git")
    if not real_git:
        pytest.skip("git not found in PATH")

    def install(
        match_condition: str,
        fake_output: str | None = None,
        sleep_seconds: int = TIMEOUT_SHIM_SLEEP_SECONDS,
        sigterm_immune: bool = False,
        exit_status: int | None = None,
    ) -> dict[str, str]:
        if exit_status is None and not shutil.which("timeout") and not shutil.which("gtimeout"):
            pytest.skip("neither timeout(1) nor gtimeout(1) available — BSD/macOS without coreutils")
        if sigterm_immune and not _real_timeout_is_gnu_coreutils():
            pytest.skip("scaled sub-second -k grace is truncated to 0 by a non-GNU timeout, so SIGKILL never fires")
        _write_conditional_sleep_shim(
            tmp_path, "git", real_git, match_condition, fake_output, sleep_seconds, sigterm_immune, exit_status
        )
        return {"PATH": f"{tmp_path}:{os.environ['PATH']}"}

    return install


@pytest.fixture
def git_absolute_git_dir_failure_stub(tmp_path):
    """`install()` writes a `git` stub that fails any call carrying `--absolute-git-dir`, execs the real
    binary otherwise, and returns a PATH-override dict. It reaches the worktree gates' git-state denies, which
    no real repo does. Skips when `git` is absent.
    """
    real_git = shutil.which("git")
    if not real_git:
        pytest.skip("git not found in PATH")

    def install() -> dict[str, str]:
        stub_dir = tmp_path / "git-absolute-git-dir-failure-stub"
        stub_dir.mkdir()
        stub_git = stub_dir / "git"
        stub_git.write_text(
            "#!/bin/bash\n"
            'for argument in "$@"; do\n'
            '  if [ "$argument" = "--absolute-git-dir" ]; then exit 1; fi\n'
            "done\n"
            f'exec {shlex.quote(real_git)} "$@"\n'
        )
        stub_git.chmod(0o755)
        return {"PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}"}

    return install


@pytest.fixture
def sed_call_counting_shim(tmp_path):
    """`install(fail_after)` writes a `sed` shim that execs the real binary
    for the first `fail_after` invocations and fails (exit 1, no output) on
    every invocation after that.

    Each invocation claims one of the first `fail_after` call numbers by
    creating the lowest unused numbered directory under tmp_path. `mkdir` is
    atomic, so concurrent pipeline stages never claim the same number.

    Calls after the first `fail_after` find no unused number and exit 1.

    The failure is deterministic per call number, not per pipeline stage:
    which of two concurrent stages gets a given number is not fixed. Use
    `sed_split_stage_shim` to fail a specific stage.
    """
    real_sed = shutil.which("sed")
    if not real_sed:
        pytest.skip("sed not found in PATH")

    def install(fail_after: int) -> dict[str, str]:
        counter_dir = tmp_path / "sed-call-count"
        shutil.rmtree(counter_dir, ignore_errors=True)
        counter_dir.mkdir()
        fake_binary = tmp_path / "sed"
        fake_binary.write_text(
            "#!/bin/bash\n"
            "count=1\n"
            f'while [ "$count" -le {fail_after} ] && ! mkdir {shlex.quote(str(counter_dir))}/"$count" 2>/dev/null; do\n'
            "  count=$((count + 1))\n"
            "done\n"
            f"if [ \"$count\" -gt {fail_after} ]; then\n"
            "  exit 1\n"
            "fi\n"
            f'exec {real_sed} "$@"\n'
        )
        fake_binary.chmod(0o755)
        return {"PATH": f"{tmp_path}:{os.environ['PATH']}"}

    return install


@pytest.fixture
def sed_split_stage_shim(tmp_path):
    """`install(succeed_first_calls)` writes a `sed` shim that fails only the
    FIRST stage of `_lib_split_fragments`'s two-stage sed pipeline, and only
    after `succeed_first_calls` such invocations succeeded (0 fails the first
    one). Every other sed invocation execs the real binary.

    The shim keys on its script argument (the first stage's script starts
    `s/;/`), not on a global call count: the pipeline's two stages start
    concurrently, so a global counter's order across them is nondeterministic.
    First-stage invocations are one per split and never concurrent, so
    counting only those is deterministic.

    The second stage still succeeds on the empty input a failed first stage
    leaves, so the split reports the failure only under `set -o pipefail`.
    A test built on this shim goes red when a hook drops `pipefail`.
    """
    real_sed = shutil.which("sed")
    if not real_sed:
        pytest.skip("sed not found in PATH")

    def install(succeed_first_calls: int = 0) -> dict[str, str]:
        counter_file = tmp_path / "sed-split-stage-count"
        counter_file.write_text("0")
        fake_binary = tmp_path / "sed"
        fake_binary.write_text(
            "#!/bin/bash\n"
            'for arg in "$@"; do\n'
            '  case "$arg" in\n'
            "    's/;/'*)\n"
            f"      count=$(( $(cat {shlex.quote(str(counter_file))}) + 1 ))\n"
            f"      printf '%s' \"$count\" > {shlex.quote(str(counter_file))}\n"
            f'      if [ "$count" -gt {succeed_first_calls} ]; then\n'
            "        exit 1\n"
            "      fi\n"
            "      ;;\n"
            "  esac\n"
            "done\n"
            f'exec {real_sed} "$@"\n'
        )
        fake_binary.chmod(0o755)
        return {"PATH": f"{tmp_path}:{os.environ['PATH']}"}

    return install


@pytest.fixture
def gh_timeout_shim(tmp_path):
    """`install(match_condition)` writes a `gh` shim with the same
    conditional-sleep contract as git_timeout_shim, for regression tests
    against require-ready-for-review.sh's `gh pr view` call. Same skip
    conditions as git_timeout_shim, checking `gh` in place of `git`.

    `install`'s optional `fake_output` passes through to
    _write_conditional_sleep_shim, for a call site whose real, uncapped
    result would otherwise coincidentally match the timed-out result.

    `install`'s optional `sleep_seconds` is in production-cap units;
    `write_scaled_timeout_shim` scales it down when it writes the shim.
    Pass a larger value than `TIMEOUT_SHIM_SLEEP_SECONDS` to test a wider
    cap.
    """
    real_gh = shutil.which("gh")
    if not real_gh:
        pytest.skip("gh not found in PATH")
    if not shutil.which("timeout") and not shutil.which("gtimeout"):
        pytest.skip("neither timeout(1) nor gtimeout(1) available — BSD/macOS without coreutils")

    def install(
        match_condition: str,
        fake_output: str | None = None,
        sleep_seconds: int = TIMEOUT_SHIM_SLEEP_SECONDS,
    ) -> dict[str, str]:
        _write_conditional_sleep_shim(
            tmp_path, "gh", real_gh, match_condition, fake_output, sleep_seconds
        )
        return {"PATH": f"{tmp_path}:{os.environ['PATH']}"}

    return install


@pytest.fixture(autouse=True)
def _guard_shell_exec(monkeypatch, tmp_path_factory):
    """Fail a test that execs a shell file in a way that can pass without the file running.
    The wrapper lives in helpers.install_shell_exec_guard; each test tree defines its own
    fixture because importing one into a conftest trips ruff F401.
    It also fails a launch under the scaled timeout shim whose PATH holds a stub write_prewarmed_stub did not write."""
    install_shell_exec_guard(monkeypatch)
    install_unwarmed_stub_guard(monkeypatch, tmp_path_factory.getbasetemp())


@pytest.fixture(autouse=True)
def _clear_claude_pid_env(monkeypatch):
    """capture-session-id.sh accepts $CLAUDE_PID from its own environment. A
    real Claude Code session running this suite exports it, and the test
    runners below inherit the parent environment wholesale — without this,
    that real value would silently satisfy every test exercising the $PPID
    fallback, masking it. Absent on CI; raising=False matches the
    isolated_home precedent below for a var that may not be set.
    """
    monkeypatch.delenv("CLAUDE_PID", raising=False)


@pytest.fixture(autouse=True)
def _clear_adapter_env(monkeypatch):
    """_lib_adapter_session_pair reads CLAUDE_CONFIG_ADAPTER_SESSION_ID and
    CLAUDE_CONFIG_ADAPTER_HOST_PID from its own environment. A suite run from a
    Cursor agent's Shell call inherits both, and the test runners below copy
    the parent environment wholesale, so a real value would resolve an identity
    the test never set. test_cursor_adapter_hooks_env_scrub.py runs this
    fixture's own test.
    """
    clear_adapter_environment(monkeypatch)


@pytest.fixture
def isolated_home(monkeypatch, tmp_path):
    """Sandbox $HOME so the hooks' marker files don't collide with real state."""
    home = tmp_path / "home"
    (home / ".claude" / "code-review-markers").mkdir(parents=True)
    hooks_dir = home / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    symlink_hooks_lib_chain(hooks_dir)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return home


@pytest.fixture
def shipping_repo(tmp_path):
    """A committed git repo for tests of hooks that resolve a repo from a payload `.cwd`."""
    return init_git_repo_with_commit(tmp_path / "shipping-repo", branch="main")


@pytest.fixture
def non_repo_dir(tmp_path):
    """An existing directory outside any git repo, for a process cwd or payload `.cwd` that resolves to no repo."""
    directory = tmp_path / "not-a-repo"
    directory.mkdir()
    return directory


RESPOND_PR_HOOK = HOOKS_DIR / "require-respond-pr.sh"
# The prefix and trailer that review-pr-check-attribution.sh requires of a posted body.
ATTRIBUTION_PREFIX = "**[Claude Code]**"
ATTRIBUTION_TRAILER = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"


@pytest.fixture
def current_repo_foo_bar(tmp_path):
    """Git repo whose origin is https://github.com/foo/bar.git.

    Most respond-pr tests target `foo/bar` in the command URL. The
    cross-repo bypass compares COMMAND_REPO against the current git origin,
    so we need the current repo to also be `foo/bar` for the gate to fire
    as expected on same-repo commands.
    """
    repo = init_git_repo(tmp_path / "foo-bar-repo")
    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/foo/bar.git"],
        cwd=repo,
        check=True,
    )
    return repo


@pytest.fixture
def current_repo_no_origin(tmp_path):
    """Git repo with no `origin` remote configured.

    `git config --get remote.origin.url` returns empty for this repo, so
    CURRENT_REPO is empty. The cross-repo release block is guarded on
    CURRENT_REPO being non-empty, so it is skipped entirely here -- every
    gated shape denies unconditionally, including reads that explicitly
    target a different repo.
    """
    return init_git_repo(tmp_path / "no-origin-repo")


@pytest.fixture
def shipping_statement(isolated_home):
    """The text _lib_autonomous_shipping_statement emits.
    Hook tests compare emitted text against it, so a hook whose text drifts from the helper's fails."""
    result = run_autonomous_shipping_statement(isolated_home)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.fixture
def git_repo(tmp_path):
    """Fresh git repo with one committed file and one staged change."""
    # Named explicitly: review-ledger scope depends on the branch name, so it
    # must not follow the machine's init.defaultBranch.
    repo = init_git_repo_with_commit(tmp_path / "repo", file_name="file.txt", content="first\n", branch="main")
    (repo / "file.txt").write_text("first\nsecond\n")
    subprocess.run(["git", "add", "file.txt"], cwd=repo, check=True)
    return repo


@pytest.fixture
def opted_in_repo(tmp_path):
    """Git repo with .claude/worktree-required committed (opted into
    worktree enforcement)."""
    return init_git_repo_with_commit(
        tmp_path / "opted-in", file_name=".claude/worktree-required", content="# sentinel\n"
    )


@pytest.fixture
def stray_marker_repo(tmp_path):
    """Git repo with .claude/worktree-required present but NOT committed or
    staged — the GH-427 scenario. Enforcement still activates (existence-based
    check, unchanged), but the deny message should carry the stray-marker
    hint since a tracked-marker repo would not."""
    repo = init_git_repo_with_commit(tmp_path / "stray-marker")
    (repo / ".claude").mkdir()
    (repo / ".claude" / "worktree-required").write_text("# stray, untracked\n")
    return repo


@pytest.fixture
def staged_marker_repo(tmp_path):
    """Git repo with .claude/worktree-required staged (git add) but not yet
    committed. _lib_stray_marker_hint uses `git ls-files --error-unmatch`,
    which succeeds for staged-not-committed files, not just committed ones —
    this fixture exercises that middle state so the hint's actual gate
    (index-tracked, not HEAD-committed) is what tests pin down."""
    repo = init_git_repo_with_commit(tmp_path / "staged-marker")
    (repo / ".claude").mkdir()
    (repo / ".claude" / "worktree-required").write_text("# staged, not committed\n")
    subprocess.run(["git", "add", ".claude/worktree-required"], cwd=repo, check=True)
    return repo


@pytest.fixture
def non_opted_repo(tmp_path):
    """Git repo with no repo-level marker — enforced by the worktree_required default."""
    return init_git_repo_with_commit(tmp_path / "non-opted")


def _set_worktree_required(config_dir: Path, value: str) -> None:
    append_config_rows(config_dir, f"worktree_required = {value}\n")


@pytest.fixture
def user_marker_home(isolated_home):
    """Sandboxed $HOME whose ~/.claude/claude-config.toml sets worktree_required = true."""
    _set_worktree_required(isolated_home / ".claude", "true")
    return isolated_home


@pytest.fixture
def machine_optout_home(isolated_home):
    """Sandboxed $HOME whose ~/.claude/claude-config.toml sets worktree_required = false.
    It turns enforcement off only while CLAUDE_CONFIG_DIR is unset, which isolated_home ensures."""
    _set_worktree_required(isolated_home / ".claude", "false")
    return isolated_home


def _write_repo_optout(repo: Path) -> None:
    """Write the per-repo opt-out, whose content nothing reads."""
    optout_path = repo / WORKTREE_OPTOUT_RELPATH
    optout_path.parent.mkdir(exist_ok=True)
    optout_path.write_text("")


@pytest.fixture
def repo_with_optout(tmp_path):
    """Git repo with .claude/worktree-optout present (but no .claude/worktree-required).
    The opt-out exempts the repo from the machine-level worktree_required key."""
    repo = init_git_repo_with_commit(tmp_path / "optout-repo")
    _write_repo_optout(repo)
    return repo


@pytest.fixture
def repo_with_optout_and_worktree(repo_with_optout, tmp_path):
    """Opted-out repo with a live linked worktree, so a test of the inactive-enforcement branch
    cannot pass through the no-linked-worktree branch instead. Returns (repo, worktree_path)."""
    wt_path = add_linked_worktree(repo_with_optout, tmp_path / "optout-tree")
    return repo_with_optout, wt_path


@pytest.fixture
def repo_with_committed_optout_and_worktree(repo_with_optout, tmp_path):
    """Repo whose .claude/worktree-optout is tracked and committed, with a linked worktree that checks it out.
    Returns (repo, worktree_path)."""
    subprocess.run(["git", "add", "--", WORKTREE_OPTOUT_RELPATH], cwd=repo_with_optout, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "track the opt-out"], cwd=repo_with_optout, check=True)
    wt_path = add_linked_worktree(repo_with_optout, tmp_path / "optout-tracked-tree")
    return repo_with_optout, wt_path


_OPTED_IN_WORKTREE_SESSION_ID = "opted-in-with-worktree-session"


def move_git_dir(repo: Path, git_dir: Path) -> None:
    """Move `repo`'s git directory to `git_dir`, leaving `repo/.git` as a file that names it."""
    subprocess.run(["git", "init", "-q", f"--separate-git-dir={git_dir}"], cwd=repo, check=True)


@pytest.fixture
def opted_in_with_worktree(opted_in_repo, tmp_path, isolated_home):
    """Opted-in repo with a linked worktree at a path that does NOT contain
    '/worktrees/' — verifies the hook's worktree check reads git-dir rather
    than pattern-matching the working-tree path. Seeds a session file so
    _lib_worktree_collision_guard can resolve this test process's own PID as
    the lock owner. Every write into this worktree runs the guard. A read
    runs it only when the worktree's lock is already present."""
    wt_path = tmp_path / "feature-tree"
    subprocess.run(
        ["git", "worktree", "add", "-b", "feature", str(wt_path)],
        cwd=opted_in_repo,
        check=True,
    )
    _seed_session(isolated_home, _OPTED_IN_WORKTREE_SESSION_ID)
    return opted_in_repo, wt_path
