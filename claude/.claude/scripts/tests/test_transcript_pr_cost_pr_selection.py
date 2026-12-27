"""Tests for which PR a pr-cost --record run (transcript_analysis/pr_cost.py) gives a branch's row to, which PRs it
skips, and what it prints and exits with for a head branch name that several merged PRs share."""
import subprocess
from datetime import timedelta

import pytest
from transcript_analysis import pr_cost, pr_cost_ledger, review_rounds

from ._gh_lookup_helpers import _DISTINCTIVE_BRANCH, _HOST_AND_REPO, _assert_nothing_distinctive_printed
from ._pr_cost_helpers import (
    _COUNT_LINE_STEM,
    _FORCE_REFUSAL_STEM,
    _GLOB_RESCOPE_HINT,
    _NOW,
    _SEEDED_MACHINE_IDENTITY,
    _all_accounts_summary_line,
    _already_captured_line,
    _arrange_record_run,
    _cell_of,
    _enable_pr_cost,
    _fake_pr_cost_subprocess_run,
    _ledger_rows,
    _merged_pr,
    _pr_cost_args,
    _run_record,
    _sample_pr_cost_row,
    _spy_on_scans,
)
from ._pr_cost_record_helpers import (
    _SHARED_NAME_CLOSING_STEM,
    _SHARED_NAME_ROW_LINE_STEM,
    _SHARED_NAME_WARNING_STEM,
    _fail_check_on_calls,
    _fork_pr,
    _shared_name_closing_line,
    _shared_name_row_line,
    _shared_name_warning_line,
    _stub_merged_prs,
    _too_recently_merged_line,
    _write_account_session,
)
from .conftest import _two_declared_roots


