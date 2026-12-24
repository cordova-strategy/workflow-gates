"""cost --summary's two warnings about turns the --branches filter left out: a block that prices no turn, and a
counted session that also has turns tagged HEAD."""
from datetime import date

import pytest
from transcript_analysis import cost

from ._cost_report_helpers import (
    _BRANCH_EXCLUSIONS_HEADING,
    _NO_PRICED_TURNS_LINE,
    _NO_PRICED_TURNS_MARKER,
    _TURNS_ON_NO_BRANCH_LINE,
    _TURNS_ON_NO_BRANCH_MARKER,
)
from .conftest import (
    _EXCLUDED_SPEND_MARKER,
    _cost_args,
    _extract_md_grand_total,
    _priced,
    _write_jsonl,
)

_TODAY = date(2026, 8, 2)


def _turn(branch: str, *, model: str = "claude-sonnet-5") -> dict:
    return _priced(model, input=1_000_000, branch=branch)


class _SummaryWarningCorpus:
    @pytest.fixture(autouse=True)
    def _corpus(self, fake_projects):
        self.project_dir = fake_projects

    def _run(self, capsys, *sessions: list[dict], summary: bool = True) -> str:
        for position, records in enumerate(sessions):
            _write_jsonl(self.project_dir / f"sess-{position}.jsonl", records)
        args = _cost_args(summary=summary, this_repo=True, branches="feat")
        args._this_repo_slugs = [self.project_dir.name]
        cost._cost_report(args, _TODAY, roots=[self.project_dir.parent])
        return capsys.readouterr().out


class TestCostNoPricedTurnsWarning(_SummaryWarningCorpus):
    def test_summary_warns_in_its_own_paragraph_when_every_turn_is_on_another_branch(self, capsys):
        out = self._run(capsys, [_turn("other-branch"), _turn("HEAD")])

        assert _extract_md_grand_total(out) == pytest.approx(0.00)
        assert f"\n\n{_NO_PRICED_TURNS_LINE}\n\n" in out
        assert out.count(_NO_PRICED_TURNS_MARKER) == 1
        assert "other-branch" not in out

    def test_summary_does_not_warn_when_a_turn_on_the_branch_was_priced(self, capsys):
        out = self._run(capsys, [_turn("other-branch"), _turn("feat")])

        assert _NO_PRICED_TURNS_MARKER not in out

    def test_summary_does_not_warn_when_no_turn_was_left_out_by_branch(self, capsys):
        """Nothing is priced here because the model has no rate, which EXCLUDED SPEND reports."""
        out = self._run(capsys, [_turn("feat", model="claude-example-9")])

        assert _EXCLUDED_SPEND_MARKER in out
        assert _NO_PRICED_TURNS_MARKER not in out

    def test_full_report_lists_the_exclusions_without_the_summary_warning(self, capsys):
        out = self._run(capsys, [_turn("other-branch")], summary=False)

        assert _BRANCH_EXCLUSIONS_HEADING in out
        assert _NO_PRICED_TURNS_MARKER not in out


class TestCostTurnsOnNoBranchWarning(_SummaryWarningCorpus):
    def test_summary_warns_in_its_own_paragraph_when_a_priced_session_also_has_head_turns(self, capsys):
        out = self._run(capsys, [_turn("HEAD"), _turn("feat")])

        assert _extract_md_grand_total(out) == pytest.approx(2.00)
        assert f"\n\n{_TURNS_ON_NO_BRANCH_LINE}\n\n" in out
        assert out.count(_TURNS_ON_NO_BRANCH_MARKER) == 1

    def test_summary_warns_when_a_later_priced_session_has_no_head_turns(self, capsys):
        """Sessions are read in file-name order, so the session with no HEAD turn is read second."""
        out = self._run(capsys, [_turn("HEAD"), _turn("feat")], [_turn("feat")])

        assert _extract_md_grand_total(out) == pytest.approx(4.00)
        assert f"\n\n{_TURNS_ON_NO_BRANCH_LINE}\n\n" in out

    def test_summary_does_not_warn_when_only_a_named_branch_was_left_out(self, capsys):
        out = self._run(capsys, [_turn("other-branch"), _turn("feat")])

        assert _TURNS_ON_NO_BRANCH_MARKER not in out

    def test_summary_does_not_warn_when_the_head_turns_are_in_sessions_that_price_nothing(self, capsys):
        """A HEAD-only session sits on each side of the priced one, so the result does not depend on read order."""
        out = self._run(capsys, [_turn("HEAD")], [_turn("feat")], [_turn("HEAD")])

        assert _extract_md_grand_total(out) == pytest.approx(2.00)
        assert _TURNS_ON_NO_BRANCH_MARKER not in out

    def test_full_report_lists_the_exclusions_without_the_summary_warning(self, capsys):
        out = self._run(capsys, [_turn("HEAD"), _turn("feat")], summary=False)

        assert _BRANCH_EXCLUSIONS_HEADING in out
        assert _TURNS_ON_NO_BRANCH_MARKER not in out
