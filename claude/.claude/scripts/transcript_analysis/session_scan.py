"""The --this-repo admission rule, session iteration over scan roots and their transcript archives with its
scan-gap record, and transcript counting and root attribution.

`scope.py` and `redaction.py` import this module, never the reverse. Callers pass the scan roots.
"""
from __future__ import annotations

import errno
import fnmatch
import hashlib
import os
import stat
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence, Set
from pathlib import Path
from typing import NamedTuple

from transcript_analysis import archived_sessions, branch_attribution, corpus
from transcript_analysis.corpus import (
    _branch_prefilter,
    _BranchPrefilter,
    _projects_glob_steps_to_parent,
    _read_session_file_partitioned,
    iter_sessions,
)
from transcript_analysis.cwd_scope import AncestorCwdScope

# A linked worktree under `<main>/.claude/worktrees/` slugs to the main checkout's slug, this infix, then its directory name.
_WORKTREE_SLUG_INFIX = "--claude-worktrees-"


class _RepoProjectDirMatcher(NamedTuple):
    """The `--this-repo` admission rule for one project-dir name.

    This is the minimization control for any caller that must scope a transcript read to this repo, since transcripts
    under ~/.claude/projects/ span every project on the machine. docs/transcript-analysis.md "Scoping to this repo"
    states what it admits and "Over-inclusions" the cases it admits beyond this repo.

    Comparison is plain `str`, never `fnmatch` or `Path.glob`, so a glob metacharacter in the machine's home or
    username path cannot widen the match.
    """

    live_slugs: frozenset[str]
    worktrees_dir_prefix: str | None

    def is_live(self, name: str) -> bool:
        return name in self.live_slugs

    def admits(self, name: str) -> bool:
        if self.is_live(name):
            return True
        prefix = self.worktrees_dir_prefix
        return prefix is not None and name.startswith(prefix) and len(name) > len(prefix)


def _repo_project_dir_matcher(slugs: Sequence[str]) -> _RepoProjectDirMatcher:
    """`slugs[0]` is the first worktree `git worktree list` prints, as `_repo_scoped_project_slugs` returns it.

    Callers must not reorder `slugs`.

    An empty `slugs` admits nothing: the prefix stays None rather than `""`, which every name would start with.
    """
    prefix = slugs[0] + _WORKTREE_SLUG_INFIX if slugs else None
    return _RepoProjectDirMatcher(frozenset(slugs), prefix)


def _path_stripped_scan_error(exc: OSError) -> OSError:
    """Same exception type, with any embedded absolute path removed from the
    message.

    Mirrors _iter_scoped_sessions' own root-level diagnostic, which uses
    `exc.strerror or 'permission denied'` rather than `str(exc)`. `str(exc)`
    can embed the offending path. `OSError(errno, strerror)` reconstructs
    the correct subclass (e.g. `PermissionError`) from `errno`. A caller
    matching on subclass still sees the same type.
    """
    return OSError(exc.errno, exc.strerror or "permission denied")


# Errnos that mean the entry is absent (the set CPython 3.12's Path.is_dir()/is_file() ignore). Any other OSError propagates.
_ABSENT_ENTRY_ERRNOS = frozenset({errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP})


def _stat_mode_unless_absent(path: Path) -> int | None:
    """`path.stat().st_mode`, or None when the entry is absent (an errno in
    `_ABSENT_ENTRY_ERRNOS`). Any other `OSError` propagates."""
    try:
        return path.stat().st_mode
    except OSError as exc:
        if exc.errno in _ABSENT_ENTRY_ERRNOS:
            return None
        raise


def _resolved_project_dir(candidate: Path) -> Path | None:
    """`candidate`'s resolved real path, or None when it is absent or not a directory. Any other `OSError` propagates."""
    mode = _stat_mode_unless_absent(candidate)
    if mode is None or not stat.S_ISDIR(mode):
        return None
    return candidate.resolve()


