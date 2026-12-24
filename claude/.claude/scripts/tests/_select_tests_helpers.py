"""Loads select-tests.py, and holds the constants, subprocess fakes and main() stubs its test files share."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from _timing_split import TimingMarkScan
from pytest import ExitCode

from ._tree_helpers import _write_tree

_SCRIPT = Path(__file__).parent.parent / "select-tests.py"
_spec = importlib.util.spec_from_file_location("select_tests", _SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
sys.path.insert(0, str(_SCRIPT.parent))
_spec.loader.exec_module(_mod)

_SIZE_CHECK = "claude/.claude/tests/test_code_file_size.py"
_TICKET_CHECK = "claude/.claude/hooks/tests/test_ticket_reference_discipline.py"
_CHECKS = (_TICKET_CHECK, _SIZE_CHECK)

_SOURCE = "claude/.claude/scripts/mark-terminal.py"
_SOURCE_TEST = "claude/.claude/scripts/tests/test_mark_terminal.py"
# The pytest argv targets for a change to _SOURCE, in the sorted order the selector emits.
_SOURCE_TARGETS = [_TICKET_CHECK, _SOURCE_TEST, _SIZE_CHECK]
# The most selected test files that run.
_CEILING = 50
# The status a run exits with when the selection could not be computed and pytest passed.
_UNAVAILABLE_EXIT_STATUS = 3
_EMPTY_DIFF_MESSAGE = "select-tests: nothing to run (empty-diff)"
_LEFT_TO_CI_PREFIX = "select-tests: left to CI: "

_MARKED_FILE_STUB = "claude/.claude/scripts/tests/test_marked.py"


class _FakeCompletedProcess:
    def __init__(self, *, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _run_with_outcome(outcome):
    def fake_run(cmd, **kwargs):
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    return fake_run


def _case_test_files(count: int) -> list[str]:
    return [f"claude/.claude/scripts/tests/test_case_{index:02d}.py" for index in range(count)]


def _select(tmp_path: Path, files: dict[str, str], changed: list[str]):
    repo_files = _write_tree(tmp_path, files)
    return _mod.select_pytest_targets(changed, repo_files=repo_files, repo_root=tmp_path)


def _worker_sizing_line(workers: int, load_average: float) -> str:
    return f"select-tests: PYTEST_XDIST_AUTO_NUM_WORKERS={workers} (1-minute load average {load_average})"


def _enable_tracking(monkeypatch, config_dir: Path) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
    (config_dir / "claude-config.toml").write_text("test_selection_tracking = true\n")


def _logged_records(config_dir: Path) -> list[dict]:
    return [json.loads(line) for line in (config_dir / _mod.SELECTION_LOG_FILENAME).read_text().splitlines()]


def _patch_timing_scan(monkeypatch, *, marked_files=(_MARKED_FILE_STUB,)):
    """Replaces main()'s scan with a recording stub, so a test does not depend on where marks sit in its tree.
    Returns the list the stub appends each call's arguments to."""
    calls = []

    def fake_scan(target_paths, caller_args, *, repo_root):
        calls.append({"target_paths": list(target_paths), "caller_args": list(caller_args), "repo_root": repo_root})
        return TimingMarkScan(tuple(marked_files))

    monkeypatch.setattr(_mod, "scan_timing_marks", fake_scan)
    return calls


def _stub_main(monkeypatch, repo_root: Path, *, changed=(_SOURCE,), files=None, results=()):
    """Writes a tree under repo_root and points main() at it. run_pytest returns each of results in order, raising one
    that is an exception, and 0 once they run out. Returns the argvs run_pytest received."""
    repo_files = _write_tree(repo_root, {_SOURCE: "", _SOURCE_TEST: ""} if files is None else files)
    argvs: list[list[str]] = []
    remaining = list(results)

    def fake_run_pytest(pytest_argv, *, cwd, env):
        assert cwd == repo_root
        argvs.append(pytest_argv)
        result = remaining.pop(0) if remaining else ExitCode.OK
        if isinstance(result, BaseException):
            raise result
        return result

    monkeypatch.delenv(_mod.XDIST_WORKER_ENV_VAR, raising=False)
    # Sizes workers from a fixed CPU budget, so a one-CPU host does not collapse these runs to one pass.
    monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
    monkeypatch.setattr(_mod, "resolve_repo_root", lambda *, cwd: repo_root)
    monkeypatch.setattr(_mod, "compute_changed_paths", lambda root: list(changed))
    monkeypatch.setattr(_mod, "list_repo_files", lambda root: repo_files)
    monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
    return argvs


def _raise_git_unavailable(repo_root):
    raise _mod.GitDiffUnavailable("stub failure")
