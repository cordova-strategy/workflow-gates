"""The validation rules of a labeler's label lines: `parse_label` and `labels_of_return` over in-memory returns.

`TestLabels` in test_transcript_correction_labels_returns.py checks that a return's labels reach `report` end to end."""
import json

import pytest
from transcript_analysis import correction_labels_returns

from ._correction_labels_helpers import label_line

Label = correction_labels_returns.Label

# The kind each unit of the batch has, as the candidate file writes it: lines 2 and 3 are prompts and line 4 is a question
# line with two entries.
_UNIT_KINDS = {(2, 0): "prompt", (3, 0): "prompt", (4, 0): "question", (4, 1): "question"}


def label_object(*, drop: tuple[str, ...] = (), **overrides) -> dict:
    """A valid label object for line 2 unit 0, with `overrides` applied and the keys named in `drop` left out."""
    fields = {"line": 2, "unit": 0, "act": "decision", "problems": [], **overrides}
    return {key: value for key, value in fields.items() if key not in drop}


def problem_label_object(**overrides) -> dict:
    """A valid label object for a unit with one problem, which needs a quote."""
    return label_object(**{"problems": ["wrong"], "quote": "q", **overrides})


class TestParseLabel:
    @pytest.mark.parametrize(
        ("parsed", "expected_label"),
        [
            pytest.param(label_object(), Label(2, 0, "decision", (), ""), id="act-without-problems"),
            pytest.param(
                label_object(
                    line=3, act="correction", problems=["wrong", "unclear"], quote="  no,\n that  was   wrong ",
                ),
                Label(3, 0, "correction", ("wrong", "unclear"), "no, that was wrong"),
                id="problems-keep-their-order-and-the-quote-is-collapsed",
            ),
            pytest.param(
                label_object(line=4, unit=1, act="redirect", problems=["options_did_not_fit"], quote="none"),
                Label(4, 1, "redirect", ("options_did_not_fit",), "none"),
                id="options-did-not-fit-on-a-question-unit",
            ),
            pytest.param(label_object(act="cannot_judge"), Label(2, 0, "cannot_judge", (), ""), id="cannot-judge"),
            pytest.param(label_object(quote=None), Label(2, 0, "decision", (), ""), id="null-quote-without-problems"),
            pytest.param(label_object(quote=""), Label(2, 0, "decision", (), ""), id="empty-quote-without-problems"),
        ],
    )
    def test_a_line_that_follows_the_rules_gives_its_unit_this_label(self, parsed, expected_label):
        assert correction_labels_returns.parse_label(parsed, _UNIT_KINDS) == expected_label

    @pytest.mark.parametrize(
        "parsed",
        [
            pytest.param(label_object(drop=("problems",)), id="problems-missing"),
            pytest.param(label_object(problems=None), id="problems-null"),
            pytest.param(label_object(problems="wrong"), id="problems-a-bare-string"),
            pytest.param(problem_label_object(problems=[7]), id="problem-entry-an-integer"),
            pytest.param(problem_label_object(problems=[None]), id="problem-entry-null"),
            pytest.param(problem_label_object(problems=[["wrong"]]), id="problem-entry-an-unhashable-list"),
            pytest.param(problem_label_object(problems=[{}]), id="problem-entry-an-object"),
            pytest.param(problem_label_object(problems=["invented"]), id="unknown-problem"),
            pytest.param(problem_label_object(problems=["wrong", "wrong"]), id="repeated-problem"),
            pytest.param(label_object(drop=("act",)), id="act-missing"),
            pytest.param(label_object(act=None), id="act-null"),
            pytest.param(label_object(act=7), id="act-an-integer"),
            pytest.param(label_object(act=["decision"]), id="act-a-list"),
            pytest.param(label_object(act="reprimand"), id="unknown-act"),
            pytest.param(label_object(line=2.0), id="line-a-float"),
            pytest.param(label_object(line="2"), id="line-a-string"),
            # Line 1 is the scope record, so true names no unit even without the bool check.
            pytest.param(label_object(line=True), id="line-a-boolean"),
            pytest.param(label_object(unit=0.0), id="unit-a-float"),
            pytest.param(label_object(unit="0"), id="unit-a-string"),
            pytest.param(label_object(unit=False), id="unit-a-boolean"),
            pytest.param(label_object(drop=("line",)), id="line-missing"),
            pytest.param(label_object(drop=("unit",)), id="unit-missing"),
            pytest.param(label_object(line=9), id="line-outside-the-batch"),
            pytest.param(label_object(line=4, unit=2), id="unit-past-the-entries-of-its-line"),
            pytest.param(problem_label_object(act="cannot_judge"), id="cannot-judge-with-problem"),
            pytest.param(problem_label_object(problems=["options_did_not_fit"]), id="options-did-not-fit-on-a-prompt-unit"),
            pytest.param(label_object(problems=["wrong"]), id="problem-without-a-quote"),
            pytest.param(problem_label_object(quote=None), id="problem-with-a-null-quote"),
            pytest.param(problem_label_object(quote="  \n "), id="problem-with-a-blank-quote"),
            pytest.param(problem_label_object(quote=5), id="problem-with-an-integer-quote"),
            pytest.param(problem_label_object(quote=["q"]), id="problem-with-a-list-quote"),
            pytest.param(problem_label_object(quote="a" * 301), id="quote-of-301-characters"),
            pytest.param(label_object(quote="q"), id="quote-without-a-problem"),
            pytest.param([2, 0, "decision"], id="array"),
            pytest.param("decision", id="string"),
            pytest.param(None, id="null"),
        ],
    )
    def test_a_line_that_breaks_a_rule_gives_no_label(self, parsed):
        assert correction_labels_returns.parse_label(parsed, _UNIT_KINDS) is None

    def test_a_quote_of_exactly_300_characters_after_collapse_is_kept_whole(self):
        quote = "a" * 300

        label = correction_labels_returns.parse_label(problem_label_object(quote=f" {quote}  "), _UNIT_KINDS)

        assert label == Label(2, 0, "decision", ("wrong",), quote)

    def test_the_length_limit_counts_the_collapsed_quote_not_the_raw_one(self):
        raw_quote = "a" + " " * 500 + "b"

        label = correction_labels_returns.parse_label(problem_label_object(quote=raw_quote), _UNIT_KINDS)

        assert label == Label(2, 0, "decision", ("wrong",), "a b")