def _dedup_new_project_dirs(
    candidates: Iterable[Path], visited_dirs: set[Path], *, scan_gaps: Counter[str] | None = None,
) -> Iterator[Path]:
    """Yield each directory in `candidates` at most once, keyed on resolved
    real path, recording it into `visited_dirs` (mutated in place) as it's
    yielded.

    Shared across every multi-root project-dir scan in this file
    (`_iter_scoped_sessions`, `_iter_glob_scoped_sessions`,
    `_scan_root_transcripts`) — extracted after a cumulative review found
    three near-identical copies of this same five-line pattern. Pass one
    `visited_dirs` set across an entire multi-root loop (not a fresh one per
    root) so a project dir aliased, by symlink, to one already yielded from a
    prior root is caught too — not just two roots resolving to the same
    directory.

    A candidate that is not a directory is skipped: a missing path, a
    non-directory, and a symlink loop all read as absent, not as a gap.
    An `OSError` from `_stat_mode_unless_absent()` or `resolve()` on an existing entry (e.g. an
    unreadable ancestor) is recorded as a scan gap when `scan_gaps` is given.
    With `scan_gaps=None` it propagates instead, with the raw path stripped
    from the message by `_path_stripped_scan_error`. The path is stripped
    because this level, unlike the root level, has no per-account ordinal to
    label it with.
    """
    for candidate in candidates:
        try:
            resolved_dir = _resolved_project_dir(candidate)
        except OSError as exc:
            if scan_gaps is None:
                raise _path_stripped_scan_error(exc) from None
            scan_gaps[_SCAN_GAP_PROJECT_DIR] += 1
            continue
        if resolved_dir is None or resolved_dir in visited_dirs:
            continue
        visited_dirs.add(resolved_dir)
        yield candidate


def _redaction_ordinals(roots: Sequence[Path]) -> dict[Path, int]:
    """Assign each root a stable 1-based ordinal ("account-N"), sorted by
    resolved path once here rather than by each caller's own list order.

    resolve_scan_roots' scan order puts the active profile first, so a
    position-based ordinal (each caller enumerating `roots` itself) would
    renumber every other declared root depending on which profile produced
    the report. Sorting once, here, and having every ordinal-assigning site
    -- redaction.py's _build_redact_map, cost's per-row redact key, and its
    --by-project account column -- look up the same dict keeps the same
    physical root at the same account-N regardless of scan order, and keeps
    all three sites from independently deriving (and risking desyncing) the
    same number. Lives in session_scan.py, not redaction.py, despite being
    redaction-adjacent: the iterators here call it, and redaction.py depends
    on this module, so defining it there would close an import cycle.
    """
    resolved = sorted({root.resolve() for root in roots})
    return {resolved_root: ordinal for ordinal, resolved_root in enumerate(resolved, start=1)}


# Level tags for the scan-gap counter (_list_dir_recording_gaps,
# _iter_project_dir_sessions, _iter_scoped_sessions' own root-level except).
# A key never holds a path or an account ordinal, so the counter itself is
# not a per-account dimension.
_SCAN_GAP_ROOT = "root"
_SCAN_GAP_PROJECT_DIR = "project-dir"
_SCAN_GAP_SESSION_FILE = "session-file"


def _list_dir_recording_gaps(
    directory: Path, scan_gaps: Counter[str] | None, level: str,
) -> list[Path]:
    """Lists with iterdir, not glob: Path.glob returns no matches for an
    unreadable directory instead of raising.

    A missing path or a non-directory is an empty scope, not a gap.
    """
    try:
        return sorted(directory.iterdir())
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError:
        if scan_gaps is not None:
            scan_gaps[level] += 1
        return []


class _RepoProjectDirCounts(NamedTuple):
    """`live` and `unlisted` split every counted project dir, on disk or archived, by `_RepoProjectDirMatcher.is_live`.

    `on_disk` is how many of them are not archived.
    """

    live: int
    unlisted: int
    on_disk: int


