"""The correction-labels command's `compare` action, driven through the command line.

The count lines, the summary and disputed lines and the page header are spelled out, not built from the module, since
the engineer's terminal carries them in from outside the process.
"""
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from _config_dir import config_dir

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_labels_helpers import (
    GREP_CALL,
    MODELS_PREFIX,
    MOST_LEADS_PER_PAGE,
    NOTICE,
    READ_GUARD_ENTRY_NAME,
    SECOND_PASS_NAME,
    SECOND_PASS_STOPS_PREFIX,
    batches_text,
    dropped_lines_text,
    label_batch_in_full,
    label_line,
    label_whole_file,
    prompt_records,
    question_records,
    run_action,
    stop_line,
    unreadable_files_text,
    write_raw_labeler_files,
)

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file
make_leads_file = labels_helpers.make_leads_file

_OPUS = "claude-opus-4-1"


def exchange_records(*exchanges: tuple[str, str]) -> list:
    records = []
    for index, (agent_text, reply) in enumerate(exchanges):
        records.append(candidates_helpers.assistant_text(agent_text, timestamp=candidates_helpers.ts(2 * index + 1)))
        records.append(candidates_helpers.prompt(reply, 2 * index + 2))
    return records


def label_both_passes(path: Path, first_labels: list[str], second_labels: list[str]) -> None:
    label_whole_file(path, *first_labels)
    label_whole_file(path, *second_labels, pass_name=SECOND_PASS_NAME, model=_OPUS)


def run_compare(monkeypatch, capsys, *files: Path, flags: tuple[str, ...] = ()) -> tuple[int, str, str]:
    return run_action(monkeypatch, capsys, "compare", *files, flags=flags)


def disputed_lines(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if " | first: " in line]


@pytest.fixture()
def make_disputed_file(make_leads_file) -> Callable[[int], Path]:
    """Both passes name `wrong` on every reply, so a summary line prints above each page."""

    def make(disputed_count: int) -> Path:
        path = make_leads_file(disputed_count, "wrong")
        second_labels = [
            label_line(number, 0, problems=("omitted", "wrong"), quote="ask") for number in range(2, disputed_count + 2)
        ]
        label_whole_file(path, *second_labels, pass_name=SECOND_PASS_NAME, model=_OPUS)
        return path

    return make


