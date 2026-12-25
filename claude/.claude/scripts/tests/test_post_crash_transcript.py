import json
from datetime import datetime

import _post_crash_transcript as _reader
import pytest
from helpers import transcript_line

from ._post_crash_helpers import (
    _DEFAULT_BRANCH,
    _DEFAULT_CWD,
    _KEPT_NEIGHBOUR_CODE_POINTS,
    _bridge,
    _cwd_record,
    _digits_beyond_int_conversion_limit,
    _located,
    _meta_record,
    _prompt,
    _record,
    _subagent_path,
    _title,
    _too_deeply_nested_json,
    _transcript_path,
    _workflow_agent_path,
    _write_dated_transcript,
    _write_transcript,
)


def _epoch(timestamp: str) -> float:
    return datetime.fromisoformat(timestamp).timestamp()


def _facts_of(tmp_path, records: list[dict], *subagent_record_lists: list[dict]) -> _reader.ConversationFacts:
    main = _write_transcript(tmp_path / "s1.jsonl", records)
    subagents = [
        _write_transcript(_subagent_path(main, f"agent-{index}"), subagent_records)
        for index, subagent_records in enumerate(subagent_record_lists)
    ]
    return _reader.read_conversation_facts([main], subagents)


# ---------------------------------------------------------------------------
# Head reader
# ---------------------------------------------------------------------------

def test_read_transcript_head_finds_cwd_after_leading_records(tmp_path):
    path = _write_transcript(tmp_path / "s1.jsonl", [
        _meta_record("s1"),
        {"type": "user", "isMeta": True},
        _cwd_record("/tmp/proj", branch="feature-x", session_id="s1"),
    ])
    has_record, cwd, branch, _ts = _reader._read_transcript_head(path)
    assert has_record is True
    assert cwd == "/tmp/proj"
    assert branch == "feature-x"


def test_read_transcript_head_finds_a_first_cwd_that_follows_many_records(tmp_path):
    records = [_meta_record("s1")] + [{"type": "assistant", "n": i} for i in range(200)]
    records.append(_cwd_record("/tmp/proj", session_id="s1"))
    path = _write_transcript(tmp_path / "s1.jsonl", records)
    assert _reader._read_transcript_head(path)[1] == "/tmp/proj"


def test_read_transcript_head_transcript_without_any_cwd_reports_none(tmp_path):
    path = _write_transcript(tmp_path / "s1.jsonl", [_meta_record("s1"), {"type": "assistant"}])
    assert _reader._read_transcript_head(path) == (True, None, None, None)