def _repo_project_dir_counts(
    slugs: Sequence[str], roots: Sequence[Path], archives: Sequence[archived_sessions.RootArchive],
    *, scan_gaps: Counter[str] | None = None,
) -> _RepoProjectDirCounts:
    """Count the project dirs `_RepoProjectDirMatcher` admits: those under `roots`, once per resolved path as
    `_iter_scoped_sessions` reads them, and the slug dirs of `archives`.

    A slug held both live and archived counts twice, because the live and archived directories are two project dirs.
    An entry whose stat fails with an errno that does not mean absent counts too, keyed on its unresolved path,
    because the iterator records it as a gap or raises.
    """
    matcher = _repo_project_dir_matcher(slugs)
    counted_dirs: set[Path] = set()
    on_disk_names: list[str] = []
    for root in roots:
        for entry in _list_dir_recording_gaps(root, scan_gaps, _SCAN_GAP_ROOT):
            if not matcher.admits(entry.name):
                continue
            try:
                counted_dir = _resolved_project_dir(entry)
            except OSError:
                counted_dir = entry
            if counted_dir is None or counted_dir in counted_dirs:
                continue
            counted_dirs.add(counted_dir)
            on_disk_names.append(entry.name)
    archived_names: list[str] = []
    counted_archives: set[Path] = set()
    for archive in archives:
        if archive.outcome is not archived_sessions.ArchiveOutcome.PRESENT or archive.real_projects_dir in counted_archives:
            continue
        counted_archives.add(archive.real_projects_dir)
        archived_names.extend(slug for slug in archive.slug_dirs if matcher.admits(slug))
    live = sum(1 for name in (*on_disk_names, *archived_names) if matcher.is_live(name))
    return _RepoProjectDirCounts(live, len(on_disk_names) + len(archived_names) - live, len(on_disk_names))


def _failed_transcript_read_is_gap(jsonl: Path) -> bool:
    """A transcript that failed to read is a gap only while it is still a
    regular file. A missing path or a non-regular file is an empty scope,
    as a missing directory is. A stat failing with any other errno counts
    as a gap.
    """
    try:
        mode = _stat_mode_unless_absent(jsonl)
        return mode is not None and stat.S_ISREG(mode)
    except OSError:
        return True


def _iter_project_dir_sessions(
    project_dirs: Iterable[Path], include_subagents: bool, scan_gaps: Counter[str] | None,
    *, record_filter: Callable[[dict], bool] | None = None, prefilter: _BranchPrefilter | None = None,
    on_unfiltered_records: Callable[[Path, list[dict]], None] | None = None,
) -> Iterator[tuple[Path, list[dict]]]:
    """Shared by both multi-root iterators (_iter_scoped_sessions, _iter_glob_scoped_sessions) and
    _scan_root_transcripts' ancestor count: lists each project
    directory, reads every *.jsonl entry, and yields non-empty results.

    `record_filter`, when given, keeps only the records it accepts, main and subagent files alike,
    before the session's records are yielded. A session left with no record is not yielded.
    With a `record_filter`, a session whose read raises ValueError or RecursionError is skipped whole:
    the filtered directories can hold other repos' sessions, which must not abort this repo's run.
    `on_unfiltered_records`, when given, receives a session's path and all its records, those the filter
    drops included, just before the session is yielded.

    Calls corpus._read_session_file_partitioned directly instead of
    corpus.read_session_file, to tell an unreadable main file from a readable
    empty one. It repeats only that function's flatten.

    `scan_gaps` here cannot see any subagent-level drop. With
    include_subagents=True, a real Counter stays blind to all of:
    - _session_source_files' subagent_dir.is_dir() OSError swallowing (it takes
      no scan_gaps parameter),
    - an unlistable subagents/ directory (Path.glob swallows the OSError),
    - an unreadable subagent file (_parse_jsonl_records returns None and the
      file is skipped).

    A transcript the `prefilter` skips is never parsed, so it records no gap.
    """
    for project_dir in project_dirs:
        for jsonl in _list_dir_recording_gaps(project_dir, scan_gaps, _SCAN_GAP_PROJECT_DIR):
            # Transcripts are not deduplicated by resolved path, so a *.jsonl
            # symlink to another in-root transcript is read twice.
            if not fnmatch.fnmatchcase(jsonl.name, "*.jsonl"):
                continue
            if prefilter is not None and not prefilter.may_carry(jsonl, include_subagents):
                continue
            try:
                groups = _read_session_file_partitioned(jsonl, include_subagents)
            except (ValueError, RecursionError):
                if record_filter is None:
                    raise
                continue
            if not groups:
                if scan_gaps is not None and _failed_transcript_read_is_gap(jsonl):
                    scan_gaps[_SCAN_GAP_SESSION_FILE] += 1
                continue
            all_records = [rec for group in groups for rec in group]
            records = [rec for rec in all_records if record_filter is None or record_filter(rec)]
            if records:
                if on_unfiltered_records is not None:
                    on_unfiltered_records(jsonl, all_records)
                yield jsonl, records


def _archive_home() -> str:
    """The HOME the archive lookups use. An unset HOME reads as empty, as the writer's `${HOME:-}` does."""
    return os.environ.get("HOME", "")


