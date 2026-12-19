"""period-cost's archive seam: archived spend is priced, never moves the coverage date, and fires the warning alone."""
import pytest
from transcript_analysis import period_cost

from ._period_cost_helpers import (
    _hand_priced,
    _install_fake,
    _lines_for,
    _parsed_rows,
    _run_report,
    _window,
    _write_session,
)
from ._transcript_archive_helpers import (
    assert_output_names_no_archive_location,
    build_archive_home,
    coverage_note_text,
    coverage_warning_text,
    make_config_dir,
    write_archive_file,
)

_LIVE_SLUG = "-home-user-liverepo"
_UNLINKED_ROW = ("Other", "Work not linked to a repository", "", "$1.00", "")


@pytest.fixture()
def live_account(tmp_path):
    """The fixture account's config dir, whose `projects/` holds no session yet."""
    projects = period_cost._projects_root()
    projects.mkdir(parents=True)
    return projects.parent


def _record_dated(timestamp: str) -> dict:
    return {**_hand_priced(1, 1, day=15, cwd=None), "timestamp": timestamp}


def _assert_nothing_names_the_archive(report, notices, capsys, tmp_path, config_dir) -> None:
    printed = capsys.readouterr()
    assert_output_names_no_archive_location(
        "\n".join([report, *notices, printed.out, printed.err]), tmp_path, config_dir,
    )


class TestPeriodCostArchive:
    def test_an_archived_record_before_the_window_leaves_the_coverage_date_at_the_earliest_live_record(
        self, tmp_path, monkeypatch, capsys, live_account,
    ):
        home = build_archive_home(tmp_path, monkeypatch)
        _write_session(live_account / "projects", _LIVE_SLUG, [_hand_priced(1, 1, day=15, cwd=None)], "live-session")
        write_archive_file(
            home, live_account, f"{_LIVE_SLUG}/archived-session.jsonl", [_record_dated("2026-08-20T10:00:00.000Z")],
        )
        _install_fake(monkeypatch, origins_by_dir={}, pr_lists_by_repo={})

        report, notices = _run_report()

        assert _lines_for(notices, "COVERAGE WARNING") == [coverage_warning_text("2026-09-15")]
        assert coverage_note_text("2026-09-15") in report.splitlines()
        assert any("project directories: 1; transcripts: 2;" in line for line in _lines_for(notices, "SCOPE"))
        assert _parsed_rows(report) == {"Repository not determined": [_UNLINKED_ROW]}
        assert "*Total: $1.00*" in report.splitlines()
        _assert_nothing_names_the_archive(report, notices, capsys, tmp_path, live_account)

    @pytest.mark.parametrize(
        ("until", "warning_date"), [("2026-09-10", "2026-09-11"), ("2026-09-14", "2026-09-15")], ids=["one-day", "five-days"],
    )
    def test_an_account_with_no_live_dated_record_and_an_archived_record_in_the_window_warns_from_the_day_after_until(
        self, tmp_path, monkeypatch, capsys, live_account, until, warning_date,
    ):
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, live_account, f"{_LIVE_SLUG}/archived-session.jsonl", [_hand_priced(1, 1, day=10, cwd=None)])
        _install_fake(monkeypatch, origins_by_dir={}, pr_lists_by_repo={})

        report, notices = _run_report(window=_window("2026-09-10", until))

        assert _lines_for(notices, "COVERAGE WARNING") == [coverage_warning_text(warning_date)]
        assert coverage_note_text(warning_date) in report.splitlines()
        assert _parsed_rows(report) == {"Repository not determined": [_UNLINKED_ROW]}
        assert "*Total: $1.00*" in report.splitlines()
        _assert_nothing_names_the_archive(report, notices, capsys, tmp_path, live_account)

    def test_a_live_link_into_the_archive_of_an_account_that_is_not_scanned_is_dropped_and_counted_as_a_read_failure(
        self, tmp_path, monkeypatch, live_account,
    ):
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, live_account, f"{_LIVE_SLUG}/scanned-session.jsonl", [_hand_priced(1, 1, day=15, cwd=None)])
        unscanned_config_dir = make_config_dir(tmp_path, "unscanned_config")
        unscanned_session = write_archive_file(
            home, unscanned_config_dir, f"{_LIVE_SLUG}/unscanned-session.jsonl", [_hand_priced(2, 5, day=15, cwd=None)],
        )
        (live_account / "projects" / "links-into-unscanned").mkdir()
        (live_account / "projects" / "links-into-unscanned" / "link.jsonl").symlink_to(unscanned_session)
        _install_fake(monkeypatch, origins_by_dir={}, pr_lists_by_repo={})

        report, notices = _run_report()

        assert _lines_for(notices, "SCOPE")[1].startswith("project directories: 1; transcripts: 1; read failures: at least 1 (")
        assert _parsed_rows(report) == {"Repository not determined": [_UNLINKED_ROW]}
        assert "*Total: $1.00*" in report.splitlines()

    def test_an_archived_session_is_priced_when_the_archive_root_is_a_link(self, tmp_path, monkeypatch, live_account):
        home = build_archive_home(tmp_path, monkeypatch, "linked")
        write_archive_file(home, live_account, f"{_LIVE_SLUG}/archived-session.jsonl", [_hand_priced(1, 1, day=15, cwd=None)])
        _install_fake(monkeypatch, origins_by_dir={}, pr_lists_by_repo={})

        report, notices = _run_report()

        assert _lines_for(notices, "COVERAGE WARNING") == [coverage_warning_text("2026-10-01")]
        assert _lines_for(notices, "SCOPE")[1].startswith("project directories: 1; transcripts: 1; read failures: at least 0 (")
        assert _parsed_rows(report) == {"Repository not determined": [_UNLINKED_ROW]}
        assert "*Total: $1.00*" in report.splitlines()


class TestCoverageGapDateWithNoLiveRecord:
    def test_no_dated_usage_in_the_period_gives_no_coverage_date(self):
        window = _window("2026-09-01", "2026-09-30")

        assert period_cost._coverage_gap_date(None, window.since_ts, window.until_epoch, False) is None

    def test_dated_usage_in_the_period_gives_the_day_after_until(self):
        window = _window("2026-09-01", "2026-09-30")

        assert period_cost._coverage_gap_date(None, window.since_ts, window.until_epoch, True) == "2026-10-01"
