"""Reads Claude Code transcripts for post-crash-sessions.py.

The transcript format is undocumented first-party state, so every field is read defensively. message, content, and
toolUseResult are never bound to a variable.
"""
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from itertools import chain
from pathlib import Path
from typing import NamedTuple

# Matches transcript_analysis/corpus.py's SUBAGENT_SUBDIR by value, not by import, so post-crash-sessions depends on
# nothing in that package.
_SUBAGENT_SUBDIR = "subagents"

# Record types that carry a session's titles, mapped to the field holding the title, in order of precedence.
_TITLE_FIELDS = {"custom-title": "customTitle", "agent-name": "agentName", "ai-title": "aiTitle"}
_REMOTE_CONTROL_TYPE = "bridge-session"

# C1 controls and the Unicode Bidi_Control characters, which can act on a terminal or reorder a displayed title.
_TITLE_DELETIONS = dict.fromkeys(
    [*range(0x80, 0xA0), 0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)]
)

# A main-transcript line holding none of these keys or values can add nothing beyond a cwd and gitBranch pair.
_MAIN_ONLY_MARKERS = (
    b'"origin"', b'"promptSource"', b'"assistant"', b'"customTitle"', b'"agentName"', b'"aiTitle"',
    b'"bridgeSessionId"',
)

# A cwd or gitBranch string value in compact JSON, captured with its quotes.
_LOCATION_VALUE = re.compile(rb'"(cwd|gitBranch)":("[^"\\]*(?:\\.[^"\\]*)*")')


@dataclass
class TranscriptInfo:
    session_id: str
    cwd: str | None
    git_branch: str | None
    first_seen_ts: float | None
    last_activity: float | None
    has_main: bool
    subagent_count: int
    path: Path
    # The config dir this transcript was found under -- None only when a
    # test constructs an entry directly without one.
    config_dir: Path | None = None


class TranscriptFile(NamedTuple):
    path: Path
    # Resolved, so it compares equal to a row's resolved config dir.
    config_dir: Path


@dataclass
class TranscriptFiles:
    """A session's transcript files across every scanned config dir, those with no parseable record included."""

    mains: list[TranscriptFile] = field(default_factory=list)
    subagents: list[TranscriptFile] = field(default_factory=list)

    def under(self, config_dir: Path | None) -> tuple[list[Path], list[Path], bool]:
        """The main and subagent paths under the resolved config_dir, or every path when config_dir is None. The flag
        is True when a transcript is left out."""
        mains = [file.path for file in self.mains if config_dir is None or file.config_dir == config_dir]
        subagents = [file.path for file in self.subagents if config_dir is None or file.config_dir == config_dir]
        selected = {*mains, *subagents}
        outside = [file.path for file in (*self.mains, *self.subagents) if file.path not in selected]
        if not outside:
            return mains, subagents, False
        # A symlink can put one file under two config dirs, and that file is not left out.
        selected_targets = {path.resolve() for path in selected}
        return mains, subagents, any(path.resolve() not in selected_targets for path in outside)


class BranchLocation(NamedTuple):
    cwd: str
    git_branch: str | None


@dataclass(frozen=True)
class ConversationFacts:
    name: str | None
    remote_control_id: str | None
    # None when a transcript was not read in full, so a branch may be missing.
    branches: list[BranchLocation] | None
    last_worked_at: float | None


def _sanitize_for_terminal(value) -> str | None:
    """Strip control/escape bytes before a value can ever reach rendered
    output. cwd, gitBranch, and sessionId are read from local state, but
    gitBranch and cwd both trace back to strings someone else could choose
    (a branch name, a directory name) — an unstripped ESC byte would let a
    crafted one inject terminal escape sequences (OSC title-set, clipboard
    writes, output hiding) at render time, the same reasoning
    statusline-command.sh's account-info block already applies to
    ~/.claude.json fields. Surrogate code points are stripped too: jq rejects
    a whole JSON document over a lone high surrogate. A non-string value
    (schema drift, or a hostile field of the wrong JSON type) degrades to None
    rather than raising."""
    if not isinstance(value, str):
        return None
    return "".join(ch for ch in value if ord(ch) >= 0x20 and ch != "\x7f" and not "\ud800" <= ch <= "\udfff")


