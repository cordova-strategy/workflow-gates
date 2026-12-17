"""`check` removes the active-set entries whose recorded host has exited, and nothing else."""

from __future__ import annotations

import errno
import json
import os
import shutil
import subprocess
import sys
import types
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR

from . import _cursor_install_helpers as install_helpers
from ._cursor_gates_helpers import (
    ACCEPTED_PID_ROW_ENTRY_KEPT,
    ACTIVE_SET_DIR,
    AGENT_TOOLS_RECORD_KEY,
    ATTRIBUTE_START_LABEL,
    ATTRIBUTE_STOP_LABEL,
    CLASSIFY_LABEL,
    CODE_WRITER_TYPE,
    ENTRY_ABSENT,
    ENTRY_ADDED,
    ENTRY_BAD_KEYS,
    ENTRY_MALFORMED,
    ENTRY_PUBLISH_FAILED,
    ENTRY_REMOVED,
    ENTRY_TEMP_PREFIX,
    ENTRY_UNLINK_FAILED,
    FIRST_OVERFLOWING_PID,
    NO_PARENT_FLAG_TEXT,
    PARENT_ID,
    PLAN_WRITER_TYPE,
    ROOT_ID,
    SET_NOT_A_DIRECTORY_REPORT_TEXT,
    STALE_ENTRY_HEADING_TEXT,
    UNATTRIBUTED_HEADING_TEXT,
    UNREADABLE_ENTRY_REPORT_TEXT,
    _check,
    _only_notes,
    _seed,
    active_set_count_line,
    entry_file_name,
    gates_env,
    kill_probe_error,
    no_host_note_line,
    plant_entry,
    removed_note_line,
    set_dir,
    set_names,
    temporary_entry_note_line,
    temporary_entry_overflow_line,
    unattributed_count_line,
)
from ._cursor_install_helpers import REFUSED_FRONTMATTER, TOOL_MAP_DRIFT_FINDING, World, agent_file

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_identity_fixtures import PID_GRAMMAR_EDGE_TABLE  # noqa: E402 (the import needs the sys.path entry above)
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    adapter_under_empty_home,  # noqa: F401 (the `adapter` fixture)
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
world = install_helpers.world
fast_world = install_helpers.fast_world

LIVE_PID = 4242
DEAD_PID = 5151
AGENT_TOOLS_DRIFT_FINDING = (
    "finding: The allowlist table the agent files give differs from the one the install recorded, or the install recorded none. "
    "Quit Cursor, re-run `install` and relaunch."
)


def _plant_unreadable_sets(env, count: int) -> list[str]:
    """One set per conversation id, each holding one entry that does not parse. Returns the conversation ids."""
    parents = [f"conv-0000-4000-8000-{index}" for index in range(30, 30 + count)]
    for parent in parents:
        plant_entry(env, PLAN_WRITER_TYPE, "bad", parent_id=parent, raw=b"{not json")
    return parents


def _drop_plan_architect_from_the_recorded_table(world: World) -> None:
    record = world.install_record()
    del record[AGENT_TOOLS_RECORD_KEY]["plan-architect"]
    (world.record_dir / "install.json").write_text(json.dumps(record))


def _drop_the_recorded_table(world: World) -> None:
    record = world.install_record()
    del record[AGENT_TOOLS_RECORD_KEY]
    (world.record_dir / "install.json").write_text(json.dumps(record))


def _add_write_to_plan_architects_recorded_tools(world: World) -> None:
    """`plan-architect`'s `tools:` line omits Write (claude/.claude/agents/plan-architect.md)."""
    record = world.install_record()
    record[AGENT_TOOLS_RECORD_KEY]["plan-architect"].append("Write")
    (world.record_dir / "install.json").write_text(json.dumps(record))


def _record_plan_architects_tools_from_before_it_held_bash(world: World) -> None:
    """An install record older than `plan-architect`'s `Bash` grant, whose list is spelled out here, not derived from the
    agent file."""
    record = world.install_record()
    record[AGENT_TOOLS_RECORD_KEY]["plan-architect"] = ["Read", "Grep", "Glob", "Edit"]
    (world.record_dir / "install.json").write_text(json.dumps(record))


