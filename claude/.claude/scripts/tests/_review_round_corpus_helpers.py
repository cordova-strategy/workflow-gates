"""Transcript corpus builders shared across the transcript-analysis test modules."""
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from transcript_analysis import corpus, review_rounds, reviewer_yield

from ._report_output_helpers import _table_cols
from .conftest import (
    _agent_use,
    _asst,
    _edit_use,
    _priced,
    _skill_block,
    _tool_result,
    _user_msg,
    _write_jsonl,
    _write_subagent_dispatch,
    _write_use,
)

_ORCHESTRATOR_AGENT_TYPE = "review-orchestrator"

# A second round-opening agent type and the skill it opens, for tests that map the pair into review_rounds.
_OTHER_ROUND_AGENT_TYPE = "plan-review-orchestrator"
_OTHER_ROUND_SKILL = "plan-review"

# Stand-ins for a one-round session: the orchestrator's spawn and return, and a nested reviewer's dispatch and result.
_SESSION_ID = "sess-1"
_SPAWN_TS = "2026-08-01T10:00:00.000Z"
_RETURN_TS = "2026-08-01T10:10:00.000Z"
_NESTED_DISPATCH_TS = "2026-08-01T10:01:00.000Z"
_NESTED_RESULT_TS = "2026-08-01T10:02:00.000Z"
_ZERO_FINDING_VERDICT = "**No testing concerns**"

# Plain-ASCII prefix opening every leak sentinel. Output holding it means a subcommand printed a field it must not.
# It is 8 characters so that a sentinel cut to 8 or 12 characters, as some commands cut a session id, still holds it.
_LEAK_SENTINEL_PREFIX = "LEAKSENT"


def _leak_sentinel(field_name: str) -> str:
    return f"{_LEAK_SENTINEL_PREFIX}-{field_name}"


def _texts_carrying_leak_sentinel(captured_streams: str, caplog, recwarn) -> list[str]:
    """The captured stream text, log messages and warning messages that hold a leak sentinel."""
    texts = [
        captured_streams,
        *(record.getMessage() for record in caplog.records),
        *(str(warning.message) for warning in recwarn),
    ]
    return [text for text in texts if _LEAK_SENTINEL_PREFIX in text]


# A record outside the transcript format: the current decode contract raises AttributeError on a non-string
# timestamp. Tests pinning that raise (and its rounds_only containment) share this one literal.
_NON_STRING_TIMESTAMP_RECORD = {"type": "user", "timestamp": 12345}


def _priced_with_classes(model: str, base: int, **kwargs) -> dict:
    """A priced record whose five token classes hold the distinct nonzero counts _token_classes(base) returns."""
    return _priced(
        model, input=base + 1, output=base + 2, cache_read=base + 3, ephemeral_1h=base + 4, ephemeral_5m=base + 5,
        **kwargs,
    )


def _token_classes(base: int) -> dict[str, int]:
    return {
        "input": base + 1, "output": base + 2, "cache_read": base + 3,
        "cache_write_1h": base + 4, "cache_write_5m": base + 5,
    }


def _malformed_usage_turn(
    usage, *, ts: str, branch: str = "feat", model: str = "claude-sonnet-5", content=None,
    request_id: str | None = None,
) -> dict:
    """An assistant record whose usage is `usage`, a value the pricing gate must reject."""
    turn = _asst(model, branch=branch, ts=ts, content=content, request_id=request_id)
    turn["message"]["usage"] = usage
    return turn


def _dispatch_block_with_free_text(tool_use_id: str, subagent_type: str, *, tool_name: str = "Agent") -> dict:
    """An Agent/Task tool_use block whose every input key except
    subagent_type carries a sentinel."""
    block = _agent_use(tool_use_id, subagent_type, tool_name=tool_name)
    block["input"].update({
        "description": _leak_sentinel(f"{tool_use_id}-description"),
        "prompt": _leak_sentinel(f"{tool_use_id}-prompt"),
        "name": _leak_sentinel(f"{tool_use_id}-name"),
    })
    return block


def _skill_block_with_args_sentinel(tool_use_id: str, skill: str = "code-review") -> dict:
    """A Skill tool_use block whose `args`, a field that can carry a local path, holds a sentinel."""
    block = _skill_block(tool_use_id, skill)
    block["input"]["args"] = _leak_sentinel(f"{tool_use_id}-args")
    return block