def _sanitize_title(value: str | None) -> str | None:
    sanitized = _sanitize_for_terminal(value)
    return None if sanitized is None else sanitized.translate(_TITLE_DELETIONS)


def _parse_iso_ts(raw) -> float | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def _safe_mtime(path: Path) -> float | None:
    """path.stat() can fail on a real, narrow TOCTOU window — a prior read of
    path succeeded, then it became unreadable before stat(). None means
    unknown, never a substitute timestamp: a stat failure silently coerced to
    epoch 0 would sort as older than everything and, if ever compared against
    boot_time, would misclassify an unknown-age entry as pre-boot evidence."""
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _max_optional_float(a: float | None, b: float | None) -> float | None:
    """max() that treats None as unknown rather than negative infinity — an
    unknown value never wins, but two unknowns stay unknown instead of
    collapsing to a value that would render as a bogus epoch timestamp."""
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


# ---------------------------------------------------------------------------
# Corpus scan
# ---------------------------------------------------------------------------

def _read_transcript_head(jsonl: Path) -> tuple[bool, str | None, str | None, str | None]:
    """Read records up to the first cwd-bearing one.

    Extracts only cwd, gitBranch, and timestamp — sessionId is taken from the
    filename stem (this toolkit's existing convention: transcript-analysis.py
    treats jsonl.stem as the canonical session id throughout). message,
    content, and toolUseResult are never bound to a variable.

    Returns (any_record_parsed, cwd, git_branch, timestamp).
    """
    try:
        if jsonl.stat().st_size == 0:
            return False, None, None, None
    except OSError:
        return False, None, None, None
    any_parsed = False
    cwd: str | None = None
    git_branch: str | None = None
    timestamp: str | None = None
    try:
        with open(jsonl, "rb") as fh:
            # No record limit: any number of records can precede the first cwd-bearing one, and stopping early leaves
            # the session's directory unknown.
            for raw in fh:
                try:
                    rec = json.loads(raw.decode("utf-8"))
                except (ValueError, RecursionError):
                    continue
                any_parsed = True
                if isinstance(rec, dict) and "cwd" in rec:
                    cwd = _sanitize_for_terminal(rec.get("cwd"))
                    git_branch = _sanitize_for_terminal(rec.get("gitBranch"))
                    timestamp = rec.get("timestamp")
                    break
    except OSError:
        pass
    return any_parsed, cwd, git_branch, timestamp


