"""Tests for reviewer-yield's orchestrator coverage counts and line, and for how the --since/--until window bounds
the orchestrator rounds it reads."""
import itertools
from datetime import UTC, datetime

import pytest
from transcript_analysis import reviewer_yield

from ._review_round_corpus_helpers import (
    _COVERAGE_LINE_PREFIX,
    _NESTED_DISPATCH_TS,
    _RETURN_TS,
    _SESSION_ID,
    _SPAWN_TS,
    _TIMESTAMP_FORMAT,
    _ZERO_FINDING_VERDICT,
    _compute_reviewer_yield,
    _expected_coverage_line,
    _nested_reviewer,
    _orchestrator_return_record,
    _orchestrator_spawn_record,
    _spy_on_sidecar_parses,
    _table1_cols,
    _write_inline_reviewer,
    _write_orchestrator_round_session,
    _write_orchestrator_transcript,
)
from ._routing_guard_helpers import _routing_deny_record
from .conftest import (
    _agent_use,
    _asst,
    _reviewer_yield_args,
    _skill_block,
    _tool_result,
    _user_msg,
    _write_jsonl,
    _write_subagent_dispatch,
)


def _epoch(ts: str) -> float:
    return datetime.strptime(ts, _TIMESTAMP_FORMAT).replace(tzinfo=UTC).timestamp()


def _printed_lines(capsys) -> list[str]:
    return [line.strip() for line in capsys.readouterr().out.splitlines()]


def _coverage_counts(read: int, unreadable: int, unresolved: int) -> dict[str, int]:
    return {
        "orchestrator_transcripts_read": read,
        "orchestrator_transcript_read_errors": unreadable,
        "orchestrator_reviewer_dispatches_unresolved": unresolved,
    }


class TestCoverageLinePrintGate:
    # Each count is distinct, so a line that swapped two of them would differ from the expected text.
    @pytest.mark.parametrize(
        ("read", "unreadable", "unresolved"),
        [counts for counts in itertools.product((0, 2), (0, 3), (0, 5)) if any(counts)],
    )
    def test_the_line_prints_whenever_any_one_count_is_non_zero(self, read, unreadable, unresolved):
        line = reviewer_yield._orchestrator_coverage_line(_coverage_counts(read, unreadable, unresolved))

        assert line == _expected_coverage_line(read, unreadable, unresolved)

    def test_a_count_of_a_thousand_or_more_prints_with_a_thousands_separator(self):
        """The line matches the helper that spells it for the other tests, and each count shows its separator."""
        expected = _expected_coverage_line(1_200, 3_456, 12_345)

        line = reviewer_yield._orchestrator_coverage_line(_coverage_counts(1_200, 3_456, 12_345))

        assert line == expected
        assert "1,200" in line
        assert "3,456" in line
        assert "12,345" in line

    def test_no_line_when_all_three_counts_are_zero(self):
        assert reviewer_yield._orchestrator_coverage_line(_coverage_counts(0, 0, 0)) is None

    def test_the_command_prints_each_count_the_run_computed_in_its_own_place(self, fake_projects, capsys):
        _write_orchestrator_round_session(
            fake_projects,
            [
                _nested_reviewer("n1"),
                *(_nested_reviewer(unresolved_id, has_sidecar=False) for unresolved_id in ("n2", "n3", "n4")),
            ],
            extra_records=[
                _orchestrator_spawn_record("u1", ts="2026-08-01T10:20:00.000Z"),
                _orchestrator_spawn_record("u2", ts="2026-08-01T10:30:00.000Z"),
            ],
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert _expected_coverage_line(1, 2, 3) in _printed_lines(capsys)

    def test_an_unreadable_spawn_prints_the_line_alone_when_no_reviewer_dispatch_exists(self, fake_projects, capsys):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [_orchestrator_spawn_record("u1", ts=_SPAWN_TS)])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert _compute_reviewer_yield(fake_projects)["agg"] == {}
        assert _expected_coverage_line(0, 1, 0) in _printed_lines(capsys)

    def test_an_unreadable_spawn_prints_the_line_beside_an_inline_reviewer(self, fake_projects, capsys):
        inline_records = _write_inline_reviewer(fake_projects, _SESSION_ID, "i1", _ZERO_FINDING_VERDICT)
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            *inline_records, _orchestrator_spawn_record("u1", ts="2026-08-01T10:20:00.000Z"),
        ])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        out = capsys.readouterr().out
        assert _table1_cols(out)["Dispatches"] == "1"
        assert _expected_coverage_line(0, 1, 0) in [line.strip() for line in out.splitlines()]

    def test_no_line_prints_when_every_count_is_zero(self, fake_projects, capsys):
        inline_records = _write_inline_reviewer(fake_projects, _SESSION_ID, "i1", _ZERO_FINDING_VERDICT)
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", inline_records)

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert not [line for line in _printed_lines(capsys) if line.startswith(_COVERAGE_LINE_PREFIX)]