def resolve_transcript_archives(roots: Sequence[Path]) -> list[archived_sessions.RootArchive]:
    """Each root's transcript archive, exiting with a refusal before any session is read when one cannot be used."""
    return archived_sessions.resolve_root_archives(roots, _archive_home())


def classify_transcript_archives(roots: Sequence[Path]) -> list[archived_sessions.RootArchive]:
    """`resolve_transcript_archives` without the exit, for a caller that handles a refusing archive itself."""
    return archived_sessions.classify_root_archives(roots, _archive_home())


def _iter_scoped_sessions(
    slugs: list[str], include_subagents: bool, roots: Sequence[Path],
    *, scan_gaps: Counter[str] | None = None, branch_prefilter: Set[str] | None = None,
    ancestor_scope: AncestorCwdScope | None = None,
) -> Iterator[tuple[Path, list[dict]]]:
    """Yield sessions from the project dirs `_RepoProjectDirMatcher` admits for `slugs`, then each root's archived ones.

    A plain function, not a generator, so a refusing transcript archive exits
    here, before the caller reads a session or prints a `scanning root` line.

    `slugs` keeps the order `_repo_scoped_project_slugs` returns, because the first one anchors the matcher's
    worktrees-directory prefix.

    `branch_prefilter` skips a session unparsed only when no `gitBranch` field of its files holds one of its names.
    It covers the live, ancestor and archived arms alike.
    `scope._resolve_project_scope`'s docstring says which callers may pass it.

    `ancestor_scope`, when given, adds a second arm after each root's admitted directories: the live
    directories whose name is one of its slugs and that the matcher does not admit. Those are read record by record,
    keeping only the records its filter accepts. A name the matcher admits reads unfiltered.
    The arm does not read the transcript archive, whose writer copies only a worktree's own slug.

    Each directory is read at most once (by resolved real path, spanning every root — covers a root nested inside
    another, not just two identical roots). A session live under one directory name and archived under another is
    still yielded twice.
    """
    return _scoped_sessions(
        slugs, include_subagents, roots, resolve_transcript_archives(roots), scan_gaps, ancestor_scope,
        _branch_prefilter(branch_prefilter),
    )


def _scoped_sessions(
    slugs: list[str], include_subagents: bool, roots: Sequence[Path],
    archives: Sequence[archived_sessions.RootArchive], scan_gaps: Counter[str] | None,
    ancestor_scope: AncestorCwdScope | None, prefilter: _BranchPrefilter | None,
) -> Iterator[tuple[Path, list[dict]]]:
    matcher = _repo_project_dir_matcher(slugs)
    ancestor_names = _ancestor_filtered_names(ancestor_scope, slugs)
    visited_dirs: set[Path] = set()
    yielded_by_root: dict[Path, set[tuple[str, str]]] = {}
    multi_root = len(roots) > 1
    # Ordinal, not scan-order index: the same physical root must read as the
    # same account-N here as in every other multi-root diagnostic in this
    # file (_cost_report's per-root summary, --by-project's account column).
    ordinals = _redaction_ordinals(roots) if multi_root else {}
    for root, archive in zip(roots, archives, strict=True):
        resolved_root = root.resolve()
        if multi_root:
            # No path in this line: neither function knows whether its caller
            # is a --redact context (cost's own per-root diagnostic handles
            # that separately) -- an unconditional raw config-dir path here
            # would leak account/client identity a redacted run must not print.
            print(f"scanning root {ordinals[resolved_root]}/{len(roots)}...", file=sys.stderr)
        root_label = f"account-{ordinals[resolved_root]}" if multi_root else "the scope root"
        yield from _live_then_archived_sessions(
            _iter_admitted_sessions(
                root, matcher, include_subagents, visited_dirs, scan_gaps, root_label, ancestor_scope,
                ancestor_names, prefilter,
            ),
            root, archive, _slug_selector(slugs), include_subagents,
            yielded_by_root.setdefault(resolved_root, set()), scan_gaps, prefilter,
        )


def _ancestor_filtered_names(ancestor_scope: AncestorCwdScope | None, slugs: Sequence[str]) -> frozenset[str]:
    """The names `ancestor_scope` reads under its record filter: those `_RepoProjectDirMatcher` does not admit for `slugs`.

    A name the matcher admits reads unfiltered as one of this repo's own project dirs.
    """
    if ancestor_scope is None:
        return frozenset()
    matcher = _repo_project_dir_matcher(slugs)
    return frozenset(name for name in ancestor_scope.slugs if not matcher.admits(name))


