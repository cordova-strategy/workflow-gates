"""The correction-labels command: cmd_correction_labels, which checks the correction-candidates files it is given,
splits their lines into batches for read-only `Explore` labeler subagents and runs one of three actions over them,
and its subparser registration.

- `plan` prints the batches that still need a dispatch.
- `report` prints batch statuses, act counts and pages of leads.
- `sample` prints a small blind sample of judged units, or scores the engineer's acts against it.

Each action finds the labelers' returns by scanning the active config directory's subagent transcripts, so the
session never copies a return. A return belongs to the batch whose dispatch sentence is exactly one line of the
transcript's prompt.

The candidate-file format is docs/transcript-analysis.md's correction-candidates section.

Reaches every `transcript_analysis` module by attribute access, not by name; see `scope.py`'s top-of-file comment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from _config_dir import config_dir
from transcript_analysis import corpus, correction_candidates, ledger_common, period_cost, render, reviewer_yield

_COMMAND = "correction-labels"
_NOTICE = "DO NOT PUBLISH — this output holds raw message text, which may include credentials."
# The agent type and tool name are the harness's own. The labeler may Read a file whose path ends in the rules parts.
_LABELER_AGENT_TYPE = "Explore"
_READ_TOOL_NAME = "Read"
_RULES_FILE_PARTS = ("correction-labels", "SKILL.md")
# The hook arms from this entry in the active config directory, else in `$HOME/.claude`.
_READ_GUARD_ENTRY_NAME = "data-file-read-guard.md"

MAX_BATCH_LINES = 20
MAX_BATCH_CHARS = 24_000
_CONTENT_KEY_CHARS = 16
# The Bash tool returns only the first 2,000 bytes of an output over 30,000 bytes, so each action stays under that.
# Read at call time, so a test can patch it.
_OUTPUT_BUDGET_BYTES = 25_000
_LEADS_PER_PAGE = 10
_SAMPLE_UNITS = 20
_STOP_FIELD_CHARS = 200

STATUS_MISSING = "missing"
STATUS_COMPLETE = "complete"
STATUS_INCOMPLETE = "incomplete"
STATUS_READ_FAILED = "read_failed"
STATUS_BARRED_CALL = "barred_call"
STATUSES = (STATUS_MISSING, STATUS_COMPLETE, STATUS_INCOMPLETE, STATUS_READ_FAILED, STATUS_BARRED_CALL)
# Final statuses: each ends the run with exit 4.
_STOP_STATUSES = (STATUS_BARRED_CALL, STATUS_READ_FAILED)

ACTS = ("correction", "redirect", "delegate", "question", "new_information", "decision", "other")
ACT_CANNOT_JUDGE = "cannot_judge"
PROBLEM_OPTIONS_DID_NOT_FIT = "options_did_not_fit"
PROBLEMS = (
    "unclear", "too_much", "omitted", "no_rationale", "already_decided", "wrong", PROBLEM_OPTIONS_DID_NOT_FIT, "other",
)
MAX_QUOTE_CHARS = 300

_EXIT_REFUSED = 2
_EXIT_UNFINISHED = 3
_EXIT_STOPPED = 4


@dataclass(frozen=True)
class _CandidateLine:
    """One candidate line, numbered as in its file, where line 1 is the scope record."""

    number: int
    text: str
    record: dict

    @property
    def kind(self) -> str:
        return self.record["kind"]

    @property
    def units(self) -> int:
        """A prompt is one unit and a question line is one unit per entry in its `questions`."""
        if self.kind == correction_candidates.KIND_PROMPT:
            return 1
        return len(self.record["questions"])


@dataclass(frozen=True)
class _CandidateFile:
    """A checked file: the path as the engineer typed it, the content key and every line after the scope record."""

    literal_path: str
    content_key: str
    lines: tuple[_CandidateLine, ...]


@dataclass(frozen=True)
class _Batch:
    file: _CandidateFile
    first_line: int
    last_line: int
    units: int

    @property
    def dispatch_sentence(self) -> str:
        return (
            f"Label lines {self.first_line}-{self.last_line} of {self.file.literal_path}."
            f" They hold {self.units} units. Key {self.file.content_key}."
        )

    @property
    def lines(self) -> tuple[_CandidateLine, ...]:
        """Every kept line of the batch, since a dropped or over-long line ends a run and so never lies inside one."""
        return self.file.lines[self.first_line - 2 : self.last_line - 1]


@dataclass(frozen=True)
class _BatchPlan:
    batches: tuple[_Batch, ...]
    overlong_lines: int
    duplicate_lines: int


@dataclass(frozen=True)
class _Unit:
    """One thing to label: a prompt, or one entry of a question line."""

    file: _CandidateFile
    line: int
    index: int
    kind: str
    typed_parts: tuple[str, ...]
    reply_text: str
    question_text: str | None


@dataclass(frozen=True)
class _Label:
    """A label line that passed validation. `quote` is whitespace-collapsed, and empty when `problems` is."""

    line: int
    unit: int
    act: str
    problems: tuple[str, ...]
    quote: str


@dataclass(frozen=True)
class _StopCall:
    """A call that stops the run: its tool, its path or pattern and, for a Read, its errored result's first line."""

    tool: str
    target: str
    error_line: str | None


