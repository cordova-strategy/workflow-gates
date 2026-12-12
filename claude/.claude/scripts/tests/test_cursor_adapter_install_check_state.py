"""`check` removes the active-set entries whose recorded host has exited, and nothing else (requirement 30). `install`
records the allowlist table from the agent files and refuses an entry whose script could not run."""

from __future__ import annotations

import errno
import json
import os
import re
import shutil
import sys
import types
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, plan_writer_agents
from validate_skill_structure import parse_frontmatter

from . import _cursor_install_helpers as install_helpers
from ._cursor_gates_helpers import (
    ACTIVE_SET_DIR,
    AGENT_TOOLS_RECORD_KEY,
    ATTRIBUTE_START_LABEL,
    ATTRIBUTE_STOP_LABEL,
    CLASSIFY_LABEL,
    CODE_WRITER_TYPE,
    ENTRY_ABSENT,
    ENTRY_ADDED,
    ENTRY_BAD_KEYS,
    ENTRY_HOST_KEY,
    ENTRY_ID_KEY,
    ENTRY_MALFORMED,
    ENTRY_PUBLISH_FAILED,
    ENTRY_REMOVED,
    ENTRY_TEMP_PREFIX,
    ENTRY_TYPE_KEY,
    ENTRY_UNLINK_FAILED,
    NO_PARENT_FLAG_TEXT,
    PARENT_ID,
    PERMISSIVE_TYPE,
    PLAN_WRITER_TYPE,
    ROOT_ID,
    SET_NOT_A_DIRECTORY_REPORT_TEXT,
    STALE_ENTRY_HEADING_TEXT,
    SUBAGENT_ID_C5,
    UNATTRIBUTED_HEADING_TEXT,
    UNREADABLE_ENTRY_REPORT_TEXT,
    active_set_count_line,
    attribution_args,
    entry_file_name,
    gates_env,
    last_line,
    no_host_note_line,
    plant_entry,
    read_entry,
    removed_note_line,
    set_dir,
    set_names,
    start_payload,
    unattributed_count_line,
)
from ._cursor_install_helpers import NOT_EXECUTABLE_FIX_SENTENCE, TOOL_MAP_DRIFT_FINDING, World
from ._cursor_shim_helpers import SHIM_MODULE, _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_identity_fixtures import PID_GRAMMAR_EDGE_TABLE  # noqa: E402
from hooks.tests._cursor_payloads import (  # noqa: E402
    adapter_under_empty_home,  # noqa: F401 (the `adapter` fixture)
    read_log_lines,
    shim_process_env,
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
world = install_helpers.world
fast_world = install_helpers.fast_world

ACCEPTED_PID_ROWS = tuple(row for row in PID_GRAMMAR_EDGE_TABLE if row.accepted)
LIVE_PID = 4242
DEAD_PID = 5151
OTHER_DEAD_PID = 6161
AGENT_TOOLS_DRIFT_FINDING = (
    "finding: The allowlist table the agent files give differs from the one the install recorded, or the install recorded none. "
    "Quit Cursor, re-run `install` and relaunch."
)
# Frontmatter the allowlist table reader refuses, each in one file named `<case>.md` beside a valid file named `a-valid.md`,
# which the reader takes first.
REFUSED_FRONTMATTER = {
    "missing-name": "tools: Read\n",
    "double-quoted-name": 'name: "quoted"\n',
    "single-quoted-tools": "name: quoted-tools\ntools: 'Read, Grep'\n",
    "flow-list-tools": "name: flow-list\ntools: [Read, Grep]\n",
    "inline-comment": "name: commented\ntools: Read, Grep # note\n",
    "repeated-key": "name: repeated\ntools: Read\ntools: Grep\n",
    "continued-value": "name: continued\ntools: Read\n  Grep\n",
    "empty-tools": "name: empty-tools\ntools:\n",
    "disallowed-tools": "name: disallowed\ndisallowedTools: Write\n",
    "disallowed-tools-beside-tools": "name: disallowed-beside\ntools: Read, Write\ndisallowedTools: Write\n",
    # A line the closed key grammar refuses, whatever key YAML would decode it to.
    "quoted-tools-key": 'name: quoted-key\n"tools": Read\n',
    "tagged-tools-key": "name: tagged-key\n!!str tools: Read\n",
    "name-outside-grammar": "name: has space\n",
    "duplicate-name": "name: valid\n",
}


def _agent_file(directory: Path, file_name: str, frontmatter: str) -> Path:
    directory.mkdir(exist_ok=True)
    path = directory / file_name
    path.write_text(f"---\n{frontmatter}---\nThe agent's body.\n")
    return path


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


class SignalRecorder:
    """An `os.kill` stand-in: it records each `(pid, signal)` call and raises the result seeded for that PID."""

    def __init__(self, results: dict[int, BaseException | None]) -> None:
        self.results = results
        self.calls: list[tuple[int, int]] = []

    def __call__(self, pid: int) -> None:
        self.calls.append((pid, 0))
        result = self.results.get(pid)
        if result is not None:
            raise result


def _seed(adapter: types.ModuleType, monkeypatch: pytest.MonkeyPatch, results: dict) -> SignalRecorder:
    recorder = SignalRecorder(results)
    monkeypatch.setattr(adapter, "signal_host", recorder)
    return recorder


def _check(adapter: types.ModuleType, env):
    """The walk's report as `check` takes it: its `failures` and `notes` fields."""
    return adapter.walk_active_sets(str(env.state_dir), removing=True)


def _only_notes(report, *notes: str) -> None:
    """The walk reports no failure, and its notes are exactly `notes`."""
    assert report.failures == []
    assert report.notes == list(notes)


def _findings(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("finding: ")]


def _raise(name: str):
    def failing(path):
        code = getattr(errno, name)
        raise OSError(code, os.strerror(code), path)

    return failing


def _fail_for(adapter: types.ModuleType, monkeypatch: pytest.MonkeyPatch, seam: str, failing_path: str) -> None:
    """Replaces the seam with one that raises EACCES for `failing_path` and runs the real step for any other path."""
    real = getattr(adapter, seam)
    monkeypatch.setattr(adapter, seam, lambda path: _raise("EACCES")(path) if path == failing_path else real(path))


class TestCheckStateRemoval:
    def test_a_live_hosts_entries_are_kept_and_named(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        entry = plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(LIVE_PID))
        recorder = _seed(adapter, monkeypatch, {})
        _only_notes(_check(adapter, env), f"active set {PARENT_ID}: 1 entry(s) kept, their host is running")
        assert entry.exists()
        assert recorder.calls == [(LIVE_PID, 0)]

    def test_a_set_whose_entries_name_a_dead_host_is_removed_entries_first(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "a", host_pid=str(DEAD_PID))
        plant_entry(env, CODE_WRITER_TYPE, "b", host_pid=str(DEAD_PID))
        recorder = _seed(adapter, monkeypatch, {DEAD_PID: ProcessLookupError()})
        _only_notes(_check(adapter, env), removed_note_line(2, 1))
        assert not set_dir(env).exists()
        assert recorder.calls == [(DEAD_PID, 0), (DEAD_PID, 0)]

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
        assert recorder.calls == [(LIVE_PID, 0)]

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
        if row.accepted and int(row.value) > 2**31:
            recorder = _seed(adapter, monkeypatch, {int(row.value): OverflowError()})
        else:
            recorder = _seed(adapter, monkeypatch, {int(row.value): ProcessLookupError()} if row.accepted else {})
        _check(adapter, env)
        if row.accepted:
            assert recorder.calls == [(int(row.value), 0)]
            assert entry.exists() == (int(row.value) > 2**31)
        else:
            assert recorder.calls == []
            assert entry.exists()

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
        """A twin hook on subagentStart logs the same refusal for the same start, so counting it would count one start twice."""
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
            # A twin entry logs its own line for the same call, which would count the call twice.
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

    def test_check_reports_an_allowlist_table_that_differs_from_the_agent_files(self, fast_world: World) -> None:
        world = fast_world
        assert world.install().status == 0
        control = world.run("check")
        assert control.status == 0, control.out + control.err
        assert AGENT_TOOLS_DRIFT_FINDING not in control.out.splitlines()
        _drop_plan_architect_from_the_recorded_table(world)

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
        refused = _agent_file(deep_agents, "missing-name.md", REFUSED_FRONTMATTER["missing-name"])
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


class WalkStandIn:
    """A `host_walk_pid` stand-in: it records each call and returns, or raises, its seeded result."""

    def __init__(self, result: str | BaseException | None) -> None:
        self.result = result
        self.calls = 0

    def __call__(self, record: dict, directory: str, deadline_at: float) -> str | None:
        self.calls += 1
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def _start_with_walk(monkeypatch: pytest.MonkeyPatch, env, tmp_path: Path, payload: dict, walk: WalkStandIn) -> int:
    """Runs a subagentStart through the loaded shim in this process, with `host_walk_pid` replaced on it, the seam
    test_cursor_adapter_shim_faults.py uses for `run_wrapped_hook`. Returns the shim's exit status."""
    monkeypatch.setattr(SHIM_MODULE, "host_walk_pid", walk)
    process_env = shim_process_env(env)
    for name in [name for name in os.environ if name not in process_env]:
        monkeypatch.delenv(name)
    for name, value in process_env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(_scratch(tmp_path))
    stdin_path = tmp_path / "start-stdin"
    stdin_path.write_text(json.dumps(payload))
    # The shim reads file descriptor 0 and writes file descriptor 1 directly, so the run gets its own pair.
    saved = (os.dup(0), os.dup(1))
    try:
        with stdin_path.open("rb") as stdin, (tmp_path / "start-stdout").open("wb") as stdout:
            os.dup2(stdin.fileno(), 0)
            os.dup2(stdout.fileno(), 1)
            return SHIM_MODULE.run(attribution_args("start"))
    finally:
        for descriptor, saved_descriptor in enumerate(saved):
            os.dup2(saved_descriptor, descriptor)
            os.close(saved_descriptor)


class TestHostPidWriter:
    def test_a_found_host_is_stored_as_a_json_string_and_logged(self, tmp_path: Path, monkeypatch) -> None:
        env = gates_env(tmp_path)
        walk = WalkStandIn("4242")
        assert _start_with_walk(monkeypatch, env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE), walk) == 0
        assert read_entry(env, SUBAGENT_ID_C5)[ENTRY_HOST_KEY] == "4242"
        assert last_line(env)["hostwalk"] == "found"
        assert walk.calls == 1

    def test_no_host_found_publishes_the_two_keys_alone(self, tmp_path: Path, monkeypatch) -> None:
        env = gates_env(tmp_path)
        walk = WalkStandIn(None)
        _start_with_walk(monkeypatch, env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE), walk)
        assert read_entry(env, SUBAGENT_ID_C5) == {ENTRY_ID_KEY: SUBAGENT_ID_C5, ENTRY_TYPE_KEY: PLAN_WRITER_TYPE}
        assert last_line(env)["hostwalk"] == "not-found"
        assert walk.calls == 1

    @pytest.mark.parametrize("row", ACCEPTED_PID_ROWS, ids=[row.row_id for row in ACCEPTED_PID_ROWS])
    def test_each_accepted_host_reaches_checks_host_read_as_one_signal_zero_call(
        self, tmp_path: Path, adapter, monkeypatch, row
    ) -> None:
        env = gates_env(tmp_path)
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        _start_with_walk(monkeypatch, env, tmp_path, start, WalkStandIn(row.value))
        pid = int(row.value)
        # os.kill raises OverflowError for a PID past the C int, as the ten-digit row's is.
        recorder = _seed(adapter, monkeypatch, {pid: OverflowError() if pid > 2**31 else ProcessLookupError()})
        _check(adapter, env)
        assert recorder.calls == [(pid, 0)]
        assert (set_dir(env) / entry_file_name(SUBAGENT_ID_C5)).exists() == (pid > 2**31)

    @pytest.mark.parametrize(
        "malformed",
        [{"subagent_type": ""}, {"subagent_id": ""}, {"conversation_id": "../x"}, {"subagent_id": "line\nbreak"}],
        ids=["empty-type", "empty-id", "conversation-id-grammar", "control-character-id"],
    )
    def test_a_start_its_handler_finds_malformed_makes_no_walk(self, tmp_path: Path, monkeypatch, malformed: dict) -> None:
        env = gates_env(tmp_path)
        walk = WalkStandIn("4242")
        _start_with_walk(monkeypatch, env, tmp_path, {**start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE), **malformed}, walk)
        assert last_line(env)["entry"] == ENTRY_MALFORMED
        assert walk.calls == 0

    def test_a_walk_that_raises_is_a_shim_fault_and_publishes_nothing(self, tmp_path: Path, monkeypatch) -> None:
        env = gates_env(tmp_path)
        start = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        assert _start_with_walk(monkeypatch, env, tmp_path, start, WalkStandIn(RuntimeError("walk stand-in"))) == 1
        lines = read_log_lines(env)
        assert [(line["out"], line["fault"]) for line in lines] == [("shim-fault", "RuntimeError")]
        assert all("entry" not in line and "hostwalk" not in line for line in lines)
        assert set_names(env) == []

    def test_the_join_a_root_and_a_nested_start_then_check_removes_both_sets(self, tmp_path: Path, adapter, monkeypatch) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        walk = WalkStandIn(str(OTHER_DEAD_PID))
        _start_with_walk(monkeypatch, env, tmp_path, start_payload(root, PLAN_WRITER_TYPE), walk)
        nested = start_payload(root, PERMISSIVE_TYPE, "nested", conversation_id=ROOT_ID, parent_agent_id=PARENT_ID)
        _start_with_walk(monkeypatch, env, tmp_path, nested, walk)
        assert set_names(env) and set_names(env, ROOT_ID)
        recorder = _seed(adapter, monkeypatch, {OTHER_DEAD_PID: ProcessLookupError()})
        _only_notes(_check(adapter, env), removed_note_line(2, 2))
        assert not set_dir(env).exists()
        assert not set_dir(env, ROOT_ID).exists()
        assert recorder.calls == [(OTHER_DEAD_PID, 0), (OTHER_DEAD_PID, 0)]