class TestComparison:
    def test_a_finished_run_prints_the_counts_the_shared_problems_and_the_disputed_replies(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        a_records = exchange_records(
            ("I renamed the helper.", "what does that mean, say it shorter"),
            ("I skipped the test run.", "you left out the test, fix it"),
            ("I merged both loops.", "why did you do that, explain"),
        )
        a_path = make_candidate_file("a.jsonl", a_records + question_records("Which one?", tool_use_id="q1", minute=20))
        b_path = make_candidate_file("b.jsonl", exchange_records(
            ("I chose the slow path.", "that is wrong, use the cache"),
            ("I added a flag.", "we settled this already, drop it"),
            ("I listed two options.", "neither of those works here"),
            ("The cache is warm.", "unclear, and the numbers are off"),
        ))
        label_both_passes(
            a_path,
            [
                label_line(2, 0, "question", ("unclear", "too_much"), "what does that mean"),
                label_line(3, 0, "correction", ("omitted",), "you left out the test"),
                label_line(4, 0, "question", ("no_rationale",), "why did you do that"),
                label_line(5, 0),
            ],
            [
                label_line(2, 0, "correction", ("too_much", "unclear"), "say it shorter"),
                label_line(3, 0),
                label_line(4, 0, "question"),
                label_line(5, 0),
            ],
        )
        label_both_passes(
            b_path,
            [
                label_line(2, 0, "correction", ("wrong",), "that is wrong"),
                label_line(3, 0, "redirect"),
                label_line(4, 0),
                label_line(5, 0, "correction", ("unclear", "wrong"), "unclear"),
            ],
            [
                label_line(2, 0, "correction"),
                label_line(3, 0, "correction", ("already_decided",), "we settled this already"),
                label_line(4, 0, "redirect", ("omitted",), "neither of those works"),
                label_line(5, 0, "correction", ("unclear", "omitted"), "the numbers are off"),
            ],
        )

        status, stdout, _stderr = run_compare(monkeypatch, capsys, a_path, b_path)

        assert status == 0
        lines = stdout.splitlines()
        models_line = lines.pop(3)
        assert models_line.startswith(MODELS_PREFIX)
        assert models_line.index("sonnet 2") < models_line.index("opus 2")
        assert lines == [
            NOTICE,
            f"first pass {batches_text(2, complete=2)}; {dropped_lines_text()}",
            f"second pass {batches_text(2, complete=2)}; {dropped_lines_text()}",
            "compared 8; left out: unlabelled 0, cannot_judge 0",
            "problems: same in both 1; disputed 6 (first only 3, second only 2, different 1); none in either 1",
            "acts: same in 4 of 8",
            'both passes: unclear 2 | first pass quotes: "what does that mean" | "unclear"',
            'both passes: too_much 1 | first pass quotes: "what does that mean"',
            "disputed 1-6 of 6",
            f'{a_path} line 3 unit 0 | first: correction; problems: omitted; quote: "you left out the test"'
            ' | second: decision; problems: none | agent text: "I skipped the test run."'
            ' | reply: "you left out the test, fix it"',
            f'{a_path} line 4 unit 0 | first: question; problems: no_rationale; quote: "why did you do that"'
            ' | second: question; problems: none | agent text: "I merged both loops."'
            ' | reply: "why did you do that, explain"',
            f'{b_path} line 2 unit 0 | first: correction; problems: wrong; quote: "that is wrong"'
            ' | second: correction; problems: none | agent text: "I chose the slow path."'
            ' | reply: "that is wrong, use the cache"',
            f"{b_path} line 3 unit 0 | first: redirect; problems: none"
            ' | second: correction; problems: already_decided; quote: "we settled this already"'
            ' | agent text: "I added a flag." | reply: "we settled this already, drop it"',
            f"{b_path} line 4 unit 0 | first: decision; problems: none"
            ' | second: redirect; problems: omitted; quote: "neither of those works"'
            ' | agent text: "I listed two options." | reply: "neither of those works here"',
            f'{b_path} line 5 unit 0 | first: correction; problems: unclear, wrong; quote: "unclear"'
            ' | second: correction; problems: unclear, omitted; quote: "the numbers are off"'
            ' | agent text: "The cache is warm." | reply: "unclear, and the numbers are off"',
        ]

    def test_each_left_out_unit_counts_under_its_first_reason_and_nowhere_else(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(8))
        label_both_passes(
            path,
            [
                label_line(3, 0, problems=("wrong",), quote="ask 2"),
                label_line(5, 0, "cannot_judge"),
                label_line(6, 0, "cannot_judge"),
                label_line(7, 0, problems=("wrong",), quote="ask 6"),
                label_line(8, 0, "cannot_judge"),
                label_line(9, 0),
            ],
            [
                label_line(2, 0, problems=("wrong",), quote="ask 1"),
                label_line(6, 0),
                label_line(7, 0, "cannot_judge"),
                label_line(8, 0, problems=("wrong",), quote="paraphrased"),
                label_line(9, 0),
            ],
        )

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert status == 3
        assert stdout.splitlines()[4:] == [
            "compared 1; left out: unlabelled 4, cannot_judge 3",
            "problems: same in both 0; disputed 0 (first only 0, second only 0, different 0); none in either 1",
            "acts: same in 1 of 1",
            "disputed 0 of 0",
        ]

    def test_a_quote_the_engineer_did_not_type_is_compared_marked_and_left_out_of_the_summary(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", exchange_records(
            ("I skipped the test run.", "you left out the test"),
            ("I added a flag.", "that is wrong"),
            ("The cache is warm.", "say that again"),
        ))
        label_both_passes(
            path,
            [
                label_line(2, 0, problems=("wrong",), quote="you left out the test"),
                label_line(3, 0, problems=("wrong",), quote="that is wrong"),
                label_line(4, 0, problems=("unclear",), quote="asks for clarity"),
            ],
            [
                label_line(2, 0, problems=("omitted",), quote="the test is missing"),
                label_line(3, 0, problems=("wrong",), quote="this is incorrect"),
                label_line(4, 0, problems=("unclear",), quote="say that again"),
            ],
        )

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert status == 0
        assert stdout.splitlines()[4:] == [
            "compared 3; left out: unlabelled 0, cannot_judge 0",
            "problems: same in both 2; disputed 1 (first only 0, second only 0, different 1); none in either 0",
            "acts: same in 3 of 3",
            "both passes: unclear 1",
            'both passes: wrong 1 | first pass quotes: "that is wrong"',
            "disputed 1-1 of 1",
            f'{path} line 2 unit 0 | first: decision; problems: wrong; quote: "you left out the test"'
            ' | second: decision; problems: omitted; quote not found: "the test is missing"'
            ' | agent text: "I skipped the test run." | reply: "you left out the test"',
        ]

    def test_a_shared_problem_shows_at_most_three_quotes(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(5))
        labels = [label_line(number, 0, problems=("wrong",), quote=f"ask {number - 1}") for number in range(3, 7)]
        labels = [label_line(2, 0, problems=("wrong",), quote="paraphrased"), *labels]
        label_both_passes(path, labels, labels)

        _status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert [line for line in stdout.splitlines() if line.startswith("both passes: ")] == [
            'both passes: wrong 5 | first pass quotes: "ask 2" | "ask 3" | "ask 4"',
        ]

    def test_an_unreadable_subagent_file_is_counted_right_after_the_notice(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_both_passes(path, [label_line(2, 0)], [label_line(2, 0)])
        write_raw_labeler_files("agent-x", "{not json")

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert status == 0
        assert stdout.splitlines()[:2] == [NOTICE, unreadable_files_text(1)]


class TestDisputedLine:
    def test_a_question_unit_prints_its_question_and_no_control_or_format_character_reaches_the_output(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        question = "Keep\nthe old\x07 par\u200bser?"
        answer = "no,\ndrop\x07 it and the ali\u200bas"
        path = make_candidate_file("a.jsonl", [
            candidates_helpers.assistant_text("I changed\nthe par\u200bser\x07.", timestamp=candidates_helpers.ts(1)),
            candidates_helpers.ask_record(
                [candidates_helpers.question_spec("Rename it?"), candidates_helpers.question_spec(question)], minute=2,
            ),
            candidates_helpers.ask_answer_record(
                answers={"Rename it?": "Yes", question: answer}, timestamp=candidates_helpers.ts(3),
            ),
        ])
        label_both_passes(
            path,
            [label_line(2, 0), label_line(2, 1, "correction", ("wrong",), "drop\x07 it and the ali\u200bas")],
            [label_line(2, 0), label_line(2, 1, "correction", ("omitted", "wrong"), "no,\ndrop\x07 it")],
        )

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert status == 0
        assert [line for line in stdout.splitlines() if line.startswith("both passes: ")] == [
            'both passes: wrong 1 | first pass quotes: "drop it and the alias"',
        ]
        assert disputed_lines(stdout) == [
            f'{path} line 2 unit 1 | first: correction; problems: wrong; quote: "drop it and the alias"'
            ' | second: correction; problems: omitted, wrong; quote: "no, drop it"'
            ' | agent text: "I changed the parser. asking now"'
            ' | reply: "no, drop it and the alias" | question: "Keep the old parser?"',
        ]
        assert not {"\x07", "\u200b"} & set(stdout)

    def test_agent_text_over_300_characters_prints_only_its_last_300(self, monkeypatch, capsys, make_candidate_file):
        at_cap = "S" + "a" * 298 + "E"
        over_cap = "XS" + "b" * 298 + "E"
        path = make_candidate_file("a.jsonl", exchange_records((at_cap, "first ask"), (over_cap, "second ask")))
        label_both_passes(
            path,
            [
                label_line(2, 0, problems=("wrong",), quote="first ask"),
                label_line(3, 0, problems=("wrong",), quote="second ask"),
            ],
            [label_line(2, 0), label_line(3, 0)],
        )

        _status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert [line.split(" | ")[3] for line in disputed_lines(stdout)] == [
            f'agent text: "{at_cap}"',
            f'agent text: "…{over_cap[1:]}"',
        ]


class TestPages:
    @pytest.mark.parametrize(
        ("flags", "header", "line_numbers"),
        [
            pytest.param(
                (), f"disputed 1-{MOST_LEADS_PER_PAGE} of 11", range(2, 2 + MOST_LEADS_PER_PAGE), id="page-1-by-default",
            ),
            pytest.param(
                ("--page", "2"),
                f"disputed {MOST_LEADS_PER_PAGE + 1}-11 of 11",
                range(2 + MOST_LEADS_PER_PAGE, 13),
                id="page-2",
            ),
            pytest.param(("--page", "0"), "disputed 0 of 11", range(0), id="page-0"),
        ],
    )
    def test_a_page_holds_up_to_ten_disputed_replies(
        self, monkeypatch, capsys, make_disputed_file, flags, header, line_numbers,
    ):
        path = make_disputed_file(11)
        _status, page_1_stdout, _stderr = run_compare(monkeypatch, capsys, path)

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path, flags=flags)

        assert status == 0
        lines, page_1_lines = stdout.splitlines(), page_1_stdout.splitlines()
        assert header in lines
        page_1_header_index = page_1_lines.index(f"disputed 1-{MOST_LEADS_PER_PAGE} of 11")
        assert lines[: lines.index(header)] == page_1_lines[:page_1_header_index]
        assert [line.split(" | ")[0] for line in disputed_lines(stdout)] == [
            f"{path} line {number} unit 0" for number in line_numbers
        ]

    def test_a_page_past_the_last_exits_2_and_prints_nothing(self, monkeypatch, capsys, make_disputed_file):
        status, stdout, stderr = run_compare(monkeypatch, capsys, make_disputed_file(11), flags=("--page", "3"))

        assert status == 2
        assert stdout == ""
        assert "--page" in stderr

    def test_a_negative_page_is_refused_before_a_file_is_read(self, monkeypatch, capsys, tmp_path):
        missing = tmp_path / "missing-candidates.jsonl"

        status, stdout, stderr = run_compare(monkeypatch, capsys, missing, flags=("--page", "-1"))

        assert status == 2
        assert stdout == ""
        assert "--page" in stderr
        assert missing.name not in stderr


class TestExitStatus:
    def test_a_finished_run_with_nothing_disputed_exits_0(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_both_passes(path, [label_line(2, 0)], [label_line(2, 0)])

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert status == 0
        assert "disputed 0 of 0" in stdout.splitlines()

    @pytest.mark.parametrize(
        ("labelled_pass", "first_counts", "second_counts"),
        [(None, {"complete": 1}, {"missing": 1}), (SECOND_PASS_NAME, {"missing": 1}, {"complete": 1})],
        ids=["first", "second"],
    )
    def test_an_unfinished_pass_exits_3_and_still_prints_the_counts(
        self, monkeypatch, capsys, make_candidate_file, labelled_pass, first_counts, second_counts,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_whole_file(path, label_line(2, 0), pass_name=labelled_pass)

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        assert status == 3
        assert stdout.splitlines()[1:3] == [
            f"first pass {batches_text(1, **first_counts)}; {dropped_lines_text()}",
            f"second pass {batches_text(1, **second_counts)}; {dropped_lines_text()}",
        ]
        assert "compared 0; left out: unlabelled 1, cannot_judge 0" in stdout.splitlines()

    @pytest.mark.parametrize(
        ("stopped_pass", "other_pass"),
        [(None, SECOND_PASS_NAME), (SECOND_PASS_NAME, None)],
        ids=["first", "second"],
    )
    def test_a_stop_in_either_pass_exits_4_and_prints_nothing_after_the_models_line(
        self, monkeypatch, capsys, make_candidate_file, stopped_pass, other_pass,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_batch_in_full(path, pass_name=other_pass)
        transcript = label_batch_in_full(path, pass_name=stopped_pass, status="barred_call")

        status, stdout, _stderr = run_compare(monkeypatch, capsys, path)

        lines = stdout.splitlines()
        assert status == 4
        assert stop_line("barred_call", path, f"{GREP_CALL.name} {GREP_CALL.tool_input['pattern']}", transcript) in lines
        assert any(line.startswith(SECOND_PASS_STOPS_PREFIX) for line in lines) == (stopped_pass == SECOND_PASS_NAME)
        assert lines[-1].startswith(MODELS_PREFIX)

    @pytest.mark.parametrize("damaged_pass", [None, SECOND_PASS_NAME], ids=["first", "second"])
    def test_an_unparsed_transcript_of_either_pass_raises(
        self, monkeypatch, capsys, make_candidate_file, damaged_pass,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_batch_in_full(path, pass_name=damaged_pass, status="unparsed")

        with pytest.raises(json.JSONDecodeError):
            run_compare(monkeypatch, capsys, path)


class TestReadGuard:
    def test_an_armed_guard_refuses(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_both_passes(path, [label_line(2, 0)], [label_line(2, 0)])
        guard = config_dir() / READ_GUARD_ENTRY_NAME
        guard.touch()

        status, stdout, stderr = run_compare(monkeypatch, capsys, path)

        assert status == 2
        assert stdout == ""
        assert str(guard) in stderr
