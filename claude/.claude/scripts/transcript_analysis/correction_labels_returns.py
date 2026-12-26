"""What the correction-labels command reads from the labeler subagents' own transcripts: which transcript answers
which batch, the return and the stop calls each one holds, and the labels a return validly gives.

`find_labeler_returns` scans the active config directory's subagent transcripts. `labels_of_return` and `parse_label`
validate a return's label lines.

Failure policy of the scan:
- A `.meta.json` of any agent type, or an `Explore` transcript, that cannot be read is counted in
  `LabelerScan.unreadable_file_count` and matches no batch. So is an `Explore` transcript with an unparseable line
  before its prompt, or a prompt record whose text blocks do not carry strings. Unrelated historical files on the
  account may be damaged, so such a file never stops the action.
- A meta that parses to something other than a labeler's, and a transcript with no prompt, count for nothing.
- A directory that exists but cannot be listed raises `LabelerListingError`, which stops the action. A directory that is
  absent, or not a directory, is an empty listing.
- A parse failure past the prompt of a transcript that matched a batch raises, since a skipped line could hide a barred
  call. So does a matched transcript with no usable timestamp, since the latest return is decided by timestamp.

Reaches every `transcript_analysis` module by attribute access, not by name; see `scope.py`'s top-of-file comment.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from _config_dir import config_dir
from transcript_analysis import (
    corpus,
    correction_candidates,
    input_checks,
    pricing,
    render,
    reviewer_yield,
)

# The agent type and tool name are the harness's own. The labeler may Read a file whose path ends in the rules parts.
LABELER_AGENT_TYPE = "Explore"
_READ_TOOL_NAME = "Read"
_CALL_BLOCK_TYPE = "tool_use"
_RULES_FILE_PARTS = ("correction-labels", "SKILL.md")
# Reading a file fails with these. ValueError covers a decode or JSON error, and RecursionError a deeply nested line.
_UNREADABLE_FILE_ERRORS = (OSError, ValueError, RecursionError)

ACTS = ("correction", "redirect", "delegate", "question", "new_information", "decision", "other")
ACT_CANNOT_JUDGE = "cannot_judge"
PROBLEM_OPTIONS_DID_NOT_FIT = "options_did_not_fit"
PROBLEMS = (
    "unclear", "too_much", "omitted", "no_rationale", "already_decided", "wrong", PROBLEM_OPTIONS_DID_NOT_FIT, "other",
)
MAX_QUOTE_CHARS = 300
# The model family of a return none of whose records carries a readable model.
UNKNOWN_FAMILY = "unknown"


class LabelerListingError(Exception):
    """A directory of the active config directory's subagent transcripts exists but could not be listed."""


@dataclass(frozen=True)
class Label:
    """A label line that passed validation. `quote` is whitespace-collapsed, and empty when `problems` is."""

    line: int
    unit: int
    act: str
    problems: tuple[str, ...]
    quote: str


@dataclass(frozen=True)
class StopCall:
    """A call that stops the run: its tool, its path or pattern and, for a Read, its errored result's first line."""

    tool: str
    target: str
    error_line: str | None


@dataclass(frozen=True)
class LabelerReturn:
    """What one matched labeler transcript holds. A stop call is None when the transcript holds none of its kind."""

    text: str
    first_timestamp: float
    transcript_path: Path
    barred_call: StopCall | None
    read_error: StopCall | None
    # `render._fam` labels of the assistant records' models, or `UNKNOWN_FAMILY` alone.
    model_families: frozenset[str]

    @property
    def order(self) -> tuple[float, str]:
        return self.first_timestamp, str(self.transcript_path)


@dataclass(frozen=True)
class LabelerScan:
    """The matched returns by dispatch sentence, and how many subagent files were left unread: a `.meta.json` of any
    agent type, or an `Explore` transcript."""

    returns_by_sentence: Mapping[str, Sequence[LabelerReturn]]
    unreadable_file_count: int


def collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


def _input_text(block: dict, key: str) -> str:
    tool_input = block.get("input")
    value = tool_input.get(key) if isinstance(tool_input, dict) else None
    return value if isinstance(value, str) else ""


def _call_target(block: dict) -> str:
    return next((text for key in ("file_path", "path", "pattern") if (text := _input_text(block, key))), "")


def _is_call_block(block: dict) -> bool:
    """A block of type `tool_use`, or of another type ending in it, such as `server_tool_use`."""
    block_type = block.get("type")
    return isinstance(block_type, str) and block_type.endswith(_CALL_BLOCK_TYPE)


def _is_read_call(block: dict) -> bool:
    return block.get("type") == _CALL_BLOCK_TYPE and block.get("name") == _READ_TOOL_NAME and isinstance(block.get("id"), str)


