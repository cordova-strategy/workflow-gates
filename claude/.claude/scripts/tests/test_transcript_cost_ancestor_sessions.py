"""cost's ancestor-directory seam: a session filed above the repo is priced from its in-repo records alone,
and its branches are attributed without the other records."""
from datetime import date

import pytest
from transcript_analysis import cost

from ._ancestor_session_helpers import (
    FOREIGN_PATH,
    NESTED_WORKTREE_PATH,
    PARENT_SLUG,
    WORKTREE_PATH,
    WORKTREE_SLUG,
    WORKTREE_SUBDIRECTORY_PATH,
    with_cwd,
)
from ._cost_report_helpers import _NO_PRICED_TURNS_MARKER, _TURNS_ON_NO_BRANCH_MARKER, _by_project_section
from ._report_args_helpers import _cost_args
from ._report_output_helpers import (
    _NO_TRANSCRIPTS_MARKER,
    _PRICING_INTEGRITY_MARKER,
    _PROJ_LABEL_PREFIX,
    _extract_grand_total,
    _extract_md_grand_total,
    _scan_counts,
)
from .conftest import _agent_use, _priced, _stub_worktree_paths, _write_session, _write_subagent_jsonl

_SONNET = "claude-sonnet-5"
_TODAY = date(2026, 8, 2)


def _turn(
    cwd: str, *, branch: str = "feat", ts: str = "2026-05-19T10:00:00.000Z", content: list | None = None,
) -> dict:
    """One million input tokens, $2.00 at the Sonnet 5 rate."""
    return with_cwd(_priced(_SONNET, input=1_000_000, branch=branch, ts=ts, content=content), cwd)


class _AncestorSessionCorpus:
    @pytest.fixture(autouse=True)
    def _corpus(self, ancestor_project_dir):
        self.parent_project_dir = ancestor_project_dir
        self.projects = ancestor_project_dir.parent


