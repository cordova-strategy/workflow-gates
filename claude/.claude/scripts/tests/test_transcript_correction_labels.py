"""The correction-labels command's file checks, batch plan, `plan` output, bare-subcommand refusal, and the report and
sample output that depends on the text it prints or on no unit being shown.

The cases that match, retry or stop on a labeler transcript, and the labels, leads and pages read from one, are in
test_transcript_correction_labels_returns.py."""
import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import init_git_repo_with_commit
from transcript_analysis import cli, correction_labels

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_candidates_helpers import ask_answer_record, ask_record, prompt, question_session, question_spec, ts
from ._correction_labels_helpers import (
    NOTICE,
    dropped_lines_text,
    file_lines,
    label_line,
    label_whole_file,
    lead_lines,
    listed_text,
    output_bytes,
    parse_plan,
    prompt_records,
    question_records,
    run_action,
    run_labels,
    run_plan,
    status_counts,
)

_REFUSAL_PREFIX = "correction-labels: "

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
real_git_check = candidates_helpers.real_git_check
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file


def rewrite_line(path: Path, number: int, edit: Callable[[dict], None]) -> None:
    lines = file_lines(path)
    record = json.loads(lines[number - 1])
    edit(record)
    lines[number - 1] = json.dumps(record, ensure_ascii=True, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def set_line_length(path: Path, number: int, length: int) -> None:
    """Pads line `number` with an extra key until the line is exactly `length` characters, newline not counted."""
    rewrite_line(path, number, lambda record: record.update(padding=""))
    unpadded_length = len(file_lines(path)[number - 1])
    assert length >= unpadded_length
    rewrite_line(path, number, lambda record: record.update(padding="a" * (length - unpadded_length)))


def line_ranges(stdout: str) -> list[tuple[int, int]]:
    _totals, batches = parse_plan(stdout)
    return [(batch["first_line"], batch["last_line"]) for batch in batches]


def assert_refused(result: tuple[int, str, str], literal_path: str, reason: str) -> None:
    status, stdout, stderr = result
    assert status == 2
    assert stdout == ""
    assert stderr.startswith(f"{_REFUSAL_PREFIX}{literal_path!r} {reason}"), stderr


class TestFileChecks:
    def test_a_relative_path_is_refused(self, monkeypatch, capsys):
        result = run_plan(monkeypatch, capsys, "candidates.jsonl")

        assert_refused(result, "candidates.jsonl", "is not an absolute path")

    def test_a_missing_file_is_refused(self, monkeypatch, capsys, tmp_path):
        missing = tmp_path / "missing.jsonl"

        result = run_plan(monkeypatch, capsys, missing)

        assert_refused(result, str(missing), "is not a regular file")

    def test_a_directory_is_refused(self, monkeypatch, capsys, tmp_path):
        result = run_plan(monkeypatch, capsys, tmp_path)

        assert_refused(result, str(tmp_path), "is not a regular file")

    def test_a_path_given_twice_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))

        result = run_plan(monkeypatch, capsys, path, path)

        assert_refused(result, str(path), "names a file given more than once")

    def test_a_non_ascii_byte_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        path.write_bytes(path.read_bytes() + "é\n".encode())

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "holds a non-ASCII byte")

    @pytest.mark.parametrize(
        "bad_line",
        ["not json at all", "[1, 2]", '"a string"', "", '{"schema_version":1,"kind":"prompt","text":"cut mid-li'],
        ids=["prose", "array", "string", "blank", "cut-mid-line"],
    )
    def test_a_line_that_is_not_a_json_object_is_refused(self, monkeypatch, capsys, make_candidate_file, bad_line):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        path.write_text(path.read_text(encoding="ascii") + bad_line + "\n", encoding="ascii")

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 3 is not a JSON object")

    def test_an_empty_file_is_refused(self, monkeypatch, capsys, tmp_path):
        path = tmp_path / "empty.jsonl"
        path.write_text("")

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 1 is not a scope record")

    def test_a_first_line_that_is_not_a_scope_record_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        lines = file_lines(path)
        path.write_text("\n".join([lines[1], lines[0], *lines[2:]]) + "\n", encoding="ascii")

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 1 is not a scope record")

    @pytest.mark.parametrize("number", [1, 2], ids=["scope-line", "later-line"])
    @pytest.mark.parametrize("version", [2, 0, True, "1", 1.5, None], ids=repr)
    def test_an_unknown_schema_version_is_refused(self, monkeypatch, capsys, make_candidate_file, number, version):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        rewrite_line(path, number, lambda record: record.update(schema_version=version))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), f"line {number} has an unknown schema_version")

    @pytest.mark.parametrize("kind", ["scope", "note", None, 7], ids=repr)
    def test_an_unknown_kind_is_refused(self, monkeypatch, capsys, make_candidate_file, kind):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        rewrite_line(path, 2, lambda record: record.update(kind=kind))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 2 has an unknown kind")

    def test_a_read_field_of_the_wrong_type_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", question_session())
        rewrite_line(path, 2, lambda record: record.update(text=7))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 2 has a text that is not a string")

    def test_a_file_that_passes_every_check_is_planned(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", question_session())

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 3
        assert line_ranges(stdout) == [(2, 3)]


class TestHeldFiles:
    @staticmethod
    def _held_file(make_candidate_file) -> Path:
        path = make_candidate_file("held.jsonl", prompt_records(1))
        rewrite_line(path, 1, lambda record: record["checks"].update(failed_relations=["answers_read"]))
        return path

    def test_a_held_file_is_refused_without_include_held(self, monkeypatch, capsys, make_candidate_file):
        path = self._held_file(make_candidate_file)

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "is held back")

    def test_a_held_file_is_planned_with_include_held(self, monkeypatch, capsys, make_candidate_file):
        path = self._held_file(make_candidate_file)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=("--include-held",))

        assert status == 3
        assert line_ranges(stdout) == [(2, 2)]

    def test_include_held_does_not_excuse_another_failed_check(self, monkeypatch, capsys, make_candidate_file):
        path = self._held_file(make_candidate_file)
        rewrite_line(path, 2, lambda record: record.update(kind="note"))

        result = run_plan(monkeypatch, capsys, path, flags=("--include-held",))

        assert_refused(result, str(path), "line 2 has an unknown kind")


