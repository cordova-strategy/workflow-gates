"""Synthetic input builders shared by the post-crash-sessions and mark-terminal test files."""
import os
import sys
from pathlib import Path

import pytest
from helpers import transcript_line

_DEFAULT_CWD = "/work/repo"
_DEFAULT_BRANCH = "main"
# Code points next to the stripped C1 and bidi ranges, which stripping must keep.
_KEPT_NEIGHBOUR_CODE_POINTS = "\xa0\u200d\u202f\u206a"


def _digits_beyond_int_conversion_limit() -> str:
    """A digit string one past int()'s conversion limit, so int() raises
    ValueError. Skips the calling test when the limit is disabled (0)."""
    limit = sys.get_int_max_str_digits()
    if limit == 0:
        pytest.skip("int() string-conversion limit is disabled")
    return "9" * (limit + 1)


def _too_deeply_nested_json() -> str:
    """A JSON object nested deeply enough that json.loads raises RecursionError."""
    # Measured with json.loads on CPython 3.14.10, macOS, `ulimit -s` 8192: depth 100,000 parses, this depth raises.
    depth = 1_000_000
    return '{"a":' * depth + "1" + "}" * depth


def _projects_dir(config_dir_path: Path) -> Path:
    return config_dir_path / "projects"


def _transcript_path(config_dir_path: Path, session_id: str, *, project: str = "any-project-dir-name") -> Path:
    return _projects_dir(config_dir_path) / project / f"{session_id}.jsonl"


def _subagent_path(main_transcript: Path, name: str = "agent-1") -> Path:
    return main_transcript.with_suffix("") / "subagents" / f"{name}.jsonl"


def _workflow_agent_path(main_transcript: Path, name: str) -> Path:
    return _subagent_path(main_transcript).parent / "workflows" / "wf_1" / f"{name}.jsonl"


def _write_transcript(path: Path, records: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(transcript_line(r) for r in records) + "\n")
    return path


def _write_dated_transcript(path: Path, records: list[dict], mtime: float) -> Path:
    _write_transcript(path, records)
    os.utime(path, (mtime, mtime))
    return path


def _meta_record(session_id: str) -> dict:
    return {"mode": "default", "sessionId": session_id, "type": "meta"}


def _cwd_record(
    cwd: str, *, branch: str = _DEFAULT_BRANCH, ts: str = "2024-01-01T00:00:00Z", session_id: str = "x",
) -> dict:
    return {
        "type": "user", "cwd": cwd, "gitBranch": branch, "timestamp": ts, "sessionId": session_id,
        "message": {"role": "user", "content": "the user's actual first prompt — never printed by this tool"},
    }


def _record(record_type: str, **fields) -> dict:
    return {"type": record_type, **fields}


def _located(
    record_type: str = "attachment", *, cwd: str = _DEFAULT_CWD, branch: str | None = _DEFAULT_BRANCH, **fields,
) -> dict:
    return _record(record_type, cwd=cwd, gitBranch=branch, **fields)


def _title(record_type: str, field: str, value) -> dict:
    return _record(record_type, **{field: value})


def _bridge(value) -> dict:
    return _record("bridge-session", bridgeSessionId=value)


def _prompt(timestamp: str = "2024-03-01T10:00:00Z", **fields) -> dict:
    return _located("user", timestamp=timestamp, **{"promptSource": "typed", "origin": {"kind": "human"}, **fields})
