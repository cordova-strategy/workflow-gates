"""Tests for transcript_analysis/routing_study.py's plain functions and CLI wiring.

The command's end-to-end runs are in test_transcript_routing_study_command.py.
"""
from __future__ import annotations

import random

import pytest
from transcript_analysis import cli, pricing, review_rounds, routing_guard, routing_study

from ._pr_cost_helpers import _UNCOLLECTED_COLUMNS, _priceable_round, _review_rounds_cell
from ._pr_cost_round_rule_helpers import _OLDER_COMPARABLE_RULE
from ._routing_guard_helpers import _log_row, _write_log
from ._routing_study_helpers import (
    _BELOW_FLOOR_PREFIX,
    _BETTER,
    _BETTER_AND_NO_DIFFERENCE,
    _CANT_TELL,
    _EARLY_LOOK_LEVEL,
    _FINAL_LOOK_LEVEL,
    _FLOOR,
    _LOOK_ERROR_SHARES,
    _NO_DIFFERENCE,
    _OLDER_RULE_LINE_MARKER,
    _ORIGIN_HOST,
    _ORIGIN_REPO,
    _RUN_FILE_BLANKED_CELLS,
    _RUN_FILE_FILLED_CELLS,
    _RUN_FILE_HEADER_LINE,
    _STUDY_MODEL,
    _WORSE,
    _WORSE_AND_NO_DIFFERENCE,
    _breakdown,
    _definite_line,
    _kept_row,
    _labelled_line,
    _local_rows_line,
    _no_look_line,
    _older_rule_line,
    _pool_format_refusal,
    _pool_row_refusal,
    _pool_text,
    _provenance_line,
    _record_percentile_levels,
    _rounds_cant_tell_line,
    _run_file_name,
    _source_lines,
    _study_log_row,
)

_ROUNDS_MARGIN = 1.25
_COST_MARGIN = 1.10
_REPLICATES = 10_000
_SEED = 0
# Enough replicates for a hand-listed distribution's extremes to land on both percentile indices at the early looks.
_FEW_REPLICATES = 2_000

_EXCLUDED_NO_CELL = "no review_rounds cell recorded"
_EXCLUDED_MULTI_ROW = "more than one row with a review_rounds cell"
_EXCLUDED_JOIN_LOW = "join confidence low"
_EXCLUDED_RULE = "review-round rule not comparable with the current one"
_EXCLUDED_UNPRICEABLE_ROUND = "a round this checkout cannot price"
_EXCLUDED_NO_CODE_REVIEW = "no code-review round before merge"
_EXCLUDED_COST_SHORT = "model_breakdown cell empty or unpriceable, or a turn left out of it"
_EXCLUDED_NO_SIZE_BUCKET = "changed-line count in no size bucket"
_EXCLUDED_NONE = "logged label none"
_EXCLUSION_ORDER = (
    _EXCLUDED_NO_CELL, _EXCLUDED_MULTI_ROW, _EXCLUDED_JOIN_LOW, _EXCLUDED_RULE, _EXCLUDED_UNPRICEABLE_ROUND,
    _EXCLUDED_NO_CODE_REVIEW, _EXCLUDED_COST_SHORT, _EXCLUDED_NO_SIZE_BUCKET, _EXCLUDED_NONE,
)


def _exclusion_counts(**non_zero: int) -> dict[str, int]:
    """Every exclusion reason in its printed order, zero unless named. Keys are the reasons' own text."""
    counts = dict.fromkeys(_EXCLUSION_ORDER, 0)
    counts.update(non_zero)
    return counts


# A merge time the scenario does not depend on.
_STAND_IN_MERGED_AT = "2026-08-02T10:00:00Z"


def _pr(
    number: int, label: str, *, lines: int, rounds: int, cost: float, merged_at: str = _STAND_IN_MERGED_AT,
    exclusion: str | None = None,
) -> routing_study._StudyPr:
    return routing_study._StudyPr(number, merged_at, lines, label, rounds, cost, exclusion, review_rounds.REVIEW_ROUND_RULE)


def _arm_prs(label: str, count: int, *, first_number: int, lines: int, rounds: int, cost: float) -> list:
    return [_pr(first_number + offset, label, lines=lines, rounds=rounds, cost=cost) for offset in range(count)]


def _groups(*buckets: tuple[list, list]) -> list[tuple[list, list]]:
    """Kept buckets' (off-arm PRs, on-arm PRs), each ordered by PR number as the closed-look function orders them."""
    return [
        (sorted(off, key=lambda pr: pr.number), sorted(on, key=lambda pr: pr.number)) for off, on in buckets
    ]


@pytest.fixture
def few_replicates(monkeypatch):
    monkeypatch.setattr(routing_study, "_BOOTSTRAP_REPLICATES", 200)


class TestSchedule:
    def test_the_schedule_is_three_ascending_positive_counts_with_the_front_loaded_shares(self):
        schedule = routing_study._LOOK_PRS_PER_ARM

        assert len(schedule) == 3
        assert all(isinstance(count, int) and count > 0 for count in schedule)
        assert list(schedule) == sorted(set(schedule))
        assert routing_study._LOOK_ERROR_SHARES == _LOOK_ERROR_SHARES


