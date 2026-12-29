"""How the correction-labels command cuts candidate lines into batches, and derives each line's units: `_capped_runs`,
`_plan_batches` and `_units_of_line` over in-memory lines. The same plan, seen through `plan`'s output, is in
test_transcript_correction_labels.py."""
import pytest
from transcript_analysis import correction_labels

from ._correction_labels_helpers import MOST_BATCH_CHARACTERS as _MOST_CHARACTERS
from ._correction_labels_helpers import MOST_BATCH_LINES as _MOST_LINES

_FILE_KEY = "0123456789abcdef"


def prompt_line(number: int, length: int = 10) -> correction_labels._CandidateLine:
    return correction_labels._CandidateLine(number, "p" * length, {"kind": "prompt", "text": "t"})


def question_line(number: int, entries: int = 1, length: int = 10) -> correction_labels._CandidateLine:
    record = {"kind": "question", "questions": [{"question": "Which?"}] * entries}
    return correction_labels._CandidateLine(number, "q" * length, record)


def numbers_of(runs) -> list[list[int]]:
    return [[line.number for line in run] for run in runs]


def candidate_file(path: str, lines: list[correction_labels._CandidateLine]) -> correction_labels._CandidateFile:
    return correction_labels._CandidateFile(path, _FILE_KEY, tuple(lines))


def batch_ranges(batch_plan: correction_labels._BatchPlan) -> list[tuple[str, int, int, int]]:
    return [(each.file.literal_path, each.first_line, each.last_line, each.units) for each in batch_plan.batches]


