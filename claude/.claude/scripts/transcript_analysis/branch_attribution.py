"""Per-record branch attribution: which branch each transcript record counts toward.

`session_scan.py` imports this module, never the reverse. The attribution rules are documented in
`docs/transcript-analysis-attribution.md`, in the "Subagent attribution", "Detached-`HEAD` attribution" and
"Pre-branch default-branch attribution" blocks.

Imports its package dependencies by module (attribute access, not by name) -- see scope.py's own top-of-file comment
for why.
"""
from __future__ import annotations

import bisect
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from transcript_analysis import corpus, cwd_scope

# The harness's ephemeral-isolation branch name for an `isolation: "worktree"`
# subagent dispatch (see claude/.claude/CLAUDE.md's Agent Briefing section) —
# not a claim about which branch the dispatched work belongs to.
_WORKTREE_AGENT_BRANCH_PREFIX = "worktree-agent-"

# Mirrors _lib_default_branch_or_guess's candidate list in claude/.claude/hooks/_lib.sh.
_DEFAULT_BRANCH_CANDIDATES: frozenset[str] = frozenset({"main", "master", "develop"})

# What Claude Code records as a record's gitBranch on a detached checkout.
_DETACHED_HEAD_BRANCH = "HEAD"


class _PreBranchRun(NamedTuple):
    """A session's leading default-branch run: records timestamped before
    boundary_ts count toward successor_branch, the first real branch the
    session's main thread enters."""

    successor_branch: str
    boundary_ts: float


class _NamedRecords(NamedTuple):
    """The timestamps and recorded names, in timestamp order, of one `cwd`'s main-thread records that carry a name
    other than detached `HEAD`."""

    timestamps: list[float]
    names: list[str]


class _SessionBranchContext(NamedTuple):
    """Per-session state every per-record --branches consumer attributes
    against; build it with _session_branch_context, once per session."""

    branch_index: list[tuple[float, str]]
    index_timestamps: list[float]
    pre_branch_run: _PreBranchRun | None
    # _main_thread_branch of the first tagged main-thread record in file order; consulted only
    # when branch_index is empty (no main-thread record carries a parseable timestamp).
    untimed_main_branch: str | None
    # The branches a detached-HEAD record can count toward.
    branch_homes: cwd_scope.BranchHomes
    # Keyed by the `cwd` text exactly as recorded.
    named_by_cwd: dict[str, _NamedRecords]
    # A further test a detached-HEAD record must pass to count; None applies none.
    record_in_repo: Callable[[dict], bool] | None


def _branch_tag(rec: dict) -> str | None:
    """A record's own gitBranch when it is a non-empty string, else None.
    A malformed (non-string) tag is treated like an absent one."""
    tag = rec.get("gitBranch")
    return tag if tag and isinstance(tag, str) else None


def _session_branch_index(records: Sequence[dict]) -> list[tuple[float, str, dict]]:
    """Build one session's sorted (timestamp, gitBranch, record) index from its own
    main-thread (non-sidechain) records — the source of the timeline _timeline_entry
    resolves every sidechain record's branch against, and of the records
    _branch_on_both_sides reads.
    Built fresh per session, from that session's records alone. Unlike
    cmd_review_trace's position-based carry-forward (see its docstring), this
    index is timestamp-ordered and per-session, so it can cross the
    main-file/subagents-subdirectory boundary. A record with no parseable
    timestamp cannot be placed in timestamp order and is excluded, and so is
    a record whose gitBranch is not a string.
    Entries sort by (timestamp, recorded branch name), so entries sharing a
    timestamp order by that name, not by file order.
    """
    index: list[tuple[float, str, dict]] = []
    for main_rec in records:
        # Skipping sidechain records is a disclosure invariant:
        # every branch this index yields was recorded by the session's main thread.
        # That guarantee depends on every subagent-file record carrying the flag
        # (see docs/transcript-analysis-attribution.md, Limits).
        if bool(main_rec.get("isSidechain")):
            continue
        main_branch = _branch_tag(main_rec)
        if main_branch is None:
            continue
        main_ts = corpus._parse_ts(main_rec.get("timestamp"))
        if main_ts is None:
            continue
        index.append((main_ts, main_branch, main_rec))
    index.sort(key=lambda entry: entry[:2])
    return index


def _names_no_pr_branch(branch: str) -> bool:
    """True for a gitBranch no PR can be opened from: a detached checkout or
    a harness `worktree-agent-*` isolation branch."""
    return branch == _DETACHED_HEAD_BRANCH or branch.startswith(_WORKTREE_AGENT_BRANCH_PREFIX)