def _iter_admitted_sessions(
    root: Path, matcher: _RepoProjectDirMatcher, include_subagents: bool, visited_dirs: set[Path],
    scan_gaps: Counter[str] | None, root_label: str, ancestor_scope: AncestorCwdScope | None,
    ancestor_names: frozenset[str], prefilter: _BranchPrefilter | None,
) -> Iterator[tuple[Path, list[dict]]]:
    """A root that raises OSError while being listed is reported to stderr and skipped, not propagated.

    That is an unreadable directory, not merely a missing one: `root.is_dir()` below only requires the *parent*
    to be searchable.
    This function has no `redact` parameter of its own, unlike cost's per-root diagnostic, so the reported detail
    always omits the raw path.
    The detail is an OSError's `strerror` (e.g. "Permission denied"), never `str(exc)`, which embeds the
    offending path.
    """
    if not root.is_dir():
        return
    try:
        entries = sorted(root.iterdir())
    except OSError as exc:
        if scan_gaps is not None:
            scan_gaps[_SCAN_GAP_ROOT] += 1
        print(
            f"_iter_scoped_sessions: cannot scan {root_label}"
            f" ({exc.strerror or 'permission denied'}) — skipping",
            file=sys.stderr,
        )
        return
    candidates = [p for p in entries if matcher.admits(p.name)]
    yield from _iter_project_dir_sessions(
        _dedup_new_project_dirs(candidates, visited_dirs, scan_gaps=scan_gaps), include_subagents, scan_gaps,
        prefilter=prefilter,
    )
    if ancestor_scope is not None:
        def keep_branch_homes(jsonl: Path, unfiltered_records: list[dict]) -> None:
            ancestor_scope.branch_homes_by_transcript[jsonl] = branch_attribution._session_branch_homes(unfiltered_records)

        ancestor_candidates = [p for p in entries if p.name in ancestor_names]
        # Throwaway counter for a caller that keeps none: an ancestor entry need not hold anything of this repo's,
        # so one that cannot be stat'd is skipped instead of raising.
        stat_gaps = scan_gaps if scan_gaps is not None else Counter()
        yield from _iter_project_dir_sessions(
            _dedup_new_project_dirs(ancestor_candidates, visited_dirs, scan_gaps=stat_gaps),
            include_subagents, scan_gaps, record_filter=ancestor_scope.record_in_repo, prefilter=prefilter,
            on_unfiltered_records=keep_branch_homes,
        )


def _iter_glob_scoped_sessions(
    roots: Sequence[Path], projects_glob: str, include_subagents: bool,
    *, scan_gaps: Counter[str] | None = None,
) -> Iterator[tuple[Path, list[dict]]]:
    """Chain iter_sessions' glob match across more than one root.

    Used when len(roots) > 1 (cost's --config-dir), and by period-cost with a
    single root for its scan-gap counter. Dedups
    matched project directories by resolved real path, spanning all roots —
    covers a --config-dir root nested inside another root's tree, not just
    two roots that resolve to the same directory (already deduped earlier at
    the CLI boundary).

    projects_glob must name one directory level; see _single_level_projects_glob's
    docstring for why, and which callers enforce it before calling here.

    Same contract as `_iter_scoped_sessions`: a plain function, so a refusing archive exits before any read.
    """
    return _glob_scoped_sessions(
        roots, projects_glob, include_subagents, resolve_transcript_archives(roots), scan_gaps,
    )


