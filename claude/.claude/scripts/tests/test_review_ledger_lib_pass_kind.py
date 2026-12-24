"""Tests for the pass-kind functions in claude/.claude/scripts/_review-ledger-lib.sh."""
from __future__ import annotations

import sys

import pytest
from helpers import CLAUDE_DIR

# claude/.claude/ itself, so `hooks.tests...` below resolves, as in test_review_ledger_lib.py.
sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._review_ledger_helpers import (  # noqa: E402
    CURRENT_SCHEMA_VERSION,
    PASS_KIND_LISTING,
    PASS_KIND_MISSING_MESSAGE,
    PASS_KINDS,
    pass_kind_conflict_notice,
    pass_kind_unknown_message,
)

from ._review_ledger_lib_helpers import _call, _write_ledger  # noqa: E402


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


def _stored_row(
    session_id: str = "session-a", round: int = 1, pass_kind: str = "staged", disposition: str = "ADDRESS"
) -> dict:
    return {
        "schema_version": CURRENT_SCHEMA_VERSION,
        "session_id": session_id,
        "round": round,
        "pass_kind": pass_kind,
        "disposition": disposition,
    }


def _note_conflict(
    ledger, session_id: str = "session-a", round: str = "1", pass_kind: str = "cumulative", disposition: str = "ADDRESS"
):
    return _call("_review_ledger_note_pass_kind_conflict", str(ledger), session_id, round, pass_kind, disposition)


class TestNotePassKindConflict:
    def test_a_stored_row_of_another_kind_in_the_same_round_prints_a_notice_naming_the_stored_kind(self, tmp_path):
        ledger = _write_ledger(
            tmp_path / "ledger.jsonl", [_stored_row(session_id="session-a", round=1, pass_kind="staged")]
        )

        result = _note_conflict(ledger, session_id="session-a", round="1", pass_kind="cumulative")

        assert result.returncode == 0, result.stderr
        assert pass_kind_conflict_notice("1", "staged") in result.stderr

    def test_a_stored_row_of_the_same_kind_prints_nothing(self, tmp_path):
        ledger = _write_ledger(tmp_path / "ledger.jsonl", [_stored_row(pass_kind="cumulative")])

        result = _note_conflict(ledger, pass_kind="cumulative")

        assert (result.returncode, result.stderr) == (0, "")

    @pytest.mark.parametrize(
        "other_row",
        [
            pytest.param(_stored_row(round=2), id="another round"),
            pytest.param(_stored_row(session_id="session-b"), id="another session"),
            pytest.param({"schema_version": 7, "session_id": "session-a", "round": 1}, id="a row below schema 8"),
            pytest.param({"session_id": "session-a", "round": 1}, id="a row with no schema version"),
        ],
    )
    def test_a_row_outside_the_round_or_below_schema_8_prints_nothing(self, tmp_path, other_row):
        ledger = _write_ledger(tmp_path / "ledger.jsonl", [other_row])

        result = _note_conflict(ledger, pass_kind="cumulative")

        assert (result.returncode, result.stderr) == (0, "")

    @pytest.mark.parametrize("disposition", ["CONSULT", "STOP"])
    def test_a_stored_consult_or_stop_row_of_another_kind_is_not_a_round_member_and_prints_nothing(
        self, tmp_path, disposition
    ):
        ledger = _write_ledger(tmp_path / "ledger.jsonl", [_stored_row(pass_kind="staged", disposition=disposition)])

        result = _note_conflict(ledger, pass_kind="cumulative")

        assert (result.returncode, result.stderr) == (0, "")

    @pytest.mark.parametrize("disposition", ["CONSULT", "STOP"])
    def test_appending_a_consult_or_stop_row_prints_nothing_against_a_stored_finding_row_of_another_kind(
        self, tmp_path, disposition
    ):
        ledger = _write_ledger(tmp_path / "ledger.jsonl", [_stored_row(pass_kind="staged")])

        result = _note_conflict(ledger, pass_kind="cumulative", disposition=disposition)

        assert (result.returncode, result.stderr) == (0, "")

    def test_a_missing_ledger_file_prints_nothing_and_returns_zero(self, tmp_path):
        result = _note_conflict(tmp_path / "absent.jsonl")

        assert (result.returncode, result.stderr) == (0, "")

    def test_a_stored_kind_holding_a_control_character_is_printed_without_it(self, tmp_path):
        ledger = _write_ledger(
            tmp_path / "ledger.jsonl", [_stored_row(session_id="session-a", round=1, pass_kind="bad\x1b[31mkind")]
        )

        result = _note_conflict(ledger, session_id="session-a", round="1", pass_kind="cumulative")

        assert "\x1b" not in result.stderr
        assert pass_kind_conflict_notice("1", "bad [31mkind") in result.stderr