def _branch_never_joins_a_pr(branch: str) -> bool:
    """True for a head branch name that no branch-to-PR join may use."""
    return branch in _DEFAULT_BRANCH_CANDIDATES or _names_no_pr_branch(branch)


def _pre_branch_run(branch_index: Sequence[tuple[float, str]]) -> _PreBranchRun | None:
    """Find a session's leading default-branch run from its branch index.

    Entries naming no PR branch (_names_no_pr_branch) are skipped. Returns
    None when no entries remain or the first remaining entry is not a
    default-branch candidate. Otherwise returns the first remaining
    non-candidate entry as the run's successor and boundary, or None when
    the session never leaves the candidates.
    The index orders entries that share a timestamp by branch name, so when
    the first two distinct-branch entries share one, the name order decides
    whether a run exists.
    """
    # Any tagged main-thread record type feeds the index, so one earlier stale
    # non-default tag disables the leading run; no observed instance.
    remaining = [(ts, branch) for ts, branch in branch_index if not _names_no_pr_branch(branch)]
    if not remaining or remaining[0][1] not in _DEFAULT_BRANCH_CANDIDATES:
        return None
    for entry_ts, entry_branch in remaining:
        if entry_branch not in _DEFAULT_BRANCH_CANDIDATES:
            return _PreBranchRun(entry_branch, entry_ts)
    return None


def _attribute_pre_branch(branch: str | None, ts: float | None, run: _PreBranchRun | None) -> str | None:
    """Return the run's successor branch when `branch` is a default-branch
    candidate recorded strictly before the run's boundary; otherwise return
    `branch` unchanged. An empty or None branch and a None timestamp are
    never remapped."""
    if run is None or branch not in _DEFAULT_BRANCH_CANDIDATES or ts is None or ts >= run.boundary_ts:
        return branch
    return run.successor_branch


def _session_branch_homes(records: Iterable[object]) -> cwd_scope.BranchHomes:
    """Every branch name on the session's main-thread records, setting aside every _branch_never_joins_a_pr name, each
    with its home (see BranchHomes)."""
    homes: cwd_scope.BranchHomes = {}
    for rec in records:
        if not isinstance(rec, dict) or bool(rec.get("isSidechain")):
            continue
        tag = _branch_tag(rec)
        if tag is None or _branch_never_joins_a_pr(tag):
            continue
        if homes.get(tag) is None:
            homes[tag] = cwd_scope._valid_cwd(rec)
    return homes


def _named_records_by_cwd(index_entries: Sequence[tuple[float, str, dict]]) -> dict[str, _NamedRecords]:
    named_by_cwd: dict[str, _NamedRecords] = {}
    for entry_ts, tag, rec in index_entries:
        cwd = cwd_scope._valid_cwd(rec)
        if tag == _DETACHED_HEAD_BRANCH or cwd is None:
            continue
        named = named_by_cwd.setdefault(cwd, _NamedRecords([], []))
        named.timestamps.append(entry_ts)
        named.names.append(tag)
    return named_by_cwd


def _branch_on_both_sides(rec: dict, named_by_cwd: dict[str, _NamedRecords]) -> str | None:
    """The one name carried by the named records nearest a turn, before and after it, in its own `cwd`, and by every
    named record there sharing a timestamp with the turn or with either of those two. None when a side has no such
    record, or these records carry more than one name."""
    cwd = cwd_scope._valid_cwd(rec)
    turn_ts = corpus._parse_ts(rec.get("timestamp"))
    if cwd is None or turn_ts is None or cwd not in named_by_cwd:
        return None
    timestamps, names = named_by_cwd[cwd]
    first_at_turn = bisect.bisect_left(timestamps, turn_ts)
    first_after_turn = bisect.bisect_right(timestamps, turn_ts)
    if first_at_turn == 0 or first_after_turn == len(timestamps):
        return None
    start = bisect.bisect_left(timestamps, timestamps[first_at_turn - 1])
    end = bisect.bisect_right(timestamps, timestamps[first_after_turn])
    deciding_names = set(names[start:end])
    return deciding_names.pop() if len(deciding_names) == 1 else None


def _main_thread_branch(rec: dict, ctx: _SessionBranchContext) -> str | None:
    """A main-thread record's branch before the pre-branch step: its own tag, except that a detached-HEAD record can
    take a branch (docs/transcript-analysis-attribution.md, "Detached-HEAD attribution")."""
    tag = _branch_tag(rec)
    if tag != _DETACHED_HEAD_BRANCH:
        return tag
    if len(ctx.branch_homes) == 1:
        (branch,) = ctx.branch_homes
    else:
        branch = _branch_on_both_sides(rec, ctx.named_by_cwd)
    # A set-aside name is never in branch_homes, so it places nothing.
    home = None if branch is None else ctx.branch_homes.get(branch)
    if (
        home is None
        or not cwd_scope.head_turn_ran_in_branch_checkout(cwd_scope._valid_cwd(rec), branch, home)
        or (ctx.record_in_repo is not None and not ctx.record_in_repo(rec))
    ):
        return tag
    return branch