def _glob_scoped_sessions(
    roots: Sequence[Path], projects_glob: str, include_subagents: bool,
    archives: Sequence[archived_sessions.RootArchive], scan_gaps: Counter[str] | None,
) -> Iterator[tuple[Path, list[dict]]]:
    visited_dirs: set[Path] = set()
    yielded_by_root: dict[Path, set[tuple[str, str]]] = {}
    multi_root = len(roots) > 1
    # Ordinal, not scan-order index: the same physical root must read as the
    # same account-N here as in every other multi-root diagnostic in this
    # file (_cost_report's per-root summary, --by-project's account column).
    ordinals = _redaction_ordinals(roots) if multi_root else {}
    for root, archive in zip(roots, archives, strict=True):
        resolved_root = root.resolve()
        if multi_root:
            # No path in this line: neither function knows whether its caller
            # is a --redact context (cost's own per-root diagnostic handles
            # that separately) -- an unconditional raw config-dir path here
            # would leak account/client identity a redacted run must not print.
            print(f"scanning root {ordinals[resolved_root]}/{len(roots)}...", file=sys.stderr)
        entries = _list_dir_recording_gaps(root, scan_gaps, _SCAN_GAP_ROOT)
        candidates = [p for p in entries if fnmatch.fnmatchcase(p.name, projects_glob)]
        live_sessions = _iter_project_dir_sessions(
            _dedup_new_project_dirs(candidates, visited_dirs, scan_gaps=scan_gaps), include_subagents, scan_gaps,
        )
        yield from _live_then_archived_sessions(
            live_sessions, root, archive, _slug_selector(projects_glob=projects_glob), include_subagents,
            yielded_by_root.setdefault(resolved_root, set()), scan_gaps,
        )


def iter_root_sessions(
    root: Path, projects_glob: str, include_subagents: bool,
) -> Iterator[tuple[Path, list[dict]]]:
    """`corpus.iter_sessions` over one root, then that root's archived sessions that match `projects_glob`.

    The one enumeration of a single root outside the multi-root iterators, so the archive is resolved here too.
    Live sessions keep `iter_sessions`' flat sort over full paths.
    """
    (archive,) = resolve_transcript_archives([root])
    live_sessions = iter_sessions(root, projects_glob, include_subagents=include_subagents)
    return _live_then_archived_sessions(
        live_sessions, root, archive, _slug_selector(projects_glob=projects_glob), include_subagents, set(), None,
    )


def _slug_selector(slugs: Sequence[str] | None = None, projects_glob: str = "*") -> Callable[[str], bool]:
    """The names `_RepoProjectDirMatcher` admits when `slugs` is given, else `projects_glob`.

    The archive merge and the per-root count share it. `slugs` keeps `_repo_scoped_project_slugs`' order.
    """
    if slugs is not None:
        return _repo_project_dir_matcher(slugs).admits
    return lambda slug: fnmatch.fnmatchcase(slug, projects_glob)


def _live_session_key(jsonl: Path, root: Path) -> tuple[str, str]:
    """The (project directory, session id) pair that stops an archived copy from repeating a live session."""
    return jsonl.parent.relative_to(root).as_posix(), jsonl.stem


def _live_then_archived_sessions(
    live_sessions: Iterable[tuple[Path, list[dict]]], root: Path, archive: archived_sessions.RootArchive,
    slug_selected: Callable[[str], bool], include_subagents: bool, yielded: set[tuple[str, str]],
    scan_gaps: Counter[str] | None, prefilter: _BranchPrefilter | None = None,
) -> Iterator[tuple[Path, list[dict]]]:
    """One root's live sessions, then its archived ones the run has not yielded under the same project directory and id.

    `yielded` holds the (project directory, session id) pairs of every root with this root's resolved path,
    because a root whose `projects` resolves to an earlier root's reads none of that root's live directories.
    """
    for jsonl, records in live_sessions:
        yielded.add(_live_session_key(jsonl, root))
        yield jsonl, records
    yield from _iter_archived_root_sessions(archive, slug_selected, include_subagents, yielded, scan_gaps, prefilter)


def _unyielded_archived_sessions(
    slug: str, archived: dict[str, archived_sessions.SessionEntry], yielded: set[tuple[str, str]],
) -> dict[str, archived_sessions.SessionEntry]:
    return {session_id: entry for session_id, entry in archived.items() if (slug, session_id) not in yielded}