class TestCostSummaryAncestorDirectorySessions(_AncestorSessionCorpus):
    def _run(self, capsys) -> str:
        cost._cost_report(
            _cost_args(summary=True, this_repo=True, branches="feat"), _TODAY, roots=[self.projects],
        )
        return capsys.readouterr().out

    def test_a_session_started_above_the_repo_is_priced_and_counted_without_the_other_repos_records(self, capsys):
        _write_session(self.parent_project_dir / "mixed.jsonl", [
            _turn(WORKTREE_PATH), _turn(FOREIGN_PATH), _turn(WORKTREE_PATH),
        ])
        _write_session(self.parent_project_dir / "foreign-only.jsonl", [_turn(FOREIGN_PATH)])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(4.00)
        # Files scanned, sessions with priced turns, priced turns.
        assert "| 1 | 1 | 2 |" in out
        for identity in (PARENT_SLUG, FOREIGN_PATH, "mixed", "foreign-only"):
            assert identity not in out

    def test_a_session_above_the_repo_on_no_listed_branch_warns_no_priced_turns_though_the_prefilter_skips_it(
        self, capsys,
    ):
        """--summary with --branches and no --since turns the prefilter on, which skips this session unparsed."""
        _write_session(self.parent_project_dir / "sess.jsonl", [_turn(WORKTREE_PATH, branch="other-branch")])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(0.00)
        assert _NO_PRICED_TURNS_MARKER in out

    def test_a_session_above_the_repo_whose_turns_are_all_in_another_repo_warns_nothing_under_the_prefilter(
        self, capsys,
    ):
        _write_session(self.parent_project_dir / "foreign-only.jsonl", [_turn(FOREIGN_PATH, branch="other-branch")])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(0.00)
        assert _NO_PRICED_TURNS_MARKER not in out

    def test_another_repos_branch_does_not_become_the_successor_of_this_repos_leading_main_turns(self, capsys):
        """Read unfiltered, `other-branch` would be the first branch the session enters and would take the `main`
        turn, leaving `feat` with $2.00."""
        _write_session(self.parent_project_dir / "sess.jsonl", [
            _turn(WORKTREE_PATH, branch="main", ts="2026-05-19T10:00:00.000Z"),
            _turn(FOREIGN_PATH, branch="other-branch", ts="2026-05-19T10:01:00.000Z"),
            _turn(WORKTREE_PATH, ts="2026-05-19T10:02:00.000Z"),
        ])

        assert _extract_md_grand_total(self._run(capsys)) == pytest.approx(4.00)

    def test_a_subagent_of_a_main_thread_that_stays_outside_the_repo_joins_no_branch(self, capsys):
        _write_session(self.parent_project_dir / "sess.jsonl", [_turn(FOREIGN_PATH)])
        _write_subagent_jsonl(self.parent_project_dir, "sess", "agent-a", [
            {**_turn(WORKTREE_PATH, ts="2026-05-19T10:01:00.000Z"), "isSidechain": True},
        ])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(0.00)
        assert "| 1 | 0 | 0 |" in out

    def test_turns_tagged_head_before_the_branch_was_checked_out_in_the_same_worktree_count_toward_it(self, capsys):
        _write_session(self.parent_project_dir / "sess.jsonl", [
            _turn(WORKTREE_PATH, branch="HEAD", ts="2026-05-19T10:00:00.000Z"),
            _turn(WORKTREE_PATH, ts="2026-05-19T10:01:00.000Z"),
        ])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(4.00)
        assert _TURNS_ON_NO_BRANCH_MARKER not in out

    def test_head_turns_in_the_main_checkout_count_toward_the_branch_later_checked_out_in_its_worktree(
        self, capsys, monkeypatch,
    ):
        _stub_worktree_paths(monkeypatch, [WORKTREE_PATH, NESTED_WORKTREE_PATH])
        _write_session(self.parent_project_dir / "sess.jsonl", [
            _turn(WORKTREE_PATH, branch="HEAD", ts="2026-05-19T10:00:00.000Z"),
            _turn(WORKTREE_SUBDIRECTORY_PATH, branch="HEAD", ts="2026-05-19T10:01:00.000Z"),
            _turn(NESTED_WORKTREE_PATH, ts="2026-05-19T10:02:00.000Z"),
        ])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(6.00)
        assert _TURNS_ON_NO_BRANCH_MARKER not in out

    def test_a_session_that_never_entered_a_worktree_reads_zero_with_only_the_no_priced_turns_warning(self, capsys):
        _write_session(self.parent_project_dir / "sess.jsonl", [_turn(WORKTREE_PATH, branch="HEAD")])
        _write_subagent_jsonl(self.parent_project_dir, "sess", "agent-a", [
            {**_turn(WORKTREE_PATH, branch="HEAD", ts="2026-05-19T10:01:00.000Z"), "isSidechain": True},
        ])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(0.00)
        assert "| 1 | 0 | 0 |" in out
        assert _NO_PRICED_TURNS_MARKER in out
        assert _TURNS_ON_NO_BRANCH_MARKER not in out
        assert _NO_TRANSCRIPTS_MARKER not in out

    def test_a_spawn_whose_subagent_ran_outside_the_repo_raises_no_drift_banner(self, capsys):
        """The cwd filter keeps the spawn and drops every subagent turn, which is the drift canary's signature."""
        _write_session(self.parent_project_dir / "sess.jsonl", [
            _turn(WORKTREE_PATH, content=[_agent_use("a1", "staff-sdet")]),
        ])
        _write_subagent_jsonl(self.parent_project_dir, "sess", "agent-a", [
            {**_turn(FOREIGN_PATH, ts="2026-05-19T10:01:00.000Z"), "isSidechain": True},
        ])

        assert _PRICING_INTEGRITY_MARKER not in self._run(capsys)

    def test_a_spawn_with_no_subagent_turns_in_a_main_checkout_above_a_worktree_raises_the_drift_banner(
        self, capsys, monkeypatch,
    ):
        """The main checkout's slug is also an ancestor slug of the nested worktree, and it stays read unfiltered."""
        _stub_worktree_paths(monkeypatch, [WORKTREE_PATH, NESTED_WORKTREE_PATH])
        _write_session(self.projects / WORKTREE_SLUG / "sess.jsonl", [
            _turn(WORKTREE_PATH, content=[_agent_use("a1", "staff-sdet")]),
        ])

        assert _PRICING_INTEGRITY_MARKER in self._run(capsys)

    def test_subagent_turns_of_a_session_above_the_repo_do_not_hide_a_worktree_sessions_missing_ones(self, capsys):
        _write_session(self.projects / WORKTREE_SLUG / "exact.jsonl", [
            _turn(WORKTREE_PATH, content=[_agent_use("a1", "staff-sdet")]),
        ])
        _write_session(self.parent_project_dir / "above.jsonl", [_turn(WORKTREE_PATH)])
        _write_subagent_jsonl(self.parent_project_dir, "above", "agent-a", [
            {**_turn(WORKTREE_PATH, ts="2026-05-19T10:01:00.000Z"), "isSidechain": True},
        ])

        out = self._run(capsys)

        assert _extract_md_grand_total(out) == pytest.approx(6.00)
        assert _PRICING_INTEGRITY_MARKER in out


class TestCostFullReportAncestorDirectorySessions(_AncestorSessionCorpus):
    def test_in_repo_records_are_priced_in_a_row_of_their_own_under_a_redacted_label(self, capsys):
        _write_session(self.projects / WORKTREE_SLUG / "exact.jsonl", [_turn(WORKTREE_PATH)])
        _write_session(self.parent_project_dir / "mixed.jsonl", [_turn(WORKTREE_PATH), _turn(FOREIGN_PATH)])

        cost._cost_report(
            _cost_args(this_repo=True, branches="feat", by_project=True), _TODAY, roots=[self.projects],
        )
        out = capsys.readouterr().out

        assert _extract_grand_total(out) == pytest.approx(4.00)
        assert _scan_counts(2) in out
        assert _by_project_section(out).count(_PROJ_LABEL_PREFIX) == 2
        for identity in (PARENT_SLUG, "w/parent", FOREIGN_PATH):
            assert identity not in out
