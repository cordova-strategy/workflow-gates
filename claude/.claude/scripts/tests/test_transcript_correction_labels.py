"""The correction-labels command's file checks, read guard, batch plan, `plan` output, bare-subcommand refusal, and the
retry, stop-line and exit-status wiring that sits on top of a batch's status.

The batch plan over in-memory lines is in test_transcript_correction_labels_batching.py. The cases that decide a batch's
status from a labeler transcript are in test_transcript_correction_labels_returns.py, and the leads, pages and sample
draw read from one are in the report, paging and sample files of the same name."""
import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from _config_dir import config_dir
from helpers import init_git_repo_with_commit
from transcript_analysis import cli, correction_labels

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_candidates_helpers import ask_answer_record, ask_record, prompt, question_session, question_spec, ts
from ._correction_labels_helpers import (
    ACTIONS,
    DEFAULT_TIMESTAMP,
    MOST_BATCH_CHARACTERS,
    MOST_BATCH_LINES,
    NOTICE,
    READ_GUARD_ENTRY_NAME,
    REFUSAL_PREFIX,
    ExtraCall,
    batches_text,
    dropped_lines_text,
    file_lines,
    file_tree,
    label_batch,
    label_line,
    label_whole_file,
    later_timestamp,
    leads_line,
    listed_text,
    output_bytes,
    parse_plan,
    problems_line,
    prompt_records,
    run_action,
    run_labels,
    run_plan,
    stop_line,
    units_line,
)