def test_read_transcript_head_zero_byte_file_has_no_record(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_text("")
    assert _reader._read_transcript_head(path) == (False, None, None, None)


def test_read_transcript_head_all_malformed_lines_has_no_record(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_text("{not json\n" * 5)
    assert _reader._read_transcript_head(path)[0] is False


def test_read_transcript_head_non_dict_json_line_does_not_crash(tmp_path):
    """A line that's valid JSON but not an object (e.g. a bare number) must
    not crash on the `"cwd" in rec` membership check."""
    path = tmp_path / "s1.jsonl"
    path.write_text("42\n" + json.dumps(_cwd_record("/tmp/proj", session_id="s1")) + "\n")
    has_record, cwd, _branch, _ts = _reader._read_transcript_head(path)
    assert has_record is True
    assert cwd == "/tmp/proj"


def test_read_transcript_head_takes_the_first_cwd_bearing_record(tmp_path):
    path = _write_transcript(tmp_path / "s1.jsonl", [
        _cwd_record("/tmp/first", branch="first-branch", ts="2024-01-01T00:00:00Z", session_id="s1"),
        _cwd_record("/tmp/second", branch="second-branch", ts="2024-02-02T00:00:00Z", session_id="s1"),
    ])
    assert _reader._read_transcript_head(path) == (True, "/tmp/first", "first-branch", "2024-01-01T00:00:00Z")


def test_read_transcript_head_only_non_utf8_line_has_no_record(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_bytes(b'{"type": "meta", "note": "\xff\xfe"}\n')
    assert _reader._read_transcript_head(path) == (False, None, None, None)


def test_read_transcript_head_non_utf8_line_costs_only_that_line(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_bytes(b'{"note":"\xff"}\n' + transcript_line(_cwd_record("/tmp/proj")).encode() + b"\n")
    assert _reader._read_transcript_head(path)[1] == "/tmp/proj"


def test_read_transcript_head_too_deeply_nested_line_costs_only_that_line(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_text(_too_deeply_nested_json() + "\n" + transcript_line(_cwd_record("/tmp/proj")) + "\n")
    assert _reader._read_transcript_head(path)[1] == "/tmp/proj"


def test_both_readers_decode_raw_utf8_in_a_directory_and_a_title(tmp_path):
    """JSON.stringify leaves non-ASCII text unescaped, unlike transcript_line."""
    path = tmp_path / "s1.jsonl"
    path.write_bytes(
        '{"type":"attachment","cwd":"/work/dépôt","gitBranch":"main"}\n'
        '{"type":"custom-title","customTitle":"Corrigé ✓"}\n'.encode()
    )
    assert _reader._read_transcript_head(path)[1] == "/work/dépôt"
    facts = _reader.read_conversation_facts([path], [])
    assert (facts.name, facts.branches) == ("Corrigé ✓", [("/work/dépôt", "main")])


def test_read_transcript_head_oversized_integer_literal_skips_the_record_not_crash(tmp_path):
    """json.loads raises ValueError (not JSONDecodeError) for an integer literal
    past int()'s conversion limit; the next record must still be read."""
    transcript_path = tmp_path / "s-oversized.jsonl"
    oversized_line = '{"pid": ' + _digits_beyond_int_conversion_limit() + "}"
    cwd_line = json.dumps(_cwd_record(str(tmp_path), branch="feature", session_id="s-oversized"))
    transcript_path.write_text(oversized_line + "\n" + cwd_line + "\n")
    any_parsed, cwd, git_branch, _timestamp = _reader._read_transcript_head(transcript_path)
    assert any_parsed is True
    assert cwd == str(tmp_path)
    assert git_branch == "feature"


def test_read_transcript_head_only_oversized_integer_literals_reports_nothing_parsed(tmp_path):
    transcript_path = tmp_path / "s-oversized-only.jsonl"
    transcript_path.write_text('{"pid": ' + _digits_beyond_int_conversion_limit() + "}\n")
    any_parsed, cwd, _git_branch, _timestamp = _reader._read_transcript_head(transcript_path)
    assert any_parsed is False
    assert cwd is None


# ---------------------------------------------------------------------------
# Corpus scan
# ---------------------------------------------------------------------------

def test_scan_transcripts_main_file_present_sets_has_main_true(tmp_path):
    config_dir_path = tmp_path / "config"
    _write_transcript(
        _transcript_path(config_dir_path, "s1"), [_meta_record("s1"), _cwd_record("/tmp/proj", session_id="s1")],
    )
    transcripts, _cwds, _files = _reader._scan_transcripts([config_dir_path])
    assert transcripts["s1"].has_main is True
    assert transcripts["s1"].cwd == "/tmp/proj"


def test_scan_transcripts_subagent_only_session_has_main_false(tmp_path):
    config_dir_path = tmp_path / "config"
    _write_transcript(_subagent_path(_transcript_path(config_dir_path, "parent-id")), [
        _meta_record("agent-1"), _cwd_record("/tmp/proj/nested", session_id="agent-1"),
    ])
    transcripts, cwds, _files = _reader._scan_transcripts([config_dir_path])
    assert transcripts["parent-id"].has_main is False
    assert transcripts["parent-id"].subagent_count == 1
    assert "/tmp/proj/nested" in cwds


def test_scan_transcripts_harvests_cwd_from_both_main_and_subagent_files(tmp_path):
    config_dir_path = tmp_path / "config"
    main = _write_transcript(
        _transcript_path(config_dir_path, "s1"),
        [_meta_record("s1"), _cwd_record("/tmp/parent-proj", session_id="s1")],
    )
    _write_transcript(_subagent_path(main), [
        _meta_record("agent-1"), _cwd_record("/tmp/nested-worktree", session_id="agent-1"),
    ])
    _transcripts, cwds, _files = _reader._scan_transcripts([config_dir_path])
    assert {"/tmp/parent-proj", "/tmp/nested-worktree"} <= cwds


def test_scan_transcripts_lists_files_that_hold_no_parseable_record(tmp_path):
    config_dir_path = tmp_path / "config"
    main = _transcript_path(config_dir_path, "s1")
    subagent = _subagent_path(main)
    subagent.parent.mkdir(parents=True)
    main.write_text("{torn")
    subagent.write_text("{torn")
    transcripts, _cwds, files = _reader._scan_transcripts([config_dir_path])
    assert transcripts == {}
    root = config_dir_path.resolve()
    assert (files["s1"].mains, files["s1"].subagents) == ([(main, root)], [(subagent, root)])


def test_scan_transcripts_lists_every_main_transcript_of_a_session_with_its_config_dir(tmp_path):
    first_root, second_root = tmp_path / "first", tmp_path / "second"
    mains = [
        _write_transcript(_transcript_path(root, "s1", project=project), [_cwd_record("/tmp/proj")])
        for root, project in ((first_root, "p1"), (first_root, "p2"), (second_root, "p1"))
    ]
    _transcripts, _cwds, files = _reader._scan_transcripts([first_root, second_root])
    roots = [first_root.resolve(), first_root.resolve(), second_root.resolve()]
    assert files["s1"].mains == list(zip(mains, roots, strict=True))


def test_scan_transcripts_lists_every_subagent_transcript_of_a_session(tmp_path):
    config_dir_path = tmp_path / "config"
    main = _transcript_path(config_dir_path, "s1")
    subagents = [
        _write_transcript(_subagent_path(main, f"agent-{index}"), [_cwd_record("/tmp/proj")])
        for index in (1, 2)
    ]
    _transcripts, _cwds, files = _reader._scan_transcripts([config_dir_path])
    root = config_dir_path.resolve()
    assert files["s1"].subagents == [(path, root) for path in subagents]


def test_scan_transcripts_lists_a_workflow_agent_transcript_for_the_facts_pass_only(tmp_path):
    config_dir_path = tmp_path / "config"
    main = _write_dated_transcript(_transcript_path(config_dir_path, "s1"), [_cwd_record("/tmp/main")], 100.0)
    direct = _write_dated_transcript(_subagent_path(main), [_cwd_record("/tmp/direct")], 200.0)
    workflow = _write_dated_transcript(_workflow_agent_path(main, "agent-2"), [_cwd_record("/tmp/workflow")], 300.0)
    # A workflow directory also holds a journal, which is not a transcript.
    _write_dated_transcript(workflow.parent / "journal.jsonl", [_cwd_record("/tmp/journal")], 400.0)
    transcripts, cwds, files = _reader._scan_transcripts([config_dir_path])
    root = config_dir_path.resolve()
    assert files["s1"].subagents == [(direct, root), (workflow, root)]
    assert cwds == {"/tmp/main", "/tmp/direct"}
    assert transcripts["s1"].subagent_count == 1
    assert transcripts["s1"].last_activity == 200.0


def test_scan_transcripts_numeric_timestamp_on_the_first_cwd_record_does_not_crash(tmp_path):
    config_dir_path = tmp_path / "config"
    _write_transcript(_transcript_path(config_dir_path, "s1"), [{"cwd": "/tmp/proj", "timestamp": 12}])
    transcripts, _cwds, _files = _reader._scan_transcripts([config_dir_path])
    assert transcripts["s1"].first_seen_ts is None
    assert transcripts["s1"].cwd == "/tmp/proj"


def test_scan_transcripts_hostile_bytes_in_session_id_still_merges_main_and_subagent(tmp_path):
    """The main-loop jsonl.stem and the subagent-loop parent directory name
    are sanitized identically — a session id with control/escape bytes must
    still key to one merged TranscriptInfo, not split into two because one
    site sanitized and the other didn't."""
    hostile_id = "s1\x1b]0;pwned\x07"
    config_dir_path = tmp_path / "config"
    main = _write_transcript(_transcript_path(config_dir_path, hostile_id), [
        _meta_record(hostile_id), _cwd_record("/tmp/parent-proj", session_id=hostile_id),
    ])
    _write_transcript(_subagent_path(main), [
        _meta_record("agent-1"), _cwd_record("/tmp/nested-worktree", session_id="agent-1"),
    ])
    transcripts, _cwds, _files = _reader._scan_transcripts([config_dir_path])
    sanitized_id = "s1]0;pwned"
    assert list(transcripts.keys()) == [sanitized_id]
    assert transcripts[sanitized_id].has_main is True
    assert transcripts[sanitized_id].subagent_count == 1


def test_max_optional_float_both_known_returns_the_larger():
    assert _reader._max_optional_float(100.0, 200.0) == 200.0


def test_max_optional_float_one_none_returns_the_known_value():
    assert _reader._max_optional_float(None, 200.0) == 200.0
    assert _reader._max_optional_float(100.0, None) == 100.0


def test_max_optional_float_both_none_returns_none():
    assert _reader._max_optional_float(None, None) is None


# ---------------------------------------------------------------------------
# Conversation facts: name and Remote Control id
# ---------------------------------------------------------------------------

_CUSTOM = _title("custom-title", "customTitle", "Custom")
_AGENT = _title("agent-name", "agentName", "Agent")
_AI = _title("ai-title", "aiTitle", "Generated")


@pytest.mark.parametrize(
    ("records", "expected_name"),
    [
        ([_AI, _AGENT, _CUSTOM], "Custom"),
        ([_CUSTOM, _AGENT, _AI], "Custom"),
        ([_AI, _AGENT], "Agent"),
        ([_AGENT, _AI], "Agent"),
        ([_AI], "Generated"),
        ([_CUSTOM, _title("custom-title", "customTitle", "Renamed")], "Renamed"),
        ([_CUSTOM, _title("custom-title", "customTitle", "")], "Custom"),
        ([_CUSTOM, _title("custom-title", "customTitle", "\x1b\x85\u202e\u2066")], "Custom"),
        ([_located()], None),
    ],
)
def test_facts_name_follows_title_precedence(tmp_path, records, expected_name):
    assert _facts_of(tmp_path, records).name == expected_name


@pytest.mark.parametrize(
    ("written_ids", "expected_id"),
    [
        (["x", "y", "x"], "x"),
        (["x", "y"], "y"),
        (["x", ""], "x"),
        (["x", None], "x"),
        ([""], None),
        ([], None),
    ],
)
def test_facts_remote_control_id_is_the_last_non_empty_one_written(tmp_path, written_ids, expected_id):
    records = [_located(), *(_bridge(value) for value in written_ids)]
    assert _facts_of(tmp_path, records).remote_control_id == expected_id


def test_facts_withholds_a_cwd_holding_control_characters_or_surrogates_and_strips_them_elsewhere(tmp_path):
    hostile = "a\x1b\x07\ud83db"
    facts = _facts_of(tmp_path, [
        _title("custom-title", "customTitle", hostile),
        _bridge(hostile),
        _located(cwd=f"/work/{hostile}", branch=hostile),
    ])
    assert facts.name == "ab"
    assert facts.remote_control_id == "ab"
    assert facts.branches == [(None, "ab")]


def test_facts_strips_c1_and_bidi_controls_from_the_name_only(tmp_path):
    controls = "\x80\x9f\u061c\u200e\u200f\u202a\u202e\u2066\u2069"
    value = f"a{controls}b{_KEPT_NEIGHBOUR_CODE_POINTS}"
    facts = _facts_of(tmp_path, [
        _title("custom-title", "customTitle", value),
        _bridge(value),
        _located(cwd=f"/work/{value}", branch=value),
    ])
    assert facts.name == f"ab{_KEPT_NEIGHBOUR_CODE_POINTS}"
    assert facts.remote_control_id == value
    assert facts.branches == [(f"/work/{value}", value)]


# ---------------------------------------------------------------------------
# Conversation facts: branches
# ---------------------------------------------------------------------------

def test_facts_branches_are_distinct_pairs_in_first_seen_order_main_before_subagents(tmp_path):
    facts = _facts_of(
        tmp_path,
        [_located(branch="one"), _located(branch="two"), _located(branch="one"), _located(cwd="/work/other", branch="one")],
        [_located(branch="sub-only"), _located(branch="two")],
        [_located(branch="sub-first"), _located(branch="sub-switched")],
    )
    assert facts.branches == [
        (_DEFAULT_CWD, "one"), (_DEFAULT_CWD, "two"), ("/work/other", "one"),
        (_DEFAULT_CWD, "sub-only"), (_DEFAULT_CWD, "sub-first"), (_DEFAULT_CWD, "sub-switched"),
    ]


def test_facts_pair_that_recombines_two_seen_values_is_still_added(tmp_path):
    facts = _facts_of(tmp_path, [
        _located(cwd="/a", branch="x"), _located(cwd="/b", branch="y"), _located(cwd="/a", branch="y"),
    ])
    assert facts.branches == [("/a", "x"), ("/b", "y"), ("/a", "y")]


def test_facts_nested_location_on_a_line_without_its_own_does_not_hide_a_later_pair(tmp_path):
    nested = _record("attachment", data={"cwd": "/a", "gitBranch": "x"})
    facts = _facts_of(tmp_path, [nested, _located(cwd="/a", branch="x")])
    assert facts.branches == [("/a", "x")]


def test_facts_line_holding_a_nested_location_after_its_own_keeps_its_own(tmp_path):
    seen = _located(cwd="/a", branch="x")
    with_nested = _located(cwd="/b", branch="y", data={"cwd": "/a", "gitBranch": "x"})
    facts = _facts_of(tmp_path, [_located()], [seen, with_nested])
    assert facts.branches == [(_DEFAULT_CWD, _DEFAULT_BRANCH), ("/a", "x"), ("/b", "y")]


def test_facts_line_holding_two_directories_and_no_branch_string_keeps_its_own(tmp_path):
    facts = _facts_of(tmp_path, [_record("attachment", cwd="/a", data={"cwd": "/b"})])
    assert facts.branches == [("/a", None)]


def test_facts_record_with_no_branch_keeps_its_directory(tmp_path):
    facts = _facts_of(tmp_path, [_record("attachment", cwd="/a"), _located(cwd="/b", branch=None)])
    assert facts.branches == [("/a", None), ("/b", None)]


def test_facts_branch_quoted_inside_message_text_adds_no_branch(tmp_path):
    quoted = '{"cwd":"/elsewhere","gitBranch":"quoted-only"}'
    facts = _facts_of(tmp_path, [_prompt(message={"content": quoted})])
    assert facts.branches == [(_DEFAULT_CWD, _DEFAULT_BRANCH)]


# ---------------------------------------------------------------------------
# Conversation facts: last work time
# ---------------------------------------------------------------------------

_WORK_TIME = "2024-03-01T10:00:00Z"


@pytest.mark.parametrize(
    "record",
    [
        _located("user", timestamp=_WORK_TIME, promptSource="typed", origin={"kind": "human"}),
        _located("user", timestamp=_WORK_TIME, promptSource="queued", origin={"kind": "human"}),
        _located("user", timestamp=_WORK_TIME, promptSource="sdk"),
        _located("user", timestamp=_WORK_TIME, origin={"kind": "human"}),
        _located("assistant", timestamp=_WORK_TIME),
    ],
    ids=["typed-prompt", "queued-prompt", "sdk-prompt", "skill-command", "model-reply"],
)
def test_facts_prompts_and_model_replies_set_last_worked_at(tmp_path, record):
    assert _facts_of(tmp_path, [record]).last_worked_at == _epoch(_WORK_TIME)


@pytest.mark.parametrize(
    "record",
    [
        _located("user", timestamp=_WORK_TIME, message={"content": "<command-name>/exit</command-name>"}),
        _located("user", timestamp=_WORK_TIME, message={"content": "<command-name>/remote-control</command-name>"}),
        _located("user", timestamp=_WORK_TIME, promptSource="system", origin={"kind": "peer"}),
        _located("user", timestamp=_WORK_TIME, promptSource="system", origin={"kind": "task-notification"}),
        _located("assistant", timestamp=_WORK_TIME, isApiErrorMessage=False),
        _located("system", timestamp=_WORK_TIME),
    ],
    ids=["built-in-command", "remote-control", "peer-message", "task-notification", "placeholder-reply", "system"],
)
def test_facts_other_records_do_not_set_last_worked_at(tmp_path, record):
    facts = _facts_of(tmp_path, [record])
    assert facts.last_worked_at is None
    assert facts.branches == [(_DEFAULT_CWD, _DEFAULT_BRANCH)]


@pytest.mark.parametrize(
    "prompt_times",
    [["2024-03-01T12:00:00Z", "2024-03-01T11:00:00Z"], ["2024-03-01T11:00:00Z", "2024-03-01T12:00:00Z"]],
    ids=["newest-first", "newest-last"],
)
def test_facts_last_worked_at_is_the_newest_work_record(tmp_path, prompt_times):
    records = [*(_prompt(timestamp) for timestamp in prompt_times), _located(timestamp="2024-03-02T00:00:00Z")]
    assert _facts_of(tmp_path, records).last_worked_at == _epoch("2024-03-01T12:00:00Z")


def test_facts_subagent_work_does_not_set_last_worked_at(tmp_path):
    facts = _facts_of(tmp_path, [_located()], [_prompt()])
    assert facts.last_worked_at is None


# ---------------------------------------------------------------------------
# Conversation facts: damaged transcripts
# ---------------------------------------------------------------------------

_LATER_FACTS = [_located(branch="later"), _title("custom-title", "customTitle", "Later"), _bridge("later-id")]


def _facts_around(tmp_path, damaged_line: bytes) -> _reader.ConversationFacts:
    path = tmp_path / "s1.jsonl"
    lines = [transcript_line(_prompt(_WORK_TIME)).encode(), damaged_line, *(transcript_line(r).encode() for r in _LATER_FACTS)]
    path.write_bytes(b"\n".join(lines) + b"\n")
    return _reader.read_conversation_facts([path], [])


@pytest.mark.parametrize(
    "damaged_line",
    [
        b'{"type":"user","cwd":"/work/repo"',
        b"[1]",
        b"42",
        b"null",
        b"\x00\x00\x00",
        b'{"type":"user","promptSource":}',
        b'{"cwd":"/work/repo","gitBranch":"\xff"}',
        transcript_line(_record("user", promptSource="typed")).encode(),
        transcript_line(_record("assistant", timestamp="yesterday")).encode(),
        transcript_line(_record("assistant", timestamp=None)).encode(),
        transcript_line(_record("assistant", timestamp=1700000000)).encode(),
        transcript_line(_record("user", origin="human")).encode(),
        transcript_line(_record("user", origin={"kind": 1})).encode(),
        transcript_line(_record("user", promptSource=1)).encode(),
        transcript_line(_record(7, promptSource="typed")).encode(),
        transcript_line(_title("custom-title", "customTitle", 5)).encode(),
        transcript_line(_title("agent-name", "agentName", ["a"])).encode(),
        transcript_line(_title("ai-title", "aiTitle", {"a": 1})).encode(),
        transcript_line(_bridge(5)).encode(),
        transcript_line(_record("attachment", cwd=5)).encode(),
        transcript_line(_record("attachment", cwd="/work/repo", gitBranch=5)).encode(),
    ],
    ids=[
        "torn", "array-line", "number-line", "null-line", "nul-bytes", "unparsable", "invalid-utf8",
        "work-without-time", "unparseable-time", "null-time-on-work", "numeric-time", "string-origin",
        "numeric-origin-kind", "numeric-prompt-source", "numeric-type", "numeric-custom-title",
        "list-agent-name", "object-ai-title", "numeric-bridge-id", "numeric-cwd", "numeric-branch",
    ],
)
def test_facts_damaged_line_costs_that_line_and_nulls_branches(tmp_path, damaged_line):
    facts = _facts_around(tmp_path, damaged_line)
    assert facts.branches is None
    assert facts.name == "Later"
    assert facts.remote_control_id == "later-id"
    assert facts.last_worked_at == _epoch(_WORK_TIME)


@pytest.mark.parametrize(
    "line",
    [
        b"",
        b"   ",
        transcript_line(_record("user", origin=None, promptSource=None)).encode(),
        transcript_line(_record("attachment", cwd="/work/repo", gitBranch=None, timestamp=None)).encode(),
        transcript_line(_title("custom-title", "customTitle", None)).encode(),
        transcript_line(_bridge(None)).encode(),
    ],
    ids=["blank", "spaces", "null-origin", "null-branch-and-time", "null-title", "null-bridge-id"],
)
def test_facts_null_fields_and_blank_lines_are_not_damage(tmp_path, line):
    assert _facts_around(tmp_path, line).branches is not None


def test_facts_torn_last_line_keeps_earlier_facts(tmp_path):
    path = tmp_path / "s1.jsonl"
    path.write_text(transcript_line(_prompt(_WORK_TIME)) + "\n" + '{"type":"assistant","cwd":"/w')
    facts = _reader.read_conversation_facts([path], [])
    assert facts.branches is None
    assert facts.last_worked_at == _epoch(_WORK_TIME)


def test_facts_read_error_partway_nulls_branches_and_keeps_earlier_facts(tmp_path, monkeypatch):
    class _FailingRead:
        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def __iter__(self):
            yield transcript_line(_prompt(_WORK_TIME)).encode() + b"\n"
            raise OSError("read failed")

    monkeypatch.setattr(_reader, "open", lambda *args, **kwargs: _FailingRead(), raising=False)
    facts = _reader.read_conversation_facts([tmp_path / "s1.jsonl"], [])
    assert facts.branches is None
    assert facts.last_worked_at == _epoch(_WORK_TIME)


@pytest.mark.parametrize("vanished_is_main", [False, True], ids=["subagent", "main"])
def test_facts_vanished_transcript_nulls_branches(tmp_path, vanished_is_main):
    main = _write_transcript(tmp_path / "s1.jsonl", [_prompt(_WORK_TIME)])
    gone = tmp_path / "gone.jsonl"
    mains, subagents = ([main, gone], []) if vanished_is_main else ([main], [gone])
    facts = _reader.read_conversation_facts(mains, subagents)
    assert facts.branches is None
    assert facts.last_worked_at == _epoch(_WORK_TIME)


def test_facts_damaged_subagent_transcript_nulls_branches_and_keeps_main_facts(tmp_path):
    main = _write_transcript(tmp_path / "s1.jsonl", [_prompt(), _AI])
    damaged = tmp_path / "agent-1.jsonl"
    damaged.write_text("{torn\n")
    facts = _reader.read_conversation_facts([main], [damaged])
    assert facts.branches is None
    assert facts.name == "Generated"


def test_facts_without_a_main_transcript_reads_subagent_branches(tmp_path):
    subagent = _write_transcript(tmp_path / "agent-1.jsonl", [_located(branch="sub")])
    facts = _reader.read_conversation_facts([], [subagent])
    assert facts.branches == [(_DEFAULT_CWD, "sub")]
    assert (facts.name, facts.remote_control_id, facts.last_worked_at) == (None, None, None)


# ---------------------------------------------------------------------------
# Conversation facts: several main transcripts
# ---------------------------------------------------------------------------

def test_facts_newest_main_transcript_supplies_the_single_valued_facts(tmp_path):
    newer = _write_dated_transcript(
        tmp_path / "a.jsonl", [_located(), _title("custom-title", "customTitle", "Newer"), _bridge("newer-id")], 200.0,
    )
    older = _write_dated_transcript(
        tmp_path / "b.jsonl", [_located(), _title("custom-title", "customTitle", "Older"), _bridge("older-id")], 100.0,
    )
    facts = _reader.read_conversation_facts([newer, older], [])
    assert (facts.name, facts.remote_control_id) == ("Newer", "newer-id")


def test_facts_branches_start_with_the_named_transcripts_pairs(tmp_path):
    older = _write_dated_transcript(tmp_path / "a.jsonl", [_located(branch="one"), _located(branch="two")], 100.0)
    newer = _write_dated_transcript(tmp_path / "b.jsonl", [_located(branch="two"), _located(branch="three")], 200.0)
    subagent = _write_transcript(tmp_path / "agent-1.jsonl", [_located(branch="sub")])
    facts = _reader.read_conversation_facts([older, newer], [subagent], first_branches_from=newer)
    assert [branch.git_branch for branch in facts.branches] == ["two", "three", "one", "sub"]


def test_facts_newer_main_transcript_without_a_record_displaces_nothing(tmp_path):
    older = _write_dated_transcript(tmp_path / "a.jsonl", [_prompt(_WORK_TIME), _AI], 100.0)
    empty = tmp_path / "b.jsonl"
    empty.write_text("")
    facts = _reader.read_conversation_facts([older, empty], [], first_branches_from=older)
    assert facts.name == "Generated"
    assert facts.last_worked_at == _epoch(_WORK_TIME)
    assert facts.branches == [(_DEFAULT_CWD, _DEFAULT_BRANCH)]
