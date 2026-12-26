"""The correction-labels command: cmd_correction_labels, which checks the correction-candidates files it is given,
splits their lines into batches for read-only `Explore` labeler subagents and runs one of the actions over them,
and its subparser registration.

- `plan` prints the batches that still need a dispatch.
- `report` prints batch statuses, act counts, problem counts and pages of leads. `--page 0` prints no lead.
- `sample` prints a small blind sample of judged units, or scores the engineer's acts against it.
- `compare`, in `correction_labels_compare.py`, sets the two labeling passes' labels side by side.

Each action finds the labelers' returns by scanning the active config directory's subagent transcripts, so the
session never copies a return. A return belongs to the batch whose dispatch sentence is exactly one line of the
transcript's prompt. `correction_labels_returns.py` holds that scan and the validation of a return's labels.

`plan --pass second` acts on a second labeling of the same batches. The pass is part of the dispatch sentence, so each
pass has its own returns and its own retry. `plan` reads both passes with and without the flag, and `compare` reads
both too. A stop in either pass ends both actions. `report` and `sample` read the first pass alone.

The candidate-file format is docs/transcript-analysis.md's correction-candidates section.

Reaches every `transcript_analysis` module by attribute access, not by name; see `scope.py`'s top-of-file comment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NoReturn

from _config_dir import config_dir
from transcript_analysis import (
    correction_candidates,
    correction_labels_returns,
    input_checks,
    ledger_common,
    period_cost,
)

_COMMAND = "correction-labels"
_NOTICE = "DO NOT PUBLISH — this output holds raw message text, which may include credentials."
# A stop line carries the labeler's own call and the first line of an errored result as well as the transcript path, and
# its notice covers all three.
_STOP_LINE_NOTICE = (
    "DO NOT PUBLISH: this line may carry text and paths the labeler chose,"
    " and the transcript path names the project and this machine's folders."
)
# The hook arms from this entry in the active config directory, else in `$HOME/.claude`.
_READ_GUARD_ENTRY_NAME = "data-file-read-guard.md"

# A chosen cap, not a measured one.
MAX_BATCH_LINES = 20
# Keeps a batch's Read under the Read tool's per-call token cap (`reviewer_reads._ONE_CALL_TOKEN_CAP`, 25,000 tokens).
# That holds if each token covers at least one character of the ASCII file, a tokenizer bound that is unverified.
MAX_BATCH_CHARS = 24_000
_CONTENT_KEY_CHARS = 16
# Line 1 of a candidate file is the scope record, so the lines to label start at line 2.
_FIRST_DATA_LINE = 2
# The Bash tool returns only the first 2,000 bytes of an output over 30,000 bytes (see
# `claude-skills/skills/subagent-delegation/REFERENCES.md`), so each action stays under that.
# Stop lines count toward this budget but are never cut, so a run with dozens of stopped files can pass that limit.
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

SECOND_PASS_NAME = "second"
# The first pass's dispatch sentence carries no pass name.
_FIRST_PASS = None
_ALL_PASSES = (_FIRST_PASS, SECOND_PASS_NAME)
_SECOND_PASS_STOPS_LINE = f"stops in the second pass (--pass {SECOND_PASS_NAME}):"

_EXIT_UNFINISHED = 3
_EXIT_STOPPED = 4

# `correction_labels_compare.py` registers this action. It imports this module, so an import back would be a cycle.
_COMPARE_ACTION = "compare"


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
    pass_name: str | None = None

    @property
    def dispatch_sentence(self) -> str:
        sentence = (
            f"Label lines {self.first_line}-{self.last_line} of {self.file.literal_path}."
            f" They hold {self.units} units. Key {self.file.content_key}."
        )
        return sentence if self.pass_name is None else f"{sentence} Pass {self.pass_name}."

    @property
    def lines(self) -> tuple[_CandidateLine, ...]:
        """Every kept line of the batch, since a dropped or over-long line ends a run and so never lies inside one."""
        return self.file.lines[self.first_line - _FIRST_DATA_LINE : self.last_line - _FIRST_DATA_LINE + 1]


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
    agent_text: str


@dataclass(frozen=True)
class _BatchOutcome:
    """A batch's status. `labels` holds the latest return's valid labels, and is empty unless the status is
    complete or incomplete. `stopped_by` is the earliest return that holds the stop call of a final status.
    `model_families` are those of the latest return when the status is complete or incomplete, else empty."""

    batch: _Batch
    status: str
    return_count: int
    units: Mapping[tuple[int, int], _Unit]
    labels: Mapping[tuple[int, int], correction_labels_returns.Label]
    stopped_by: correction_labels_returns.LabelerReturn | None
    model_families: frozenset[str]


@dataclass(frozen=True)
class _Classification:
    batch_plan: _BatchPlan
    outcomes: list[_BatchOutcome]
    unreadable_file_count: int


@dataclass(frozen=True)
class _LabelledUnit:
    unit: _Unit
    label: correction_labels_returns.Label


def _refuse(message: str) -> NoReturn:
    input_checks.refuse(f"{_COMMAND}: {message}")


def _refuse_file(literal_path: str, reason: str) -> NoReturn:
    """Exit 2 naming only the path the engineer typed and a fixed reason, never any file content."""
    _refuse(f"{literal_path!r} {reason}")


def _refuse_unusable_paths(literal_paths: Sequence[str]) -> None:
    for literal_path in literal_paths:
        if not os.path.isabs(literal_path):
            _refuse_file(literal_path, "is not an absolute path")
        if not Path(literal_path).is_file():
            _refuse_file(literal_path, "is not a regular file")
    # Resolved, so the checks below see where a symlink really points.
    resolved_paths = [Path(literal_path).resolve() for literal_path in literal_paths]
    seen_paths: set[Path] = set()
    for literal_path, resolved in zip(literal_paths, resolved_paths, strict=True):
        if resolved in seen_paths:
            _refuse_file(literal_path, "names a file given more than once")
        seen_paths.add(resolved)
    for literal_path, resolved in zip(literal_paths, resolved_paths, strict=True):
        if ledger_common._ledger_path_is_git_tracked(resolved, _COMMAND):
            _refuse_file(literal_path, "lies in a git work tree, or git could not rule that out")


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
    """A fixed reason this line breaks the candidate-file schema, or None."""
    if is_first_line and record.get("kind") != correction_candidates.KIND_SCOPE:
        return "is not a scope record"
    schema_version = record.get("schema_version")
    if not input_checks.is_integer(schema_version) or schema_version != correction_candidates.SCHEMA_VERSION:
        return "has an unknown schema_version"
    if is_first_line:
        return _scope_fields_defect(record)
    kind = record.get("kind")
    if kind not in (correction_candidates.KIND_PROMPT, correction_candidates.KIND_QUESTION):
        return "has an unknown kind"
    if not _is_text(record.get("preceding_assistant_text")):
        return "has a preceding_assistant_text that is not a string"
    if kind == correction_candidates.KIND_PROMPT:
        return _prompt_fields_defect(record)
    return _question_fields_defect(record)


def _parse_object_line(literal_path: str, number: int, text: str) -> dict:
    try:
        parsed = json.loads(text)
    except (ValueError, RecursionError):
        parsed = None
    if not isinstance(parsed, dict):
        _refuse_file(literal_path, f"line {number} is not a JSON object")
    return parsed


def _read_candidate_file(literal_path: str, *, include_held: bool) -> _CandidateFile:
    # A candidate file is read whole with no size cap, since it is far smaller than memory.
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
            for number, record in enumerate(records[_FIRST_DATA_LINE - 1 :], start=_FIRST_DATA_LINE)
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


def _display_text(text: str) -> str:
    return period_cost._flatten_untrusted_text(text).encode("utf-8", errors="replace").decode("utf-8")


def _quoted(text: str) -> str:
    return json.dumps(_display_text(text), ensure_ascii=False)


def _units_of_line(candidate_file: _CandidateFile, line: _CandidateLine) -> list[_Unit]:
    agent_text = line.record["preceding_assistant_text"]
    if line.kind == correction_candidates.KIND_PROMPT:
        text = line.record["text"]
        return [_Unit(candidate_file, line.number, 0, line.kind, (text,), text, None, agent_text)]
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
            agent_text=agent_text,
        ))
    return units


def _batch_units(batch: _Batch) -> dict[tuple[int, int], _Unit]:
    return {(unit.line, unit.index): unit for line in batch.lines for unit in _units_of_line(batch.file, line)}


def _stop_call(
    labeler_return: correction_labels_returns.LabelerReturn, status: str,
) -> correction_labels_returns.StopCall | None:
    return labeler_return.barred_call if status == STATUS_BARRED_CALL else labeler_return.read_error


def _outcome_of(batch: _Batch, returns: Sequence[correction_labels_returns.LabelerReturn]) -> _BatchOutcome:
    """A barred call outranks a Read error. A batch with either contributes no labels."""
    units = _batch_units(batch)
    for status in _STOP_STATUSES:
        stopped_returns = [each for each in returns if _stop_call(each, status) is not None]
        if stopped_returns:
            stopped_by = min(stopped_returns, key=lambda each: each.order)
            return _BatchOutcome(batch, status, len(returns), units, {}, stopped_by, frozenset())
    if not returns:
        return _BatchOutcome(batch, STATUS_MISSING, 0, units, {}, None, frozenset())
    latest = max(returns, key=lambda each: each.order)
    labels = correction_labels_returns.labels_of_return(latest.text, {pair: unit.kind for pair, unit in units.items()})
    status = STATUS_COMPLETE if len(labels) == len(units) else STATUS_INCOMPLETE
    return _BatchOutcome(batch, status, len(returns), units, labels, None, latest.model_families)


def _batch_outcomes(batches: Sequence[_Batch]) -> tuple[list[_BatchOutcome], int]:
    """The status of each batch, in batch order, and the count of subagent files the scan could not read.

    An unreadable file is counted, since it may be a labeler's transcript that answered a batch.
    """
    if not batches:
        return [], 0
    sentences = {batch.dispatch_sentence: batch.file.literal_path for batch in batches}
    try:
        scan = correction_labels_returns.find_labeler_returns(sentences)
    except correction_labels_returns.LabelerListingError:
        _refuse("cannot list the active config directory's subagent transcripts, so no labeler return can be matched")
    outcomes = [_outcome_of(batch, scan.returns_by_sentence.get(batch.dispatch_sentence, [])) for batch in batches]
    return outcomes, scan.unreadable_file_count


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
    """Over-long and duplicate lines join no batch, so they never move it."""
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


def _unreadable_file_lines(unreadable_file_count: int) -> list[str]:
    if not unreadable_file_count:
        return []
    return [
        f"unreadable subagent files: {unreadable_file_count}"
        " (a .meta.json of any agent type or an Explore transcript;"
        " each batch's status comes from the returns the scan can read, and is missing when there are none)"
    ]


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
        call = _stop_call(earliest, status)
        call_text = f"{_stop_field(call.tool)} {_stop_field(call.target)}".strip()
        fields = [f"{status}: {literal_path}", f"batches {len(group)}", f"call: {call_text}"]
        if call.error_line is not None:
            fields.append(f"error: {_stop_field(call.error_line)}")
        fields.append(f"transcript: {_display_text(str(earliest.transcript_path))}")
        fields.append(_STOP_LINE_NOTICE)
        lines.append(" | ".join(fields))
    return lines


def _families_text(outcomes: Sequence[_BatchOutcome]) -> str:
    batch_counts = Counter(family for outcome in outcomes for family in outcome.model_families)
    return ", ".join(f"{family} {batch_counts[family]}" for family in sorted(batch_counts)) or "none"


def _model_lines(first_outcomes: Sequence[_BatchOutcome], second_outcomes: Sequence[_BatchOutcome]) -> list[str]:
    """The `models:` line and its warnings. Both passes come from one batch plan, so their outcomes pair up in order."""
    unknown = correction_labels_returns.UNKNOWN_FAMILY
    shared_count = sum(
        bool((first.model_families & second.model_families) - {unknown})
        for first, second in zip(first_outcomes, second_outcomes, strict=True)
    )
    lines = [f"models: first pass {_families_text(first_outcomes)}; second pass {_families_text(second_outcomes)}"]
    if shared_count:
        lines.append(
            f"WARNING: batches whose two passes read the same model family name: {shared_count}."
            " Those batches do not show how two model families differ."
        )
    if any(unknown in outcome.model_families for outcome in [*first_outcomes, *second_outcomes]):
        lines.append("WARNING: the difference between the passes is unconfirmed, since a model family is unknown.")
    return lines


def _classify_batches(args: argparse.Namespace, pass_names: Sequence[str | None] = (_FIRST_PASS,)) -> _Classification:
    files = _load_candidate_files(args.files, include_held=args.include_held)
    batch_plan = _plan_batches(files)
    # One scan takes all the passes read, so under `plan` and `compare` a prompt with a sentence of each belongs to
    # no batch.
    batches = [replace(batch, pass_name=pass_name) for pass_name in pass_names for batch in batch_plan.batches]
    outcomes, unreadable_file_count = _batch_outcomes(batches)
    return _Classification(batch_plan, outcomes, unreadable_file_count)


def _print_lines(lines: Sequence[str]) -> None:
    for line in lines:
        print(line)


def _is_dispatchable(outcome: _BatchOutcome) -> bool:
    """A missing batch, or an incomplete one on its first return, which gets one retry."""
    return outcome.status == STATUS_MISSING or (outcome.status == STATUS_INCOMPLETE and outcome.return_count == 1)


def _outcomes_by_pass(outcomes: Sequence[_BatchOutcome]) -> list[list[_BatchOutcome]]:
    """The outcomes of each pass of `_ALL_PASSES`, in that order."""
    return [[outcome for outcome in outcomes if outcome.batch.pass_name == pass_name] for pass_name in _ALL_PASSES]


def _both_passes_heading_lines(
    first_outcomes: Sequence[_BatchOutcome], second_outcomes: Sequence[_BatchOutcome], unreadable_file_count: int,
) -> list[str]:
    # One call per pass, so two passes stopped on one file keep a line and a transcript path each.
    second_stop_lines = _stop_lines(second_outcomes)
    return [
        _NOTICE,
        *_stop_lines(first_outcomes),
        *([_SECOND_PASS_STOPS_LINE, *second_stop_lines] if second_stop_lines else []),
        *_unreadable_file_lines(unreadable_file_count),
    ]


def _run_plan(args: argparse.Namespace) -> None:
    classification = _classify_batches(args, _ALL_PASSES)
    batch_plan = classification.batch_plan
    first_outcomes, second_outcomes = _outcomes_by_pass(classification.outcomes)
    outcomes = second_outcomes if args.pass_name else first_outcomes
    statuses = [outcome.status for outcome in outcomes]
    stopped_in_either_pass = any(outcome.status in _STOP_STATUSES for outcome in classification.outcomes)
    exit_status = _EXIT_STOPPED if stopped_in_either_pass else _exit_status(statuses)
    status_counts = Counter(statuses)
    heading_lines = [
        *_both_passes_heading_lines(first_outcomes, second_outcomes, classification.unreadable_file_count),
        *(_model_lines(first_outcomes, second_outcomes) if args.pass_name else []),
    ]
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
    listed_count = _count_fitting(batch_lines, sum(_line_bytes(line) for line in [*heading_lines, widest_totals]))
    _print_lines([
        *heading_lines,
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
    return any(
        labelled.label.quote in correction_labels_returns.collapse_whitespace(part) for part in labelled.unit.typed_parts
    )


def _reply_fields(unit: _Unit) -> list[str]:
    fields = [f"reply: {_quoted(unit.reply_text)}"]
    if unit.question_text is not None:
        fields.append(f"question: {_quoted(unit.question_text)}")
    return fields


def _lead_line(lead: _LabelledUnit) -> str:
    unit = lead.unit
    fields = [
        f"{unit.file.literal_path} line {unit.line} unit {unit.index}",
        f"problems: {', '.join(lead.label.problems)}",
        f"quote: {_quoted(lead.label.quote)}",
        *_reply_fields(unit),
    ]
    return " | ".join(fields)


def _page_header(noun: str, page: range, total: int) -> str:
    if not page:
        return f"{noun} 0 of {total}"
    return f"{noun} {page.start + 1}-{page.stop} of {total}"


def _lead_pages(lead_lines: Sequence[str], fixed_bytes: int) -> list[range]:
    """Each page's range of leads, or of `compare`'s disputed replies, from page 1: up to `_LEADS_PER_PAGE` of them,
    cut where the output budget runs out.

    Every page repeats the same fixed lines, so the pages never depend on which one is asked for.
    """
    pages = []
    start = 0
    while start < len(lead_lines):
        count = _count_fitting(lead_lines[start : start + _LEADS_PER_PAGE], fixed_bytes)
        pages.append(range(start, start + count))
        start += count
    return pages or [range(0, 0)]


def _refuse_negative_page(page_number: int) -> None:
    if page_number < 0:
        _refuse("--page must be 0 or more, and 0 is the lowest page")


def _paged_lines(noun: str, lines_above: Sequence[str], item_lines: Sequence[str], page_number: int) -> list[str]:
    """`lines_above`, the page's header and its items. Exit 2 when `page_number` is past the last page."""
    widest_header = _page_header(noun, range(len(item_lines) - 1, len(item_lines)), len(item_lines))
    pages = _lead_pages(item_lines, sum(_line_bytes(line) for line in [*lines_above, widest_header]))
    if page_number > len(pages):
        _refuse(f"--page {page_number} is past the last page, {len(pages)}")
    # Page 0 holds no item. `pages[-1]` would be the last page of items.
    page = range(0, 0) if page_number == 0 else pages[page_number - 1]
    return [*lines_above, _page_header(noun, page, len(item_lines)), *item_lines[page.start : page.stop]]