class KillRecorder:
    """An `os.kill` stand-in: it records the `(pid, signal)` arguments the caller passes."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def __call__(self, pid: int, signal: int) -> None:
        self.calls.append((pid, signal))


def _findings(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("finding: ")]


def _raise(name: str):
    def failing(path):
        code = getattr(errno, name)
        raise OSError(code, os.strerror(code), path)

    return failing


def _fail_for(
    adapter: types.ModuleType, monkeypatch: pytest.MonkeyPatch, seam: str, failing_path: str, errno_name: str = "EACCES"
) -> None:
    """Replaces the seam with one that raises `errno_name` for `failing_path` and runs the real step for any other path."""
    real = getattr(adapter, seam)
    monkeypatch.setattr(adapter, seam, lambda path: _raise(errno_name)(path) if path == failing_path else real(path))


def _fail_second_listing_of(adapter: types.ModuleType, monkeypatch: pytest.MonkeyPatch, failing_path: str) -> list[str]:
    """Replaces `list_names` with one that raises EACCES on the second listing of `failing_path` and lists the rest.
    Returns the list the replacement appends each listing of `failing_path` to."""
    real = adapter.list_names
    listings_of_failing_path: list[str] = []

    def list_names(path):
        if path == failing_path:
            listings_of_failing_path.append(path)
            if len(listings_of_failing_path) == 2:
                _raise("EACCES")(path)
        return real(path)

    monkeypatch.setattr(adapter, "list_names", list_names)
    return listings_of_failing_path


class TestCheckStateRemoval:
    def test_a_live_hosts_entries_are_kept_and_named(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(LIVE_PID))
        recorder = _seed(adapter, monkeypatch, {})
        _only_notes(_check(adapter, env), f"active set {PARENT_ID}: 1 entry(s) kept, their host is running")
        assert entry.exists()
        assert recorder.calls == [LIVE_PID]

    def test_signal_host_sends_signal_zero_to_the_pid_it_is_given(self, adapter, monkeypatch) -> None:
        """`check` takes the PID from an entry file, so a signal other than 0 would signal an arbitrary process."""
        kill = KillRecorder()
        monkeypatch.setattr(os, "kill", kill)

        adapter.signal_host(LIVE_PID)

        assert kill.calls == [(LIVE_PID, 0)]

    def test_a_real_probe_removes_the_entry_of_a_reaped_host_and_keeps_the_entry_of_a_live_one(
        self, tmp_path: Path, adapter
    ) -> None:
        reaped = subprocess.Popen([sys.executable, "-c", "pass"])
        reaped.wait()
        # A reused PID would make the reaped host look alive, so it fails here rather than in the assertions below.
        with pytest.raises(ProcessLookupError):
            os.kill(reaped.pid, 0)
        env = gates_env(tmp_path)
        dead = plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(reaped.pid))
        live = plant_entry(env, CODE_WRITER_TYPE, "live", host_pid=str(os.getpid()))

        report = _check(adapter, env)

        assert report.failures == []
        assert not dead.exists()
        assert live.exists()

    def test_a_set_whose_entries_name_a_dead_host_is_removed_entries_first(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        plant_entry(env, CODE_WRITER_TYPE, "b", host_pid=str(DEAD_PID))
        recorder = _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        _only_notes(_check(adapter, env), removed_note_line(2, 1))
        assert not set_dir(env).exists()
        assert recorder.calls == [DEAD_PID, DEAD_PID]

    def test_only_the_dead_hosts_entry_goes_and_the_other_names_stay_byte_for_byte(
        self, tmp_path: Path, adapter, monkeypatch
    ) -> None:
        env = gates_env(tmp_path)
        dead = plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(DEAD_PID))
        live = plant_entry(env, CODE_WRITER_TYPE, "live", host_pid=str(LIVE_PID))
        temporary = plant_entry(env, PLAN_WRITER_TYPE, "partial", name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")
        stray = set_dir(env) / "stray-name"
        stray.write_bytes(b"stray")
        before = {path.name: path.read_bytes() for path in (live, temporary, stray)}
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        _only_notes(
            _check(adapter, env), removed_note_line(1, 0), f"active set {PARENT_ID}: 1 entry(s) kept, their host is running"
        )
        assert not dead.exists()
        assert {path.name: path.read_bytes() for path in (live, temporary, stray)} == before

    def test_an_emptied_set_and_a_nested_parents_set_are_removed(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        set_dir(env, ROOT_ID).mkdir(parents=True)
        plant_entry(env, PLAN_WRITER_TYPE, "nested", host_pid=str(DEAD_PID))
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        _only_notes(_check(adapter, env), removed_note_line(1, 2))
        assert set_names(env) == []
        assert not set_dir(env, ROOT_ID).exists()
        assert not set_dir(env).exists()

    def test_a_second_dead_set_alone_is_removed_with_no_failure(self, tmp_path: Path, adapter, monkeypatch) -> None:
        """The control for the kept-and-reported cases below."""
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "dead-other", parent_id=ROOT_ID, host_pid=str(DEAD_PID))
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        assert _check(adapter, env).failures == []
        assert not set_dir(env, ROOT_ID).exists()

    @pytest.mark.parametrize(
        ("case", "cause_text"),
        [
            ("directory-entry", "EINVAL"),
            ("unlink-eacces", "EACCES"),
            ("rmdir-eacces", "EACCES"),
            ("rmdir-eacces-beside-a-temporary-file", "EACCES"),
            ("set-listing", "its listing failed (EACCES)"),
            ("file-for-set", SET_NOT_A_DIRECTORY_REPORT_TEXT),
            ("unparseable", UNREADABLE_ENTRY_REPORT_TEXT),
            ("bidi-type", UNREADABLE_ENTRY_REPORT_TEXT),
        ],
    )
    def test_a_kept_set_is_one_failure_naming_its_path_and_a_second_dead_set_is_still_removed(
        self, tmp_path: Path, adapter, monkeypatch, case: str, cause_text: str
    ) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "dead-other", parent_id=ROOT_ID, host_pid=str(DEAD_PID))
        kept = set_dir(env)
        kept.mkdir(parents=True)
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        if case == "directory-entry":
            (kept / entry_file_name("dir")).mkdir()
        elif case == "unlink-eacces":
            dead = plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(DEAD_PID))
            _fail_for(adapter, monkeypatch, "unlink_entry", str(dead))
        elif case == "rmdir-eacces":
            plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(DEAD_PID))
            _fail_for(adapter, monkeypatch, "remove_set_directory", str(kept))
        elif case == "rmdir-eacces-beside-a-temporary-file":
            # Only ENOTEMPTY and EEXIST read as a temporary-entry leftover, so another errno stays a failure beside a temporary
            # file.
            plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(DEAD_PID))
            plant_entry(env, PLAN_WRITER_TYPE, "partial", name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")
            _fail_for(adapter, monkeypatch, "remove_set_directory", str(kept))
        elif case == "set-listing":
            _fail_for(adapter, monkeypatch, "list_names", str(kept))
        elif case == "file-for-set":
            kept.rmdir()
            kept.write_text("not a directory\n")
        elif case == "bidi-type":
            # Valid JSON whose type the shim's grammar refuses: it reads as unreadable, so the dead host does not remove it.
            plant_entry(env, f"{PLAN_WRITER_TYPE}\N{RIGHT-TO-LEFT OVERRIDE}", "bidi", host_pid=str(DEAD_PID))
        else:
            plant_entry(env, PLAN_WRITER_TYPE, "bad", raw=b"{not json")

        report = _check(adapter, env)

        assert report.failures == [f"active set {kept}: kept, {cause_text}"]
        assert not any(PARENT_ID in note for note in report.notes), report.notes
        assert not set_dir(env, ROOT_ID).exists()

    def test_an_active_set_listing_failure_is_one_failure_naming_its_path(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        monkeypatch.setattr(adapter, "list_names", _raise("EACCES"))
        report = _check(adapter, env)
        assert report.failures == [f"active set: {env.state_dir / ACTIVE_SET_DIR} cannot be listed (EACCES)"]
        assert report.notes == []

    def test_a_temporary_entry_file_whose_second_listing_fails_is_not_noted_and_not_a_failure(
        self, tmp_path: Path, adapter, monkeypatch
    ) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(DEAD_PID))
        plant_entry(env, PLAN_WRITER_TYPE, "partial", name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        listings = _fail_second_listing_of(adapter, monkeypatch, str(set_dir(env)))

        _only_notes(_check(adapter, env), removed_note_line(1, 0))
        assert len(listings) == 2

    @pytest.mark.parametrize("removing", [False, True], ids=["status-prints-no-note", "check-prints-the-note"])
    def test_only_check_notes_a_set_holding_only_a_temporary_entry_file(self, tmp_path: Path, adapter, removing: bool) -> None:
        env = gates_env(tmp_path)
        temporary = plant_entry(env, PLAN_WRITER_TYPE, "partial", name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")

        report = adapter.walk_active_sets(str(env.state_dir), removing=removing)

        _only_notes(report, *([temporary_entry_note_line(PARENT_ID)] if removing else []))
        assert set_dir(env).is_dir()
        assert temporary.read_bytes() == b"partial"

    def test_a_temporary_entry_file_is_noted_when_rmdir_reports_eexist(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "partial", name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")
        _fail_for(adapter, monkeypatch, "remove_set_directory", str(set_dir(env)), errno_name="EEXIST")

        report = adapter.walk_active_sets(str(env.state_dir), removing=True)

        _only_notes(report, temporary_entry_note_line(PARENT_ID))

    @pytest.mark.parametrize("step", ["open", "unlink"])
    def test_an_already_removed_entry_prints_nothing(self, tmp_path: Path, adapter, monkeypatch, step: str) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        seam = {"open": "read_entry_bytes", "unlink": "unlink_entry"}[step]
        monkeypatch.setattr(adapter, seam, _raise("ENOENT"))
        _only_notes(_check(adapter, env))

    def test_an_already_removed_set_directory_is_not_counted_as_removed(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        monkeypatch.setattr(adapter, "remove_set_directory", _raise("ENOENT"))
        _only_notes(_check(adapter, env), removed_note_line(1, 0))

    @pytest.mark.parametrize("leftover", ["temporary-entry-file", "stray-name", "stray-name-rmdir-eexist"])
    def test_a_set_kept_only_by_a_temporary_entry_file_is_noted_once_and_no_other_leftover_is(
        self, tmp_path: Path, adapter, monkeypatch, leftover: str
    ) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "dead", host_pid=str(DEAD_PID))
        if leftover == "temporary-entry-file":
            kept = plant_entry(env, PLAN_WRITER_TYPE, "partial", name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")
        else:
            kept = set_dir(env) / "stray-name"
            kept.write_bytes(b"stray")
        if leftover == "stray-name-rmdir-eexist":
            _fail_for(adapter, monkeypatch, "remove_set_directory", str(set_dir(env)), errno_name="EEXIST")
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})

        report = _check(adapter, env)

        assert report.failures == []
        expected_notes = [removed_note_line(1, 0)]
        if leftover == "temporary-entry-file":
            expected_notes.append(temporary_entry_note_line(PARENT_ID))
        assert report.notes == expected_notes
        assert kept.exists()

    def test_status_removes_nothing_and_prints_no_removal_note(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        report = adapter.walk_active_sets(str(env.state_dir), removing=False)
        assert (report.removed_entries, report.removed_sets) == (0, 0)
        assert report.notes == [active_set_count_line(PARENT_ID, 1)]

    def test_two_conversations_on_one_host_are_handled_per_entry(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", parent_id=ROOT_ID, host_pid=str(DEAD_PID))
        kept = plant_entry(env, CODE_WRITER_TYPE, "b", host_pid=str(LIVE_PID))
        plant_entry(env, CODE_WRITER_TYPE, "c", host_pid=str(DEAD_PID))
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        _check(adapter, env)
        assert not set_dir(env, ROOT_ID).exists()
        assert set_names(env) == [kept.name]

    def test_a_permission_error_keeps_the_entry(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(LIVE_PID))
        recorder = _seed(adapter, monkeypatch, {LIVE_PID: PermissionError()})
        _only_notes(_check(adapter, env), f"active set {PARENT_ID}: 1 entry(s) kept, their host is running")
        assert entry.exists()
        assert recorder.calls == [LIVE_PID]

    def test_a_reused_pid_keeps_the_entry_and_status_counts_it(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        before = entry.read_bytes()
        _seed(adapter, monkeypatch, {})
        _only_notes(_check(adapter, env), f"active set {PARENT_ID}: 1 entry(s) kept, their host is running")
        assert entry.read_bytes() == before
        status = adapter.walk_active_sets(str(env.state_dir), removing=False)
        assert active_set_count_line(PARENT_ID, 1) in status.notes

    def test_status_leaves_out_an_empty_set_and_caps_the_per_set_lines(self, tmp_path: Path, adapter) -> None:
        env = gates_env(tmp_path)
        set_dir(env, ROOT_ID).mkdir(parents=True)
        shown = adapter.PRINT_SET_MAX_ENTRIES
        parents = [f"conv-0000-4000-8000-{index}" for index in range(30, 30 + shown + 2)]
        for parent in parents:
            plant_entry(env, PLAN_WRITER_TYPE, "a", parent_id=parent)

        notes = adapter.walk_active_sets(str(env.state_dir), removing=False).notes

        per_set = [note for note in notes if note.startswith("active set conv-")]
        assert per_set == [active_set_count_line(parent, 1) for parent in sorted(parents)[:shown]]
        assert "2 more active set(s) not shown" in notes
        assert not any(ROOT_ID in note for note in notes), notes

    def test_the_live_set_notes_of_a_check_cap_at_the_notes_cap_and_count_the_rest(
        self, tmp_path: Path, adapter, monkeypatch
    ) -> None:
        env = gates_env(tmp_path)
        shown = adapter.PRINT_SET_MAX_ENTRIES
        parents = [f"conv-0000-4000-8000-{index}" for index in range(30, 30 + shown + 2)]
        for parent in parents:
            plant_entry(env, PLAN_WRITER_TYPE, "a", parent_id=parent, host_pid=str(LIVE_PID))
        _seed(adapter, monkeypatch, {})

        notes = _check(adapter, env).notes

        assert notes == [
            *[f"active set {parent}: 1 entry(s) kept, their host is running" for parent in sorted(parents)[:shown]],
            "2 more active set(s) not shown",
        ]

    def test_the_temporary_entry_notes_of_a_check_cap_at_the_notes_cap_and_count_the_rest(
        self, tmp_path: Path, adapter, monkeypatch
    ) -> None:
        env = gates_env(tmp_path)
        shown = 20  # The notes cap, spelled out so a change to `PRINT_SET_MAX_ENTRIES` fails this row.
        parents = [f"conv-0000-4000-8000-{index}" for index in range(30, 30 + shown + 2)]
        for parent in parents:
            plant_entry(env, PLAN_WRITER_TYPE, "dead", parent_id=parent, host_pid=str(DEAD_PID))
            plant_entry(env, PLAN_WRITER_TYPE, "partial", parent_id=parent, name=ENTRY_TEMP_PREFIX + "1" * 32, raw=b"partial")
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})

        notes = _check(adapter, env).notes

        assert notes == [
            removed_note_line(shown + 2, 0),
            *[temporary_entry_note_line(parent) for parent in sorted(parents)[:shown]],
            temporary_entry_overflow_line(2),
        ]

    def test_the_failure_lines_cap_at_the_notes_cap_and_count_the_rest(self, tmp_path: Path, adapter) -> None:
        env = gates_env(tmp_path)
        shown = adapter.PRINT_SET_MAX_ENTRIES
        parents = _plant_unreadable_sets(env, shown + 2)

        report = adapter.walk_active_sets(str(env.state_dir), removing=False)

        assert len(report.failures) == shown + 2
        assert report.failure_lines == [
            *[f"active set {set_dir(env, parent)}: {UNREADABLE_ENTRY_REPORT_TEXT}" for parent in sorted(parents)[:shown]],
            "2 more active set failure(s) not shown",
        ]

    def test_failure_lines_at_exactly_the_cap_print_no_count_line(self, tmp_path: Path, adapter) -> None:
        env = gates_env(tmp_path)
        shown = adapter.PRINT_SET_MAX_ENTRIES
        _plant_unreadable_sets(env, shown)

        report = adapter.walk_active_sets(str(env.state_dir), removing=False)

        assert report.failure_lines == report.failures
        assert len(report.failure_lines) == shown

    def test_status_and_check_print_the_capped_failure_lines_and_one_count_line(self, fast_world: World) -> None:
        world = fast_world
        assert world.install().status == 0
        shown = world.adapter.PRINT_SET_MAX_ENTRIES
        _plant_unreadable_sets(world, shown + 2)

        status = world.run("status")
        check = world.run("check")

        assert status.out.count(f": {UNREADABLE_ENTRY_REPORT_TEXT}\n") == shown
        assert status.out.splitlines().count("2 more active set failure(s) not shown") == 1
        check_findings = _findings(check.out)
        assert len(check_findings) == shown + 1
        assert check_findings[-1].startswith("finding: 2 more active set failure(s) not shown. See the Recovery entry")

    @pytest.mark.parametrize("host_pid", [None, 4242, "-5"], ids=["absent", "json-number", "negative"])
    def test_an_entry_naming_no_usable_host_makes_no_kill_and_is_kept(
        self, tmp_path: Path, adapter, monkeypatch, host_pid: object
    ) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=host_pid)
        recorder = _seed(adapter, monkeypatch, {})
        _only_notes(_check(adapter, env), no_host_note_line(1, 1))
        assert entry.exists()
        assert recorder.calls == []

    def test_ten_sets_of_hostless_entries_print_one_line(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        for index in range(10):
            plant_entry(env, PLAN_WRITER_TYPE, "a", parent_id=f"conv-0000-4000-8000-{index:02d}")
        _seed(adapter, monkeypatch, {})
        _only_notes(_check(adapter, env), no_host_note_line(10, 10))

    @pytest.mark.parametrize("row", PID_GRAMMAR_EDGE_TABLE, ids=[row.row_id for row in PID_GRAMMAR_EDGE_TABLE])
    def test_the_host_read_applies_the_pid_grammar_edge_table(self, tmp_path: Path, adapter, monkeypatch, row) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=row.value)
        if row.accepted:
            recorder = _seed(adapter, monkeypatch, {int(row.value): kill_probe_error(int(row.value))})
        else:
            recorder = _seed(adapter, monkeypatch, {})
        _check(adapter, env)
        if row.accepted:
            assert recorder.calls == [int(row.value)]
            assert entry.exists() == ACCEPTED_PID_ROW_ENTRY_KEPT[row.row_id]
        else:
            assert recorder.calls == []
            assert entry.exists()

    # The PIDs are spelled out, not taken from `FIRST_OVERFLOWING_PID`, so a wrong helper constant fails a row.
    @pytest.mark.parametrize(
        ("host_pid", "entry_is_kept"),
        [(2**31 - 1, False), (2**31, True)],
        ids=["last-pid-that-fits-a-c-int", "first-pid-that-overflows-a-c-int"],
    )
    def test_the_host_read_keeps_an_entry_only_from_the_first_pid_that_overflows_a_c_int(
        self, tmp_path: Path, adapter, monkeypatch, host_pid: int, entry_is_kept: bool
    ) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(host_pid))
        recorder = _seed(adapter, monkeypatch, {host_pid: kill_probe_error(host_pid)})
        _check(adapter, env)
        assert recorder.calls == [host_pid]
        assert entry.exists() == entry_is_kept

    def test_a_real_kill_of_the_first_overflowing_pid_raises_the_overflow_error_the_probe_helper_stands_in_for(self) -> None:
        # The conversion to a C int fails before any syscall, so no signal is sent. Never pass a PID that fits.
        with pytest.raises(OverflowError) as raised:
            os.kill(FIRST_OVERFLOWING_PID, 0)

        assert type(kill_probe_error(FIRST_OVERFLOWING_PID)) is type(raised.value)

    @pytest.mark.parametrize("level", ["active-set", "set"])
    def test_a_linked_level_is_reported_and_nothing_under_it_is_removed(
        self, tmp_path: Path, adapter, monkeypatch, level: str
    ) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        linked = env.state_dir / ACTIVE_SET_DIR if level == "active-set" else set_dir(env)
        target = tmp_path / "link-target"
        linked.rename(target)
        linked.symlink_to(target)
        _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        failure = (
            f"active set: {linked} is not a real directory"
            if level == "active-set"
            else f"active set {linked}: kept, it is not a real directory"
        )
        report = _check(adapter, env)
        assert report.failures == [failure]
        assert report.notes == []
        assert len([path for path in target.rglob("*") if path.name == entry.name]) == 1
        assert linked.is_symlink()

    def test_the_malformed_start_count_takes_only_the_attribute_start_lines(self, adapter) -> None:
        """Another hook on subagentStart logs the same refusal for the same start, so counting it would count one start twice."""
        lines = [
            {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "out": "missing-key"},
            {"reg": "announce-branch-review-history", "ev": "subagentStart", "out": "missing-key"},
        ]
        flags = adapter.attribution_log_lines(lines)
        assert len(flags) == 1
        assert flags[0].startswith("flag: 1 subagentStart call(s) published no active-set entry (missing-key)")

    def test_the_start_flags_name_every_start_outcome_that_added_no_entry_and_none_that_did(self, adapter) -> None:
        """A start refused as malformed, cut off by its deadline or ended by a shim fault logs no `entry` token, and a start
        whose payload carried no parent still adds its entry. A refusal before the event is known, such as a payload that does
        not parse or a read that times out, logs no `ev`, so its line is counted by its label alone."""
        start = {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart"}
        before_the_event_is_known = {"reg": ATTRIBUTE_START_LABEL}
        lines = [
            {**start, "out": "attribution", "entry": ENTRY_ADDED},
            {**start, "out": "no-parent", "entry": ENTRY_ADDED},
            {**before_the_event_is_known, "out": "payload-malformed"},
            {**before_the_event_is_known, "out": "timeout"},
            {**start, "out": "shim-fault"},
            {**start, "out": "attribution", "entry": ENTRY_MALFORMED, "cause": "subagent_type:grammar"},
        ]
        heading = f'Recovery entry "{UNATTRIBUTED_HEADING_TEXT}" in docs/cursor-adapter.md'
        expected = [
            f"flag: 1 subagentStart call(s) published no active-set entry ({token}); see the {heading}"
            for token in (f"{ENTRY_MALFORMED} subagent_type:grammar", "payload-malformed", "shim-fault", "timeout")
        ]

        flags = adapter.attribution_log_lines(lines)

        assert flags[:-1] == expected
        assert flags[-1].startswith(f"flag: 1 subagentStart call(s) {NO_PARENT_FLAG_TEXT}")
        # Its control: the same outcomes under another registration's label change no flag.
        twin = {"reg": "announce-branch-review-history", "ev": "subagentStart"}
        control = [{**twin, "out": "payload-malformed"}, {**twin, "out": "timeout"}]
        assert adapter.attribution_log_lines([*lines, *control]) == flags

    def test_the_stop_flags_name_each_failure_token_once_and_the_counts_line_sets_removed_beside_found_none(
        self, adapter
    ) -> None:
        stop = {"reg": ATTRIBUTE_STOP_LABEL, "ev": "subagentStop"}
        before_the_event_is_known = {"reg": ATTRIBUTE_STOP_LABEL}
        lines = [
            {**stop, "entry": ENTRY_REMOVED},
            {**stop, "entry": ENTRY_REMOVED},
            {**stop, "entry": ENTRY_ABSENT},
            {**stop, "entry": ENTRY_BAD_KEYS, "cause": "subagent_id:empty"},
            {**stop, "entry": ENTRY_UNLINK_FAILED, "cause": "EACCES"},
            {**stop, "out": "missing-key"},
            {**stop, "out": "session-id-grammar"},
            {**before_the_event_is_known, "out": "timeout"},
            {**stop, "out": "shim-fault"},
        ]
        heading = f'Recovery entry "{STALE_ENTRY_HEADING_TEXT}" in docs/cursor-adapter.md'
        expected = [
            f"flag: 1 subagentStop call(s) could not remove an active-set entry ({token}), so that entry stays; see the {heading}"
            for token in (
                "bad-keys subagent_id:empty",
                "missing-key",
                "session-id-grammar",
                "shim-fault",
                "timeout",
                "unlink-failed EACCES",
            )
        ]
        expected.append(f"subagentStop calls: 2 removed an active-set entry, 1 found none; see the {heading}")

        flags = adapter.attribution_log_lines(lines)

        assert flags == expected
        # Its control: a subagentStop line under another registration's label changes no flag and no count.
        other_registration = {"reg": "announce-branch-review-history", "ev": "subagentStop"}
        control = [
            {**other_registration, "entry": ENTRY_BAD_KEYS, "cause": "subagent_id:empty"},
            {**other_registration, "out": "missing-key"},
        ]
        assert adapter.attribution_log_lines([*lines, *control]) == expected

    def test_a_stop_log_of_removed_and_found_none_stops_raises_no_flag(self, adapter) -> None:
        stop = {"reg": ATTRIBUTE_STOP_LABEL, "ev": "subagentStop"}
        lines = [{**stop, "entry": ENTRY_REMOVED}, {**stop, "entry": ENTRY_ABSENT}]

        flags = adapter.attribution_log_lines(lines)

        assert [flag for flag in flags if flag.startswith("flag:")] == []
        assert len(flags) == 1
        assert flags[0].startswith("subagentStop calls: 1 removed an active-set entry, 1 found none;")

    def test_the_stop_flags_take_the_start_flags_token_cap(self, adapter) -> None:
        shown = adapter.PRINT_SET_MAX_ENTRIES
        stop = {"reg": ATTRIBUTE_STOP_LABEL, "ev": "subagentStop", "entry": ENTRY_UNLINK_FAILED}
        lines = [{**stop, "cause": f"E{index:03d}"} for index in range(shown + 3)]

        flags = adapter.attribution_log_lines(lines)

        assert len([flag for flag in flags if flag.startswith("flag: ")]) == shown

    def test_the_unattributed_count_takes_only_the_classify_entrys_unattributed_denies(self, adapter) -> None:
        classify = {"reg": CLASSIFY_LABEL, "ev": "preToolUse"}
        lines = [
            {**classify, "out": "unattributed"},
            # An agent-keyed hook's entry logs its own line for the same call, which would count the call twice.
            {"reg": "deny-reviewer-tree-mutation", "ev": "preToolUse", "out": "unattributed"},
            {**classify, "out": "unattributed-pass"},
            {**classify, "out": "active-set-unreadable"},
            {**classify, "out": "stale-install"},
            {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_ADDED},
            {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_ADDED},
            {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_PUBLISH_FAILED, "cause": "ENOSPC"},
        ]

        line = adapter.unattributed_deny_count_line(lines)

        assert line == unattributed_count_line(1, 2)

    def test_the_unattributed_count_is_absent_when_no_call_was_denied_and_no_start_added_an_entry(self, adapter) -> None:
        classify = {"reg": CLASSIFY_LABEL, "ev": "preToolUse"}
        start = {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart"}
        quiet = [
            {**classify, "out": "unattributed-pass"},
            {**classify, "out": "stale-install"},
            {**start, "entry": ENTRY_PUBLISH_FAILED, "cause": "ENOSPC"},
        ]

        assert adapter.unattributed_deny_count_line(quiet) is None
        denied = adapter.unattributed_deny_count_line([*quiet, {**classify, "out": "unattributed"}])
        added = adapter.unattributed_deny_count_line([*quiet, {**start, "entry": ENTRY_ADDED}])
        assert (denied, added) == (unattributed_count_line(1, 0), unattributed_count_line(0, 1))

    def test_an_added_start_that_logs_a_walk_fault_cause_raises_no_flag_and_counts_as_added(self, adapter) -> None:
        """A host walk that faulted still published the entry, so the cause stays in the log and the reports read the line as an
        added start."""
        start = {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart"}
        lines = [{**start, "entry": ENTRY_ADDED, "cause": "EIO"}]

        flags = adapter.attribution_log_lines(lines)

        assert [flag for flag in flags if flag.startswith("flag:")] == []
        assert adapter.unattributed_deny_count_line(lines) == unattributed_count_line(0, 1)

    # --- the `check` and `status` commands ---

    # Each channel row runs against the clean-world control: an installed world whose `check` prints no finding and exits 0.

    @pytest.mark.parametrize("case", ["unparseable-entry", "file-for-set"])
    def test_check_and_status_report_an_unreadable_set_and_keep_it(self, fast_world: World, case: str) -> None:
        """The failure channel: a finding that repeats on every `check` while the entry stays."""
        world = fast_world
        assert world.install().status == 0
        control = world.run("check")
        assert (_findings(control.out), control.status) == ([], 0), control.out
        if case == "unparseable-entry":
            kept = plant_entry(world, PLAN_WRITER_TYPE, "bad", raw=b"{not json")
            cause_text = UNREADABLE_ENTRY_REPORT_TEXT
        else:
            kept = set_dir(world)
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_text("not a directory\n")
            cause_text = SET_NOT_A_DIRECTORY_REPORT_TEXT
        before = kept.read_bytes()
        finding = (
            f'finding: active set {set_dir(world)}: kept, {cause_text}. See the Recovery entry "{STALE_ENTRY_HEADING_TEXT}" '
            "in docs/cursor-adapter.md."
        )

        status = world.run("status")
        first = world.run("check")
        second = world.run("check")

        # `status` makes no keep decision, so its line does not say "kept".
        assert f"active set {set_dir(world)}: {cause_text}" in status.out.splitlines()
        for check in (first, second):
            assert (_findings(check.out), check.status) == ([finding], 1), check.out
        assert kept.read_bytes() == before

    def test_check_prints_a_live_hosts_entry_as_a_note_and_exits_0(self, fast_world: World, monkeypatch) -> None:
        """The note channel."""
        world = fast_world
        assert world.install().status == 0
        control = world.run("check")
        assert (_findings(control.out), control.status) == ([], 0), control.out
        plant_entry(world, PLAN_WRITER_TYPE, "live", host_pid=str(LIVE_PID))
        _seed(world.adapter, monkeypatch, {})

        result = world.run("check")

        assert f"note: active set {PARENT_ID}: 1 entry(s) kept, their host is running" in result.out.splitlines()
        assert (_findings(result.out), result.status) == ([], 0), result.out

    def test_check_prints_one_note_with_the_counts_it_removed(self, fast_world: World, monkeypatch) -> None:
        world = fast_world
        assert world.install().status == 0
        plant_entry(world, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        plant_entry(world, CODE_WRITER_TYPE, "b", host_pid=str(DEAD_PID))
        _seed(world.adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})

        result = world.run("check")

        assert result.out.splitlines().count(f"note: {removed_note_line(2, 1)}") == 1
        assert (_findings(result.out), result.status) == ([], 0), result.out

    @pytest.mark.parametrize(
        ("label", "entry", "noun"),
        [
            (ATTRIBUTE_START_LABEL, ENTRY_PUBLISH_FAILED, "subagentStart"),
            (ATTRIBUTE_STOP_LABEL, ENTRY_UNLINK_FAILED, "subagentStop"),
        ],
    )
    def test_the_attribution_flags_cap_at_the_notes_cap_and_count_the_rest(
        self, adapter, label: str, entry: str, noun: str
    ) -> None:
        shown = adapter.PRINT_SET_MAX_ENTRIES
        causes = [f"E{index:02d}" for index in range(shown + 2)]
        lines = [{"reg": label, "ev": noun, "entry": entry, "cause": cause} for cause in causes]

        flags = adapter.attribution_log_lines(lines)

        assert len(flags) == shown + 1
        for flag, cause in zip(flags[:shown], causes[:shown], strict=True):
            assert f"({entry} {cause})" in flag
        assert flags[shown] == f"2 more {noun} flag(s) not shown"

    @pytest.mark.parametrize(
        ("fields", "flag"),
        [
            (
                {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_MALFORMED, "cause": "subagent_type:empty"},
                f"flag: 1 subagentStart call(s) published no active-set entry ({ENTRY_MALFORMED} subagent_type:empty)",
            ),
            (
                {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_PUBLISH_FAILED, "cause": "ENOSPC"},
                f"flag: 1 subagentStart call(s) published no active-set entry ({ENTRY_PUBLISH_FAILED} ENOSPC)",
            ),
            (
                {"reg": ATTRIBUTE_STOP_LABEL, "ev": "subagentStop", "out": "missing-key"},
                "flag: 1 subagentStop call(s) could not remove an active-set entry (missing-key)",
            ),
            (
                {"reg": ATTRIBUTE_STOP_LABEL, "ev": "subagentStop", "entry": ENTRY_BAD_KEYS, "cause": "subagent_id:empty"},
                f"flag: 1 subagentStop call(s) could not remove an active-set entry ({ENTRY_BAD_KEYS} subagent_id:empty)",
            ),
            (
                {"reg": ATTRIBUTE_STOP_LABEL, "ev": "subagentStop", "entry": ENTRY_UNLINK_FAILED, "cause": "EACCES"},
                f"flag: 1 subagentStop call(s) could not remove an active-set entry ({ENTRY_UNLINK_FAILED} EACCES)",
            ),
        ],
        ids=[
            ENTRY_MALFORMED,
            ENTRY_PUBLISH_FAILED,
            "stop-missing-key",
            f"stop-{ENTRY_BAD_KEYS}",
            f"stop-{ENTRY_UNLINK_FAILED}",
        ],
    )
    def test_check_prints_an_attribute_flag_and_exits_0(self, fast_world: World, fields: dict, flag: str) -> None:
        """The flag channel: the log lines a flag counts outlive their cause, so a flag is never a finding. A stop's
        `unlink-failed` is one too, though `check` reports its own unlink failure as a finding."""
        world = fast_world
        assert world.install().status == 0
        control = world.run("check")
        assert (_findings(control.out), control.status) == ([], 0), control.out
        (world.state_dir / "shim.log").write_bytes(world.adapter.load_shim().format_log_line(fields))

        result = world.run("check")

        assert any(printed.startswith(flag) for printed in result.out.splitlines()), result.out
        assert (_findings(result.out), result.status) == ([], 0), result.out

    @pytest.mark.parametrize("shape", ["removed", "symlink"])
    def test_check_reports_a_missing_or_linked_state_dir_as_a_finding(self, fast_world: World, shape: str) -> None:
        world = fast_world
        assert world.install().status == 0
        control = world.run("check")
        assert (_findings(control.out), control.status) == ([], 0), control.out
        state_dir = world.state_dir
        if shape == "removed":
            shutil.rmtree(state_dir)
        else:
            target = world.tmp_path / "state-dir-target"
            state_dir.rename(target)
            state_dir.symlink_to(target)

        result = world.run("check")

        assert _findings(result.out) == [
            f"finding: The state directory {state_dir} is missing or not a real directory, so the shim publishes no "
            "active-set entry and a subagent's every call but Read and Grep meets the unattributed deny. Quit Cursor and "
            "re-run `install`, which creates the directory or names what to remove, then relaunch."
        ], result.out
        assert result.status == 1

    @pytest.mark.parametrize(
        "drift",
        [
            _drop_plan_architect_from_the_recorded_table,
            _drop_the_recorded_table,
            _add_write_to_plan_architects_recorded_tools,
            _record_plan_architects_tools_from_before_it_held_bash,
        ],
        ids=[
            "agent-missing-from-the-record",
            "record-holds-no-table",
            "agent-tools-differ-from-the-agent-file",
            "record-lacks-the-bash-the-agent-file-declares",
        ],
    )
    def test_check_reports_an_allowlist_table_that_differs_from_the_agent_files(
        self, fast_world: World, drift: Callable[[World], None]
    ) -> None:
        world = fast_world
        assert world.install().status == 0
        control = world.run("check")
        assert control.status == 0, control.out + control.err
        assert AGENT_TOOLS_DRIFT_FINDING not in control.out.splitlines()
        drift(world)

        result = world.run("check")

        assert [line for line in result.out.splitlines() if line.startswith("finding: ")] == [AGENT_TOOLS_DRIFT_FINDING]
        assert result.status == 1

    def test_check_keeps_its_findings_and_adds_one_when_the_active_set_check_raises(
        self, fast_world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world = fast_world
        assert world.install().status == 0
        _drop_plan_architect_from_the_recorded_table(world)
        monkeypatch.setattr(world.adapter, "read_log", _raise("EIO"))

        result = world.run("check")

        findings = [line for line in result.out.splitlines() if line.startswith("finding: ")]
        assert findings == [AGENT_TOOLS_DRIFT_FINDING, "finding: The active-set check failed (OSError)."], result.out
        assert result.status == 1

    def test_status_and_check_print_an_attribute_start_lines_flag(self, fast_world: World) -> None:
        world = fast_world
        assert world.install().status == 0
        shim = world.adapter.load_shim()
        line = {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "out": "no-parent"}
        (world.state_dir / "shim.log").write_bytes(shim.format_log_line(line))
        flag = f"flag: 1 subagentStart call(s) {NO_PARENT_FLAG_TEXT}"

        status = world.run("status").out
        check = world.run("check").out

        assert any(printed.startswith(flag) for printed in status.splitlines()), status
        assert any(printed.startswith(flag) for printed in check.splitlines()), check

    def test_status_alone_prints_the_unattributed_count_line_and_only_when_a_count_is_nonzero(self, fast_world: World) -> None:
        world = fast_world
        assert world.install().status == 0
        shim = world.adapter.load_shim()
        log = world.state_dir / "shim.log"
        failed_start = {"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_PUBLISH_FAILED}
        log.write_bytes(shim.format_log_line(failed_start))
        zero_counts = world.run("status").out
        log.write_bytes(
            shim.format_log_line({"reg": CLASSIFY_LABEL, "ev": "preToolUse", "out": "unattributed"})
            + shim.format_log_line({"reg": ATTRIBUTE_START_LABEL, "ev": "subagentStart", "entry": ENTRY_ADDED})
        )

        status = world.run("status").out
        check = world.run("check").out

        assert "unattributed-subagent denies" not in zero_counts
        assert unattributed_count_line(1, 1) in status.splitlines()
        assert "unattributed-subagent denies" not in check

    def test_an_unparseable_agent_file_is_a_comparison_failure_that_keeps_the_tool_map_finding(
        self, fast_world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world = fast_world
        assert world.install().status == 0
        record = world.install_record()
        record["tool_map"]["tools"]["Extra"] = {"claude": "Extra", "translation": "passthrough"}
        (world.record_dir / "install.json").write_text(json.dumps(record))
        tool_map_finding = f"finding: {TOOL_MAP_DRIFT_FINDING}"
        control = world.run("check")
        assert [line for line in control.out.splitlines() if line.startswith("finding: ")] == [tool_map_finding], control.out
        # The comparison reads the checkout's real agents directory, so the stand-in reads a copy with one broken file added.
        agents_copy = world.tmp_path / "agents"
        shutil.copytree(CLAUDE_DIR / "agents", agents_copy)
        (agents_copy / "no-frontmatter.md").write_text("An agent file with no frontmatter fences.\n")
        real_table = world.adapter.agent_tools_table
        monkeypatch.setattr(world.adapter, "agent_tools_table", lambda agents_directory: real_table(str(agents_copy)))

        result = world.run("check")

        findings = [line for line in result.out.splitlines() if line.startswith("finding: ")]
        assert len(findings) == 2, result.out
        assert findings[0] == tool_map_finding
        assert findings[1].startswith("finding: The comparison failed (AdapterError: "), result.out
        assert result.status == 1

    @pytest.mark.parametrize("surface", install_helpers.SURFACES)
    def test_a_refused_agent_file_under_a_deep_path_ends_its_finding_with_the_surfaces_fix_sentence(
        self, fast_world: World, monkeypatch: pytest.MonkeyPatch, surface: str
    ) -> None:
        """Each report cuts the refusal at PRINT_VALUE_MAX_CHARS, so the fix sentence after it must survive the cut."""
        world = fast_world
        assert world.install().status == 0
        deep_agents = world.tmp_path / ("a-deep-directory-" * 12) / "agents"
        deep_agents.mkdir(parents=True)
        refused = agent_file(deep_agents, "missing-name.md", REFUSED_FRONTMATTER["missing-name"])
        assert len(str(refused)) > world.adapter.PRINT_VALUE_MAX_CHARS
        real_table = world.adapter.agent_tools_table
        monkeypatch.setattr(world.adapter, "agent_tools_table", lambda agents_directory: real_table(str(deep_agents)))
        on_session_start = surface == install_helpers.HOOK_ENV_SURFACE
        engineer_fix_sentence = (
            "`install` prints the full refusal. Fix the agent file it names, then quit Cursor, re-run `install` and relaunch."
        )
        fix_sentence = world.adapter.AGENT_RESTORE_SENTENCE if on_session_start else engineer_fix_sentence

        result = install_helpers.run_surface(world, surface)

        failures = [line for line in result.out.splitlines() if "The comparison failed (AdapterError" in line]
        assert len(failures) == 1, result.out
        assert failures[0].endswith(fix_sentence)
