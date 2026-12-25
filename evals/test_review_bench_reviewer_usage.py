from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pytest
from review_bench import reviewer_usage
from review_bench_test_helpers import (
    API_ERROR_RECORD_FIELDS,
    expected_usage_fields,
    subagent_transcript_path,
    token_usage,
    usage_record,
)

_TOOL_RESULT_RECORD = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}}


@pytest.fixture
def session_jsonl(tmp_path: Path) -> Path:
    session_jsonl = tmp_path / "session-1.jsonl"
    subagent_transcript_path(session_jsonl, "agent-1.jsonl").parent.mkdir(parents=True)
    return session_jsonl


def _write_transcript(path: Path, *entries: dict | bytes, tail: bytes = b"") -> None:
    lines = (entry if isinstance(entry, bytes) else json.dumps(entry).encode() for entry in entries)
    path.write_bytes(b"".join(line + b"\n" for line in lines) + tail)


def _extracted(session_jsonl: Path) -> dict:
    return asdict(reviewer_usage.extract_reviewer_usage(session_jsonl))


class TestReviewerUsageTotals:
    def test_totals_over_two_calls_leave_out_the_dispatchers_own_usage(self, session_jsonl: Path) -> None:
        _write_transcript(session_jsonl, usage_record("req_dispatch", token_usage(input_tokens=9000, output_tokens=9000)))
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=100, output_tokens=200, cache_read=300, cache_write_5m=400, cache_write_1h=500,
            )),
            usage_record("req_2", token_usage(
                input_tokens=1, output_tokens=2, cache_read=3, cache_write_5m=4, cache_write_1h=5,
            )),
        )

        assert _extracted(session_jsonl) == expected_usage_fields(2, 101, 202, 303, 404, 505)

    def test_zero_token_counts_are_counts_not_missing_ones(self, session_jsonl: Path) -> None:
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=0, output_tokens=0, cache_read=0, cache_write_5m=0, cache_write_1h=0,
            )),
        )

        assert _extracted(session_jsonl) == expected_usage_fields(1, 0, 0, 0, 0, 0)

    def test_adjacent_records_of_one_call_count_once_with_the_later_output(self, session_jsonl: Path) -> None:
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=5, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=40, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
        )

        assert _extracted(session_jsonl) == expected_usage_fields(1, 10, 40, 1, 1, 1)

    @pytest.mark.parametrize(
        ("later_output", "expected"),
        [
            pytest.param(5, expected_usage_fields(1, 10, 5, 1, 1, 1), id="identical usage counts once"),
            pytest.param(40, expected_usage_fields(2, 20, 45, 2, 2, 2), id="differing usage counts twice"),
        ],
    )
    def test_records_of_one_call_split_by_a_tool_result(
        self, session_jsonl: Path, later_output: int, expected: dict,
    ) -> None:
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=5, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
            _TOOL_RESULT_RECORD,
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=later_output, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
        )

        assert _extracted(session_jsonl) == expected

    def test_two_transcripts_are_summed(self, session_jsonl: Path) -> None:
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=20, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
        )
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-2.jsonl"),
            usage_record("req_2", token_usage(
                input_tokens=1, output_tokens=2, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
        )

        assert _extracted(session_jsonl) == expected_usage_fields(2, 11, 22, 2, 2, 2)

    @pytest.mark.parametrize("error_record_fields", API_ERROR_RECORD_FIELDS)
    def test_a_synthesized_record_with_no_request_id_or_usage_is_not_a_turn(
        self, session_jsonl: Path, error_record_fields: dict,
    ) -> None:
        record_fields = dict(error_record_fields)
        message = {"model": record_fields.pop("model", "claude-sonnet-5"), "content": []}
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=20, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
            {"type": "assistant", "message": message, **record_fields},
            usage_record("req_2", token_usage(
                input_tokens=1, output_tokens=2, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
        )

        assert _extracted(session_jsonl) == expected_usage_fields(2, 11, 22, 2, 2, 2)

    @pytest.mark.parametrize(
        "torn_tail",
        [
            pytest.param(b'{"type": "assist', id="cut inside the object"),
            pytest.param('{"text": "\u00e9'.encode()[:-1], id="cut inside a multibyte character"),
        ],
    )
    def test_a_torn_last_line_keeps_the_counts_before_it(self, session_jsonl: Path, torn_tail: bytes) -> None:
        _write_transcript(
            subagent_transcript_path(session_jsonl, "agent-1.jsonl"),
            usage_record("req_1", token_usage(
                input_tokens=10, output_tokens=20, cache_read=1, cache_write_5m=1, cache_write_1h=1,
            )),
            tail=torn_tail,
        )

        assert _extracted(session_jsonl) == expected_usage_fields(1, 10, 20, 1, 1, 1)


def _turn_lacking(*key_path: str) -> dict:
    record = usage_record("req_1", token_usage())
    holder = record
    for key in key_path[:-1]:
        holder = holder[key]
    del holder[key_path[-1]]
    return record


class TestUntrustedTranscripts:
    """Each case spells its cause as a literal, because the records file carries it."""

    @pytest.mark.parametrize(
        ("entries", "cause"),
        [
            pytest.param([b'{"type": "assist', usage_record("req_1", token_usage())], "malformed-line", id="bad line"),
            pytest.param([b"[]", usage_record("req_1", token_usage())], "malformed-line", id="non-object line"),
            pytest.param([b'{"type": "assist'], "malformed-line", id="bad last line that ends in a newline"),
            pytest.param([_turn_lacking("requestId")], "missing-request-id", id="no requestId"),
            pytest.param([_turn_lacking("message", "usage")], "incomplete-usage", id="no usage"),
            pytest.param(
                [usage_record("req_1", {**token_usage(), "output_tokens": None})], "incomplete-usage", id="null count",
            ),
            pytest.param([_turn_lacking("message", "usage", "input_tokens")], "incomplete-usage", id="no input count"),
            pytest.param([_turn_lacking("message", "usage", "output_tokens")], "incomplete-usage", id="no output count"),
            pytest.param(
                [_turn_lacking("message", "usage", "cache_read_input_tokens")], "incomplete-usage", id="no cache read count",
            ),
            pytest.param(
                [_turn_lacking("message", "usage", "cache_creation", "ephemeral_5m_input_tokens")], "incomplete-usage",
                id="no 5m count",
            ),
            pytest.param(
                [_turn_lacking("message", "usage", "cache_creation", "ephemeral_1h_input_tokens")], "incomplete-usage",
                id="no 1h count",
            ),
            pytest.param(
                [_turn_lacking("message", "usage", "cache_creation")], "incomplete-usage",
                id="only the flat cache-write total",
            ),
            pytest.param([usage_record("req_1", "not-an-object")], "incomplete-usage", id="non-object usage"),
            pytest.param([_TOOL_RESULT_RECORD], "no-turns", id="no turn"),
            pytest.param(
                [{"type": "assistant", "isApiErrorMessage": True, "message": {"content": []}}], "no-turns",
                id="only a synthesized record",
            ),
            # The merge raises on this shape, so it shows the guard covers the merge.
            pytest.param(
                [usage_record("req_1", "not-an-object"), usage_record("req_1", "not-an-object")], "AttributeError",
                id="non-object usage on a two-record call",
            ),
        ],
    )
    def test_an_untrusted_transcript_gives_no_counts_and_its_cause(
        self, session_jsonl: Path, entries: list, cause: str,
    ) -> None:
        _write_transcript(subagent_transcript_path(session_jsonl, "agent-1.jsonl"), *entries)

        assert _extracted(session_jsonl) == expected_usage_fields(missing_cause=cause)

    def test_a_subagents_directory_with_no_transcript_names_that_cause(self, session_jsonl: Path) -> None:
        assert _extracted(session_jsonl) == expected_usage_fields(missing_cause="no-reviewer-transcript")

    def test_a_session_with_no_subagents_directory_names_the_no_reviewer_transcript_cause(self, tmp_path: Path) -> None:
        session_jsonl = tmp_path / "session-1.jsonl"
        _write_transcript(session_jsonl, usage_record("req_dispatch", token_usage()))

        assert _extracted(session_jsonl) == expected_usage_fields(missing_cause="no-reviewer-transcript")

    def test_an_unreadable_transcript_records_only_the_exceptions_type_name(self, session_jsonl: Path) -> None:
        # Reading a directory raises whatever the process's privileges, and its message holds the path.
        subagent_transcript_path(session_jsonl, "agent-1.jsonl").mkdir()

        assert _extracted(session_jsonl) == expected_usage_fields(missing_cause="IsADirectoryError")

    def test_the_first_bad_transcript_by_name_voids_a_good_ones_counts(
        self, session_jsonl: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The listing comes back in reverse name order, so agent-2 is read ahead of agent-3 only if the reader sorts.
        real_glob = Path.glob
        monkeypatch.setattr(
            Path, "glob", lambda directory, pattern: iter(sorted(real_glob(directory, pattern), reverse=True)),
        )
        _write_transcript(subagent_transcript_path(session_jsonl, "agent-1.jsonl"), usage_record("req_1", token_usage()))
        _write_transcript(subagent_transcript_path(session_jsonl, "agent-2.jsonl"), _turn_lacking("requestId"))
        _write_transcript(subagent_transcript_path(session_jsonl, "agent-3.jsonl"), b"[]")

        assert _extracted(session_jsonl) == expected_usage_fields(missing_cause="missing-request-id")
