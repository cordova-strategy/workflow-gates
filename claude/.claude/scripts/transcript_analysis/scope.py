"""Scan-root and project-scope resolution -- PROJECTS_DIR and every function
that resolves which sessions a subcommand reads. No dependency on any
cmd_* subcommand.

PROJECTS_DIR is the one reassignable global this package exposes; every
reader outside this module must access it as `scope.PROJECTS_DIR` (attribute
access on this module), never `from transcript_analysis.scope import
PROJECTS_DIR` -- the latter binds a reference at import time that a later
`scope.PROJECTS_DIR = ...` reassignment (main()'s --config-dir handling, or a
test's monkeypatch.setattr(scope, "PROJECTS_DIR", ...)) would never reach.
"""
from __future__ import annotations

import argparse
import bisect
import errno
import fnmatch
import hashlib
import os
import re
import stat
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence, Set
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from _config_dir import (
    TRANSCRIPT_CONFIG_DIRS_LABEL,
    config_dir,
    declared_roots_file_state,
    declared_transcript_roots,
)
from transcript_analysis import archived_sessions, corpus
from transcript_analysis.corpus import (
    _branch_prefilter,
    _BranchPrefilter,
    _parse_ts,
    _projects_glob_steps_to_parent,
    _read_session_file_partitioned,
    iter_sessions,
)
from transcript_analysis.cwd_scope import (
    AncestorCwdScope,
    BranchHomes,
    _valid_cwd,
    ancestor_cwd_scope,
    head_turn_ran_in_branch_checkout,
)


def __getattr__(name: str) -> Path:
    """PEP 562 lazy module attribute: resolves config_dir()/"projects" on
    first access of PROJECTS_DIR, not at import time, so importing this
    module never pays for a $HOME-unset resolution failure before any
    caller actually needs a scan root. Mirrors analyze-context.py's own
    CLAUDE_DIR/PROJECTS_DIR/SESSION_META_DIR lazy-attribute convention.
    """
    if name != "PROJECTS_DIR":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return _projects_dir()


def _projects_dir() -> Path:
    """Resolve PROJECTS_DIR for this module's own internal callers.

    A bare `PROJECTS_DIR` reference inside one of this module's own function
    bodies reads the module's global namespace directly and never reaches
    __getattr__ above -- only external `scope.PROJECTS_DIR` attribute access
    does. Caching the resolved value as a real module global (rather than in
    a private variable) means a bare internal reference resolves once this
    has run, and a direct `scope.PROJECTS_DIR = ...` reassignment (main()'s
    --config-dir handling, or a test's monkeypatch.setattr(scope,
    "PROJECTS_DIR", ...)) -- which sets that same module global directly and
    bypasses __getattr__ -- is honored here exactly as it already is for
    external attribute access, without a separate override check.
    """
    if "PROJECTS_DIR" not in globals():
        try:
            globals()["PROJECTS_DIR"] = config_dir() / "projects"
        except ValueError as exc:
            # Every cmd_* handler reaches this transitively via
            # resolve_scan_roots/_resolve_project_scope with no try/except of
            # its own -- catch here, once, rather than at ~25 call sites,
            # matching token-analyzer.py's own _projects_dir print-and-exit
            # convention for the same $HOME-unset failure.
            print(f"_projects_dir: {exc}", file=sys.stderr)
            sys.exit(2)
    return globals()["PROJECTS_DIR"]


def _path_to_project_slug(path: str) -> str:
    """The name Claude Code gives the project directory of a session started in `path`.

    `_branch-records-lib.sh` writes the same rule for an ASCII path, and for a non-ASCII path in a UTF-8 locale.
    `test_transcript_scope.py` and the transcript-archive tests pin this function and that writer to one set of shared names.
    The `--projects` fallback recipe in the "Scoping to this repo" section of `docs/transcript-analysis.md`
    computes the rule a third time, and no test pins it.
    Claude Code shortens a name past 200 characters with a suffix this function does not compute.
    """
    return re.sub(r"[^A-Za-z0-9]", "-", path)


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


def _repo_scoped_project_slugs(command_label: str = "skill-invocation") -> list[str]:
    """Project-dir slugs for this repo's own worktrees (main + linked), the first being the first worktree git lists.

    That first worktree is the main checkout, or the bare repository's directory in a bare layout. A removed
    worktree's directory carries no live slug, so `_RepoProjectDirMatcher`, built from these slugs, also admits the
    names that extend the first slug with `_WORKTREE_SLUG_INFIX`.

    It bounds projects, not accounts: a caller that reads every declared account still pools them, so its output is
    local-only.

    A subagent file under an in-repo session is read regardless of the repo the subagent worked in, so scoping alone
    does not bound skill names under `--include-subagents`.
    The scope is deliberately not a `<slug>*` path glob: that scopes by where a dir sits in the path string, which a
    sibling `<repo>-fork` and every main-checkout subdirectory defeat.

    A session started in a subdirectory of the main checkout is excluded.
    A session started in a subdirectory of a worktree outside `<main>/.claude/worktrees/` is excluded.
    Each such session's project dir is slugged from the subdirectory path, so no live slug or prefix matches it.

    The match is on the directory name, not on the repository: a checkout whose path maps to the same name as one of
    this repo's worktrees is read as this repo's (see the "Other clones of this repo" bullet under "What `--this-repo`
    does not cover" in `docs/transcript-analysis.md`).

    Fails closed (SystemExit) rather than returning a machine-wide scope whenever
    the environment is not a recognizable git worktree of this repo — a silent
    fallback to "*" would reintroduce the cross-project read this exists to
    prevent.
    """
    return [_path_to_project_slug(p) for p in _repo_worktree_paths(command_label)]


