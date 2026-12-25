"""Pins the sessions the two `transcript-analysis.py` calls in `pr-cost-section.sh` parse, and which records of an
ancestor directory's sessions they count, from the corpus `docs/private-project-redaction.md` § "This repository,
one account" pre-clears for the wrapper."""
import re
import shlex
import sys
from pathlib import Path

import pytest
from transcript_analysis import cli, scope

from ._ancestor_session_helpers import with_cwd
from ._transcript_archive_helpers import (
    build_archive_home,
    spy_on_parsed_reads,
    write_archive_file,
    write_live_session,
)
from .conftest import _asst, _priced, _skill_use, _stub_worktree_paths, _two_declared_roots

_WRAPPER = Path(__file__).parent.parent / "pr-cost-section.sh"
_BRANCH = "feature/pr-cost-block-corpus"
_MODEL = "claude-sonnet-4-6"
_MAIN_CHECKOUT = "/srv/checkouts/repo"
_CURRENT_WORKTREE = f"{_MAIN_CHECKOUT}/.claude/worktrees/current"
_ABOVE_THE_REPO = "/srv/checkouts"
# The wrapper passes its branch as the shell word `$branch`.
_BRANCH_WORD = "$branch"


def _wrapper_call_arguments() -> list[list[str]]:
    """The words after `transcript-analysis.py` in each call the wrapper makes, with the branch word replaced."""
    calls = re.findall(r'transcript-analysis\.py"\s+(.*?)\s+2>/dev/null', _WRAPPER.read_text())
    return [[_BRANCH if word == _BRANCH_WORD else word for word in shlex.split(call)] for call in calls]


def _session_records() -> list[dict]:
    return [_asst(_MODEL, branch=_BRANCH)]


def _review_turn(cwd: str) -> dict:
    """A priced turn that also opens one code-review round, so both calls have something to count."""
    rec = _priced(_MODEL, input=1_000, branch=_BRANCH, content=[_skill_use("s1", "code-review")])
    return with_cwd(rec, cwd)


class TestPrCostBlockCorpus:
    @pytest.mark.parametrize("subcommand", ["cost", "cost-counts"])
    def test_the_call_parses_only_the_live_and_archived_sessions_of_the_current_and_removed_worktrees_of_the_active_account(
        self, tmp_path, monkeypatch, subcommand,
    ):
        calls = _wrapper_call_arguments()
        assert [call[0] for call in calls] == ["cost", "cost-counts"]
        (arguments,) = [call for call in calls if call[0] == subcommand]
        active_projects_dir, other_projects_dir = _two_declared_roots(tmp_path, monkeypatch)
        active_config_dir = active_projects_dir.parent
        other_config_dir = other_projects_dir.parent
        home = build_archive_home(tmp_path, monkeypatch)
        current_slug = scope._path_to_project_slug(_CURRENT_WORKTREE)
        removed_slug = scope._path_to_project_slug(f"{_MAIN_CHECKOUT}/.claude/worktrees/removed")
        unrelated_slug = scope._path_to_project_slug("/srv/checkouts/unrelated")
        live_session = write_live_session(active_config_dir, current_slug, "live", _session_records())
        archived_session = write_archive_file(home, active_config_dir, f"{current_slug}/archived.jsonl", _session_records())
        removed_live_session = write_live_session(active_config_dir, removed_slug, "removed-live", _session_records())
        removed_archived_session = write_archive_file(
            home, active_config_dir, f"{removed_slug}/removed.jsonl", _session_records(),
        )
        write_live_session(active_config_dir, unrelated_slug, "unrelated-live", _session_records())
        write_archive_file(home, active_config_dir, f"{unrelated_slug}/unrelated.jsonl", _session_records())
        write_live_session(other_config_dir, current_slug, "other-live", _session_records())
        write_archive_file(home, other_config_dir, f"{current_slug}/other-archived.jsonl", _session_records())
        _stub_worktree_paths(monkeypatch, [_MAIN_CHECKOUT, _CURRENT_WORKTREE])
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", *arguments])

        cli.main()

        assert set(parsed_reads) == {live_session, archived_session, removed_live_session, removed_archived_session}

    @pytest.mark.parametrize(
        ("subcommand", "counted_row"),
        # cost's row is files scanned, sessions with priced turns, priced turns.
        [("cost", "| 1 | 1 | 1 |"), ("cost-counts", "| code-review | 1 |")],
    )
    def test_the_call_counts_only_the_in_repo_records_of_the_active_accounts_sessions_started_above_the_repo(
        self, tmp_path, monkeypatch, capsys, subcommand, counted_row,
    ):
        (arguments,) = [call for call in _wrapper_call_arguments() if call[0] == subcommand]
        active_projects_dir, other_projects_dir = _two_declared_roots(tmp_path, monkeypatch)
        active_config_dir = active_projects_dir.parent
        home = build_archive_home(tmp_path, monkeypatch)
        above_slug = scope._path_to_project_slug(_ABOVE_THE_REPO)
        foreign_cwd = f"{_ABOVE_THE_REPO}/unrelated"
        mixed_session = write_live_session(
            active_config_dir, above_slug, "mixed", [_review_turn(_CURRENT_WORKTREE), _review_turn(foreign_cwd)],
        )
        foreign_session = write_live_session(active_config_dir, above_slug, "foreign", [_review_turn(foreign_cwd)])
        write_archive_file(home, active_config_dir, f"{above_slug}/archived.jsonl", [_review_turn(_CURRENT_WORKTREE)])
        write_live_session(other_projects_dir.parent, above_slug, "other-live", [_review_turn(_CURRENT_WORKTREE)])
        _stub_worktree_paths(monkeypatch, [_MAIN_CHECKOUT, _CURRENT_WORKTREE])
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", *arguments])

        cli.main()

        assert set(parsed_reads) == {mixed_session, foreign_session}
        assert counted_row in capsys.readouterr().out