class TestWorkTreeCheck:
    def test_a_file_in_a_git_work_tree_is_refused(
        self, monkeypatch, capsys, make_candidate_file, tmp_path, real_git_check,
    ):
        source = make_candidate_file("a.jsonl", prompt_records(1))
        repo = init_git_repo_with_commit(tmp_path / "repo")
        inside = Path(shutil.copy(source, repo / "a.jsonl"))

        result = run_plan(monkeypatch, capsys, inside)

        assert_refused(result, str(inside), "lies in a git work tree")

    def test_a_file_outside_any_work_tree_is_planned(self, monkeypatch, capsys, make_candidate_file, real_git_check):
        path = make_candidate_file("a.jsonl", prompt_records(1))

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 3
        assert line_ranges(stdout) == [(2, 2)]


class TestCliWiring:
    def test_a_bare_subcommand_exits_2(self, monkeypatch, capsys):
        status, stdout, stderr = run_labels(monkeypatch, capsys)

        assert status == 2
        assert stdout == ""
        assert stderr.startswith(f"{_REFUSAL_PREFIX}pass one action: plan")

    def test_plan_defaults_and_bound_function(self):
        args = cli.build_parser().parse_args(["correction-labels", "plan", "/a.jsonl", "/b.jsonl"])

        assert args.action == "plan"
        assert args.files == ["/a.jsonl", "/b.jsonl"]
        assert args.include_held is False
        assert args.func is correction_labels.cmd_correction_labels

    def test_plan_without_a_file_exits_2(self, monkeypatch, capsys):
        status, stdout, stderr = run_labels(monkeypatch, capsys, "plan")

        assert status == 2
        assert stdout == ""
        assert "the following arguments are required: FILE" in stderr


