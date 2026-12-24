"""The correction-labels `sample` action: which judged units it draws, what it prints and how it scores the engineer's acts."""
import re

import pytest
from transcript_analysis import correction_labels

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_candidates_helpers import ask_answer_record, ask_record, prompt, question_spec, ts
from ._correction_labels_helpers import (
    MOST_BATCH_CHARACTERS,
    SAMPLE_PREFIX,
    SEVEN_ACTS,
    declined_question_records,
    label_batch,
    label_line,
    label_prompt_file,
    label_whole_file,
    later_timestamp,
    output_bytes,
    prompt_records,
    question_records,
    run_action,
    sample_unit_lines,
    shown_line_numbers,
)

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file

_POOL_BIGGER_THAN_THE_SAMPLE = 40


class TestScoredActs:
    def test_acts_are_split_on_commas_and_stripped(self):
        assert correction_labels._scored_acts("decision, redirect ,other", 3) == ["decision", "redirect", "other"]

    @pytest.mark.parametrize(
        "acts_argument",
        ["decision", "decision,decision,decision", "decision,bogus", "decision,cannot_judge", ""],
        ids=["too-few", "too-many", "unknown-act", "cannot-judge", "empty"],
    )
    def test_a_list_of_the_wrong_length_or_naming_a_non_act_exits_2(self, acts_argument):
        with pytest.raises(SystemExit) as exit_signal:
            correction_labels._scored_acts(acts_argument, 2)

        assert exit_signal.value.code == 2


