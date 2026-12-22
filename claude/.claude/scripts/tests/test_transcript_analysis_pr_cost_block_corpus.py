"""Pins the sessions the two `transcript-analysis.py` calls in `pr-cost-section.sh` parse, from the corpus
`docs/private-project-redaction.md` § "This repository, one account" pre-clears for the wrapper."""
import re
import shlex
import sys
from pathlib import Path

import pytest
from transcript_analysis import cli, scope

from ._transcript_archive_helpers import (
    build_archive_home,
    spy_on_parsed_reads,
    write_archive_file,
    write_live_session,
)
from .conftest import _asst, _two_declared_roots

_WRAPPER = Path(__file__).parent.parent / "pr-cost-section.sh"
_BRANCH = "feature/pr-cost-block-corpus"
_MODEL = "claude-sonnet-4-6"
_MAIN_CHECKOUT = "/srv/checkouts/repo"
# The wrapper passes its branch as the shell word `$branch`.
_BRANCH_WORD = "$branch"


def _wrapper_call_arguments() -> list[list[str]]:
    """The words after `transcript-analysis.py` in each call the wrapper makes, with the branch word replaced."""
    calls = re.findall(r'transcript-analysis\.py"\s+(.*?)\s+2>/dev/null', _WRAPPER.read_text())
    return [[_BRANCH if word == _BRANCH_WORD else word for word in shlex.split(call)] for call in calls]


def _session_records() -> list[dict]:
    return [_asst(_MODEL, branch=_BRANCH)]


class TestPrCostBlockCorpus:
    @pytest.mark.parametrize("subcommand", ["cost", "cost-counts"])
    def test_the_call_parses_only_the_current_worktrees_live_and_archived_sessions_of_the_active_account(
        self, tmp_path, monkeypatch, subcommand,
    ):
        calls = _wrapper_call_arguments()
        assert [call[0] for call in calls] == ["cost", "cost-counts"]
        (arguments,) = [call for call in calls if call[0] == subcommand]
        active_projects_dir, other_projects_dir = _two_declared_roots(tmp_path, monkeypatch)
        active_config_dir = active_projects_dir.parent
        other_config_dir = other_projects_dir.parent
        home = build_archive_home(tmp_path, monkeypatch)
        main_slug = scope._path_to_project_slug(_MAIN_CHECKOUT)
        current_slug = scope._path_to_project_slug(f"{_MAIN_CHECKOUT}/.claude/worktrees/current")
        removed_slug = scope._path_to_project_slug(f"{_MAIN_CHECKOUT}/.claude/worktrees/removed")
        unrelated_slug = scope._path_to_project_slug("/srv/checkouts/unrelated")
        live_session = write_live_session(active_config_dir, current_slug, "live", _session_records())
        archived_session = write_archive_file(home, active_config_dir, f"{current_slug}/archived.jsonl", _session_records())
        write_live_session(active_config_dir, removed_slug, "removed-live", _session_records())
        write_live_session(active_config_dir, unrelated_slug, "unrelated-live", _session_records())
        write_archive_file(home, active_config_dir, f"{removed_slug}/removed.jsonl", _session_records())
        write_archive_file(home, active_config_dir, f"{unrelated_slug}/unrelated.jsonl", _session_records())
        write_live_session(other_config_dir, current_slug, "other-live", _session_records())
        write_archive_file(home, other_config_dir, f"{current_slug}/other-archived.jsonl", _session_records())
        monkeypatch.setattr(scope, "_repo_scoped_project_slugs", lambda *args, **kwargs: [main_slug, current_slug])
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", *arguments])

        cli.main()

        assert set(parsed_reads) == {live_session, archived_session}