@dataclass(frozen=True)
class _LabelerReturn:
    """What one matched labeler transcript holds. A stop call is None when the transcript holds none of its kind."""

    text: str
    first_timestamp: float
    transcript_path: Path
    barred_call: _StopCall | None
    read_error: _StopCall | None

    @property
    def order(self) -> tuple[float, str]:
        return self.first_timestamp, str(self.transcript_path)

    def stop_call(self, status: str) -> _StopCall | None:
        return self.barred_call if status == STATUS_BARRED_CALL else self.read_error


@dataclass(frozen=True)
class _BatchOutcome:
    """A batch's status. `labels` holds the latest return's valid labels, and is empty unless the status is
    complete or incomplete. `stopped_by` is the earliest return that holds the stop call of a final status."""

    batch: _Batch
    status: str
    return_count: int
    units: Mapping[tuple[int, int], _Unit]
    labels: Mapping[tuple[int, int], _Label]
    stopped_by: _LabelerReturn | None


@dataclass(frozen=True)
class _LabelledUnit:
    unit: _Unit
    label: _Label


def _refuse(message: str) -> NoReturn:
    print(f"{_COMMAND}: {message}", file=sys.stderr)
    sys.exit(_EXIT_REFUSED)


def _refuse_file(literal_path: str, reason: str) -> NoReturn:
    """Exit 2 naming only the path the engineer typed and a fixed reason, never any file content."""
    _refuse(f"{literal_path!r} {reason}")


def _refuse_unusable_paths(literal_paths: Sequence[str]) -> None:
    for literal_path in literal_paths:
        if not os.path.isabs(literal_path):
            _refuse_file(literal_path, "is not an absolute path")
        if not Path(literal_path).is_file():
            _refuse_file(literal_path, "is not a regular file")
    resolved_paths: set[Path] = set()
    for literal_path in literal_paths:
        resolved = Path(literal_path).resolve()
        if resolved in resolved_paths:
            _refuse_file(literal_path, "names a file given more than once")
        resolved_paths.add(resolved)
    for literal_path in literal_paths:
        if ledger_common._ledger_path_is_git_tracked(Path(literal_path), _COMMAND):
            _refuse_file(literal_path, "lies in a git work tree, or git could not rule that out")


def _is_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value: object) -> bool:
    return isinstance(value, str)


def _is_text_or_null(value: object) -> bool:
    return value is None or isinstance(value, str)


def _is_boolean_or_null(value: object) -> bool:
    return value is None or isinstance(value, bool)


_QUESTION_ENTRY_FIELDS: tuple[tuple[str, Callable[[object], bool]], ...] = (
    ("question", _is_text),
    ("answer", _is_text_or_null),
    ("answer_is_free_text", _is_boolean_or_null),
    ("notes", _is_text_or_null),
)


def _scope_fields_defect(record: dict) -> str | None:
    checks = record.get("checks")
    failed_relations = checks.get("failed_relations") if isinstance(checks, dict) else None
    if not isinstance(failed_relations, list) or not all(isinstance(name, str) for name in failed_relations):
        return "has a checks.failed_relations that is not a list of strings"
    return None


def _prompt_fields_defect(record: dict) -> str | None:
    return None if _is_text(record.get("text")) else "has a text that is not a string"


def _question_fields_defect(record: dict) -> str | None:
    entries = record.get("questions")
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return "has a questions field that is not a list of objects"
    for position, entry in enumerate(entries):
        for field_name, has_documented_type in _QUESTION_ENTRY_FIELDS:
            if not has_documented_type(entry.get(field_name)):
                return f"has a questions[{position}].{field_name} of the wrong type"
    return None


def _record_defect(record: dict, *, is_first_line: bool) -> str | None:
    """A fixed reason this line breaks the candidate-file schema, or None.

    Line 1 must be the scope record and every later line a prompt or question. Each line must carry the known
    schema version, and each field this command reads must have its documented type.
    """
    if is_first_line and record.get("kind") != correction_candidates.KIND_SCOPE:
        return "is not a scope record"
    schema_version = record.get("schema_version")
    if not _is_integer(schema_version) or schema_version != correction_candidates.SCHEMA_VERSION:
        return "has an unknown schema_version"
    if is_first_line:
        return _scope_fields_defect(record)
    kind = record.get("kind")
    if kind == correction_candidates.KIND_PROMPT:
        return _prompt_fields_defect(record)
    if kind == correction_candidates.KIND_QUESTION:
        return _question_fields_defect(record)
    return "has an unknown kind"