class TestSampleDraw:
    def test_only_judged_units_appear_among_cannot_judge_unlabelled_over_long_and_duplicate_lines(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        records = [
            prompt("judged one", 1, uuid="u1"),
            prompt("cannot judge", 2, uuid="u2"),
            prompt("unlabelled", 3, uuid="u3"),
            prompt("x" * (MOST_BATCH_CHARACTERS + 1), 4, uuid="u4"),
            prompt("judged two", 5, uuid="u5"),
        ]
        first = make_candidate_file("a.jsonl", records)
        second = make_candidate_file("b.jsonl", records)
        labels_of_lines_2_to_4 = "\n".join([label_line(2, 0), label_line(3, 0, "cannot_judge")])
        label_batch(first, 2, 4, labels_of_lines_2_to_4)
        label_batch(first, 6, 6, label_line(6, 0))
        # Returns for the batches a planner that kept over-long or duplicate lines would add. None matches a planned batch.
        label_batch(first, 5, 5, label_line(5, 0))
        label_batch(second, 2, 4, labels_of_lines_2_to_4)
        label_batch(second, 6, 6, label_line(6, 0))

        status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", first, second)

        assert status == 3
        assert f"{SAMPLE_PREFIX}showing 2 of 2 drawn units from 2 judged units" in stdout.splitlines()
        assert sorted(shown_line_numbers(stdout)) == [2, 6]

    @pytest.mark.parametrize(("pool", "expected_shown"), [(21, 20), (3, 3)])
    def test_a_pool_shows_at_most_20_units(self, monkeypatch, capsys, make_candidate_file, pool, expected_shown):
        path = make_candidate_file("a.jsonl", prompt_records(pool))
        label_prompt_file(path)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        assert len(sample_unit_lines(stdout)) == expected_shown
        assert [line.split(". ", 1)[0] for line in sample_unit_lines(stdout)] == [str(n) for n in range(1, expected_shown + 1)]
        header = f"{SAMPLE_PREFIX}showing {expected_shown} of {expected_shown} drawn units from {pool} judged units"
        assert header in stdout.splitlines()

    def test_a_pool_past_the_sample_size_is_not_drawn_from_the_start_of_the_file(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(_POOL_BIGGER_THAN_THE_SAMPLE))
        label_prompt_file(path)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        shown = shown_line_numbers(stdout)
        assert len(set(shown)) == 20
        assert set(shown) != set(range(2, 22))
        assert max(shown) > 21

    def test_files_of_one_name_in_two_folders_with_different_content_draw_different_units(
        self, monkeypatch, capsys, make_candidate_file, out_dir,
    ):
        first = make_candidate_file("a.jsonl", prompt_records(_POOL_BIGGER_THAN_THE_SAMPLE))
        other_content = make_candidate_file("b.jsonl", prompt_records(_POOL_BIGGER_THAN_THE_SAMPLE, text_prefix="other"))
        (out_dir / "elsewhere").mkdir()
        second = out_dir / "elsewhere" / first.name
        second.write_bytes(other_content.read_bytes())
        label_prompt_file(first, tag="first")
        label_prompt_file(second, tag="second")

        _status, from_first, _stderr = run_action(monkeypatch, capsys, "sample", first)
        _status, from_second, _stderr = run_action(monkeypatch, capsys, "sample", second)

        assert len(shown_line_numbers(from_first)) == len(shown_line_numbers(from_second)) == 20
        assert set(shown_line_numbers(from_first)) != set(shown_line_numbers(from_second))

    def test_identical_bytes_at_two_paths_draw_the_same_units_in_the_same_order(
        self, monkeypatch, capsys, make_candidate_file, out_dir,
    ):
        original = make_candidate_file("a.jsonl", prompt_records(_POOL_BIGGER_THAN_THE_SAMPLE))
        moved_copy = out_dir / "moved.jsonl"
        moved_copy.write_bytes(original.read_bytes())
        label_prompt_file(original)
        label_prompt_file(moved_copy)

        _status, from_original, _stderr = run_action(monkeypatch, capsys, "sample", original)
        _status, from_copy, _stderr = run_action(monkeypatch, capsys, "sample", moved_copy)

        assert len(shown_line_numbers(from_original)) == 20
        assert shown_line_numbers(from_copy) == shown_line_numbers(from_original)

    def test_the_units_of_a_question_line_are_drawn_one_by_one_not_as_a_block(self, monkeypatch, capsys, make_candidate_file):
        entries_per_line = 4
        records = []
        for line_index in range(15):
            questions = [f"L{line_index}E{entry}?" for entry in range(entries_per_line)]
            tool_use_id = f"toolu_{line_index}"
            records.append(ask_record(
                [question_spec(question, ("A", "B")) for question in questions],
                tool_use_id=tool_use_id,
                minute=2 * line_index + 1,
            ))
            records.append(ask_answer_record(
                tool_use_id=tool_use_id, answers={question: "A" for question in questions}, timestamp=ts(2 * line_index + 2),
            ))
        path = make_candidate_file("a.jsonl", records)
        label_whole_file(
            path,
            *(label_line(2 + line_index, entry) for line_index in range(15) for entry in range(entries_per_line)),
        )

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        shown_entries_by_line: dict[str, list[int]] = {}
        for unit_line in sample_unit_lines(stdout):
            line_index, entry = re.search(r'question: "L(\d+)E(\d+)\?"', unit_line).groups()
            shown_entries_by_line.setdefault(line_index, []).append(int(entry))
        assert sum(len(entries) for entries in shown_entries_by_line.values()) == 20
        assert any(sorted(entries) != list(range(len(entries))) for entries in shown_entries_by_line.values())

    @pytest.mark.parametrize(
        ("records_of_question", "reply"),
        [(question_records, "Yes"), (declined_question_records, "")],
        ids=["answered", "declined-with-an-empty-reply"],
    )
    def test_a_question_unit_prints_its_question_text_beside_its_reply_and_nothing_else(
        self, monkeypatch, capsys, make_candidate_file, records_of_question, reply,
    ):
        path = make_candidate_file("a.jsonl", records_of_question("Which?", tool_use_id="toolu_q1", minute=1))
        label_whole_file(path, label_line(2, 0, "decision"))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        assert sample_unit_lines(stdout) == [f'1. {path} line 2 | reply: "{reply}" | question: "Which?"']

    def test_a_unit_labelled_with_problems_and_a_quote_prints_neither(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", [prompt("alpha beta gamma", 1, uuid="u1")])
        label_whole_file(path, label_line(2, 0, "correction", ("wrong", "unclear"), "beta"))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        assert sample_unit_lines(stdout) == [f'1. {path} line 2 | reply: "alpha beta gamma"']

    def test_the_draw_ignores_act_values_and_argument_order(self, monkeypatch, capsys, make_candidate_file):
        first = make_candidate_file("a.jsonl", prompt_records(15))
        second = make_candidate_file("b.jsonl", prompt_records(15, text_prefix="other"))
        label_prompt_file(first, act_of_line=lambda _number: "decision", tag="decided")
        label_prompt_file(second, act_of_line=lambda _number: "decision", tag="decided")
        _status, before, _stderr = run_action(monkeypatch, capsys, "sample", first, second)
        for each in (first, second):
            label_prompt_file(
                each, act_of_line=lambda number: SEVEN_ACTS[number % 3], tag="relabelled", timestamp=later_timestamp(),
            )

        _status, after, _stderr = run_action(monkeypatch, capsys, "sample", second, first)

        assert len(sample_unit_lines(before)) == 20
        assert after == before

    def test_the_output_never_holds_an_act_value(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        label_prompt_file(path, act_of_line=lambda _number: "new_information")

        _status, units, _stderr = run_action(monkeypatch, capsys, "sample", path)
        _status, scored, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", "other,other,other"))

        assert "new_information" not in units
        assert "new_information" not in scored

    def test_acts_in_the_numbered_order_score_full_agreement_and_the_reverse_scores_less(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(4))
        act_by_line = {2: "correction", 3: "redirect", 4: "delegate", 5: "question"}
        label_prompt_file(path, act_of_line=act_by_line.__getitem__)
        _status, units, _stderr = run_action(monkeypatch, capsys, "sample", path)
        acts_in_order = [act_by_line[number] for number in shown_line_numbers(units)]

        _status, in_order, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", ",".join(acts_in_order)))
        _status, reversed_order, _stderr = run_action(
            monkeypatch, capsys, "sample", path, flags=("--acts", ",".join(reversed(acts_in_order))),
        )

        assert "act agreement: 4 of 4" in in_order.splitlines()
        assert "act agreement: 0 of 4" in reversed_order.splitlines()

    def test_an_empty_pool_exits_3(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        label_prompt_file(path, act_of_line=lambda _number: "cannot_judge")

        status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        assert status == 3
        assert f"{SAMPLE_PREFIX}showing 0 of 0 drawn units from 0 judged units" in stdout.splitlines()


class TestSampleOutputBudget:
    _SHOWN_UNDER_BUDGET = 5

    @pytest.mark.parametrize(
        ("bytes_below_five_units", "expected_shown"), [(0, 5), (1, 4)], ids=["room-for-exactly-five", "one-byte-short-of-five"],
    )
    def test_sample_shows_the_units_that_fit_the_budget_and_acts_scores_only_those_shown(
        self, monkeypatch, capsys, make_candidate_file, bytes_below_five_units, expected_shown,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(21))
        label_prompt_file(path, act_of_line=lambda number: SEVEN_ACTS[number % len(SEVEN_ACTS)])
        _status, unbudgeted, _stderr = run_action(monkeypatch, capsys, "sample", path)
        unit_lines = sample_unit_lines(unbudgeted)
        fixed_bytes = output_bytes(*(line for line in unbudgeted.splitlines() if line not in unit_lines))
        budget = fixed_bytes + output_bytes(*unit_lines[: self._SHOWN_UNDER_BUDGET]) - bytes_below_five_units
        assert budget < correction_labels._OUTPUT_BUDGET_BYTES
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)
        shown = shown_line_numbers(stdout)
        acts = ",".join(SEVEN_ACTS[number % len(SEVEN_ACTS)] for number in shown)
        status, scored, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", acts))

        assert len(shown) == expected_shown
        assert shown == shown_line_numbers(unbudgeted)[:expected_shown]
        assert len(stdout.encode("utf-8")) <= budget
        assert status == 0
        assert f"act agreement: {expected_shown} of {expected_shown}" in scored.splitlines()
