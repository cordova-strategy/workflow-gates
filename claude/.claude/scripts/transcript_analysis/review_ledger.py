"""Reads the review-narrative-ledger files under a config-dir root and attributes their rows to sessions.

The ledger-file open-failure line carries the `author-outcome:` prefix, since author-outcome reports it.
ledger_dispositions counts a ledger file unreadable on any stderr output from the reader, whatever its prefix.

The module also groups a stem's archived copies with its live file and reads them as one history.
Each caller's own one-file reader owns its failure policy for a member.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import _branch_records
from transcript_analysis import scope

# review-narrative-ledger's own directory name, one level under a Claude
# Code config-dir root -- mirrors review-ledger.sh's own $LEDGER_DIR.
_REVIEW_LEDGER_DIRNAME = "review-narrative-ledger"


def _config_dir_root_for_session(jsonl: Path) -> Path:
    """The Claude Code config-dir root a transcript file lives under.

    jsonl is always <config_dir_root>/projects/<project-slug>/<session_id>.jsonl,
    scope.PROJECTS_DIR's own layout. Every other root scope.resolve_scan_roots
    can produce (a --config-dir root) shares that identical <dir>/projects
    layout. The config-dir root is therefore three parents up regardless of
    which root produced this path.
    """
    return jsonl.parent.parent.parent


# json.loads raises ValueError for an integer over the interpreter's digit limit. ValueError is also the base
# of JSONDecodeError and UnicodeDecodeError. json.loads raises RecursionError for a line nested past the
# decoder's stack.
_DECODER_LIMIT_ERRORS = (ValueError, RecursionError)


def _read_ledger_rows_from_file(
    ledger_path: Path, *, skip_lines_over_decoder_limits: bool = False,
) -> tuple[list[dict], bool]:
    """(every JSON row from one ledger file, in file order; whether the
    file itself could be opened at all). A malformed or undecodable line
    (e.g. a torn multibyte write) is skipped, not fatal, mirroring
    corpus._parse_jsonl_records' own per-line tolerance for a transcript
    file with a corrupted line. A file that opens successfully but yields
    zero valid rows still reports opened=True. opened=False only when open()
    itself raised OSError -- e.g. the file matched a caller's earlier
    directory listing but was deleted or became unreadable before this
    call.

    The default lets a line over the decoder's limits propagate its error:
    ledger_dispositions._read_file_rows relies on that to count the whole
    file unreadable."""
    skipped_line_errors = (
        (json.JSONDecodeError, UnicodeDecodeError, *_DECODER_LIMIT_ERRORS)
        if skip_lines_over_decoder_limits
        else (json.JSONDecodeError, UnicodeDecodeError)
    )
    rows: list[dict] = []
    try:
        # Binary mode so a line that is not valid UTF-8 fails on its own
        # json.loads call instead of aborting the whole file's iteration.
        with open(ledger_path, "rb") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    row = json.loads(raw)
                except skipped_line_errors:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError as exc:
        print(
            f"author-outcome: couldn't read ledger file {ledger_path}: {exc}",
            file=sys.stderr,
        )
        return [], False
    return rows, True


# Session ids are letters, digits, underscore and hyphen -- review-ledger.sh's
# own _lib_valid_session_id_component pattern. A row naming any other
# session_id is ignored rather than attributed.
_SESSION_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")

# Every stem the writer names: a lowercase sha256 repo hash, one dot, then a branch hash or a session id.
LEDGER_STEM_PATTERN = re.compile(rf"[0-9a-f]{{64}}\.{_SESSION_ID_PATTERN.pattern}")
# The writer's %Y%m%dT%H%M%SZ stamp, with a four-digit year.
_COPY_STAMP_PATTERN = r"[0-9]{8}T[0-9]{6}Z"
_COPY_NAME_PATTERN = re.compile(rf"(?P<stem>{LEDGER_STEM_PATTERN.pattern})\.(?P<stamp>{_COPY_STAMP_PATTERN})\.jsonl")


def _list_ledger_files(ledger_dir: Path) -> list[Path]:
    """Every ledger file directly under ledger_dir, sorted by filename for a
    deterministic read order. [] when the directory does not exist. This is
    the index's only directory listing, so a test can stand in for a file
    that vanishes between the listing and the read."""
    return sorted(ledger_dir.glob("*.jsonl"))


def _ledger_file_session_component(ledger_path: Path) -> str:
    """The session-id slot of a `<repo_hash>.<session_id>.jsonl` filename.
    The repo hash is hex, so the first dot ends it. A branch-keyed file's
    second slot is a branch hash, which no session id equals."""
    return ledger_path.name.removesuffix(".jsonl").partition(".")[2]


def _file_signature(path: Path) -> tuple[int, int] | None:
    """(mtime_ns, size), the change signature the index re-parses on. None
    when the file cannot be stat'ed."""
    try:
        stat_result = path.stat()
    except OSError:
        return None
    return stat_result.st_mtime_ns, stat_result.st_size


