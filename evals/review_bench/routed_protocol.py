"""Names, fixed text and answer parsers of the routed-versus-generic reviewer study.

No module in the review bench's harness closure may import a `routed_*.py` file, because the
import would add that file to the closure, which a freeze hashes.
"""
from __future__ import annotations

import json
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from review_bench import defects

REVIEWER_NAMES: tuple[str, ...] = (
    "ciso-reviewer",
    "comment-discipline-reviewer",
    "staff-analytics-engineer",
    "staff-backend-engineer",
    "staff-data-engineer",
    "staff-frontend-engineer",
    "staff-platform-engineer",
    "staff-product-engineer",
    "staff-sdet",
)

ASSIGNMENT_RELPATH = ".bench/assignment.md"  # relative to a run's fixture directory
ROUTER_DATA_FILE_NAME = "router-input.md"  # under the router directory's .bench/

# The bench reads a router answer as a precision answer, which takes one `## Run <id>` header per expected ID.
ROUTER_ANSWER_RUN_ID = "route"
MAX_ROUTER_DISPATCHES = 12
MAX_QUESTION_CHARS = 500

NO_FINDINGS_LINE = "NO FINDINGS"

# The bench's review prompt asks for "your inline output format", so the heading holds "Inline output".
SHARED_OUTPUT_SECTION = """## Inline output format

This section alone governs what you return.

Report only problems that the change causes, activates or newly reaches.

Report one problem per finding, in this form:

```text
### Finding
Location: <path>:<line>
Problem: <what is wrong>
Consequence: <what goes wrong because of it>
```

When you have no problem to report, return this one line instead: `NO FINDINGS`
"""

REFUSAL_INCOMPLETE_FINDING = "incomplete-finding"
REFUSAL_FINDING_AND_NO_FINDINGS = "finding-and-no-findings"
REFUSAL_NO_FINDING = "neither-finding-nor-no-findings"
REFUSAL_NO_LIST = "no-list"
REFUSAL_SEVERAL_LISTS = "several-lists"
REFUSAL_TOO_MANY_DISPATCHES = "too-many-dispatches"
REFUSAL_MALFORMED_ENTRY = "malformed-entry"
REFUSAL_UNKNOWN_REVIEWER = "unknown-reviewer"
REFUSAL_EMPTY_PATH_LIST = "empty-path-list"
REFUSAL_PATH_OUTSIDE_CHANGE = "path-outside-change"
REFUSAL_QUESTION_TOO_LONG = "question-too-long"
REFUSAL_QUESTION_CONTROL_CHARACTER = "question-control-character"


@dataclass(frozen=True)
class Refusal:
    reason: str  # a REFUSAL_* constant
    detail: str  # free text that can quote the answer, so escape it before printing


@dataclass(frozen=True)
class Finding:
    location: str
    problem: str
    consequence: str


@dataclass(frozen=True)
class Dispatch:
    reviewer: str
    paths: tuple[str, ...] | None  # None stands for the whole change
    question: str | None


# --- Findings -----------------------------------------------------------------

_FIELD_LABELS = ("Location", "Problem", "Consequence")

