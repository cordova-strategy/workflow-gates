"""Pins on the second-noise-verdict stop in code-review's round-cap region."""
from __future__ import annotations

import pytest
from _skill_md_helpers import _normalized_anchor_text, _skill_file


class TestRoundCapSecondNoiseVerdictStop:
    """Wiring-presence tripwires on the round-cap region's second-noise-verdict stop and its verdict record.
    The region has no whole-text pin, so each load-bearing clause is named here."""

    def _region_text(self) -> str:
        return _normalized_anchor_text(
            _skill_file("code-review"), "DISPOSITION_RULE:code-review-round-cap-consult-verdict"
        )

    @pytest.mark.parametrize(
        "clause",
        [
            pytest.param(
                "When this round has a finding and the ledger holds two or more `noise` `CONSULT` rows in any rounds, "
                "this verdict's own included, the verdict is also a blocking stop-and-ask",
                id="fires-with-a-finding-and-two-noise-rows-in-any-round-its-own-included",
            ),
            pytest.param(
                '`"disposition":"CONSULT","rationale":"noise"`', id="greps-the-shown-disposition-and-rationale-run",
            ),
            pytest.param("Treat an uncertain count as two", id="treats-an-uncertain-count-as-two"),
            pytest.param(
                "Ask once this round's findings are tagged, before any is logged or fixed",
                id="asks-once-before-any-finding-is-logged-or-fixed",
            ),
            pytest.param(
                "before retrying the denied spawn, log it with "
                "`~/.claude/scripts/review-ledger.sh append code-review --disposition CONSULT "
                "--rationale '<verdict>' --round <N> --pass-kind <kind>`",
                id="logs-the-verdict-before-retrying-the-denied-spawn",
            ),
            pytest.param(
                "An append that still fails after one retry is a blocking stop", id="a-failed-verdict-append-stops",
            ),
            pytest.param(
                "deliberately for every verdict alike", id="the-failed-append-stop-is-uniform-across-verdicts",
            ),
            pytest.param("A re-plan does not reset the count", id="a-re-plan-does-not-reset-the-noise-count"),
            pytest.param(
                "An `unchanged` after the append is uncertain, not zero", id="unchanged-after-the-append-is-uncertain",
            ),
            pytest.param(
                "naming the trigger (the two rows' rounds, or \"ledger read failed, count unknown\")",
                id="the-stop-names-its-trigger",
            ),
            pytest.param(
                "dedups to no new row, so count a repeated noise verdict as one more yourself",
                id="a-deduped-repeat-noise-verdict-is-counted-by-the-session",
            ),
            pytest.param(
                "At a `/ready-for-review` step-4 denial, relay the verdict to the engineer and log no CONSULT row, "
                "so a step-4 verdict is not counted",
                id="a-step-4-denial-verdict-is-relayed-and-not-counted",
            ),
            pytest.param(
                "where `<verdict>` is `re-plan`, `noise` or `one-defect`", id="names-the-three-verdict-words",
            ),
        ],
    )
    def test_region_carries_clause(self, clause: str) -> None:
        assert clause in self._region_text(), f"the round-cap region no longer carries {clause!r}"

    def test_first_verdict_is_the_re_plan_verdict(self) -> None:
        """The second-noise stop's *Re-plan* option points at the first verdict by position."""
        region_text = self._region_text()
        first_bullet_start = region_text.find("- **")
        assert first_bullet_start != -1 and region_text[first_bullet_start + len("- **") :].startswith(
            "Foundation is wrong"
        ), "the round-cap consult region's first verdict bullet must be the re-plan verdict (`Foundation is wrong`)"

    def test_the_three_options_appear_in_order(self) -> None:
        region_text = self._region_text()
        positions = [
            region_text.find(label)
            for label in ("*Ship with the live DEFER and SETTLED rows.*", "*Re-plan*", "*Continue review*")
        ]
        assert -1 not in positions and positions == sorted(positions), (
            "the second-noise-verdict stop must offer ship, re-plan, then continue, in that order"
        )

    def test_ship_leaves_an_invariant_finding_to_the_invariant_rules_own_stop(self) -> None:
        region_text = self._region_text()
        ship_label = "*Ship with the live DEFER and SETTLED rows.*"
        carve_out_sentence = (
            "A finding the enforcement-invariant rule covers is outside this answer "
            "and takes that rule's own stop, which names it."
        )
        notice_then_log_sentence = (
            "Give the contradiction route's notice, then log each other finding as that route logs a human keep"
        )
        ship_label_position = region_text.find(ship_label)
        assert ship_label_position != -1, f"the round-cap region no longer carries the Ship label {ship_label!r}"
        ship_label_end = ship_label_position + len(ship_label)
        replan_label_start = region_text.find("*Re-plan*", ship_label_end)
        assert replan_label_start != -1, "the round-cap region carries no *Re-plan* label after the Ship label"
        ship_segment = region_text[ship_label_end:replan_label_start]
        carve_out_position = ship_segment.find(carve_out_sentence)
        assert carve_out_position != -1, (
            f"the Ship segment no longer carries the carve-out sentence {carve_out_sentence!r}"
        )
        notice_then_log_position = ship_segment.find(notice_then_log_sentence)
        assert notice_then_log_position != -1, (
            f"the Ship segment no longer carries the notice-then-log sentence {notice_then_log_sentence!r}"
        )
        assert carve_out_position < notice_then_log_position, (
            "the Ship segment must state the carve-out sentence before the notice-then-log sentence"
        )