def _run_report(args: argparse.Namespace) -> None:
    _refuse_negative_page(args.page)
    classification = _classify_batches(args)
    batch_plan, outcomes = classification.batch_plan, classification.outcomes
    statuses = [outcome.status for outcome in outcomes]
    labelled_units = _labelled_units(outcomes)
    judged_units = [
        labelled for labelled in labelled_units if labelled.label.act != correction_labels_returns.ACT_CANNOT_JUDGE
    ]
    units_with_problems = [labelled for labelled in labelled_units if labelled.label.problems]
    leads = [labelled for labelled in units_with_problems if _quote_is_typed(labelled)]
    act_counts = Counter(labelled.label.act for labelled in judged_units)
    problem_counts = Counter(problem for lead in leads for problem in lead.label.problems)
    cannot_judge_count = len(labelled_units) - len(judged_units)
    unlabelled_count = sum(len(outcome.units) for outcome in outcomes) - len(labelled_units)
    fixed_lines = [
        _NOTICE,
        *_stop_lines(outcomes),
        *_unreadable_file_lines(classification.unreadable_file_count),
        f"{_batches_text(Counter(statuses), batch_plan)}; {_line_counts_text(batch_plan)}",
        f"units: labelled {len(labelled_units)} (of which cannot_judge {cannot_judge_count}); unlabelled {unlabelled_count}",
        "acts: " + ", ".join(f"{act} {act_counts[act]}" for act in correction_labels_returns.ACTS),
        f"leads: {len(leads)}; quote not found: {len(units_with_problems) - len(leads)}",
        "problems: " + ", ".join(f"{problem} {problem_counts[problem]}" for problem in correction_labels_returns.PROBLEMS),
    ]
    _print_lines(_paged_lines("leads", fixed_lines, [_lead_line(lead) for lead in leads], args.page))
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
    return " | ".join([f"{number}. {unit.file.literal_path} line {unit.line}", *_reply_fields(unit)])