class TestCoverageCounts:
    def test_a_spawn_record_that_appears_twice_counts_once(self, fake_projects):
        spawn_record = _orchestrator_spawn_record("u1", ts=_SPAWN_TS)
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [spawn_record, spawn_record])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcript_read_errors"] == 1

    def test_a_readable_spawn_record_that_appears_twice_counts_once(self, fake_projects):
        spawn_record, return_record = _write_orchestrator_round_session(fake_projects, [_nested_reviewer()])
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [spawn_record, spawn_record, return_record])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcripts_read"] == 1

    def test_an_unresolved_nested_reviewer_in_one_session_is_not_counted_again_for_the_next(self, fake_projects):
        """Guards against carrying the unresolved ids across sessions, which would count n2 once per session."""
        _write_orchestrator_round_session(
            fake_projects, [_nested_reviewer("n1"), _nested_reviewer("n2", has_sidecar=False)], session_id="sess-1",
        )
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer("n3")], session_id="sess-2")

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 1

    def test_two_distinct_unreadable_spawns_count_two(self, fake_projects):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _orchestrator_spawn_record("u1", ts=_SPAWN_TS),
            _orchestrator_spawn_record("u2", ts="2026-08-01T10:20:00.000Z"),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcript_read_errors"] == 2

    def test_two_spawn_blocks_with_non_str_ids_count_two(self, fake_projects):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _asst("claude-opus-4-7", ts=_SPAWN_TS, content=[
                _agent_use(7, "review-orchestrator"), _agent_use(None, "review-orchestrator"),
            ]),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcript_read_errors"] == 2

    def test_two_spawn_blocks_with_empty_str_ids_count_two(self, fake_projects):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _asst("claude-opus-4-7", ts=_SPAWN_TS, content=[
                _agent_use("", "review-orchestrator"), _agent_use("", "review-orchestrator"),
            ]),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcript_read_errors"] == 2

    def test_a_readable_round_and_an_unreadable_one_in_one_session_score_the_readable_rounds_reviewers(
        self, fake_projects, capsys,
    ):
        _write_orchestrator_round_session(
            fake_projects, [_nested_reviewer()],
            extra_records=[_orchestrator_spawn_record("u1", ts="2026-08-01T10:20:00.000Z")],
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert _expected_coverage_line(1, 1, 0) in _printed_lines(capsys)
        assert _compute_reviewer_yield(fake_projects)["agg"]["staff-sdet"]["orchestrated"] == 1

    def test_a_nested_reviewer_on_a_readable_transcript_with_no_sidecar_is_unresolved_and_not_scored(
        self, fake_projects,
    ):
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer("n1"), _nested_reviewer("n2", has_sidecar=False)])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 1
        assert data["agg"]["staff-sdet"]["dispatches"] == 1

    def test_a_hook_denied_orchestrator_spawn_adds_no_coverage_count(self, fake_projects):
        """Guards against reading the spawn of a call the routing hook denied, which never ran."""
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _orchestrator_spawn_record("d1", ts=_SPAWN_TS),
            _routing_deny_record("d1", ts="2026-08-01T10:00:05.000Z"),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert {key: data[key] for key in _coverage_counts(0, 0, 0)} == _coverage_counts(0, 0, 0)

    def test_a_denied_spawn_beside_a_non_denied_code_review_block_on_one_record_counts_as_an_unreadable_transcript(
        self, fake_projects,
    ):
        """Pins the documented blur: the record opens a round through its Skill block, so its denied spawn block
        is read like any other and, with no sidecar, lands in the no-readable-transcript count though it never ran."""
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _orchestrator_spawn_record("d1", ts=_SPAWN_TS, extra_blocks=(_skill_block("s1", "code-review"),)),
            _routing_deny_record("d1", ts="2026-08-01T10:00:05.000Z"),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcript_read_errors"] == 1

    def test_the_same_spawn_with_no_denial_counts_as_an_unreadable_transcript_and_prints_the_line(
        self, fake_projects, capsys,
    ):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [_orchestrator_spawn_record("d1", ts=_SPAWN_TS)])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert _expected_coverage_line(0, 1, 0) in _printed_lines(capsys)