def _row_session_id(row: dict, ledger_path: Path) -> str | None:
    """The session a ledger row belongs to: its own `session_id` when it
    has one, else the session id in its file's name (a row with no
    `session_id`). None for a row naming an invalid session id."""
    if "session_id" not in row:
        return _ledger_file_session_component(ledger_path) or None
    session_id = row["session_id"]
    if isinstance(session_id, str) and _SESSION_ID_PATTERN.fullmatch(session_id):
        return session_id
    return None


def _event_time_sort_key(row: dict) -> str:
    """The row's `event_time` when it is a string, else "" (see
    _LedgerIndex.entries_for_session)."""
    event_time = row.get("event_time")
    return event_time if isinstance(event_time, str) else ""


@dataclass(frozen=True)
class LedgerFile:
    """One stem's files. `name` is `<stem>.jsonl`, `copies` are in stamp order, and `live` is None for a copy-only stem.

    Readers key on `name`, so the first-dot session parse reads the session slot and never `<session>.<stamp>`.
    The list field makes an instance unhashable, so a dict keys on `name`.
    """

    name: str
    copies: list[Path]
    live: Path | None


@dataclass(frozen=True)
class LedgerHistory:
    """A stem's rows in history order, each with its member's copy stamp (None for the live file).

    A copy's stamp is its source file's mtime when it was archived.
    A row's stamp is therefore an upper bound on the row's write time, not the archive time.
    """

    rows: list[tuple[str | None, dict]]
    any_member_opened: bool
    unopened_members: list[Path]
    leading_copies_skipped: int


def _parse_copy_name(file_name: str) -> tuple[str, str] | None:
    """(stem, stamp) of a name the writer makes for a copy, else None."""
    match = _COPY_NAME_PATTERN.fullmatch(file_name)
    return (match["stem"], match["stamp"]) if match else None


def group_ledger_files(live_files: Iterable[Path], copy_files: Iterable[Path]) -> list[LedgerFile]:
    """One LedgerFile per stem, sorted by name.

    Every live file is the live member of its own name, whatever that name holds.
    A copy joins a stem only when its name is `<stem>.<stamp>.jsonl`, and any other name is skipped without a count.
    A call takes one root's listings, because ledger names carry no account component.
    Two roots' copies would merge into one history.
    """
    live_by_name = {live_file.name: live_file for live_file in live_files}
    copies_by_name: dict[str, list[tuple[str, Path]]] = {}
    for copy_file in copy_files:
        parsed = _parse_copy_name(copy_file.name)
        if parsed is not None:
            stem, stamp = parsed
            copies_by_name.setdefault(f"{stem}.jsonl", []).append((stamp, copy_file))
    return [
        LedgerFile(
            name=name,
            copies=[copy_file for _stamp, copy_file in sorted(copies_by_name.get(name, []))],
            live=live_by_name.get(name),
        )
        for name in sorted(live_by_name.keys() | copies_by_name.keys())
    ]