def _parse_object_line(literal_path: str, number: int, text: str) -> dict:
    try:
        parsed = json.loads(text)
    except (ValueError, RecursionError):
        parsed = None
    if not isinstance(parsed, dict):
        _refuse_file(literal_path, f"line {number} is not a JSON object")
    return parsed


def _read_candidate_file(literal_path: str, *, include_held: bool) -> _CandidateFile:
    """The file's content key and lines, exiting 2 on the first check it fails."""
    try:
        data = Path(literal_path).read_bytes()
    except OSError:
        _refuse_file(literal_path, "cannot be read")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        _refuse_file(literal_path, "holds a non-ASCII byte")
    line_texts = text.split("\n")
    if line_texts[-1] == "":
        line_texts.pop()
    if not line_texts:
        _refuse_file(literal_path, "line 1 is not a scope record")
    records = [_parse_object_line(literal_path, number, line) for number, line in enumerate(line_texts, start=1)]
    for number, record in enumerate(records, start=1):
        defect = _record_defect(record, is_first_line=number == 1)
        if defect is not None:
            _refuse_file(literal_path, f"line {number} {defect}")
    if records[0]["checks"]["failed_relations"] and not include_held:
        _refuse_file(literal_path, "is held back: its scope record lists failed relations, which --include-held accepts")
    return _CandidateFile(
        literal_path=literal_path,
        content_key=hashlib.sha256(data).hexdigest()[:_CONTENT_KEY_CHARS],
        lines=tuple(
            _CandidateLine(number=number, text=line_texts[number - 1], record=record)
            for number, record in enumerate(records[1:], start=2)
        ),
    )


def _refuse_armed_read_guard() -> None:
    """Exit 2 when the data-file read guard is armed, since it would deny the labeler's Read of a `.jsonl` file.

    An entry of any kind counts, which errs toward refusing where the hook would skip an unreadable one.
    """
    try:
        active_config_dir = config_dir()
    except ValueError:
        _refuse("cannot resolve the active config directory: check CLAUDE_CONFIG_DIR and HOME")
    guard_locations = [active_config_dir / _READ_GUARD_ENTRY_NAME]
    home = os.environ.get("HOME")
    if home:
        guard_locations.append(Path(home) / ".claude" / _READ_GUARD_ENTRY_NAME)
    for guard_location in guard_locations:
        if os.path.lexists(guard_location):
            _refuse(f"the data-file read guard is armed by {guard_location}, which denies the labeler's Read")


def _load_candidate_files(literal_paths: Sequence[str], *, include_held: bool) -> list[_CandidateFile]:
    _refuse_unusable_paths(literal_paths)
    _refuse_armed_read_guard()
    return [_read_candidate_file(literal_path, include_held=include_held) for literal_path in literal_paths]


def _run_is_full(run: Sequence[_CandidateLine], next_line: _CandidateLine) -> bool:
    if not run:
        return False
    return len(run) >= MAX_BATCH_LINES or sum(len(line.text) for line in run) + len(next_line.text) > MAX_BATCH_CHARS


def _capped_runs(segment: Sequence[_CandidateLine]) -> list[list[_CandidateLine]]:
    """Split contiguous kept lines into runs within the line and character caps.

    File order is what links a reply to the question it answers, so a run never ends on a question whose next line
    is a prompt unless that question opens the run.
    """
    runs: list[list[_CandidateLine]] = []
    run: list[_CandidateLine] = []
    for line in segment:
        if _run_is_full(run, line):
            carried: list[_CandidateLine] = []
            splits_question_from_prompt = (
                len(run) > 1
                and run[-1].kind == correction_candidates.KIND_QUESTION
                and line.kind == correction_candidates.KIND_PROMPT
            )
            if splits_question_from_prompt:
                carried.append(run.pop())
            runs.append(run)
            run = carried
            if _run_is_full(run, line):
                runs.append(run)
                run = []
        run.append(line)
    if run:
        runs.append(run)
    return runs


def _batches_of_segment(candidate_file: _CandidateFile, segment: Sequence[_CandidateLine]) -> list[_Batch]:
    return [
        _Batch(candidate_file, run[0].number, run[-1].number, sum(line.units for line in run))
        for run in _capped_runs(segment)
    ]


def _plan_batches(files: Sequence[_CandidateFile]) -> _BatchPlan:
    """Batches over every file in path order.

    A line equal to a line of an earlier file is a duplicate, and a line over MAX_BATCH_CHARS is over-long.
    Neither joins a batch, and each ends the run in progress.
    """
    batches: list[_Batch] = []
    overlong_lines = 0
    duplicate_lines = 0
    earlier_texts: set[str] = set()
    for candidate_file in sorted(files, key=lambda each: each.literal_path):
        segment: list[_CandidateLine] = []
        for line in candidate_file.lines:
            if line.text in earlier_texts:
                duplicate_lines += 1
            elif len(line.text) > MAX_BATCH_CHARS:
                overlong_lines += 1
            else:
                segment.append(line)
                continue
            batches.extend(_batches_of_segment(candidate_file, segment))
            segment = []
        batches.extend(_batches_of_segment(candidate_file, segment))
        earlier_texts.update(line.text for line in candidate_file.lines)
    return _BatchPlan(tuple(batches), overlong_lines, duplicate_lines)


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _display_text(text: str) -> str:
    """Decoded text safe to print: flattened by the shared neutralizer, with any lone surrogate replaced."""
    return period_cost._flatten_untrusted_text(text).encode("utf-8", errors="replace").decode("utf-8")