class TestUnresolvedPopulation:
    def test_a_main_thread_reviewer_dispatch_with_no_sidecar_is_not_counted_as_unresolved_beside_a_read_orchestrator_round(
        self, fake_projects, capsys,
    ):
        """Guards against counting a main-thread dispatch whose sidecar is missing, whether unconditionally or
        because the session also holds a read orchestrator round: only the reviewer nested on that round is
        unresolved."""
        main_thread_records = [
            _asst("claude-opus-4-7", ts="2026-08-01T09:50:00.000Z", content=[_agent_use("m1", "staff-sdet")]),
            _user_msg([_tool_result("m1", "ok")], ts="2026-08-01T09:50:30.000Z"),
        ]
        _write_orchestrator_round_session(
            fake_projects, [_nested_reviewer("n1", has_sidecar=False)], extra_records=main_thread_records,
        )

        data = _compute_reviewer_yield(fake_projects)
        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 1
        assert _expected_coverage_line(1, 0, 1) in _printed_lines(capsys)

    def test_a_reviewer_with_no_sidecar_nested_under_a_general_purpose_dispatch_is_not_counted_as_unresolved(
        self, fake_projects,
    ):
        """Guards against counting a sidecar-less reviewer on any sidechain transcript: the session also holds a
        read orchestrator round, so only the dispatch's parent type keeps this one out."""
        general_purpose_records = [
            _asst("claude-opus-4-7", ts="2026-08-01T09:50:00.000Z", content=[_agent_use("g1", "general-purpose")]),
            _user_msg([_tool_result("g1", "ok")], ts="2026-08-01T09:55:00.000Z"),
        ]
        _write_subagent_dispatch(
            fake_projects, _SESSION_ID, "agent-g1", "g1",
            [_asst("claude-sonnet-5", sidechain=True, ts="2026-08-01T09:51:00.000Z", content=[
                _agent_use("g-n1", "staff-sdet"),
            ])],
            agent_type="general-purpose",
        )
        _write_orchestrator_round_session(
            fake_projects, [_nested_reviewer("n1")], extra_records=general_purpose_records,
        )

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcripts_read"] == 1
        assert data["orchestrator_reviewer_dispatches_unresolved"] == 0

    def test_a_sidecar_less_nested_reviewer_dispatched_twice_in_one_transcript_counts_once(self, fake_projects):
        """Guards against counting dispatch blocks instead of distinct tool-use ids within a session."""
        repeated_dispatch = _asst(
            "claude-sonnet-5", sidechain=True, ts=_NESTED_DISPATCH_TS, content=[_agent_use("n1", "staff-sdet")],
        )
        _write_orchestrator_transcript(fake_projects, _SESSION_ID, "o1", [repeated_dispatch, repeated_dispatch])
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _orchestrator_spawn_record("o1", ts=_SPAWN_TS), _orchestrator_return_record("o1", ts=_RETURN_TS),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 1


