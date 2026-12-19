"""Reads each scanned account's branch-records transcript archive, whose layout `docs/agent-branch-records.md` § "Snapshots" owns.

An account's archive is classified once per process, and its result is kept for every later enumeration.
Each archive entry is kind-checked when its session is listed, not when it is opened.
"""
from __future__ import annotations

import enum
import os
import re
import stat
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import _branch_records
from transcript_analysis import corpus

_PROJECTS_SUBTREE = "projects"
_SESSION_SUFFIX = ".jsonl"
_META_SUFFIX = ".meta.json"

# The writer's beside-generation stamp: the original's UTC mtime as %Y%m%dT%H%M%SZ, spelled with ASCII digits only.
_STAMP_PATTERN = r"[0-9]{8}T[0-9]{6}Z"
_BESIDE_NAME = re.compile(rf"(?P<plain>.+{re.escape(_SESSION_SUFFIX)})\.(?P<stamp>{_STAMP_PATTERN})")

DOC_POINTER = 'see docs/transcript-analysis.md § "Archived transcripts"'


class ArchiveOutcome(enum.StrEnum):
    NONE = "none"
    UNRESOLVABLE = "unresolvable"
    UNMOUNTED = "unmounted"
    UNREADABLE = "unreadable"
    PRESENT = "present"


class Refusal(NamedTuple):
    cause: str
    exit_code: int
    line: str


def _refusal(cause: str, exit_code: int) -> Refusal:
    return Refusal(cause, exit_code, f"transcript-analysis: {cause} -- no report written; {DOC_POINTER}")


REFUSALS: dict[ArchiveOutcome, Refusal] = {
    ArchiveOutcome.UNRESOLVABLE: _refusal(
        "the transcript archive could not be located, because HOME is not an absolute path"
        " or the config directory does not resolve",
        2,
    ),
    ArchiveOutcome.UNMOUNTED: _refusal(
        "the transcript archive root has no readiness marker, so its volume may be unmounted or its setup unfinished",
        1,
    ),
    ArchiveOutcome.UNREADABLE: _refusal("a scanned account's transcript archive could not be read", 1),
}

# A scan-gap refusal's own advice checks only live `projects/` directories, so it ends with this.
ARCHIVE_GAP_NOTE = f"A gap can also sit in the transcript archive; {DOC_POINTER}."