def _quoted(text: str) -> str:
    return json.dumps(_display_text(text), ensure_ascii=False)


def _units_of_line(candidate_file: _CandidateFile, line: _CandidateLine) -> list[_Unit]:
    if line.kind == correction_candidates.KIND_PROMPT:
        text = line.record["text"]
        return [_Unit(candidate_file, line.number, 0, line.kind, (text,), text, None)]
    units = []
    for index, entry in enumerate(line.record["questions"]):
        answer, notes = entry.get("answer"), entry.get("notes")
        typed_answer = answer if entry.get("answer_is_free_text") is True else None
        reply_parts = [answer] if isinstance(answer, str) else []
        if isinstance(notes, str):
            reply_parts.append(f"(notes: {notes})")
        units.append(_Unit(
            file=candidate_file,
            line=line.number,
            index=index,
            kind=line.kind,
            typed_parts=tuple(part for part in (typed_answer, notes) if isinstance(part, str)),
            reply_text=" ".join(reply_parts),
            question_text=entry["question"],
        ))
    return units


def _batch_units(batch: _Batch) -> dict[tuple[int, int], _Unit]:
    return {(unit.line, unit.index): unit for line in batch.lines for unit in _units_of_line(batch.file, line)}


def _input_text(block: dict, key: str) -> str:
    tool_input = block.get("input")
    value = tool_input.get(key) if isinstance(tool_input, dict) else None
    return value if isinstance(value, str) else ""


def _call_target(block: dict) -> str:
    return next((text for key in ("file_path", "path", "pattern") if (text := _input_text(block, key))), "")


def _is_allowed_call(block: dict, batch_file_path: str) -> bool:
    """The return call, or a Read of the batch's file (compared as the literal string the sentence carries) or the rules."""
    if block.get("name") == reviewer_yield._SUBAGENT_HANDBACK_TOOL_NAME:
        return True
    read_path = _input_text(block, "file_path")
    return block.get("name") == _READ_TOOL_NAME and (
        read_path == batch_file_path or Path(read_path).parts[-2:] == _RULES_FILE_PARTS
    )


def _errored_read_result(blocks: Sequence[dict], read_targets: Mapping[str, str]) -> _StopCall | None:
    """The first errored result among a user record's blocks that answers a Read call, given each Read call's target by id."""
    for block in (block for block in blocks if block.get("type") == "tool_result" and block.get("is_error")):
        tool_use_id = block.get("tool_use_id")
        if isinstance(tool_use_id, str) and tool_use_id in read_targets:
            error_text = render._content_text(block.get("content"))
            return _StopCall(_READ_TOOL_NAME, read_targets[tool_use_id], error_text.split("\n", 1)[0])
    return None


def _read_prompt(transcript_path: Path) -> str:
    """The text of a transcript's first `user` record that `isMeta` does not mark true, read line by line up to it.

    Empty when the transcript is missing, unreadable, holds no prompt or has a line before it that does not parse.
    """
    try:
        with open(transcript_path, "rb") as transcript:
            for raw_line in transcript:
                record = json.loads(raw_line.decode("utf-8"))
                if isinstance(record, dict) and record.get("type") == "user" and record.get("isMeta") is not True:
                    message = record.get("message")
                    return render._content_text(message.get("content") if isinstance(message, dict) else None)
    except (OSError, ValueError, RecursionError):
        pass
    return ""


def _batch_of_prompt(prompt: str, batches_by_sentence: Mapping[str, _Batch]) -> _Batch | None:
    """The batch whose dispatch sentence is exactly one line of the prompt, split on line feeds only."""
    sentences = [line for line in prompt.split("\n") if line in batches_by_sentence]
    return batches_by_sentence[sentences[0]] if len(sentences) == 1 else None


def _scan_labeler_transcript(transcript_path: Path, batch_file_path: str) -> _LabelerReturn:
    """A matched transcript's return, first barred call and first errored Read. A read or parse failure raises."""
    with open(transcript_path, "rb") as transcript:
        records = [json.loads(raw_line.decode("utf-8")) for raw_line in transcript]
    return_text = ""
    first_timestamp: float | None = None
    barred_call: _StopCall | None = None
    read_error: _StopCall | None = None
    read_targets: dict[str, str] = {}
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
            text = reviewer_yield._handback_message(content) or render._content_text(content)
            if text.strip():
                return_text = text
            for call in (block for block in blocks if block.get("type") == "tool_use"):
                if call.get("name") == _READ_TOOL_NAME and isinstance(call.get("id"), str):
                    read_targets[call["id"]] = _call_target(call)
                if barred_call is None and not _is_allowed_call(call, batch_file_path):
                    barred_call = _StopCall(str(call.get("name")), _call_target(call), None)
    return _LabelerReturn(
        text=return_text,
        first_timestamp=-math.inf if first_timestamp is None else first_timestamp,
        transcript_path=transcript_path,
        barred_call=barred_call,
        read_error=read_error,
    )