class TestLoggedLabel:
    @staticmethod
    def _log(tmp_path, *rows):
        path = _write_log(tmp_path, *rows)
        return routing_study._log_timeline(
            routing_guard._read_session_config_keys_log(path, routing_study._EverySessionId()),
        )

    def test_the_latest_row_by_time_wins_when_sessions_sit_out_of_time_order_in_the_file(self, tmp_path):
        log = self._log(
            tmp_path,
            _study_log_row("s-late", "2026-08-01T10:00:00Z", routing="true"),
            _study_log_row("s-early", "2026-08-01T09:00:00Z", routing="false"),
        )

        assert routing_study._logged_label("2026-08-01T11:00:00Z", log) == "on"

    @pytest.mark.parametrize(("later_row_at", "expected"), [
        ("2026-08-01T10:00:00Z", "on"),
        ("2026-08-01T10:00:01Z", "off"),
    ], ids=["row-at-the-merge-taken", "row-a-second-later-not"])
    def test_a_row_at_exactly_the_merge_counts_and_one_a_second_later_does_not(self, tmp_path, later_row_at, expected):
        log = self._log(
            tmp_path,
            _study_log_row("s1", "2026-08-01T09:00:00Z", routing="false"),
            _study_log_row("s1", later_row_at, routing="true"),
        )

        assert routing_study._logged_label("2026-08-01T10:00:00Z", log) == expected

    def test_a_merge_time_with_a_utc_offset_is_compared_as_a_time(self, tmp_path):
        """12:30+02:00 is 10:30Z, so the 11:00Z row comes after the merge though its text sorts first."""
        log = self._log(
            tmp_path,
            _study_log_row("s1", "2026-08-01T10:00:00Z", routing="false"),
            _study_log_row("s1", "2026-08-01T11:00:00Z", routing="true"),
        )

        assert routing_study._logged_label("2026-08-01T12:30:00+02:00", log) == "off"

    def test_a_tie_across_sessions_goes_to_the_last_row_in_the_readers_order(self, tmp_path):
        """The reader groups s2's two rows ahead of s1's, so s1's tied row is last in its order. The file's last line
        and the sorted session ids would both pick s2's."""
        log = self._log(
            tmp_path,
            _study_log_row("s2", "2026-08-01T08:00:00Z", routing="true"),
            _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"),
            _study_log_row("s2", "2026-08-01T09:00:00Z", routing="false"),
        )

        assert routing_study._logged_label("2026-08-01T10:00:00Z", log) == "on"

    def test_a_merge_before_the_first_log_row_reads_none(self, tmp_path):
        log = self._log(tmp_path, _study_log_row("s1", "2026-08-01T09:00:00Z", routing="true"))

        assert routing_study._logged_label("2026-08-01T08:59:59Z", log) == "none"

    @pytest.mark.parametrize("routing", ["unreadable", None], ids=["unreadable", "absent"])
    def test_a_routing_value_with_no_state_reads_none(self, tmp_path, routing):
        log = self._log(tmp_path, _study_log_row("s1", "2026-08-01T09:00:00Z", routing=routing))

        assert routing_study._logged_label("2026-08-01T10:00:00Z", log) == "none"

    @pytest.mark.parametrize("pilot", ["true", "unreadable"])
    def test_another_keys_value_beside_routing_true_does_not_change_the_label(self, tmp_path, pilot):
        """Session config-keys logs can hold `architect_disposition_challenge_pilot`.

        Those PRs stay in the arms unmarked: `docs/design-decisions/review-orchestrator-routing-gate.md` § "Dogfood".
        """
        log = self._log(tmp_path, _log_row(
            "s1", "2026-08-01T09:00:00Z",
            keys={"review_orchestrator_routing": "true", "architect_disposition_challenge_pilot": pilot},
        ))

        assert routing_study._logged_label("2026-08-01T10:00:00Z", log) == "on"

    @pytest.mark.parametrize("status", [routing_guard._LogStatus.ABSENT, routing_guard._LogStatus.UNUSABLE])
    def test_an_absent_or_unusable_log_reads_none(self, status):
        """The log holds an on row before the merge, so only its status can make the label none."""
        log = routing_guard._SessionConfigKeysLog(
            status, rows_by_session={"s1": [routing_guard._LogRow(0.0, {"review_orchestrator_routing": "true"})]},
        )

        assert routing_study._logged_label("2026-08-01T10:00:00Z", routing_study._log_timeline(log)) == "none"


class TestExclusions:
    def test_two_local_accounts_sharing_a_machine_value_drop_their_pr_as_multi_row(self):
        local_rows = [
            ("on", _kept_row(7, machine="zqshared", captured_at="2026-09-01T00:00:00Z")),
            ("on", _kept_row(7, machine="zqshared", captured_at="2026-09-02T00:00:00Z")),
        ]

        prs, excluded = routing_study._study_prs([local_rows], _ORIGIN_HOST, _ORIGIN_REPO)

        assert prs == []
        assert excluded == _exclusion_counts(**{_EXCLUDED_MULTI_ROW: 1})

    def test_a_pr_takes_its_arm_from_the_source_holding_its_cell_row(self):
        cell_source = [("off", _kept_row(8, machine="zqma"))]
        no_cell_source = [("on", _kept_row(8, machine="zqmb", cell=None))]

        prs, _ = routing_study._study_prs([no_cell_source, cell_source], _ORIGIN_HOST, _ORIGIN_REPO)

        assert [(pr.number, pr.label, pr.exclusion) for pr in prs] == [(8, "off", None)]

    def test_a_code_review_round_after_the_merge_leaves_a_pr_with_no_code_review_round(self):
        cell = _review_rounds_cell({
            "code-review": [_priceable_round(after_merge=1)], "ready-for-review": [_priceable_round()],
        })

        prs, excluded = routing_study._study_prs([[("on", _kept_row(9, cell=cell))]], _ORIGIN_HOST, _ORIGIN_REPO)

        assert [pr.exclusion for pr in prs] == [_EXCLUDED_NO_CODE_REVIEW]
        assert excluded == _exclusion_counts(**{_EXCLUDED_NO_CODE_REVIEW: 1})

    @pytest.mark.parametrize("overrides", [
        {"model_breakdown": {}},
        {"unpriced_turns": 2},
        {"invalid_usage_records": 1},
        {"model_breakdown": _breakdown(1_000_000, model="zzunpricedmodelsentinel")},
    ], ids=["empty-object", "unpriced-turns", "invalid-usage-records", "unpriceable-group"])
    def test_a_short_cost_measure_is_excluded_under_the_model_breakdown_reason(self, overrides):
        prs, excluded = routing_study._study_prs(
            [[("on", _kept_row(10, **overrides))]], _ORIGIN_HOST, _ORIGIN_REPO,
        )

        assert [pr.exclusion for pr in prs] == [_EXCLUDED_COST_SHORT]
        assert excluded == _exclusion_counts(**{_EXCLUDED_COST_SHORT: 1})

    def test_none_prs_are_excluded_and_counted(self):
        source = [("none", _kept_row(11)), ("on", _kept_row(13))]

        prs, excluded = routing_study._study_prs([source], _ORIGIN_HOST, _ORIGIN_REPO)

        assert [(pr.number, pr.exclusion) for pr in prs] == [(11, _EXCLUDED_NONE), (13, None)]
        assert excluded == _exclusion_counts(**{_EXCLUDED_NONE: 1})
        assert list(excluded) == list(_EXCLUSION_ORDER)

    def test_rows_of_every_capture_scope_get_the_same_label_exclusion_and_measures(self):
        """`glob` and empty scopes can hold another repository's session by branch-name join, and the study keeps
        such rows without a filter."""
        capture_scopes = ("", "repo", "glob")
        source = [("on", _kept_row(16 + offset, capture_scope=scope)) for offset, scope in enumerate(capture_scopes)]

        prs, excluded = routing_study._study_prs([source], _ORIGIN_HOST, _ORIGIN_REPO)

        assert [pr.number for pr in prs] == [16, 17, 18]
        assert {(pr.exclusion, pr.label, pr.lines, pr.rounds, pr.cost) for pr in prs} == {
            (None, "on", 10, 2, prs[0].cost),
        }
        assert excluded == _exclusion_counts()

    def test_a_row_and_its_blanked_twin_yield_the_same_prs_exclusions_and_measures(self):
        filled_row = _kept_row(19, **_RUN_FILE_FILLED_CELLS)
        blanked_row = {**filled_row, **_RUN_FILE_BLANKED_CELLS}

        filled_read = routing_study._study_prs([[("on", filled_row)]], _ORIGIN_HOST, _ORIGIN_REPO)
        blanked_read = routing_study._study_prs([[("on", blanked_row)]], _ORIGIN_HOST, _ORIGIN_REPO)

        assert blanked_read == filled_read
        assert len(filled_read[0]) == 1

    def test_a_negative_changed_line_count_is_excluded_as_in_no_size_bucket(self):
        prs, excluded = routing_study._study_prs([[("on", _kept_row(15, lines=-5))]], _ORIGIN_HOST, _ORIGIN_REPO)

        assert [pr.exclusion for pr in prs] == [_EXCLUDED_NO_SIZE_BUCKET]
        assert excluded == _exclusion_counts(**{_EXCLUDED_NO_SIZE_BUCKET: 1})

    @pytest.mark.parametrize(("label", "overrides", "expected_reason"), [
        ("none", {"cell": _review_rounds_cell({"ready-for-review": [_priceable_round()]}), "model_breakdown": {}},
         _EXCLUDED_NO_CODE_REVIEW),
        ("none", {"model_breakdown": {}}, _EXCLUDED_COST_SHORT),
        ("on", {"lines": -5, "model_breakdown": {}}, _EXCLUDED_COST_SHORT),
        ("none", {"lines": -5}, _EXCLUDED_NO_SIZE_BUCKET),
    ], ids=[
        "no-code-review-over-cost-short", "cost-short-over-label-none", "cost-short-over-no-size-bucket",
        "no-size-bucket-over-label-none",
    ])
    def test_the_first_matching_exclusion_is_the_one_counted(self, label, overrides, expected_reason):
        _, excluded = routing_study._study_prs([[(label, _kept_row(14, **overrides))]], _ORIGIN_HOST, _ORIGIN_REPO)

        assert excluded == _exclusion_counts(**{expected_reason: 1})