def _is_regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _begins_with(other_rows: list[dict], rows: list[dict]) -> bool:
    """Whether other_rows starts with rows. Rows nested past the interpreter's comparison depth count as not beginning with them.

    json.loads accepts a row nested deeper than `==` can compare, and `read_member` has already reported that member opened.
    """
    if len(other_rows) < len(rows):
        return False
    try:
        return other_rows[:len(rows)] == rows
    except RecursionError:
        return False


def _is_leading_run_of_another_member(position: int, member_rows: list[list[dict]]) -> bool:
    """Whether another opened member's rows begin with this member's rows, the later one winning a tie.

    In the worst case the pass over a stem compares each copy with every other opened member,
    so its cost is quadratic in the stem's copies.
    It has no cap.
    The writer's copies of one stem need source mtimes at least the 30-day idle floor apart,
    and a repeat sweep rewrites the same copy name.
    That makes about one writer-made copy per stem per idle window.
    A pile of planted copies has no such bound and costs time.
    """
    rows = member_rows[position]
    for other_position, other_rows in enumerate(member_rows):
        if other_position == position or not _begins_with(other_rows, rows):
            continue
        if len(other_rows) > len(rows) or other_position > position:
            return True
    return False


def read_ledger_file(
    ledger_file: LedgerFile, read_member: Callable[[Path], tuple[list[dict], bool]],
) -> LedgerHistory:
    """Reads the copies in stamp order and the live file last, each through `read_member`.

    `ledger_file` must come from `group_ledger_files`, which guarantees every copy name parses.
    A hand-built LedgerFile with an unparsable copy name is outside the contract.

    `read_member` returns (rows, opened) and owns the member's failure policy.
    A copy that lstat does not show as a regular file counts as not opened, and `read_member` is not called for it.
    The lstat guard covers copies only, so `read_member` owns the live file's check.
    The guard detects neither a swap between the lstat and the open nor a hard link.

    A copy is skipped when another opened member's rows begin with all of its rows, which removes every overlap the
    writer makes. Of two copies with equal rows the later is kept, and the live file is never skipped.
    The kept members' rows are concatenated in history order, with a repeated row kept.
    """
    members = [(_parse_copy_name(copy_file.name)[1], copy_file) for copy_file in ledger_file.copies]
    if ledger_file.live is not None:
        members.append((None, ledger_file.live))

    opened_stamps: list[str | None] = []
    opened_rows: list[list[dict]] = []
    unopened_members: list[Path] = []
    for stamp, member_path in members:
        if stamp is not None and not _is_regular_file(member_path):
            unopened_members.append(member_path)
            continue
        rows, opened = read_member(member_path)
        if opened:
            opened_stamps.append(stamp)
            opened_rows.append(rows)
        else:
            unopened_members.append(member_path)

    history_rows: list[tuple[str | None, dict]] = []
    leading_copies_skipped = 0
    for position, (stamp, rows) in enumerate(zip(opened_stamps, opened_rows, strict=True)):
        if stamp is not None and _is_leading_run_of_another_member(position, opened_rows):
            leading_copies_skipped += 1
            continue
        history_rows.extend((stamp, row) for row in rows)
    return LedgerHistory(
        rows=history_rows,
        any_member_opened=bool(opened_rows),
        unopened_members=unopened_members,
        leading_copies_skipped=leading_copies_skipped,
    )


def _archive_home() -> str:
    """The HOME the archive lookups use. An unset HOME reads as empty, as the writer's `${HOME:-}` does."""
    return os.environ.get("HOME", "")


# Level tag for the gap counter of a copy directory's listing, as scope's own level tags are.
_GAP_COPY_DIR = "copy-dir"


@dataclass(frozen=True)
class _RootLookup:
    state: _branch_records.SubtreeState
    copy_files: list[Path]


@dataclass(frozen=True)
class ArchiveCopyCounts:
    """Copies and stems counted over the latest read of each stem."""

    copies_read: int
    copies_unread: int
    stems_only_in_archive: int


