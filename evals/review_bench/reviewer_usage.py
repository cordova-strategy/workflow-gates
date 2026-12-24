"""What a run's dispatched reviewers spent, read from their own transcripts:
turns and the five token classes `pricing` counts.

Every transcript in the run's `subagents/` directory counts, and the dispatcher's
own does not. A run whose transcripts are missing or cannot all be trusted carries
no counts. It carries a fixed cause name, or an exception's type name, instead.
Output counts are summed as the transcript records give them and are not verified
to be each call's final count.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import measure_subagent_model_resolution as msmr

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "claude" / ".claude" / "scripts"))
from transcript_analysis import pricing  # noqa: E402  -- resolves only after the path insert above

CAUSE_NO_SESSION_TRANSCRIPT = "no-session-transcript"
CAUSE_NO_REVIEWER_TRANSCRIPT = "no-reviewer-transcript"
CAUSE_MALFORMED_LINE = "malformed-line"
CAUSE_MISSING_REQUEST_ID = "missing-request-id"
CAUSE_INCOMPLETE_USAGE = "incomplete-usage"
CAUSE_NO_TURNS = "no-turns"


@dataclass(frozen=True)
class ReviewerUsage:
    """Each field is the RunRecord field of the same name. The six counts are
    either all set, or all None beside a cause."""

    reviewer_turns: int | None = None
    reviewer_input_tokens: int | None = None
    reviewer_output_tokens: int | None = None
    reviewer_cache_read_tokens: int | None = None
    reviewer_cache_write_5m_tokens: int | None = None
    reviewer_cache_write_1h_tokens: int | None = None
    reviewer_usage_missing_cause: str | None = None


class _UntrustedTranscript(Exception):
    """Carries the fixed cause name."""


def is_synthesized_record(record: dict) -> bool:
    """Whether Claude Code synthesized this assistant record, as it does for an API error."""
    message = record.get("message")
    model = message.get("model") if isinstance(message, dict) else None
    return bool(record.get("isApiErrorMessage")) or model == msmr.SYNTHETIC_MODEL_ID


def _read_records(transcript: Path) -> list[dict]:
    """Every line's object. A torn last line, one with no newline that does not parse, is skipped."""
    lines = transcript.read_bytes().split(b"\n")
    records: list[dict] = []
    for line_index, line in enumerate(lines):
        is_unterminated_tail = line_index == len(lines) - 1
        if is_unterminated_tail and not line:
            continue
        try:
            record = json.loads(line.decode("utf-8"))
        except ValueError:  # bad JSON, or a write cut inside a multibyte character
            if is_unterminated_tail:
                continue
            raise _UntrustedTranscript(CAUSE_MALFORMED_LINE) from None
        if not isinstance(record, dict):
            raise _UntrustedTranscript(CAUSE_MALFORMED_LINE)
        records.append(record)
    return records


def _turn_token_counts(turn: dict) -> tuple[int, int, int, int, int]:
    """One turn's input, output, cache read, 5-minute cache write and 1-hour cache write counts."""
    # The merge treats each record with no requestId as its own turn, so one API call could count several times.
    if not turn.get("requestId"):
        raise _UntrustedTranscript(CAUSE_MISSING_REQUEST_ID)
    message = turn.get("message")
    usage = message.get("usage") if isinstance(message, dict) else None
    # The cache writes come only from the nested block: the flat total cannot be split by lifetime.
    cache_creation = usage.get("cache_creation") if isinstance(usage, dict) else None
    if not isinstance(cache_creation, dict):
        raise _UntrustedTranscript(CAUSE_INCOMPLETE_USAGE)
    counts = (
        usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cache_read_input_tokens"),
        cache_creation.get("ephemeral_5m_input_tokens"), cache_creation.get("ephemeral_1h_input_tokens"),
    )
    if any(not isinstance(count, int) or isinstance(count, bool) for count in counts):
        raise _UntrustedTranscript(CAUSE_INCOMPLETE_USAGE)
    return counts


def _sum_reviewer_turns(subagent_dir: Path) -> ReviewerUsage:
    transcripts = sorted(subagent_dir.glob("*.jsonl"))
    if not transcripts:
        raise _UntrustedTranscript(CAUSE_NO_REVIEWER_TRANSCRIPT)
    counts_by_turn: list[tuple[int, int, int, int, int]] = []
    for transcript in transcripts:
        # The merge gets every record: it treats one API call's records differently when others sit between them.
        for turn in pricing.dedup_turns_by_request_id(_read_records(transcript)):
            # Synthesized records are dropped before the usability check: some carry no requestId.
            if turn.get("type") == "assistant" and not is_synthesized_record(turn):
                counts_by_turn.append(_turn_token_counts(turn))
    if not counts_by_turn:
        raise _UntrustedTranscript(CAUSE_NO_TURNS)
    input_tokens, output_tokens, cache_read, cache_write_5m, cache_write_1h = map(sum, zip(*counts_by_turn, strict=True))
    return ReviewerUsage(
        reviewer_turns=len(counts_by_turn), reviewer_input_tokens=input_tokens, reviewer_output_tokens=output_tokens,
        reviewer_cache_read_tokens=cache_read, reviewer_cache_write_5m_tokens=cache_write_5m,
        reviewer_cache_write_1h_tokens=cache_write_1h,
    )


def extract_reviewer_usage(session_jsonl: Path | None) -> ReviewerUsage:
    """The turns and token counts of every reviewer the session dispatched. Pass None
    for a run that left no session transcript. A bad transcript never raises."""
    if session_jsonl is None:
        return ReviewerUsage(reviewer_usage_missing_cause=CAUSE_NO_SESSION_TRANSCRIPT)
    try:
        return _sum_reviewer_turns(msmr.subagent_dir_for_session(session_jsonl))
    except _UntrustedTranscript as exc:
        return ReviewerUsage(reviewer_usage_missing_cause=str(exc))
    # Broad because an exception in a worker aborts the whole block. Only the type name is kept:
    # a message can hold a path, and run records may be quoted.
    except Exception as exc:
        return ReviewerUsage(reviewer_usage_missing_cause=type(exc).__name__)
