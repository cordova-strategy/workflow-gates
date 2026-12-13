"""The --pass-kind values and rejection text `review-ledger.sh` emits, spelled out for every test that asserts them.

A change to the script's wording or value set fails those tests until this one module follows it.
"""
from __future__ import annotations

PASS_KINDS = ("staged", "cumulative", "review-pr", "other")

PASS_KIND_MISSING_MESSAGE = "--pass-kind is required and missing"

PASS_KIND_LISTING = "Pass one of: staged, cumulative, review-pr, other\n"


def pass_kind_unknown_message(value: str) -> str:
    return f"--pass-kind '{value}' is not a pass kind"
