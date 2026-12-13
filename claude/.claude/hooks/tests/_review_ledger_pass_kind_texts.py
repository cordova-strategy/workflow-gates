"""The schema version, --pass-kind values and rejection text `review-ledger.sh` emits, spelled out for the tests.

A change to the script's wording, value set or schema version fails those tests until this one module follows it.
"""
from __future__ import annotations

CURRENT_SCHEMA_VERSION = 8

PASS_KINDS = ("staged", "cumulative", "review-pr", "other")

PASS_KIND_MISSING_MESSAGE = "--pass-kind is required and missing"

PASS_ONE_OF_PREFIX = "Pass one of: "

PASS_KIND_LISTING = f"{PASS_ONE_OF_PREFIX}{', '.join(PASS_KINDS)}\n"


def pass_kind_unknown_message(value: str) -> str:
    return f"--pass-kind '{value}' is not a pass kind"


def words_listed_after_pass_one_of(stderr: str) -> set[str]:
    listing = stderr.split(PASS_ONE_OF_PREFIX, 1)[1].splitlines()[0]
    return {word.strip() for word in listing.split(",")}
