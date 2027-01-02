"""Direct tests for pick-open-pr-per-branch.py, which cleanup-idle-open-pr-worktrees.sh runs on `gh pr list` rows."""
from __future__ import annotations

from helpers import SCRIPTS_DIR

from ._row_script_helpers import run_script_on_json_rows

_SCRIPT = SCRIPTS_DIR / "pick-open-pr-per-branch.py"


def _row(branch: str, number: int, *, is_draft: bool = False, updated_at: str = "2026-05-01T12:00:00Z") -> dict:
    return {"headRefName": branch, "number": number, "isDraft": is_draft, "updatedAt": updated_at}


def _pick(rows: list[dict]) -> str:
    return run_script_on_json_rows(_SCRIPT, rows)


def test_the_lowest_numbered_pr_supplies_every_field_for_a_shared_branch_name():
    rows = [
        _row("feat/shared", 20, is_draft=True, updated_at="2026-05-03T12:00:00Z"),
        _row("feat/shared", 8, updated_at="2026-04-01T12:00:00Z"),
        _row("feat/shared", 15, is_draft=True, updated_at="2026-05-02T12:00:00Z"),
    ]

    assert _pick(rows) == "feat/shared\t8\t0\t2026-04-01T12:00:00Z\n"


def test_the_draft_column_is_one_only_for_a_draft_pr():
    rows = [
        _row("feat/draft", 1, is_draft=True, updated_at="2026-05-01T12:00:00Z"),
        _row("feat/ready", 2, updated_at="2026-05-02T12:00:00Z"),
    ]

    assert _pick(rows) == (
        "feat/draft\t1\t1\t2026-05-01T12:00:00Z\n"
        "feat/ready\t2\t0\t2026-05-02T12:00:00Z\n"
    )