def _is_labeler_meta(meta_path: Path) -> bool:
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(meta, dict) and meta.get("agentType") == _LABELER_AGENT_TYPE


def _find_labeler_returns(batches: Sequence[_Batch]) -> dict[str, list[_LabelerReturn]]:
    """Every labeler return on the active account that answers one of `batches`, by the batch's dispatch sentence.

    This scans `.meta.json` files itself because `corpus._index_subagent_dispatches` keys on `toolUseId` and
    aborts on a file whose top level is not an object. A transcript is read past its prompt only when it matches,
    and such a read cannot skip a line, since a skipped line could hide the barred call.
    """
    try:
        meta_paths = sorted((config_dir() / "projects").glob(f"*/*/{corpus.SUBAGENT_SUBDIR}/*.meta.json"))
    except OSError:
        return {}
    batches_by_sentence = {batch.dispatch_sentence: batch for batch in batches}
    returns_by_sentence: dict[str, list[_LabelerReturn]] = {}
    for meta_path in meta_paths:
        if not _is_labeler_meta(meta_path):
            continue
        transcript_path = meta_path.with_name(f"{meta_path.name.removesuffix('.meta.json')}.jsonl")
        batch = _batch_of_prompt(_read_prompt(transcript_path), batches_by_sentence)
        if batch is not None:
            labeler_return = _scan_labeler_transcript(transcript_path, batch.file.literal_path)
            returns_by_sentence.setdefault(batch.dispatch_sentence, []).append(labeler_return)
    return returns_by_sentence


_CODE_FENCE = re.compile(r"```[^\n`]*\n(.*)\n```", re.DOTALL)


def _return_lines(return_text: str) -> list[str]:
    """The non-blank lines of a return, with at most one code fence that wraps the whole return removed."""
    text = return_text.strip()
    fenced = _CODE_FENCE.fullmatch(text)
    if fenced:
        text = fenced.group(1)
    return [line.strip() for line in text.split("\n") if line.strip()]


def _parse_json_object(text: str) -> dict | None:
    try:
        parsed = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _named_pair(parsed: dict) -> tuple[int, int] | None:
    line, unit = parsed.get("line"), parsed.get("unit")
    return (line, unit) if _is_integer(line) and _is_integer(unit) else None


def _has_valid_problems(problems: object, *, act: str, kind: str) -> bool:
    if not isinstance(problems, list) or not all(isinstance(name, str) and name in PROBLEMS for name in problems):
        return False
    if len(set(problems)) != len(problems):
        return False
    if problems and act == ACT_CANNOT_JUDGE:
        return False
    return kind == correction_candidates.KIND_QUESTION or PROBLEM_OPTIONS_DID_NOT_FIT not in problems


def _parse_label(parsed: object, unit_kinds: Mapping[tuple[int, int], str]) -> _Label | None:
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
        collapsed_quote = _collapse(quote) if isinstance(quote, str) else ""
        if not 1 <= len(collapsed_quote) <= MAX_QUOTE_CHARS:
            return None
    elif quote is not None and quote != "":
        return None
    else:
        collapsed_quote = ""
    return _Label(pair[0], pair[1], act, tuple(problems), collapsed_quote)


def _labels_of_return(return_text: str, unit_kinds: Mapping[tuple[int, int], str]) -> dict[tuple[int, int], _Label]:
    """The valid labels of a return by unit. Two lines naming one unit label neither."""
    parsed_lines = [parsed for parsed in map(_parse_json_object, _return_lines(return_text)) if parsed is not None]
    pair_counts = Counter(pair for parsed in parsed_lines if (pair := _named_pair(parsed)) is not None)
    labels: dict[tuple[int, int], _Label] = {}
    for parsed in parsed_lines:
        label = _parse_label(parsed, unit_kinds)
        if label is not None and pair_counts[(label.line, label.unit)] == 1:
            labels[(label.line, label.unit)] = label
    return labels


def _outcome_of(batch: _Batch, returns: Sequence[_LabelerReturn]) -> _BatchOutcome:
    """A barred call outranks a Read error. A batch with either contributes no labels."""
    units = _batch_units(batch)
    for status in _STOP_STATUSES:
        stopped_returns = [each for each in returns if each.stop_call(status) is not None]
        if stopped_returns:
            return _BatchOutcome(batch, status, len(returns), units, {}, min(stopped_returns, key=lambda each: each.order))
    if not returns:
        return _BatchOutcome(batch, STATUS_MISSING, 0, units, {}, None)
    latest = max(returns, key=lambda each: each.order)
    labels = _labels_of_return(latest.text, {pair: unit.kind for pair, unit in units.items()})
    status = STATUS_COMPLETE if len(labels) == len(units) else STATUS_INCOMPLETE
    return _BatchOutcome(batch, status, len(returns), units, labels, None)