def _iter_archived_root_sessions(
    archive: archived_sessions.RootArchive, slug_selected: Callable[[str], bool], include_subagents: bool,
    yielded: set[tuple[str, str]], scan_gaps: Counter[str] | None, prefilter: _BranchPrefilter | None = None,
) -> Iterator[tuple[Path, list[dict]]]:
    """Yield an archive's sessions at their plain paths, by slug and then id, each read from its newest generation.

    Every kept session's generations are registered with `corpus` before its read, so a later read of a plain path
    opens the same bytes. A yielded session joins `yielded`, so a later root of the same resolved path skips it.
    A session the `prefilter` skips never joins `yielded`, as a live one it skips does not.
    """
    if archive.outcome is not archived_sessions.ArchiveOutcome.PRESENT:
        return
    for slug, slug_dir in archive.slug_dirs.items():
        if not slug_selected(slug):
            continue
        archived = archived_sessions.archived_sessions_in(slug_dir)
        if archived is None:
            if scan_gaps is not None:
                scan_gaps[_SCAN_GAP_PROJECT_DIR] += 1
            continue
        for session_id, entry in sorted(_unyielded_archived_sessions(slug, archived, yielded).items()):
            if entry is archived_sessions.GAP:
                if scan_gaps is not None:
                    scan_gaps[_SCAN_GAP_SESSION_FILE] += 1
                continue
            for plain_path, generation in entry.generations.items():
                corpus._register_archived_generation(plain_path, generation)
            if prefilter is not None and not prefilter.may_carry(entry.plain_path, include_subagents):
                continue
            groups = _read_session_file_partitioned(entry.plain_path, include_subagents)
            if not groups:
                if scan_gaps is not None and _failed_transcript_read_is_gap(entry.main_generation):
                    scan_gaps[_SCAN_GAP_SESSION_FILE] += 1
                continue
            records = [rec for group in groups for rec in group]
            if records:
                yielded.add((slug, session_id))
                yield entry.plain_path, records


def _scan_root_transcripts(
    root: Path, projects_glob: str, slugs: Sequence[str] | None = None,
    ancestor_scope: AncestorCwdScope | None = None,
) -> tuple[int, int]:
    """Count transcripts found vs. unreadable directly under one cost scan root and in that root's archive.

    A dedicated readability probe (open, discard) rather than routing through
    read_session_file, which swallows OSError into an empty record list
    indistinguishable from a genuinely empty transcript — cmd_cost's per-root
    summary line needs the two counted separately.

    Raises PermissionError when `root` itself is not readable/searchable.
    This is an explicit os.access probe, not reliance on Path.glob to raise —
    verified empirically that glob silently swallows OSError while walking an
    unreadable directory and returns no matches rather than propagating, so a
    permission-restricted root would otherwise misreport as "0 transcripts
    found," the same shape as a genuinely empty scope. An unreadable project
    subdirectory nested under an otherwise-readable root is still silently
    absorbed into the transcript count (glob's real behavior) — this probe
    only covers the root itself, the realistic misconfigured-`--config-dir`
    case. Callers scanning multiple untrusted roots catch this per root so
    one bad root doesn't abort the whole report.

    `slugs`, when given, restricts the scan to the project dirs
    `_RepoProjectDirMatcher` admits for them (mirroring _iter_scoped_sessions,
    not a glob) instead of `projects_glob` — required for --this-repo, whose _projects_glob(args) is
    always "*" regardless of scope. Without this, the diagnostic line would
    report the whole config dir's transcript count under --this-repo, masking
    a genuinely-empty repo-scoped result behind an unrelated nonzero total —
    the exact silent-zero failure Step 8 exists to surface. Both branches dedup
    matched project dirs by resolved real path via _dedup_new_project_dirs, so
    a project dir aliased to another (by symlink, whether reached by name or
    by glob) doesn't double-count in this diagnostic either.

    A `projects_glob` with a `..` component counts nothing (0, 0) when
    `slugs` is None, mirroring iter_sessions' own check in corpus.py.

    `ancestor_scope`, when given, adds each transcript under one of its project dirs that has a record
    (main or subagent) its filter accepts. It reads those files, so a foreign session sharing the
    directory is not counted. An unreadable transcript there cannot be attributed to this repo and
    counts in neither number.
    """
    if not os.access(root, os.R_OK | os.X_OK):
        raise PermissionError(errno.EACCES, "Permission denied", str(root))
    if slugs is None and _projects_glob_steps_to_parent(projects_glob):
        return 0, 0
    visited_dirs: set[Path] = set()
    if slugs is not None:
        matcher = _repo_project_dir_matcher(slugs)
        candidates = [
            entry for entry in _list_dir_recording_gaps(root, None, _SCAN_GAP_ROOT) if matcher.admits(entry.name)
        ]
    else:
        candidates = sorted(root.glob(projects_glob))
    jsonl_paths = [
        jsonl
        # Throwaway counter: a non-None scan_gaps makes _dedup_new_project_dirs skip a
        # project dir whose stat fails instead of raising. An EACCES raise would reach the
        # callers' PermissionError handler (cost.py, transcript-analysis.py), which reports
        # it and zeroes the whole root. Nothing reads the counter back.
        for proj_dir in _dedup_new_project_dirs(candidates, visited_dirs, scan_gaps=Counter())
        for jsonl in proj_dir.glob("*.jsonl")
    ]
    skipped = 0
    opened_live_sessions: set[tuple[str, str]] = set()
    for jsonl in jsonl_paths:
        try:
            with open(jsonl):
                pass
        except OSError:
            skipped += 1
        else:
            opened_live_sessions.add(_live_session_key(jsonl, root))
    archived_scanned, archived_skipped = _count_archived_transcripts(root, projects_glob, slugs, opened_live_sessions)
    ancestor_scanned = 0
    if ancestor_scope is not None:
        ancestor_names = sorted(_ancestor_filtered_names(ancestor_scope, slugs or ()))
        ancestor_dirs = _dedup_new_project_dirs((root / name for name in ancestor_names), visited_dirs, scan_gaps=Counter())
        # A repo-scoped cost block parses these files in cost's report, again here, and again in cost-counts.
        # Acceptable at current scale: Claude Code's cleanupPeriodDays sweep bounds the live corpus.
        ancestor_sessions = _iter_project_dir_sessions(ancestor_dirs, True, None, record_filter=ancestor_scope.record_in_repo)
        ancestor_scanned = sum(1 for _session in ancestor_sessions)
    return len(jsonl_paths) + archived_scanned + ancestor_scanned, skipped + archived_skipped