class TestLabelsOfReturn:
    @staticmethod
    def _return_of(*lines: str) -> str:
        return "\n".join(lines)

    def test_every_valid_line_labels_its_unit_in_the_returns_own_terms(self):
        return_text = self._return_of(
            label_line(2, 0, "correction", ("wrong",), "no"),
            label_line(3, 0, "decision"),
            label_line(4, 0, "cannot_judge"),
            label_line(4, 1, "redirect", ("options_did_not_fit",), "none of these"),
        )

        labels = correction_labels_returns.labels_of_return(return_text, _UNIT_KINDS)

        assert labels == {
            (2, 0): Label(2, 0, "correction", ("wrong",), "no"),
            (3, 0): Label(3, 0, "decision", (), ""),
            (4, 0): Label(4, 0, "cannot_judge", (), ""),
            (4, 1): Label(4, 1, "redirect", ("options_did_not_fit",), "none of these"),
        }

    @pytest.mark.parametrize(
        "malformed_line",
        [
            pytest.param(json.dumps(label_object(line=3, drop=("problems",))), id="object-breaking-a-rule"),
            pytest.param("Line 3 is a decision.", id="prose"),
            pytest.param('[3, 0, "decision"]', id="array"),
        ],
    )
    def test_a_malformed_line_costs_only_its_own_unit(self, malformed_line):
        return_text = self._return_of(label_line(2, 0), malformed_line, label_line(4, 0))

        labels = correction_labels_returns.labels_of_return(return_text, _UNIT_KINDS)

        assert labels == {(2, 0): Label(2, 0, "decision", (), ""), (4, 0): Label(4, 0, "decision", (), "")}

    def test_a_valid_line_and_an_invalid_one_naming_the_same_unit_label_neither(self):
        return_text = self._return_of(label_line(2, 0), label_line(3, 0), label_line(3, 0, "reprimand"))

        labels = correction_labels_returns.labels_of_return(return_text, _UNIT_KINDS)

        assert labels == {(2, 0): Label(2, 0, "decision", (), "")}

    def test_two_valid_lines_naming_the_same_unit_label_neither(self):
        return_text = self._return_of(label_line(3, 0), label_line(3, 0, "redirect"), label_line(2, 0))

        assert set(correction_labels_returns.labels_of_return(return_text, _UNIT_KINDS)) == {(2, 0)}

    def test_a_pretty_printed_label_beside_a_one_line_label_leaves_only_the_one_line_label(self):
        pretty_printed_label = json.dumps(label_object(), indent=2)

        labels = correction_labels_returns.labels_of_return(self._return_of(pretty_printed_label, label_line(3, 0)), _UNIT_KINDS)

        assert set(labels) == {(3, 0)}

    def test_blank_lines_and_surrounding_whitespace_are_skipped(self):
        return_text = f"\n\n   {label_line(2, 0)}   \n\n\t{label_line(3, 0)}\n"

        assert set(correction_labels_returns.labels_of_return(return_text, _UNIT_KINDS)) == {(2, 0), (3, 0)}
