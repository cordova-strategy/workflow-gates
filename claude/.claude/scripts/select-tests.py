#!/usr/bin/env python3
"""select-tests.py — runs the part of the test suite the changed files lead to, plus two repository-wide checks.

The selector never falls back to the full suite, which is CI's job. An @file, --pyargs or PYTEST_ADDOPTS is not
inspected. Each can widen a run, and a node id in an @file or PYTEST_ADDOPTS can narrow a selected file. See
docs/design-decisions/local-test-selection-is-name-and-import-only.md.

Usage: select-tests.py [pytest args...]
"""
import json
import os
import shlex
import subprocess
import sys
import time
import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from _config import ConfigSchemaEmptyError, ConfigSchemaRowTruncatedError, config_enabled
from _config_dir import config_dir
from _named_tests import tests_for_changed_paths
from _timing_split import (
    PARALLEL_PASS,
    XDIST_WORKER_ENV_VAR,
    PassPlan,
    PytestPass,
    indexed_path_arguments,
    merge_pass_exit_codes,
    path_arguments,
    plan_passes,
    scan_timing_marks,
    skips_serial_pass,
)
from pytest import ExitCode

# Hang-detection backstop, not a measured worst case.
# Sized between post-crash-sessions.py's 5.0s and 25.0s timeouts.
_GIT_TIMEOUT_SECONDS = 15.0

# The roots CI's pytest and lint steps name.
FULL_SUITE_TARGETS: tuple[str, ...] = ("claude/.claude/", "claude-skills/", "plugins/", "evals/")

# Both scan files across the repository, so no file name or import leads from a change to them.
CODE_FILE_SIZE_TEST_PATH = "claude/.claude/tests/test_code_file_size.py"
TICKET_REFERENCE_DISCIPLINE_TEST_PATH = "claude/.claude/hooks/tests/test_ticket_reference_discipline.py"
REPOSITORY_CHECKS: tuple[str, ...] = (CODE_FILE_SIZE_TEST_PATH, TICKET_REFERENCE_DISCIPLINE_TEST_PATH)

# The most selected test files one run takes, and the most files a caller may name. CI run 50900199472 (2026-12-21)
# spent about 4,300 worker-seconds on 519 files in its parallel pass, so 50 files at that mean are about a tenth of it.
# That is an estimate at the mean, not a bound: the selection log's duration_seconds is what would revise it.
MAX_SELECTED_TEST_FILES = 50

# Exit status when the selection could not be computed and pytest passed. Not 1, so it does not read as a test failure.
_SELECTION_UNAVAILABLE_EXIT_CODE = int(ExitCode.INTERNAL_ERROR)


class SelectionResult(NamedTuple):
    target_paths: tuple[str, ...]
    reason: str
    # Test files the changes lead to, not counting the repository checks, whether or not the ceiling lets them run.
    selected_file_count: int = 0
    # Changed paths with no test in target_paths, or with a selected test that target_paths leaves out.
    left_to_ci: tuple[str, ...] = ()


def _rank_selected_tests(tests_by_path: Mapping[str, set[str]]) -> list[str]:
    """The selected test files other than the repository checks, in the order the ceiling keeps them: edited test files
    first, then those a narrower change selected."""
    narrowest_selection: dict[str, int] = {}
    for tests in tests_by_path.values():
        candidates = {test for test in tests if test.startswith(FULL_SUITE_TARGETS)} - set(REPOSITORY_CHECKS)
        for test in candidates:
            narrowest_selection[test] = min(len(candidates), narrowest_selection.get(test, len(candidates)))
    return sorted(narrowest_selection, key=lambda test: (test not in tests_by_path, narrowest_selection[test], test))


def select_pytest_targets(
    changed_paths: Iterable[str], *, repo_files: Iterable[str], repo_root: Path,
) -> SelectionResult:
    changed = list(changed_paths)
    if not changed:
        return SelectionResult((), "empty-diff")

    tests_by_path = tests_for_changed_paths(changed, repo_files, repo_root=repo_root)
    ranked_tests = _rank_selected_tests(tests_by_path)
    targets = set(ranked_tests[:MAX_SELECTED_TEST_FILES]) | set(REPOSITORY_CHECKS)
    reason = "over-ceiling" if len(ranked_tests) > MAX_SELECTED_TEST_FILES else "selected"
    left_to_ci = tuple(path for path in changed if not tests_by_path[path] or not tests_by_path[path] <= targets)
    return SelectionResult(tuple(sorted(targets)), reason, len(ranked_tests), left_to_ci)