def _count_archived_transcripts(
    root: Path, projects_glob: str, slugs: Sequence[str] | None, opened_live_sessions: set[tuple[str, str]],
) -> tuple[int, int]:
    """(scanned, skipped) over the root's archived sessions that match the scan and no opened live file shadows.

    The probe opens each session's newest main generation, and a session mapped to GAP counts as skipped.
    """
    (archive,) = classify_transcript_archives([root])
    if archive.outcome is not archived_sessions.ArchiveOutcome.PRESENT:
        return 0, 0
    slug_selected = _slug_selector(slugs, projects_glob)
    scanned = skipped = 0
    for slug, slug_dir in archive.slug_dirs.items():
        archived = archived_sessions.archived_sessions_in(slug_dir) if slug_selected(slug) else None
        if archived is None:
            continue
        for entry in _unyielded_archived_sessions(slug, archived, opened_live_sessions).values():
            scanned += 1
            if entry is archived_sessions.GAP:
                skipped += 1
                continue
            try:
                with open(entry.main_generation):
                    pass
            except OSError:
                skipped += 1
    return scanned, skipped


def _root_index_for_path(jsonl: Path, resolved_roots: Sequence[Path]) -> int:
    """Return the 0-based index of the root under which jsonl was found, or of the root whose kept archive holds it.

    `resolved_roots` must already be resolved (real, symlink-free) paths —
    callers resolve the roots list once, outside cost's per-session loop,
    since this runs once per session and re-resolving every root on every
    call would be a per-element filesystem stat inside that loop.
    `jsonl` is always a file path, so a root can only ever be one of its
    ancestors, never equal to it.

    Returns the FIRST matching root by list order when one declared root is a
    genuine filesystem descendant of another (not just a symlink alias back
    to it, which the dedup guards upstream already collapse to one root's
    worth of sessions) — attributing every session under the nested root to
    whichever sorts earlier, always the default config dir. Untested and
    low-realism given this repo's own per-account layout (sibling
    directories under `~/.config/claude-accounts/`, never nested); revisit if
    `--config-dir` is ever pointed at a directory nested inside another
    declared root.
    """
    resolved = jsonl.resolve()
    for idx, resolved_root in enumerate(resolved_roots):
        if resolved_root in resolved.parents:
            return idx
    archive = archived_sessions.scanned_archive_for(resolved)
    if archive is not None and archive.root_resolved in resolved_roots:
        return list(resolved_roots).index(archive.root_resolved)
    # Deliberately omits the raw jsonl path: main() has no top-level exception
    # handler, so this message would otherwise reach stderr uncaught.
    path_hash = hashlib.sha256(str(jsonl).encode()).hexdigest()[:12]
    raise AssertionError(
        f"cost: a session path (hash {path_hash}) matched no known scan root — roots list is"
        " out of sync with the session iterator (a symlinked project dir resolving outside"
        " every declared root is one way this can happen)"
    )