class TestMeasures:
    def test_cost_reprices_tokens_and_ignores_the_stored_dollars_and_rate_stamp(self, monkeypatch):
        monkeypatch.setitem(pricing._MODEL_BASE_INPUT_RATES, _STUDY_MODEL, 2.00)
        source = [
            ("on", _kept_row(20, model_breakdown=_breakdown(1_000_000, usd_micros=1), rate_stamp="2026-01-01")),
            ("off", _kept_row(21, model_breakdown=_breakdown(1_000_000, usd_micros=999_999), rate_stamp="2026-08-02")),
        ]

        prs, _ = routing_study._study_prs([source], _ORIGIN_HOST, _ORIGIN_REPO)

        # 1,000,000 input tokens at a pinned 2.00 dollars per million.
        assert [pr.cost for pr in prs] == [2.0, 2.0]

    def test_rounds_count_pre_merge_code_review_and_ready_for_review_rounds_only(self):
        cell = _review_rounds_cell({
            "code-review": [_priceable_round(), _priceable_round(), _priceable_round(after_merge=1)],
            "ready-for-review": [_priceable_round()],
            "plan-review": [_priceable_round(), _priceable_round()],
        })

        prs, _ = routing_study._study_prs([[("on", _kept_row(22, cell=cell))]], _ORIGIN_HOST, _ORIGIN_REPO)

        assert [pr.rounds for pr in prs] == [3]

    @pytest.mark.parametrize(("numerator", "denominator", "expected"), [
        (2.0, 0.0, float("inf")), (0.0, 0.0, 1.0),
    ], ids=["positive-over-zero", "zero-over-zero"])
    def test_a_zero_denominator_ranks_a_positive_numerator_above_every_ratio_and_two_zeros_as_equal(
        self, numerator, denominator, expected,
    ):
        assert routing_study._ratio(numerator, denominator) == expected


