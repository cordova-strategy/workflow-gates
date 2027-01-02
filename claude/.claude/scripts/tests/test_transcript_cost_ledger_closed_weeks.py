"""Tests for `cost-ledger --record` writing closed ISO weeks: which weeks it targets, the cleanupPeriodDays
window (transcript_analysis/cost_ledger_closed_weeks.py), what keeps a week from getting a row, exit statuses,
and `--force WEEK`.

The account whose settings.json the run reads is tmp_path, the parent of fake_projects' projects directory.
"""
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest
from transcript_analysis import cli, corpus, cost, cost_ledger, cost_ledger_closed_weeks

from ._branch_records_helpers import requires_non_root
from ._cost_ledger_helpers import (
    _COST_LEDGER_MACHINE,
    _COST_LEDGER_RECORD_TODAY,
    _cost_ledger_row,
    _seed,
)
from ._report_args_helpers import _cost_ledger_args
from ._review_round_corpus_helpers import _expected_coverage_line, _orchestrator_spawn_record, _write_inline_reviewer
from ._second_account_helpers import _declare_second_account
from ._transcript_archive_helpers import assert_output_names_no_archive_location, spy_on_parsed_reads
from .conftest import _SYNTHETIC_MODEL, _asst, _edit_use, _hook_deny, _priced, _write_jsonl


def _turn(day: str, *, model: str = "claude-sonnet-5", tokens: int = 1_000_000) -> dict:
    """At the default model, 1M input tokens price to $2."""
    return _priced(model, input=tokens, ts=f"{day}T10:00:00.000Z")


def _malformed_turn(day: str) -> dict:
    return _priced("claude-sonnet-5", input=1_000_000, output=-1, ts=f"{day}T10:00:00.000Z")


def _session(project: Path, name: str, *records: dict) -> Path:
    path = project / f"{name}.jsonl"
    _write_jsonl(path, list(records))
    return path


def _run(today: date = _COST_LEDGER_RECORD_TODAY, *, record: bool = True, **overrides) -> int:
    try:
        cost_ledger._cost_ledger_report(_cost_ledger_args(record=record, **overrides), today)
    except SystemExit as exc:
        return exc.code
    return 0


def _rows(ledger: Path) -> list[dict]:
    return cost_ledger._parse_cost_ledger_file_text(ledger.read_text())[1]


def _weeks(ledger: Path) -> list[str]:
    return [row["week"] for row in _rows(ledger) if row["machine"] == _COST_LEDGER_MACHINE]


def _seed_row(ledger: Path, week: str, *, machine: str = _COST_LEDGER_MACHINE) -> None:
    _seed(ledger, cost_ledger._format_cost_ledger_row(_cost_ledger_row(week=week, machine=machine)))


def _write_settings(account: Path, content: str) -> None:
    (account / "settings.json").write_text(content)


def _reviewer(
    project: Path, session_id: str, tool_use_id: str, verdict: str, dispatched_at: str,
) -> list[dict]:
    """A reviewer dispatched at `dispatched_at` (YYYY-MM-DDTHH:MM)."""
    return _write_inline_reviewer(
        project, session_id, tool_use_id, verdict,
        dispatch_ts=f"{dispatched_at}:00.000Z", result_ts=f"{dispatched_at}:30.000Z",
    )


def _edits(ts: str, *paths: str) -> dict:
    return _asst("claude-sonnet-5", ts=ts, content=[_edit_use(f"edit-{ts}-{path}", path=path) for path in paths])


# Each builder writes session "victim" into week 2026-W22, whose Monday is 2026-05-25.
def _unpriced_beside_priced(project: Path) -> None:
    _session(project, "victim", _turn("2026-05-26"), _turn("2026-05-26", model=_SYNTHETIC_MODEL, tokens=300))


def _unpriced_only(project: Path) -> None:
    _session(project, "victim", _turn("2026-05-26", model=_SYNTHETIC_MODEL, tokens=300))


def _malformed_beside_priced(project: Path) -> None:
    _session(project, "victim", _turn("2026-05-26"), _malformed_turn("2026-05-26"))


def _malformed_only(project: Path) -> None:
    _session(project, "victim", _malformed_turn("2026-05-26"))


def _unreadable_reviewer(project: Path) -> None:
    dispatch = _reviewer(project, "victim", "r1", "Found 0 issues", "2026-05-26T09:00")
    _session(project, "victim", _turn("2026-05-26"), *dispatch)
    (project / "victim" / corpus.SUBAGENT_SUBDIR / "agent-r1.jsonl").chmod(0)


def _unusable_sidecar(project: Path) -> None:
    _session(project, "victim", _turn("2026-05-26"))
    sidecar_dir = project / "victim" / corpus.SUBAGENT_SUBDIR
    sidecar_dir.mkdir(parents=True)
    (sidecar_dir / "agent-x.meta.json").write_text("not json")


def _unreadable_transcript(project: Path) -> None:
    _session(project, "victim", _turn("2026-05-26"))
    _session(project, "sealed", _turn("2026-05-26")).chmod(0)


