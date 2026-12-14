"""Tests for reviewer-yield's orchestrator coverage counts and line, and for how the --since/--until window bounds
the orchestrator rounds it reads."""
import itertools
from datetime import UTC, datetime

import pytest
from transcript_analysis import reviewer_yield

from ._review_round_corpus_helpers import (
    _NESTED_DISPATCH_TS,
    _RETURN_TS,
    _SESSION_ID,
    _SPAWN_TS,
    _ZERO_FINDING_VERDICT,
    _compute_reviewer_yield,
    _expected_coverage_line,
    _nested_reviewer,
    _orchestrator_spawn_record,
    _spy_on_sidecar_parses,
    _write_inline_reviewer,
    _write_orchestrator_round_session,
)
from ._routing_guard_helpers import _routing_deny_record
from .conftest import _agent_use, _asst, _reviewer_yield_args, _write_jsonl

_NO_DISPATCHES_TEXT = "No reviewer-agent dispatches found."


def _epoch(ts: str) -> float:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=UTC).timestamp()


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
        """Pins the printed text and the helper that spells it for the other tests, so neither can lose the separator."""
        expected = (
            "(review-orchestrator dispatches: 1,200 read, 3,456 had no readable transcript;"
            " 12,345 reviewer dispatches on a read transcript had no sidecar and are not counted)"
        )

        line = reviewer_yield._orchestrator_coverage_line(_coverage_counts(1_200, 3_456, 12_345))

        assert line == expected
        assert _expected_coverage_line(1_200, 3_456, 12_345) == expected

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

        printed = _printed_lines(capsys)
        assert _NO_DISPATCHES_TEXT in printed
        assert _expected_coverage_line(0, 1, 0) in printed

    def test_an_unreadable_spawn_prints_the_line_beside_an_inline_reviewer(self, fake_projects, capsys):
        inline_records = _write_inline_reviewer(fake_projects, _SESSION_ID, "i1", _ZERO_FINDING_VERDICT)
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            *inline_records, _orchestrator_spawn_record("u1", ts="2026-08-01T10:20:00.000Z"),
        ])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        printed = _printed_lines(capsys)
        assert _NO_DISPATCHES_TEXT not in printed
        assert _expected_coverage_line(0, 1, 0) in printed

    def test_no_line_prints_when_every_count_is_zero(self, fake_projects, capsys):
        inline_records = _write_inline_reviewer(fake_projects, _SESSION_ID, "i1", _ZERO_FINDING_VERDICT)
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", inline_records)

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert not [line for line in _printed_lines(capsys) if line.startswith("(review-orchestrator dispatches")]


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

    def test_a_hook_denied_orchestrator_spawn_prints_no_coverage_line(self, fake_projects, capsys):
        """Guards against reading the spawn of a call the routing hook denied, which never ran."""
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _orchestrator_spawn_record("d1", ts=_SPAWN_TS),
            _routing_deny_record("d1", ts="2026-08-01T10:00:05.000Z"),
        ])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        printed = _printed_lines(capsys)
        assert _NO_DISPATCHES_TEXT in printed
        assert not [line for line in printed if line.startswith("(review-orchestrator dispatches")]

    def test_the_same_spawn_with_no_denial_counts_as_an_unreadable_transcript_and_prints_the_line(
        self, fake_projects, capsys,
    ):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [_orchestrator_spawn_record("d1", ts=_SPAWN_TS)])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert _expected_coverage_line(0, 1, 0) in _printed_lines(capsys)


class TestWindow:
    def test_a_nested_dispatch_at_exactly_until_ts_is_excluded(self, fake_projects):
        """Guards against a nested dispatch bypassing the exclusive until_ts bound."""
        _write_orchestrator_round_session(fake_projects, [
            _nested_reviewer(dispatch_ts="2026-08-01T10:05:00.000Z", result_ts="2026-08-01T10:05:30.000Z"),
        ])

        data = _compute_reviewer_yield(fake_projects, until_ts=_epoch("2026-08-01T10:05:00.000Z"))

        assert "staff-sdet" not in data["agg"]

    @pytest.mark.parametrize(
        ("until_ts", "expected_parses"),
        [(_epoch(_SPAWN_TS), 1), (_epoch(_RETURN_TS), 2)],
        ids=["round_open_exactly_at_until", "round_open_before_until"],
    )
    def test_a_round_open_at_or_after_until_ts_leaves_its_orchestrator_transcript_unparsed(
        self, until_ts, expected_parses, fake_projects, monkeypatch,
    ):
        """The session merge parses the orchestrator's transcript once. A second parse is the orchestrator read."""
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer()])
        parsed = _spy_on_sidecar_parses(monkeypatch)

        _compute_reviewer_yield(fake_projects, until_ts=until_ts)

        assert parsed.count(fake_projects / _SESSION_ID / "subagents" / "agent-o1.jsonl") == expected_parses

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

    def test_a_nested_dispatch_before_since_ts_is_not_counted(self, fake_projects):
        """Guards against a nested dispatch bypassing the since_ts bound."""
        _write_orchestrator_round_session(fake_projects, [_nested_reviewer()])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch("2026-08-01T10:03:00.000Z"))

        assert "staff-sdet" not in data["agg"]

    def test_an_unreadable_spawn_before_since_ts_is_not_counted(self, fake_projects):
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [_orchestrator_spawn_record("u1", ts=_SPAWN_TS)])

        data = _compute_reviewer_yield(fake_projects, since_ts=_epoch("2026-08-01T10:03:00.000Z"))

        assert data["orchestrator_transcript_read_errors"] == 0