def _merge_ordered_prs() -> list:
    """Four on-arm and three off-arm eligible PRs, numbered out of merge order, with one tie and one offset time.

    By time: 30 on, 20 on (12:30+02:00 is 10:30Z), 5 off and 10 off (tied at 11:00Z), 50 on, 60 off, 70 on. The text
    of 20's time sorts after 50's, so a string order would close a count of 2 at 50 instead of 10.
    """
    return [
        _pr(10, "off", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T11:00:00Z"),
        _pr(70, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T14:00:00Z"),
        _pr(30, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:00:00Z"),
        _pr(60, "off", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T13:00:00Z"),
        _pr(5, "off", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T11:00:00Z"),
        _pr(50, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T12:00:00Z"),
        _pr(20, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T12:30:00+02:00"),
    ]


class TestLookRead:
    def test_a_look_closes_at_the_first_pr_where_both_arms_hold_its_count(self):
        look = routing_study._read_look(_merge_ordered_prs(), (2, 9, 10))

        assert look.index == 0
        assert [pr.number for pr in look.sample] == [30, 20, 5, 10]

    def test_a_pr_merged_after_the_first_close_enters_only_the_second_sample(self):
        look = routing_study._read_look(_merge_ordered_prs(), (2, 3, 10))

        assert look.index == 1
        assert [pr.number for pr in look.sample] == [30, 20, 5, 10, 50, 60]

    @pytest.mark.parametrize(("schedule", "expected_index", "expected_below"), [
        ((9, 10, 11), None, ("on", "off")),
        ((2, 9, 10), 0, ("on", "off")),
        ((2, 3, 4), 1, ("off",)),
        ((1, 2, 3), 2, ()),
    ], ids=["none", "first", "second", "final"])
    def test_the_latest_closed_look_is_read(self, schedule, expected_index, expected_below):
        look = routing_study._read_look(_merge_ordered_prs(), schedule)

        assert (look.index, look.arms_below_next) == (expected_index, expected_below)

    def test_the_second_look_closes_on_eligible_prs_only(self):
        """Excluded #4 is an off-arm PR merged before the close, so counting it would close the second look at #4."""
        prs = [
            _pr(1, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:00:00Z"),
            _pr(2, "off", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:10:00Z"),
            _pr(3, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:20:00Z"),
            _pr(4, "off", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:25:00Z", exclusion=_EXCLUDED_COST_SHORT),
            _pr(5, "off", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:30:00Z"),
            _pr(6, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:40:00Z"),
            _pr(7, "on", lines=10, rounds=5, cost=1.0, merged_at="2026-08-01T10:50:00Z"),
        ]

        look = routing_study._read_look(prs, (1, 2, 4))

        assert look.index == 1
        assert [pr.number for pr in look.sample] == [1, 2, 3, 5]
        assert look.arms_below_next == ("off",)


class TestBucketFloor:
    @pytest.mark.parametrize(("thin_arm", "thin_count", "expected_below_floor"), [
        ("on", 19, 39), ("on", 20, 0), ("off", 19, 39), ("off", 20, 0),
    ])
    def test_a_bucket_holding_fewer_than_twenty_prs_of_either_arm_drops(
        self, few_replicates, thin_arm, thin_count, expected_below_floor,
    ):
        full_arm = "off" if thin_arm == "on" else "on"
        sample = [
            *_arm_prs(thin_arm, thin_count, first_number=1, lines=10, rounds=5, cost=1.0),
            *_arm_prs(full_arm, _FLOOR, first_number=100, lines=10, rounds=5, cost=1.0),
            *_arm_prs("on", _FLOOR, first_number=200, lines=200, rounds=5, cost=1.0),
            *_arm_prs("off", _FLOOR, first_number=300, lines=200, rounds=5, cost=1.0),
        ]

        figures = routing_study._analyze_look(sample, 0)

        assert figures.below_floor_count == expected_below_floor

    def test_a_closed_looks_run_file_holds_every_figure_line_in_order(self, few_replicates):
        """The on arm's 19 small PRs drop their bucket, so 39 PRs sit below the floor. Two pool files of 2 and 3 rows
        stand beside a machine of 1 row."""
        sample = [
            *_arm_prs("on", 19, first_number=1, lines=10, rounds=5, cost=1.0),
            *_arm_prs("off", _FLOOR, first_number=100, lines=10, rounds=5, cost=1.0),
            *_arm_prs("on", _FLOOR, first_number=200, lines=200, rounds=5, cost=1.0),
            *_arm_prs("off", _FLOOR, first_number=300, lines=200, rounds=5, cost=1.0),
        ]
        local_row = ("on", _kept_row(900))
        sources = [[local_row], [("off", _kept_row(901))] * 2, [("off", _kept_row(902))] * 3]
        look = routing_study._LookRead(0, sample, ("on", "off"))
        figures = routing_study._analyze_look(sample, 0)

        text = routing_study._run_file_text(
            _provenance_line(), sources, sample, _exclusion_counts(**{_EXCLUDED_NONE: 4}), look, figures,
        )

        *figure_lines, row_line = text.splitlines()
        assert figure_lines == [
            _provenance_line(),
            _RUN_FILE_HEADER_LINE,
            *_source_lines(1, 2, 3),
            "# eligible PRs, on arm: 39",
            "# eligible PRs, off arm: 40",
            "# look read: first",
            "# on arm: sample PRs 39; comparable PRs 20; mean rounds 5.0000; mean cost 1.0000",
            "# on arm sample PRs per size bucket: 0-149 lines 19; 150-399 lines 20; 400-799 lines 0; 800+ lines 0",
            _older_rule_line("on", "comparable", 0),
            "# off arm: sample PRs 40; comparable PRs 20; mean rounds 5.0000; mean cost 1.0000",
            "# off arm sample PRs per size bucket: 0-149 lines 20; 150-399 lines 20; 400-799 lines 0; 800+ lines 0",
            _older_rule_line("off", "comparable", 0),
            "# off arm adjusted mean rounds 5.0000; adjusted mean cost 1.0000",
            f"# rounds ratio 1.0000, interval 1.0000 to 1.0000: {_NO_DIFFERENCE}",
            f"# cost ratio 1.0000, interval 1.0000 to 1.0000: {_NO_DIFFERENCE}",
            *[f"# excluded, {reason}: {4 if reason == _EXCLUDED_NONE else 0}" for reason in _EXCLUSION_ORDER],
            f"{_BELOW_FLOOR_PREFIX}39",
        ]
        assert routing_study._parse_pool_row(row_line, 1) == local_row

    def test_a_run_file_before_the_first_look_holds_no_look_or_floor_line(self):
        prs = [_pr(1, "on", lines=10, rounds=5, cost=1.0), _pr(2, "off", lines=10, rounds=5, cost=1.0)]
        look = routing_study._LookRead(None, [], ("on", "off"))

        text = routing_study._run_file_text(_provenance_line(), [[]], prs, _exclusion_counts(), look, None)

        assert text.splitlines() == [
            _provenance_line(),
            _RUN_FILE_HEADER_LINE,
            *_source_lines(0),
            "# eligible PRs, on arm: 1",
            "# eligible PRs, off arm: 1",
            _older_rule_line("on", "eligible", 0),
            _older_rule_line("off", "eligible", 0),
            *[f"# excluded, {reason}: 0" for reason in _EXCLUSION_ORDER],
        ]

    def test_before_the_first_look_each_arm_counts_its_own_eligible_older_rule_prs(self):
        older = [
            _pr(1, "on", lines=10, rounds=5, cost=1.0),
            _pr(2, "off", lines=10, rounds=5, cost=1.0),
            _pr(3, "off", lines=10, rounds=5, cost=1.0),
            _pr(4, "on", lines=10, rounds=5, cost=1.0, exclusion=_EXCLUDED_NO_CODE_REVIEW),
        ]
        current = [_pr(5, "on", lines=10, rounds=5, cost=1.0), _pr(6, "off", lines=10, rounds=5, cost=1.0)]
        prs = [*(pr._replace(rule=_OLDER_COMPARABLE_RULE) for pr in older), *current]
        look = routing_study._LookRead(None, [], ("on", "off"))

        text = routing_study._run_file_text(_provenance_line(), [[]], prs, _exclusion_counts(), look, None)

        assert [line for line in text.splitlines() if _OLDER_RULE_LINE_MARKER in line] == [
            _older_rule_line("on", "eligible", 1),
            _older_rule_line("off", "eligible", 2),
        ]


class TestAdjustedRatio:
    """Bucket 0 holds 1 off PR at 4 rounds and 3 on PRs at 6; bucket 1 holds 3 off PRs at 10 and 1 on PR at 12.

    On-arm weights: on mean (3 * 6 + 12) / 4 = 7.5 over adjusted off mean (3 * 4 + 10) / 4 = 5.5, so 15 / 11.
    Pooled weights would give 9 / 7.

    Every on PR costs 1, and the off PRs cost 2 in bucket 0 and 4 in bucket 1, so the adjusted off mean cost is
    (3 * 2 + 4) / 4 = 2.5 and the cost ratio 1 / 2.5.
    """

    @staticmethod
    def _buckets() -> list[tuple[list, list]]:
        return _groups(
            (
                _arm_prs("off", 1, first_number=1, lines=10, rounds=4, cost=2.0),
                _arm_prs("on", 3, first_number=10, lines=10, rounds=6, cost=1.0),
            ),
            (
                _arm_prs("off", 3, first_number=20, lines=200, rounds=10, cost=4.0),
                _arm_prs("on", 1, first_number=30, lines=200, rounds=12, cost=1.0),
            ),
        )

    def test_the_point_ratio_weights_the_off_arm_by_the_on_arms_bucket_counts(self):
        ratio, on_mean, adjusted_off_mean = routing_study._adjusted_ratio(self._buckets(), routing_study._rounds_of)

        assert (ratio, on_mean, adjusted_off_mean) == (15 / 11, 7.5, 5.5)
        assert ratio != 9 / 7

    def test_every_replicate_resamples_within_its_bucket_and_arm(self):
        rounds_bounds, cost_bounds = routing_study._bootstrap_ratios(
            self._buckets(), replicates=50, level=_EARLY_LOOK_LEVEL, rng=random.Random(_SEED),
        )

        assert rounds_bounds == (15 / 11, 15 / 11)
        assert cost_bounds == (1 / 2.5, 1 / 2.5)

    def test_a_closed_look_over_two_kept_buckets_reads_the_adjusted_ratio(self, monkeypatch, few_replicates):
        """One pooled group would read the unadjusted 15 / 17: on 7.5 over an off mean of (4 + 3 * 10) / 4."""
        monkeypatch.setattr(routing_study, "_MIN_PRS_PER_BUCKET_AND_ARM", 1)
        sample = [pr for off_prs, on_prs in self._buckets() for pr in (*off_prs, *on_prs)]

        figures = routing_study._analyze_look(sample, 0)

        assert figures.rounds.ratio == 15 / 11
        assert (figures.rounds.lower, figures.rounds.upper) == (15 / 11, 15 / 11)
        assert figures.adjusted_off_mean_rounds == 5.5
        assert figures.adjusted_off_mean_cost == 2.5


class TestBootstrap:
    def test_the_bounds_are_the_extreme_replicate_ratios_of_a_hand_listed_distribution(self):
        """On means can be 5, 7 or 9 rounds and off means 4, 5 or 6, so the ratios run from 5 / 6 to 9 / 4. Costs run
        from 2 / 3 to 4 / 1."""
        groups = _groups((
            [_pr(1, "off", lines=10, rounds=4, cost=1.0), _pr(2, "off", lines=10, rounds=6, cost=3.0)],
            [_pr(3, "on", lines=10, rounds=5, cost=2.0), _pr(4, "on", lines=10, rounds=9, cost=4.0)],
        ))

        rounds_bounds, cost_bounds = routing_study._bootstrap_ratios(
            groups, replicates=_FEW_REPLICATES, level=_EARLY_LOOK_LEVEL, rng=random.Random(_SEED),
        )

        assert rounds_bounds == (5 / 6, 9 / 4)
        assert cost_bounds == (2 / 3, 4.0)

    @staticmethod
    def _spread_sample() -> list:
        return [
            *[_pr(number, "on", lines=10, rounds=3 + number % 4, cost=1.0 + number % 3) for number in range(1, 9)],
            *[_pr(number, "off", lines=10, rounds=2 + number % 5, cost=0.5 + number % 4) for number in range(11, 19)],
            *[_pr(number, "on", lines=200, rounds=6 + number % 3, cost=2.0 + number % 5) for number in range(21, 29)],
            *[_pr(number, "off", lines=200, rounds=5 + number % 4, cost=1.5 + number % 3) for number in range(31, 39)],
        ]

    @pytest.fixture
    def floor_of_eight(self, monkeypatch):
        monkeypatch.setattr(routing_study, "_MIN_PRS_PER_BUCKET_AND_ARM", 8)

    def test_the_bounds_hold_the_point_ratio_and_ignore_the_input_order(self, few_replicates, floor_of_eight):
        sample = self._spread_sample()
        reversed_sample = list(reversed(sample))

        figures = routing_study._analyze_look(sample, 0)

        assert figures.rounds.lower <= figures.rounds.ratio <= figures.rounds.upper
        assert figures.cost.lower <= figures.cost.ratio <= figures.cost.upper
        assert figures.rounds.lower < figures.rounds.upper
        assert routing_study._analyze_look(reversed_sample, 0) == figures

    def test_another_seed_draws_other_bounds(self, monkeypatch, few_replicates, floor_of_eight):
        sample = self._spread_sample()
        seed_zero = routing_study._analyze_look(sample, 0)
        monkeypatch.setattr(routing_study, "_BOOTSTRAP_SEED", 1)

        reseeded = routing_study._analyze_look(sample, 0)

        assert (reseeded.rounds.lower, reseeded.rounds.upper) != (seed_zero.rounds.lower, seed_zero.rounds.upper)

    def test_the_final_look_uses_the_registered_level_count_and_seed(self):
        on = [_pr(number, "on", lines=10, rounds=3 + number % 4, cost=1.0 + number % 3) for number in range(1, 21)]
        off = [_pr(number, "off", lines=10, rounds=2 + number % 5, cost=0.5 + number % 4) for number in range(21, 41)]

        figures = routing_study._analyze_look([*on, *off], 2)

        direct = routing_study._bootstrap_ratios(
            _groups((off, on)), replicates=_REPLICATES, level=_FINAL_LOOK_LEVEL, rng=random.Random(_SEED),
        )
        assert ((figures.rounds.lower, figures.rounds.upper), (figures.cost.lower, figures.cost.upper)) == direct

    @pytest.mark.parametrize(("look_index", "expected_level"), [
        (0, _EARLY_LOOK_LEVEL), (1, _EARLY_LOOK_LEVEL), (2, _FINAL_LOOK_LEVEL),
    ], ids=["first", "second", "final"])
    def test_each_look_reads_both_measures_at_its_own_level(self, monkeypatch, few_replicates, look_index, expected_level):
        levels = _record_percentile_levels(monkeypatch)
        sample = [
            *_arm_prs("on", _FLOOR, first_number=1, lines=10, rounds=6, cost=1.0),
            *_arm_prs("off", _FLOOR, first_number=100, lines=10, rounds=5, cost=1.0),
        ]

        routing_study._analyze_look(sample, look_index)

        assert levels == [expected_level, expected_level]


class TestClosedLook:
    def test_a_dropped_bucket_enters_neither_the_means_nor_the_interval(self, few_replicates):
        """The kept bucket reads rounds 6 over 5, a ratio of 1.2 with no spread, and cost even around 1 within
        1 / 1.10 to 1.10. Counting the dropped PRs' 100 rounds and cost would read rounds worse and cost worse."""
        sample = [
            *_arm_prs("on", 3, first_number=1, lines=200, rounds=100, cost=100.0),
            *_arm_prs("on", 10, first_number=100, lines=10, rounds=6, cost=1.0625),
            *_arm_prs("on", 10, first_number=200, lines=10, rounds=6, cost=0.9375),
            *_arm_prs("off", _FLOOR, first_number=300, lines=10, rounds=5, cost=1.0),
        ]

        figures = routing_study._analyze_look(sample, 0)

        assert (figures.rounds.readout, figures.cost.readout) == (_WORSE_AND_NO_DIFFERENCE, _NO_DIFFERENCE)
        assert figures.cost.lower < 1 < figures.cost.upper
        assert (figures.rounds.ratio, figures.rounds.lower, figures.rounds.upper) == (1.2, 1.2, 1.2)
        assert figures.cost.ratio == 1
        on, off = figures.arms["on"], figures.arms["off"]
        assert (on.sample_count, on.comparable_count, off.sample_count, off.comparable_count) == (23, 20, 20, 20)
        assert (on.mean_rounds, off.mean_rounds, on.mean_cost, off.mean_cost) == (6, 5, 1, 1)
        assert on.sample_count_by_bucket == (20, 3, 0, 0)
        assert figures.adjusted_off_mean_rounds == 5
        assert figures.below_floor_count == 3

    def test_a_rounds_interval_spanning_one_inside_the_band_reads_no_meaningful_difference(self, few_replicates):
        sample = [
            *_arm_prs("on", 10, first_number=1, lines=10, rounds=9, cost=1.0),
            *_arm_prs("on", 10, first_number=100, lines=10, rounds=11, cost=1.0),
            *_arm_prs("off", _FLOOR, first_number=200, lines=10, rounds=10, cost=1.0),
        ]

        figures = routing_study._analyze_look(sample, 0)

        assert figures.rounds.readout == _NO_DIFFERENCE
        assert figures.rounds.lower < 1 < figures.rounds.upper

    def test_every_bucket_below_the_floor_reads_cant_tell_with_no_bootstrap(self, monkeypatch):
        def bootstrap_must_not_run(*args, **kwargs):
            raise AssertionError("the bootstrap ran with no bucket kept")

        monkeypatch.setattr(routing_study, "_bootstrap_ratios", bootstrap_must_not_run)
        sample = [
            *_arm_prs("on", 19, first_number=1, lines=10, rounds=5, cost=1.0),
            *_arm_prs("off", 25, first_number=100, lines=10, rounds=5, cost=1.0),
            *_arm_prs("on", 25, first_number=200, lines=200, rounds=5, cost=1.0),
            *_arm_prs("off", 3, first_number=300, lines=200, rounds=5, cost=1.0),
        ]

        figures = routing_study._analyze_look(sample, 0)

        assert (figures.rounds.readout, figures.cost.readout) == (_CANT_TELL, _CANT_TELL)
        assert (figures.rounds.ratio, figures.cost.ratio) == (None, None)
        assert routing_study._look_figure_lines(0, figures) == [
            "# look read: first",
            "# on arm: sample PRs 44; comparable PRs 0; mean rounds n/a; mean cost n/a",
            "# on arm sample PRs per size bucket: 0-149 lines 19; 150-399 lines 25; 400-799 lines 0; 800+ lines 0",
            _older_rule_line("on", "comparable", 0),
            "# off arm: sample PRs 28; comparable PRs 0; mean rounds n/a; mean cost n/a",
            "# off arm sample PRs per size bucket: 0-149 lines 25; 150-399 lines 3; 400-799 lines 0; 800+ lines 0",
            _older_rule_line("off", "comparable", 0),
            "# off arm adjusted mean rounds n/a; adjusted mean cost n/a",
            f"# rounds ratio n/a, interval n/a to n/a: {_CANT_TELL}",
            f"# cost ratio n/a, interval n/a to n/a: {_CANT_TELL}",
        ]


class TestReadout:
    @pytest.mark.parametrize(("lower", "upper", "margin", "expected"), [
        (0.85, 0.95, _ROUNDS_MARGIN, _BETTER_AND_NO_DIFFERENCE),
        (0.7, 0.95, _ROUNDS_MARGIN, _BETTER),
        (1.05, 1.2, _ROUNDS_MARGIN, _WORSE_AND_NO_DIFFERENCE),
        (1.05, 1.3, _ROUNDS_MARGIN, _WORSE),
        (0.7, 1.0, _ROUNDS_MARGIN, _CANT_TELL),
        (1.0, 1.3, _ROUNDS_MARGIN, _CANT_TELL),
        (1 / _ROUNDS_MARGIN, _ROUNDS_MARGIN, _ROUNDS_MARGIN, _NO_DIFFERENCE),
        (0.7, 1.3, _ROUNDS_MARGIN, _CANT_TELL),
        (0.95, 0.99, _COST_MARGIN, _BETTER_AND_NO_DIFFERENCE),
        (0.85, 0.99, _COST_MARGIN, _BETTER),
        (1.01, 1.05, _COST_MARGIN, _WORSE_AND_NO_DIFFERENCE),
        (1.01, 1.2, _COST_MARGIN, _WORSE),
        (0.85, 1.0, _COST_MARGIN, _CANT_TELL),
        (1.0, 1.2, _COST_MARGIN, _CANT_TELL),
        (1 / _COST_MARGIN, _COST_MARGIN, _COST_MARGIN, _NO_DIFFERENCE),
        (0.85, 1.2, _COST_MARGIN, _CANT_TELL),
    ])
    def test_an_interval_reads_against_one_and_the_margins_band(self, lower, upper, margin, expected):
        assert routing_study._readout(lower, upper, margin) == expected


class TestStdoutLine:
    @pytest.mark.parametrize(("look_index", "rounds", "cost", "below", "expected_line", "expected_code"), [
        (None, None, None, ("on",), _no_look_line("on arm"), 3),
        (None, None, None, ("off",), _no_look_line("off arm"), 3),
        (None, None, None, ("on", "off"), _no_look_line("both arms"), 3),
        (0, _CANT_TELL, _WORSE, ("off",), _rounds_cant_tell_line("first", "off arm", "second"), 3),
        (1, _CANT_TELL, _BETTER, ("on", "off"), _rounds_cant_tell_line("second", "both arms", "final"), 3),
        *[
            (0, readout, _CANT_TELL, ("on",), _definite_line("first", readout, _CANT_TELL), 0)
            for readout in (_BETTER, _WORSE, _NO_DIFFERENCE, _BETTER_AND_NO_DIFFERENCE, _WORSE_AND_NO_DIFFERENCE)
        ],
        (2, _CANT_TELL, _WORSE, (), _definite_line("final", _CANT_TELL, _WORSE), 0),
    ])
    def test_the_line_and_exit_code(self, look_index, rounds, cost, below, expected_line, expected_code):
        line, code = routing_study._stdout_line(look_index, rounds, cost, below)

        assert (line, code) == (expected_line, expected_code)
        assert not any(character.isdigit() for character in line)


class TestLookFigureLines:
    def test_each_figure_is_written_under_its_own_label(self):
        figures = routing_study._LookFigures(
            arms={
                "on": routing_study._ArmFigures(11, 12, 1.5, 2.5, (1, 2, 3, 4), 9),
                "off": routing_study._ArmFigures(13, 14, 3.5, 4.5, (5, 6, 7, 8), 10),
            },
            adjusted_off_mean_rounds=5.5, adjusted_off_mean_cost=6.5, below_floor_count=15,
            rounds=routing_study._MeasureFigures(1.1, 1.2, 1.3, _WORSE),
            cost=routing_study._MeasureFigures(0.7, 0.8, 0.9, _BETTER),
        )

        lines = routing_study._look_figure_lines(1, figures)

        assert lines == [
            "# look read: second",
            "# on arm: sample PRs 11; comparable PRs 12; mean rounds 1.5000; mean cost 2.5000",
            "# on arm sample PRs per size bucket: 0-149 lines 1; 150-399 lines 2; 400-799 lines 3; 800+ lines 4",
            _older_rule_line("on", "comparable", 9),
            "# off arm: sample PRs 13; comparable PRs 14; mean rounds 3.5000; mean cost 4.5000",
            "# off arm sample PRs per size bucket: 0-149 lines 5; 150-399 lines 6; 400-799 lines 7; 800+ lines 8",
            _older_rule_line("off", "comparable", 10),
            "# off arm adjusted mean rounds 5.5000; adjusted mean cost 6.5000",
            "# rounds ratio 1.1000, interval 1.2000 to 1.3000: worse",
            "# cost ratio 0.7000, interval 0.8000 to 0.9000: better",
        ]


class TestPoolReader:
    @staticmethod
    def _read(capsys, path) -> tuple[list | None, str]:
        """(rows read, or None on a refusal) and stderr."""
        try:
            rows = routing_study._read_pool_file(str(path), _provenance_line())
        except SystemExit as exit_info:
            assert exit_info.code == 2
            captured = capsys.readouterr()
            assert captured.out == ""
            return None, captured.err
        return rows, capsys.readouterr().err

    def test_a_non_utf8_file_is_not_a_routing_study_row(self, tmp_path, capsys):
        path = tmp_path / "pool.tsv"
        path.write_bytes(_pool_text().encode() + b"on\t\xff\n")

        assert self._read(capsys, path) == (None, _pool_row_refusal(str(path)) + "\n")

    @pytest.mark.parametrize("line", [
        _labelled_line("maybe", _kept_row(40)),
        _labelled_line("on", _kept_row(40)).replace("\t40\t", "\tforty\t", 1),
    ], ids=["unknown-label", "bad-row"])
    def test_a_bad_label_or_row_is_refused_without_its_line_number(self, tmp_path, capsys, line):
        path = tmp_path / "pool.tsv"
        path.write_text(_pool_text(_labelled_line("on", _kept_row(41)), line))

        assert self._read(capsys, path) == (None, _pool_row_refusal(str(path)) + "\n")

    @pytest.mark.parametrize("text", [
        _pool_text(provenance=_provenance_line(revision=1)),
        _pool_text(provenance=_provenance_line(repo="sentinel-org/other-repo")),
        _pool_text(header=_RUN_FILE_HEADER_LINE + "\textra"),
        "",
        _provenance_line() + "\n",
    ], ids=["other-revision", "other-origin", "changed-header", "zero-bytes", "provenance-only"])
    def test_a_file_in_another_format_is_refused(self, tmp_path, capsys, text):
        path = tmp_path / "pool.tsv"
        path.write_text(text)

        assert self._read(capsys, path) == (None, _pool_format_refusal(str(path)) + "\n")

    @pytest.mark.parametrize("text", [
        f"{_provenance_line()}\n{_RUN_FILE_HEADER_LINE}\n",
        _pool_text(_local_rows_line(1), _labelled_line("on", _kept_row(40))),
        _pool_text(_labelled_line("on", _kept_row(40)), declared_rows=0),
        _pool_text(_labelled_line("on", _kept_row(40))).replace(_local_rows_line(1), _local_rows_line("01")),
    ], ids=["header-only", "count-line-twice", "declared-fewer-than-held", "non-canonical-count"])
    def test_a_row_count_line_missing_repeated_or_off_is_not_a_routing_study_row(self, tmp_path, capsys, text):
        path = tmp_path / "pool.tsv"
        path.write_text(text)

        assert self._read(capsys, path) == (None, _pool_row_refusal(str(path)) + "\n")

    @pytest.mark.parametrize("text, expected_rows", [
        (_pool_text(), []),
        (_pool_text(_labelled_line("on", _kept_row(40))), [("on", _kept_row(40))]),
    ], ids=["no-rows-declared-0", "one-row-declared-1"])
    def test_a_row_count_line_matching_the_rows_is_read(self, tmp_path, capsys, text, expected_rows):
        path = tmp_path / "pool.tsv"
        path.write_text(text)

        assert self._read(capsys, path) == (expected_rows, "")

    def test_rows_read_back_whole_past_figure_and_blank_lines(self, tmp_path, capsys):
        empty_cells_row = _kept_row(42, cell=None, model_breakdown=None)
        path = tmp_path / "pool.tsv"
        path.write_text(_pool_text(
            "# eligible PRs, on arm: 1",
            _labelled_line("on", empty_cells_row),
            "",
            _labelled_line("none", _kept_row(43)),
            _labelled_line("off", _kept_row(44)),
        ))

        rows, err = self._read(capsys, path)

        assert rows == [("on", empty_cells_row), ("none", _kept_row(43)), ("off", _kept_row(44))]
        assert err == ""

    def test_a_run_file_row_with_uncollected_values_reads_back_with_them_still_uncollected(self, tmp_path, capsys):
        row = _kept_row(47, **dict.fromkeys(_UNCOLLECTED_COLUMNS))
        path = tmp_path / "pool.tsv"
        path.write_text(routing_study._run_file_text(
            routing_study._provenance_line(_ORIGIN_HOST, _ORIGIN_REPO), [[("on", row)]], [], {},
            routing_study._read_look([], (1, 2, 3)), None,
        ))

        rows, err = self._read(capsys, path)

        assert path.read_text().split("\n")[0] == _provenance_line()
        assert rows == [("on", row)]
        assert err == ""

    def test_a_row_with_capture_scope_repo_round_trips_with_the_blanked_cells_empty(self, tmp_path, capsys):
        row = _kept_row(45, capture_scope="repo", **_RUN_FILE_FILLED_CELLS)
        sources = [[("on", row)]]
        prs, excluded = routing_study._study_prs(sources, _ORIGIN_HOST, _ORIGIN_REPO)
        path = tmp_path / "pool.tsv"
        path.write_text(routing_study._run_file_text(
            _provenance_line(), sources, prs, excluded, routing_study._read_look(prs, (1, 2, 3)), None,
        ))

        rows, err = self._read(capsys, path)

        assert rows == [("on", {**row, **_RUN_FILE_BLANKED_CELLS})]
        assert err == ""

    def test_a_row_with_no_rounds_cell_an_absence_value_and_a_supersedes_pools_with_all_three_blanked(
        self, tmp_path, capsys,
    ):
        row = _kept_row(46, cell=None, **_RUN_FILE_FILLED_CELLS)
        path = tmp_path / "pool.tsv"
        path.write_text(routing_study._run_file_text(
            _provenance_line(), [[("on", row)]], [], {}, routing_study._read_look([], (1, 2, 3)), None,
        ))

        rows, err = self._read(capsys, path)

        assert rows == [("on", {**row, **_RUN_FILE_BLANKED_CELLS})]
        assert err == ""


class TestDuplicateCorpus:
    def test_two_pool_sources_sharing_a_capture_are_found(self):
        local = [("on", _kept_row(50, machine="zqma", captured_at="2026-09-01T00:00:00Z"))]
        shared = ("off", _kept_row(51, machine="zqmb", captured_at="2026-09-02T00:00:00Z"))

        assert routing_study._first_duplicated_source([local, [shared], [shared]]) == 2

    def test_two_sources_sharing_a_machine_value_with_other_capture_times_pool(self):
        first = [("on", _kept_row(52, machine="zqshared", captured_at="2026-09-01T00:00:00Z"))]
        second = [("off", _kept_row(52, machine="zqshared", captured_at="2026-09-03T00:00:00Z"))]

        assert routing_study._first_duplicated_source([first, second]) is None

    @pytest.mark.parametrize(("pr_number", "overrides"), [
        (53, {"host": "zq-other-host.example"}),
        (53, {"repo": "zq-other-org/zq-other-repo"}),
        (54, {}),
        (53, {"machine": "zqmc"}),
    ], ids=["host", "repo", "pr-number", "machine"])
    def test_rows_differing_in_one_capture_key_component_pool(self, pr_number, overrides):
        first = [("on", _kept_row(53, machine="zqmb", captured_at="2026-09-01T00:00:00Z"))]
        second = [("off", _kept_row(pr_number, **{"machine": "zqmb", "captured_at": "2026-09-01T00:00:00Z", **overrides}))]

        assert routing_study._first_duplicated_source([first, second]) is None

    def test_two_local_accounts_holding_one_capture_are_no_refusal_and_their_pr_drops_as_multi_row(self):
        shared_capture = {"machine": "zqma", "captured_at": "2026-09-01T00:00:00Z"}
        local = [("on", _kept_row(55, **shared_capture)), ("on", _kept_row(55, **shared_capture))]

        routing_study._refuse_a_duplicate_corpus(local, [], [])
        prs, excluded = routing_study._study_prs([local], _ORIGIN_HOST, _ORIGIN_REPO)

        assert prs == []
        assert excluded == _exclusion_counts(**{_EXCLUDED_MULTI_ROW: 1})


class TestNextRunFileName:
    def test_no_entry_gives_number_one(self):
        assert routing_study._next_run_file_name("a1b2c3d4", []) == _run_file_name("a1b2c3d4", 1)

    def test_one_above_the_highest_number_of_its_own_label_compared_as_integers(self):
        """String order would put 2 above 10, another label's 99 would raise the number, and a non-numeric tail would
        break an int() read."""
        entries = [
            _run_file_name("a1b2c3d4", 2), _run_file_name("a1b2c3d4", 10), _run_file_name("0f0f0f0f", 99),
            "run-a1b2c3d4-x.tsv", "counting-runs.txt",
        ]

        assert routing_study._next_run_file_name("a1b2c3d4", entries) == _run_file_name("a1b2c3d4", 11)


class TestCliWiring:
    def test_routing_study_parses_every_pool_value_in_order(self):
        parsed = cli.build_parser().parse_args(["routing-study", "--pool", "a.tsv", "--pool", "b.tsv"])

        assert (parsed.pool, parsed.func) == (["a.tsv", "b.tsv"], routing_study.cmd_routing_study)