class TestWindow:
    def test_a_nested_dispatch_at_exactly_until_ts_is_excluded(self, fake_projects):
        """Guards against a nested dispatch bypassing the exclusive until_ts bound."""
        _write_orchestrator_round_session(fake_projects, [
            _nested_reviewer(dispatch_ts="2026-08-01T10:05:00.000Z", result_ts="2026-08-01T10:05:30.000Z"),
        ])

        data = _compute_reviewer_yield(fake_projects, until_ts=_epoch("2026-08-01T10:05:00.000Z"))

        assert "staff-sdet" not in data["agg"]

    def test_a_round_open_at_until_ts_leaves_its_orchestrator_transcript_unparsed_where_one_before_it_parses_it(
        self, fake_projects, monkeypatch,
    ):
        """Compares the two runs, so the merge's own parse of the transcript cancels out and the difference is
        the orchestrator read."""
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer()])
        orchestrator_sidecar = fake_projects / _SESSION_ID / "subagents" / "agent-o1.jsonl"
        parsed = _spy_on_sidecar_parses(monkeypatch)

        _compute_reviewer_yield(fake_projects, until_ts=_epoch(_SPAWN_TS))
        parses_with_round_open_at_until = parsed.count(orchestrator_sidecar)
        parsed.clear()
        _compute_reviewer_yield(fake_projects, until_ts=_epoch(_RETURN_TS))
        parses_with_round_open_before_until = parsed.count(orchestrator_sidecar)

        assert parses_with_round_open_before_until - parses_with_round_open_at_until == 1

    def test_a_round_open_record_with_no_timestamp_still_has_its_transcript_read_and_its_in_window_reviewer_scored(
        self, fake_projects,
    ):
        """Guards against treating an unparseable timestamp as at or after until_ts, which would skip the read and
        lose every in-window reviewer on that transcript with no coverage count to show it. The record is
        outside the window, so it counts toward neither the read count nor the read-error count."""
        round_records = _write_orchestrator_round_session(fake_projects, [_nested_reviewer()])
        del round_records[0]["timestamp"]
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", round_records)

        data = _compute_reviewer_yield(fake_projects, until_ts=_epoch(_RETURN_TS))

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1
        assert (data["orchestrator_transcripts_read"], data["orchestrator_transcript_read_errors"]) == (0, 0)

    def test_a_nested_dispatch_at_exactly_since_ts_is_included(self, fake_projects):
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer()], spawn_ts=_NESTED_DISPATCH_TS)

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch(_NESTED_DISPATCH_TS))

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1

    def test_a_round_whose_nested_dispatches_straddle_until_ts_scores_only_the_in_window_ones(self, fake_projects):
        _write_orchestrator_round_session(fake_projects, [
            _nested_reviewer("n1", dispatch_ts="2026-08-01T10:03:00.000Z", result_ts="2026-08-01T10:03:30.000Z"),
            _nested_reviewer("n2", dispatch_ts="2026-08-01T10:06:00.000Z", result_ts="2026-08-01T10:06:30.000Z"),
        ])

        data = _compute_reviewer_yield(fake_projects, until_ts=_epoch("2026-08-01T10:05:00.000Z"))

        assert data["agg"]["staff-sdet"]["dispatches"] == 1

    def test_a_round_whose_spawn_precedes_since_ts_still_scores_a_nested_reviewer_inside_the_window(
        self, fake_projects,
    ):
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer(dispatch_ts="2026-08-01T10:01:30.000Z")])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch(_NESTED_DISPATCH_TS))

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1
        assert data["orchestrator_transcripts_read"] == 0

    def test_a_round_whose_spawn_precedes_since_ts_counts_an_in_window_nested_reviewer_with_no_sidecar_as_unresolved(
        self, fake_projects,
    ):
        """Guards against gating the unresolved count on the spawn being in-window, or on the orchestrator
        transcript having been read, which would give 0 here. The nested dispatch is 30 seconds after
        `_NESTED_DISPATCH_TS`, the window start."""
        _write_orchestrator_round_session(fake_projects, [
            _nested_reviewer("n1", dispatch_ts="2026-08-01T10:01:30.000Z", has_sidecar=False),
        ])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch(_NESTED_DISPATCH_TS))

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 1
        assert data["orchestrator_transcripts_read"] == 0

    def test_a_nested_reviewer_with_no_sidecar_before_since_ts_is_not_counted_as_unresolved(self, fake_projects):
        """Guards against counting an out-of-window nested reviewer as unresolved: its in-window twin alone makes
        the count 1."""
        _write_orchestrator_round_session(fake_projects, [
            _nested_reviewer(
                "n1", dispatch_ts="2026-08-01T10:00:30.000Z", result_ts="2026-08-01T10:00:50.000Z", has_sidecar=False,
            ),
            _nested_reviewer("n2", dispatch_ts="2026-08-01T10:01:30.000Z", has_sidecar=False),
        ])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch(_NESTED_DISPATCH_TS))

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 1

    def test_a_nested_reviewer_with_no_sidecar_at_exactly_until_ts_is_not_counted_as_unresolved(self, fake_projects):
        """Guards against unresolved counting bypassing the exclusive until bound, as a refactor moving it out of
        the window-guarded loop would."""
        _write_orchestrator_round_session(fake_projects, [
            _nested_reviewer(dispatch_ts="2026-08-01T10:05:00.000Z", result_ts="2026-08-01T10:05:30.000Z", has_sidecar=False),
        ])

        data = _compute_reviewer_yield(fake_projects, until_ts=_epoch("2026-08-01T10:05:00.000Z"))

        assert data["orchestrator_reviewer_dispatches_unresolved"] == 0

    def test_a_nested_dispatch_before_since_ts_is_not_counted(self, fake_projects):
        """Guards against a nested dispatch bypassing the since_ts bound."""
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer()])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch("2026-08-01T10:03:00.000Z"))

        assert "staff-sdet" not in data["agg"]

    def test_an_unreadable_spawn_before_since_ts_is_not_counted(self, fake_projects):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [_orchestrator_spawn_record("u1", ts=_SPAWN_TS)])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch("2026-08-01T10:03:00.000Z"))

        assert data["orchestrator_transcript_read_errors"] == 0
