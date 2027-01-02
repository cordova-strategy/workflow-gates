"""Builders for review-narrative-ledger rows and files."""
from __future__ import annotations

from pathlib import Path

from transcript_analysis import publication_scope

from ._branch_records_helpers import LEDGER_DIRNAME
from .conftest import _write_jsonl


def _ledger_row(
    *,
    round: int | None,
    disposition: str,
    finding: str = "some finding",
    rationale: str = "why",
    source: str = "n/a",
    authoring_agent: str = "",
    authoring_effort: str = "",
    schema_version: int = 2,
    event_time: object = "2026-08-01T10:00:00Z",
    session_id: str | None = None,
    id: str | None = None,
    ref: str | None = None,
    decided_by: str | None = None,
    reviewers: list[str] | None = None,
) -> dict:
    """A review-narrative-ledger row with a subset of the fields review-ledger.sh writes.

    round=None omits the key, the shape of a row from before schema v2. review-ledger.sh never writes a null round.
    session_id=None omits the key, the shape of a schema v2 row.
    The transcript_analysis readers read no schema_version field.
    """
    row = {
        "schema_version": schema_version,
        "finding": finding,
        "disposition": disposition,
        "rationale": rationale,
        "source": source,
        "authoring_agent": authoring_agent,
        "authoring_effort": authoring_effort,
        "event_time": event_time,
    }
    if round is not None:
        row["round"] = round
    if session_id is not None:
        row["session_id"] = session_id
    for key, value in (("id", id), ("ref", ref), ("decided_by", decided_by), ("reviewers", reviewers)):
        if value is not None:
            row[key] = value
    return row


def _write_named_ledger_file(
    config_dir_root: Path, repo_hash: str, name_slot: str, rows: list[dict],
) -> Path:
    ledger_dir = config_dir_root / LEDGER_DIRNAME
    ledger_dir.mkdir(parents=True, exist_ok=True)
    path = ledger_dir / f"{repo_hash}.{name_slot}.jsonl"
    _write_jsonl(path, rows)
    return path


def _write_ledger_file(
    config_dir_root: Path, session_id: str, rows: list[dict], *, repo_hash: str = "0" * 64,
) -> Path:
    """Write a session-keyed ledger file, the kind review-ledger.sh uses on a detached HEAD or the default branch.

    A row without a `session_id` is attributed to the session in this filename.
    Attribution ignores the repo hash, so `repo_hash` defaults to a placeholder.
    """
    return _write_named_ledger_file(config_dir_root, repo_hash, session_id, rows)


def _write_branch_ledger_file(
    config_dir_root: Path, branch_hash: str, rows: list[dict], *, repo_hash: str = "0" * 64,
) -> Path:
    """Write a branch-keyed ledger file. A row needs its own `session_id`, since the filename names no session."""
    return _write_named_ledger_file(config_dir_root, repo_hash, branch_hash, rows)


def _write_this_repo_ledger_file(config_dir_root: Path, worktree_path: str | Path, slot: str, rows: list[dict]) -> Path:
    """Write one ledger file named for `worktree_path`, as review-ledger.sh names a file for the path it ran in."""
    return _write_named_ledger_file(config_dir_root, publication_scope._ledger_repo_hash(str(worktree_path)), slot, rows)
