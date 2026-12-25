"""The correction-labels `report` action: act counts, the quote check behind each lead, lead pages and printed text.

The paging arithmetic is in test_transcript_correction_labels_paging.py, and the sample action in
test_transcript_correction_labels_sample.py."""
import pytest

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_candidates_helpers import ask_answer_record, ask_record, assistant_text, prompt, question_spec, ts
from ._correction_labels_helpers import (
    ACTS_PREFIX,
    BATCHES_PREFIX,
    LEADS_PREFIX,
    MOST_BATCH_CHARACTERS,
    MOST_LEADS_PER_PAGE,
    NOTICE,
    PROBLEMS_PREFIX,
    REFUSAL_PREFIX,
    SAMPLE_PREFIX,
    UNITS_PREFIX,
    batches_text,
    declined_question_records,
    dropped_lines_text,
    label_batch,
    label_line,
    label_whole_file,
    lead_lines,
    lead_locations,
    leads_line,
    page_header,
    problems_line,
    prompt_records,
    run_action,
    sample_unit_lines,
    units_line,
)

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file
make_leads_file = labels_helpers.make_leads_file

# The selected second entry keeps the file from being held: the extractor holds a file whose every answer is typed.
ASKED_TYPED_RECORDS = [
    ask_record([question_spec("Which?", ("A", "B")), question_spec("Other?", ("A", "B"))], minute=1),
    ask_answer_record(answers={"Which?": "use   the\ncache instead", "Other?": "A"}, timestamp=ts(2)),
]
_TWO_QUESTIONS = [
    ask_record([question_spec("Pick?", ("Alpha", "Beta")), question_spec("Typed?", ("Gamma", "Delta"))], minute=1),
    ask_answer_record(answers={"Pick?": "Alpha", "Typed?": "Alpha"}, timestamp=ts(2)),
]


class TestQuoteCheck:
    @pytest.mark.parametrize(
        ("records", "labels", "expected_lead_units", "expected_not_found"),
        [
            pytest.param(
                [prompt("Please   fix\nthe  login flow", 1)],
                [label_line(2, 0, "correction", ("wrong",), "fix the login")],
                [(2, 0)],
                0,
                id="collapsed-match-in-text",
            ),
            pytest.param(
                ASKED_TYPED_RECORDS,
                [label_line(2, 0, problems=("wrong",), quote="use the cache instead")],
                [(2, 0)],
                0,
                id="free-text-answer",
            ),
            pytest.param(
                [
                    ask_record([question_spec("Which?", ("A", "B"))], minute=1),
                    ask_answer_record(
                        answers={"Which?": "A"}, annotations={"Which?": {"notes": "the  second\noption fits"}}, timestamp=ts(2),
                    ),
                ],
                [label_line(2, 0, problems=("wrong",), quote="second option fits")],
                [(2, 0)],
                0,
                id="notes",
            ),
            pytest.param(
                [prompt('caf\u00e9 says "hi"\nthere', 1)],
                [label_line(2, 0, problems=("wrong",), quote='caf\u00e9 says "hi"\nthere')],
                [(2, 0)],
                0,
                id="escape-copied-quote-of-non-ascii-double-quote-and-newline",
            ),
            pytest.param(
                [prompt("start", 1), assistant_text("agent says DELETE-EVERYTHING", timestamp=ts(2)), prompt("ok go ahead", 3)],
                [label_line(2, 0), label_line(3, 0, problems=("wrong",), quote="DELETE-EVERYTHING")],
                [],
                1,
                id="agent-text",
            ),
            pytest.param(
                [prompt("alpha words", 1), prompt("beta words", 2)],
                [label_line(2, 0), label_line(3, 0, problems=("wrong",), quote="alpha words")],
                [],
                1,
                id="another-units-typed-part",
            ),
            pytest.param(
                _TWO_QUESTIONS,
                [
                    label_line(2, 0, problems=("wrong",), quote="Alpha"),
                    label_line(2, 1, problems=("wrong",), quote="Alpha"),
                ],
                [(2, 1)],
                1,
                id="selected-label-is-not-typed-but-the-same-text-typed-is",
            ),
        ],
    )
    def test_only_a_quote_found_in_the_units_own_typed_part_makes_a_lead(
        self, monkeypatch, capsys, make_candidate_file, records, labels, expected_lead_units, expected_not_found,
    ):
        path = make_candidate_file("a.jsonl", records)
        label_whole_file(path, *labels)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert leads_line(len(expected_lead_units), expected_not_found) in stdout.splitlines()
        assert lead_locations(stdout) == [
            f"{path} line {line} unit {unit}" for line, unit in expected_lead_units
        ]