def _orchestrator_spawn_record(
    tool_use_id: str, *, ts: str, branch: str = "feat", tool_name: str = "Agent", extra_blocks: tuple = (),
) -> dict:
    """A main-thread priced assistant record ($0.20) that dispatches a
    review-orchestrator."""
    return _priced(
        "claude-sonnet-5", input=100_000, branch=branch, ts=ts,
        content=[
            *extra_blocks,
            {"type": "text", "text": _leak_sentinel(f"{tool_use_id}-assistant-text")},
            _dispatch_block_with_free_text(tool_use_id, _ORCHESTRATOR_AGENT_TYPE, tool_name=tool_name),
        ],
    )


def _orchestrator_return_record(tool_use_id: str, *, ts: str, branch: str = "feat") -> dict:
    return _user_msg(
        [_tool_result(tool_use_id, _leak_sentinel(f"{tool_use_id}-result"))], branch=branch, ts=ts,
    )


def _as_sidechain(record: dict) -> dict:
    record["isSidechain"] = True
    return record


def _spy_on_dispatch_index_builds(monkeypatch) -> list[Path]:
    """Wrap corpus._index_subagent_dispatches and return the list each call appends its session file to."""
    real_index = corpus._index_subagent_dispatches
    built_for: list[Path] = []

    def _counting_index(jsonl):
        built_for.append(jsonl)
        return real_index(jsonl)

    monkeypatch.setattr(corpus, "_index_subagent_dispatches", _counting_index)
    return built_for


def _spy_on_sidecar_parses(monkeypatch) -> list[Path]:
    """Wrap corpus._parse_jsonl_records and return the list each call appends its path to."""
    real_parse = corpus._parse_jsonl_records
    parsed: list[Path] = []

    def _counting_parse(jsonl):
        parsed.append(jsonl)
        return real_parse(jsonl)

    monkeypatch.setattr(corpus, "_parse_jsonl_records", _counting_parse)
    return parsed


def _map_another_agent_type_to_another_round_skill(monkeypatch) -> None:
    """Map _OTHER_ROUND_AGENT_TYPE to _OTHER_ROUND_SKILL in review_rounds' round-open table, which holds one entry."""
    monkeypatch.setitem(review_rounds._ROUND_OPEN_AGENT_SKILLS, _OTHER_ROUND_AGENT_TYPE, _OTHER_ROUND_SKILL)


def _write_orchestrator_transcript(
    fake_projects: Path, session_id: str, tool_use_id: str, records: list[dict],
    *, description: str = "review", agent_type: str = _ORCHESTRATOR_AGENT_TYPE,
) -> None:
    """Write one round-opening dispatch's transcript and sidecar in the
    session's flat subagents/ directory. Every record is stamped isSidechain
    the way the harness writes a subagent transcript, so no caller can omit it.
    The stamp mutates the caller's dicts in place, so a caller that compares
    against them must build its expected records separately."""
    for rec in records:
        rec["isSidechain"] = True
    _write_subagent_dispatch(
        fake_projects, session_id, f"agent-{tool_use_id}", tool_use_id, records,
        agent_type=agent_type, description=description,
    )


def _write_orchestrator_subagent_tree(
    proj: Path, session_id: str, *, orchestrator_tool_use_id: str = "o1", branch: str = "feat",
) -> None:
    """The orchestrator's own transcript ($0.20: its Skill call plus a nested
    reviewer dispatch) and that reviewer's depth-2 transcript ($1.00), both in
    the session's flat subagents/ directory with isSidechain on every record."""
    orchestrator_records = [
        _as_sidechain(_priced(
            "claude-sonnet-5", input=100_000, branch=branch, ts="2026-08-01T10:00:10.000Z",
            content=[
                {"type": "text", "text": _leak_sentinel("orchestrator-text")},
                {
                    "type": "tool_use", "id": "inner-skill", "name": "Skill",
                    "input": {"skill": "code-review", "args": _leak_sentinel("skill-args")},
                },
                _dispatch_block_with_free_text("n1", "staff-sdet"),
            ],
        )),
    ]
    reviewer_records = [
        _as_sidechain(_priced(
            "claude-sonnet-5", input=500_000, branch=branch, ts="2026-08-01T10:00:20.000Z",
            content=[{"type": "text", "text": _leak_sentinel("reviewer-text")}],
        )),
    ]
    _write_subagent_dispatch(
        proj, session_id, "agent-o", orchestrator_tool_use_id, orchestrator_records,
        agent_type=_ORCHESTRATOR_AGENT_TYPE, description=_leak_sentinel("orchestrator-meta-description"),
    )
    _write_subagent_dispatch(
        proj, session_id, "agent-n", "n1", reviewer_records,
        agent_type="staff-sdet", description=_leak_sentinel("reviewer-meta-description"), spawn_depth=2,
    )