_WORK_TREE_REASON = "lies in a git work tree, or git could not rule that out"
_EARLIER = DEFAULT_TIMESTAMP
_LATER = later_timestamp()
_GREP_CALL = labels_helpers.GREP_CALL
# The lines of a batch of the most lines: the scope record is line 1, so the batch runs from line 2.
_LAST_LINE_OF_A_FULL_BATCH = MOST_BATCH_LINES + 1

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
    assert stderr == f"{REFUSAL_PREFIX}{literal_path!r} {reason}\n"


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

    def test_a_file_without_read_permission_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        path.chmod(0)
        try:
            if os.access(path, os.R_OK):
                pytest.skip("this account can read a file with no permissions, as root can")
            result = run_plan(monkeypatch, capsys, path)
        finally:
            path.chmod(0o600)

        assert_refused(result, str(path), "cannot be read")

    def test_a_non_ascii_byte_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        path.write_bytes(path.read_bytes() + "é\n".encode())

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "holds a non-ASCII byte")

    @pytest.mark.parametrize(
        "bad_line",
        [
            "not json at all",
            "[1, 2]",
            '"a string"',
            "",
            '{"schema_version":1,"kind":"prompt","text":"cut mid-li',
        ],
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

    def test_a_scope_record_without_failed_relations_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        rewrite_line(path, 1, lambda record: record["checks"].pop("failed_relations"))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 1 has a checks.failed_relations that is not a list of strings")

    def test_a_question_line_whose_questions_is_not_a_list_of_objects_is_refused(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", question_session())
        rewrite_line(path, 3, lambda record: record.update(questions="Which one?"))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 3 has a questions field that is not a list of objects")

    def test_a_question_entry_with_a_wrongly_typed_question_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", question_session())
        rewrite_line(path, 3, lambda record: record["questions"][0].update(question=7))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 3 has a questions[0].question of the wrong type")

    def test_a_prompt_line_whose_agent_text_is_not_a_string_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        rewrite_line(path, 2, lambda record: record.update(preceding_assistant_text=7))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 2 has a preceding_assistant_text that is not a string")

    def test_a_question_line_without_its_agent_text_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", question_session())
        rewrite_line(path, 3, lambda record: record.pop("preceding_assistant_text"))

        result = run_plan(monkeypatch, capsys, path)

        assert_refused(result, str(path), "line 3 has a preceding_assistant_text that is not a string")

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

        assert_refused(
            result, str(path), "is held back: its scope record lists failed relations, which --include-held accepts",
        )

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

        assert_refused(result, str(inside), _WORK_TREE_REASON)

    def test_a_symlink_in_a_clean_folder_to_a_file_in_a_git_work_tree_is_refused(
        self, monkeypatch, capsys, make_candidate_file, out_dir, tmp_path, real_git_check,
    ):
        source = make_candidate_file("a.jsonl", prompt_records(1))
        repo = init_git_repo_with_commit(tmp_path / "repo")
        inside = Path(shutil.copy(source, repo / "a.jsonl"))
        link = out_dir / "link.jsonl"
        link.symlink_to(inside)

        result = run_plan(monkeypatch, capsys, link)

        assert_refused(result, str(link), _WORK_TREE_REASON)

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
        assert stderr == f"{REFUSAL_PREFIX}pass one action: plan, report, sample, compare\n"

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
        assert totals == f"{batches_text(1, missing=1)}; {listed_text(1, 1)}; {dropped_lines_text()}"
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
        assert totals == f"{batches_text(0)}; {listed_text(0, 0)}; {dropped_lines_text()}"
        assert batches == []

    def test_a_file_whose_only_line_is_over_long_plans_no_batch_and_exits_0_with_the_line_counted(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        set_line_length(path, 2, MOST_BATCH_CHARACTERS + 1)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        totals, batches = parse_plan(stdout)
        assert status == 0
        assert batches == []
        assert totals == f"{batches_text(0)}; {listed_text(0, 0)}; {dropped_lines_text(overlong=1)}"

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
    def test_plan_lists_the_batches_the_line_cap_cuts(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(MOST_BATCH_LINES + 1))

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert line_ranges(stdout) == [
            (2, _LAST_LINE_OF_A_FULL_BATCH),
            (_LAST_LINE_OF_A_FULL_BATCH + 1, _LAST_LINE_OF_A_FULL_BATCH + 1),
        ]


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


class TestOutputBudget:
    @pytest.fixture()
    def six_single_batch_files(self, make_candidate_file) -> list[Path]:
        return [make_candidate_file(f"f{number}.jsonl", [prompt(f"file {number}", 1, uuid="u1")]) for number in range(1, 7)]

    @pytest.mark.parametrize(
        ("bytes_below_three_batches", "expected_listed"),
        [(0, 3), (1, 2)],
        ids=["room-for-exactly-three", "one-byte-short-of-three"],
    )
    def test_plan_stops_listing_batches_once_the_next_would_pass_the_budget(
        self, monkeypatch, capsys, six_single_batch_files, bytes_below_three_batches, expected_listed,
    ):
        _status, unbudgeted, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files)
        notice_and_totals, batch_lines = unbudgeted.splitlines()[:2], unbudgeted.splitlines()[2:]
        budget = output_bytes(*notice_and_totals) + output_bytes(*batch_lines[:3]) - bytes_below_three_batches
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files)

        totals, batches = parse_plan(stdout)
        assert status == 3
        assert len(batches) == expected_listed
        assert f"{listed_text(expected_listed, 6)};" in totals
        assert len(stdout.encode("utf-8")) <= budget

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

    @pytest.mark.parametrize(
        ("bytes_below_three_batches", "expected_listed"),
        [(0, 3), (1, 2)],
        ids=["room-for-exactly-three", "one-byte-short-of-three"],
    )
    def test_the_lines_a_second_pass_adds_before_the_totals_count_toward_the_budget(
        self, monkeypatch, capsys, six_single_batch_files, bytes_below_three_batches, expected_listed,
    ):
        """The first file is labelled in both passes by one family, and the second in the first pass by no known one."""
        label_whole_file(six_single_batch_files[0], label_line(2, 0))
        label_whole_file(six_single_batch_files[0], label_line(2, 0), pass_name=labels_helpers.SECOND_PASS_NAME)
        label_whole_file(six_single_batch_files[1], label_line(2, 0), model=labels_helpers.NO_MODEL)
        labels_helpers.write_raw_labeler_files("agent-x", "{not json")
        flags = labels_helpers.SECOND_PASS_FLAGS
        _status, unbudgeted, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files, flags=flags)
        heading_lines = labels_helpers.parse_plan_output(unbudgeted).heading_lines
        through_totals = unbudgeted.splitlines()[: len(heading_lines) + 2]
        batch_lines = unbudgeted.splitlines()[len(heading_lines) + 2 :]
        budget = output_bytes(*through_totals) + output_bytes(*batch_lines[:3]) - bytes_below_three_batches
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, *six_single_batch_files, flags=flags)

        output = labels_helpers.parse_plan_output(stdout)
        assert len(heading_lines) == 4  # unreadable files, models, shared family and unconfirmed difference
        assert status == 3
        assert len(output.batches) == expected_listed
        assert f"{listed_text(expected_listed, 5)};" in output.totals_line
        assert len(stdout.encode("utf-8")) <= budget



def arm_read_guard(guard_dir: Path) -> Path:
    guard_dir.mkdir(parents=True, exist_ok=True)
    guard = guard_dir / READ_GUARD_ENTRY_NAME
    guard.write_text("armed\n")
    return guard


