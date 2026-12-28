"""Tests for what a pr-cost --record run (transcript_analysis/pr_cost.py) writes in the columns it does not collect:
copied from the row it supersedes, or left empty."""
import pytest
from transcript_analysis import pr_cost_ledger

from ._pr_cost_helpers import (
    _SEEDED_MACHINE_IDENTITY,
    _UNCOLLECTED_COLUMNS,
    _arrange_record_run,
    _arrange_round_run,
    _ledger_rows,
    _run_record,
    _sample_pr_cost_row,
    _write_ledger_row_on_lock_acquire,
)
from ._pr_cost_round_rule_helpers import _seed_an_older_rule_row

_NOTHING_COLLECTED = dict.fromkeys(_UNCOLLECTED_COLUMNS)
# The four integers differ and one is 0. Each set of booleans holds a False, and between the two sets every pair of
# boolean columns differs at least once, so a value copied into the wrong column changes the row.
_FIRST_VALUES = {
    "commit_count": 7, "review_comment_count": 0, "distinct_top_level_dirs": 3, "distinct_file_extensions": 5,
    "tests_changed": True, "plan_file_added": False, "risk_surface_flag": True,
}
_SECOND_VALUES = {
    "commit_count": 11, "review_comment_count": 4, "distinct_top_level_dirs": 0, "distinct_file_extensions": 2,
    "tests_changed": False, "plan_file_added": True, "risk_surface_flag": True,
}


def _seven_cells(row: dict) -> dict:
    """Each value with its type, because 0 == False would hide a swap between an integer and a boolean."""
    return {column: (row[column], type(row[column])) for column in _UNCOLLECTED_COLUMNS}


def _force_re_record_over(fake_projects, tmp_path, monkeypatch, prior_changes: dict) -> list[dict]:
    ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
    pr_cost_ledger._write_pr_cost_ledger_file(
        ledger_path, [_sample_pr_cost_row(pr_number=1, machine=_SEEDED_MACHINE_IDENTITY, **prior_changes)],
    )
    _run_record(fake_projects, pr=1, force=True)
    return _ledger_rows(ledger_path)


def _older_rule_re_record_over(fake_projects, tmp_path, monkeypatch, prior_changes: dict) -> list[dict]:
    ledger_path = _arrange_round_run(fake_projects, tmp_path, monkeypatch)
    _seed_an_older_rule_row(fake_projects, ledger_path, lambda current_row: prior_changes)
    _run_record(fake_projects)
    return _ledger_rows(ledger_path)


_RE_RECORD_PATHS = [
    pytest.param(_force_re_record_over, id="forced"),
    pytest.param(_older_rule_re_record_over, id="older-rule-exception"),
]


class TestANewPrsRow:
    def test_holds_seven_empty_cells_with_status_ok_and_grade_medium(self, fake_projects, tmp_path, monkeypatch):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))

        _run_record(fake_projects)

        (row,) = _ledger_rows(ledger_path)
        assert _seven_cells(row) == _seven_cells(_NOTHING_COLLECTED)
        assert (row["status"], row["join_confidence"]) == ("ok", "medium")


class TestAReRecordedRow:
    @pytest.mark.parametrize("values", [_FIRST_VALUES, _SECOND_VALUES], ids=["first-values", "second-values"])
    @pytest.mark.parametrize("re_record_over", _RE_RECORD_PATHS)
    def test_copies_each_value_of_an_ok_row_into_its_own_column(
        self, fake_projects, tmp_path, monkeypatch, re_record_over, values,
    ):
        prior_row, new_row = re_record_over(fake_projects, tmp_path, monkeypatch, {"status": "ok", **values})

        assert _seven_cells(new_row) == _seven_cells(values)
        assert new_row["supersedes"] == prior_row["captured_at"]

    @pytest.mark.parametrize("re_record_over", _RE_RECORD_PATHS)
    def test_keeps_the_empty_cells_of_an_ok_row_empty(self, fake_projects, tmp_path, monkeypatch, re_record_over):
        _prior_row, new_row = re_record_over(
            fake_projects, tmp_path, monkeypatch, {"status": "ok", **_NOTHING_COLLECTED},
        )

        assert _seven_cells(new_row) == _seven_cells(_NOTHING_COLLECTED)

    @pytest.mark.parametrize("status", ["degraded_network", "degraded_rate_limit"])
    @pytest.mark.parametrize("re_record_over", _RE_RECORD_PATHS)
    def test_leaves_the_seven_empty_over_a_degraded_row(
        self, fake_projects, tmp_path, monkeypatch, re_record_over, status,
    ):
        _prior_row, new_row = re_record_over(
            fake_projects, tmp_path, monkeypatch, {"status": status, **_FIRST_VALUES},
        )

        assert _seven_cells(new_row) == _seven_cells(_NOTHING_COLLECTED)
        assert new_row["status"] == "ok"

    def test_copies_from_a_row_that_lands_after_the_first_ledger_read(self, fake_projects, tmp_path, monkeypatch):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        first_read_row = _sample_pr_cost_row(
            pr_number=1, machine=_SEEDED_MACHINE_IDENTITY, captured_at="2026-01-01T00:00:00Z", **_FIRST_VALUES,
        )
        pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [first_read_row])
        concurrent_row = _sample_pr_cost_row(
            pr_number=1, machine=_SEEDED_MACHINE_IDENTITY, captured_at="2026-01-02T00:00:00Z", **_SECOND_VALUES,
        )
        _write_ledger_row_on_lock_acquire(monkeypatch, ledger_path, concurrent_row)

        _run_record(fake_projects, pr=1, force=True)

        *_earlier_rows, new_row = _ledger_rows(ledger_path)
        assert _seven_cells(new_row) == _seven_cells(_SECOND_VALUES)
        assert new_row["supersedes"] == "2026-01-02T00:00:00Z"
