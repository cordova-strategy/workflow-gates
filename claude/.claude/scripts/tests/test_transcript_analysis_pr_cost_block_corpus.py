"""Pins the sessions the two `transcript-analysis.py` calls in `pr-cost-section.sh` parse, and which records of an
ancestor directory's sessions they count, from the corpus `docs/private-project-redaction.md` § "This repository,
one account" pre-clears for the wrapper."""
import re
import shlex
import sys
from pathlib import Path
from typing import NamedTuple

import pytest
from transcript_analysis import cli, scope

from ._ancestor_session_helpers import with_cwd
from ._transcript_archive_helpers import (
    build_archive_home,
    spy_on_parsed_reads,
    write_archive_file,
    write_live_session,
)
from .conftest import (
    _agent_use,
    _asst,
    _extract_md_grand_total,
    _priced,
    _skill_use,
    _stub_worktree_paths,
    _two_declared_roots,
    _user_msg,
    _write_subagent_dispatch,
)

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
        current_slug = scope._path_to_project_slug(_CURRENT_WORKTREE)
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
        _stub_worktree_paths(monkeypatch, [_MAIN_CHECKOUT, _CURRENT_WORKTREE])
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", *arguments])

        cli.main()

        assert set(parsed_reads) == {live_session, archived_session}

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


_OTHER_REPOSITORY = f"{_ABOVE_THE_REPO}/unrelated"
_OTHER_BRANCH = "feature/elsewhere"
_REVIEWER = "staff-sdet"


class _BlockFigures(NamedTuple):
    dollars: float
    priced_turns: int
    review_rounds: int
    spawns: int


def _run_both_calls(monkeypatch, capsys) -> _BlockFigures:
    """The four figures the wrapper's two calls print."""
    outputs = {}
    for arguments in _wrapper_call_arguments():
        monkeypatch.setattr(sys, "argv", ["transcript-analysis.py", *arguments])
        cli.main()
        outputs[arguments[0]] = capsys.readouterr().out
    # cost's row is files scanned, sessions with priced turns, priced turns.
    scan_row = re.search(r"^\| \d+ \| \d+ \| (\d+) \|$", outputs["cost"], re.MULTILINE)
    rounds_row = re.search(r"^\| code-review \| (\d+) \|", outputs["cost-counts"], re.MULTILINE)
    spawns_row = re.search(rf"^\| {_REVIEWER} \| (\d+) \|", outputs["cost-counts"], re.MULTILINE)
    return _BlockFigures(
        _extract_md_grand_total(outputs["cost"]),
        int(scan_row.group(1)),
        int(rounds_row.group(1)),
        int(spawns_row.group(1)) if spawns_row else 0,
    )


def _on_branch(branch: str, cwd: str, *, minute: int) -> dict:
    """A record with no usage, which only names `branch` as recorded in `cwd`."""
    return with_cwd(_user_msg("go", branch=branch, ts=f"2026-05-19T09:{minute:02d}:00.000Z"), cwd)


def _counted_work(branch: str, cwd: str, tool_use_suffix: str, *, minute: int) -> dict:
    """A priced turn that opens one code-review round and dispatches one reviewer."""
    return with_cwd(_priced(
        _MODEL, input=1_000_000, branch=branch, ts=f"2026-05-19T10:{minute:02d}:00.000Z",
        content=[
            _skill_use(f"skill-{tool_use_suffix}", "code-review"),
            _agent_use(f"agent-{tool_use_suffix}", _REVIEWER),
        ],
    ), cwd)


def _head_work_between_two_records_of_the_branch(cwd: str) -> list[dict]:
    return [
        _counted_work(_BRANCH, cwd, "before", minute=0),
        _counted_work("HEAD", cwd, "head", minute=1),
        _counted_work(_BRANCH, cwd, "after", minute=2),
    ]