def _session_branch_context(
    records: Sequence[dict], ancestor_scope: cwd_scope.AncestorCwdScope | None = None, transcript_path: Path | None = None,
) -> _SessionBranchContext:
    """Build the per-session attribution context from the session's records.
    Pass the session's full (deduped) records, before any --since/--until
    filter, so a window never changes which entry is first.

    `ancestor_scope` also limits the detached-HEAD step to records its `record_in_repo` accepts. Where its reader
    dropped records of the session at `transcript_path`, the branches it kept from all of them replace those read
    from `records`.
    """
    if ancestor_scope is not None and transcript_path in ancestor_scope.branch_homes_by_transcript:
        branch_homes = ancestor_scope.branch_homes_by_transcript[transcript_path]
    else:
        branch_homes = _session_branch_homes(records)
    index_entries = _session_branch_index(records)
    recorded_index = [(entry_ts, tag) for entry_ts, tag, _rec in index_entries]
    recorded_context = _SessionBranchContext(
        branch_index=recorded_index,
        index_timestamps=[entry_ts for entry_ts, _tag in recorded_index],
        # Found from the recorded tags, so a placed HEAD record never starts or ends the leading run.
        pre_branch_run=_pre_branch_run(recorded_index),
        untimed_main_branch=None,
        branch_homes=branch_homes,
        named_by_cwd=_named_records_by_cwd(index_entries),
        record_in_repo=None if ancestor_scope is None else ancestor_scope.record_in_repo,
    )
    first_tagged_main_rec = next(
        (rec for rec in records if not bool(rec.get("isSidechain")) and _branch_tag(rec) is not None), None,
    )
    return recorded_context._replace(
        # Replaced in place after the sort, so entries sharing a timestamp keep the order of their recorded tags.
        branch_index=[(entry_ts, _main_thread_branch(rec, recorded_context)) for entry_ts, _tag, rec in index_entries],
        untimed_main_branch=(
            None if first_tagged_main_rec is None else _main_thread_branch(first_tagged_main_rec, recorded_context)
        ),
    )


def _timeline_entry(rec: dict, ctx: _SessionBranchContext) -> tuple[str | None, float | None]:
    """Resolve one record to (branch, timestamp) before the pre-branch step.

    A main-thread record takes _main_thread_branch and keeps its timestamp. A sidechain record
    never uses its own tag: it takes the main-thread timeline entry with the
    largest timestamp <= its own, falling forward to the first entry when
    none precedes it or it carries no parseable timestamp. With an empty
    timeline it takes the first main-thread branch in file order, with no
    timestamp, or None when no main-thread record carries a branch.
    """
    rec_ts = corpus._parse_ts(rec.get("timestamp"))
    if not bool(rec.get("isSidechain")):
        return (_main_thread_branch(rec, ctx), rec_ts)
    if not ctx.branch_index:
        return (ctx.untimed_main_branch, None)
    position = 0 if rec_ts is None else max(bisect.bisect_right(ctx.index_timestamps, rec_ts) - 1, 0)
    entry_ts, entry_branch = ctx.branch_index[position]
    return (entry_branch, entry_ts)


def _attributed_branch(rec: dict, ctx: _SessionBranchContext) -> str | None:
    """Resolve one record's branch for --branches filtering: the timeline step
    (_timeline_entry) followed by the pre-branch step (_attribute_pre_branch).
    Returns None — the "?" sentinel (see cmd_review_trace's docstring for the
    carry-forward convention this parallels) — for a main-thread record
    with no gitBranch, and for a sidechain record in a session with no
    branch-bearing main-thread record.

    corpus._BranchPrefilter relies on every branch this returns being a gitBranch string from the session's own records."""
    return _attribute_pre_branch(*_timeline_entry(rec, ctx), ctx.pre_branch_run)


def _attribute_carried_branch(carried: str | None, rec: dict, ctx: _SessionBranchContext) -> str | None:
    """Apply only the pre-branch step to a branch a positional consumer
    carried forward from the main thread, using the record's own timestamp
    so a record with none is never remapped."""
    return _attribute_pre_branch(carried, corpus._parse_ts(rec.get("timestamp")), ctx.pre_branch_run)