def _is_allowed_call(block: dict, batch_file_path: str) -> bool:
    """The return call, or a Read of the batch's file (compared as the literal string the sentence carries) or the rules.

    A call block of any type but `tool_use` is the harness's own server-side or MCP call, never one of these.
    """
    if block.get("type") != _CALL_BLOCK_TYPE:
        return False
    if block.get("name") == reviewer_yield._SUBAGENT_HANDBACK_TOOL_NAME:
        return True
    read_path = _input_text(block, "file_path")
    return block.get("name") == _READ_TOOL_NAME and (
        read_path == batch_file_path or Path(read_path).parts[-len(_RULES_FILE_PARTS) :] == _RULES_FILE_PARTS
    )


def _errored_read_result(blocks: Sequence[dict], read_targets: Mapping[str, str]) -> StopCall | None:
    """The first errored result among a user record's blocks that answers a Read call, given each Read call's target by id."""
    for block in (block for block in blocks if block.get("type") == "tool_result" and block.get("is_error")):
        tool_use_id = block.get("tool_use_id")
        if isinstance(tool_use_id, str) and tool_use_id in read_targets:
            error_text = render._content_text(block.get("content"))
            return StopCall(_READ_TOOL_NAME, read_targets[tool_use_id], error_text.split("\n", 1)[0])
    return None


def _read_prompt(transcript_path: Path) -> str:
    """The text of a transcript's first `user` record that `isMeta` does not mark true, read line by line up to it.

    Empty when the transcript holds no prompt. Raises one of `_UNREADABLE_FILE_ERRORS` when the transcript cannot be
    opened, a line before the prompt does not parse or the prompt's text blocks do not carry strings.
    """
    with open(transcript_path, "rb") as transcript:
        for raw_line in transcript:
            record = json.loads(raw_line.decode("utf-8"))
            if isinstance(record, dict) and record.get("type") == "user" and record.get("isMeta") is not True:
                message = record.get("message")
                try:
                    return render._content_text(message.get("content") if isinstance(message, dict) else None)
                except TypeError as malformed_text_block:
                    raise ValueError("a text block of the prompt record carries no string") from malformed_text_block
    return ""


def _sentence_of_prompt(prompt: str, sentences: Collection[str]) -> str | None:
    """The dispatch sentence that is exactly one line of the prompt, split on line feeds only, when it is the only one."""
    matched = [line for line in prompt.split("\n") if line in sentences]
    return matched[0] if len(matched) == 1 else None


def _readable_family(message: object) -> str | None:
    """The family of an assistant record's model, or None when the record carries no usable model.

    The scan also serves `report` and `sample`, so a model value that `render._fam` cannot take must not raise.
    """
    model = message.get("model") if isinstance(message, dict) else None
    if not isinstance(model, str) or model in ("", pricing._SYNTHETIC_MODEL_ID):
        return None
    return render._fam(model)


def _scan_labeler_transcript(transcript_path: Path, batch_file_path: str) -> LabelerReturn:
    """A matched transcript's return, first barred call, first errored Read and model families.

    Raises on a read or parse failure, and when no record of the transcript carries a usable timestamp.
    """
    with open(transcript_path, "rb") as transcript:
        records = [json.loads(raw_line.decode("utf-8")) for raw_line in transcript]
    return_text = ""
    first_timestamp: float | None = None
    barred_call: StopCall | None = None
    read_error: StopCall | None = None
    read_targets: dict[str, str] = {}
    model_families: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        timestamp = record.get("timestamp")
        if first_timestamp is None and isinstance(timestamp, str):
            first_timestamp = corpus._parse_ts(timestamp)
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
        if record.get("type") == "user" and read_error is None:
            read_error = _errored_read_result(blocks, read_targets)
        elif record.get("type") == "assistant":
            if (family := _readable_family(message)) is not None:
                model_families.add(family)
            text = reviewer_yield._handback_message(content) or render._content_text(content)
            if text.strip():
                return_text = text
            for call in (block for block in blocks if _is_call_block(block)):
                if _is_read_call(call):
                    read_targets[call["id"]] = _call_target(call)
                if barred_call is None and not _is_allowed_call(call, batch_file_path):
                    barred_call = StopCall(str(call.get("name")), _call_target(call), None)
    if first_timestamp is None:
        raise ValueError("no record of the transcript carries a usable timestamp")
    return LabelerReturn(
        text=return_text,
        first_timestamp=first_timestamp,
        transcript_path=transcript_path,
        barred_call=barred_call,
        read_error=read_error,
        model_families=frozenset(model_families or {UNKNOWN_FAMILY}),
    )


def _is_labeler_meta(meta_path: Path) -> bool:
    """Whether the `.meta.json` names the labeler agent type. Raises one of `_UNREADABLE_FILE_ERRORS` when unreadable."""
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return isinstance(meta, dict) and meta.get("agentType") == LABELER_AGENT_TYPE


