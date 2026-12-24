"""select-tests.py's selection log: one line before pytest and one after it, sharing a run id."""
from __future__ import annotations

import os
import threading
from datetime import datetime
from pathlib import Path

import pytest
from pytest import ExitCode

from ._select_tests_helpers import (
    _CHECKS,
    _SOURCE,
    _enable_tracking,
    _logged_records,
    _mod,
    _patch_timing_scan,
    _raise_git_unavailable,
    _stub_main,
    _worker_sizing_line,
)

_RUN_ID = "run-1"


class TestMainSelectionLog:
    @pytest.mark.parametrize(
        ("pytest_outcome", "logged_exit_code"),
        [(ExitCode.OK, 0), (ExitCode.TESTS_FAILED, 1), (KeyboardInterrupt(), None)],
        ids=["completed", "failed", "interrupted"],
    )
    def test_a_line_precedes_pytest_and_a_second_records_its_duration_and_exit_status(
        self, monkeypatch, tmp_path, pytest_outcome, logged_exit_code,
    ):
        _stub_main(monkeypatch, tmp_path)
        _enable_tracking(monkeypatch, tmp_path)
        clock = [100.0]
        monkeypatch.setattr(_mod.time, "monotonic", lambda: clock[0])
        records_at_pytest_start = []

        def fake_run_pytest(pytest_argv, *, cwd, env):
            records_at_pytest_start.extend(_logged_records(tmp_path))
            clock[0] += 7.5
            if isinstance(pytest_outcome, BaseException):
                raise pytest_outcome
            return pytest_outcome

        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)

        if isinstance(pytest_outcome, BaseException):
            with pytest.raises(KeyboardInterrupt):
                _mod.main([])
        else:
            _mod.main([])

        before, after = _logged_records(tmp_path)
        assert records_at_pytest_start == [before]
        assert before["selected_file_count"] == 1
        assert before["target_count"] == 3
        assert "duration_seconds" not in before
        assert after["duration_seconds"] == 7.5
        assert after["exit_code"] == logged_exit_code
        assert before["run_id"] == after["run_id"]

    def test_two_invocations_get_different_run_ids(self, monkeypatch, tmp_path):
        _stub_main(monkeypatch, tmp_path)
        _enable_tracking(monkeypatch, tmp_path)

        _mod.main([])
        _mod.main([])

        assert len({record["run_id"] for record in _logged_records(tmp_path)}) == 2

    def test_a_run_that_calls_no_pytest_logs_one_line(self, monkeypatch, tmp_path):
        _stub_main(monkeypatch, tmp_path, changed=())
        _enable_tracking(monkeypatch, tmp_path)

        _mod.main([])

        (record,) = _logged_records(tmp_path)
        assert record["reason"] == "empty-diff"

    def test_the_git_unavailable_run_logs_its_reason(self, monkeypatch, tmp_path):
        _stub_main(monkeypatch, tmp_path, changed=(_SOURCE,))
        _enable_tracking(monkeypatch, tmp_path)
        monkeypatch.setattr(_mod, "compute_changed_paths", _raise_git_unavailable)

        _mod.main([])

        before, _after = _logged_records(tmp_path)
        assert before["reason"] == "git-unavailable"

    def test_computed_worker_sizing_reaches_the_persisted_log_matching_stderr(self, monkeypatch, tmp_path, capsys):
        _stub_main(monkeypatch, tmp_path)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))
        _enable_tracking(monkeypatch, tmp_path)
        _patch_timing_scan(monkeypatch, marked_files=())

        _mod.main(["-k", "foo"])

        # Three targets bound the count below the 6 that cpu_budget=8 and load=2.0 allow.
        assert _worker_sizing_line(3, 2.0) in capsys.readouterr().err
        record = _logged_records(tmp_path)[0]
        assert record["worker_count"] == 3
        assert record["load_average"] == 2.0


