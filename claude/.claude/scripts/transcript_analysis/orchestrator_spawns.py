"""Find and read the own transcript of each review-orchestrator spawn on a round-open record.

A main-thread review-orchestrator dispatch runs its round in its own transcript, a sidecar in
the session's flat subagents/ directory that corpus._index_subagent_dispatches joins to the
dispatch by `toolUseId`. iter_spawn_transcripts yields one item per spawn block, carrying that
sidecar's parsed records. Each caller keeps its own projection of those records.

Callers: author_outcome.py and reviewer_yield.py.

Imports corpus and review_rounds by module (attribute access), matching review_rounds.py's
own cross-module discipline.

From the caller's records `iter_spawn_transcripts` reads no free-text field (prompt, description,
args), itself or through review_rounds.spawn_round_skill. It never reads a sidecar record's content
beyond parsing it. It parses a sidecar only when the caller asks for that item.

A caller that keeps at most one item has at most two parsed sidecars live at once, the peak being the
next item's parse. The generator keeps the last yielded item's records until one of these happens:
- it has parsed the next item's sidecar
- the next block has a non-str or empty `id`, or no index entry, which rebinds the records
- the generator finishes
- the generator closes

A loop variable stays bound to its last item after the loop ends.
"""
from __future__ import annotations

from collections.abc import Collection, Iterator
from pathlib import Path
from typing import NamedTuple

from transcript_analysis import corpus, review_rounds


class SpawnTranscript(NamedTuple):
    """One spawn block on a round-open record.

    `records` is the spawn's sidecar as corpus._parse_jsonl_records returns it, not deduped by
    requestId. It is None when no records can be obtained: the block's `id` is not a str or is empty,
    the id has no index entry, or its sidecar cannot be read or parses to no records.

    `records` is raw transcript content: dispatch prompts, reviewed diffs and reviewer findings.
    A caller projects it into derived facts at once, and never retains or emits it.
    """

    spawn_idx: int
    tool_use_id: str | None
    round_skill: str
    records: list[dict] | None


def iter_spawn_transcripts(
    jsonl: Path, records: list[dict], round_open_indices: Collection[int],
    *, dispatch_index: dict[str, tuple[Path, str | None]] | None = None,
) -> Iterator[SpawnTranscript]:
    """One SpawnTranscript per spawn block that review_rounds.spawn_round_skill maps to a
    review skill, on each assistant record of `records` at an index in `round_open_indices`.

    Items come in ascending record order, and in block order within a record, so two spawn
    blocks in one record give two items sharing one spawn_idx. An index whose record is not an
    assistant record yields nothing. Filtering sidechain records or non-round-open records is
    the caller's, through the indices it passes.

    The sidecar of every spawn block that review_rounds.spawn_round_skill maps is read, so a
    caller that wants one skill filters on `round_skill` after the read.

    `round_open_indices` must come from a round-open detector over the same `records`.
    A passed `dispatch_index` is used as is. When it is None, the generator builds one from
    corpus._index_subagent_dispatches(jsonl), at most once, and only when a spawn block exists.
    A passed index is meant to come from corpus._index_subagent_dispatches for the same `jsonl`.
    The generator does not check which session a passed index belongs to, so an index from another
    session attributes that session's sidecars.
    """
    for spawn_idx in sorted(set(round_open_indices)):
        rec = records[spawn_idx]
        if rec.get("type") != "assistant":
            continue
        for block in (rec.get("message") or {}).get("content") or []:
            round_skill = review_rounds.spawn_round_skill(block)
            if round_skill is None:
                continue
            if dispatch_index is None:
                dispatch_index, _meta_read_errors = corpus._index_subagent_dispatches(jsonl)
            raw_id = block.get("id")
            tool_use_id = raw_id if isinstance(raw_id, str) and raw_id else None
            entry = dispatch_index.get(tool_use_id) if tool_use_id is not None else None
            sidecar_records = corpus._parse_jsonl_records(entry[0]) if entry is not None else None
            yield SpawnTranscript(spawn_idx, tool_use_id, round_skill, sidecar_records or None)