def _merged_at_days_before_now(days: int) -> str:
    return (_NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


_ONE_DAY_BEFORE_NOW = _merged_at_days_before_now(1)  # inside the default 3-day as-of window
_TWO_DAYS_BEFORE_NOW = _merged_at_days_before_now(2)


def _pr_merged_at(number: int, branch: str, merged_at: str) -> dict:
    return {**_merged_pr(number, branch), "mergedAt": merged_at}


def _shared_pr_pair() -> tuple[dict, dict]:
    """PR #1 and the later-merged PR #2, both on the head name "shared"."""
    return _merged_pr(1, "shared"), _pr_merged_at(2, "shared", "2026-01-05T00:00:00Z")


def _lines_holding(printed: str, stem: str) -> list[str]:
    return [line for line in printed.splitlines() if stem in line]


class TestOneJoinablePr:
    def test_a_sweep_records_only_the_pr_it_can_still_record(self, fake_projects, tmp_path, monkeypatch, capsys):
        ledger_path = _arrange_record_run(
            fake_projects, tmp_path, monkeypatch, branches=("feature-a", "feature-b", "feature-c"),
        )
        captured_pr = _merged_pr(1, "feature-a")
        _stub_merged_prs(monkeypatch, captured_pr)
        _run_record(fake_projects)
        (captured_row,) = _ledger_rows(ledger_path)
        capsys.readouterr()
        too_recent_pr = _pr_merged_at(2, "feature-b", _ONE_DAY_BEFORE_NOW)
        _stub_merged_prs(monkeypatch, captured_pr, too_recent_pr, _merged_pr(3, "feature-c"))

        _run_record(fake_projects)

        err_lines = capsys.readouterr().err.splitlines()
        assert _already_captured_line(1) + _GLOB_RESCOPE_HINT in err_lines
        assert _too_recently_merged_line(2, refused=False) in err_lines
        first_row, new_row = _ledger_rows(ledger_path)
        assert first_row == captured_row
        assert new_row["pr_number"] == 3

    def test_a_captured_pr_target_exits_1(self, fake_projects, tmp_path, monkeypatch, capsys):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        _run_record(fake_projects)
        ledger_bytes = ledger_path.read_bytes()
        capsys.readouterr()

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        assert _already_captured_line(1) + _GLOB_RESCOPE_HINT in capsys.readouterr().err.splitlines()
        assert ledger_path.read_bytes() == ledger_bytes

    @pytest.mark.parametrize("force", [False, True], ids=["unforced", "forced"])
    def test_a_too_recent_pr_target_exits_1(self, fake_projects, tmp_path, monkeypatch, capsys, force):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        _stub_merged_prs(monkeypatch, _pr_merged_at(1, "feature-a", _ONE_DAY_BEFORE_NOW))

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1, force=force)

        assert exc_info.value.code == 1
        assert _too_recently_merged_line(1, refused=True) in capsys.readouterr().err.splitlines()
        assert not ledger_path.exists()

    def test_force_on_a_captured_pr_target_appends_a_correcting_row(self, fake_projects, tmp_path, monkeypatch):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        _run_record(fake_projects)
        (captured_row,) = _ledger_rows(ledger_path)

        _run_record(fake_projects, pr=1, force=True)

        _prior_row, correcting_row = _ledger_rows(ledger_path)
        assert correcting_row["supersedes"] == captured_row["captured_at"]

    @pytest.mark.parametrize("window_days", [0, 1])
    def test_a_pr_older_than_the_flags_as_of_window_is_recorded(
        self, fake_projects, tmp_path, monkeypatch, window_days,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        _stub_merged_prs(monkeypatch, _pr_merged_at(1, "feature-a", _TWO_DAYS_BEFORE_NOW))

        _run_record(fake_projects, asof_window_days=window_days)

        (row,) = _ledger_rows(ledger_path)
        assert row["pr_number"] == 1

    def test_all_accounts_records_only_in_the_account_that_lacks_the_prs_row(self, tmp_path, monkeypatch, capsys):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        first_ledger, second_ledger = (
            pr_cost_ledger._pr_cost_ledger_path(config_dir_override=root.parent) for root in roots
        )
        for root in roots:
            _write_account_session(root)
        _enable_pr_cost(roots[0].parent)
        _stub_merged_prs(monkeypatch, _merged_pr(1, "feature-a"))
        args = _pr_cost_args(record=True, all_accounts=True)
        pr_cost._pr_cost_report(args, _NOW, roots)
        first_ledger_bytes = first_ledger.read_bytes()
        _enable_pr_cost(roots[1].parent)
        capsys.readouterr()

        pr_cost._pr_cost_report(args, _NOW, roots)

        assert _already_captured_line(1) + _GLOB_RESCOPE_HINT in capsys.readouterr().err.splitlines()
        assert first_ledger.read_bytes() == first_ledger_bytes
        (second_row,) = _ledger_rows(second_ledger)
        assert second_row["pr_number"] == 1

    def test_a_row_from_another_machine_only_still_leads_to_a_row(self, fake_projects, tmp_path, monkeypatch):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("feature-a",))
        other_machine_row = _sample_pr_cost_row(host="github.com", repo="owner/repo", pr_number=1, machine="ci1")
        pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [other_machine_row])

        _run_record(fake_projects)

        assert [row["machine"] for row in _ledger_rows(ledger_path)] == ["ci1", _SEEDED_MACHINE_IDENTITY]

    @pytest.mark.parametrize("has_fork_pr", [False, True], ids=["alone", "sharing-its-head-with-a-fork-pr"])
    def test_a_too_recent_sole_joinable_pr_is_skipped_with_the_plain_line_and_exits_0(
        self, fake_projects, tmp_path, monkeypatch, capsys, has_fork_pr,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        fork_prs = [_fork_pr(2, "shared")] if has_fork_pr else []
        _stub_merged_prs(monkeypatch, _pr_merged_at(1, "shared", _ONE_DAY_BEFORE_NOW), *fork_prs)

        _run_record(fake_projects)

        err = capsys.readouterr().err
        assert _too_recently_merged_line(1, refused=False) in err.splitlines()
        assert _SHARED_NAME_WARNING_STEM not in err
        assert _SHARED_NAME_CLOSING_STEM not in err
        assert not ledger_path.exists()

    @pytest.mark.parametrize("has_fork_pr", [False, True], ids=["alone", "sharing-its-head-with-a-fork-pr"])
    def test_a_too_recent_sole_joinable_pr_target_is_refused_with_the_plain_line(
        self, fake_projects, tmp_path, monkeypatch, capsys, has_fork_pr,
    ):
        _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        fork_prs = [_fork_pr(2, "shared")] if has_fork_pr else []
        _stub_merged_prs(monkeypatch, _pr_merged_at(1, "shared", _ONE_DAY_BEFORE_NOW), *fork_prs)

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        err = capsys.readouterr().err
        assert _too_recently_merged_line(1, refused=True) in err.splitlines()
        assert _SHARED_NAME_WARNING_STEM not in err


class TestWhichPrOfASharedHeadNameGetsTheRow:
    @pytest.mark.parametrize(("listed_prs", "expected_pr_number"), [
        pytest.param(
            [(1, "2026-01-01T00:00:00Z"), (2, "2026-01-05T00:00:00Z")], 2, id="newer-listed-last",
        ),
        pytest.param(
            [(2, "2026-01-05T00:00:00Z"), (1, "2026-01-01T00:00:00Z")], 2, id="newer-listed-first",
        ),
        pytest.param(
            [(1, "2026-01-05T00:00:00Z"), (2, "2026-01-01T00:00:00Z")], 1, id="lower-number-merged-last",
        ),
        pytest.param(
            [(1, "2026-01-01T00:00:00Z"), (2, "2026-01-01T00:00:00Z")], 2, id="tie-higher-listed-last",
        ),
        pytest.param(
            [(2, "2026-01-01T00:00:00Z"), (1, "2026-01-01T00:00:00Z")], 2, id="tie-higher-listed-first",
        ),
    ])
    def test_the_pr_that_merged_last_gets_a_low_row_and_the_higher_number_wins_a_tie(
        self, fake_projects, tmp_path, monkeypatch, listed_prs, expected_pr_number,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, *(_pr_merged_at(number, "shared", merged_at) for number, merged_at in listed_prs))

        _run_record(fake_projects)

        (row,) = _ledger_rows(ledger_path)
        assert (row["pr_number"], row["join_confidence"]) == (expected_pr_number, "low")

    @pytest.mark.parametrize("pr", [None, 1], ids=["sweep", "targeting-the-older-pr"])
    def test_a_captured_older_pr_does_not_stop_the_newer_pr_being_recorded(
        self, fake_projects, tmp_path, monkeypatch, pr,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _run_record(fake_projects)
        _stub_merged_prs(monkeypatch, *_shared_pr_pair())

        _run_record(fake_projects, pr=pr)

        assert [row["pr_number"] for row in _ledger_rows(ledger_path)] == [1, 2]

    def test_a_target_naming_the_older_pr_records_the_newer_pr_and_names_it(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, *_shared_pr_pair())

        _run_record(fake_projects, pr=1)

        (row,) = _ledger_rows(ledger_path)
        assert row["pr_number"] == 2
        assert _shared_name_row_line(2) in capsys.readouterr().err.splitlines()

    def test_a_target_resolving_to_a_captured_pr_exits_1_without_a_round_scan(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        older_pr, newer_pr = _shared_pr_pair()
        _stub_merged_prs(monkeypatch, newer_pr)
        _run_record(fake_projects)
        ledger_bytes = ledger_path.read_bytes()
        _stub_merged_prs(monkeypatch, older_pr, newer_pr)
        spy = _spy_on_scans(monkeypatch)
        capsys.readouterr()

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        assert _already_captured_line(2) + _GLOB_RESCOPE_HINT in capsys.readouterr().err.splitlines()
        assert ledger_path.read_bytes() == ledger_bytes
        assert spy.round_scans == []


class TestTheSharedNameRowLine:
    def test_it_prints_when_the_row_is_written(self, fake_projects, tmp_path, monkeypatch, capsys):
        _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, *_shared_pr_pair())

        _run_record(fake_projects)

        assert _shared_name_row_line(2) in capsys.readouterr().err.splitlines()

    def test_it_does_not_print_for_a_captured_pr(self, fake_projects, tmp_path, monkeypatch, capsys):
        _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, *_shared_pr_pair())
        _run_record(fake_projects)
        capsys.readouterr()

        _run_record(fake_projects)

        err = capsys.readouterr().err
        assert _already_captured_line(2) + _GLOB_RESCOPE_HINT in err.splitlines()
        assert _SHARED_NAME_ROW_LINE_STEM not in err

    def test_it_does_not_print_for_a_refused_force(self, fake_projects, tmp_path, monkeypatch, capsys):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [_sample_pr_cost_row(
            pr_number=2, machine=_SEEDED_MACHINE_IDENTITY,
            review_rounds=_cell_of(review_rounds.REVIEW_ROUND_RULE, code_review=[1, 1]),
        )])
        _stub_merged_prs(monkeypatch, *_shared_pr_pair())

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=2, force=True)

        assert exc_info.value.code == 1
        err = capsys.readouterr().err
        assert _FORCE_REFUSAL_STEM in err
        assert _SHARED_NAME_ROW_LINE_STEM not in err

    def test_it_does_not_print_for_a_name_shared_only_with_a_fork_pr(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), _fork_pr(2, "shared"))

        _run_record(fake_projects)

        assert [row["pr_number"] for row in _ledger_rows(ledger_path)] == [1]
        assert _SHARED_NAME_ROW_LINE_STEM not in capsys.readouterr().err

    def test_it_does_not_print_when_the_ledger_write_is_refused(self, fake_projects, tmp_path, monkeypatch, capsys):
        _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, *_shared_pr_pair())

        def refuse_the_write(path, rows):
            raise pr_cost_ledger._PrCostLedgerParseError("refusing to write the ledger")

        monkeypatch.setattr(pr_cost_ledger, "_write_pr_cost_ledger_file", refuse_the_write)

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects)

        assert exc_info.value.code == 1
        err = capsys.readouterr().err
        assert "refusing to write the ledger" in err
        assert _SHARED_NAME_ROW_LINE_STEM not in err