def _repo_worktree_paths(command_label: str) -> list[str]:
    """This repo's worktree paths as `git worktree list` prints them, failing closed as `_repo_scoped_project_slugs` does."""
    try:
        # timeout guards the fail-closed posture: a hung local git (stale lock,
        # network-mounted .git) would otherwise block the whole CLI with no exit.
        # 10s is generous for a local `worktree list` (no network/credential work)
        # while still bounding a wedged invocation.
        proc = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            capture_output=True, text=True, check=True, timeout=10,
        )
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(
            f"{command_label}: cannot determine repo scope (git worktree list failed: {exc}); "
            "refusing machine-wide scope",
            file=sys.stderr,
        )
        sys.exit(1)

    prefix = "worktree "
    worktree_paths = [
        line[len(prefix):] for line in proc.stdout.splitlines() if line.startswith(prefix)
    ]
    if not worktree_paths:
        print(
            f"{command_label}: git listed no worktrees; refusing machine-wide scope",
            file=sys.stderr,
        )
        sys.exit(1)

    resolved_worktrees = [Path(p).resolve() for p in worktree_paths]

    # Containment guard: cwd must sit at or under one of the resolved worktree
    # roots. Path-segment based, not str.startswith — a sibling sharing a bare
    # string prefix (<repo>-fork) must not be wrongly accepted as "within".
    cwd = Path(os.getcwd()).resolve()
    if not any(cwd == wt or wt in cwd.parents for wt in resolved_worktrees):
        print(
            f"{command_label}: working directory is not within the resolved repo worktrees; "
            "refusing to emit a scope that may not be this repo's",
            file=sys.stderr,
        )
        sys.exit(1)

    # Identity guard: containment alone is not posture-neutral — it would accept
    # a cwd whose own repo resolves elsewhere under an environment override (e.g.
    # GIT_WORK_TREE decoupling toplevel reporting from the worktree-list
    # enumeration) but which happens to sit under one of the paths above.
    # Confirm cwd's own git root is genuinely one of the worktrees: containment
    # then governs *where under the root* the caller stands, this governs
    # *which root* was resolved.
    try:
        # Same local-git timeout rationale as the `worktree list` call above:
        # no network/credential work, so 10s only bounds a wedged invocation.
        toplevel_proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True, timeout=10,
        )
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(
            f"{command_label}: cannot determine repo identity (git rev-parse failed: {exc}); "
            "refusing machine-wide scope",
            file=sys.stderr,
        )
        sys.exit(1)

    cwd_repo_root = Path(toplevel_proc.stdout.strip()).resolve()
    if cwd_repo_root not in resolved_worktrees:
        print(
            f"{command_label}: working directory's repo root is not among the resolved worktrees; "
            "refusing to emit a scope that may not be this repo's",
            file=sys.stderr,
        )
        sys.exit(1)

    return worktree_paths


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
    same number. Lives in scope.py, not redaction.py, despite being
    redaction-adjacent: every other caller (_iter_scoped_sessions,
    _iter_glob_scoped_sessions) is a plain root-scan diagnostic with no
    redaction involved, and redaction.py already needs scope.PROJECTS_DIR, so
    keeping this one-directional (redaction.py -> scope.py) avoids a circular
    import between the two.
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
    slugs: list[str], include_subagents: bool, roots: Sequence[Path] | None = None,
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
    `_resolve_project_scope`'s docstring says which callers may pass it.

    `ancestor_scope`, when given, adds a second arm after each root's admitted directories: the live
    directories whose name is one of its slugs and that the matcher does not admit. Those are read record by record,
    keeping only the records its filter accepts. A name the matcher admits reads unfiltered.
    The arm does not read the transcript archive, whose writer copies only a worktree's own slug.

    Each directory is read at most once (by resolved real path, spanning every root — covers a root nested inside
    another, not just two identical roots). A session live under one directory name and archived under another is
    still yielded twice.
    """
    if roots is None:
        roots = (_projects_dir(),)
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
            ancestor_scope.branch_homes_by_transcript[jsonl] = _session_branch_homes(unfiltered_records)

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


def _narrows_to_active_account(args: argparse.Namespace) -> bool:
    """True when none of --this-repo, --all-accounts and the top-level --config-dir
    is set, so a narrowed command reads the active account alone.
    """
    return not (
        getattr(args, "this_repo", False)
        or getattr(args, "all_accounts", False)
        or getattr(args, "config_dir", None)
    )


def _refuse_no_redact_above_one_root(args: argparse.Namespace, roots: Sequence[Path], subcommand: str) -> None:
    """Exit 2 on stderr when `--no-redact` meets more than one scan root.

    Raw project names and session IDs from several roots would put one
    account's names into a report that carries another's. `no_redact` is
    read via getattr, since hand-built test namespaces lack it.
    """
    if len(roots) > 1 and getattr(args, "no_redact", False):
        print(
            f"{subcommand}: --no-redact is refused when more than one root is in scope; drop --no-redact",
            file=sys.stderr,
        )
        sys.exit(2)


def resolve_redaction(args: argparse.Namespace, roots: Sequence[Path], subcommand: str) -> bool:
    """Return whether a subcommand redacts, refusing `--no-redact` above one root first."""
    _refuse_no_redact_above_one_root(args, roots, subcommand)
    return not getattr(args, "no_redact", False)


def resolve_scan_roots(parsed: argparse.Namespace, *, active_account_only: bool = False) -> list[Path]:
    """Resolve one invocation's scan roots -- the single funnel every
    _resolve_project_scope caller threads `roots` through, replacing the
    default single-root PROJECTS_DIR scope everywhere except cost and
    context-distribution's own --config-dir extras (_resolve_cost_roots).

    An explicit top-level --config-dir overrides everything else, returning
    that one directory's projects/ subdirectory alone. Absent that, the base
    is PROJECTS_DIR (this module's own global -- lazily config_dir()/"projects"
    on first access, still reassignable via monkeypatch.setattr(scope, "PROJECTS_DIR",
    ...)) plus each of declared_transcript_roots()'s own projects/
    subdirectory, deduped by resolved real path. PROJECTS_DIR is listed
    first, so the active profile is always scanned first -- the "active
    profile first" convention analyze-context.py's session lookup also
    relies on. `active_account_only=True` returns PROJECTS_DIR alone, without
    reading the declared-roots file. More than one returned root with
    `--no-redact` exits 2 through _refuse_no_redact_above_one_root, labelled
    with the parsed subcommand name.

    config_dir is read via getattr, not attribute access, matching
    _resolve_project_scope's own rationale below: this file's many
    hand-built test `args` fixtures predate the top-level --config-dir flag,
    so its absence means "not passed," not a wiring bug.
    """
    config_dir_arg = getattr(parsed, "config_dir", None)
    if config_dir_arg:
        return [Path(config_dir_arg) / "projects"]
    if active_account_only:
        return [_projects_dir()]

    roots = [_projects_dir()]
    seen_resolved = {_projects_dir().resolve()}
    for declared_root in declared_transcript_roots():
        candidate = declared_root / "projects"
        resolved = candidate.resolve()
        if resolved in seen_resolved:
            continue
        seen_resolved.add(resolved)
        roots.append(candidate)
    _refuse_no_redact_above_one_root(parsed, roots, getattr(parsed, "subcommand", None) or "transcript-analysis")
    return roots


# The one-sentence statement of the --this-repo scope that every --help text describing that scope reuses.
_THIS_REPO_SCOPE_HELP = (
    "the project dirs of this repo's live worktrees, and of removed worktrees under the main "
    "checkout's .claude/worktrees/ (see docs/transcript-analysis.md for what else it admits)"
)


def _add_project_scope_args(
    parser: argparse.ArgumentParser, *, this_repo_help: str | None = None,
    repo_scope_default: bool = False, projects_help: str | None = None,
) -> None:
    """Add the shared --projects/--this-repo scope flags to a subparser.

    The flags are mutually exclusive. For a caller that routes through _resolve_project_scope,
    --this-repo is bounded by _RepoProjectDirMatcher, a minimization control built from
    _repo_scoped_project_slugs(). --projects defaults to the glob "*", which matches every project directory
    under each scanned root, unless repo_scope_default is set.
    this_repo_help replaces the --this-repo help for a caller whose --this-repo means something else.

    A caller that sets repo_scope_default must set args.this_repo before resolving.
    With repo_scope_default set, args.projects is None when no flag is given.
    _resolve_project_scope reads None as the glob "*", so skipping that step scans every project directory.
    """
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--projects", default=None if repo_scope_default else "*", metavar="GLOB", help=projects_help,
    )
    group.add_argument(
        "--this-repo", action="store_true",
        help=this_repo_help or f"Scope to {_THIS_REPO_SCOPE_HELP}.",
    )


# The narrowed commands' --this-repo help: unlike the shared default, it says the read spans every declared account.
_POOLED_THIS_REPO_HELP = (
    f"Scope to {_THIS_REPO_SCOPE_HELP}, read from every declared account unless a top-level --config-dir names one."
)


def _add_all_accounts_arg(parser: argparse.ArgumentParser) -> None:
    """Register --all-accounts outside the --projects/--this-repo group, so it
    combines with either. pr-cost and review-cost-by-size keep their own
    registrations, whose help is specific to their ledger."""
    parser.add_argument(
        "--all-accounts", action="store_true",
        help=(
            "Read every account ~/.claude/transcript-config-dirs declares, not the active account's"
            " alone. It adds no repository bound; --this-repo bounds the run to this repo."
            " The output is not for publication"
            " (see docs/private-project-redaction.md)."
        ),
    )


def _resolve_project_scope(
    args: argparse.Namespace,
    subcommand: str,
    include_subagents: bool = False,
    roots: Sequence[Path] | None = None,
    *,
    scan_gaps: Counter[str] | None = None,
    branch_prefilter: Set[str] | None = None,
    include_ancestor_sessions: bool = False,
) -> tuple[Iterator[tuple[Path, list[dict]]], str]:
    """Resolve --projects/--this-repo into a fresh session iterator and a scope label.

    A plain function, not a generator: a generator would defer
    _repo_scoped_project_slugs' fail-closed sys.exit(1) to the caller's first
    next() instead of raising at scope-resolution time, unlike every other
    scope decision in this file. Reads args.this_repo unguarded so a subparser
    wired without _add_project_scope_args raises AttributeError rather than
    silently falling through to machine-wide scope. `subcommand` is the CLI
    subcommand name (e.g. "buckets"); it labels _repo_scoped_project_slugs'
    fail-closed messages and, uppercased, the caller's resolved-scope header.
    The resolved slug list is cached on `args` so a caller needing two
    independent iterators over the same scope triggers one `git worktree
    list` call, not two — reviewer-reads does this, by pre-seeding
    `args._this_repo_slugs` before its first iterator. This caching relies on
    main()'s single-Namespace-per-process, single-subcommand-dispatch invariant — an
    `args` object reused across two different subcommand invocations would
    silently reuse the first's resolved slugs instead of re-resolving for the
    second.

    `roots` defaults to (PROJECTS_DIR,) when a caller passes none, but every
    cmd_* entry point in this file now threads its own resolve_scan_roots(args)
    result through (cost, context-distribution, edit-format, subagents, and
    subagent-mix instead thread their own _resolve_cost_roots(args) result,
    which unions the same declared_transcript_roots() plus their own
    repeatable --config-dir extras), so the default only ever fires for a
    caller that predates that threading (this module's own single-root test
    fixtures). --this-repo and multi-root are no longer mutually exclusive: a
    populated ~/.claude/transcript-config-dirs makes --this-repo multi-root by
    default with no --config-dir flag at all, so the this_repo branch below
    unions across every root in `roots` via _iter_scoped_sessions' own
    admission rule.

    Under an explicit top-level --config-dir (a different flag from cost's
    and context-distribution's own --config-dir above — see main()), no
    directory under ANY resolved root being admitted by _RepoProjectDirMatcher
    fails closed (sys.exit(1)) instead of returning an iterator that silently
    yields nothing — this is the original reported symptom (declaring no
    sessions exist for a container that has them), so an empty --this-repo
    scope here is far more likely a wrong --config-dir than a genuinely
    session-less repo. Without --config-dir, an empty scope stays silent,
    matching every other subcommand's long-standing behavior. Under --config-dir, a root that
    cannot be listed fails closed with its own cannot-list message, not the
    zero-match one. config_dir is
    read via getattr (unlike this_repo above): it's a top-level parser flag
    rather than something _add_project_scope_args wires per subparser, and
    this file's many hand-built test `args` fixtures predate it, so its
    absence means "not passed" (the real default), not a wiring bug. Under
    resolve_scan_roots' own precedence (an explicit top-level --config-dir
    overrides declared roots entirely), that flag makes `roots` a
    single-element list equal to the reassigned PROJECTS_DIR, so this check
    checking every root in `roots` rather than PROJECTS_DIR alone is a
    robustness improvement against a future precedence change, not a fix for
    a divergence reachable today.

    `scan_gaps`, when given, records one level tag per unreadable directory
    or transcript the returned iterator skips. The single-root glob branch
    cannot record gaps, so it raises ValueError rather than ignore the
    counter. See _iter_project_dir_sessions's own docstring for the
    subagent-level drops this counter cannot see even off that branch.

    `branch_prefilter`, the branch names of a `--branches` filter, skips a --this-repo session unparsed only when no
    `gitBranch` field of its files holds one of them.
    The glob arms ignore it, so they only run slower.
    A caller passes it only when a skip changes no figure it prints, except that `cost --summary`'s
    `PRICING INTEGRITY` banner can print less (`docs/transcript-analysis.md` § "cost").

    `include_ancestor_sessions` adds the --this-repo arm for sessions filed above a worktree
    (see cwd_scope.py). Only cost and cost-counts pass it, so every other caller misses such a session.
    Its scope is built from the same worktree listing as the slugs and cached on
    `args._this_repo_ancestor_scope`, which cost's transcript-file count reads. A caller that pre-seeds
    `args._this_repo_slugs` without that scope therefore gets no ancestor arm. The zero-match refusal above
    does not check ancestor directories. The flag has no effect on the glob arm.

    The --this-repo arm resolves the transcript archives first, so a refusing archive exits before any listing.
    The zero-match refusal above counts on-disk directories only, so it stands when the archive alone holds a
    matching slug. The returned label counts archived slugs too.
    """
    if roots is None:
        roots = (_projects_dir(),)
    if args.this_repo:
        slugs = getattr(args, "_this_repo_slugs", None)
        if slugs is None:
            if include_ancestor_sessions:
                worktree_paths = _repo_worktree_paths(subcommand)
                slugs = [_path_to_project_slug(path) for path in worktree_paths]
                args._this_repo_ancestor_scope = ancestor_cwd_scope(worktree_paths, _path_to_project_slug)
            else:
                slugs = _repo_scoped_project_slugs(subcommand)
            args._this_repo_slugs = slugs
        ancestor_scope = getattr(args, "_this_repo_ancestor_scope", None) if include_ancestor_sessions else None
        # Resolved before any listing, so a refusing archive exits first. The iterator below reads the kept result.
        archives = resolve_transcript_archives(roots)
        # A private counter, not `scan_gaps`: the iterator below records an unlistable root into `scan_gaps` itself.
        listing_gaps: Counter[str] = Counter()
        counts = _repo_project_dir_counts(slugs, roots, archives, scan_gaps=listing_gaps)
        config_dir_arg = getattr(args, "config_dir", None)
        if config_dir_arg and counts.on_disk == 0:
            if listing_gaps[_SCAN_GAP_ROOT]:
                print(
                    f"{subcommand}: --this-repo cannot list a --config-dir projects directory, so it "
                    "cannot tell whether any project directory matches — refusing to report an empty "
                    "scope silently.",
                    file=sys.stderr,
                )
                sys.exit(1)
            print(
                f"{subcommand}: --this-repo matched zero project directories under "
                f"--config-dir (checked {len(slugs)} live worktree slug(s) and the main checkout's "
                "worktrees-directory prefix) — refusing to report an empty scope silently; confirm "
                "--config-dir points at the account these sessions actually live in. Only project directories on "
                "disk were checked, not those of ancestor directories. The refusal stands even when this "
                f"account's transcript archive holds the slug; {archived_sessions.DOC_POINTER}",
                file=sys.stderr,
            )
            sys.exit(1)
        return (
            _iter_scoped_sessions(
                slugs, include_subagents, roots=roots, scan_gaps=scan_gaps, branch_prefilter=branch_prefilter,
                ancestor_scope=ancestor_scope,
            ),
            f"this repo ({counts.live + counts.unlisted} project dirs: {counts.live} live, {counts.unlisted} unlisted)",
        )
    glob = getattr(args, "projects", None) or "*"
    _refuse_absolute_projects_glob(glob, subcommand)
    if len(roots) == 1:
        if scan_gaps is not None:
            raise ValueError(
                "_resolve_project_scope: scan_gaps is not supported on the single-root glob"
                " branch -- corpus.iter_sessions has no per-directory listing to record"
                " gaps against"
            )
        # Single-root scope reads corpus.iter_sessions, whose Path.glob
        # supports a nested-directory pattern ('/', '**') on its own terms --
        # the one-level restriction below is not needed, and must not apply,
        # here. iter_sessions itself yields nothing for a '..' component in
        # `glob`, so it cannot walk out of the scan root.
        return iter_root_sessions(roots[0], glob, include_subagents), glob
    # Runtime-only, multi-root-only check; see _single_level_projects_glob's
    # own docstring for why.
    try:
        glob = _single_level_projects_glob(glob)
    except argparse.ArgumentTypeError as exc:
        print(f"{subcommand}: --projects: {exc}", file=sys.stderr)
        sys.exit(2)
    return _iter_glob_scoped_sessions(roots, glob, include_subagents, scan_gaps=scan_gaps), glob


def _root_count_desc(roots: Sequence[Path], *, active_account_only: bool = False) -> str:
    """Render the root-count clause of the resolved-scope header (e.g. "1 root
    (no ~/.claude/transcript-config-dirs declared)" or "3 roots").

    At one root, the wording branches on declared_roots_file_state(): "absent"
    is the only state where "no ... declared" is accurate. "unreadable" (a
    permissions problem, not a missing file) gets its own wording rather than
    folding into "present" -- collapsing the two would claim a failed read
    "declared" a root, masking exactly the problem the tri-state exists to
    surface. "present" (the file contributed a root, or contributed nothing
    because every entry failed validation) says "declared but contributed no
    additional root" -- claiming "no ... declared" about a file that exists
    would misrepresent it. The >1-root branch never names the file: extra
    roots may come from --config-dir, not only a declared-roots file.

    `active_account_only` marks a narrowed command's default run. At one root
    it replaces the "present" wording with a clause naming the flags that read
    the declared roots, whether or not the file lists any.
    """
    if len(roots) != 1:
        return f"{len(roots)} roots"
    state = declared_roots_file_state()
    if state == "absent":
        return f"1 root (no {TRANSCRIPT_CONFIG_DIRS_LABEL} declared)"
    if state == "unreadable":
        return f"1 root ({TRANSCRIPT_CONFIG_DIRS_LABEL} present but unreadable)"
    if active_account_only:
        return f"1 root (active account only; --this-repo or --all-accounts also reads {TRANSCRIPT_CONFIG_DIRS_LABEL})"
    return f"1 root ({TRANSCRIPT_CONFIG_DIRS_LABEL} declared but contributed no additional root)"


def _resolved_scope_header(
    subcommand: str, scope_label: str, roots: Sequence[Path], *, active_account_only: bool = False,
) -> str:
    """Build the one-line resolved-scope header text, shared by print_resolved_scope
    and any caller (e.g. judgment-pair's --out file) that needs the header written
    somewhere other than a live print call.

    `roots` is required, not defaulted: a call site that forgets to pass it is a
    TypeError at implementation and test time, not a silently-wrong "1 root" line
    printed while the subcommand actually scanned N. The root count is stated
    unconditionally -- even at one root -- so the header discloses scope in the
    exact zero-declared-roots state that produced the corpus-undercount this
    exists to prevent, not only once an operator has already declared a second
    account. A root skipped by index (a stale declared-roots line) is not named
    here; that detail is a separate stderr warning from declared_transcript_roots()
    itself, keeping this return value the single line judgment-pair's --out file
    contract requires.
    """
    root_count = _root_count_desc(roots, active_account_only=active_account_only)
    return f"{subcommand.upper().replace('-', ' ')} SOURCES ({scope_label}; {root_count})"


def print_resolved_scope(
    subcommand: str, scope_label: str, roots: Sequence[Path], *, file=None, active_account_only: bool = False,
) -> None:
    """Print the one-line resolved-scope header cmd_skill_invocation already uses,
    so machine-wide vs. --this-repo output is never scope-ambiguous. `file` defaults
    to stdout (resolved at call time, not import time — a `sys.stdout` default
    value would bind the stream object process startup captured, bypassing test
    capture and any later reassignment); audit-routing-samples routes it to stderr
    instead, since its stdout is a JSON (or curation-markdown) data stream a header
    line would corrupt."""
    print(
        _resolved_scope_header(subcommand, scope_label, roots, active_account_only=active_account_only),
        file=file or sys.stdout,
    )


_DO_NOT_PUBLISH_BANNER = (
    "DO NOT PUBLISH — this output contains real project names and session IDs."
)

# Subcommands for which main() refuses a top-level --config-dir outright,
# so the flag can never validate against a different account than the one
# the subcommand itself resolves. Most members resolve their own multi-root
# scan via their own subcommand-level --config-dir (_resolve_cost_roots).
# The exceptions register no --config-dir flag of their own:
# - cost-counts, period-cost, read-cost, reviewer-reads, skill-reinjection and correction-labels build their own single root.
# - review-cost-by-size builds its own single root by default and calls
#   resolve_scan_roots under --all-accounts.
# - routing-study calls resolve_scan_roots itself, because a run covers the active account and every declared account.
_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR = (
    "cost", "context-distribution", "context-composition", "edit-format", "read-scope", "cache-efficiency",
    "subagents", "subagent-mix", "cost-trend", "cache-rebuild", "plan-boundary",
    "instrument-authoring", "pr-cost", "cost-counts", "rearm-backtest",
    "pr-cost-export", "period-cost", "review-cost-by-size", "read-cost", "reviewer-reads",
    "skill-reinjection", "routing-study", "correction-labels",
)

# Describes the --config-dir checks that _resolve_cost_roots enforces.
_EXTRA_CONFIG_DIRS_HELP_PREAMBLE = (
    "Additional Claude Code config directory to scan (repeatable). The default resolved"
    " config dir is always scanned first. Each supplied directory must contain a projects/"
    " subdirectory, or it is rejected."
)


def _add_extra_config_dirs_arg(parser: argparse.ArgumentParser, help_text: str) -> None:
    """A subcommand calling this must also be in _SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR."""
    parser.add_argument("--config-dir", action="append", dest="extra_config_dirs", metavar="DIR", help=help_text)


def _resolve_cost_roots(args: argparse.Namespace, subcommand: str = "cost") -> list[Path]:
    """Assemble a subcommand's scan roots from the default config dir, every
    declared_transcript_roots() entry, and any --config-dir extras, in that
    order, deduped by resolved path.

    Mirrors post-crash-sessions.py:1067-1111's --config-dir contract: exit 2
    on a --config-dir extra that is not a directory or lacks a projects/
    subdirectory. A declared_transcript_roots() entry never exits 2 on the
    same defect -- that function already validated and skipped it (see its
    own docstring) rather than exiting, since a stale roots-file line must not
    break every invocation the way a bad command-line flag should.
    --this-repo unions across every resolved root here, including
    --config-dir extras: _iter_scoped_sessions admits a directory by its name
    (a live slug or the worktrees-directory prefix), and
    _path_to_project_slug derives slugs from `git worktree list` alone, so
    one checkout's slugs are root-independent. --no-redact on more than one
    root exits 2 here through _refuse_no_redact_above_one_root, rather than
    silently scoping to the wrong thing. Returns each root's projects/
    subdirectory, ready for _resolve_project_scope's roots parameter.

    `subcommand` labels the printed refusal messages (default "cost", cost's
    own long-standing call sites and tests); context-distribution passes its
    own name so a refusal is attributed to the subcommand the caller actually
    invoked, not always "cost".

    When `subcommand == "cost"` and args.summary is set, this returns
    [config_dir() / "projects"] alone, skipping the declared-roots union
    entirely -- --summary is a single-account, aggregate-only mode, and
    unioning declared_transcript_roots() here would publish another
    account's spend inside a PR authored under this one. Gated on
    `subcommand` too, not just the flag, since only `cost`'s argparser
    defines `--summary` today -- a bare `summary` check would silently
    narrow a future subcommand adding a same-named flag. This function is
    shared by every `_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR` member
    except the members that bypass it and build their own roots; the
    comment above that tuple names them.
    """
    try:
        resolved_config_dir = config_dir()
    except ValueError as exc:
        # Every _SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR member that does not build its
        # own root reaches this transitively with no try/except of its own -- catch
        # here, once, matching this function's own --config-dir-extra
        # refusals' stderr+exit(2) convention above.
        print(f"{subcommand}: {exc}", file=sys.stderr)
        sys.exit(2)

    if subcommand == "cost" and bool(getattr(args, "summary", False)):
        return [resolved_config_dir / "projects"]

    extra_config_dirs: list[str] = getattr(args, "extra_config_dirs", None) or []

    config_dirs: list[Path] = []
    seen_resolved: set[Path] = set()
    for candidate in (resolved_config_dir, *declared_transcript_roots()):
        resolved = candidate.resolve()
        if resolved in seen_resolved:
            continue
        seen_resolved.add(resolved)
        config_dirs.append(candidate)
    for raw in extra_config_dirs:
        candidate = Path(raw)
        if not candidate.is_dir():
            print(f"{subcommand}: --config-dir {raw!r} is not a directory", file=sys.stderr)
            sys.exit(2)
        if not (candidate / "projects").is_dir():
            print(
                f"{subcommand}: --config-dir {raw!r} rejected: no projects/ subdirectory found",
                file=sys.stderr,
            )
            sys.exit(2)
        resolved = candidate.resolve()
        if resolved in seen_resolved:
            continue
        seen_resolved.add(resolved)
        config_dirs.append(candidate)

    _refuse_no_redact_above_one_root(args, config_dirs, subcommand)

    return [d / "projects" for d in config_dirs]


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
    # handler, so this message would otherwise reach stderr uncaught — the
    # same reasoning and fix already applied to the redact-map-miss assertion
    # a few lines below in the same loop (structural sibling, audited after a
    # cumulative-diff review caught the fix hadn't been applied here too).
    path_hash = hashlib.sha256(str(jsonl).encode()).hexdigest()[:12]
    raise AssertionError(
        f"cost: a session path (hash {path_hash}) matched no known scan root — roots list is"
        " out of sync with the session iterator (a symlinked project dir resolving outside"
        " every declared root is one way this can happen)"
    )


def _projects_glob(args: argparse.Namespace) -> str:
    return getattr(args, "projects", None) or "*"


def _single_level_projects_glob(value: str) -> str:
    """Runtime validator for --projects in each multi-root branch that
    matches the value against one directory name with fnmatch.

    Its callers are _resolve_project_scope and skill_invocation.py's
    cmd_skill_invocation, which inlines the equivalent branch.
    It is not an argparse type=, because whether the one-level restriction
    applies depends on how many roots the invocation resolves, not on the
    flag's syntax alone.
    It rejects '/', '**', '.', and '..', since each would silently match
    nothing or match something else against a single directory name.
    An empty value passes, since no consumer of --projects hands it to a
    matcher.
    """
    if "/" in value or "**" in value or value in (".", ".."):
        raise argparse.ArgumentTypeError(
            "must match one project-directory name: no '/' or '**', and not '.' or '..'"
        )
    return value


def _refuse_absolute_projects_glob(projects_glob: str, subcommand: str) -> None:
    """Exit 2 on an absolute --projects value, at every root count.

    Path.glob raises NotImplementedError on an absolute pattern, and
    corpus.iter_sessions is a generator, so that raise would surface on the
    caller's first next(), after any scan or redact-map build it had started.
    """
    if Path(projects_glob).anchor:
        print(
            f"{subcommand}: --projects: must be a glob under each root's projects/ directory,"
            " not an absolute path; --this-repo scopes to this repository;"
            " pass the project directory name, e.g. --projects='-home-user-repo*'",
            file=sys.stderr,
        )
        sys.exit(2)


def _branch_filter(args: argparse.Namespace) -> set[str] | None:
    raw: str | None = getattr(args, "branches", None)
    return {b for b in raw.split(",") if b} if raw else None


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
    branch_homes: BranchHomes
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
        # That guarantee depends on every subagent-file record carrying the flag (see docs/transcript-analysis.md, Limits).
        if bool(main_rec.get("isSidechain")):
            continue
        main_branch = _branch_tag(main_rec)
        if main_branch is None:
            continue
        main_ts = _parse_ts(main_rec.get("timestamp"))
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


def _session_branch_homes(records: Iterable[object]) -> BranchHomes:
    """Every branch name on the session's main-thread records, setting aside every _branch_never_joins_a_pr name, each
    with its home (see BranchHomes)."""
    homes: BranchHomes = {}
    for rec in records:
        if not isinstance(rec, dict) or bool(rec.get("isSidechain")):
            continue
        tag = _branch_tag(rec)
        if tag is None or _branch_never_joins_a_pr(tag):
            continue
        if homes.get(tag) is None:
            homes[tag] = _valid_cwd(rec)
    return homes


def _named_records_by_cwd(index_entries: Sequence[tuple[float, str, dict]]) -> dict[str, _NamedRecords]:
    named_by_cwd: dict[str, _NamedRecords] = {}
    for entry_ts, tag, rec in index_entries:
        cwd = _valid_cwd(rec)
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
    cwd = _valid_cwd(rec)
    turn_ts = _parse_ts(rec.get("timestamp"))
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
    take a branch (docs/transcript-analysis.md, "Detached-HEAD attribution")."""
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
        or not head_turn_ran_in_branch_checkout(_valid_cwd(rec), branch, home)
        or (ctx.record_in_repo is not None and not ctx.record_in_repo(rec))
    ):
        return tag
    return branch


def _session_branch_context(
    records: Sequence[dict], ancestor_scope: AncestorCwdScope | None = None, transcript_path: Path | None = None,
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
    rec_ts = _parse_ts(rec.get("timestamp"))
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
    return _attribute_pre_branch(carried, _parse_ts(rec.get("timestamp")), ctx.pre_branch_run)


def _parse_since_nd_arg(args: argparse.Namespace, subcommand: str) -> tuple[float | None, str | None]:
    """Parse the shared --since Nd flag (e.g. "35d") into (since_ts, since_raw).

    since_ts is None when --since is absent; since_raw is the raw flag value
    (or None) so callers can derive their own display label. Exits 1 on a
    malformed value, embedding `subcommand` in the error text to match each
    subcommand's own --since error message.
    """
    since_raw: str | None = getattr(args, "since", None) or None
    since_ts: float | None = None
    if since_raw:
        try:
            days = float(since_raw.rstrip("d"))
            since_ts = time.time() - days * 86400
        except ValueError:
            print(f"{subcommand}: --since: expected Nd like '35d', got {since_raw!r}", file=sys.stderr)
            sys.exit(1)
    return since_ts, since_raw


def _iso_date(s: str) -> str:
    """argparse type: validate a YYYY-MM-DD date string."""
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a valid YYYY-MM-DD date: {s!r}") from None
    return s


def _parse_absolute_window_args(
    args: argparse.Namespace,
    subcommand: str,
    since_attr: str = "since",
    until_attr: str = "until",
) -> tuple[float | None, float | None]:
    """Parse a pair of inclusive-day absolute --since/--until DATE flags into (since_ts, until_epoch).

    since_attr/until_attr name the args.Namespace attributes to read, since
    not every caller's argparse dest matches the "since"/"until" default
    (e.g. cmd_subagent_mix's since_date/until_date). subcommand is accepted
    for signature symmetry with _parse_since_nd_arg but is otherwise unused
    here: this helper has no malformed-value error path of its own to label.
    That relies on argparse's own type=_iso_date having already validated
    whichever attr the caller both declares that way on its own
    argparse.add_argument and actually consumes from this function's return.
    cmd_reviewer_yield is the one exception: its --since is the untyped
    Nd-relative flag _parse_since_nd_arg parses separately, and its call
    discards this function's since_ts half of the return entirely.
    Both bounds default to None when their flag is absent.
    """
    since_str: str | None = getattr(args, since_attr, None) or None
    until_str: str | None = getattr(args, until_attr, None) or None
    since_ts: float | None = _parse_ts(f"{since_str}T00:00:00Z") if since_str else None
    # Inclusive-day boundary: compute start of the *next* day and compare with strict <.
    # Adding 86400 seconds covers the entire until-day at any sub-second precision.
    until_epoch: float | None = None
    if until_str:
        day_start = _parse_ts(f"{until_str}T00:00:00Z")
        if day_start is not None:
            until_epoch = day_start + 86400
    return since_ts, until_epoch
