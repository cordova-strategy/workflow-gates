"""Direct tests for classify-branch-prs.py, which cleanup-merged-branches.sh runs on one branch's `gh pr list` rows."""
from __future__ import annotations

import pytest
from helpers import SCRIPTS_DIR

from ._row_script_helpers import run_script_on_json_rows

_SCRIPT = SCRIPTS_DIR / "classify-branch-prs.py"
_TIP = "a" * 40
_OTHER_HEAD = "b" * 40
_THIRD_HEAD = "c" * 40


def _row(number: int, state: str, *, merged_at: str | None = None, head: str = _OTHER_HEAD) -> dict:
    return {"number": number, "state": state, "mergedAt": merged_at, "headRefOid": head}


def _classify(rows: list[dict]) -> str:
    return run_script_on_json_rows(_SCRIPT, rows, _TIP)


def test_an_open_pr_wins_over_a_merged_pr_whose_head_is_the_tip():
    rows = [_row(4, "MERGED", merged_at="2026-05-01T10:00:00Z", head=_TIP), _row(9, "OPEN")]

    assert _classify(rows) == "open:9\n"


def test_a_merged_pr_whose_head_is_the_tip_is_reported_with_its_merge_date():
    rows = [
        _row(3, "MERGED", merged_at="2026-04-02T10:00:00Z"),
        _row(4, "MERGED", merged_at="2026-05-01T10:00:00Z", head=_TIP),
    ]

    assert _classify(rows) == "matched:4:2026-05-01\n"


def test_merged_prs_with_other_heads_are_listed_in_the_order_gh_returned_them():
    rows = [
        _row(7, "MERGED", merged_at="2026-04-02T10:00:00Z", head=_OTHER_HEAD),
        _row(12, "MERGED", merged_at="2026-05-01T10:00:00Z", head=_THIRD_HEAD),
        _row(5, "MERGED", merged_at="2026-03-03T10:00:00Z", head=_OTHER_HEAD),
    ]

    assert _classify(rows) == (
        f"stale:7,{_OTHER_HEAD},2026-04-02 12,{_THIRD_HEAD},2026-05-01 5,{_OTHER_HEAD},2026-03-03\n"
    )


@pytest.mark.parametrize(
    "rows",
    [[], [_row(5, "CLOSED", head=_TIP)]],
    ids=["no-prs", "closed-unmerged-with-null-merged-at"],
)
def test_a_branch_with_no_open_or_merged_pr_is_none(rows):
    assert _classify(rows) == "none\n"