def _scored_acts(acts_argument: str, shown_count: int) -> list[str]:
    acts = [act.strip() for act in acts_argument.split(",")]
    if len(acts) != shown_count:
        _refuse(f"--acts names {len(acts)} acts for the {shown_count} units shown")
    if any(act not in correction_labels_returns.ACTS for act in acts):
        _refuse(f"--acts must name only these acts: {', '.join(correction_labels_returns.ACTS)}")
    return acts


def _run_sample(args: argparse.Namespace) -> None:
    """The draw holds across argument orders and act values only while the set of judged units is unchanged."""
    classification = _classify_batches(args)
    outcomes = classification.outcomes
    statuses = [outcome.status for outcome in outcomes]
    judged_units = [
        labelled for labelled in _labelled_units(outcomes)
        if labelled.label.act != correction_labels_returns.ACT_CANNOT_JUDGE
    ]
    drawn = sorted(judged_units, key=_draw_key)[:_SAMPLE_UNITS]
    unit_lines = [_sample_unit_line(number, labelled) for number, labelled in enumerate(drawn, start=1)]
    heading_lines = [
        _NOTICE, *_stop_lines(outcomes), *_unreadable_file_lines(classification.unreadable_file_count),
    ]
    widest_header = _sample_header(len(drawn), len(drawn), len(judged_units))
    shown_count = _count_fitting(unit_lines, sum(_line_bytes(line) for line in [*heading_lines, widest_header]))
    exit_status = _exit_status(statuses)
    if not shown_count:
        exit_status = max(exit_status, _EXIT_UNFINISHED)
    if args.acts is not None:
        acts = _scored_acts(args.acts, shown_count)
        agreed_count = sum(act == labelled.label.act for act, labelled in zip(acts, drawn[:shown_count], strict=True))
        _print_lines([*heading_lines, f"act agreement: {agreed_count} of {shown_count}"])
    else:
        _print_lines([
            *heading_lines,
            _sample_header(shown_count, len(drawn), len(judged_units)),
            *unit_lines[:shown_count],
        ])
    if exit_status:
        sys.exit(exit_status)