def _batch_outcomes(batches: Sequence[_Batch]) -> list[_BatchOutcome]:
    """The status of each batch, in batch order."""
    returns_by_sentence = _find_labeler_returns(batches)
    return [_outcome_of(batch, returns_by_sentence.get(batch.dispatch_sentence, [])) for batch in batches]


def _line_bytes(line: str) -> int:
    return len(f"{line}\n".encode())


def _count_fitting(lines: Sequence[str], used_bytes: int) -> int:
    """How many of `lines` can follow `used_bytes` of output within the output budget, and at least one when there are any."""
    count = 0
    for line in lines:
        used_bytes += _line_bytes(line)
        if count and used_bytes > _OUTPUT_BUDGET_BYTES:
            break
        count += 1
    return count


def _exit_status(statuses: Sequence[str]) -> int:
    """4 when any batch is barred_call or read_failed, 3 when any is missing or incomplete, else 0."""
    if any(status in _STOP_STATUSES for status in statuses):
        return _EXIT_STOPPED
    return 0 if all(status == STATUS_COMPLETE for status in statuses) else _EXIT_UNFINISHED


def _batches_text(status_counts: Counter[str], batch_plan: _BatchPlan) -> str:
    by_status = ", ".join(f"{status} {status_counts[status]}" for status in STATUSES)
    return f"batches: {len(batch_plan.batches)} ({by_status})"


def _line_counts_text(batch_plan: _BatchPlan) -> str:
    return f"over-long lines {batch_plan.overlong_lines}; duplicate lines {batch_plan.duplicate_lines}"


def _totals_line(
    status_counts: Counter[str], batch_plan: _BatchPlan, *, listed_count: int, dispatchable_count: int,
) -> str:
    return (
        f"{_batches_text(status_counts, batch_plan)}; listed {listed_count} of {dispatchable_count};"
        f" {_line_counts_text(batch_plan)}"
    )


def _stop_field(text: str) -> str:
    return _display_text(text)[:_STOP_FIELD_CHARS]


def _stop_lines(outcomes: Sequence[_BatchOutcome]) -> list[str]:
    """One line per file and final status: the batch count, the earliest transcript's stop call and its path.

    These are not dispatch lines. The transcript path is flattened but not cut, since a cut path cannot be opened.
    """
    stopped_by_group: dict[tuple[str, str], list[_BatchOutcome]] = {}
    for outcome in outcomes:
        if outcome.status in _STOP_STATUSES:
            stopped_by_group.setdefault((outcome.batch.file.literal_path, outcome.status), []).append(outcome)
    lines = []
    for (literal_path, status), group in stopped_by_group.items():
        earliest = min((outcome.stopped_by for outcome in group), key=lambda each: each.order)
        call = earliest.stop_call(status)
        call_text = f"{_stop_field(call.tool)} {_stop_field(call.target)}".strip()
        fields = [f"{status}: {literal_path}", f"batches {len(group)}", f"call: {call_text}"]
        if call.error_line is not None:
            fields.append(f"error: {_stop_field(call.error_line)}")
        fields.append(f"transcript: {_display_text(str(earliest.transcript_path))}")
        lines.append(" | ".join(fields))
    return lines


def _classify_batches(args: argparse.Namespace) -> tuple[_BatchPlan, list[_BatchOutcome]]:
    files = _load_candidate_files(args.files, include_held=args.include_held)
    batch_plan = _plan_batches(files)
    return batch_plan, _batch_outcomes(batch_plan.batches)


def _print_lines(lines: Sequence[str]) -> None:
    for line in lines:
        print(line)


def _is_dispatchable(outcome: _BatchOutcome) -> bool:
    """A missing batch, or an incomplete one on its first return, which gets one retry."""
    return outcome.status == STATUS_MISSING or (outcome.status == STATUS_INCOMPLETE and outcome.return_count == 1)


