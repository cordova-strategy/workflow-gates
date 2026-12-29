"""Tests for how transcript_analysis/pr_cost_export.py exports the integer and boolean columns whose ledger cell may
be empty."""
from transcript_analysis import pr_cost_export

from ._pr_cost_helpers import _UNCOLLECTED_COLUMNS, _export_ledger_rows, _sample_pr_cost_row


class TestPrCostExportUncollectedCells:
    def test_an_uncollected_value_is_exported_as_an_empty_cell(self, tmp_path, fake_projects, monkeypatch):
        ledger_row = _sample_pr_cost_row(**dict.fromkeys(_UNCOLLECTED_COLUMNS))

        exported, _provenance, _text = _export_ledger_rows(tmp_path, monkeypatch, [ledger_row])

        assert set(_UNCOLLECTED_COLUMNS) <= set(pr_cost_export._PR_COST_EXPORT_COLUMNS)
        assert {column: exported[column] for column in _UNCOLLECTED_COLUMNS} == dict.fromkeys(_UNCOLLECTED_COLUMNS, "")