def _scan_transcripts(
    config_dirs: list[Path],
) -> tuple[dict[str, TranscriptInfo], set[str], dict[str, TranscriptFiles]]:
    """One pass over the head of every transcript across every config dir.

    Returns (transcripts keyed by session id, every cwd value discovered —
    including from subagent files, which is what lets the cwd-harvest half
    of source B reach a nested worktree lock the depth-limited find misses —
    and every transcript file keyed by session id).
    """
    transcripts: dict[str, TranscriptInfo] = {}
    cwds: set[str] = set()
    files: dict[str, TranscriptFiles] = {}

    for cdir in config_dirs:
        projects_dir = cdir / "projects"
        if not projects_dir.is_dir():
            continue
        resolved_cdir = cdir.resolve()

        for jsonl in sorted(projects_dir.glob("*/*.jsonl")):
            has_record, cwd, git_branch, ts_raw = _read_transcript_head(jsonl)
            if cwd:
                cwds.add(cwd)
            # jsonl.stem is a filename, not a validated field — POSIX permits raw
            # ESC/BEL bytes there, so it is sanitized like every other untrusted
            # session id before being used as this session's key and identity.
            session_id = _sanitize_for_terminal(jsonl.stem)
            files.setdefault(session_id, TranscriptFiles()).mains.append(TranscriptFile(jsonl, resolved_cdir))
            if not has_record:
                continue
            transcripts[session_id] = TranscriptInfo(
                session_id=session_id, cwd=cwd, git_branch=git_branch,
                first_seen_ts=_parse_iso_ts(ts_raw), last_activity=_safe_mtime(jsonl),
                has_main=True, subagent_count=0, path=jsonl, config_dir=cdir,
            )

        for sub_jsonl in sorted(projects_dir.glob(f"*/*/{_SUBAGENT_SUBDIR}/*.jsonl")):
            # Sanitized the same way as the main-loop session id above, so a
            # session with both a main transcript and subagent transcripts
            # keys to the same dict entry instead of splitting into two.
            parent_session_id = _sanitize_for_terminal(sub_jsonl.parents[1].name)
            files.setdefault(parent_session_id, TranscriptFiles()).subagents.append(
                TranscriptFile(sub_jsonl, resolved_cdir)
            )
            has_record, cwd, _git_branch, _ts_raw = _read_transcript_head(sub_jsonl)
            if cwd:
                cwds.add(cwd)
            if not has_record:
                continue
            sub_mtime = _safe_mtime(sub_jsonl)
            info = transcripts.get(parent_session_id)
            if info is None:
                info = TranscriptInfo(
                    session_id=parent_session_id, cwd=None, git_branch=None,
                    first_seen_ts=None, last_activity=None,
                    has_main=False, subagent_count=0, path=sub_jsonl, config_dir=cdir,
                )
                transcripts[parent_session_id] = info
            info.subagent_count += 1
            info.last_activity = _max_optional_float(info.last_activity, sub_mtime)

    return transcripts, cwds, files


# ---------------------------------------------------------------------------
# Conversation facts
# ---------------------------------------------------------------------------

def _string_field(record: dict, key: str) -> str | None:
    """record[key] when it is a string, None when it is absent or null. Any other type raises ValueError."""
    value = record.get(key)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{key} is not a string")
    return value


def _work_time(record: dict, record_type: str | None) -> float | None:
    """The time of a prompt or a model reply, None for any other record. Raises ValueError when a field has the wrong
    type, or when a prompt or reply has no usable time."""
    if record_type == "user":
        origin = record.get("origin")
        if origin is not None and not isinstance(origin, dict):
            raise ValueError("origin is not an object")
        origin_kind = _string_field(origin, "kind") if origin is not None else None
        prompt_source = _string_field(record, "promptSource")
        is_work = origin_kind == "human" or prompt_source not in (None, "system")
    else:
        # Claude Code's own placeholder replies carry isApiErrorMessage.
        is_work = record_type == "assistant" and "isApiErrorMessage" not in record
    if not is_work:
        return None
    worked_at = _parse_iso_ts(_string_field(record, "timestamp"))
    if worked_at is None:
        raise ValueError("a prompt or reply has no usable time")
    return worked_at


def _raw_location(line: bytes) -> tuple[bytes, bytes] | None:
    """The raw cwd and gitBranch text of a line that names each exactly once, else None."""
    matches = _LOCATION_VALUE.findall(line)
    values = dict(matches)
    if len(matches) != 2 or len(values) != 2:
        return None
    return values[b"cwd"], values[b"gitBranch"]


