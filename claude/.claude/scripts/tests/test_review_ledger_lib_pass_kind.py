"""Tests for `_review_ledger_validate_pass_kind` in claude/.claude/scripts/_review-ledger-lib.sh."""
from __future__ import annotations

import sys

import pytest
from helpers import CLAUDE_DIR

# claude/.claude/ itself, so `hooks.tests...` below resolves, as in test_review_ledger_lib.py.
sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._review_ledger_pass_kind_texts import (  # noqa: E402
    PASS_KIND_LISTING,
    PASS_KIND_MISSING_MESSAGE,
    PASS_KINDS,
    pass_kind_unknown_message,
)

from .test_review_ledger_lib import _call  # noqa: E402


class TestValidatePassKind:
    @pytest.mark.parametrize("pass_kind", PASS_KINDS)
    def test_each_pass_kind_is_accepted(self, pass_kind):
        result = _call("_review_ledger_validate_pass_kind", pass_kind)

        assert result.returncode == 0, result.stderr

    def test_an_empty_value_is_rejected_with_the_missing_line(self):
        result = _call("_review_ledger_validate_pass_kind", "")

        assert result.returncode == 1
        assert PASS_KIND_MISSING_MESSAGE in result.stderr
        assert result.stderr.endswith(PASS_KIND_LISTING)

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param("Staged", id="wrong case"),
            pytest.param(" staged", id="leading space"),
            pytest.param("staged ", id="trailing space"),
            pytest.param("review_pr", id="underscore"),
            pytest.param("cumulative-pass", id="extra word"),
        ],
    )
    def test_a_value_outside_the_four_is_rejected_with_the_unknown_line_listing_all_four(self, value):
        result = _call("_review_ledger_validate_pass_kind", value)

        assert result.returncode == 1
        assert pass_kind_unknown_message(value) in result.stderr
        assert result.stderr.endswith(PASS_KIND_LISTING)