class TestPrCostBlockDetachedHeadTurns:
    """Which detached-HEAD turns the wrapper's two calls count, over sessions read whole (filed under a listed
    worktree) and record by record (filed above the repository)."""

    @pytest.fixture(autouse=True)
    def _corpus(self, tmp_path, monkeypatch):
        active_projects_dir, _other_projects_dir = _two_declared_roots(tmp_path, monkeypatch)
        build_archive_home(tmp_path, monkeypatch)
        _stub_worktree_paths(monkeypatch, [_MAIN_CHECKOUT, _CURRENT_WORKTREE])
        self.config_dir = active_projects_dir.parent

    def _write(self, directory: str, records: list[dict]) -> Path:
        return write_live_session(self.config_dir, scope._path_to_project_slug(directory), "session", records)

    def _write_with_subagent(self, cwd: str) -> None:
        """A branch first recorded in `cwd`, a HEAD turn there, and the turn of the subagent it dispatched, which ran
        in this repository."""
        session = self._write(_CURRENT_WORKTREE, [
            _on_branch(_BRANCH, cwd, minute=0), _counted_work("HEAD", cwd, "head", minute=0),
        ])
        subagent_turn = with_cwd(
            _priced(_MODEL, input=1_000_000, branch=_BRANCH, ts="2026-05-19T10:01:00.000Z"), _CURRENT_WORKTREE,
        )
        _write_subagent_dispatch(
            session.parent, "session", "agent-1", "agent-head", [{**subagent_turn, "isSidechain": True}],
            agent_type=_REVIEWER,
        )

    def test_a_head_turn_in_another_repository_counts_nowhere_though_its_branch_was_first_recorded_there(
        self, monkeypatch, capsys,
    ):
        self._write_with_subagent(_OTHER_REPOSITORY)

        assert _run_both_calls(monkeypatch, capsys) == _BlockFigures(0, 0, 0, 0)

    def test_the_same_records_inside_a_worktree_of_this_repository_count_in_all_four_figures(self, monkeypatch, capsys):
        self._write_with_subagent(_CURRENT_WORKTREE)

        assert _run_both_calls(monkeypatch, capsys) == _BlockFigures(6.00, 2, 1, 1)

    @pytest.mark.parametrize("directory", [
        pytest.param(_CURRENT_WORKTREE, id="session-read-whole"),
        pytest.param(_ABOVE_THE_REPO, id="session-filed-above-the-repository"),
    ])
    def test_a_branch_recorded_only_in_another_repository_keeps_an_in_repo_head_turn_uncounted(
        self, monkeypatch, capsys, directory,
    ):
        self._write(directory, [
            _counted_work(_BRANCH, _CURRENT_WORKTREE, "branch", minute=0),
            _counted_work("HEAD", _CURRENT_WORKTREE, "head", minute=1),
            _on_branch(_OTHER_BRANCH, _OTHER_REPOSITORY, minute=2),
        ])

        assert _run_both_calls(monkeypatch, capsys) == _BlockFigures(3.00, 1, 1, 1)

    def test_without_the_other_branch_the_in_repo_head_turn_above_the_repository_counts_in_all_four_figures(
        self, monkeypatch, capsys,
    ):
        self._write(_ABOVE_THE_REPO, [
            _counted_work(_BRANCH, _CURRENT_WORKTREE, "branch", minute=0),
            _counted_work("HEAD", _CURRENT_WORKTREE, "head", minute=1),
        ])

        assert _run_both_calls(monkeypatch, capsys) == _BlockFigures(6.00, 2, 2, 2)

    @pytest.mark.parametrize("directory", [
        pytest.param(_CURRENT_WORKTREE, id="session-read-whole"),
        pytest.param(_ABOVE_THE_REPO, id="session-filed-above-the-repository"),
    ])
    def test_a_head_turn_between_two_records_of_the_branch_counts_in_all_four_figures_beside_a_second_branch(
        self, monkeypatch, capsys, directory,
    ):
        self._write(directory, [
            *_head_work_between_two_records_of_the_branch(_CURRENT_WORKTREE),
            _on_branch(_OTHER_BRANCH, _OTHER_REPOSITORY, minute=3),
        ])

        assert _run_both_calls(monkeypatch, capsys) == _BlockFigures(9.00, 3, 3, 3)

    @pytest.mark.parametrize("directory", [
        pytest.param(_CURRENT_WORKTREE, id="session-read-whole"),
        pytest.param(_ABOVE_THE_REPO, id="session-filed-above-the-repository"),
    ])
    @pytest.mark.parametrize(("head_cwd", "expected"), [
        pytest.param(
            f"{_MAIN_CHECKOUT}/.claude/worktrees/{_BRANCH}", _BlockFigures(3.00, 1, 1, 1),
            id="the-folder-named-for-the-branch",
        ),
        pytest.param(_CURRENT_WORKTREE, _BlockFigures(0, 0, 0, 0), id="a-worktree-with-another-name"),
    ])
    def test_a_head_turn_in_a_later_worktree_counts_only_in_the_folder_named_for_the_branch(
        self, monkeypatch, capsys, directory, head_cwd, expected,
    ):
        """The branch is first recorded in the main checkout, on a record with no usage."""
        self._write(directory, [
            _on_branch(_BRANCH, _MAIN_CHECKOUT, minute=0), _counted_work("HEAD", head_cwd, "head", minute=1),
        ])

        assert _run_both_calls(monkeypatch, capsys) == expected

    def test_a_head_turn_between_two_records_of_the_branch_in_another_repository_counts_nowhere(
        self, monkeypatch, capsys,
    ):
        """The session is read whole, so the two records of the branch count by their own tag."""
        self._write(_CURRENT_WORKTREE, [
            *_head_work_between_two_records_of_the_branch(_OTHER_REPOSITORY),
            _on_branch(_OTHER_BRANCH, _OTHER_REPOSITORY, minute=3),
        ])

        assert _run_both_calls(monkeypatch, capsys) == _BlockFigures(6.00, 2, 2, 2)