def _write_orchestrator_free_text_corpus(
    proj: Path, session_id: str = "sess-1", branch: str = "feat", *, with_slash_round_and_unpriced_marker_model: bool = False,
) -> None:
    """A main-thread code-writer dispatch, then an orchestrator round, then a fresh prompt.

    with_slash_round_and_unpriced_marker_model appends a `/slash` plan-review round whose command args and
    one unpriced turn's model ID carry sentinels.
    """
    records = [
        _priced(
            "claude-sonnet-5", input=100_000, branch=branch, ts="2026-08-01T09:59:00.000Z",
            content=[_dispatch_block_with_free_text("w1", "code-writer")],
        ),
        _user_msg(
            [_tool_result("w1", _leak_sentinel("w1-result"))], branch=branch, ts="2026-08-01T09:59:30.000Z",
        ),
        _orchestrator_spawn_record("o1", ts="2026-08-01T10:00:00.000Z", branch=branch),
        _orchestrator_return_record("o1", ts="2026-08-01T10:01:00.000Z", branch=branch),
        _user_msg(_leak_sentinel("user-prompt"), branch=branch, ts="2026-08-01T10:05:00.000Z"),
    ]
    if with_slash_round_and_unpriced_marker_model:
        records += [
            _user_msg(
                f"<command-name>/plan-review</command-name><command-args>{_leak_sentinel('slash-args')}</command-args>",
                branch=branch, ts="2026-08-01T10:06:00.000Z",
            ),
            _priced(
                _leak_sentinel("marker-model"), input=1_000, branch=branch, ts="2026-08-01T10:07:00.000Z",
            ),
            _user_msg("thanks", branch=branch, ts="2026-08-01T10:08:00.000Z"),
        ]
    _write_jsonl(proj / f"{session_id}.jsonl", records)
    _write_orchestrator_subagent_tree(proj, session_id, branch=branch)


_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.000Z"


def _shifted_ts(ts: str, seconds: int) -> str:
    """`ts` moved by `seconds`, in the whole-second form transcripts carry."""
    return (datetime.strptime(ts, _TIMESTAMP_FORMAT).replace(tzinfo=UTC) + timedelta(seconds=seconds)).strftime(
        _TIMESTAMP_FORMAT
    )


class _NestedReviewer(NamedTuple):
    """One reviewer an orchestrator dispatches.

    records_after_result places the reviewer's own records, findings write included, one second after its
    paired result, the shape a background-run reviewer leaves. has_sidecar False writes the dispatch block and
    its result but no sidecar, so verdict_text is never written. tool_name is the dispatch block's tool name.
    """

    tool_use_id: str
    dispatch_ts: str
    result_ts: str
    verdict_text: str
    agent_type: str = "staff-sdet"
    findings_write_path: str | None = None
    findings_write_content: str = "findings written"
    cwd: str | None = None
    records_after_result: bool = False
    has_sidecar: bool = True
    tool_name: str = "Agent"


class _NestedCodeWriter(NamedTuple):
    """One code-writer an orchestrator dispatches, whose sidecar holds a single Edit of `edit_path` at `edit_ts`."""

    tool_use_id: str
    edit_ts: str
    edit_path: str
    agent_type: str = "code-writer"