def _list_directory(directory: Path) -> list[Path]:
    """The entries of `directory`, none when it is absent or not a directory.

    Raises `LabelerListingError` when it exists but cannot be listed. `Path.glob` skips such a directory without an
    error, so the walk lists each level itself.
    """
    try:
        with os.scandir(directory) as entries:
            return [Path(entry.path) for entry in entries]
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as listing_error:
        raise LabelerListingError from listing_error


def _list_meta_paths() -> list[Path]:
    suffix = ".meta.json"
    meta_paths = []
    for project_dir in _list_directory(config_dir() / "projects"):
        for session_dir in _list_directory(project_dir):
            subagent_entries = _list_directory(session_dir / corpus.SUBAGENT_SUBDIR)
            meta_paths.extend(entry for entry in subagent_entries if entry.name.endswith(suffix))
    return sorted(meta_paths)


def find_labeler_returns(batch_file_paths_by_sentence: Mapping[str, str]) -> LabelerScan:
    """Every labeler return on the active account that answers a dispatch sentence of the mapping.

    The mapping gives each sentence's batch file path, as the sentence carries it. This scans `.meta.json` files itself
    because `corpus._index_subagent_dispatches` keys on `toolUseId` and aborts on a file whose top level is not an
    object. A transcript is read past its prompt only when it matches, and such a read cannot skip a line, since a
    skipped line could hide the barred call.

    The caller must have resolved the scan root first, since `config_dir()` raises `ValueError` and this function does
    not catch it.
    """
    returns_by_sentence: dict[str, list[LabelerReturn]] = {}
    unreadable_file_count = 0
    for meta_path in _list_meta_paths():
        transcript_path = meta_path.with_name(f"{meta_path.name.removesuffix('.meta.json')}.jsonl")
        try:
            if not _is_labeler_meta(meta_path):
                continue
            sentence = _sentence_of_prompt(_read_prompt(transcript_path), batch_file_paths_by_sentence)
        except _UNREADABLE_FILE_ERRORS:
            unreadable_file_count += 1
            continue
        if sentence is not None:
            labeler_return = _scan_labeler_transcript(transcript_path, batch_file_paths_by_sentence[sentence])
            returns_by_sentence.setdefault(sentence, []).append(labeler_return)
    return LabelerScan(returns_by_sentence, unreadable_file_count)


def _return_lines(return_text: str) -> list[str]:
    return [line.strip() for line in return_text.split("\n") if line.strip()]


def _parse_json_object(text: str) -> dict | None:
    try:
        parsed = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _named_pair(parsed: dict) -> tuple[int, int] | None:
    line, unit = parsed.get("line"), parsed.get("unit")
    return (line, unit) if input_checks.is_integer(line) and input_checks.is_integer(unit) else None


def _has_valid_problems(problems: object, *, act: str, kind: str) -> bool:
    if not isinstance(problems, list) or not all(isinstance(name, str) and name in PROBLEMS for name in problems):
        return False
    if len(set(problems)) != len(problems):
        return False
    if problems and act == ACT_CANNOT_JUDGE:
        return False
    return kind == correction_candidates.KIND_QUESTION or PROBLEM_OPTIONS_DID_NOT_FIT not in problems


def parse_label(parsed: object, unit_kinds: Mapping[tuple[int, int], str]) -> Label | None:
    """The label a line gives its unit, or None when the line breaks a rule or names a pair outside `unit_kinds`.

    `unit_kinds` maps each (line, unit) pair the batch holds to its line's kind.
    """
    if not isinstance(parsed, dict):
        return None
    pair = _named_pair(parsed)
    kind = unit_kinds.get(pair) if pair else None
    act, problems, quote = parsed.get("act"), parsed.get("problems"), parsed.get("quote")
    if kind is None or not isinstance(act, str) or (act != ACT_CANNOT_JUDGE and act not in ACTS):
        return None
    if not _has_valid_problems(problems, act=act, kind=kind):
        return None
    if problems:
        collapsed_quote = collapse_whitespace(quote) if isinstance(quote, str) else ""
        if not 1 <= len(collapsed_quote) <= MAX_QUOTE_CHARS:
            return None
    elif quote is not None and quote != "":
        return None
    else:
        collapsed_quote = ""
    return Label(pair[0], pair[1], act, tuple(problems), collapsed_quote)


def labels_of_return(return_text: str, unit_kinds: Mapping[tuple[int, int], str]) -> dict[tuple[int, int], Label]:
    """The valid labels of a return by unit. Each line is parsed alone, and two lines naming one unit label neither."""
    parsed_lines = [parsed for parsed in map(_parse_json_object, _return_lines(return_text)) if parsed is not None]
    pair_counts = Counter(pair for parsed in parsed_lines if (pair := _named_pair(parsed)) is not None)
    labels: dict[tuple[int, int], Label] = {}
    for parsed in parsed_lines:
        label = parse_label(parsed, unit_kinds)
        if label is not None and pair_counts[(label.line, label.unit)] == 1:
            labels[(label.line, label.unit)] = label
    return labels