def _run_plan(args: argparse.Namespace) -> None:
    """Print the notice, any stop lines, a totals line and one JSON line per batch that needs a dispatch.

    Exits 0 when every batch is complete, 3 when some is missing or incomplete, and 4 when some is barred_call or
    read_failed, in which case no batch is listed.
    """
    batch_plan, outcomes = _classify_batches(args)
    statuses = [outcome.status for outcome in outcomes]
    exit_status = _exit_status(statuses)
    status_counts = Counter(statuses)
    stop_lines = _stop_lines(outcomes)
    dispatchable = [] if exit_status == _EXIT_STOPPED else [outcome for outcome in outcomes if _is_dispatchable(outcome)]
    batch_lines = [
        json.dumps({
            "file": outcome.batch.file.literal_path,
            "first_line": outcome.batch.first_line,
            "last_line": outcome.batch.last_line,
            "units": outcome.batch.units,
            "status": outcome.status,
            "dispatch": outcome.batch.dispatch_sentence,
        })
        for outcome in dispatchable
    ]
    # The widest totals line, with every dispatchable batch listed, is the one the batch lines must leave room for.
    widest_totals = _totals_line(
        status_counts, batch_plan, listed_count=len(batch_lines), dispatchable_count=len(batch_lines),
    )
    fixed_lines = [_NOTICE, *stop_lines, widest_totals]
    listed_count = _count_fitting(batch_lines, sum(_line_bytes(line) for line in fixed_lines))
    _print_lines([
        _NOTICE,
        *stop_lines,
        _totals_line(status_counts, batch_plan, listed_count=listed_count, dispatchable_count=len(batch_lines)),
        *batch_lines[:listed_count],
    ])
    if exit_status:
        sys.exit(exit_status)


def _labelled_units(outcomes: Sequence[_BatchOutcome]) -> list[_LabelledUnit]:
    """The labelled units in file, line and unit order. A barred_call or read_failed batch labels none."""
    return [
        _LabelledUnit(outcome.units[pair], outcome.labels[pair]) for outcome in outcomes for pair in sorted(outcome.labels)
    ]


def _quote_is_typed(labelled: _LabelledUnit) -> bool:
    return any(labelled.label.quote in _collapse(part) for part in labelled.unit.typed_parts)


def _lead_line(lead: _LabelledUnit) -> str:
    unit = lead.unit
    fields = [
        f"{unit.file.literal_path} line {unit.line} unit {unit.index}",
        f"problems: {', '.join(lead.label.problems)}",
        f"quote: {_quoted(lead.label.quote)}",
        f"reply: {_quoted(unit.reply_text)}",
    ]
    if unit.question_text is not None:
        fields.append(f"question: {_quoted(unit.question_text)}")
    return " | ".join(fields)


def _page_header(page: range, lead_total: int) -> str:
    if not page:
        return f"leads 0 of {lead_total}"
    return f"leads {page.start + 1}-{page.stop} of {lead_total}"


def _lead_pages(lead_lines: Sequence[str], fixed_bytes: int) -> list[range]:
    """Each page's range of leads, from page 1: up to 10 leads, cut where the output budget runs out.

    Every page repeats the same fixed lines, so the pages never depend on which one is asked for.
    """
    pages = []
    start = 0
    while start < len(lead_lines):
        count = _count_fitting(lead_lines[start : start + _LEADS_PER_PAGE], fixed_bytes)
        pages.append(range(start, start + count))
        start += count
    return pages or [range(0, 0)]


def _run_report(args: argparse.Namespace) -> None:
    """Print the notice, any stop lines, the counts and one page of leads."""
    if args.page < 1:
        _refuse("--page must be 1 or more")
    batch_plan, outcomes = _classify_batches(args)
    statuses = [outcome.status for outcome in outcomes]
    labelled_units = _labelled_units(outcomes)
    judged_units = [labelled for labelled in labelled_units if labelled.label.act != ACT_CANNOT_JUDGE]
    units_with_problems = [labelled for labelled in labelled_units if labelled.label.problems]
    leads = [labelled for labelled in units_with_problems if _quote_is_typed(labelled)]
    act_counts = Counter(labelled.label.act for labelled in judged_units)
    cannot_judge_count = len(labelled_units) - len(judged_units)
    unlabelled_count = sum(len(outcome.units) for outcome in outcomes) - len(labelled_units)
    fixed_lines = [
        _NOTICE,
        *_stop_lines(outcomes),
        f"{_batches_text(Counter(statuses), batch_plan)}; {_line_counts_text(batch_plan)}",
        f"units: labelled {len(labelled_units)} (of which cannot_judge {cannot_judge_count}); unlabelled {unlabelled_count}",
        "acts: " + ", ".join(f"{act} {act_counts[act]}" for act in ACTS),
        f"leads: {len(leads)}; quote not found: {len(units_with_problems) - len(leads)}",
    ]
    lead_lines = [_lead_line(lead) for lead in leads]
    widest_header = _page_header(range(len(leads) - 1, len(leads)), len(leads))
    pages = _lead_pages(lead_lines, sum(_line_bytes(line) for line in [*fixed_lines, widest_header]))
    if args.page > len(pages):
        _refuse(f"--page {args.page} is past the last page, {len(pages)}")
    page = pages[args.page - 1]
    _print_lines([*fixed_lines, _page_header(page, len(leads)), *lead_lines[page.start : page.stop]])
    exit_status = _exit_status(statuses)
    if exit_status:
        sys.exit(exit_status)