class LedgerArchive:
    """One run's lookups of archived ledger copies, per config-dir root.

    A root's `review-narrative-ledger` subtree is resolved and listed once, and the verdict holds for the run.
    A link swapped in for the account directory or the subtree after the lookup is followed, because read_ledger_file's
    lstat leaves only the copy's own name unfollowed.
    That gives a same-user process nothing it could not get by writing copies into the subtree directly, because
    account directories are not an access boundary (`docs/agent-branch-records.md` § "Snapshots").
    """

    def __init__(self, home: str | os.PathLike[str] | None = None):
        self._home = _archive_home() if home is None else home
        self._lookups: dict[Path, _RootLookup] = {}
        # (copies read, copies unread, whether the stem has no live file), per (root, stem name), last read wins.
        self._stem_reads: dict[tuple[Path, str], tuple[int, int, bool]] = {}

    def _lookup(self, config_dir_root: Path) -> _RootLookup:
        lookup = self._lookups.get(config_dir_root)
        if lookup is None:
            lookup = self._lookups[config_dir_root] = self._resolve(config_dir_root)
        return lookup

    def _resolve(self, config_dir_root: Path) -> _RootLookup:
        subtree = _branch_records.archive_subtree(config_dir_root, _REVIEW_LEDGER_DIRNAME, self._home)
        if subtree.state is not _branch_records.SubtreeState.PRESENT:
            return _RootLookup(subtree.state, [])
        gaps: Counter[str] = Counter()
        # iterdir, not glob, because Path.glob returns nothing for a directory it cannot list.
        entries = scope._list_dir_recording_gaps(subtree.directory, gaps, _GAP_COPY_DIR)
        if gaps:
            return _RootLookup(_branch_records.SubtreeState.UNREADABLE, [])
        return _RootLookup(subtree.state, [entry for entry in entries if entry.name.endswith(".jsonl")])

    def state(self, config_dir_root: Path) -> _branch_records.SubtreeState:
        return self._lookup(config_dir_root).state

    def root_states(self) -> dict[Path, _branch_records.SubtreeState]:
        """The state of every root looked up so far."""
        return {root: lookup.state for root, lookup in self._lookups.items()}

    def copy_files(self, config_dir_root: Path) -> list[Path]:
        """Every `.jsonl` entry of the root's archived subtree, [] unless its state is `present`.

        The names are unvalidated and not for display.
        `group_ledger_files` filters them by the copy-name rule.
        """
        return list(self._lookup(config_dir_root).copy_files)

    def record_read(self, config_dir_root: Path, ledger_file: LedgerFile, history: LedgerHistory) -> None:
        """Records a stem's read, replacing an earlier record of the same stem under the root."""
        copies_unread = sum(1 for member in history.unopened_members if member != ledger_file.live)
        self._stem_reads[(config_dir_root, ledger_file.name)] = (
            len(ledger_file.copies) - copies_unread, copies_unread, bool(ledger_file.copies) and ledger_file.live is None,
        )

    def copy_counts(self) -> ArchiveCopyCounts:
        reads = list(self._stem_reads.values())
        return ArchiveCopyCounts(
            copies_read=sum(copies_read for copies_read, _unread, _only in reads),
            copies_unread=sum(copies_unread for _read, copies_unread, _only in reads),
            stems_only_in_archive=sum(1 for _read, _unread, only_in_archive in reads if only_in_archive),
        )