@dataclass(frozen=True)
class RootArchive:
    """One scan root's archive. Only a `present` outcome sets `projects_dir`, `real_projects_dir` and `slug_dirs`."""

    outcome: ArchiveOutcome
    config_dir: Path
    root_resolved: Path
    projects_dir: Path | None = None
    real_projects_dir: Path | None = None
    slug_dirs: dict[str, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class ArchivedSession:
    """`generations` maps the plain path of the main file and of each subagent `.jsonl` file to its newest generation."""

    plain_path: Path
    generations: dict[Path, Path]

    @property
    def main_generation(self) -> Path:
        return self.generations[self.plain_path]


class _Gap:
    def __repr__(self) -> str:
        return "GAP"


# `archived_sessions_in` maps a session to GAP when a listing or `lstat` of one of its entries fails.
GAP = _Gap()
SessionEntry = ArchivedSession | _Gap

_KEPT_ARCHIVES: dict[Path, RootArchive] = {}


def _outcome_of_unmarked_root(home: str) -> ArchiveOutcome:
    try:
        os.lstat(_branch_records.archive_root(home))
    except (FileNotFoundError, NotADirectoryError):
        return ArchiveOutcome.NONE
    except OSError:
        return ArchiveOutcome.UNMOUNTED
    return ArchiveOutcome.UNMOUNTED


def _list_slug_dirs(projects_dir: Path) -> dict[str, Path] | None:
    """Each entry of `projects_dir` that `lstat` shows as a directory, or None when a listing or `lstat` fails."""
    slug_dirs: dict[str, Path] = {}
    try:
        for name in sorted(os.listdir(projects_dir)):
            entry = projects_dir / name
            if stat.S_ISDIR(os.lstat(entry).st_mode):
                slug_dirs[name] = entry
    except OSError:
        return None
    return slug_dirs


def _classify_archive(config_dir: Path, root_resolved: Path, home: str) -> RootArchive:
    def archive_with(outcome: ArchiveOutcome, **present_fields) -> RootArchive:
        return RootArchive(outcome, config_dir, root_resolved, **present_fields)

    try:
        config_dir_mode = os.stat(config_dir).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return archive_with(ArchiveOutcome.NONE)
    except OSError:
        return archive_with(ArchiveOutcome.UNREADABLE)
    if not stat.S_ISDIR(config_dir_mode):
        return archive_with(ArchiveOutcome.NONE)

    subtree = _branch_records.archive_subtree(config_dir, _PROJECTS_SUBTREE, home)
    match subtree.state:
        case _branch_records.SubtreeState.UNRESOLVABLE:
            return archive_with(ArchiveOutcome.UNRESOLVABLE)
        case _branch_records.SubtreeState.ABSENT:
            return archive_with(ArchiveOutcome.NONE)
        case _branch_records.SubtreeState.UNREADABLE:
            return archive_with(ArchiveOutcome.UNREADABLE)
        case _branch_records.SubtreeState.UNMARKED:
            return archive_with(_outcome_of_unmarked_root(home))
    slug_dirs = _list_slug_dirs(subtree.directory)
    if slug_dirs is None:
        return archive_with(ArchiveOutcome.UNREADABLE)
    return archive_with(
        ArchiveOutcome.PRESENT,
        projects_dir=subtree.directory,
        real_projects_dir=Path(os.path.realpath(subtree.directory)),
        slug_dirs=slug_dirs,
    )


def classify_root_archives(roots: Sequence[Path], home: str) -> list[RootArchive]:
    """Each root's archive in root order, classified once per config dir.

    A later call returns the kept result, whatever `home` it passes.
    The key is the config dir, not the root's resolved path: `_resolve_cost_roots` makes two roots of two config dirs
    whose `projects` resolve to one directory, and each has its own archive.
    """
    archives: list[RootArchive] = []
    for root in roots:
        config_dir = root.parent.absolute()
        key = config_dir.resolve()
        archive = _KEPT_ARCHIVES.get(key)
        if archive is None:
            archive = _KEPT_ARCHIVES[key] = _classify_archive(config_dir, root.resolve(), home)
        archives.append(archive)
    return archives


def resolve_root_archives(roots: Sequence[Path], home: str) -> list[RootArchive]:
    """`classify_root_archives`, exiting with the first refusing root's refusal."""
    archives = classify_root_archives(roots, home)
    for archive in archives:
        refusal = REFUSALS.get(archive.outcome)
        if refusal is not None:
            print(refusal.line, file=sys.stderr)
            sys.exit(refusal.exit_code)
    return archives


def scanned_archive_for(path: Path) -> RootArchive | None:
    """The kept `present` archive whose `projects/` path, as spelled or as its real path, is an ancestor of `path`."""
    for archive in _KEPT_ARCHIVES.values():
        if archive.outcome is not ArchiveOutcome.PRESENT:
            continue
        if archive.projects_dir in path.parents or archive.real_projects_dir in path.parents:
            return archive
    return None


class _Generation(NamedTuple):
    mtime_ns: int
    is_beside: bool
    stamp: str
    path: Path


class _SkipSession(Exception):
    """An entry a reader would open is not the kind the writer makes."""


class _GapSession(Exception):
    """A listing or `lstat` of an entry failed."""


def _lstat_regular(path: Path) -> os.stat_result:
    try:
        entry_stat = os.lstat(path)
    except OSError as exc:
        raise _GapSession from exc
    if not stat.S_ISREG(entry_stat.st_mode):
        raise _SkipSession
    return entry_stat


def _list_directory(directory: Path) -> list[str]:
    try:
        return sorted(os.listdir(directory))
    except OSError as exc:
        raise _GapSession from exc


def _beside_names_by_plain_name(listing: Sequence[str]) -> dict[str, list[str]]:
    besides: dict[str, list[str]] = {}
    for name in listing:
        beside = _BESIDE_NAME.fullmatch(name)
        if beside is not None:
            besides.setdefault(beside["plain"], []).append(name)
    return besides


def _newest_generation(directory: Path, plain_name: str, beside_names: Sequence[str]) -> Path:
    """The generation of `plain_name` with the latest mtime, as the writer sets each copy's mtime to its original's.

    On equal mtimes a beside generation beats the plain name, and the greatest stamp wins among beside generations.
    """
    generations = [_Generation(_lstat_regular(directory / plain_name).st_mtime_ns, False, "", directory / plain_name)]
    for name in beside_names:
        stamp = _BESIDE_NAME.fullmatch(name)["stamp"]
        generations.append(_Generation(_lstat_regular(directory / name).st_mtime_ns, True, stamp, directory / name))
    return max(generations).path


def _subagent_generations(session_dir: Path) -> dict[Path, Path]:
    subagents_dir = session_dir / corpus.SUBAGENT_SUBDIR
    try:
        subagents_mode = os.lstat(subagents_dir).st_mode
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise _GapSession from exc
    if not stat.S_ISDIR(subagents_mode):
        raise _SkipSession
    listing = _list_directory(subagents_dir)
    besides = _beside_names_by_plain_name(listing)
    generations: dict[Path, Path] = {}
    for name in listing:
        if name.endswith(_SESSION_SUFFIX):
            generations[subagents_dir / name] = _newest_generation(subagents_dir, name, besides.get(name, ()))
        elif name.endswith(_META_SUFFIX):
            _lstat_regular(subagents_dir / name)
    return generations


def _archived_session(
    slug_dir: Path, session_name: str, listed_names: frozenset[str], beside_names: Sequence[str],
) -> ArchivedSession:
    plain_path = slug_dir / session_name
    generations = {plain_path: _newest_generation(slug_dir, session_name, beside_names)}
    session_id = session_name.removesuffix(_SESSION_SUFFIX)
    if session_id in listed_names:
        session_dir = slug_dir / session_id
        try:
            session_dir_mode = os.lstat(session_dir).st_mode
        except OSError as exc:
            raise _GapSession from exc
        if not stat.S_ISDIR(session_dir_mode):
            raise _SkipSession
        generations.update(_subagent_generations(session_dir))
    return ArchivedSession(plain_path, generations)


def archived_sessions_in(slug_dir: Path) -> dict[str, SessionEntry] | None:
    """Each session of an archived slug directory by id, or None when the directory cannot be listed.

    A session whose entry is not a regular file or directory, as the writer makes them, is left out.
    A session whose listing or `lstat` of an entry fails maps to GAP.
    """
    try:
        listing = sorted(os.listdir(slug_dir))
    except OSError:
        return None
    listed_names = frozenset(listing)
    besides = _beside_names_by_plain_name(listing)
    sessions: dict[str, SessionEntry] = {}
    for name in listing:
        if not name.endswith(_SESSION_SUFFIX):
            continue
        session_id = name.removesuffix(_SESSION_SUFFIX)
        try:
            sessions[session_id] = _archived_session(slug_dir, name, listed_names, besides.get(name, ()))
        except _SkipSession:
            continue
        except _GapSession:
            sessions[session_id] = GAP
    return sessions