class TestASharedNameWhoseNewestPrMergedTooRecently:
    @pytest.mark.parametrize("has_older_row", [False, True], ids=["no-row-on-the-name", "a-row-for-the-older-pr"])
    def test_it_warns_records_the_later_branch_and_exits_1(
        self, fake_projects, tmp_path, monkeypatch, capsys, has_older_row,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared", "zz-later"))
        older_rows = [_sample_pr_cost_row(pr_number=1, machine=_SEEDED_MACHINE_IDENTITY)] if has_older_row else []
        if older_rows:
            pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, older_rows)
        _stub_merged_prs(
            monkeypatch, _merged_pr(1, "shared"), _pr_merged_at(2, "shared", _ONE_DAY_BEFORE_NOW),
            _merged_pr(3, "zz-later"),
        )

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects)

        assert exc_info.value.code == 1
        err_lines = capsys.readouterr().err.splitlines()
        assert _shared_name_warning_line(2) in err_lines
        assert _too_recently_merged_line(2, refused=False) not in err_lines
        assert _shared_name_closing_line("PR #2") in err_lines
        assert [row["pr_number"] for row in _ledger_rows(ledger_path)] == [*(row["pr_number"] for row in older_rows), 3]

    def test_a_single_account_pr_target_exits_1_at_once(self, fake_projects, tmp_path, monkeypatch, capsys):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared",))
        _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), _pr_merged_at(2, "shared", _ONE_DAY_BEFORE_NOW))

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects, pr=1)

        assert exc_info.value.code == 1
        err = capsys.readouterr().err
        assert _shared_name_warning_line(2) in err.splitlines()
        assert _SHARED_NAME_CLOSING_STEM not in err
        assert not ledger_path.exists()

    def test_all_accounts_records_the_later_account_prints_its_summary_and_exits_1(
        self, tmp_path, monkeypatch, capsys,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        _write_account_session(roots[0], branch="shared")
        _write_account_session(roots[1], branch="feature-a")
        for root in roots:
            _enable_pr_cost(root.parent)
        _stub_merged_prs(
            monkeypatch, _merged_pr(1, "shared"), _pr_merged_at(2, "shared", _ONE_DAY_BEFORE_NOW),
            _merged_pr(3, "feature-a"),
        )

        with pytest.raises(SystemExit) as exc_info:
            pr_cost._pr_cost_report(_pr_cost_args(record=True, all_accounts=True), _NOW, roots)

        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert _all_accounts_summary_line(recorded=1, declared=2, not_opted_in=0, skipped=1) in captured.out.splitlines()
        assert _shared_name_closing_line("account-1 PR #2") in captured.err.splitlines()
        assert not (roots[0].parent / "pr-cost-ledger.tsv").exists()
        assert [row["pr_number"] for row in _ledger_rows(roots[1].parent / "pr-cost-ledger.tsv")] == [3]

    def test_an_all_accounts_pr_target_warns_only_for_the_account_with_activity_on_the_branch(
        self, tmp_path, monkeypatch, capsys,
    ):
        roots = _two_declared_roots(tmp_path, monkeypatch)
        _write_account_session(roots[0], branch="another-branch")
        _write_account_session(roots[1], branch="shared")
        for root in roots:
            _enable_pr_cost(root.parent)
        _stub_merged_prs(monkeypatch, _merged_pr(1, "shared"), _pr_merged_at(2, "shared", _ONE_DAY_BEFORE_NOW))

        with pytest.raises(SystemExit) as exc_info:
            pr_cost._pr_cost_report(_pr_cost_args(record=True, pr=2, all_accounts=True), _NOW, roots)

        assert exc_info.value.code == 1
        err = capsys.readouterr().err
        assert _lines_holding(err, _SHARED_NAME_WARNING_STEM) == [_shared_name_warning_line(2)]
        assert _shared_name_closing_line("account-2 PR #2") in err.splitlines()

    def test_the_closing_line_precedes_the_count_line_of_a_run_with_a_failed_cell(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        ledger_path = _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=("shared", "zz-later"))
        _stub_merged_prs(
            monkeypatch, _merged_pr(1, "shared"), _pr_merged_at(2, "shared", _ONE_DAY_BEFORE_NOW),
            _merged_pr(3, "zz-later"),
        )
        _fail_check_on_calls(monkeypatch, {1})

        with pytest.raises(SystemExit) as exc_info:
            _run_record(fake_projects)

        assert exc_info.value.code == 1
        *_earlier_lines, closing_line, count_line = capsys.readouterr().err.splitlines()
        assert closing_line == _shared_name_closing_line("PR #2")
        assert _COUNT_LINE_STEM in count_line
        assert [row["pr_number"] for row in _ledger_rows(ledger_path)] == [3]


class TestSharedNameLinesPrintNoRepositoryHostOrBranch:
    def test_the_row_line_the_warning_and_the_closing_line_print_only_pr_numbers(
        self, fake_projects, tmp_path, monkeypatch, capsys,
    ):
        _arrange_record_run(fake_projects, tmp_path, monkeypatch, branches=(_DISTINCTIVE_BRANCH,))
        older_pr = _merged_pr(1, _DISTINCTIVE_BRANCH)
        eligible_pr = _pr_merged_at(2, _DISTINCTIVE_BRANCH, "2026-01-05T00:00:00Z")
        monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(
            merged_prs=[older_pr, eligible_pr], **_HOST_AND_REPO,
        ))
        _run_record(fake_projects)
        too_recent_pr = _pr_merged_at(3, _DISTINCTIVE_BRANCH, _ONE_DAY_BEFORE_NOW)
        monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(
            merged_prs=[older_pr, eligible_pr, too_recent_pr], **_HOST_AND_REPO,
        ))

        with pytest.raises(SystemExit):
            _run_record(fake_projects)

        captured = capsys.readouterr()
        assert _shared_name_row_line(2) in captured.err.splitlines()
        assert _shared_name_warning_line(3) in captured.err.splitlines()
        assert _shared_name_closing_line("PR #3") in captured.err.splitlines()
        _assert_nothing_distinctive_printed(captured.out + captured.err)
