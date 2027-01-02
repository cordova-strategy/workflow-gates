"""cost's archive seam: its coverage warnings count only live turns as covering the window, and an archived-only
project gets a redact-map label."""
import time
from datetime import UTC, date, datetime

import pytest
from transcript_analysis import cost

from ._report_args_helpers import _cost_args
from ._report_output_helpers import _PROJ_LABEL_PREFIX
from ._transcript_archive_helpers import (
    assert_output_names_no_archive_location,
    build_archive_home,
    cost_earliest_turn_warning,
    cost_no_live_turn_warning,
    write_archive_file,
    write_live_session,
)
from .conftest import _priced

_FIXED_NOW = 1_700_000_000.0
_SINCE_TS = _FIXED_NOW - 5 * 86400


def _turn(epoch_seconds: float) -> dict:
    timestamp = datetime.fromtimestamp(epoch_seconds, tz=UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return _priced("claude-sonnet-5", input=1_000, ts=timestamp)


class TestCostCoverageWarningsCountOnlyLiveTurns:
    @pytest.mark.parametrize("warning", ["earliest-live-turn", "no-live-turn"])
    def test_an_archived_turn_never_covers_the_window_and_an_account_with_only_archived_turns_gets_its_own_warning(
        self, tmp_path, monkeypatch, capsys, warning,
    ):
        monkeypatch.setattr(time, "time", lambda: _FIXED_NOW)
        config_dir = tmp_path / "live_config"
        (config_dir / "projects").mkdir(parents=True)
        home = build_archive_home(tmp_path, monkeypatch)
        slug = "-home-user-covererrepo"
        if warning == "earliest-live-turn":
            live_ts = _SINCE_TS + 3 * 86400
            write_live_session(config_dir, slug, "live", [_turn(live_ts)])
            write_archive_file(home, config_dir, f"{slug}/archived.jsonl", [_turn(_SINCE_TS - 86400)])
        else:
            write_archive_file(home, config_dir, f"{slug}/archived.jsonl", [_turn(_SINCE_TS + 4 * 3600)])

        cost._cost_report(_cost_args(since="5d"), date(2026, 8, 2), roots=[config_dir / "projects"])

        captured = capsys.readouterr()
        if warning == "earliest-live-turn":
            assert cost_earliest_turn_warning("account-1", "2023-11-12", "2023-11-09") in captured.out
        else:
            assert cost_no_live_turn_warning("account-1") in captured.out
        assert_output_names_no_archive_location(captured.out + captured.err, tmp_path, config_dir)


_LIVE_SLUG = "-home-user-aaarepo"
_ARCHIVE_ONLY_SLUG = "-home-user-zzzarchiveonly"
_ARCHIVE_ONLY_LABEL = "zzzarchiveonly"


class TestCostLabelsAnArchivedOnlyProject:
    @pytest.mark.parametrize("projects", ["*", _ARCHIVE_ONLY_SLUG], ids=["every-project", "the-archived-only-slug"])
    def test_an_archived_only_project_gets_a_redact_map_label_whether_or_not_the_scope_reaches_the_live_slug(
        self, tmp_path, monkeypatch, capsys, projects,
    ):
        """The session's id is also live under another slug of its account, so the label scan must skip no id."""
        first_config_dir = tmp_path / "acct-a"
        second_config_dir = tmp_path / "acct-b"
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(first_config_dir, _LIVE_SLUG, "shared-id", [_turn(_SINCE_TS)])
        write_archive_file(home, first_config_dir, f"{_ARCHIVE_ONLY_SLUG}/shared-id.jsonl", [_turn(_SINCE_TS)])
        write_live_session(second_config_dir, "-home-user-bbbrepo", "other-id", [_turn(_SINCE_TS)])
        roots = [first_config_dir / "projects", second_config_dir / "projects"]

        cost._cost_report(
            _cost_args(projects=projects, by_project=projects == "*"), date(2026, 8, 2), roots=roots,
        )

        captured = capsys.readouterr()
        assert f"account-1/{_PROJ_LABEL_PREFIX}2" in captured.out
        assert_output_names_no_archive_location(
            captured.out + captured.err, tmp_path, first_config_dir, second_config_dir,
        )
        if projects == "*":
            assert _ARCHIVE_ONLY_LABEL not in captured.out + captured.err
        else:
            slug_lines = [line for line in captured.out.splitlines() if _ARCHIVE_ONLY_SLUG in line]
            assert len(slug_lines) == 1 and slug_lines[0].startswith("COST SOURCES ("), slug_lines
            assert _ARCHIVE_ONLY_SLUG not in captured.err