_FINDING_HEADING_RE = re.compile(
    r"^[^\S\n]{0,3}#{1,6}[^\S\n]+(?P<decoration>[*_`]*)finding(?![A-Za-z0-9])(?P<rest>.*)$", re.IGNORECASE,
)
# The number and the punctuation between "Finding" and a title.
# Asterisks, dots and dashes that touch the title's first word stay with it, as in `**bold**` or `--force`.
_HEADING_NUMBER_RE = re.compile(r"^\**(?:\s*#?\d+(?![A-Za-z0-9]))?(?:[\s:)]|[*.\-–—]+(?=\s|$))*")
_LABEL_LINE_RE = re.compile(
    r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(?P<decoration>[*_`]*)(?P<label>location|problem|consequence)"
    r"(?:(?P=decoration):|:(?:(?P=decoration))?)(?P<value>.*)$",
    re.IGNORECASE,
)
_NO_FINDINGS_LINE_RE = re.compile(r"^[\W_]*(?:\d+[.)][\W_]+)?no[\W_]+findings[\W_]*$", re.IGNORECASE)


def _read_findings(lines: Sequence[str]) -> tuple[list[tuple[str, list[str], dict[str, list[str]]]], bool]:
    """Each finding's heading title, preamble lines and lines per label, and whether a NO FINDINGS line was seen.

    A line inside a code block is read like any other, because mis-paired fences could hide a later finding."""
    findings: list[tuple[str, list[str], dict[str, list[str]]]] = []
    says_no_findings = False
    current_lines: list[str] = []
    for line in lines:
        heading = _FINDING_HEADING_RE.match(line)
        if heading:
            # A decorated "Finding" may close its decoration after the word, after the number or at the heading's end.
            rest, closed_early = re.subn(
                rf"^(\s*(?:#?\d+)?){re.escape(heading.group('decoration'))}", r"\1", heading.group("rest").rstrip(),
            )
            if not closed_early:
                rest = rest.removesuffix(heading.group("decoration"))
            current_lines = []
            findings.append((_HEADING_NUMBER_RE.sub("", rest).rstrip(), current_lines, {}))
        else:
            says_no_findings = says_no_findings or _NO_FINDINGS_LINE_RE.match(line) is not None
            if findings:
                _title, _preamble, field_lines = findings[-1]
                label_line = _LABEL_LINE_RE.match(line)
                label = label_line.group("label").capitalize() if label_line else None
                if label is not None and label not in field_lines:
                    current_lines = field_lines[label] = [label_line.group("value")]
                else:
                    current_lines.append(line)
    return findings, says_no_findings


def parse_findings(text: str) -> tuple[Finding, ...] | Refusal:
    """The findings of one reviewer's answer, or `()` for an answer that says there are none."""
    sections, says_no_findings = _read_findings(text.split("\n"))
    if not sections:
        if says_no_findings:
            return ()
        return Refusal(REFUSAL_NO_FINDING, "no finding heading and no NO FINDINGS line")
    if says_no_findings:
        return Refusal(REFUSAL_FINDING_AND_NO_FINDINGS, f"{len(sections)} finding(s) beside a NO FINDINGS line")

    findings = []
    for number, (title, preamble, field_lines) in enumerate(sections, start=1):
        fields = {label: "\n".join(lines).strip() for label, lines in field_lines.items()}
        lacking = [label.lower() for label in _FIELD_LABELS if not fields.get(label)]
        if lacking:
            return Refusal(
                REFUSAL_INCOMPLETE_FINDING, f"finding {number} of {len(sections)} lacks {', '.join(lacking)}",
            )
        problem_parts = (title, "\n".join(preamble).strip(), fields["Problem"])
        findings.append(Finding(
            location=fields["Location"],
            problem="\n".join(part for part in problem_parts if part),
            consequence=fields["Consequence"],
        ))
    return tuple(findings)


def _quoting_later_labels(label: str, value: str) -> str:
    """`value` with each line that reads as a label of a later field quoted, so that it parses back as text."""
    later_labels = _FIELD_LABELS[_FIELD_LABELS.index(label) + 1:]
    quoted_lines = []
    for line in value.split("\n"):
        label_line = _LABEL_LINE_RE.match(line)
        is_later_label = label_line is not None and label_line.group("label").capitalize() in later_labels
        quoted_lines.append(f"> {line}" if is_later_label else line)
    return "\n".join(quoted_lines)


def render_findings(findings: Sequence[Finding]) -> str:
    """`findings` in the one form the shared output section asks for."""
    if not findings:
        return NO_FINDINGS_LINE
    return "\n\n".join(
        "\n".join((
            "### Finding",
            *(
                f"{label}: {_quoting_later_labels(label, getattr(finding, label.lower()))}"
                for label in _FIELD_LABELS
            ),
        ))
        for finding in findings
    )


# --- Router answer ------------------------------------------------------------

# A "[" that opens a list of objects or an empty list. Other brackets, as prose holds them, are never decoded.
_LIST_OPENING_RE = re.compile(r"\[(?=\s*[{\]])")


def _answer_lists(text: str) -> list[list]:
    """Each JSON list of objects found in `text`. The lists inside a decoded one are not counted. An empty one
    counts only on a line of its own."""
    decoder = json.JSONDecoder()
    lists: list[list] = []
    opening = _LIST_OPENING_RE.search(text)
    while opening:
        start = opening.start()
        try:
            value, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError as error:
            # Resuming where the decoder gave up, not one character on, keeps a long cut-off list from being
            # read once per bracket. It also skips the lists inside that one.
            end = max(error.pos, start + 1)
        except RecursionError:
            return []
        except ValueError:  # an integer past the interpreter's digit limit
            end = start + 1
        else:
            if all(isinstance(item, dict) for item in value):
                line_start = text.rfind("\n", 0, start) + 1
                line_end = text.find("\n", end)
                line = text[line_start:line_end if line_end != -1 else len(text)]
                if value or line.strip() == text[start:end]:
                    lists.append(value)
        opening = _LIST_OPENING_RE.search(text, end)
    return lists


def _read_dispatch(entry: dict, number: int, changed_paths: Collection[str]) -> Dispatch | Refusal:
    reviewer = entry.get("reviewer")
    if reviewer not in REVIEWER_NAMES:
        # Only a string is quoted: the repr of a deeply nested value can exceed the recursion limit.
        named = reviewer if isinstance(reviewer, str) else "that is not a string"
        return Refusal(REFUSAL_UNKNOWN_REVIEWER, f"entry {number} names the reviewer {named}")

    paths = entry.get("paths")
    if paths is not None:
        if not isinstance(paths, list):
            return Refusal(REFUSAL_MALFORMED_ENTRY, f"entry {number} holds paths that are not a list")
        if not paths:
            return Refusal(REFUSAL_EMPTY_PATH_LIST, f"entry {number} holds an empty list of paths")
        outside = [path for path in paths if not isinstance(path, str) or path not in changed_paths]
        if outside:
            named = outside[0] if isinstance(outside[0], str) else "that is not a string"
            return Refusal(REFUSAL_PATH_OUTSIDE_CHANGE, f"entry {number} names the path {named}")

    question = entry.get("question")
    if question is not None:
        if not isinstance(question, str):
            return Refusal(REFUSAL_MALFORMED_ENTRY, f"entry {number} holds a question that is not a string")
        if len(question) > MAX_QUESTION_CHARS:
            return Refusal(REFUSAL_QUESTION_TOO_LONG, f"entry {number} holds {len(question)} characters")
        if any(defects.is_terminal_unsafe_character(character) for character in question):
            return Refusal(REFUSAL_QUESTION_CONTROL_CHARACTER, f"entry {number}'s question: {question}")

    return Dispatch(reviewer=reviewer, paths=None if paths is None else tuple(paths), question=question or None)


def parse_router_answer(text: str, *, changed_paths: Collection[str]) -> tuple[Dispatch, ...] | Refusal:
    """The dispatches a router answer asks for, in its order, or a refusal of the whole answer."""
    lists = _answer_lists(text)
    if not lists:
        return Refusal(REFUSAL_NO_LIST, "no JSON list of objects, and no empty list on its own line")
    if len(lists) > 1:
        return Refusal(REFUSAL_SEVERAL_LISTS, f"{len(lists)} lists")
    [entries] = lists
    if len(entries) > MAX_ROUTER_DISPATCHES:
        return Refusal(REFUSAL_TOO_MANY_DISPATCHES, f"{len(entries)} entries")

    dispatches = []
    for number, entry in enumerate(entries, start=1):
        dispatch = _read_dispatch(entry, number, changed_paths)
        if isinstance(dispatch, Refusal):
            return dispatch
        dispatches.append(dispatch)
    return tuple(dispatches)