_ACTIONS: dict[str, Callable[[argparse.Namespace], None]] = {
    "plan": _run_plan, "report": _run_report, "sample": _run_sample,
}


def cmd_correction_labels(args: argparse.Namespace) -> None:
    action = _ACTIONS.get(args.action)
    if action is None:
        _refuse(f"pass one action: {', '.join([*_ACTIONS, _COMPARE_ACTION])}")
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


def _add_correction_labels_subparser(subparsers: argparse._SubParsersAction) -> argparse._SubParsersAction:
    """Register the correction-labels subparser on build_parser()'s subparsers action,
    binding cmd_correction_labels through set_defaults(func=...) and nesting one subparser per action.

    Returns the action object, so that `compare` can be attached to it.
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
    p_plan.add_argument(
        "--pass",
        dest="pass_name",
        choices=[SECOND_PASS_NAME],
        help=(
            "Act on the second labeling pass: list, count and exit by its batches, and report each pass's model family."
            " A stop in either pass still exits 4. `compare` reads both passes and prints their labels for the"
            " replies they dispute."
        ),
    )
    p_report = actions.add_parser(
        "report", help="Print batch statuses, act counts, problem counts and pages of leads from the labelers' returns.",
    )
    _add_file_arguments(p_report)
    p_report.add_argument(
        "--page", type=int, default=1, metavar="K", help="The page of leads to print, from 1. Page 0 prints no lead.",
    )
    p_sample = actions.add_parser(
        "sample", help="Print a blind sample of judged units without labels, or score the engineer's acts against it.",
    )
    _add_file_arguments(p_sample)
    p_sample.add_argument(
        "--acts",
        metavar="ACT,ACT,...",
        help="The engineer's act for each unit shown, in order: prints the agreement instead of the units.",
    )
    return actions