_UNPRICED_REASON = f"300 tokens on models with no price ({_SYNTHETIC_MODEL})"
_MALFORMED_REASON = "1 turns with malformed usage"
_UNREADABLE_REVIEWER_REASON = "1 reviewer transcripts that cannot be read"
_SIDECAR_REASON = "1 subagent sidecars that cannot be used"


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestClosedWeeksAreWritten:
    def test_one_run_writes_each_closed_week_its_own_figures_and_never_the_current_week(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _seed_row(cost_ledger_file, "2026-W22", machine="other1")
        _session(fake_projects, "w21", _turn("2026-05-19"), _hook_deny("worktree", ts="2026-05-19T10:00:00.000Z"))
        _session(
            fake_projects, "w22",
            _turn("2026-05-26", tokens=2_000_000),
            _hook_deny("worktree", ts="2026-05-25T00:00:00.000Z"),  # the week's first instant
            _hook_deny("require-code-review", ts="2026-05-26T10:00:00.000Z"),
            *_reviewer(fake_projects, "w22", "f1", "Found 1 issue in src/foo.py", "2026-05-26T11:00"),
            *_reviewer(fake_projects, "w22", "z1", "Found 0 issues in src/other.py", "2026-05-26T11:10"),
            _edits("2026-05-26T13:00:00.000Z", "src/foo.py"),
        )
        _session(fake_projects, "w23", _turn("2026-06-02", tokens=3_000_000))
        _session(fake_projects, "w24", _turn("2026-06-09"))

        assert _run() == 0

        written = [row for row in _rows(cost_ledger_file) if row["machine"] == _COST_LEDGER_MACHINE]
        assert [row["week"] for row in written] == ["2026-W21", "2026-W22", "2026-W23"]
        assert [row["usd"] for row in written] == [2.0, 4.0, 6.0]
        assert [row["denials"] for row in written] == [1, 2, 0]
        assert [row["reviewer_gap_pp"] for row in written] == [None, "insufficient", None]
        assert [row["note"] for row in written] == ["", "", ""]
        assert "the current week (2026-W24) is recorded after it closes" in capsys.readouterr().out

    def test_current_week_that_already_has_a_row_is_to_be_redone_with_force(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _seed_row(cost_ledger_file, "2026-W24")
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-05-26"), _turn("2026-06-02"))
        redo = "the current week (2026-W24) already has a row; once it closes, redo it with --record --force 2026-W24"

        assert _run() == 0
        assert f"cost-ledger: {redo}" in capsys.readouterr().out.splitlines()

        assert _run() == 0
        assert (
            f"cost-ledger: every closed week in the window has a row; {redo}"
        ) in capsys.readouterr().out.splitlines()


class TestTargetWeeks:
    @pytest.mark.parametrize(
        ("days_after_monday", "window_days", "expected"),
        [
            (0, 30, ["2026-W20", "2026-W21", "2026-W22", "2026-W23"]),
            (1, 30, ["2026-W20", "2026-W21", "2026-W22", "2026-W23"]),
            (2, 30, ["2026-W21", "2026-W22", "2026-W23"]),
            (3, 30, ["2026-W21", "2026-W22", "2026-W23"]),
            (4, 30, ["2026-W21", "2026-W22", "2026-W23"]),
            (5, 30, ["2026-W21", "2026-W22", "2026-W23"]),
            (6, 30, ["2026-W21", "2026-W22", "2026-W23"]),
            *[(day, 14, ["2026-W23"]) for day in range(7)],
        ],
    )
    def test_window_weeks_on_each_weekday(self, days_after_monday, window_days, expected):
        today = date(2026, 6, 8) + timedelta(days=days_after_monday)  # 2026-06-08 is the Monday of 2026-W24

        assert cost_ledger_closed_weeks._window_weeks(today, window_days) == expected

    @pytest.mark.parametrize(
        ("window_days", "expected"),
        [(30, ["2026-W51", "2026-W52", "2026-W53"]), (14, ["2026-W53"])],
    )
    def test_window_weeks_across_the_end_of_a_53_week_year(self, window_days, expected):
        assert cost_ledger_closed_weeks._window_weeks(date(2027, 1, 6), window_days) == expected

    @pytest.mark.usefixtures("cost_ledger_enabled")
    @pytest.mark.parametrize(
        ("today", "expected"),
        [
            (date(2026, 6, 9), ["2026-W20", "2026-W23"]),  # W20's Monday is 29 days old
            (date(2026, 6, 10), ["2026-W23"]),  # 30 days old
        ],
    )
    def test_default_window_stops_at_a_monday_30_days_old(self, fake_projects, cost_ledger_file, today, expected):
        _session(fake_projects, "sess", _turn("2026-05-12"), _turn("2026-06-02"))

        assert _run(today) == 0

        assert _weeks(cost_ledger_file) == expected

    @pytest.mark.usefixtures("cost_ledger_enabled")
    def test_setting_of_14_records_only_last_week(self, fake_projects, cost_ledger_file, tmp_path):
        _write_settings(tmp_path, '{"cleanupPeriodDays": 14}')
        _session(fake_projects, "sess", _turn("2026-05-26"), _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestRetentionSetting:
    @pytest.mark.parametrize("lowered_account", ["account-1", "account-2"])
    def test_lower_setting_in_either_account_narrows_the_window(
        self, fake_projects, cost_ledger_file, tmp_path, monkeypatch, lowered_account,
    ):
        second_account = _declare_second_account(tmp_path, monkeypatch, "z-account")
        lowered_dir = tmp_path if lowered_account == "account-1" else second_account
        _write_settings(lowered_dir, '{"cleanupPeriodDays": 14}')
        _session(fake_projects, "sess", _turn("2026-05-26"), _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]

    def test_setting_above_30_does_not_widen_the_window(self, fake_projects, cost_ledger_file, tmp_path):
        _write_settings(tmp_path, '{"cleanupPeriodDays": 365}')
        _session(fake_projects, "sess", _turn("2026-05-12"), _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]

    @pytest.mark.parametrize("content", [None, '{"model": "opus"}'], ids=["no-file", "no-key"])
    def test_missing_file_or_key_means_30_and_says_nothing(
        self, fake_projects, cost_ledger_file, tmp_path, capsys, content,
    ):
        if content is not None:
            _write_settings(tmp_path, content)
        _session(fake_projects, "sess", _turn("2026-05-12"))

        assert _run(date(2026, 6, 9)) == 0

        assert _weeks(cost_ledger_file) == ["2026-W20"]
        assert "settings" not in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("content", "problem"),
        [
            ("not json", "settings.json is not valid JSON"),
            ("[14]", "settings.json is not a JSON object"),
            ('{"cleanupPeriodDays": true}', "cleanupPeriodDays in settings.json is not a positive whole number"),
            ('{"cleanupPeriodDays": 0}', "cleanupPeriodDays in settings.json is not a positive whole number"),
            ('{"cleanupPeriodDays": -1}', "cleanupPeriodDays in settings.json is not a positive whole number"),
            ('{"cleanupPeriodDays": "30"}', "cleanupPeriodDays in settings.json is not a positive whole number"),
        ],
        ids=["invalid-json", "not-an-object", "boolean", "zero", "negative", "string"],
    )
    def test_unusable_setting_exits_1_and_writes_nothing(
        self, fake_projects, cost_ledger_file, tmp_path, capsys, content, problem,
    ):
        _write_settings(tmp_path, content)
        _session(fake_projects, "sess", _turn("2026-06-02"))
        before = cost_ledger_file.read_text()

        assert _run() == 1

        assert cost_ledger_file.read_text() == before
        err = capsys.readouterr().err
        assert f"cost-ledger: account-1: {problem}; nothing recorded" in err
        assert_output_names_no_archive_location(err, tmp_path)

    @requires_non_root
    def test_unreadable_settings_file_exits_1_and_writes_nothing(
        self, fake_projects, cost_ledger_file, tmp_path, capsys,
    ):
        _write_settings(tmp_path, "{}")
        (tmp_path / "settings.json").chmod(0)
        _session(fake_projects, "sess", _turn("2026-06-02"))
        before = cost_ledger_file.read_text()

        assert _run() == 1

        assert cost_ledger_file.read_text() == before
        err = capsys.readouterr().err
        assert "cost-ledger: account-1: settings.json cannot be read" in err
        assert_output_names_no_archive_location(err, tmp_path)

    def test_setting_of_13_in_the_second_account_refuses_before_any_scan(
        self, fake_projects, cost_ledger_file, tmp_path, monkeypatch, capsys,
    ):
        # "z-account" sorts after the first account's projects/, so it is account-2.
        _write_settings(_declare_second_account(tmp_path, monkeypatch, "z-account"), '{"cleanupPeriodDays": 13}')
        _session(fake_projects, "sess", _turn("2026-06-02"))
        before = cost_ledger_file.read_text()
        parsed_reads = spy_on_parsed_reads(monkeypatch)

        assert _run() == 1

        assert parsed_reads == []
        assert cost_ledger_file.read_text() == before
        err = capsys.readouterr().err
        assert "cost-ledger: account-2: cleanupPeriodDays is 13" in err
        assert "Weeks closed before a raise can be recorded short" in err
        assert_output_names_no_archive_location(err, tmp_path)

    def test_setting_of_14_shortens_a_held_back_weeks_last_day_and_what_force_takes(
        self, fake_projects, cost_ledger_file, tmp_path, capsys,
    ):
        _write_settings(tmp_path, '{"cleanupPeriodDays": 14}')
        _session(
            fake_projects, "sess", _turn("2026-05-26"), _turn("2026-06-02", model=_SYNTHETIC_MODEL, tokens=300),
        )
        before = cost_ledger_file.read_text()

        assert _run() == 1
        assert (
            f"cost-ledger: 2026-W23: not recorded: {_UNPRICED_REASON}. It can be recorded until 2026-06-14 (UTC)."
            " See docs/cost-ledger.md"
        ) in capsys.readouterr().err.splitlines()

        assert _run(force="2026-W22") == 1
        assert "cost-ledger: --force: 2026-W22 is too old to record; nothing changed." in capsys.readouterr().err
        assert cost_ledger_file.read_text() == before

    @requires_non_root
    def test_setting_of_14_shortens_the_last_day_named_for_unread_input(
        self, fake_projects, cost_ledger_file, tmp_path, capsys,
    ):
        _write_settings(tmp_path, '{"cleanupPeriodDays": 14}')
        _session(fake_projects, "sealed", _turn("2026-06-02")).chmod(0)

        assert _run() == 1

        assert "The oldest week to record, 2026-W23, can be recorded until 2026-06-14 (UTC)." in capsys.readouterr().err


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestRepeatedAndRacingRuns:
    def test_run_with_nothing_left_to_record_reads_no_transcript(
        self, fake_projects, cost_ledger_file, monkeypatch, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-05-26"), _turn("2026-06-02"))
        assert _run() == 0
        recorded = cost_ledger_file.read_text()
        capsys.readouterr()
        parsed_reads = spy_on_parsed_reads(monkeypatch)

        assert _run() == 0

        assert parsed_reads == []
        assert cost_ledger_file.read_text() == recorded
        out = capsys.readouterr().out
        assert "every closed week in the window has a row" in out
        assert "the current week (2026-W24) is recorded after it closes" in out

        # Positive control: the same spy records reads once a week has no row.
        cost_ledger_file.write_text("".join(
            line for line in recorded.splitlines(keepends=True) if "2026-W22" not in line
        ))
        assert _run() == 0
        assert parsed_reads != []
        assert sorted(_weeks(cost_ledger_file)) == ["2026-W21", "2026-W22", "2026-W23"]

    def test_two_racing_runs_leave_one_row_per_week_and_both_exit_0(
        self, fake_projects, cost_ledger_file, monkeypatch,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-05-26"), _turn("2026-06-02"))
        # Both runs have read the ledger and scanned before either takes the lock. The timeout only ends a hung test.
        both_at_the_lock = threading.Barrier(2, timeout=30)
        real_acquire = cost_ledger._acquire_cost_ledger_lock

        def _acquire_after_both_arrive(lock_f):
            both_at_the_lock.wait()
            real_acquire(lock_f)

        monkeypatch.setattr(cost_ledger, "_acquire_cost_ledger_lock", _acquire_after_both_arrive)
        exit_codes: list[int | None] = [None, None]

        def _run_into(i: int) -> None:
            exit_codes[i] = _run()

        threads = [threading.Thread(target=_run_into, args=(i,)) for i in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert exit_codes == [0, 0]
        assert _weeks(cost_ledger_file) == ["2026-W21", "2026-W22", "2026-W23"]

    def test_keeps_a_ledger_change_made_between_the_first_read_and_the_lock(
        self, fake_projects, cost_ledger_file, monkeypatch,
    ):
        _seed(cost_ledger_file, _HAND_EDITED_ROW)
        _session(fake_projects, "sess", _turn("2026-05-26"))
        real_compute = cost.compute_cost_trend_data

        def _compute_then_change_the_ledger(session_iter):
            result = real_compute(session_iter)
            cost_ledger_file.write_text(cost_ledger_file.read_text().replace("typed note", "typed during the scan"))
            _seed(cost_ledger_file, cost_ledger._format_cost_ledger_row(
                _cost_ledger_row(week="2026-W22", machine="other1", note="from other1"),
            ))
            return result

        monkeypatch.setattr(cost, "compute_cost_trend_data", _compute_then_change_the_ledger)

        assert _run() == 0

        assert [(row["week"], row["machine"], row["note"]) for row in _rows(cost_ledger_file)] == [
            ("2026-W23", _COST_LEDGER_MACHINE, "typed during the scan"),
            ("2026-W22", "other1", "from other1"),
            ("2026-W22", _COST_LEDGER_MACHINE, ""),
        ]


def _unread_line(kind: str) -> str:
    return (
        f"cost-ledger: nothing recorded: {kind} could not be read. The oldest week to record, 2026-W21,"
        " can be recorded until 2026-06-16 (UTC). See docs/cost-ledger.md."
    )


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestUnreadInput:
    def _assert_run_refuses(self, ledger: Path, tmp_path: Path, capsys, kind: str) -> None:
        before = ledger.read_text()

        assert _run() == 1

        assert ledger.read_text() == before
        err = capsys.readouterr().err
        assert _unread_line(kind) in err
        assert_output_names_no_archive_location(err, tmp_path)

    @requires_non_root
    def test_unreadable_transcript_keeps_every_week_until_it_reads(
        self, fake_projects, cost_ledger_file, tmp_path, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-06-02"))
        sealed = _session(fake_projects, "sealed", _turn("2026-06-02"))
        sealed.chmod(0)

        self._assert_run_refuses(cost_ledger_file, tmp_path, capsys, "a transcript")

        sealed.chmod(0o600)
        assert _run() == 0
        assert _weeks(cost_ledger_file) == ["2026-W21", "2026-W23"]

    @requires_non_root
    def test_unreadable_project_directory_keeps_every_week_until_it_reads(
        self, fake_projects, cost_ledger_file, tmp_path, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-06-02"))
        sealed = fake_projects.parent / "-home-user-sealed"
        sealed.mkdir()
        _session(sealed, "other", _turn("2026-06-02"))
        sealed.chmod(0)
        try:
            self._assert_run_refuses(cost_ledger_file, tmp_path, capsys, "a project directory")
        finally:
            sealed.chmod(0o700)

        assert _run() == 0
        assert _weeks(cost_ledger_file) == ["2026-W21", "2026-W23"]

    @requires_non_root
    def test_unlistable_account_directory_keeps_every_week(
        self, fake_projects, cost_ledger_file, tmp_path, monkeypatch, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-06-02"))
        projects = _declare_second_account(tmp_path, monkeypatch, "z-account") / "projects"
        projects.chmod(0)
        try:
            self._assert_run_refuses(cost_ledger_file, tmp_path, capsys, "a projects/ directory")
        finally:
            projects.chmod(0o700)

    @requires_non_root
    def test_project_directory_that_cannot_be_resolved_keeps_every_week(
        self, fake_projects, cost_ledger_file, tmp_path, monkeypatch, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-06-02"))
        projects = _declare_second_account(tmp_path, monkeypatch, "z-account") / "projects"
        sealed_ancestor = tmp_path / "sealed-ancestor"
        (sealed_ancestor / "target").mkdir(parents=True)
        (projects / "-home-user-linked").symlink_to(sealed_ancestor / "target")
        sealed_ancestor.chmod(0)
        try:
            self._assert_run_refuses(cost_ledger_file, tmp_path, capsys, "a project directory")
        finally:
            sealed_ancestor.chmod(0o700)

    @requires_non_root
    def test_transcript_that_fails_only_in_a_later_scan_keeps_every_week(
        self, fake_projects, cost_ledger_file, tmp_path, monkeypatch, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-06-02"))
        vanishing = _session(fake_projects, "vanishing", _turn("2026-06-02"))
        real_compute = cost.compute_cost_trend_data

        def _compute_then_seal(session_iter):
            result = real_compute(session_iter)
            vanishing.chmod(0)
            return result

        monkeypatch.setattr(cost, "compute_cost_trend_data", _compute_then_seal)

        self._assert_run_refuses(cost_ledger_file, tmp_path, capsys, "a transcript")

    def test_transcript_of_only_damaged_lines_does_not_keep_the_week(self, fake_projects, cost_ledger_file):
        _session(fake_projects, "sess", _turn("2026-06-02"))
        (fake_projects / "damaged.jsonl").write_text("{not json\nstill not\n")

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestKeptBackWeeks:
    @pytest.mark.parametrize(
        ("build_victim", "reason"),
        [
            pytest.param(_unpriced_beside_priced, _UNPRICED_REASON, id="unpriced"),
            pytest.param(_unpriced_only, _UNPRICED_REASON, id="unpriced-only"),
            pytest.param(_malformed_beside_priced, _MALFORMED_REASON, id="malformed"),
            pytest.param(_malformed_only, _MALFORMED_REASON, id="malformed-only"),
            pytest.param(
                _unreadable_reviewer, _UNREADABLE_REVIEWER_REASON, id="unreadable-reviewer",
                marks=requires_non_root,
            ),
            pytest.param(_unusable_sidecar, _SIDECAR_REASON, id="unusable-sidecar"),
        ],
    )
    def test_week_with_something_missing_gets_no_row_and_the_other_weeks_do(
        self, fake_projects, cost_ledger_file, capsys, build_victim, reason,
    ):
        _session(fake_projects, "sess-w21", _turn("2026-05-19"))
        _session(fake_projects, "sess-w23", _turn("2026-06-02"))
        build_victim(fake_projects)

        assert _run() == 1

        assert _weeks(cost_ledger_file) == ["2026-W21", "2026-W23"]
        err = capsys.readouterr().err
        assert (
            f"cost-ledger: 2026-W22: not recorded: {reason}. It can be recorded until 2026-06-23 (UTC)."
            " See docs/cost-ledger.md"
        ) in err.splitlines()
        assert "reviewer transcripts not found" not in err

    def test_unpriced_model_id_is_printed_as_bounded_printable_ascii(self, fake_projects, cost_ledger_file, capsys):
        # A C0 control, a C1 control and a format character, all ahead of the 100-character cut.
        model = "unpriced-\x1b\x9b\u202e" + "a" * 100
        _session(fake_projects, "sess", _turn("2026-06-02", model=model, tokens=300))

        assert _run() == 1

        assert (
            f"cost-ledger: 2026-W23: not recorded: 300 tokens on models with no price (unpriced-{'a' * 91})."
            " It can be recorded until 2026-06-30 (UTC). See docs/cost-ledger.md"
        ) in capsys.readouterr().err.splitlines()

    def test_reviewer_sidecar_with_no_transcript_keeps_nothing_back(self, fake_projects, cost_ledger_file, capsys):
        dispatch = _reviewer(fake_projects, "sess", "r1", "Found 0 issues", "2026-06-02T09:00")
        _session(fake_projects, "sess", _turn("2026-06-02"), *dispatch)
        (fake_projects / "sess" / corpus.SUBAGENT_SUBDIR / "agent-r1.jsonl").unlink()

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]
        assert (
            "cost-ledger: 2026-W23: 1 reviewer transcripts not found; there is nothing to repair"
        ) in capsys.readouterr().err.splitlines()

    @pytest.mark.parametrize(
        "middle_week_records",
        [[], [_turn("2026-05-26", model=_SYNTHETIC_MODEL, tokens=0)]],
        ids=["no-turns", "only-zero-token-records"],
    )
    def test_quiet_week_gets_no_row_and_is_not_an_error(
        self, fake_projects, cost_ledger_file, middle_week_records,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"), *middle_week_records, _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W21", "2026-W23"]

    def test_zero_token_record_does_not_keep_a_priced_week_back(self, fake_projects, cost_ledger_file):
        _session(
            fake_projects, "sess", _turn("2026-06-02"), _turn("2026-06-02", model=_SYNTHETIC_MODEL, tokens=0),
        )

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestReviewerScanPerWeek:
    def test_each_week_of_a_session_prints_its_own_coverage_counts_and_is_written(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _session(
            fake_projects, "sess",
            _turn("2026-05-26"),
            _orchestrator_spawn_record("u1", ts="2026-05-26T11:00:00.000Z"),
            _turn("2026-06-02"),
            _orchestrator_spawn_record("u2", ts="2026-06-02T11:00:00.000Z"),
            _orchestrator_spawn_record("u3", ts="2026-06-02T12:00:00.000Z"),
        )

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W22", "2026-W23"]
        err_lines = capsys.readouterr().err.splitlines()
        assert f"cost-ledger: 2026-W22: {_expected_coverage_line(0, 1, 0)}" in err_lines
        assert f"cost-ledger: 2026-W23: {_expected_coverage_line(0, 2, 0)}" in err_lines

    @pytest.mark.parametrize(
        ("edited_at", "expected_gap"),
        [("2026-06-07T23:30:00.000Z", "insufficient"), ("2026-06-08T00:10:00.000Z", None)],
        ids=["inside-the-week", "after-the-week"],
    )
    def test_edit_counts_toward_a_weeks_gap_only_when_made_inside_it(
        self, fake_projects, cost_ledger_file, edited_at, expected_gap,
    ):
        _session(
            fake_projects, "sess",
            _turn("2026-06-07"),
            *_reviewer(fake_projects, "sess", "f1", "Found 1 issue in src/foo.py", "2026-06-07T23:00"),
            *_reviewer(fake_projects, "sess", "z1", "Found 0 issues in src/other.py", "2026-06-07T23:10"),
            _edits(edited_at, "src/foo.py"),
        )

        assert _run() == 0

        assert [row["reviewer_gap_pp"] for row in _rows(cost_ledger_file)] == [expected_gap]


def _lost_line(week: str) -> str:
    return f"cost-ledger: {week}: lost: it has turns and no row, and is too old to record. See docs/cost-ledger.md"


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestLostWeeks:
    def test_too_old_week_older_than_the_newest_row_is_not_an_error(self, fake_projects, cost_ledger_file):
        _seed_row(cost_ledger_file, "2026-W20")
        _session(fake_projects, "sess", _turn("2026-05-05"), _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W20", "2026-W23"]

    def test_too_old_week_newer_than_this_machines_newest_row_fails_the_run_once(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _seed_row(cost_ledger_file, "2026-W18")
        _seed_row(cost_ledger_file, "2026-W20", machine="other1")
        # W18 has this machine's row, W20 only a zero-token record, and W21 is still inside the window.
        _session(
            fake_projects, "sess",
            _turn("2026-04-28"), _turn("2026-05-05"), _turn("2026-05-12", model=_SYNTHETIC_MODEL, tokens=0),
            _turn("2026-05-19"), _turn("2026-06-02"),
        )

        assert _run() == 1

        err_lines = capsys.readouterr().err.splitlines()
        assert [line for line in err_lines if ": lost:" in line] == [_lost_line("2026-W19")]
        assert _weeks(cost_ledger_file) == ["2026-W18", "2026-W21", "2026-W23"]
        assert _run() == 0

    @pytest.mark.parametrize("lost_record", [
        pytest.param(_turn("2026-05-05", model=_SYNTHETIC_MODEL, tokens=300), id="unpriced-only"),
        pytest.param(_malformed_turn("2026-05-05"), id="malformed-only"),
    ])
    def test_too_old_week_with_only_uncounted_turns_is_lost_too(
        self, fake_projects, cost_ledger_file, capsys, lost_record,
    ):
        _seed_row(cost_ledger_file, "2026-W18")
        _session(fake_projects, "sess", lost_record, _turn("2026-06-02"))

        assert _run() == 1

        assert _lost_line("2026-W19") in capsys.readouterr().err.splitlines()

    def test_lost_week_keeps_failing_runs_while_every_target_week_is_quiet(
        self, fake_projects, cost_ledger_file,
    ):
        _seed_row(cost_ledger_file, "2026-W18")
        _session(fake_projects, "sess", _turn("2026-05-05"))
        before = cost_ledger_file.read_text()

        assert _run() == 1
        assert _run() == 1

        assert cost_ledger_file.read_text() == before

    def test_no_week_is_lost_while_this_machine_has_no_row(self, fake_projects, cost_ledger_file):
        _session(fake_projects, "sess", _turn("2026-05-05"), _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestNewestActivity:
    def test_quiet_current_week_does_not_stop_the_closed_weeks(self, fake_projects, cost_ledger_file):
        _session(fake_projects, "sess", _turn("2026-06-02"))

        assert _run() == 0

        assert _weeks(cost_ledger_file) == ["2026-W23"]

    def test_activity_only_in_the_current_week_writes_nothing_and_succeeds(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-06-09"))
        before = cost_ledger_file.read_text()

        assert _run() == 0

        assert cost_ledger_file.read_text() == before
        assert "is recorded after it closes" in capsys.readouterr().out

    def test_activity_later_than_the_clock_writes_nothing(self, fake_projects, cost_ledger_file, capsys):
        _session(fake_projects, "sess", _turn("2026-06-02"), _turn("2026-06-16"))
        before = cost_ledger_file.read_text()

        assert _run() == 1

        assert cost_ledger_file.read_text() == before
        assert "clock skew detected" in capsys.readouterr().err

    def test_scope_with_no_turns_exits_1(self, fake_projects, cost_ledger_file, capsys):
        assert _run() == 1

        assert "cost-ledger: no turns found in scope" in capsys.readouterr().err


# A row as a person might leave it: the figures parse but are not in the form --record writes.
_HAND_EDITED_ROW = f"| 2026-W23 | {_COST_LEDGER_MACHINE} | 2026-08-02 | 1 | 5% | 5.0% | 5.0% | 2 |  | typed note |"


@pytest.mark.usefixtures("cost_ledger_enabled")
class TestForceOneWeek:
    def test_replaces_only_the_named_row_and_prints_the_old_line_as_it_stood(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _seed_row(cost_ledger_file, "2026-W23", machine="other1")
        other_row = _rows(cost_ledger_file)[0]
        _seed(cost_ledger_file, "", _HAND_EDITED_ROW)
        _session(fake_projects, "sess", _turn("2026-05-26"), _turn("2026-06-02"))

        assert _run(force="2026-W23") == 0

        assert _HAND_EDITED_ROW in capsys.readouterr().out.splitlines()
        first, second = _rows(cost_ledger_file)
        assert first == other_row
        assert (second["week"], second["usd"], second["note"]) == ("2026-W23", 2.0, "typed note")

    def test_replaces_a_row_when_every_closed_week_already_has_one(self, fake_projects, cost_ledger_file):
        _session(fake_projects, "sess", _turn("2026-05-19"), _turn("2026-05-26"), _turn("2026-06-02"))
        assert _run() == 0
        _session(
            fake_projects, "sess",
            _turn("2026-05-19"), _turn("2026-05-26", tokens=3_000_000), _turn("2026-06-02"),
        )

        assert _run(force="2026-W22") == 0

        assert [(row["week"], row["usd"]) for row in _rows(cost_ledger_file)] == [
            ("2026-W21", 2.0), ("2026-W22", 6.0), ("2026-W23", 2.0),
        ]

    def test_keeps_a_note_typed_into_the_old_row_during_the_scan(
        self, fake_projects, cost_ledger_file, monkeypatch, capsys,
    ):
        _seed(cost_ledger_file, _HAND_EDITED_ROW)
        _session(fake_projects, "sess", _turn("2026-06-02"))
        real_compute = cost.compute_cost_trend_data

        def _compute_then_type_a_note(session_iter):
            result = real_compute(session_iter)
            cost_ledger_file.write_text(cost_ledger_file.read_text().replace("typed note", "typed during the scan"))
            return result

        monkeypatch.setattr(cost, "compute_cost_trend_data", _compute_then_type_a_note)

        assert _run(force="2026-W23") == 0

        assert [row["note"] for row in _rows(cost_ledger_file)] == ["typed during the scan"]
        printed = capsys.readouterr().out.splitlines()
        assert _HAND_EDITED_ROW.replace("typed note", "typed during the scan") in printed

    def test_adds_the_row_for_the_oldest_week_in_the_window_when_this_machine_has_none(
        self, fake_projects, cost_ledger_file, capsys,
    ):
        _session(fake_projects, "sess", _turn("2026-05-19"))

        assert _run(force="2026-W21") == 0

        assert _weeks(cost_ledger_file) == ["2026-W21"]
        assert "replacing this row" not in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("build_victim", "reason"),
        [
            pytest.param(
                _unreadable_transcript, "a transcript could not be read", id="unreadable-transcript",
                marks=requires_non_root,
            ),
            pytest.param(
                _unreadable_reviewer, _UNREADABLE_REVIEWER_REASON, id="unreadable-reviewer",
                marks=requires_non_root,
            ),
            pytest.param(_unusable_sidecar, _SIDECAR_REASON, id="unusable-sidecar"),
            pytest.param(_unpriced_beside_priced, _UNPRICED_REASON, id="unpriced"),
            pytest.param(_malformed_beside_priced, _MALFORMED_REASON, id="malformed"),
        ],
    )
    def test_writes_the_week_and_says_what_is_missing(
        self, fake_projects, cost_ledger_file, capsys, build_victim, reason,
    ):
        build_victim(fake_projects)

        assert _run(force="2026-W22") == 0

        assert [(row["week"], row["usd"]) for row in _rows(cost_ledger_file)] == [("2026-W22", 2.0)]
        assert (
            f"cost-ledger: 2026-W22: recorded with data missing: {reason}"
        ) in capsys.readouterr().err.splitlines()

    @requires_non_root
    @pytest.mark.parametrize("readable_days", [["2026-06-02"], []], ids=["another-week-read", "nothing-read"])
    def test_week_whose_only_transcript_is_unread_is_refused_as_unread_not_as_quiet(
        self, fake_projects, cost_ledger_file, capsys, readable_days,
    ):
        for day in readable_days:
            _session(fake_projects, "readable", _turn(day))
        _session(fake_projects, "sealed", _turn("2026-05-26")).chmod(0)
        before = cost_ledger_file.read_text()

        assert _run(force="2026-W22") == 1

        assert cost_ledger_file.read_text() == before
        assert (
            "cost-ledger: --force: 2026-W22 has no priced turns in what was read, and a transcript could not be"
            " read; nothing changed."
        ) in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("week", "record", "message"),
        [
            ("2026-W24", True, "2026-W24 is not closed yet"),
            ("2026-W20", True, "2026-W20 is too old to record"),
            ("2026-23", True, "(expected YYYY-Www)"),
            ("", True, "(expected YYYY-Www)"),
            ("2026-W22", True, "2026-W22 has no priced turns"),
            ("2026-W23", False, "--force needs --record"),
        ],
        ids=["open", "too-old", "malformed", "empty", "unpriced", "without-record"],
    )
    def test_refuses_and_leaves_the_ledger_as_it_was(
        self, fake_projects, cost_ledger_file, capsys, week, record, message,
    ):
        for seeded_week in ("2026-W20", "2026-W22", "2026-W23", "2026-W24"):
            _seed_row(cost_ledger_file, seeded_week)
        _session(
            fake_projects, "sess",
            _turn("2026-05-12"), _turn("2026-05-26", model=_SYNTHETIC_MODEL, tokens=300),
            _turn("2026-06-02"), _turn("2026-06-09"),
        )
        before = cost_ledger_file.read_text()

        assert _run(force=week, record=record) == 1

        assert cost_ledger_file.read_text() == before
        assert message in capsys.readouterr().err


class TestFlags:
    @pytest.mark.parametrize(
        "argv",
        [["cost-ledger", "--record", "--force"], ["cost-ledger", "--record", "--note", "x"]],
        ids=["force-without-a-week", "removed-note-flag"],
    )
    def test_parser_refuses(self, argv):
        with pytest.raises(SystemExit) as exc_info:
            cli.build_parser().parse_args(argv)

        assert exc_info.value.code == 2

    def test_parser_takes_the_week_that_force_names(self):
        assert cli.build_parser().parse_args(["cost-ledger", "--record", "--force", "2026-W23"]).force == "2026-W23"

    def test_ledger_with_hand_typed_notes_still_reads(self, fake_projects, cost_ledger_file, capsys):
        _seed(cost_ledger_file, _HAND_EDITED_ROW)

        assert _run(record=False) == 0

        assert "typed note" in capsys.readouterr().out

    @pytest.mark.usefixtures("cost_ledger_enabled")
    def test_malformed_ledger_exits_1_before_any_scan(self, fake_projects, cost_ledger_file, monkeypatch, capsys):
        _seed(cost_ledger_file, "not a table row")
        _session(fake_projects, "sess", _turn("2026-06-02"))
        parsed_reads = spy_on_parsed_reads(monkeypatch)

        assert _run() == 1

        assert parsed_reads == []
        assert "malformed table row" in capsys.readouterr().err

    @pytest.mark.usefixtures("cost_ledger_enabled")
    def test_record_refuses_a_projects_pattern_spanning_directory_levels_and_read_mode_takes_it(
        self, fake_projects, cost_ledger_file,
    ):
        _session(fake_projects, "sess", _turn("2026-06-02"))
        before = cost_ledger_file.read_text()

        assert _run(projects="*/*") == 2

        assert cost_ledger_file.read_text() == before
        assert _run(record=False, projects="*/*") == 0

    @pytest.mark.usefixtures("cost_ledger_enabled")
    def test_record_under_a_projects_pattern_leaves_other_projects_out_of_the_row(
        self, fake_projects, cost_ledger_file,
    ):
        other_project = fake_projects.parent / "-home-user-otherrepo"
        other_project.mkdir()
        _session(fake_projects, "sess", _turn("2026-06-02"))
        _session(other_project, "sess", _turn("2026-06-02", tokens=3_000_000))

        assert _run(projects=fake_projects.name) == 0

        assert [(row["week"], row["usd"]) for row in _rows(cost_ledger_file)] == [("2026-W23", 2.0)]
