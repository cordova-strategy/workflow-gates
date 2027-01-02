"""The cost ledger's row builder and the "today" that record tests inject."""
from __future__ import annotations

from datetime import date

# The "today" record tests inject, a Wednesday in ISO week 2026-W24. Under the default cleanupPeriodDays,
# --record can write the closed weeks 2026-W21 to 2026-W23, and 2026-W20 is too old.
_COST_LEDGER_RECORD_TODAY = date(2026, 6, 10)


def _cost_ledger_row(**overrides) -> dict:
    """A complete, valid cost-ledger row."""
    row = {
        "week": "2026-W20", "machine": "m1", "rates": "2026-08-02", "usd": 12.5,
        "context_pct": 10.0, "opus_pct": 5.0, "ge200k_pct": 10.0,
        "denials": 2, "reviewer_gap_pp": 3.5, "note": "baseline",
    }
    row.update(overrides)
    return row
