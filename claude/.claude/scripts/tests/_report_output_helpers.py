"""Readers for transcript-analysis report output, and the report text tests match against."""
from __future__ import annotations

import re


def _table_cols(out: str, *, header_contains: str, row_contains: str | list[str],
                drop_leading_labels: int = 0,
                max_labels: int | None = None,
                row_startswith: bool = False,
                occurrence: int | None = None) -> dict[str, str]:
    """Map column label -> cell for the one data row matching `row_contains`.

    Cells are read by header label, so reordering the output's columns does not move a test onto another column.
    Labels and cells pair by whitespace-split position, so each column up to an asserted one needs a one-token label and cell.

    - `row_contains`: pass a list when one string matches several rows, such as two bucket rows per agent type.
    - `drop_leading_labels`: for a row that leaves its first columns blank, as cmd_subagents' continuation rows leave Branch.
    - `max_labels`: for a header ending in a multi-word name, such as "Top subagent types", whose words would count as labels.
    - `row_startswith`: excludes indented summary lines that repeat the row text. Only the first string must start the line.
    - `occurrence`: 1-indexed choice among repeated headers, such as reviewer-yield's two "AgentType" tables.

    A table ends at a blank line or the next `header_contains` line, so a later table's matching rows are not read.
    An ambiguous match or a short row raises, because a silently misread cell is the GH-363 bug class.
    """
    lines = out.splitlines()
    header_indices = [i for i, ln in enumerate(lines) if header_contains in ln]
    if occurrence is None:
        assert len(header_indices) == 1, f"header match not unique for {header_contains!r}: {len(header_indices)}"
        start = header_indices[0]
    else:
        assert len(header_indices) >= occurrence, (
            f"header occurrence {occurrence} requested but only {len(header_indices)} "
            f"found for {header_contains!r}"
        )
        start = header_indices[occurrence - 1]
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if not lines[i].strip() or header_contains in lines[i]:
            end = i
            break
    section_lines = lines[start:end]

    headers = [ln for ln in section_lines if header_contains in ln]
    assert len(headers) == 1, f"header match not unique for {header_contains!r}: {len(headers)}"
    header = headers[0]

    needles = (row_contains,) if isinstance(row_contains, str) else tuple(row_contains)
    if row_startswith:
        rows = [
            ln for ln in section_lines
            if ln != header and ln.startswith(needles[0]) and all(n in ln for n in needles)
        ]
    else:
        rows = [ln for ln in section_lines if ln != header and all(n in ln for n in needles)]
    assert len(rows) == 1, f"row match not unique for {row_contains!r}: {len(rows)}"
    labels = header.split()[drop_leading_labels:]
    if max_labels is not None:
        labels = labels[:max_labels]
    values = rows[0].split()
    assert len(values) >= len(labels), f"row has fewer cells than labels: {rows[0]!r}"
    return dict(zip(labels, values, strict=False))


def _extract_grand_total(out: str) -> float:
    """The grand total in cost's plain-text token-class table."""
    match = re.search(r"^total\s+([\d,]+\.\d\d)\s*$", out, re.MULTILINE)
    assert match is not None, "grand total row not found in output"
    return float(match.group(1).replace(",", ""))


def _extract_md_grand_total(out: str) -> float:
    """The grand total in cost --summary's markdown token-class table."""
    match = re.search(r"^\|\s*\*\*total\*\*\s*\|\s*\*\*([\d,]+\.\d\d)\*\*\s*\|", out, re.MULTILINE)
    assert match is not None, "markdown grand total row not found in output"
    return float(match.group(1).replace(",", ""))


_EXCLUDED_SPEND_MARKER = "EXCLUDED SPEND"
_PRICING_INTEGRITY_MARKER = "PRICING INTEGRITY"
_UNPRICED_TOKENS_MARKER = "Unpriced tokens (unknown model IDs):"
_NO_TRANSCRIPTS_MARKER = "no transcripts found"
_PROJ_LABEL_PREFIX = "private-project-"


def _scan_counts(scanned: int) -> str:
    """The scan-summary text of a root that had no unreadable transcript."""
    return f"scanned {scanned} transcripts, 0 skipped (unreadable)"


def _extract_unpriced_total(out: str) -> int:
    """The token count on cmd_cost's unpriced-tokens summary line."""
    match = re.search(rf"{re.escape(_UNPRICED_TOKENS_MARKER)} ([\d,]+)", out)
    assert match is not None, "unpriced-tokens summary line not found in output"
    return int(match.group(1).replace(",", ""))