class TestPlanOutput:
    def test_the_notice_totals_line_and_batch_line_for_one_file(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", [prompt("SENTINEL-REPLY-TEXT", 1, uuid="u1"), *prompt_records(1, first_minute=2)])

        status, stdout, stderr = run_plan(monkeypatch, capsys, path)

        assert status == 3
        assert stderr == ""
        assert stdout.splitlines()[0] == NOTICE
        totals, batches = parse_plan(stdout)
        assert totals == f"batches: 1 {status_counts(missing=1)}; {listed_text(1, 1)}; {dropped_lines_text()}"
        assert batches == [{
            "file": str(path),
            "first_line": 2,
            "last_line": 3,
            "units": 2,
            "status": "missing",
            "dispatch": labels_helpers.dispatch_sentence(2, 3, path, 2, labels_helpers.content_key(path)),
        }]
        assert "SENTINEL-REPLY-TEXT" not in stdout

    def test_a_file_holding_only_its_scope_record_plans_no_batch_and_exits_0(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", [])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 0
        totals, batches = parse_plan(stdout)
        assert totals == f"batches: 0 {status_counts()}; {listed_text(0, 0)}; {dropped_lines_text()}"
        assert batches == []

    def test_a_question_line_counts_one_unit_per_entry(self, monkeypatch, capsys, make_candidate_file):
        records = [
            *prompt_records(1),
            ask_record([question_spec("First?"), question_spec("Second?")], minute=2),
            ask_answer_record(answers={"First?": "Yes", "Second?": "No"}, timestamp=ts(3)),
        ]
        path = make_candidate_file("a.jsonl", records)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        (batch,) = parse_plan(stdout)[1]
        assert (batch["first_line"], batch["last_line"], batch["units"]) == (2, 3, 3)


class TestBatchCaps:
    @pytest.mark.parametrize(
        ("line_count", "expected_ranges"),
        [(20, [(2, 21)]), (21, [(2, 21), (22, 22)])],
        ids=["20-lines", "21-lines"],
    )
    def test_a_batch_holds_at_most_20_lines(self, monkeypatch, capsys, make_candidate_file, line_count, expected_ranges):
        path = make_candidate_file("a.jsonl", prompt_records(line_count))

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == expected_ranges

    @pytest.mark.parametrize(
        ("second_line_length", "expected_ranges"),
        [(12_000, [(2, 3)]), (12_001, [(2, 2), (3, 3)])],
        ids=["24000-characters", "24001-characters"],
    )
    def test_a_batch_holds_at_most_24000_characters_without_newlines(
        self, monkeypatch, capsys, make_candidate_file, second_line_length, expected_ranges,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        set_line_length(path, 2, 12_000)
        set_line_length(path, 3, second_line_length)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == expected_ranges

    def test_a_line_of_exactly_24000_characters_is_batched(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        set_line_length(path, 2, 24_000)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        totals, batches = parse_plan(stdout)
        assert [(batch["first_line"], batch["last_line"]) for batch in batches] == [(2, 2)]
        assert dropped_lines_text() in totals

    def test_an_over_long_line_joins_no_batch_ends_the_run_and_is_counted(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        set_line_length(path, 3, 24_001)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        totals, batches = parse_plan(stdout)
        assert [(batch["first_line"], batch["last_line"]) for batch in batches] == [(2, 2), (4, 4)]
        assert "batches: 2 " in totals
        assert dropped_lines_text(overlong=1) in totals


class TestQuestionBeforePromptBoundary:
    """A cap never ends a run on a question whose next line is a prompt, unless that question opens the run."""

    def test_the_line_cap_ends_the_run_before_a_question_followed_by_a_prompt(self, monkeypatch, capsys, make_candidate_file):
        records = [
            *prompt_records(19),
            *question_records("Which?", tool_use_id="toolu_q1", minute=20),
            prompt("after", 22, uuid="u22"),
        ]
        path = make_candidate_file("a.jsonl", records)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == [(2, 20), (21, 22)]

    def test_the_line_cap_keeps_a_question_followed_by_a_question(self, monkeypatch, capsys, make_candidate_file):
        records = [
            *prompt_records(19),
            *question_records("Which?", tool_use_id="toolu_q1", minute=20),
            *question_records("Which again?", tool_use_id="toolu_q2", minute=22),
        ]
        path = make_candidate_file("a.jsonl", records)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == [(2, 21), (22, 22)]

    def test_the_character_cap_ends_the_run_before_a_question_followed_by_a_prompt(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        records = [
            prompt("first", 1, uuid="u1"),
            *question_records("Which?", tool_use_id="toolu_q1", minute=2),
            prompt("after", 4, uuid="u4"),
        ]
        path = make_candidate_file("a.jsonl", records)
        set_line_length(path, 2, 12_000)
        set_line_length(path, 3, 12_000)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == [(2, 2), (3, 4)]

    def test_a_question_that_opens_the_run_stays_in_it(self, monkeypatch, capsys, make_candidate_file):
        records = [*question_records("Which?", tool_use_id="toolu_q1", minute=1), prompt("after", 3, uuid="u3")]
        path = make_candidate_file("a.jsonl", records)
        set_line_length(path, 2, 24_000)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == [(2, 2), (3, 3)]


class TestRepeatedLines:
    def test_a_line_repeated_from_an_earlier_file_is_dropped_counted_and_ends_the_run(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        earlier = make_candidate_file("a.jsonl", prompt_records(2))
        later = make_candidate_file("b.jsonl", prompt_records(3))

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, earlier, later)

        totals, batches = parse_plan(stdout)
        assert [(batch["file"], batch["first_line"], batch["last_line"]) for batch in batches] == [
            (str(earlier), 2, 3),
            (str(later), 4, 4),
        ]
        assert dropped_lines_text(duplicate=2) in totals

    def test_a_repeated_line_between_two_kept_lines_ends_the_run_and_is_counted_once(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        earlier = make_candidate_file("a.jsonl", prompt_records(2))
        repeated_second = prompt("ask 2", 2, uuid="u2")
        later = make_candidate_file(
            "b.jsonl", [prompt("fresh before", 1, uuid="u1"), repeated_second, prompt("fresh after", 3, uuid="u3")],
        )
        assert file_lines(later)[2] == file_lines(earlier)[2]

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, earlier, later)

        totals, batches = parse_plan(stdout)
        assert [(batch["file"], batch["first_line"], batch["last_line"]) for batch in batches] == [
            (str(earlier), 2, 3),
            (str(later), 2, 2),
            (str(later), 4, 4),
        ]
        assert dropped_lines_text(duplicate=1) in totals

    def test_a_line_repeated_inside_its_own_file_is_not_dropped(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        lines = file_lines(path)
        path.write_text("\n".join([*lines, lines[1]]) + "\n", encoding="ascii")

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        totals, _batches = parse_plan(stdout)
        assert line_ranges(stdout) == [(2, 3)]
        assert dropped_lines_text() in totals

    def test_two_lines_sharing_an_id_with_different_text_are_both_kept(self, monkeypatch, capsys, make_candidate_file):
        earlier = make_candidate_file("a.jsonl", [prompt("alpha", 1, uuid="u1")])
        later = make_candidate_file("b.jsonl", [prompt("beta", 1, uuid="u1")])
        earlier_id = json.loads(file_lines(earlier)[1])["id"]
        assert json.loads(file_lines(later)[1])["id"] == earlier_id

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, earlier, later)

        totals, batches = parse_plan(stdout)
        assert [(batch["file"], batch["first_line"], batch["last_line"]) for batch in batches] == [
            (str(earlier), 2, 2),
            (str(later), 2, 2),
        ]
        assert dropped_lines_text() in totals

    def test_the_plan_is_the_same_whatever_the_argument_order(self, monkeypatch, capsys, make_candidate_file):
        first = make_candidate_file("a.jsonl", prompt_records(2))
        second = make_candidate_file("b.jsonl", prompt_records(3))

        _status, in_path_order, _stderr = run_plan(monkeypatch, capsys, first, second)
        _status, in_reverse_order, _stderr = run_plan(monkeypatch, capsys, second, first)

        assert in_path_order == in_reverse_order
        assert dropped_lines_text(duplicate=2) in parse_plan(in_path_order)[0]


class TestOutputBudget:
    @pytest.fixture()
    def six_single_batch_files(self, make_candidate_file) -> list[Path]:
        return [make_candidate_file(f"f{number}.jsonl", [prompt(f"file {number}", 1, uuid="u1")]) for number in range(1, 7)]

    def test_plan_stops_listing_batches_once_the_next_would_pass_the_budget(
        self, monkeypatch, capsys, six_single_batch_files,
    ):
        budget = 1_200
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files)

        totals, batches = parse_plan(stdout)
        assert status == 3
        assert 1 <= len(batches) < 6
        assert f"{listed_text(len(batches), 6)};" in totals
        assert len(batches) == 1 or len(stdout.encode("utf-8")) <= budget

    def test_plan_always_lists_the_first_batch_even_when_it_alone_passes_the_budget(
        self, monkeypatch, capsys, six_single_batch_files,
    ):
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", 1)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files)

        totals, batches = parse_plan(stdout)
        assert [batch["file"] for batch in batches] == [str(six_single_batch_files[0])]
        assert f"{listed_text(1, 6)};" in totals

    def test_plan_lists_every_batch_within_the_default_budget(self, monkeypatch, capsys, six_single_batch_files):
        _status, stdout, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files)

        totals, batches = parse_plan(stdout)
        assert len(batches) == 6
        assert f"{listed_text(6, 6)};" in totals

    def test_a_report_page_of_multi_byte_replies_is_cut_by_bytes_not_characters(self, monkeypatch, capsys, make_candidate_file):
        wide_reply = "\u4e2d" * 100  # Three bytes each in UTF-8, so a page cut by characters would overrun the byte budget.
        records = [prompt(f"caf\u00e9 {minute} {wide_reply}", minute, uuid=f"u{minute}") for minute in range(1, 7)]
        path = make_candidate_file("a.jsonl", records)
        labels = [label_line(number, 0, problems=("wrong",), quote=f"caf\u00e9 {number - 1}") for number in range(2, 8)]
        label_whole_file(path, *labels)
        _status, unbudgeted, _stderr = run_action(monkeypatch, capsys, "report", path)
        leads = lead_lines(unbudgeted)
        budget = output_bytes(*(line for line in unbudgeted.splitlines() if line not in leads)) + output_bytes(*leads[:2])
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert len(leads) == 6
        assert "leads 1-2 of 6" in first_page.splitlines()
        assert len(first_page.encode("utf-8")) <= budget


class TestUnprintableAndEmptyOutput:
    @pytest.mark.parametrize("action", ["report", "sample"])
    def test_a_lone_surrogate_in_a_reply_prints_as_a_question_mark_and_the_action_still_succeeds(
        self, monkeypatch, capsys, make_candidate_file, action,
    ):
        path = make_candidate_file("a.jsonl", [prompt("cut \ud83d here", 1, uuid="u1")])
        label_whole_file(path, label_line(2, 0, problems=("wrong",), quote="cut"))

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == 0
        assert 'reply: "cut ? here"' in stdout

    def test_acts_with_no_unit_shown_exit_2_instead_of_being_dropped(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))

        status, stdout, stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", "decision"))

        assert status == 2
        assert stdout == ""
        assert stderr.startswith(f"{_REFUSAL_PREFIX}--acts names 1 acts for the 0 units shown")