class TestCappedRuns:
    def test_no_lines_make_no_run(self):
        assert correction_labels._capped_runs([]) == []

    @pytest.mark.parametrize(
        ("line_count", "expected_runs"),
        [
            (_MOST_LINES, [list(range(2, _MOST_LINES + 2))]),
            (_MOST_LINES + 1, [list(range(2, _MOST_LINES + 2)), [_MOST_LINES + 2]]),
        ],
        ids=["at-the-line-cap", "one-past-the-line-cap"],
    )
    def test_a_run_holds_at_most_the_line_cap(self, line_count, expected_runs):
        lines = [prompt_line(number) for number in range(2, 2 + line_count)]

        assert numbers_of(correction_labels._capped_runs(lines)) == expected_runs

    @pytest.mark.parametrize(
        ("second_length", "expected_runs"),
        [(_MOST_CHARACTERS // 2, [[2, 3]]), (_MOST_CHARACTERS // 2 + 1, [[2], [3]])],
        ids=["at-the-character-cap", "one-past-the-character-cap"],
    )
    def test_a_run_holds_at_most_the_character_cap(self, second_length, expected_runs):
        lines = [prompt_line(2, _MOST_CHARACTERS // 2), prompt_line(3, second_length)]

        assert numbers_of(correction_labels._capped_runs(lines)) == expected_runs

    def test_a_cap_never_ends_a_run_on_a_question_whose_next_line_is_a_prompt(self):
        question_number = _MOST_LINES + 1
        lines = [
            *(prompt_line(number) for number in range(2, question_number)),
            question_line(question_number),
            prompt_line(question_number + 1),
        ]

        assert numbers_of(correction_labels._capped_runs(lines)) == [
            list(range(2, question_number)),
            [question_number, question_number + 1],
        ]

    def test_a_cap_may_end_a_run_on_a_question_whose_next_line_is_a_question(self):
        question_number = _MOST_LINES + 1
        lines = [
            *(prompt_line(number) for number in range(2, question_number)),
            question_line(question_number),
            question_line(question_number + 1),
        ]

        assert numbers_of(correction_labels._capped_runs(lines)) == [
            list(range(2, question_number + 1)),
            [question_number + 1],
        ]

    def test_a_question_that_opens_the_run_stays_in_it(self):
        lines = [question_line(2, length=_MOST_CHARACTERS), prompt_line(3)]

        assert numbers_of(correction_labels._capped_runs(lines)) == [[2], [3]]

    def test_a_question_carried_to_the_next_run_that_is_still_too_full_for_the_prompt_runs_alone(self):
        lines = [prompt_line(2, 10), question_line(3, length=_MOST_CHARACTERS - 10), prompt_line(4, _MOST_CHARACTERS // 2)]

        assert numbers_of(correction_labels._capped_runs(lines)) == [[2], [3], [4]]


class TestUnitsOfLine:
    def test_a_question_entry_with_no_answer_or_notes_is_one_unit_with_an_empty_reply_and_its_question_kept(self):
        record = {
            "kind": "question",
            "preceding_assistant_text": "asking",
            "questions": [{"question": "Which?", "answer": None, "answer_is_free_text": None, "notes": None}],
        }
        line = correction_labels._CandidateLine(3, "q" * 10, record)

        units = correction_labels._units_of_line(candidate_file("/x/a.jsonl", [line]), line)

        assert [(unit.line, unit.index, unit.reply_text, unit.typed_parts, unit.question_text) for unit in units] == [
            (3, 0, "", (), "Which?")
        ]


class TestPlanBatches:
    def test_a_batch_names_its_file_first_and_last_line_and_units(self):
        lines = [prompt_line(2), question_line(3, entries=3), prompt_line(4)]

        batch_plan = correction_labels._plan_batches([candidate_file("/x/a.jsonl", lines)])

        assert batch_ranges(batch_plan) == [("/x/a.jsonl", 2, 4, 5)]
        assert (batch_plan.overlong_lines, batch_plan.duplicate_lines) == (0, 0)

    def test_files_are_planned_in_path_order_whatever_the_argument_order(self):
        later = candidate_file("/x/b.jsonl", [prompt_line(2, 11)])
        earlier = candidate_file("/x/a.jsonl", [prompt_line(2, 12)])

        batch_plan = correction_labels._plan_batches([later, earlier])

        assert [each[0] for each in batch_ranges(batch_plan)] == ["/x/a.jsonl", "/x/b.jsonl"]

    def test_a_line_over_the_character_cap_joins_no_batch_ends_the_run_and_is_counted(self):
        lines = [prompt_line(2), prompt_line(3, _MOST_CHARACTERS + 1), prompt_line(4)]

        batch_plan = correction_labels._plan_batches([candidate_file("/x/a.jsonl", lines)])

        assert batch_ranges(batch_plan) == [("/x/a.jsonl", 2, 2, 1), ("/x/a.jsonl", 4, 4, 1)]
        assert (batch_plan.overlong_lines, batch_plan.duplicate_lines) == (1, 0)

    def test_a_line_of_exactly_the_character_cap_is_batched(self):
        batch_plan = correction_labels._plan_batches([candidate_file("/x/a.jsonl", [prompt_line(2, _MOST_CHARACTERS)])])

        assert batch_ranges(batch_plan) == [("/x/a.jsonl", 2, 2, 1)]
        assert batch_plan.overlong_lines == 0

    def test_a_line_equal_to_a_line_of_an_earlier_file_is_dropped_counted_and_ends_the_run(self):
        earlier = candidate_file("/x/a.jsonl", [prompt_line(2, 10)])
        later = candidate_file("/x/b.jsonl", [prompt_line(2, 11), prompt_line(3, 10), prompt_line(4, 12)])

        batch_plan = correction_labels._plan_batches([earlier, later])

        assert batch_ranges(batch_plan) == [("/x/a.jsonl", 2, 2, 1), ("/x/b.jsonl", 2, 2, 1), ("/x/b.jsonl", 4, 4, 1)]
        assert (batch_plan.overlong_lines, batch_plan.duplicate_lines) == (0, 1)

    def test_a_line_repeated_inside_its_own_file_is_kept(self):
        batch_plan = correction_labels._plan_batches([candidate_file("/x/a.jsonl", [prompt_line(2, 10), prompt_line(3, 10)])])

        assert batch_ranges(batch_plan) == [("/x/a.jsonl", 2, 3, 2)]
        assert batch_plan.duplicate_lines == 0

    def test_a_file_with_no_line_after_its_scope_record_plans_no_batch(self):
        batch_plan = correction_labels._plan_batches([candidate_file("/x/a.jsonl", [])])

        assert batch_plan.batches == ()
        assert (batch_plan.overlong_lines, batch_plan.duplicate_lines) == (0, 0)
