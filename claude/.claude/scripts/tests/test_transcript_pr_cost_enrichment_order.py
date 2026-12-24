"""Tests for which PRs a pr-cost --record run calls `gh pr view` for (transcript_analysis/pr_cost.py), and which it
skips before the call."""
from datetime import timedelta

import pytest
from transcript_analysis import pr_cost, pr_cost_ledger

from ._pr_cost_helpers import (
    _GLOB_RESCOPE_HINT,
    _NOW,
    _SEEDED_MACHINE_IDENTITY,
    _already_captured_line,
    _arrange_record_run,
    _enable_pr_cost,
    _ledger_rows,
    _merged_pr,
    _pr_cost_args,
    _run_record,
    _sample_pr_cost_row,
    _spy_on_scans,
)
from ._pr_cost_record_helpers import (
    _stub_merged_prs,
    _too_recently_merged_line,
    _viewed_pr_numbers,
    _write_account_session,
)
from .conftest import _two_declared_roots


def _merged_at_days_before_now(days: int) -> str:
    return (_NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


_ONE_DAY_BEFORE_NOW = _merged_at_days_before_now(1)  # inside the default 3-day as-of window
_TWO_DAYS_BEFORE_NOW = _merged_at_days_before_now(2)


class TestOneJoinablePrIsCheckedBeforeTheCall:
    def test_a_sweep_calls_only_for_the_pr_it_can_still_record(self, fake_projects, tmp_path, monkeypatch, capsys):
        ledger_path = _arrange_record_run(
            fake_projects, tmp_path, monkeypatch, branches=("feature-a", "feature-b", "feature-c"),
        )
        captured_pr = _merged_pr(1, "feature-a")
        _stub_merged_prs(monkeypatch, captured_pr)
        _run_record(fake_projects)
        (captured_row,) = _ledger_rows(ledger_path)
        capsys.readouterr()
        too_recent_pr = {**_merged_pr(2, "feature-b"), "mergedAt": _ONE_DAY_BEFORE_NOW}
        call_log = _stub_merged_prs(monkeypatch, captured_pr, too_recent_pr, _merged_pr(3, "feature-c"))

        _run_record(fake_projects)

        assert _viewed_pr_numbers(call_log) == ["3"]
        err_lines = capsys.readouterr().err.splitlines()
        assert _already_captured_line(1) + _GLOB_RESCOPE_HINT in err_lines
        assert _too_recently_merged_line(2, refused=False) in err_lines
        first_row, new_row = _ledger_rows(ledger_path)
        assert first_row == captured_row
        assert new_row["pr_number"] == 3

    def test_a_captured_pr_target_exits_1_without_a_call(self, fake_projects, tmp_path, monkeypatch, capsys):
        _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        _run_record(fake_projects)
        capsys.readouterr()
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "feature-a"))

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        assert _viewed_pr_numbers(call_log) == []
        assert _already_captured_line(1) + _GLOB_RESCOPE_HINT in capsys.readouterr().err.splitlines()

    @pytest.mark.parametrize("force", [False, True], ids=["unforced", "forced"])
    def test_a_too_recent_pr_target_exits_1_without_a_call(self, fake_projects, tmp_path, monkeypatch, capsys, force):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        call_log = _stub_merged_prs(monkeypatch, {**_merged_pr(1, "feature-a"), "mergedAt": _ONE_DAY_BEFORE_NOW})

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1, force=force)

        assert exc_info.value.code == 1
        assert _viewed_pr_numbers(call_log) == []
        assert _too_recently_merged_line(1, refused=True) in capsys.readouterr().err.splitlines()
        assert not ledger_path.exists()

    def test_force_on_a_captured_pr_target_still_calls_and_appends_a_correcting_row(
        self, fake_projects, tmp_path, monkeypatch,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        _run_record(fake_projects)
        (captured_row,) = _ledger_rows(ledger_path)
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "feature-a"))

        _run_record(fake_projects, pr=1, force=True)

        assert _viewed_pr_numbers(call_log) == ["1"]
        _prior_row, correcting_row = _ledger_rows(ledger_path)
        assert correcting_row["supersedes"] == captured_row["captured_at"]

    def test_a_pr_older_than_the_flags_as_of_window_is_fetched_and_recorded(self, fake_projects, tmp_path, monkeypatch):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        call_log = _stub_merged_prs(monkeypatch, {**_merged_pr(1, "feature-a"), "mergedAt": _TWO_DAYS_BEFORE_NOW})

        _run_record(fake_projects, asof_window_days=1)

        assert _viewed_pr_numbers(call_log) == ["1"]
        (row,) = _ledger_rows(ledger_path)
        assert row["pr_number"] == 1

    def test_all_accounts_calls_only_for_the_account_that_lacks_the_prs_row(self, tmp_path, monkeypatch, capsys):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        first_ledger, second_ledger = (
            pr_cost_ledger._pr_cost_ledger_path(config_dir_override=root.parent) for root in roots
        )
        for root in roots:
            _write_account_session(root)
        _enable_pr_cost(roots[0].parent)
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "feature-a"))
        args = _pr_cost_args(record=True, all_accounts=True)
        pr_cost._pr_cost_report(args, _NOW, roots)
        first_ledger_bytes = first_ledger.read_bytes()
        _enable_pr_cost(roots[1].parent)
        call_log.clear()
        capsys.readouterr()

        pr_cost._pr_cost_report(args, _NOW, roots)

        assert _viewed_pr_numbers(call_log) == ["1"]
        assert _already_captured_line(1) + _GLOB_RESCOPE_HINT in capsys.readouterr().err.splitlines()
        assert first_ledger.read_bytes() == first_ledger_bytes
        (second_row,) = _ledger_rows(second_ledger)
        assert second_row["pr_number"] == 1

    def test_a_row_from_another_machine_only_still_leads_to_a_call_and_a_row(self, fake_projects, tmp_path, monkeypatch):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        other_machine_row = _sample_pr_cost_row(host="github.com", repo="owner/repo", pr_number=1, machine="ci1")
        pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [other_machine_row])
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "feature-a"))

        _run_record(fake_projects)

        assert _viewed_pr_numbers(call_log) == ["1"]
        assert [row["machine"] for row in _ledger_rows(ledger_path)] == ["ci1", _SEEDED_MACHINE_IDENTITY]


