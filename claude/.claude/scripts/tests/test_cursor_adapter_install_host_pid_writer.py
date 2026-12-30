"""`subagentStart` walks to the host process, stores its PID in the entry, and `check` reads that PID back."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR

from ._cursor_gates_helpers import (
    ACCEPTED_PID_ROW_ENTRY_KEPT,
    ACTIVE_SET_DIR,
    ENTRY_ADDED,
    ENTRY_FIELD_MAX_CHARS,
    ENTRY_HOST_KEY,
    ENTRY_ID_KEY,
    ENTRY_MALFORMED,
    ENTRY_PUBLISH_FAILED,
    ENTRY_TYPE_KEY,
    LONG_SUBAGENT_ID,
    PARENT_ID,
    PERMISSIVE_TYPE,
    PLAN_WRITER_TYPE,
    ROOT_ID,
    _check,
    _only_notes,
    _seed,
    assert_walk_fault_absorbed_silently,
    attribution_args,
    entry_file_name,
    gates_env,
    kill_probe_error,
    last_line,
    read_entry,
    removed_note_line,
    run_with_seams,
    set_dir,
    set_names,
    start_payload,
)
from ._cursor_shim_helpers import _run_fault_program, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_identity_fixtures import PID_GRAMMAR_EDGE_TABLE  # noqa: E402 (the import needs the sys.path entry above)
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    adapter_under_empty_home,  # noqa: F401 (the `adapter` fixture)
    read_log_lines,
)

ACCEPTED_PID_ROWS = tuple(row for row in PID_GRAMMAR_EDGE_TABLE if row.accepted)
OTHER_DEAD_PID = 6161


def _start_with_walk(env, tmp_path: Path, payload: dict, walk: dict) -> int:
    """Runs a subagentStart in a shim process whose `host_walk_pid` the `walk` seam replaces: `{"pid": <text or None>}`
    returns it, and `{"marker": <path>}` touches that file first. Returns the shim's exit status."""
    return run_with_seams(env, tmp_path, payload, attribution_args("start"), {"walk": walk}).returncode


