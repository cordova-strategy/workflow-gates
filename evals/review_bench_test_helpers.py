"""Helpers that review bench test files share."""
from __future__ import annotations

import gc
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from review_bench import runner

# The reviewers the routed-reviewer study can dispatch. Spelled out, not imported: a router answer names them.
ROUTED_REVIEWER_NAMES = (
    "ciso-reviewer",
    "comment-discipline-reviewer",
    "staff-analytics-engineer",
    "staff-backend-engineer",
    "staff-data-engineer",
    "staff-frontend-engineer",
    "staff-platform-engineer",
    "staff-product-engineer",
    "staff-sdet",
)

# Spelled out, not imported, so that a change to one of these values in the code fails a test.
REVIEW_BENCH_FIXTURE_PREFIX = "review-bench-"
ROUTER_DISPATCH_LIMIT = 12
ROUTER_QUESTION_CHAR_LIMIT = 500
REVIEW_ARM_TOOLS_FIELD = "Read, Grep, Glob"

# API-error record shapes, by which of `isApiErrorMessage` and the synthetic model a record carries.
API_ERROR_RECORD_FIELDS = [
    pytest.param({"model": "<synthetic>", "isApiErrorMessage": True}, id="synthetic-and-flagged"),
    pytest.param({"model": "<synthetic>"}, id="synthetic-model-only"),
    pytest.param({"isApiErrorMessage": True}, id="flagged-only"),
]


def run_within[Result](work: Callable[[], Result], max_seconds: float) -> Result:
    # Measure CPU time, which leaves out time spent waiting for a core. Keep
    # collection out of the timed region because the CPU time of a full
    # collection can use up much of the bound.
    gc.collect()
    collector_was_enabled = gc.isenabled()
    gc.disable()
    try:
        started = time.process_time()
        result = work()
        elapsed = time.process_time() - started
    finally:
        if collector_was_enabled:
            gc.enable()
    assert elapsed < max_seconds, f"took {elapsed:.3f}s of CPU time, bound {max_seconds}s"
    return result


def subagent_transcript_path(session_jsonl: Path, name: str) -> Path:
    return session_jsonl.parent / session_jsonl.stem / "subagents" / name


def token_usage(
    *, input_tokens: int = 1, output_tokens: int = 1, cache_read: int = 1, cache_write_5m: int = 1, cache_write_1h: int = 1,
) -> dict:
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write_5m + cache_write_1h,
        "cache_creation": {"ephemeral_5m_input_tokens": cache_write_5m, "ephemeral_1h_input_tokens": cache_write_1h},
    }


def set_call_usage(record: dict, request_id: str, usage: object) -> dict:
    record["requestId"] = request_id
    record["message"]["usage"] = usage
    return record


def usage_record(request_id: str, usage: object) -> dict:
    return set_call_usage({"type": "assistant", "message": {"model": "claude-sonnet-5", "content": []}}, request_id, usage)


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