# --- Git plumbing -------------------------------------------------------


class GitDiffUnavailable(Exception):
    """Raised when a git lookup the selection needs fails, so that no silent bad selection is made."""


def _run_git(args: list[str], *, failure: str, cwd: Path, run) -> str:
    try:
        result = run(
            ["git", *args], cwd=cwd, capture_output=True, text=True,
            timeout=_GIT_TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitDiffUnavailable(f"{failure}: git timed out after {_GIT_TIMEOUT_SECONDS:g}s") from exc
    except OSError as exc:
        raise GitDiffUnavailable(f"{failure}: {exc}") from exc
    if result.returncode != 0:
        cause = result.stderr.strip() or f"git exited {result.returncode}"
        raise GitDiffUnavailable(f"{failure}: {cause}")
    return result.stdout


def resolve_repo_root(*, cwd: Path, run=subprocess.run) -> Path:
    """Return the repo/worktree root containing cwd, or cwd itself if git
    can't resolve one (e.g. not a git checkout at all)."""
    try:
        output = _run_git(["rev-parse", "--show-toplevel"], failure="git rev-parse failed", cwd=cwd, run=run)
    except GitDiffUnavailable:
        return cwd
    return Path(output.strip()) if output.strip() else cwd


def compute_changed_paths(repo_root: Path, *, run=subprocess.run) -> list[str]:
    """Return the sorted union of every path changed on HEAD since
    diverging from origin/main plus every dirty or untracked working-tree
    path, relative to repo_root.

    Raises GitDiffUnavailable if any underlying git call fails. Most
    commonly: a detached HEAD with no origin remote configured, so
    origin/main can't be found.
    """
    merge_base_failure = "could not resolve merge-base against origin/main"
    merge_base = _run_git(
        ["merge-base", "HEAD", "origin/main"], failure=merge_base_failure, cwd=repo_root, run=run,
    ).strip()
    if not merge_base:
        raise GitDiffUnavailable(merge_base_failure)

    # --no-renames lists a rename as a deletion and an addition, so the old name still selects its tests.
    committed = _run_git(
        ["diff", "--no-renames", "--name-only", f"{merge_base}...HEAD"],
        failure="git diff against the merge-base failed", cwd=repo_root, run=run,
    )
    dirty = _run_git(
        ["diff", "--no-renames", "--name-only", "HEAD"],
        failure="git diff against HEAD failed", cwd=repo_root, run=run,
    )
    untracked = _run_git(
        ["ls-files", "--others", "--exclude-standard"],
        failure="git ls-files for untracked files failed", cwd=repo_root, run=run,
    )

    # git's default core.quotePath=true escapes non-ASCII path bytes in this
    # output, and _run_git does not override it. A non-ASCII changed path
    # therefore matches no test and is left to CI.
    changed = set(committed.splitlines()) | set(dirty.splitlines()) | set(untracked.splitlines())
    return sorted(path for path in changed if path)


def list_repo_files(repo_root: Path, *, run=subprocess.run) -> list[str]:
    """Return every tracked or untracked-and-unignored file that is on disk, relative to repo_root."""
    failure = "git ls-files for the repository's files failed"
    listed = _run_git(
        ["ls-files", "--cached", "--others", "--exclude-standard"], failure=failure, cwd=repo_root, run=run,
    )
    deleted = _run_git(["ls-files", "--deleted"], failure=failure, cwd=repo_root, run=run)
    return sorted(set(listed.splitlines()) - set(deleted.splitlines()) - {""})


# --- pytest invocation ----------------------------------------------------

# Below two workers, xdist's own per-worker spawn/IPC overhead outweighs
# any parallelism gained.
# A one-line change here if field data contradicts it.
_MIN_LOAD_AWARE_WORKERS = 2

# Discriminates pytest_subprocess_env's three outcomes, so callers don't have
# to infer which one occurred by re-inspecting the returned env dict.
WORKER_SIZING_ALREADY_SET = "already-set"
WORKER_SIZING_COMPUTED = "computed"
WORKER_SIZING_UNAVAILABLE = "unavailable"


def _resolve_pytest_executable() -> str:
    """Resolves pytest from the sys.executable sibling (e.g. .venv/bin/pytest)
    rather than trusting PATH, since this script is normally invoked with a
    venv-prefixed interpreter and that sibling is the environment actually
    running it. Falls back to a bare "pytest" lookup on PATH when no such
    sibling exists."""
    sibling = Path(sys.executable).with_name("pytest")
    return str(sibling) if sibling.exists() else "pytest"


def _cpu_budget() -> int:
    # Mirrors pytest-xdist's own `-n auto` count on the non-psutil path, so
    # an idle machine still gets exactly `-n auto`'s own worker count.
    try:
        from os import sched_getaffinity
    except ImportError:
        n = os.cpu_count()
    else:
        n = len(sched_getaffinity(0))
    return n if n else 1


def compute_worker_count(*, cpu_budget: int, load_one_minute: float, file_count: int) -> int:
    # Every xdist worker collects the whole selection at start-up, so file_count keeps a small run from starting one
    # per CPU.
    return max(
        min(_MIN_LOAD_AWARE_WORKERS, cpu_budget),
        min(cpu_budget, round(cpu_budget - load_one_minute), file_count),
    )


class WorkerSizingResult(NamedTuple):
    env: dict[str, str]
    outcome: str
    worker_count: int | None = None
    load_average: float | None = None


def pytest_subprocess_env(base_env: dict[str, str], *, file_count: int, getloadavg) -> WorkerSizingResult:
    """getloadavg has no default, since Python binds a default once at
    def-time -- a default of os.getloadavg would capture the pre-monkeypatch
    function and defeat tests that patch os.getloadavg after import.
    """
    if base_env.get(XDIST_WORKER_ENV_VAR):
        return WorkerSizingResult(dict(base_env), WORKER_SIZING_ALREADY_SET)
    try:
        load_one_minute = getloadavg()[0]
        outcome = WORKER_SIZING_COMPUTED
    except OSError:
        load_one_minute = None
        outcome = WORKER_SIZING_UNAVAILABLE
    workers = compute_worker_count(
        cpu_budget=_cpu_budget(),
        load_one_minute=0.0 if load_one_minute is None else load_one_minute,
        file_count=file_count,
    )
    env = {**base_env, XDIST_WORKER_ENV_VAR: str(workers)}
    return WorkerSizingResult(env, outcome, worker_count=workers, load_average=load_one_minute)


def run_pytest(
    pytest_argv: list[str], *, cwd: Path, run=subprocess.run, env: dict[str, str] | None = None,
) -> int:
    executable = _resolve_pytest_executable()
    result = run([executable, *pytest_argv], cwd=cwd, check=False, env=env)
    return result.returncode


def _pass_header(planned_pass: PytestPass) -> str:
    return f"select-tests: {planned_pass.name} pass: {shlex.join(planned_pass.added_options)}"


def _pass_summary(exit_codes: list[int], pass_seconds: list[float], merged_exit_code: int) -> str:
    parallel_summary = f"select-tests: parallel pass exited {exit_codes[0]} in {pass_seconds[0]:.1f}s"
    if len(exit_codes) == 1:
        return f"{parallel_summary}; serial pass skipped; exiting {merged_exit_code}"
    return (
        f"{parallel_summary}, serial pass exited {exit_codes[1]} in {pass_seconds[1]:.1f}s; "
        f"exiting {merged_exit_code}"
    )


def run_pass_plan(
    pass_plan: PassPlan, target_paths: list[str], *, repo_root: Path, env: dict[str, str],
) -> int:
    is_split = pass_plan.unsplit_reason is None
    if not is_split:
        print(f"select-tests: one pass, not split: {pass_plan.unsplit_reason}", file=sys.stderr)
    exit_codes: list[int] = []
    pass_seconds: list[float] = []
    for planned_pass in pass_plan.passes:
        if is_split:
            print(_pass_header(planned_pass), file=sys.stderr)
        started_at = time.monotonic()
        exit_codes.append(run_pytest([*target_paths, *planned_pass.pytest_args], cwd=repo_root, env=env))
        pass_seconds.append(time.monotonic() - started_at)
        if planned_pass.name == PARALLEL_PASS and skips_serial_pass(exit_codes[-1]):
            break
    merged_exit_code = merge_pass_exit_codes(exit_codes)
    if is_split:
        print(_pass_summary(exit_codes, pass_seconds, merged_exit_code), file=sys.stderr)
    return merged_exit_code


# --- Selection log ----------------------------------------------------------

SELECTION_LOG_FILENAME = ".test-selection-log.jsonl"

# Bounds one JSON line to well under one write() syscall's atomic-write size
# limit. An unbounded left_to_ci list could otherwise make two concurrent
# appends interleave instead of landing as separate atomic writes.
_LOGGED_PATHS_CAP = 20


def _append_log_line(fields: dict) -> None:
    """Appends one JSON line to <config-dir>/.test-selection-log.jsonl, gated by the
    off-by-default test_selection_tracking config key.

    Best-effort: swallows a log-append OSError, a config_dir() resolution
    ValueError, or a config-keys.psv truncation error from config_enabled()
    with one stderr warning, since a full disk, an unresolvable config dir,
    or a torn schema row must not turn into a failed test run.
    """
    try:
        if not config_enabled("test_selection_tracking"):
            return
        record = {"logged_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), **fields}
        log_path = config_dir() / SELECTION_LOG_FILENAME
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
    except (OSError, ValueError, ConfigSchemaEmptyError, ConfigSchemaRowTruncatedError) as exc:
        print(f"select-tests: could not record test selection to the log ({exc})", file=sys.stderr)


def record_selection(selection: SelectionResult, size_result: WorkerSizingResult | None = None, *, run_id: str) -> None:
    """Logs the selection outcome, before any pytest run, so that a killed run still leaves a line."""
    fields = {
        "run_id": run_id,
        "reason": selection.reason,
        "selected_file_count": selection.selected_file_count,
        "target_count": len(selection.target_paths),
        "left_to_ci": list(selection.left_to_ci[:_LOGGED_PATHS_CAP]),
    }
    if len(selection.left_to_ci) > _LOGGED_PATHS_CAP:
        fields["left_to_ci_truncated"] = True
    if size_result is not None and size_result.outcome == WORKER_SIZING_COMPUTED:
        fields["worker_count"] = size_result.worker_count
        fields["load_average"] = size_result.load_average
    _append_log_line(fields)


def record_duration(duration_seconds: float, *, run_id: str, exit_code: int | None) -> None:
    _append_log_line({"run_id": run_id, "duration_seconds": round(duration_seconds, 1), "exit_code": exit_code})


def _print_worker_sizing(size_result: WorkerSizingResult) -> None:
    if size_result.outcome == WORKER_SIZING_ALREADY_SET:
        message = f"{XDIST_WORKER_ENV_VAR} already set to {size_result.env[XDIST_WORKER_ENV_VAR]}; leaving it alone"
    elif size_result.outcome == WORKER_SIZING_COMPUTED:
        message = (
            f"{XDIST_WORKER_ENV_VAR}={size_result.worker_count} "
            f"(1-minute load average {size_result.load_average})"
        )
    else:
        message = (
            f"could not read the 1-minute load average; {XDIST_WORKER_ENV_VAR}={size_result.worker_count} "
            "from the CPU and file counts"
        )
    print(f"select-tests: {message}", file=sys.stderr)


def _caller_path_refusal(named_paths: list[str], *, repo_root: Path) -> str | None:
    for named_path in named_paths:
        if os.path.isdir(named_path):
            return (
                f"{os.path.relpath(named_path, repo_root)!r} names a directory, which would widen the run past the "
                "selection; name test files instead"
            )
        # pytest never sees a named path when nothing runs, so a mistyped one would otherwise exit 0.
        if named_path.endswith(".py") and not os.path.isfile(named_path):
            return (
                f"{os.path.relpath(named_path, repo_root)!r} names no file; a relative path is read from the "
                "repository root"
            )
    named_file_count = len({path for path in named_paths if os.path.isfile(path)})
    if named_file_count > MAX_SELECTED_TEST_FILES:
        return f"{named_file_count} files named, over the ceiling of {MAX_SELECTED_TEST_FILES}; name fewer"
    return None


def _drop_target_arguments(caller_args: list[str], target_paths: list[str], *, repo_root: Path) -> list[str]:
    """A caller's node id would narrow its target file, because pytest can collect only that node of a file it is also
    given whole."""
    target_files = {os.path.normpath(os.path.join(repo_root, path)) for path in target_paths}
    dropped_indexes = {
        index for index, path in indexed_path_arguments(caller_args)
        if os.path.normpath(os.path.join(repo_root, path)) in target_files
    }
    for index in sorted(dropped_indexes):
        print(
            f"select-tests: dropping {caller_args[index]!r}, since its file is selected and the whole file runs",
            file=sys.stderr,
        )
    kept_args = [argument for index, argument in enumerate(caller_args) if index not in dropped_indexes]
    # pytest rejects a trailing `--` that follows an option.
    if dropped_indexes and kept_args[-1:] == ["--"]:
        kept_args.pop()
    return kept_args


def main(argv: list[str] | None = None) -> int:
    passthrough_args = sys.argv[1:] if argv is None else argv
    repo_root = resolve_repo_root(cwd=Path.cwd())

    named_paths = [os.path.normpath(os.path.join(repo_root, path)) for path in path_arguments(passthrough_args)]
    refusal = _caller_path_refusal(named_paths, repo_root=repo_root)
    if refusal is not None:
        print(f"select-tests: {refusal}", file=sys.stderr)
        return ExitCode.USAGE_ERROR
    named_files = {path for path in named_paths if os.path.isfile(path)}

    try:
        changed_paths = compute_changed_paths(repo_root)
        selection = select_pytest_targets(changed_paths, repo_files=list_repo_files(repo_root), repo_root=repo_root)
    except GitDiffUnavailable as exc:
        print(f"select-tests: {exc}; running only the repository checks and any files you named", file=sys.stderr)
        selection = SelectionResult(tuple(sorted(REPOSITORY_CHECKS)), "git-unavailable")

    left_over_count = selection.selected_file_count - MAX_SELECTED_TEST_FILES
    if selection.reason == "over-ceiling":
        print(
            f"select-tests: {selection.selected_file_count} test files selected, over the ceiling of "
            f"{MAX_SELECTED_TEST_FILES}; running {MAX_SELECTED_TEST_FILES} and leaving {left_over_count} to CI",
            file=sys.stderr,
        )
    if selection.left_to_ci:
        print(f"select-tests: left to CI: {', '.join(selection.left_to_ci)}", file=sys.stderr)

    run_id = uuid.uuid4().hex
    target_paths = list(selection.target_paths)
    # pytest given no path argument collects the whole repository, so this return must precede every pytest call.
    # Only a named .py file counts, so an unlisted option's non-Python value cannot pass for one.
    named_python_files = sorted(path for path in named_files if path.endswith(".py"))
    if not target_paths and not named_python_files:
        print(f"select-tests: nothing to run ({selection.reason})", file=sys.stderr)
        record_selection(selection, run_id=run_id)
        return ExitCode.OK

    running = target_paths or [os.path.relpath(path, repo_root) for path in named_python_files]
    print(f"select-tests: running {', '.join(running)}", file=sys.stderr)
    pytest_passthrough = _drop_target_arguments(passthrough_args, target_paths, repo_root=repo_root)
    handed_files = {os.path.normpath(os.path.join(repo_root, path)) for path in target_paths} | named_files
    size_result = pytest_subprocess_env(dict(os.environ), file_count=len(handed_files), getloadavg=os.getloadavg)
    _print_worker_sizing(size_result)
    pass_plan = plan_passes(
        pytest_passthrough,
        auto_num_workers=size_result.env.get(XDIST_WORKER_ENV_VAR),
        scan_selection=lambda: scan_timing_marks(target_paths, pytest_passthrough, repo_root=repo_root),
    )
    record_selection(selection, size_result, run_id=run_id)
    started_at = time.monotonic()
    # Logged as null when the run raises instead of returning a status, as on Ctrl-C.
    recorded_exit_code = None
    try:
        exit_code = recorded_exit_code = run_pass_plan(pass_plan, target_paths, repo_root=repo_root, env=size_result.env)
    finally:
        record_duration(time.monotonic() - started_at, run_id=run_id, exit_code=recorded_exit_code)

    if selection.reason == "git-unavailable":
        exit_code = exit_code or _SELECTION_UNAVAILABLE_EXIT_CODE
        print(
            "select-tests: the selection could not be computed, so no test was selected for your changes; "
            f"exiting {exit_code}",
            file=sys.stderr,
        )
    elif selection.reason == "over-ceiling":
        print(
            f"select-tests: ran {MAX_SELECTED_TEST_FILES} of {selection.selected_file_count} selected test files; "
            f"{left_over_count} left to CI",
            file=sys.stderr,
        )
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