class TestRecordSelection:
    """Tests `record_selection` and `record_duration`'s gating, field shape, and best-effort failure handling."""

    def test_nothing_written_when_key_resolves_false(self, monkeypatch, tmp_path):
        """Default resolution (no claude-config.toml at all) is the
        schema's off-by-default value -- no file must be created."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))

        _mod.record_selection(_mod.SelectionResult((), "empty-diff"), run_id=_RUN_ID)
        _mod.record_duration(1.0, run_id=_RUN_ID, exit_code=ExitCode.OK)

        assert not (tmp_path / _mod.SELECTION_LOG_FILENAME).exists()

    def test_appends_one_line_with_the_documented_fields_when_enabled(self, monkeypatch, tmp_path):
        _enable_tracking(monkeypatch, tmp_path)
        selection = _mod.SelectionResult(_CHECKS, "over-ceiling", 51, ("some/path.py",))

        _mod.record_selection(selection, run_id=_RUN_ID)

        (record,) = _logged_records(tmp_path)
        assert record["run_id"] == _RUN_ID
        assert record["reason"] == "over-ceiling"
        assert record["selected_file_count"] == 51
        assert record["target_count"] == 2
        assert record["left_to_ci"] == ["some/path.py"]
        # Parses as real ISO 8601, not merely non-empty -- matches
        # .permission-prompt-log.jsonl's own logged_at field name and format.
        datetime.fromisoformat(record["logged_at"].replace("Z", "+00:00"))

    def test_the_duration_line_carries_the_run_id_the_rounded_duration_and_the_exit_status(
        self, monkeypatch, tmp_path,
    ):
        _enable_tracking(monkeypatch, tmp_path)

        _mod.record_duration(3.04, run_id=_RUN_ID, exit_code=-9)

        (record,) = _logged_records(tmp_path)
        assert record["run_id"] == _RUN_ID
        assert record["duration_seconds"] == 3.0
        assert record["exit_code"] == -9
        datetime.fromisoformat(record["logged_at"].replace("Z", "+00:00"))

    @pytest.mark.parametrize(
        ("size_result", "expect_present"),
        [
            pytest.param(None, False, id="nothing-to-run"),
            pytest.param(
                _mod.WorkerSizingResult({"PATH": "/usr/bin"}, _mod.WORKER_SIZING_ALREADY_SET),
                False, id="already-set",
            ),
            pytest.param(
                _mod.WorkerSizingResult({"PATH": "/usr/bin"}, _mod.WORKER_SIZING_UNAVAILABLE, worker_count=4),
                False, id="unavailable",
            ),
            pytest.param(
                _mod.WorkerSizingResult(
                    {"PATH": "/usr/bin"}, _mod.WORKER_SIZING_COMPUTED, worker_count=4, load_average=1.5,
                ),
                True, id="computed",
            ),
        ],
    )
    def test_worker_sizing_fields_present_only_when_outcome_is_computed(
        self, monkeypatch, tmp_path, size_result, expect_present,
    ):
        _enable_tracking(monkeypatch, tmp_path)

        _mod.record_selection(_mod.SelectionResult(_CHECKS, "selected"), size_result, run_id=_RUN_ID)

        record = _logged_records(tmp_path)[0]
        assert ("worker_count" in record) is expect_present
        assert ("load_average" in record) is expect_present
        if expect_present:
            assert record["worker_count"] == 4
            assert record["load_average"] == 1.5

    @pytest.mark.parametrize(("path_count", "truncated"), [(20, False), (25, True)], ids=["at-cap", "over-cap"])
    def test_left_to_ci_is_capped_at_twenty_paths_and_flagged_only_when_cut(
        self, monkeypatch, tmp_path, path_count, truncated,
    ):
        _enable_tracking(monkeypatch, tmp_path)
        paths = tuple(f"unmatched-{index}.txt" for index in range(path_count))

        _mod.record_selection(_mod.SelectionResult(_CHECKS, "selected", 0, paths), run_id=_RUN_ID)

        record = _logged_records(tmp_path)[0]
        assert record["left_to_ci"] == list(paths[:20])
        assert ("left_to_ci_truncated" in record) is truncated

    def test_oserror_on_append_is_swallowed_with_one_stderr_warning(
        self, monkeypatch, tmp_path, capsys,
    ):
        """config_dir is monkeypatched only on select-tests.py's own
        reference. config_enabled is a separate binding of the same
        underlying function, so it still resolves normally against the
        real tmp_path -- isolating the OSError to the log-append step
        rather than the config-enabled read."""
        _enable_tracking(monkeypatch, tmp_path)
        not_a_directory = tmp_path / "not-a-directory"
        not_a_directory.write_text("")
        monkeypatch.setattr(_mod, "config_dir", lambda: not_a_directory)

        _mod.record_selection(_mod.SelectionResult((), "empty-diff"), run_id=_RUN_ID)  # must not raise

        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line]
        assert len(stderr_lines) == 1
        assert "select-tests: could not record test selection" in stderr_lines[0]

    def test_valueerror_on_config_dir_call_is_swallowed_with_one_stderr_warning(
        self, monkeypatch, tmp_path, capsys,
    ):
        """config_enabled's own internal config_dir() call succeeds normally
        here, since tracking is enabled via the real tmp_path. Its
        ValueError short-circuit therefore never fires. Only select-tests.py's
        own second config_dir() call is monkeypatched to raise, exercising the
        except clause's ValueError arm rather than the already-covered
        OSError arm above."""
        _enable_tracking(monkeypatch, tmp_path)

        def _raise_value_error() -> Path:
            raise ValueError("stub config-dir resolution failure")

        monkeypatch.setattr(_mod, "config_dir", _raise_value_error)

        _mod.record_selection(_mod.SelectionResult((), "empty-diff"), run_id=_RUN_ID)  # must not raise

        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line]
        assert len(stderr_lines) == 1
        assert "select-tests: could not record test selection" in stderr_lines[0]

    def test_config_dir_fully_unresolvable_returns_silently_with_no_log_and_no_stderr(
        self, monkeypatch, capsys,
    ):
        """Unlike the ValueError test above, `config_dir()` is left
        unmonkeypatched: with `CLAUDE_CONFIG_DIR` and `HOME` both unset, its
        real resolution fails and `config_enabled()` returns `None` instead
        of raising. The `if not config_enabled(...): return` gate therefore
        fires silently, with nothing caught and nothing printed. A regression
        that skipped the gate would still reach the second `config_dir()`
        call for `log_path`, which raises the same unresolvable-environment
        error and is caught and printed. The empty-stderr assertion below is
        therefore sufficient proof the log-append step was never reached,
        with no need for a `Path.open` spy."""
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        monkeypatch.delenv("HOME", raising=False)

        _mod.record_selection(_mod.SelectionResult((), "empty-diff"), run_id=_RUN_ID)  # must not raise

        assert capsys.readouterr().err == ""

    @pytest.mark.parametrize(
        "schema_error",
        [_mod.ConfigSchemaEmptyError, _mod.ConfigSchemaRowTruncatedError],
    )
    def test_config_schema_error_from_config_enabled_is_swallowed_with_one_stderr_warning(
        self, monkeypatch, tmp_path, capsys, schema_error,
    ):
        """config_enabled() runs unconditionally, before the tracking gate
        itself is known. A torn config-keys.psv -- mid-write truncation or
        an interrupted stow-relink/git pull -- must not turn every
        select-tests.py invocation into an uncaught crash, including runs
        where test_selection_tracking was never turned on."""
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))

        def _raise_schema_error(key: str) -> bool:
            raise schema_error(key)

        monkeypatch.setattr(_mod, "config_enabled", _raise_schema_error)

        _mod.record_selection(_mod.SelectionResult((), "empty-diff"), run_id=_RUN_ID)  # must not raise

        stderr_lines = [line for line in capsys.readouterr().err.splitlines() if line]
        assert len(stderr_lines) == 1
        assert "select-tests: could not record test selection" in stderr_lines[0]

    @pytest.mark.parametrize(
        "path_template",
        [
            pytest.param("concurrent-{thread:02d}-{path:02d}.py", id="short-paths"),
            pytest.param(
                "claude/.claude/scripts/tests/fixtures/near-cap-payload-thread-{thread:02d}-path-{path:02d}.py",
                id="near-cap-payload",
            ),
        ],
    )
    def test_concurrent_calls_append_valid_non_interleaved_json_lines(self, monkeypatch, tmp_path, path_template):
        """N threads calling record_selection against one shared log file
        must each land as a distinct, fully-parseable JSON line -- the
        property _LOGGED_PATHS_CAP's own comment cites.

        Relies on the local filesystem's O_APPEND same-write atomicity,
        which network and overlay filesystem mounts don't all guarantee."""
        _enable_tracking(monkeypatch, tmp_path)
        thread_count = 20

        def _paths_for_thread(thread: int) -> tuple[str, ...]:
            return tuple(path_template.format(thread=thread, path=path) for path in range(20))

        def _record(thread: int) -> None:
            _mod.record_selection(
                _mod.SelectionResult(_CHECKS, "selected", 0, _paths_for_thread(thread)), run_id=_RUN_ID,
            )

        threads = [threading.Thread(target=_record, args=(index,)) for index in range(thread_count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        records = _logged_records(tmp_path)  # raises if a raced write corrupted a line
        assert len(records) == thread_count
        seen_paths = {path for record in records for path in record["left_to_ci"]}
        assert seen_paths == {path for index in range(thread_count) for path in _paths_for_thread(index)}
