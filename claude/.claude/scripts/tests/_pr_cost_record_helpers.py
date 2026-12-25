"""New helpers that pr-cost --record tests share go here, because _pr_cost_helpers.py is at the line limit."""
from __future__ import annotations

import subprocess
from pathlib import Path

from ._pr_cost_helpers import _fake_pr_cost_subprocess_run
from .conftest import _priced, _write_jsonl


def _write_account_session(root: Path, branch: str = "feature-a") -> None:
    """One small priced session under an --all-accounts root's test project."""
    (root / "-home-user-testrepo").mkdir(parents=True, exist_ok=True)
    _write_jsonl(root / "-home-user-testrepo" / "sess.jsonl", [_priced("claude-sonnet-5", input=1_000, branch=branch)])


def _gh_pr_view_calls(call_log: list[list[str]]) -> list[list[str]]:
    return [cmd for cmd in call_log if cmd[:3] == ["gh", "pr", "view"]]


def _stub_merged_prs(monkeypatch, *merged_prs: dict) -> list[list[str]]:
    call_log: list[list[str]] = []
    monkeypatch.setattr(subprocess, "run", _fake_pr_cost_subprocess_run(merged_prs=list(merged_prs), call_log=call_log))
    return call_log


def _viewed_pr_numbers(call_log: list[list[str]]) -> list[str]:
    return [cmd[3] for cmd in _gh_pr_view_calls(call_log)]


def _too_recently_merged_line(pr_number: int, *, refused: bool) -> str:
    """The as-of line at the default window."""
    ending = "refusing" if refused else "skipped"
    return f"pr-cost:   PR #{pr_number} merged too recently (as-of window is 3d) -- {ending}"
