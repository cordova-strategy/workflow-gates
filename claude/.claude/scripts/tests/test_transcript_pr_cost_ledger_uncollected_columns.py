"""Tests for the integer and boolean columns of transcript_analysis/pr_cost_ledger.py whose cell may be empty,
meaning the value was not collected."""
import csv

import pytest
from transcript_analysis import pr_cost_ledger

from ._pr_cost_helpers import (
    _UNCOLLECTED_BOOL_COLUMNS,
    _UNCOLLECTED_COLUMNS,
    _UNCOLLECTED_INT_COLUMNS,
    _current_ledger_text_with_cell,
    _sample_pr_cost_row,
)

_OTHER_INT_COLUMNS = (
    "pr_number", "cache_read_tokens", "cache_write_5m_tokens", "cache_write_1h_tokens", "output_tokens",
    "input_tokens", "unpriced_turns", "unpriced_tokens", "turn_count", "session_count", "sum_context_at_turn",
    "additions", "deletions", "changed_files", "invalid_usage_records",
)


class TestUncollectedCell:
    @pytest.mark.parametrize("column", _UNCOLLECTED_COLUMNS)
    def test_an_empty_cell_reads_as_none_and_writes_back_empty(self, column):
        ledger_text = _current_ledger_text_with_cell(column, "")

        row = pr_cost_ledger._parse_pr_cost_ledger_file_text(ledger_text)[0]

        assert row[column] is None
        assert pr_cost_ledger._format_pr_cost_ledger_row(row) == ledger_text.splitlines()[1]

    @pytest.mark.parametrize(("column", "value", "cell"), [
        *((column, 0, "0") for column in _UNCOLLECTED_INT_COLUMNS),
        *((column, False, "false") for column in _UNCOLLECTED_BOOL_COLUMNS),
    ])
    def test_a_zero_or_false_is_written_and_read_back_as_a_value(self, column, value, cell):
        ledger_text = _current_ledger_text_with_cell(column, cell)

        row = pr_cost_ledger._parse_pr_cost_ledger_file_text(ledger_text)[0]

        assert (row[column], type(row[column])) == (value, type(value))
        assert pr_cost_ledger._format_pr_cost_ledger_row(row) == ledger_text.splitlines()[1]

    @pytest.mark.parametrize("column", _OTHER_INT_COLUMNS)
    def test_an_empty_cell_in_any_other_integer_column_is_refused(self, column):
        with pytest.raises(pr_cost_ledger._PrCostLedgerParseError) as exc_info:
            pr_cost_ledger._parse_pr_cost_ledger_file_text(_current_ledger_text_with_cell(column, ""))

        assert str(exc_info.value) == f"line 2: non-numeric {column}"

    @pytest.mark.parametrize("malformed_cell", ["None", " "], ids=["the-word-none", "a-space"])
    @pytest.mark.parametrize(("column", "rule"), [
        *((column, f"non-numeric {column}") for column in _UNCOLLECTED_INT_COLUMNS),
        *((column, f"malformed {column} (expected true/false)") for column in _UNCOLLECTED_BOOL_COLUMNS),
    ])
    def test_a_malformed_cell_is_still_refused(self, column, rule, malformed_cell):
        with pytest.raises(pr_cost_ledger._PrCostLedgerParseError) as exc_info:
            pr_cost_ledger._parse_pr_cost_ledger_file_text(_current_ledger_text_with_cell(column, malformed_cell))

        assert str(exc_info.value) == f"line 2: {rule}"


class TestRewriteOfAFileWithUncollectedCells:
    def test_empty_cells_stay_empty_and_zeros_and_false_stay_written(self, tmp_path):
        empty_cells = dict.fromkeys(_UNCOLLECTED_COLUMNS, "")
        zero_cells = {
            **dict.fromkeys(_UNCOLLECTED_INT_COLUMNS, "0"), **dict.fromkeys(_UNCOLLECTED_BOOL_COLUMNS, "false"),
        }
        ledger_path = tmp_path / "pr-cost-ledger.tsv"
        ledger_path.write_text("\n".join([
            pr_cost_ledger._PR_COST_LEDGER_HEADER_LINE,
            pr_cost_ledger._format_pr_cost_ledger_row(_sample_pr_cost_row(pr_number=41, **dict.fromkeys(_UNCOLLECTED_COLUMNS))),
            pr_cost_ledger._format_pr_cost_ledger_row(_sample_pr_cost_row(
                pr_number=42, **dict.fromkeys(_UNCOLLECTED_INT_COLUMNS, 0), **dict.fromkeys(_UNCOLLECTED_BOOL_COLUMNS, False),
            )),
        ]) + "\n")
        prior_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(ledger_path.read_text())

        pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [*prior_rows, _sample_pr_cost_row(pr_number=43)])

        empty_row, zero_row, new_row = csv.DictReader(ledger_path.read_text().splitlines(), dialect=csv.excel_tab)
        assert {column: empty_row[column] for column in _UNCOLLECTED_COLUMNS} == empty_cells
        assert {column: zero_row[column] for column in _UNCOLLECTED_COLUMNS} == zero_cells
        assert new_row["pr_number"] == "43"
