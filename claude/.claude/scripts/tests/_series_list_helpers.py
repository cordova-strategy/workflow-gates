"""Builds `Series:` lists in the fixed format, which is spelled out here rather than read from plan_series.py."""
from __future__ import annotations

OLD_FORMAT_SERIES = "Series: the first PR adds one thing, and the next adds another.\n"


def series_item(number: int, branch: str, scope: str = "one change \u2014 a small one") -> str:
    return f"{number}. `{branch}`: {scope}"


def series_text(*item_lines: str) -> str:
    return "Series:\n\n" + "".join(line + "\n" for line in item_lines)


def series_list(*branches: str) -> str:
    return series_text(*(series_item(number, branch) for number, branch in enumerate(branches, start=1)))
