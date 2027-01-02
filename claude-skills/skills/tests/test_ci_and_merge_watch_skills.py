"""The background watches a session starts."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from _skill_md_helpers import (
    _all_skill_runtime_paths,
    _assert_phrase_in_section,
    _assert_pinned_clause_right_bounded,
    _owning_skill_name,
    _raw_heading_section_text,
    _skill_file,
)

# pyproject.toml's pythonpath also puts claude/.claude/tests on the import
# path, where these shared test helpers live.
from helpers import MERGE_WATCH_INSTALLED_PATH

_READY_FOR_REVIEW_CI_WATCH_HEADING = "## CI watch (out-of-band)"

# CI watch's "Land the fix" item routes a CI fix through the Overview's
# fix-loop rule instead of restating a separate push-then-loop mechanic, so
# a CI fix gets the same full cumulative re-review as a local-failure fix.
_PINNED_CI_LAND_THE_FIX_CLAUSE = (
    "**Land the fix.** Step 9 removed this session's active marker and "
    "`require-ready-for-review.sh` denies a push without one, so re-run "
    "step 0's `marker.sh activate` command, then treat the fix as a "
    "step-2 failure's fix under the Overview's fix-loop rule, which "
    "carries it through step 9. If it stops early, run step 9."
)


class TestReadyForReviewCiWatchLandsFixUnderFixLoopRule:
    """Pin the CI watch's "Land the fix" item, which routes the fix through
    the Overview's fix-loop rule. That rule gives a CI fix the same fresh
    cumulative review as a local-failure fix.
    """

    def test_land_the_fix_clause_matches_live_text(self) -> None:
        raw_section = _raw_heading_section_text(
            _skill_file("ready-for-review"), _READY_FOR_REVIEW_CI_WATCH_HEADING
        )
        pinned_text = " ".join(_PINNED_CI_LAND_THE_FIX_CLAUSE.split())
        _assert_pinned_clause_right_bounded(
            pinned_text,
            raw_section,
            context="ready-for-review/SKILL.md: CI watch's 'Land the fix' clause no longer matches.",
        )


def test_no_skill_md_names_gh_pr_checks() -> None:
    """Text-match tripwire, not a parse: bare `gh pr checks` fails under a
    fine-grained PAT, so skills point at `ci-watch.sh`, which sends its Checks
    reads through `CI_CHECKS_GH_TOKEN`. The path-set assertion keeps an empty
    scan from passing.
    """
    runtime_paths = _all_skill_runtime_paths()
    scanned_skill_names = {_owning_skill_name(path) for path in runtime_paths}
    assert {"ready-for-review", "pr-description"} <= scanned_skill_names
    offending_paths = [str(path) for path in runtime_paths if "gh pr checks" in path.read_text()]
    assert not offending_paths, (
        f"{offending_paths}: name `ci-watch.sh` instead of `gh pr checks`, which "
        "fails under a fine-grained PAT"
    )


_CI_WATCH_CHECKS_ROW_PREFIX = "| `CI_RESULT: checks"
_CI_WATCH_CATCH_ALL_ROW = "| Any other `CI_RESULT` line | Report its reason for PR `<n>`, then stop. |"
_CI_WATCH_NO_CI_REPORT_RE = re.compile(r"\bno ci\b", re.IGNORECASE)
_CI_WATCH_NO_CHECK_TOKEN_RE = re.compile(r"\b(?:none|unregistered)\b")


def test_ci_watch_token_table_reports_no_check_tokens_by_reason_not_as_no_ci() -> None:
    """Text-match tripwire, not a parse: `CI_RESULT: none` and `unregistered`
    mean no check registered within the retry window, not that the PR has no
    CI. The token table keeps its `checks` row and its catch-all row, which
    reports the line's own reason, and no row maps either token to a "no CI"
    report.
    """
    raw_section = _raw_heading_section_text(
        _skill_file("ready-for-review"), _READY_FOR_REVIEW_CI_WATCH_HEADING
    )
    section_lines = raw_section.splitlines()
    header_index = next(
        (index for index, line in enumerate(section_lines) if line.startswith("| Terminal line")),
        None,
    )
    assert header_index is not None, "ready-for-review/SKILL.md: CI watch token table is missing."
    table_rows = []
    for line in section_lines[header_index + 2 :]:
        if not line.startswith("|"):
            break
        table_rows.append(line)

    assert any(row.startswith(_CI_WATCH_CHECKS_ROW_PREFIX) for row in table_rows), (
        "ready-for-review/SKILL.md: CI watch token table lost its `checks` row."
    )
    _assert_pinned_clause_right_bounded(
        _CI_WATCH_CATCH_ALL_ROW,
        raw_section,
        context="ready-for-review/SKILL.md: CI watch token table's catch-all row no longer matches.",
    )
    no_ci_rows = [
        row
        for row in table_rows
        if _CI_WATCH_NO_CHECK_TOKEN_RE.search(row) and _CI_WATCH_NO_CI_REPORT_RE.search(row)
    ]
    assert not no_ci_rows, (
        f"ready-for-review/SKILL.md: {no_ci_rows} maps `none` or `unregistered` to a "
        "'no CI' report, but those tokens mean no check registered within the retry window."
    )


_HANDOFF_SECTION_3_HEADING = "## §3 Next concrete step (safe to execute autonomously)"

# Only the command is pinned, so that a changed path or flag fails here.
_MERGE_WATCH_PHRASE_PINS: tuple[tuple[Path, str, str, str], ...] = (
    (
        _skill_file("ready-for-review"),
        _READY_FOR_REVIEW_CI_WATCH_HEADING,
        f"`{MERGE_WATCH_INSTALLED_PATH} <pr-url>`",
        "ready-for-review-starts-merge-watch",
    ),
    (
        _skill_file("handoff"),
        _HANDOFF_SECTION_3_HEADING,
        f"`{MERGE_WATCH_INSTALLED_PATH} <pr-url>`",
        "handoff-3-restarts-merge-watch",
    ),
)


@pytest.mark.parametrize(
    ("doc_path", "section_heading", "phrase"),
    [
        pytest.param(doc_path, section_heading, phrase, id=pin_id)
        for doc_path, section_heading, phrase, pin_id in _MERGE_WATCH_PHRASE_PINS
    ],
)
def test_pinned_phrase_present_in_section(
    doc_path: Path, section_heading: str, phrase: str
) -> None:
    """Claims presence only, not that any session follows the phrase."""
    _assert_phrase_in_section(doc_path, section_heading, phrase)