class TestReadGuard:
    @pytest.mark.parametrize("armed", [True, False], ids=["armed", "unarmed"])
    @pytest.mark.parametrize("location", ["active-config-dir", "home-claude-dir"])
    @pytest.mark.parametrize("action", ACTIONS)
    def test_an_armed_guard_refuses_every_action_and_names_its_location(
        self, monkeypatch, capsys, tmp_path, isolated_home, make_candidate_file, action, location, armed,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        if location == "home-claude-dir":
            monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "other-config"))
        label_whole_file(path, label_line(2, 0))
        label_whole_file(path, label_line(2, 0), pass_name=labels_helpers.SECOND_PASS_NAME)
        guard_dir = config_dir() if location == "active-config-dir" else isolated_home / ".claude"
        guard = arm_read_guard(guard_dir) if armed else guard_dir / READ_GUARD_ENTRY_NAME

        status, stdout, stderr = run_action(monkeypatch, capsys, action, path)

        if armed:
            assert status == 2
            assert stdout == ""
            assert str(guard) in stderr
        else:
            assert status == 0
            assert stdout.splitlines()[0] == NOTICE

    def test_an_active_config_directory_that_cannot_be_resolved_is_refused(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
        monkeypatch.delenv("HOME", raising=False)

        status, stdout, stderr = run_plan(monkeypatch, capsys, path)

        assert status == 2
        assert stdout == ""
        assert stderr == f"{REFUSAL_PREFIX}cannot resolve the active config directory: check CLAUDE_CONFIG_DIR and HOME\n"


class TestWritesNothing:
    @pytest.mark.parametrize("action", ACTIONS)
    def test_an_action_leaves_the_candidate_folder_the_config_directory_and_home_unchanged(
        self, monkeypatch, capsys, isolated_home, out_dir, make_candidate_file, action,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_whole_file(path, label_line(2, 0, "correction", ("wrong",), "ask 1"))
        label_whole_file(path, label_line(2, 0), pass_name=labels_helpers.SECOND_PASS_NAME)
        watched_roots = [out_dir, config_dir(), isolated_home]
        trees_before = [file_tree(root) for root in watched_roots]

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == 0
        assert stdout.splitlines()[0] == NOTICE
        assert [file_tree(root) for root in watched_roots] == trees_before


class TestRetryAndStop:
    def test_an_incomplete_batch_is_listed_once_for_retry_and_not_after_its_second_return(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        label_batch(path, 2, 3, "No labels.", tag="first")

        first_status, first_stdout, _stderr = run_plan(monkeypatch, capsys, path)
        label_batch(path, 2, 3, "Still no labels.", tag="second", timestamp=_LATER)
        second_status, second_stdout, _stderr = run_plan(monkeypatch, capsys, path)

        first_totals, first_batches = parse_plan(first_stdout)
        assert first_status == 3
        assert [(batch["first_line"], batch["status"]) for batch in first_batches] == [(2, "incomplete")]
        assert f"{listed_text(1, 1)};" in first_totals
        second_totals, second_batches = parse_plan(second_stdout)
        assert second_status == 3
        assert second_batches == []
        assert f"{listed_text(0, 0)};" in second_totals

    @pytest.mark.parametrize("action", ["plan", "report"])
    def test_an_errored_read_result_ends_the_run_with_exit_4_and_lists_no_batch(
        self, monkeypatch, capsys, make_candidate_file, action,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        transcript = label_whole_file(path, label_line(2, 0), read_error="Read denied by policy")

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == 4
        assert stdout.splitlines()[:2] == [
            NOTICE,
            stop_line("read_failed", path, f"Read {path}", transcript, error="Read denied by policy"),
        ]
        if action == "plan":
            assert stdout.splitlines()[2].startswith(f"{batches_text(1, read_failed=1)}; {listed_text(0, 0)};")

    def test_mixed_statuses_across_two_files_exit_4_and_print_one_stop_line_per_file_and_final_status(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        first = make_candidate_file("a.jsonl", prompt_records(MOST_BATCH_LINES + 1))
        second = make_candidate_file("b.jsonl", prompt_records(3 * MOST_BATCH_LINES + 1, text_prefix="other"))
        long_slug = {"project": "p" * 200}  # Each transcript path then runs past 200 characters, whatever `tmp_path` is.
        first_full_batch = (2, _LAST_LINE_OF_A_FULL_BATCH)
        second_batches = [labels_helpers.full_batch(index) for index in range(3)]
        leads_of_second = "\n".join(
            label_line(number, 0, problems=("wrong",), quote=f"other {number - 1}")
            for number in range(second_batches[1][0], second_batches[1][1] + 1)
        )
        first_batch_labels = labels_helpers.labels_for(*first_full_batch)
        first_failed_line = _LAST_LINE_OF_A_FULL_BATCH + 1
        label_batch(first, *first_full_batch, first_batch_labels, **long_slug)
        first_failed = label_batch(
            first,
            first_failed_line,
            first_failed_line,
            label_line(first_failed_line, 0),
            read_error="first file denied",
            **long_slug,
        )
        label_batch(second, *second_batches[0], "No labels.", **long_slug)
        second_barred = label_batch(
            second,
            *second_batches[1],
            leads_of_second,
            calls_before_candidate_read=[_GREP_CALL, ExtraCall("Glob", {"pattern": "*"})],
            **long_slug,
        )
        second_failed = label_batch(
            second, *second_batches[2], label_line(second_batches[2][0], 0), read_error="second file denied", **long_slug,
        )

        expected_stop_lines = [
            stop_line("read_failed", first, f"Read {first}", first_failed, error="first file denied"),
            stop_line("barred_call", second, "Grep needle", second_barred),
            stop_line("read_failed", second, f"Read {second}", second_failed, error="second file denied"),
        ]
        assert len(str(first_failed)) > 200
        for action, flags in (("plan", ()), ("report", ()), ("report", ("--page", "0"))):
            status, stdout, _stderr = run_action(monkeypatch, capsys, action, first, second, flags=flags)

            assert status == 4
            assert stdout.splitlines()[:4] == [NOTICE, *expected_stop_lines]
            if action == "plan":
                batches = batches_text(6, missing=1, complete=1, incomplete=1, read_failed=2, barred_call=1)
                assert stdout.splitlines()[4] == f"{batches}; {listed_text(0, 0)}; {dropped_lines_text()}"
            else:
                assert units_line(MOST_BATCH_LINES, 3 * MOST_BATCH_LINES + 2) in stdout.splitlines()
                assert leads_line(0, 0) in stdout.splitlines()
                # The barred batch's `wrong` labels stay out of the counts.
                assert problems_line() in stdout.splitlines()

    def test_a_file_with_two_read_failed_batches_shows_the_earliest_transcripts_error(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(MOST_BATCH_LINES + 1))
        label_batch(path, 2, _LAST_LINE_OF_A_FULL_BATCH, label_line(2, 0), read_error="later error", timestamp=_LATER)
        earlier_transcript = label_batch(
            path, _LAST_LINE_OF_A_FULL_BATCH + 1, _LAST_LINE_OF_A_FULL_BATCH + 1,
            label_line(_LAST_LINE_OF_A_FULL_BATCH + 1, 0), read_error="earlier error", timestamp=_EARLIER,
        )

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        expected_line = stop_line("read_failed", path, f"Read {path}", earlier_transcript, batches=2, error="earlier error")
        assert stdout.splitlines()[1] == expected_line


class TestStopLinePrintedFields:
    """The transcript path, the call's tool name and its target come from folders and calls the labeler or the harness
    named, so each prints flattened. The path alone is never cut, since a cut path cannot be opened."""

    def test_the_transcript_path_prints_flattened_when_a_folder_name_holds_escape_and_invisible_characters(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        transcript = label_whole_file(
            path,
            label_line(2, 0),
            calls_before_candidate_read=[_GREP_CALL],
            project="proj\x1b[0m\u200b-a",
            session="sess\x1b[0m\u200b-1",
        )

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        flattened_transcript = str(transcript).replace("\x1b", "").replace("\u200b", "")
        assert "proj[0m-a/sess[0m-1/" in flattened_transcript
        assert status == 4
        assert stdout.splitlines()[1] == stop_line("barred_call", path, "Grep needle", flattened_transcript)
        assert "\x1b" not in stdout
        assert "\u200b" not in stdout

    def test_a_tool_name_prints_flattened_and_cut_to_200_characters(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        tool_name = "Fetch\x1b[0m\u200b" + "x" * 300
        transcript = label_whole_file(path, label_line(2, 0), calls_before_candidate_read=[ExtraCall(tool_name, {})])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        expected_call = "Fetch[0m" + "x" * (200 - len("Fetch[0m"))
        assert status == 4
        assert stdout.splitlines()[1] == stop_line("barred_call", path, expected_call, transcript)
        assert "\x1b" not in stdout
        assert "\u200b" not in stdout

    def test_a_call_target_prints_flattened_and_cut_to_200_characters(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        pattern = "find \x1b[0m\u200bthis\nthing " + "x" * 300
        transcript = label_whole_file(
            path, label_line(2, 0), calls_before_candidate_read=[ExtraCall("Grep", {"pattern": pattern})],
        )

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        expected_pattern = "find [0mthis thing " + "x" * (200 - len("find [0mthis thing "))
        assert status == 4
        assert stdout.splitlines()[1] == stop_line("barred_call", path, f"Grep {expected_pattern}", transcript)
        assert "\x1b" not in stdout
        assert "\u200b" not in stdout

    def test_an_errored_results_first_line_prints_flattened_and_cut_to_200_characters(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        error = "denied \x1b[0m\u200bby hook " + "x" * 300 + "\nSECOND-LINE-SENTINEL"
        transcript = label_whole_file(path, label_line(2, 0), read_error=error)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        expected_error = "denied [0mby hook " + "x" * (200 - len("denied [0mby hook "))
        assert status == 4
        assert stdout.splitlines()[1] == stop_line("read_failed", path, f"Read {path}", transcript, error=expected_error)
        assert "\x1b" not in stdout
        assert "\u200b" not in stdout
        assert "SECOND-LINE-SENTINEL" not in stdout


class TestExitWiring:
    @staticmethod
    def _prepare(path: Path, state: str) -> None:
        for pass_name in (None, labels_helpers.SECOND_PASS_NAME):
            if state == "complete":
                label_whole_file(path, label_line(2, 0), label_line(3, 0), pass_name=pass_name)
            elif state == "incomplete":
                label_whole_file(path, label_line(2, 0), pass_name=pass_name)

    @pytest.mark.parametrize(
        ("action", "state", "expected_status"),
        [
            pytest.param(action, state, expected_status, id=f"{state}-{action}")
            for state, expected_status in [("missing", 3), ("incomplete", 3), ("complete", 0)]
            for action in ACTIONS
            # `compare` exits 0 on an unfinished pass.
            if expected_status == 0 or action != "compare"
        ],
    )
    def test_an_action_exits_by_the_batch_statuses_and_still_prints(
        self, monkeypatch, capsys, make_candidate_file, action, state, expected_status,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        self._prepare(path, state)

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert stdout.splitlines()[0] == NOTICE
        assert len(stdout.splitlines()) > 1
        assert status == expected_status

    @pytest.mark.parametrize(("action", "expected_status"), [("plan", 0), ("report", 0), ("sample", 3)])
    def test_a_file_holding_only_its_scope_record_exits_by_what_the_action_finds(
        self, monkeypatch, capsys, make_candidate_file, action, expected_status,
    ):
        path = make_candidate_file("a.jsonl", [])

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == expected_status
        if action == "plan":
            assert f"{listed_text(0, 0)};" in stdout
        if action == "report":
            assert units_line(0, 0) in stdout.splitlines()

    @pytest.mark.parametrize(
        ("final_status", "action"),
        [("barred_call", "plan"), ("barred_call", "report"), ("barred_call", "sample"), ("read_failed", "sample")],
    )
    def test_a_final_status_among_complete_batches_exits_4_and_prints_its_stop_line_after_the_notice(
        self, monkeypatch, capsys, make_candidate_file, final_status, action,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(MOST_BATCH_LINES + 1))
        full_batch_labels = labels_helpers.labels_for(2, _LAST_LINE_OF_A_FULL_BATCH)
        label_batch(path, 2, _LAST_LINE_OF_A_FULL_BATCH, full_batch_labels)
        if final_status == "barred_call":
            stopping = {"calls_before_candidate_read": [_GREP_CALL]}
            expected_call, expected_error = "Grep needle", None
        else:
            stopping = {"read_error": "denied"}
            expected_call, expected_error = f"Read {path}", "denied"
        last_line = _LAST_LINE_OF_A_FULL_BATCH + 1
        transcript = label_batch(path, last_line, last_line, label_line(last_line, 0), **stopping)

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        lines = stdout.splitlines()
        batches_line = f"{batches_text(2, complete=1, **{final_status: 1})};"
        assert status == 4
        assert lines[1] == stop_line(final_status, path, expected_call, transcript, error=expected_error)
        if action == "plan":
            assert lines[2].startswith(f"{batches_line} {listed_text(0, 0)};")
        if action == "report":
            assert any(line.startswith(batches_line) for line in lines)

    def test_acts_with_no_unit_shown_exit_2_instead_of_being_dropped(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))

        status, stdout, stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", "decision"))

        assert status == 2
        assert stdout == ""
        assert stderr.startswith(f"{REFUSAL_PREFIX}--acts names 1 acts for the 0 units shown")