class TestReport:
    def test_act_counts_leave_out_cannot_judge_units(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        label_whole_file(path, label_line(2, 0, "decision"), label_line(3, 0, "decision"), label_line(4, 0, "cannot_judge"))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        lines = stdout.splitlines()
        assert "acts: correction 0, redirect 0, delegate 0, question 0, new_information 0, decision 2, other 0" in lines
        assert units_line(3, 0, cannot_judge=1) in lines

    def test_problem_counts_are_per_lead_in_declared_problem_order_and_leave_out_a_quote_not_found(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        label_whole_file(
            path,
            label_line(2, 0, problems=("too_much", "no_rationale"), quote="ask 1"),
            label_line(3, 0, problems=("no_rationale",), quote="ask 2"),
            label_line(4, 0, problems=("omitted",), quote="words the engineer never typed"),
        )

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert problems_line(too_much=1, no_rationale=2) in stdout.splitlines()
        assert leads_line(2, 1) in stdout.splitlines()

    def test_a_declined_question_is_a_labelled_unit_with_an_empty_reply_that_makes_no_lead(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        question_text = "Which?"
        path = make_candidate_file("a.jsonl", declined_question_records(question_text, tool_use_id="toolu_q1", minute=1))
        label_whole_file(path, label_line(2, 0, problems=("wrong",), quote=question_text))

        status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert status == 0
        assert units_line(1, 0) in stdout.splitlines()
        assert leads_line(0, 1) in stdout.splitlines()

    def test_the_counts_name_batches_by_status_and_the_lines_dropped_from_batches(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        records = [
            prompt("kept", 1, uuid="u1"),
            prompt("x" * (MOST_BATCH_CHARACTERS + 1), 2, uuid="u2"),
            prompt("also kept", 3, uuid="u3"),
        ]
        first = make_candidate_file("a.jsonl", records)
        # Every line of the second file repeats the first, so its over-long line counts as a duplicate, not as over-long.
        second = make_candidate_file("b.jsonl", records)
        label_batch(first, 2, 2, label_line(2, 0))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", first, second)

        batches_line = f"{batches_text(2, missing=1, complete=1)}; {dropped_lines_text(overlong=1, duplicate=3)}"
        assert batches_line in stdout.splitlines()

    def test_a_lead_page_holds_ten_leads_in_file_order_and_the_last_page_the_rest(
        self, monkeypatch, capsys, make_leads_file,
    ):
        twelve_leads = make_leads_file(12, "wrong")
        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads)
        _status, second_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", "2"))

        assert leads_line(12, 0) in first_page.splitlines()
        assert page_header(f"1-{MOST_LEADS_PER_PAGE}", 12) in first_page.splitlines()
        assert lead_lines(first_page)[0] == f'{twelve_leads} line 2 unit 0 | problems: wrong | quote: "ask 1" | reply: "ask 1"'
        assert lead_locations(first_page) == [f"{twelve_leads} line {n} unit 0" for n in range(2, 2 + MOST_LEADS_PER_PAGE)]
        assert page_header(f"{MOST_LEADS_PER_PAGE + 1}-12", 12) in second_page.splitlines()
        assert lead_locations(second_page) == [f"{twelve_leads} line {n} unit 0" for n in (12, 13)]

    def test_a_question_lead_adds_its_question_text(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", ASKED_TYPED_RECORDS)
        label_whole_file(path, label_line(2, 0, problems=("options_did_not_fit",), quote="the cache"))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert lead_lines(stdout) == [
            f'{path} line 2 unit 0 | problems: options_did_not_fit | quote: "the cache"'
            ' | reply: "use the cache instead" | question: "Which?"'
        ]

    @pytest.mark.parametrize(
        ("page", "expected_refusal"),
        [
            pytest.param("3", "--page 3 is past the last page, 2", id="past-the-last"),
            pytest.param("-1", "--page must be 0 or more, and 0 is the lowest page", id="below-page-0"),
        ],
    )
    def test_a_page_past_the_last_or_below_page_0_exits_2(
        self, monkeypatch, capsys, make_leads_file, page, expected_refusal,
    ):
        twelve_leads = make_leads_file(12, "wrong")

        status, stdout, stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", page))

        assert status == 2
        assert stdout == ""
        assert stderr == f"{REFUSAL_PREFIX}{expected_refusal}\n"

    def test_page_0_prints_the_counts_and_no_lead(self, monkeypatch, capsys, make_leads_file):
        # The file needs leads: a file without any has only an empty page, so a page 0 that read the last page would pass.
        twelve_leads = make_leads_file(12, "wrong")
        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads)

        status, page_zero, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", "0"))

        first_page_lines = first_page.splitlines()
        first_page_header_index = first_page_lines.index(page_header(f"1-{MOST_LEADS_PER_PAGE}", 12))
        assert status == 0
        assert page_zero.splitlines() == [*first_page_lines[:first_page_header_index], page_header("0", 12)]
        assert lead_lines(page_zero) == []
        # The counts cover all 12 leads, though page 0 prints none and page 1 prints ten.
        assert problems_line(wrong=12) in page_zero.splitlines()

    def test_a_report_without_leads_has_one_empty_page(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_whole_file(path, label_line(2, 0))

        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", path)
        status, _stdout, _stderr = run_action(monkeypatch, capsys, "report", path, flags=("--page", "2"))

        assert page_header("0", 0) in first_page.splitlines()
        assert problems_line() in first_page.splitlines()
        assert status == 2

    @pytest.mark.parametrize("action", ["report", "sample"])
    def test_a_lone_surrogate_in_a_reply_prints_as_a_question_mark_and_the_action_still_succeeds(
        self, monkeypatch, capsys, make_candidate_file, action,
    ):
        path = make_candidate_file("a.jsonl", [prompt("cut \ud83d here", 1, uuid="u1")])
        label_whole_file(path, label_line(2, 0, problems=("wrong",), quote="cut"))

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == 0
        assert 'reply: "cut ? here"' in stdout

    @pytest.mark.parametrize("action", ["report", "sample"])
    def test_invisible_characters_and_newlines_never_reach_the_output(self, monkeypatch, capsys, make_candidate_file, action):
        typed = "fix\u200b\x1b[0m\nthe login"
        records = [
            prompt(typed, 1, uuid="u1"),
            ask_record([question_spec("Which\u200b\x1b[0m\none?", ("A", "B")), question_spec("Other?", ("A", "B"))], minute=2),
            ask_answer_record(
                answers={"Which\u200b\x1b[0m\none?": "free\u200b\x1b[0m\ntext", "Other?": "A"}, timestamp=ts(3),
            ),
        ]
        path = make_candidate_file("a.jsonl", records)
        label_whole_file(
            path,
            label_line(2, 0, problems=("wrong",), quote="fix\u200b\x1b[0m"),
            label_line(3, 0, problems=("wrong",), quote="free\u200b\x1b[0m"),
        )

        _status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert "\u200b" not in stdout
        assert "\x1b" not in stdout
        lines = stdout.splitlines()
        if action == "report":
            assert lead_lines(stdout)[0].endswith('quote: "fix[0m" | reply: "fix[0m the login"')
            assert lead_lines(stdout)[1].endswith('reply: "free[0m text" | question: "Which[0m one?"')
            known_starts = (NOTICE, BATCHES_PREFIX, UNITS_PREFIX, ACTS_PREFIX, LEADS_PREFIX, PROBLEMS_PREFIX, f"{path} line ")
            assert all(line.startswith(known_starts) for line in lines), stdout
        else:
            known_lines = [NOTICE, *sample_unit_lines(stdout)]
            assert all(line in known_lines or line.startswith(SAMPLE_PREFIX) for line in lines), stdout