def _draw_key(labelled: _LabelledUnit) -> str:
    material = f"{labelled.unit.file.content_key}:{labelled.unit.line}:{labelled.unit.index}"
    return hashlib.sha256(material.encode("ascii")).hexdigest()


def _sample_header(shown_count: int, drawn_count: int, pool_count: int) -> str:
    return f"sample: showing {shown_count} of {drawn_count} drawn units from {pool_count} judged units"


def _sample_unit_line(number: int, labelled: _LabelledUnit) -> str:
    unit = labelled.unit
    fields = [f"{number}. {unit.file.literal_path} line {unit.line}", f"reply: {_quoted(unit.reply_text)}"]
    if unit.question_text is not None:
        fields.append(f"question: {_quoted(unit.question_text)}")
    return " | ".join(fields)


def _scored_acts(acts_argument: str, shown_count: int) -> list[str]:
    acts = [act.strip() for act in acts_argument.split(",")]
    if len(acts) != shown_count:
        _refuse(f"--acts names {len(acts)} acts for the {shown_count} units shown")
    if any(act not in ACTS for act in acts):
        _refuse(f"--acts must name only these acts: {', '.join(ACTS)}")
    return acts


def _run_sample(args: argparse.Namespace) -> None:
    """Print up to 20 judged units without their labels, or with `--acts` print the agreement with the engineer's acts.

    The sort key depends only on content keys, lines and units, so the draw holds across argument orders and act
    values only while the set of judged units is unchanged.
    """
    _batch_plan, outcomes = _classify_batches(args)
    statuses = [outcome.status for outcome in outcomes]
    judged_units = [labelled for labelled in _labelled_units(outcomes) if labelled.label.act != ACT_CANNOT_JUDGE]
    drawn = sorted(judged_units, key=_draw_key)[:_SAMPLE_UNITS]
    unit_lines = [_sample_unit_line(number, labelled) for number, labelled in enumerate(drawn, start=1)]
    stop_lines = _stop_lines(outcomes)
    widest_header = _sample_header(len(drawn), len(drawn), len(judged_units))
    fixed_lines = [_NOTICE, *stop_lines, widest_header]
    shown_count = _count_fitting(unit_lines, sum(_line_bytes(line) for line in fixed_lines))
    exit_status = _exit_status(statuses)
    if not shown_count:
        exit_status = max(exit_status, _EXIT_UNFINISHED)
    if args.acts is not None:
        acts = _scored_acts(args.acts, shown_count)
        agreed_count = sum(act == labelled.label.act for act, labelled in zip(acts, drawn[:shown_count], strict=True))
        _print_lines([_NOTICE, *stop_lines, f"act agreement: {agreed_count} of {shown_count}"])
    else:
        _print_lines([
            _NOTICE,
            *stop_lines,
            _sample_header(shown_count, len(drawn), len(judged_units)),
            *unit_lines[:shown_count],
        ])
    if exit_status:
        sys.exit(exit_status)


_ACTIONS: dict[str, Callable[[argparse.Namespace], None]] = {
    "plan": _run_plan, "report": _run_report, "sample": _run_sample,
}


def cmd_correction_labels(args: argparse.Namespace) -> None:
    """Run the action the nested subparser chose, or exit 2 when none was given."""
    action = _ACTIONS.get(args.action)
    if action is None:
        _refuse(f"pass one action: {', '.join(_ACTIONS)}")
    action(args)


def _add_file_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "files",
        nargs="+",
        metavar="FILE",
        help="Absolute path of a correction-candidates file outside any git work tree.",
    )
    parser.add_argument(
        "--include-held",
        action="store_true",
        help="Accept a file whose scope record lists failed relations, once each has been explained.",
    )


def _add_correction_labels_subparser(subparsers: argparse._SubParsersAction) -> None:
    """Register the correction-labels subparser on build_parser()'s subparsers action,
    binding cmd_correction_labels through set_defaults(func=...) and nesting one subparser per action.
    """
    p_labels = subparsers.add_parser(
        _COMMAND,
        help="Check correction-candidates files, plan their labelling by Explore labeler subagents and report the labels.",
    )
    p_labels.set_defaults(func=cmd_correction_labels)
    actions = p_labels.add_subparsers(dest="action", metavar="ACTION")
    p_plan = actions.add_parser(
        "plan", help="Check the files and list the batches that still need a labeler dispatch.",
    )
    _add_file_arguments(p_plan)
    p_report = actions.add_parser(
        "report", help="Print batch statuses, act counts and pages of leads from the labelers' returns.",
    )
    _add_file_arguments(p_report)
    p_report.add_argument("--page", type=int, default=1, metavar="K", help="The page of leads to print, from 1.")
    p_sample = actions.add_parser(
        "sample", help="Print up to 20 judged units without labels, or score the engineer's acts against them.",
    )
    _add_file_arguments(p_sample)
    p_sample.add_argument(
        "--acts",
        metavar="ACT,ACT,...",
        help="The engineer's act for each unit shown, in order: prints the agreement instead of the units.",
    )