def _orchestrator_reviewer_round(
    fake_projects: Path, session_id: str, orchestrator_tool_use_id: str, *, spawn_ts: str, return_ts: str,
    reviewers: Sequence[_NestedReviewer] = (), code_writers: Sequence[_NestedCodeWriter] = (), branch: str = "feat",
    spawn_extra_blocks: Sequence[dict] = (), orchestrator_extra_blocks: Sequence[dict] = (),
    record_cwd: str | None = None,
) -> list[dict]:
    """Write an orchestrator's transcript holding the given nested dispatches and every nested sidecar at depth 2.

    Every nested dispatch block, paired result and sidecar description carries a leak sentinel. The extra
    blocks go on the main-thread spawn record and in a record opening the orchestrator's own transcript.
    record_cwd, when given, is the `cwd` of every record of the orchestrator's transcript and of the returned
    main-thread records.

    Returns the main-thread spawn and return records, for the caller's session file. No task-notification
    record is written.
    """
    orchestrator_records: list[dict] = []
    if orchestrator_extra_blocks:
        orchestrator_records.append(_asst(
            "claude-sonnet-5", sidechain=True, ts=_shifted_ts(spawn_ts, 1), branch=branch,
            content=list(orchestrator_extra_blocks),
        ))
    for reviewer in reviewers:
        orchestrator_records.append(_asst(
            "claude-sonnet-5", sidechain=True, ts=reviewer.dispatch_ts, branch=branch,
            content=[_dispatch_block_with_free_text(
                reviewer.tool_use_id, reviewer.agent_type, tool_name=reviewer.tool_name,
            )],
        ))
        orchestrator_records.append(_user_msg(
            [_tool_result(reviewer.tool_use_id, _leak_sentinel(f"{reviewer.tool_use_id}-result"))],
            branch=branch, ts=reviewer.result_ts,
        ))
        if not reviewer.has_sidecar:
            continue
        own_records_ts = _shifted_ts(reviewer.result_ts if reviewer.records_after_result else reviewer.dispatch_ts, 1)
        own_content: list[dict] = []
        if reviewer.findings_write_path is not None:
            own_content.append(_write_use(
                f"{reviewer.tool_use_id}-findings-write", reviewer.findings_write_content,
                path=reviewer.findings_write_path,
            ))
        own_content.append({"type": "text", "text": reviewer.verdict_text})
        own_record = _asst("claude-sonnet-5", sidechain=True, ts=own_records_ts, branch=branch, content=own_content)
        if reviewer.cwd is not None:
            own_record["cwd"] = reviewer.cwd
        _write_subagent_dispatch(
            fake_projects, session_id, f"agent-{reviewer.tool_use_id}", reviewer.tool_use_id, [own_record],
            agent_type=reviewer.agent_type, description=_leak_sentinel(f"{reviewer.tool_use_id}-meta-description"),
            spawn_depth=2,
        )
    for code_writer in code_writers:
        orchestrator_records.append(_asst(
            "claude-sonnet-5", sidechain=True, ts=_shifted_ts(code_writer.edit_ts, -1), branch=branch,
            content=[_dispatch_block_with_free_text(code_writer.tool_use_id, code_writer.agent_type)],
        ))
        orchestrator_records.append(_user_msg(
            [_tool_result(code_writer.tool_use_id, _leak_sentinel(f"{code_writer.tool_use_id}-result"))],
            branch=branch, ts=_shifted_ts(code_writer.edit_ts, 1),
        ))
        _write_subagent_dispatch(
            fake_projects, session_id, f"agent-{code_writer.tool_use_id}", code_writer.tool_use_id,
            [_asst(
                "claude-sonnet-5", sidechain=True, ts=code_writer.edit_ts, branch=branch,
                content=[_edit_use(f"{code_writer.tool_use_id}-edit", path=code_writer.edit_path)],
            )],
            agent_type=code_writer.agent_type,
            description=_leak_sentinel(f"{code_writer.tool_use_id}-meta-description"), spawn_depth=2,
        )
    main_thread_records = [
        _orchestrator_spawn_record(
            orchestrator_tool_use_id, ts=spawn_ts, branch=branch, extra_blocks=tuple(spawn_extra_blocks),
        ),
        _orchestrator_return_record(orchestrator_tool_use_id, ts=return_ts, branch=branch),
    ]
    if record_cwd is not None:
        for record in (*orchestrator_records, *main_thread_records):
            record["cwd"] = record_cwd
    _write_orchestrator_transcript(
        fake_projects, session_id, orchestrator_tool_use_id, orchestrator_records,
        description=_leak_sentinel("orchestrator-meta-description"),
    )
    return main_thread_records


