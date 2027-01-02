"""Which ISO weeks `cost-ledger --record` may write: the week arithmetic, and
the window each scanned account's cleanupPeriodDays allows.

Imports session_scan by module (attribute access, not by name) -- see
scope.py's own top-of-file comment for why.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from transcript_analysis import session_scan

# The doc that --record's messages about which weeks it writes point to.
_COST_LEDGER_DOC = "docs/cost-ledger.md"

# Claude Code's documented default for cleanupPeriodDays, the age at which it deletes transcripts
# (https://code.claude.com/docs/en/settings).
_CLEANUP_PERIOD_DAYS_DEFAULT = 30
# The widest window --record works in, whatever the setting: raising cleanupPeriodDays does not bring
# back transcripts deleted under the old value.
_RETENTION_WINDOW_MAX_DAYS = 30
# Below this, there are days of the week on which no closed week is still whole.
_CLEANUP_PERIOD_DAYS_MIN = 14


def _week_label(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _week_monday(week_str: str) -> date:
    year, week = week_str.split("-W")
    return date.fromisocalendar(int(year), int(week), 1)


def _week_bounds(week_str: str) -> tuple[float, float]:
    """The week's Monday-through-next-Monday UTC boundary as epoch seconds, end exclusive."""
    monday = _week_monday(week_str)
    start_ts = datetime(monday.year, monday.month, monday.day, tzinfo=UTC).timestamp()
    return start_ts, start_ts + 7 * 86400


def _window_weeks(today: date, window_days: int) -> list[str]:
    """The closed ISO weeks whose Monday is fewer than window_days days before today, oldest first."""
    monday = today - timedelta(days=today.weekday(), weeks=1)
    weeks: list[str] = []
    while (today - monday).days < window_days:
        weeks.append(_week_label(monday))
        monday -= timedelta(weeks=1)
    return weeks[::-1]


def _last_recordable_day(week_str: str, window_days: int) -> date:
    return _week_monday(week_str) + timedelta(days=window_days - 1)


def _account_cleanup_period_days(settings_path: Path) -> int:
    """cleanupPeriodDays from one account's settings.json, or Claude Code's
    default when the file or the key is absent. Raises ValueError, whose text
    carries neither the path nor the value, when the file cannot be read or the
    value is not a positive integer."""
    try:
        text = settings_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _CLEANUP_PERIOD_DAYS_DEFAULT
    except (OSError, UnicodeDecodeError):
        raise ValueError("settings.json cannot be read") from None
    try:
        settings = json.loads(text)
    except ValueError:
        raise ValueError("settings.json is not valid JSON") from None
    if not isinstance(settings, dict):
        raise ValueError("settings.json is not a JSON object")
    days = settings.get("cleanupPeriodDays", _CLEANUP_PERIOD_DAYS_DEFAULT)
    # type(), not isinstance(): a JSON boolean loads as bool, which is an int subclass.
    if type(days) is not int or days < 1:
        raise ValueError("cleanupPeriodDays in settings.json is not a positive whole number")
    return days


def _retention_window_days(roots: Sequence[Path]) -> int:
    """How many days back a week's Monday may lie for the week to be recorded:
    the lowest cleanupPeriodDays among the scanned accounts, capped. Exits 1 on
    a setting that cannot be used, naming the account by its account-N number."""
    ordinals = session_scan._redaction_ordinals(roots)
    window_days = _RETENTION_WINDOW_MAX_DAYS
    for root in roots:
        account = f"account-{ordinals[root.resolve()]}"
        try:
            days = _account_cleanup_period_days(root.parent / "settings.json")
        except ValueError as exc:
            print(f"cost-ledger: {account}: {exc}; nothing recorded. See {_COST_LEDGER_DOC}", file=sys.stderr)
            sys.exit(1)
        if days < _CLEANUP_PERIOD_DAYS_MIN:
            print(
                f"cost-ledger: {account}: cleanupPeriodDays is {days}, below the {_CLEANUP_PERIOD_DAYS_MIN}"
                " that --record needs; nothing recorded. Raise cleanupPeriodDays in that account's"
                " settings.json, scan fewer accounts, or turn cost_ledger_recording off. Weeks closed"
                f" before a raise can be recorded short. See {_COST_LEDGER_DOC}",
                file=sys.stderr,
            )
            sys.exit(1)
        window_days = min(window_days, days)
    return window_days
