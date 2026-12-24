"""Stored review-round rules, and ledger rows seeded under them, for the pr-cost tests and the reports that read its
ledger.

The rule numbers and the refusal text are spelled out, not read from the code under test, so a change there fails a
test.
"""
from datetime import date, datetime, timedelta
from pathlib import Path

from transcript_analysis import pr_cost_ledger

from ._pr_cost_helpers import _CAPTURED_AT_FORMAT, _ledger_rows, _run_record

# A stored review_rounds rule below the current one that round reports still read.
_OLDER_COMPARABLE_RULE = 2
# A rule above _OLDER_COMPARABLE_RULE that round reports also read.
_HIGHER_COMPARABLE_RULE = 3
# A stored rule that round reports exclude and a plain --record re-records.
_RULE_BELOW_EVERY_COMPARABLE = 1
_REASON_LESS_COMPLETE = "the new cell shows fewer rounds or agents for a skill under a comparable round rule"


def _older_rule_row_of(current_row: dict, row_changes=lambda current_row: {}) -> dict:
    """A copy of `current_row` whose cell sits below every comparable rule and holds an extra code-review
    round, so only a re-record can correct it."""
    current_rounds = current_row["review_rounds"]["rounds"]
    older_rate_stamp = date.fromisoformat(current_row["rate_stamp"]) - timedelta(days=1)
    older_captured_at = datetime.strptime(current_row["captured_at"], _CAPTURED_AT_FORMAT) - timedelta(days=1)
    return {
        **current_row,
        "captured_at": older_captured_at.strftime(_CAPTURED_AT_FORMAT),
        "rate_stamp": older_rate_stamp.isoformat(),
        "cache_read_usd": current_row["cache_read_usd"] + 1.0,
        "review_rounds": {
            "rule": _RULE_BELOW_EVERY_COMPARABLE,
            "rounds": {**current_rounds, "code-review": [*current_rounds["code-review"], current_rounds["code-review"][0]]},
        },
        **row_changes(current_row),
    }


def _record_then_replace_row(fake_projects, ledger_path: Path, replacement_of) -> dict:
    """Records the corpus through a real run, then replaces that row with `replacement_of(row)`. The writer refuses
    to change a row already on disk, so the ledger file is replaced rather than rewritten."""
    _run_record(fake_projects)
    (current_row,) = _ledger_rows(ledger_path)
    replacement_row = replacement_of(current_row)
    ledger_path.unlink()
    pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, [replacement_row])
    return replacement_row


def _seed_an_older_rule_row(fake_projects, ledger_path: Path, row_changes=lambda current_row: {}) -> dict:
    """Leaves the ledger holding the older-rule copy (_older_rule_row_of) of the row a real run records."""
    return _record_then_replace_row(
        fake_projects, ledger_path, lambda current_row: _older_rule_row_of(current_row, row_changes),
    )


def _record_then_restamp(fake_projects, ledger_path: Path, rule: int) -> None:
    """Leaves the ledger holding the row a real run records, its cell restamped with `rule`."""
    _record_then_replace_row(
        fake_projects, ledger_path,
        lambda current_row: {**current_row, "review_rounds": {**current_row["review_rounds"], "rule": rule}},
    )