class TestSharedHeadNameIsCheckedAfterTheCalls:
    def test_a_captured_first_listed_pr_does_not_stop_the_newer_pr_being_recorded(
        self, fake_projects, tmp_path, monkeypatch,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _run_record(fake_projects)
        newer_pr = {**_merged_pr(2, "shared"), "mergedAt": "2026-01-05T00:00:00Z"}
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), newer_pr)

        _run_record(fake_projects)

        assert _viewed_pr_numbers(call_log) == ["1", "2"]
        assert [row["pr_number"] for row in _ledger_rows(ledger_path)] == [1, 2]

    def test_a_target_naming_the_captured_older_pr_records_the_newer_pr_and_does_not_exit(
        self, fake_projects, tmp_path, monkeypatch,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _run_record(fake_projects)
        newer_pr = {**_merged_pr(2, "shared"), "mergedAt": "2026-01-05T00:00:00Z"}
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), newer_pr)

        _run_record(fake_projects, pr=1)

        assert _viewed_pr_numbers(call_log) == ["1", "2"]
        assert [row["pr_number"] for row in _ledger_rows(ledger_path)] == [1, 2]

    def test_a_too_recent_newest_pr_writes_no_row_for_the_older_one(self, fake_projects, tmp_path, monkeypatch, capsys):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        too_recent_pr = {**_merged_pr(2, "shared"), "mergedAt": _ONE_DAY_BEFORE_NOW}
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), too_recent_pr)

        _run_record(fake_projects)

        assert _viewed_pr_numbers(call_log) == ["1", "2"]
        assert _too_recently_merged_line(2, refused=False) in capsys.readouterr().err.splitlines()
        assert not ledger_path.exists()

    def test_a_target_resolving_to_a_too_recent_pr_exits_1_after_the_calls_and_writes_no_row(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        too_recent_pr = {**_merged_pr(2, "shared"), "mergedAt": _ONE_DAY_BEFORE_NOW}
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), too_recent_pr)

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        assert _viewed_pr_numbers(call_log) == ["1", "2"]
        assert _too_recently_merged_line(2, refused=True) in capsys.readouterr().err.splitlines()
        assert not ledger_path.exists()

    def test_a_target_resolving_to_a_captured_pr_exits_1_after_the_calls_without_a_round_scan(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        newer_pr = {**_merged_pr(2, "shared"), "mergedAt": "2026-01-05T00:00:00Z"}
        _stub_merged_prs(monkeypatch, newer_pr)
        _run_record(fake_projects)
        ledger_bytes = ledger_path.read_bytes()
        call_log = _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), newer_pr)
        spy = _spy_on_scans(monkeypatch)
        capsys.readouterr()

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        assert _viewed_pr_numbers(call_log) == ["1", "2"]
        assert _already_captured_line(2) + _GLOB_RESCOPE_HINT in capsys.readouterr().err.splitlines()
        assert ledger_path.read_bytes() == ledger_bytes
        assert spy.round_scans == []