class TestHostPidWriter:
    def test_a_found_host_is_stored_as_a_json_string_and_logged(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        walk_ran_marker = tmp_path / "walk-ran"
        assert _start_with_walk(env, tmp_path, start, {"pid": "4242", "marker": str(walk_ran_marker)}) == 0
        assert walk_ran_marker.exists()
        assert read_entry(env, LONG_SUBAGENT_ID)[ENTRY_HOST_KEY] == "4242"
        assert last_line(env)["hostwalk"] == "found"

    def test_no_host_found_publishes_the_two_keys_alone(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        _start_with_walk(env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE), {"pid": None})
        assert read_entry(env, LONG_SUBAGENT_ID) == {ENTRY_ID_KEY: LONG_SUBAGENT_ID, ENTRY_TYPE_KEY: PLAN_WRITER_TYPE}
        line = last_line(env)
        assert line["hostwalk"] == "not-found"
        assert "cause" not in line

    @pytest.mark.parametrize("row", ACCEPTED_PID_ROWS, ids=[row.row_id for row in ACCEPTED_PID_ROWS])
    def test_each_accepted_host_reaches_checks_host_read_as_one_signal_call(
        self, tmp_path: Path, adapter, monkeypatch, row
    ) -> None:
        env = gates_env(tmp_path)
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        _start_with_walk(env, tmp_path, start, {"pid": row.value})
        pid = int(row.value)
        recorder = _seed(adapter, monkeypatch, {pid: kill_probe_error(pid)})
        _check(adapter, env)
        assert recorder.calls == [pid]
        assert (set_dir(env) / entry_file_name(LONG_SUBAGENT_ID)).exists() == ACCEPTED_PID_ROW_ENTRY_KEPT[row.row_id]

    @pytest.mark.parametrize(
        "malformed",
        [
            {"subagent_type": ""},
            {"subagent_id": ""},
            {"conversation_id": "../x"},
            {"subagent_id": "a" * (ENTRY_FIELD_MAX_CHARS + 1)},
        ],
        ids=["empty-type", "empty-id", "conversation-id-grammar", "over-the-cap-id"],
    )
    def test_a_start_its_handler_finds_malformed_makes_no_walk(self, tmp_path: Path, malformed: dict) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        # The control start shows the walk seam fires, so the malformed run's absent marker means no walk.
        # The control has its own subagent id and marker, so it shares neither an entry nor a marker with the malformed run.
        control_marker = tmp_path / "control-walk-ran"
        control = start_payload(root, PLAN_WRITER_TYPE, "control")
        assert _start_with_walk(env, tmp_path, control, {"pid": "4242", "marker": str(control_marker)}) == 0
        assert control_marker.exists()
        malformed_marker = tmp_path / "malformed-walk-ran"
        walk = {"pid": "4242", "marker": str(malformed_marker)}
        _start_with_walk(env, tmp_path, {**start_payload(root, PLAN_WRITER_TYPE), **malformed}, walk)
        line = last_line(env)
        assert line["entry"] == ENTRY_MALFORMED
        assert not malformed_marker.exists()
        assert "hostwalk" not in line

    def test_a_walk_error_that_is_neither_oserror_nor_subprocess_error_is_a_shim_fault_and_publishes_nothing(
        self, tmp_path: Path
    ) -> None:
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        result, env = _run_fault_program(
            tmp_path, {"function": "run_wrapped_hook", "raise": "exception"}, start, attribution_args("start")
        )
        assert result.returncode == 1
        lines = read_log_lines(env)
        assert [(line["out"], line["fault"]) for line in lines] == [("shim-fault", "CanaryError")]
        assert all("entry" not in line and "hostwalk" not in line for line in lines)
        assert set_names(env) == []

    # The program's OSError carries errno EIO, and the shim logs a SubprocessError by its class name.
    @pytest.mark.parametrize(
        ("kind", "logged_cause"),
        [("oserror", "EIO"), ("subprocess-error", "SubprocessError")],
        ids=["oserror", "subprocess-error"],
    )
    def test_a_walk_that_fails_to_run_publishes_the_entry_without_a_host_and_logs_its_cause(
        self, tmp_path: Path, kind: str, logged_cause: str
    ) -> None:
        """A shim fault would leave the subagent with no entry, so it would deny every call but Read and Grep for its life."""
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        result, env = _run_fault_program(
            tmp_path, {"function": "run_wrapped_hook", "raise": kind}, start, attribution_args("start")
        )
        assert result.returncode == 0
        assert read_entry(env, LONG_SUBAGENT_ID) == {ENTRY_ID_KEY: LONG_SUBAGENT_ID, ENTRY_TYPE_KEY: PLAN_WRITER_TYPE}
        line = last_line(env)
        assert (line["entry"], line["hostwalk"], line["cause"]) == (ENTRY_ADDED, "not-found", logged_cause)
        assert_walk_fault_absorbed_silently(result, env, tmp_path, start)

    def test_a_walk_fault_and_a_publish_failure_log_the_publish_failure_as_the_cause(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        # A regular file where the set directory root belongs makes the real publish fail with ENOTDIR.
        (env.state_dir / ACTIVE_SET_DIR).write_text("not a directory\n")
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        result, _ = _run_fault_program(
            tmp_path, {"function": "run_wrapped_hook", "raise": "oserror"}, start, attribution_args("start"), env=env
        )
        assert result.returncode == 0
        line = last_line(env)
        assert (line["entry"], line["cause"], line["hostwalk"]) == (ENTRY_PUBLISH_FAILED, "ENOTDIR", "not-found")
        assert_walk_fault_absorbed_silently(result, env, tmp_path, start)

    def test_one_check_removes_both_sets_of_a_root_start_and_a_nested_start_under_different_parents(
        self, tmp_path: Path, adapter, monkeypatch
    ) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        walk = {"pid": str(OTHER_DEAD_PID)}
        _start_with_walk(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE), walk)
        nested = start_payload(root, PERMISSIVE_TYPE, "nested", conversation_id=ROOT_ID, parent_agent_id=PARENT_ID)
        _start_with_walk(env, tmp_path, nested, walk)
        assert set_names(env) and set_names(env, ROOT_ID)
        recorder = _seed(adapter, monkeypatch, {OTHER_DEAD_PID: ProcessLookupError()})
        _only_notes(_check(adapter, env), removed_note_line(2, 2))
        assert not set_dir(env).exists()
        assert not set_dir(env, ROOT_ID).exists()
        assert recorder.calls == [OTHER_DEAD_PID, OTHER_DEAD_PID]
