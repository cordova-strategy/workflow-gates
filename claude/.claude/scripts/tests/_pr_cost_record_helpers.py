"""New helpers that pr-cost --record tests share go here, because _pr_cost_helpers.py is at the line limit."""
from __future__ import annotations

import subprocess
from pathlib import Path

from transcript_analysis import pr_cost, pr_cost_ledger

from ._pr_cost_helpers import _fake_pr_cost_subprocess_run, _merged_pr
from .conftest import _priced, _write_jsonl


def _fork_pr(number: int, branch: str, **overrides) -> dict:
    return {**_merged_pr(number, branch), "isCrossRepository": True, **overrides}


def _write_account_session(root: Path, branch: str = "feature-a") -> None:
    """One small priced session under an --all-accounts root's test project."""
    (root / "-home-user-testrepo").mkdir(parents=True, exist_ok=True)
    _write_jsonl(root / "-home-user-testrepo" / "sess.jsonl", [_priced("claude-sonnet-5", input=1_000, branch=branch)])


def _stub_merged_prs(monkeypatch, *merged_prs: dict) -> list[list[str]]:
    call_log: list[list[str]] = []
    monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=list(merged_prs), call_log=call_log))
    return call_log


def _fail_check_on_calls(monkeypatch, failing_call_numbers: set[int], rule: str = "dollars") -> None:
    """Make _check_model_breakdown_cell raise _ModelBreakdownCheckError(rule) on the listed 1-based calls and
    run the real check on every other call."""
    real_check = pr_cost._check_model_breakdown_cell
    call_count = 0

    def check(cell, row):
        nonlocal call_count
        call_count += 1
        if call_count in failing_call_numbers:
            raise pr_cost._ModelBreakdownCheckError(rule)
        real_check(cell, row)

    monkeypatch.setattr(pr_cost, "_check_model_breakdown_cell", check)


def _refuse_every_ledger_write(monkeypatch, message: str) -> None:
    def refuse(path, rows):
        raise pr_cost_ledger._PrCostLedgerParseError(message)

    monkeypatch.setattr(pr_cost_ledger, "_write_pr_cost_ledger_file", refuse)


def _too_recently_merged_line(pr_number: int, *, refused: bool) -> str:
    """The as-of line at the default window."""
    ending = "refusing" if refused else "skipped"
    return f"pr-cost:   PR #{pr_number} merged too recently (as-of window is 3d) -- {ending}"


_SHARED_NAME_ROW_LINE_STEM = "several merged PRs share this head branch name -- the row went to"
_SHARED_NAME_WARNING_STEM = "WARNING: several merged PRs share this head branch name"
_SHARED_NAME_CLOSING_STEM = "a head branch name that several merged PRs share was not recorded"


def _shared_name_row_line(pr_number: int) -> str:
    return (
        f"pr-cost:   {_SHARED_NAME_ROW_LINE_STEM} PR #{pr_number}, the newest, and holds all of the branch's local"
        " spend; see docs/pr-cost.md"
    )


def _shared_name_warning_line(pr_number: int) -> str:
    """The warning at the default window."""
    return (
        f"pr-cost:   {_SHARED_NAME_WARNING_STEM}, and the newest, PR #{pr_number}, merged too recently (as-of window"
        " is 3d) -- the cost of this shared name is not recorded in this run and can be lost; see docs/pr-cost.md"
    )


def _shared_name_closing_line(*entries: str) -> str:
    """`entries` name each PR as the line does: `PR #N`, or `account-K PR #N` under --all-accounts."""
    return (
        f"pr-cost: the cost of {_SHARED_NAME_CLOSING_STEM}, because the newest PR on it merged too recently"
        f" ({', '.join(entries)}); see docs/pr-cost.md"
    )