def _nested_reviewer(
    tool_use_id: str = "n1", verdict_text: str = _ZERO_FINDING_VERDICT,
    *, dispatch_ts: str = _NESTED_DISPATCH_TS, result_ts: str = _NESTED_RESULT_TS, **overrides,
) -> _NestedReviewer:
    """A _NestedReviewer at the stand-in timestamps; `overrides` sets its remaining fields."""
    return _NestedReviewer(tool_use_id, dispatch_ts, result_ts, verdict_text, **overrides)


def _write_orchestrator_round_session(
    fake_projects: Path, reviewers: Sequence[_NestedReviewer] = (),
    *, code_writers: Sequence[_NestedCodeWriter] = (), extra_records: Sequence[dict] = (),
    session_id: str = _SESSION_ID, spawn_ts: str = _SPAWN_TS,
) -> list[dict]:
    """One session whose single orchestrator round, id `o1`, runs the given nested dispatches.

    Returns the session file's records: extra_records, then the round's main-thread records.
    """
    round_records = _orchestrator_reviewer_round(
        fake_projects, session_id, "o1", spawn_ts=spawn_ts, return_ts=_RETURN_TS,
        reviewers=reviewers, code_writers=code_writers,
    )
    records = [*extra_records, *round_records]
    _write_jsonl(fake_projects / f"{session_id}.jsonl", records)
    return records


def _write_inline_reviewer(
    fake_projects: Path, session_id: str, tool_use_id: str, verdict_text: str,
    *, agent_type: str = "staff-sdet", dispatch_ts: str = "2026-08-01T09:50:00.000Z",
    result_ts: str = "2026-08-01T09:50:30.000Z", tool_name: str = "Agent",
) -> list[dict]:
    """A main-thread dispatch of `agent_type` with its paired result and depth-1 sidecar.

    Returns the two main-thread records, for the caller's session file.
    """
    _write_subagent_dispatch(
        fake_projects, session_id, f"agent-{tool_use_id}", tool_use_id,
        [_asst("claude-sonnet-5", sidechain=True, content=[{"type": "text", "text": verdict_text}])],
        agent_type=agent_type,
    )
    return [
        _asst("claude-opus-4-7", ts=dispatch_ts, content=[_agent_use(tool_use_id, agent_type, tool_name=tool_name)]),
        _user_msg([_tool_result(tool_use_id, "ok")], ts=result_ts),
    ]


def _compute_reviewer_yield(fake_projects: Path, *, since_ts: float | None = None, until_ts: float | None = None) -> dict:
    """reviewer_yield.compute_reviewer_yield_data over every session in the fake corpus, subagent files merged."""
    return reviewer_yield.compute_reviewer_yield_data(
        corpus.iter_sessions(fake_projects.parent, include_subagents=True), since_ts=since_ts, until_ts=until_ts,
    )


# The bucket labels table 2 prints in its Bucket column, its heading, and the openings of the coverage line and
# the table-2 share footer.
_FINDINGS_FOUND_BUCKET = "findings-found"
_ZERO_FINDING_BUCKET = "zero-finding"
_TABLE2_HEADING = "## Reviewer-agent cited-path edit overlap"
_COVERAGE_LINE_PREFIX = "(review-orchestrator dispatches:"
_SHARE_LINE_PREFIX = "(Rates pool"


def _table1_cols(out: str, agent_type: str = "staff-sdet") -> dict[str, str]:
    """The cells of `agent_type`'s row in reviewer-yield's first `AgentType` table."""
    return _table_cols(out, header_contains="AgentType", row_contains=agent_type, row_startswith=True, occurrence=1)


def _table2_cols(
    out: str, bucket: str = _FINDINGS_FOUND_BUCKET, agent_type: str = "staff-sdet",
) -> dict[str, str]:
    """The cells of `agent_type`'s `bucket` row in reviewer-yield's second `AgentType` table."""
    return _table_cols(
        out, header_contains="AgentType", row_contains=[agent_type, bucket], row_startswith=True, occurrence=2,
    )


def _expected_coverage_line(read: int, unreadable: int, unresolved: int) -> str:
    """The line reviewer-yield prints under table 1 and cost-ledger prints on stderr, spelled out.

    Each count carries a thousands separator, as the printed line does.
    """
    return (
        f"{_COVERAGE_LINE_PREFIX} {read:,} read, {unreadable:,} had no readable transcript;"
        f" {unresolved:,} reviewer dispatches on a read transcript had no sidecar and are not counted)"
    )


