"""Transcript records, record shapes, transcript paths and usage-field helpers that review bench test files share."""
from __future__ import annotations

from pathlib import Path

import pytest
from review_bench import runner

# API-error record shapes, by which of `isApiErrorMessage` and the synthetic model a record carries.
API_ERROR_RECORD_FIELDS = [
    pytest.param({"model": "<synthetic>", "isApiErrorMessage": True}, id="synthetic-and-flagged"),
    pytest.param({"model": "<synthetic>"}, id="synthetic-model-only"),
    pytest.param({"isApiErrorMessage": True}, id="flagged-only"),
]


def subagent_transcript_path(session_jsonl: Path, name: str) -> Path:
    return session_jsonl.parent / session_jsonl.stem / "subagents" / name


def token_usage(
    *, input_tokens: int = 1, output_tokens: int = 1, cache_read: int = 1, cache_write_5m: int = 1, cache_write_1h: int = 1,
) -> dict:
    """A transcript record's `usage` block."""
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write_5m + cache_write_1h,
        "cache_creation": {"ephemeral_5m_input_tokens": cache_write_5m, "ephemeral_1h_input_tokens": cache_write_1h},
    }


def usage_record(request_id: str, usage: object) -> dict:
    """One assistant record of the API call `request_id`."""
    return {
        "type": "assistant", "requestId": request_id,
        "message": {"model": "claude-sonnet-5", "content": [], "usage": usage},
    }


def expected_usage_fields(
    turns: int | None = None, input_tokens: int | None = None, output_tokens: int | None = None,
    cache_read: int | None = None, cache_write_5m: int | None = None, cache_write_1h: int | None = None,
    *, missing_cause: str | None = None,
) -> dict:
    """The seven reviewer-usage fields, under the names a run record's JSON gives them."""
    return {
        "reviewer_turns": turns,
        "reviewer_input_tokens": input_tokens,
        "reviewer_output_tokens": output_tokens,
        "reviewer_cache_read_tokens": cache_read,
        "reviewer_cache_write_5m_tokens": cache_write_5m,
        "reviewer_cache_write_1h_tokens": cache_write_1h,
        "reviewer_usage_missing_cause": missing_cause,
    }


def usage_fields(record: runner.RunRecord) -> dict:
    """The record's reviewer-usage fields, read from the form it is written in."""
    return {name: value for name, value in record.to_dict().items() if name.startswith("reviewer_")}
