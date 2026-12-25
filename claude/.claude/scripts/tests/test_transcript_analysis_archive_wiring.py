"""Every transcript enumeration entry point resolves each scanned root's archive before it reads a session.

A refusal is tested here through `cli.main` per entry point. Reading an archive is tested per branch and per
module in the seam files, so this file runs no healthy-archive case.
"""
import sys

import pytest
from helpers import REPO_ROOT, heading_texts, normalize_heading
from transcript_analysis import cli, scope

from ._transcript_archive_helpers import (
    ARCHIVE_DOC_PATH,
    ARCHIVE_HEADING,
    build_archive_home,
    link_account_directory,
    refusal_line,
    spy_on_parsed_reads,
    write_archive_file,
    write_live_session,
)
from .conftest import _asst

_SLUG = "-home-user-wiringrepo"

# case id -> (argv after `transcript-analysis.py`, whether a second root is declared).
_ENTRY_POINTS = {
    "cost": (["cost"], False),
    "period-cost": (["period-cost", "--since", "2026-06-01", "--until", "2026-06-07"], False),
    "user-input": (["user-input"], False),
    "sessions": (["sessions", "--paths"], False),
    "skill-invocation-single-root": (["skill-invocation", "--projects", "*"], False),
    "skill-invocation-multi-root": (["skill-invocation", "--projects", "*"], True),
    "skill-invocation-this-repo-default": (["skill-invocation"], False),
}


def _live_config_dir(tmp_path, name: str):
    """A config dir holding one live session, so a read that precedes a refusal would parse it."""
    config_dir = tmp_path / name
    write_live_session(config_dir, _SLUG, "s", [_asst("claude-sonnet-4-6")])
    return config_dir


class TestEveryEntryPointRefusesBeforeReading:
    @pytest.mark.parametrize("entry_point", list(_ENTRY_POINTS))
    def test_an_unmarked_archive_root_ends_the_command_with_the_refusal_before_any_read(
        self, tmp_path, monkeypatch, capsys, entry_point,
    ):
        argv, declares_second_root = _ENTRY_POINTS[entry_point]
        config_dir = _live_config_dir(tmp_path, "live_config")
        build_archive_home(tmp_path, monkeypatch, "empty")
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))
        monkeypatch.setattr(scope, "PROJECTS_DIR", config_dir / "projects")
        monkeypatch.setattr(scope, "config_dir", lambda: config_dir)
        monkeypatch.setattr(scope, "_repo_scoped_project_slugs", lambda command_label="skill-invocation": [_SLUG])
        if declares_second_root:
            second_config_dir = _live_config_dir(tmp_path, "declared_config")
            roots_file = tmp_path / "declared-roots"
            roots_file.write_text(f"{second_config_dir}\n")
            monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(roots_file))
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", *argv])

        with pytest.raises(SystemExit) as exit_info:
            cli.main()

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert captured.err == refusal_line("unmounted") + "\n"
        assert captured.out == ""
        assert parsed_reads == []

    def test_a_second_root_whose_account_directory_is_a_link_refuses_before_the_first_root_prints_its_line(
        self, tmp_path, monkeypatch, capsys,
    ):
        """A root resolved only when its turn comes would print `scanning root 1/2...` before refusing."""
        first_config_dir = _live_config_dir(tmp_path, "first_config")
        second_config_dir = _live_config_dir(tmp_path, "second_config")
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, second_config_dir, f"{_SLUG}/s.jsonl", [_asst("claude-sonnet-4-6")])
        link_account_directory(home, second_config_dir, tmp_path / "elsewhere")
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(first_config_dir))
        monkeypatch.setattr(scope, "config_dir", lambda: first_config_dir)
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", "cost", "--config-dir", str(second_config_dir)])

        with pytest.raises(SystemExit) as exit_info:
            cli.main()

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert captured.err == refusal_line("unreadable") + "\n"
        assert captured.out == ""
        assert parsed_reads == []


class TestRefusalCitesAnExistingSection:
    def test_the_doc_every_refusal_cites_holds_the_cited_heading(self):
        cited_doc = REPO_ROOT / ARCHIVE_DOC_PATH

        assert normalize_heading(ARCHIVE_HEADING) in heading_texts(cited_doc.read_text())