def _expected_share_line(findings_found: tuple[int, int], zero_finding: tuple[int, int]) -> str:
    """The table-2 footer, spelled out. Each argument is one bucket's (orchestrated Active, Active)."""
    return (
        f"{_SHARE_LINE_PREFIX} main-thread and review-orchestrator dispatches."
        f" Active from review-orchestrator dispatches: {_FINDINGS_FOUND_BUCKET} {findings_found[0]} of"
        f" {findings_found[1]}, {_ZERO_FINDING_BUCKET} {zero_finding[0]} of {zero_finding[1]}.)"
    )


_LEAK_SENTINEL_REVIEWER_TYPE = f"staff-{_leak_sentinel('reviewer-type')}"

# Counts the leak corpus prints, spelled out so each test asserts them without deriving them from production code.
_LEAK_CORPUS_REVIEWER_DISPATCHES = 3
# The coverage line's (read, unreadable, unresolved) counts.
_LEAK_CORPUS_COVERAGE_COUNTS = (1, 1, 1)
_LEAK_CORPUS_META_READ_ERRORS = 1


def _write_orchestrator_reviewer_leak_corpus(
    fake_projects: Path, session_id: str = _leak_sentinel("session-id"), *, reviewer_type: str = _LEAK_SENTINEL_REVIEWER_TYPE,
) -> None:
    """One session whose orchestrator round holds three nested reviewers with a code-writer edit behind two of
    them, a nested reviewer with no sidecar, and then an orchestrator spawn whose sidecar parses to no records.

    A leak sentinel sits in each of these places:
    - the session id, every id, cwd, reviewer type and sidecar description
    - the directory and the final component of every cited, blob-cited and findings-target path
    - the free text of every dispatch block (description, prompt, name) and paired result
    - a Skill block's `args` and an assistant text block on the orchestrator's transcript
    - a Skill block's `args` on the main thread
    - the main-thread spawn record's assistant text
    - the `cwd` of every orchestrator and main-thread round record
    - the subagent type of one nested code-writer dispatch
    - the two findings-file write blobs that cite nothing
    - a malformed line in a read sidecar
    - a malformed line in the unreadable spawn's sidecar
    - a `.meta.json` that is not valid JSON

    A sentinel in a field the code must never read has no printed count to move, so only the absence
    assertions cover it. `reviewer_type` replaces the sentinel reviewer type, so a run without `--redact` can
    print it.

    Three channels move a printed count, so a regression that stops reading one fails a test:
    - The first reviewer's verdict cites a path relative to its sentinel cwd, so the cwd moves the Edited count.
    - The second reviewer's only citation is in its findings-file write blob, so the blob moves the Edited count.
    - The third reviewer's only citation is its own findings-file write target, so the self-reference
      exclusion keeps the Cited count at two, not three.

    The malformed `.meta.json` is a counted read error, so it adds a `meta.json files failed to parse` count that
    a corpus without it does not print.
    """
    cwd = f"/repo/{_leak_sentinel('cwd')}"
    relative_cited_path = f"{_leak_sentinel('cited-dir')}/{_leak_sentinel('cited-file')}.py"
    blob_cited_path = f"/repo/{_leak_sentinel('blob-cited-dir')}/{_leak_sentinel('blob-cited-file')}.py"
    first_findings_target = f"/repo/{_leak_sentinel('findings-target')}/{_leak_sentinel('findings-target-file')}.md"
    blob_findings_target = (
        f"/repo/{_leak_sentinel('blob-findings-target')}/{_leak_sentinel('blob-findings-target-file')}.md"
    )
    own_findings_target = (
        f"/repo/{_leak_sentinel('own-findings-target')}/{_leak_sentinel('own-findings-target-file')}.md"
    )
    first_reviewer_id = _leak_sentinel("reviewer-id")
    unreadable_spawn_id = _leak_sentinel("unreadable-spawn-id")
    round_records = _orchestrator_reviewer_round(
        fake_projects, session_id, _leak_sentinel("orchestrator-id"),
        spawn_ts="2026-08-01T10:00:00.000Z", return_ts="2026-08-01T10:02:00.000Z",
        spawn_extra_blocks=[_skill_block_with_args_sentinel("main-thread-skill")],
        orchestrator_extra_blocks=[
            _skill_block_with_args_sentinel("orchestrator-skill"),
            {"type": "text", "text": _leak_sentinel("orchestrator-assistant-text")},
        ],
        record_cwd=f"/repo/{_leak_sentinel('orchestrator-cwd')}",
        reviewers=[
            _NestedReviewer(
                first_reviewer_id, "2026-08-01T10:00:10.000Z", "2026-08-01T10:00:20.000Z",
                f"Found 1 issue in {relative_cited_path} and {first_findings_target} needing a fix",
                agent_type=reviewer_type, findings_write_path=first_findings_target,
                findings_write_content=_leak_sentinel("first-findings-blob"), cwd=cwd,
            ),
            _NestedReviewer(
                _leak_sentinel("blob-reviewer-id"), "2026-08-01T10:00:15.000Z", "2026-08-01T10:00:25.000Z",
                "Found 1 issue in the findings file", agent_type=reviewer_type,
                findings_write_path=blob_findings_target,
                findings_write_content=f"The defect is in {blob_cited_path}",
            ),
            _NestedReviewer(
                _leak_sentinel("self-cited-reviewer-id"), "2026-08-01T10:00:12.000Z", "2026-08-01T10:00:22.000Z",
                f"Found 1 issue in {own_findings_target} needing a fix",
                agent_type=reviewer_type, findings_write_path=own_findings_target,
                findings_write_content=_leak_sentinel("self-cited-findings-blob"),
            ),
            _NestedReviewer(
                _leak_sentinel("unresolved-reviewer-id"), "2026-08-01T10:00:30.000Z", "2026-08-01T10:00:40.000Z",
                "", agent_type=reviewer_type, has_sidecar=False,
            ),
        ],
        code_writers=[
            _NestedCodeWriter(
                _leak_sentinel("code-writer-id"), "2026-08-01T10:01:00.000Z", f"{cwd}/{relative_cited_path}",
                agent_type=_leak_sentinel("code-writer-type"),
            ),
            _NestedCodeWriter(_leak_sentinel("blob-code-writer-id"), "2026-08-01T10:01:10.000Z", blob_cited_path),
        ],
    )
    _write_jsonl(fake_projects / f"{session_id}.jsonl", [
        *round_records,
        _orchestrator_spawn_record(unreadable_spawn_id, ts="2026-08-01T10:03:00.000Z"),
        _orchestrator_return_record(unreadable_spawn_id, ts="2026-08-01T10:03:30.000Z"),
    ])
    _plant_unusable_sidecar_content(fake_projects, session_id, first_reviewer_id, unreadable_spawn_id)