class _LedgerIndex:
    """The parsed rows of every ledger file under one config-dir root,
    attributed to sessions by _row_session_id.

    refresh() re-lists the directory and re-parses only files whose
    (mtime_ns, size) changed since the previous refresh, so a file that
    appears or grows between two session lookups is seen, and an unchanged
    file is parsed once however many sessions read it. A file whose last
    open failed is retried on every refresh.
    """

    def __init__(self, ledger_dir: Path):
        self._ledger_dir = ledger_dir
        self._parsed_files: dict[Path, tuple[tuple[int, int] | None, list[dict], bool]] = {}
        self._rows_by_session: dict[str, list[tuple[Path, dict]]] = {}
        self._sessions_with_opened_file: set[str] = set()

    def refresh(self) -> None:
        parsed_files: dict[Path, tuple[tuple[int, int] | None, list[dict], bool]] = {}
        changed = False
        listed_files = _list_ledger_files(self._ledger_dir)
        for ledger_path in listed_files:
            signature = _file_signature(ledger_path)
            cached = self._parsed_files.get(ledger_path)
            if signature is not None and cached is not None and cached[0] == signature and cached[2]:
                parsed_files[ledger_path] = cached
                continue
            rows, opened = _read_ledger_rows_from_file(ledger_path, skip_lines_over_decoder_limits=True)
            parsed_files[ledger_path] = (signature, rows, opened)
            changed = True
        if changed or parsed_files.keys() != self._parsed_files.keys():
            self._parsed_files = parsed_files
            self._attribute_rows(listed_files)

    def _attribute_rows(self, listed_files: list[Path]) -> None:
        rows_by_session: dict[str, list[tuple[Path, dict]]] = {}
        sessions_with_opened_file: set[str] = set()
        for ledger_path in listed_files:
            _signature, rows, opened = self._parsed_files[ledger_path]
            if opened:
                sessions_with_opened_file.add(_ledger_file_session_component(ledger_path))
            for row in rows:
                session_id = _row_session_id(row, ledger_path)
                if session_id is not None:
                    rows_by_session.setdefault(session_id, []).append((ledger_path, row))
        self._rows_by_session = rows_by_session
        self._sessions_with_opened_file = sessions_with_opened_file

    def entries_for_session(self, session_id: str) -> tuple[list[tuple[int, dict]], bool]:
        """(the session's rows, each tagged with its source file's position
        among the files the session has rows in, in filename order; whether
        a session-keyed file `<repo_hash>.<session_id>.jsonl` was opened).

        Rows are stable-sorted by their own `event_time` (an ISO-8601 UTC
        string that sorts correctly lexically; missing or non-string -> "" so a
        legacy pre-event_time row, or a row a foreign writer typed oddly,
        sorts first). Python's sort is stability-guaranteed,
        so ties keep file-encounter order. review-ledger.sh's own `show`
        (`sort_by(.event_time // "")`) has no such guarantee from jq -- see
        that comment for the caveat.
        """
        file_positions: dict[Path, int] = {}
        entries = [
            (file_positions.setdefault(ledger_path, len(file_positions)), row)
            for ledger_path, row in self._rows_by_session.get(session_id, [])
        ]
        entries.sort(key=lambda entry: _event_time_sort_key(entry[1]))
        return entries, session_id in self._sessions_with_opened_file


def _read_ledger_row_entries_for_session(
    jsonl: Path, ledger_indexes: dict[Path, _LedgerIndex] | None = None,
) -> tuple[list[tuple[int, dict]], bool]:
    """Every ledger row attributed to this transcript's own session id, as
    (file_index, row) entries (see _LedgerIndex.entries_for_session), and
    whether a session-keyed ledger file for it was opened.

    ledger_indexes holds one index per config-dir root and is shared across
    a caller's lookups so an unchanged file is parsed once. None uses a
    private index, which parses every file it reads.

    The bool is what author_outcome._ledger_possibly_swept keys on: a session-keyed file
    that matched the directory listing but raised OSError on open -- e.g.
    evicted by review-ledger.sh clear-stale in the window between the
    listing and the read -- does not count. That distinguishes the eviction
    race from a file that opened and holds zero valid JSON rows.
    """
    config_dir_root = _config_dir_root_for_session(jsonl)
    indexes = {} if ledger_indexes is None else ledger_indexes
    index = indexes.get(config_dir_root)
    if index is None:
        index = indexes[config_dir_root] = _LedgerIndex(config_dir_root / _REVIEW_LEDGER_DIRNAME)
    index.refresh()
    return index.entries_for_session(jsonl.stem)