class _FactCollector:
    """Accumulates one session's facts over its transcripts."""

    def __init__(self) -> None:
        self.titles: dict[str, str] = {}
        self.remote_control_id: str | None = None
        self.last_worked_at: float | None = None
        self.partly_read = False
        # Both cover only the transcript being read.
        self.file_branches: dict[BranchLocation, None] = {}  # insertion-ordered set
        self.seen_locations: set[tuple[bytes, bytes]] = set()

    def read(self, transcript: Path, *, is_main: bool) -> list[BranchLocation]:
        """Add transcript's facts and return its distinct branch pairs in first-seen order."""
        self.file_branches = {}
        self.seen_locations = set()
        try:
            with open(transcript, "rb") as fh:
                for raw in fh:
                    self._read_line(raw.strip(), is_main=is_main)
        except OSError:
            self.partly_read = True
        return list(self.file_branches)

    def _read_line(self, line: bytes, *, is_main: bool) -> None:
        """Parse line only when it can add a fact. A damaged line adds none."""
        if not line:
            return
        if not (line.startswith(b"{") and line.endswith(b"}")):
            self.partly_read = True
            return
        location = _raw_location(line)
        can_add_branch = b'"cwd"' in line and (location is None or location not in self.seen_locations)
        if not (can_add_branch or (is_main and any(marker in line for marker in _MAIN_ONLY_MARKERS))):
            return
        try:
            record = json.loads(line.decode("utf-8"))
            self._add(record, is_main=is_main)
        except (ValueError, RecursionError):
            self.partly_read = True
            return
        # Only a pair the record itself holds is remembered: a lone match can sit in a nested object.
        if location is not None and isinstance(record.get("cwd"), str) and isinstance(record.get("gitBranch"), str):
            self.seen_locations.add(location)

    def _add(self, record: dict, *, is_main: bool) -> None:
        """Add record's facts. Every field is checked before any fact is kept."""
        cwd = _sanitize_for_terminal(_string_field(record, "cwd"))
        git_branch = _sanitize_for_terminal(_string_field(record, "gitBranch"))
        if is_main:
            record_type = _string_field(record, "type")
            title = None
            if record_type in _TITLE_FIELDS:
                title = _sanitize_title(_string_field(record, _TITLE_FIELDS[record_type]))
            remote_control_id = None
            if record_type == _REMOTE_CONTROL_TYPE:
                remote_control_id = _sanitize_for_terminal(_string_field(record, "bridgeSessionId"))
            self.last_worked_at = _max_optional_float(self.last_worked_at, _work_time(record, record_type))
            if title:
                self.titles[record_type] = title
            # Claude Code also writes an empty id, which names no conversation.
            if remote_control_id:
                self.remote_control_id = remote_control_id
        if cwd is not None:
            self.file_branches.setdefault(BranchLocation(cwd, git_branch))

    def facts(self, branches: list[BranchLocation]) -> ConversationFacts:
        return ConversationFacts(
            name=next((self.titles[kind] for kind in _TITLE_FIELDS if kind in self.titles), None),
            remote_control_id=self.remote_control_id,
            branches=None if self.partly_read else branches,
            last_worked_at=self.last_worked_at,
        )


def _oldest_first(transcript: Path) -> tuple[bool, float]:
    """Sort key on modification time. A file whose time cannot be read sorts before every other."""
    mtime = _safe_mtime(transcript)
    return (False, 0.0) if mtime is None else (True, mtime)


def read_conversation_facts(
    main_transcripts: Iterable[Path], subagent_transcripts: Iterable[Path], *, first_branches_from: Path | None = None,
) -> ConversationFacts:
    """One pass over each transcript of a session. A subagent transcript contributes branches only.

    Main transcripts are read oldest first, so the newest one holding a single-valued fact supplies it. Branches are
    listed from first_branches_from, then from the other main transcripts, then from the subagent transcripts.

    No transcript raises. A damaged line that could add a fact, a read that stops early and a vanished file each leave
    branches None.
    """
    collector = _FactCollector()
    main_branches = {
        transcript: collector.read(transcript, is_main=True)
        for transcript in sorted(main_transcripts, key=_oldest_first)
    }
    subagent_branches = [collector.read(transcript, is_main=False) for transcript in subagent_transcripts]
    leading_branches = main_branches.pop(first_branches_from, [])
    branches = dict.fromkeys(chain(leading_branches, *main_branches.values(), *subagent_branches))
    return collector.facts(list(branches))