class TestAgentToolsTable:
    """`install` reads the allowlist table from the agent files, and a value it would misread refuses the install."""

    def test_a_comma_list_with_whitespace_reads_as_its_trimmed_names(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        _agent_file(agents, "spaced.md", "name: spaced\ntools:  Read ,Grep,  Bash  \n")
        assert adapter.agent_tools_table(str(agents)) == {"spaced": ["Read", "Grep", "Bash"]}

    def test_a_file_with_no_tools_line_maps_to_none_and_a_file_not_ending_in_md_is_not_read(
        self, tmp_path: Path, adapter
    ) -> None:
        agents = tmp_path / "agents"
        _agent_file(agents, "open.md", "name: open\ndescription: An agent with no tools line.\n")
        (agents / "notes.txt").write_text('---\nname: "never read"\n---\n')
        assert adapter.agent_tools_table(str(agents)) == {"open": None}

    @pytest.mark.parametrize("case", list(REFUSED_FRONTMATTER))
    def test_a_value_the_reader_would_misread_refuses_naming_its_file(self, tmp_path: Path, adapter, case: str) -> None:
        agents = tmp_path / "agents"
        _agent_file(agents, "a-valid.md", "name: valid\ntools: Read\n")
        refused = _agent_file(agents, f"{case}.md", REFUSED_FRONTMATTER[case])
        with pytest.raises(adapter.AdapterError) as raised:
            adapter.agent_tools_table(str(agents))
        assert str(refused) in str(raised.value)

    def test_a_directory_with_no_agent_file_refuses_rather_than_recording_an_empty_table(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        agents.mkdir()
        (agents / "notes.txt").write_text("not an agent file\n")
        with pytest.raises(adapter.AdapterError, match="holds no agent `.md` file"):
            adapter.agent_tools_table(str(agents))

    def test_an_agent_file_that_cannot_be_read_refuses_naming_it(self, tmp_path: Path, adapter) -> None:
        agents = tmp_path / "agents"
        _agent_file(agents, "a-valid.md", "name: valid\ntools: Read\n")
        unreadable = agents / "directory.md"
        unreadable.mkdir()
        with pytest.raises(adapter.AdapterError, match="cannot be read") as raised:
            adapter.agent_tools_table(str(agents))
        assert str(unreadable) in str(raised.value)

    def test_install_records_plan_architects_tools_line_as_its_list(self, fast_world: World) -> None:
        world = fast_world
        assert world.install().status == 0
        # Spelled out from the `tools:` line of claude/.claude/agents/plan-architect.md.
        assert world.install_record()[AGENT_TOOLS_RECORD_KEY]["plan-architect"] == ["Read", "Grep", "Glob", "Edit"]

    def test_the_table_equals_a_strict_yaml_read_of_every_agent_files_name_and_tools(self, adapter) -> None:
        agents = CLAUDE_DIR / "agents"
        expected = {}
        for path in sorted(agents.glob("*.md")):
            frontmatter = parse_frontmatter(path)
            tools = frontmatter.get("tools")
            expected[frontmatter["name"]] = None if tools is None else [tool.strip() for tool in tools.split(",") if tool.strip()]
        assert expected
        assert adapter.agent_tools_table(str(agents)) == expected

    def test_every_agent_whose_list_holds_edit_and_not_write_is_a_plan_writer(self, adapter) -> None:
        """A tripwire: the gate's one Write class lets such an agent create a file under Cursor, and only the plan-writer
        twin backstops that. A new such agent outside the roster fails here until the engineer decides its backstop."""
        table = adapter.agent_tools_table(str(CLAUDE_DIR / "agents"))
        edit_without_write = {name for name, tools in table.items() if tools and "Edit" in tools and "Write" not in tools}
        assert edit_without_write, "no agent lists Edit without Write, so the roster check below would pass vacuously"
        assert edit_without_write <= set(plan_writer_agents())


class TestPrerequisites:
    def test_the_agent_tools_gate_refuses_the_install_while_it_is_missing_or_not_executable(self, adapter) -> None:
        emitted = adapter.generate_entries(python_path="/p", registrations=[], listed_keys=set())
        for runtime_file in (adapter.stow_shim_path(), adapter.stow_adapter_path()):
            Path(runtime_file).parent.mkdir(parents=True, exist_ok=True)
            Path(runtime_file).write_text("")
        gate = Path(adapter.stow_agent_tools_gate_path())

        assert adapter.missing_prerequisites(emitted) == [(str(gate), "is missing")]
        stow_fix_sentence = (
            "Run `./install.sh` from the claude-config checkout, which stows it under the bare ~/.claude, or restore the file."
        )
        with pytest.raises(
            adapter.AdapterError,
            match=re.escape(f"{gate} is missing, so an entry the install would write could not run. {stow_fix_sentence}"),
        ):
            adapter.check_prerequisites(emitted)
        gate.write_text("#!/bin/sh\n")
        gate.chmod(0o644)
        assert adapter.missing_prerequisites(emitted) == [(str(gate), "is not executable")]
        with pytest.raises(
            adapter.AdapterError,
            match=re.escape(
                f"{gate} is not executable, so an entry the install would write could not run. {NOT_EXECUTABLE_FIX_SENTENCE}"
            ),
        ):
            adapter.check_prerequisites(emitted)
        gate.chmod(0o755)
        assert adapter.missing_prerequisites(emitted) == []