def _plant_unusable_sidecar_content(
    fake_projects: Path, session_id: str, read_sidecar_tool_use_id: str, unparseable_spawn_tool_use_id: str,
) -> None:
    """Add sentinel content the readers must skip or count without echoing it.

    A malformed line follows the records of the sidecar of `read_sidecar_tool_use_id`. The sidecar of
    `unparseable_spawn_tool_use_id` holds only a malformed line, so it parses to no records. A further
    `.meta.json`, paired with no dispatch, is not valid JSON.
    """
    subagent_dir = fake_projects / session_id / corpus.SUBAGENT_SUBDIR
    with (subagent_dir / f"agent-{read_sidecar_tool_use_id}.jsonl").open("a") as read_sidecar:
        read_sidecar.write(f"{{{_leak_sentinel('malformed-sidecar-line')}\n")
    _write_subagent_dispatch(
        fake_projects, session_id, f"agent-{unparseable_spawn_tool_use_id}", unparseable_spawn_tool_use_id, [],
        agent_type=_ORCHESTRATOR_AGENT_TYPE, description=_leak_sentinel("unparseable-spawn-meta-description"),
    )
    with (subagent_dir / f"agent-{unparseable_spawn_tool_use_id}.jsonl").open("a") as unparseable_sidecar:
        unparseable_sidecar.write(f"{{{_leak_sentinel('unparseable-sidecar-line')}\n")
    (subagent_dir / "agent-malformed-meta.meta.json").write_text(f'{{"toolUseId": "{_leak_sentinel("malformed-meta")}')
