"""The correction-labels command's two labeling passes, the stops across them and the model check, all driven through
the command line.

Which return answers a batch of one pass is in test_transcript_correction_labels_returns.py. How a stop line's fields
print, the stop lines of first-pass batches and the output budget are in test_transcript_correction_labels.py."""
import json
from pathlib import Path

import pytest

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_labels_helpers import (
    MODELS_PREFIX,
    MOST_BATCH_LINES,
    NO_MODEL,
    READ_ERROR,
    SECOND_PASS_FLAGS,
    SECOND_PASS_NAME,
    SECOND_PASS_STOPS_PREFIX,
    SHARED_FAMILY_WARNING_PREFIX,
    UNCONFIRMED_WARNING_PREFIX,
    WARNING_PREFIX,
    batches_text,
    content_key,
    dropped_lines_text,
    full_batch,
    label_batch,
    label_batch_in_full,
    label_line,
    labels_for,
    later_timestamp,
    listed_text,
    parse_plan_output,
    prompt_records,
    run_action,
    run_plan,
    stop_line,
    unreadable_files_text,
    write_raw_labeler_files,
)

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file

_PLAN_FORMS = [pytest.param((), id="plan"), pytest.param(SECOND_PASS_FLAGS, id="plan-pass-second")]
_PASS_NAMES = [pytest.param(None, id="first"), pytest.param(SECOND_PASS_NAME, id="second")]
_STOP_STATUSES = ["barred_call", "read_failed"]
_NO_LABELS_RETURN = "I could not label this."
_SONNET = "claude-sonnet-4-6"
_OPUS = "claude-opus-4-1"
_HAIKU = "claude-haiku-4-5"


def expected_stop_line(status: str, path: Path, transcript: Path) -> str:
    """The stop line of a one-batch stop that `label_batch_in_full` wrote with `status`."""
    if status == "barred_call":
        return stop_line(status, path, "Grep needle", transcript)
    return stop_line(status, path, f"Read {path}", transcript, error=READ_ERROR)


def assert_stopped(monkeypatch, capsys, status: str, path: Path) -> None:
    """`plan` exits 4 and lists nothing, or raises for an unparsed transcript."""
    if status == "unparsed":
        with pytest.raises(json.JSONDecodeError):
            run_plan(monkeypatch, capsys, path)
        return
    exit_status, stdout, _stderr = run_plan(monkeypatch, capsys, path)
    assert exit_status == 4
    assert parse_plan_output(stdout).batches == []


def batch_statuses(monkeypatch, capsys, path: Path, flags: tuple[str, ...]) -> tuple[int, str]:
    exit_status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=flags)
    return exit_status, parse_plan_output(stdout).totals_line


@pytest.fixture()
def single_prompt_file(make_candidate_file) -> Path:
    return make_candidate_file("a.jsonl", prompt_records(1))


class TestPasses:
    @pytest.mark.parametrize(
        ("labelled_pass", "answered_flags", "unanswered_flags"),
        [(None, (), SECOND_PASS_FLAGS), (SECOND_PASS_NAME, SECOND_PASS_FLAGS, ())],
        ids=["first", "second"],
    )
    def test_a_return_answers_only_the_batch_of_its_own_pass(
        self, monkeypatch, capsys, single_prompt_file, labelled_pass, answered_flags, unanswered_flags,
    ):
        label_batch(single_prompt_file, 2, 2, label_line(2, 0), pass_name=labelled_pass)

        answered_status, answered_totals = batch_statuses(monkeypatch, capsys, single_prompt_file, answered_flags)
        unanswered_status, unanswered_totals = batch_statuses(monkeypatch, capsys, single_prompt_file, unanswered_flags)

        assert answered_status == 0
        assert answered_totals.startswith(f"{batches_text(1, complete=1)};")
        assert unanswered_status == 3
        assert unanswered_totals.startswith(f"{batches_text(1, missing=1)};")

    def test_plan_pass_second_lists_a_batch_whose_first_pass_retry_is_spent(
        self, monkeypatch, capsys, single_prompt_file,
    ):
        label_batch(single_prompt_file, 2, 2, _NO_LABELS_RETURN, tag="first")
        label_batch(single_prompt_file, 2, 2, _NO_LABELS_RETURN, tag="retry", timestamp=later_timestamp())

        first_status, first_stdout, _stderr = run_plan(monkeypatch, capsys, single_prompt_file)
        second_status, second_stdout, _stderr = run_plan(monkeypatch, capsys, single_prompt_file, flags=SECOND_PASS_FLAGS)

        assert first_status == 3
        assert parse_plan_output(first_stdout).batches == []
        assert second_status == 3
        assert [batch["status"] for batch in parse_plan_output(second_stdout).batches] == ["missing"]

    @pytest.mark.parametrize(
        ("spent_pass", "other_pass", "spent_flags", "other_flags"),
        [(None, SECOND_PASS_NAME, (), SECOND_PASS_FLAGS), (SECOND_PASS_NAME, None, SECOND_PASS_FLAGS, ())],
        ids=["first-spent", "second-spent"],
    )
    def test_each_plan_form_exits_by_its_own_pass(
        self, monkeypatch, capsys, single_prompt_file, spent_pass, other_pass, spent_flags, other_flags,
    ):
        for tag in ("first", "retry"):
            label_batch(single_prompt_file, 2, 2, _NO_LABELS_RETURN, tag=tag, pass_name=spent_pass)
        label_batch(single_prompt_file, 2, 2, label_line(2, 0), pass_name=other_pass)

        spent_status, spent_totals = batch_statuses(monkeypatch, capsys, single_prompt_file, spent_flags)
        other_status, other_totals = batch_statuses(monkeypatch, capsys, single_prompt_file, other_flags)

        assert spent_status == 3
        assert spent_totals.startswith(f"{batches_text(1, incomplete=1)};")
        assert other_status == 0
        assert other_totals.startswith(f"{batches_text(1, complete=1)};")

    def test_plan_pass_second_lists_every_batch_the_second_pass_has_not_labelled(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(MOST_BATCH_LINES + 1))
        second_line = MOST_BATCH_LINES + 2  # the one line of the second batch
        label_batch(path, 2, second_line - 1, labels_for(2, second_line - 1))
        label_batch(path, second_line, second_line, labels_for(second_line, second_line))

        _status, unlabelled_stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=SECOND_PASS_FLAGS)
        label_batch(path, 2, second_line - 1, labels_for(2, second_line - 1), pass_name=SECOND_PASS_NAME)
        status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=SECOND_PASS_FLAGS)

        assert [batch["first_line"] for batch in parse_plan_output(unlabelled_stdout).batches] == [2, second_line]
        assert status == 3
        assert parse_plan_output(stdout).batches == [{
            "file": str(path),
            "first_line": second_line,
            "last_line": second_line,
            "units": 1,
            "status": "missing",
            "dispatch": (
                f"Label lines {second_line}-{second_line} of {path}. They hold 1 units. Key {content_key(path)}."
                f" Pass {SECOND_PASS_NAME}."
            ),
        }]


class TestStopsAcrossPasses:
    @pytest.mark.parametrize("flags", _PLAN_FORMS)
    @pytest.mark.parametrize("stopped_pass", _PASS_NAMES)
    @pytest.mark.parametrize("status", _STOP_STATUSES)
    def test_a_stop_in_either_pass_exits_4_and_lists_nothing(
        self, monkeypatch, capsys, make_candidate_file, status, stopped_pass, flags,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(MOST_BATCH_LINES + 1))
        label_batch_in_full(path, lines=(2, MOST_BATCH_LINES + 1), pass_name=stopped_pass, status=status)

        exit_status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=flags)

        output = parse_plan_output(stdout)
        assert exit_status == 4
        assert output.batches == []
        assert f"{listed_text(0, 0)};" in output.totals_line

    @pytest.mark.parametrize(
        ("flags", "expected_counts"),
        [((), {"complete": 1}), (SECOND_PASS_FLAGS, {"barred_call": 1})],
        ids=["plan", "plan-pass-second"],
    )
    def test_after_a_second_pass_stop_alone_the_naming_line_follows_the_notice_and_the_totals_count_the_acted_pass(
        self, monkeypatch, capsys, single_prompt_file, flags, expected_counts,
    ):
        path = single_prompt_file
        label_batch(path, 2, 2, label_line(2, 0))
        transcript = label_batch_in_full(path, pass_name=SECOND_PASS_NAME, status="barred_call")

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=flags)

        output = parse_plan_output(stdout)
        assert output.heading_lines[0].startswith(SECOND_PASS_STOPS_PREFIX)
        assert output.heading_lines[1] == expected_stop_line("barred_call", path, transcript)
        assert output.totals_line == (
            f"{batches_text(1, **expected_counts)}; {listed_text(0, 0)}; {dropped_lines_text()}"
        )

    @pytest.mark.parametrize("status", _STOP_STATUSES)
    def test_both_passes_stopped_on_one_file_print_one_stop_line_each_with_the_naming_line_between(
        self, monkeypatch, capsys, single_prompt_file, status,
    ):
        path = single_prompt_file
        first_transcript = label_batch_in_full(path, status=status)
        second_transcript = label_batch_in_full(path, pass_name=SECOND_PASS_NAME, status=status)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        first_line, naming_line, second_line = parse_plan_output(stdout).heading_lines
        assert first_line == expected_stop_line(status, path, first_transcript)
        assert naming_line.startswith(SECOND_PASS_STOPS_PREFIX)
        assert second_line == expected_stop_line(status, path, second_transcript)

    def test_every_line_before_the_totals_prints_in_order(self, monkeypatch, capsys, make_candidate_file):
        """The first batch is stopped in both passes, the second shares a family and the third has an unknown one."""
        path = make_candidate_file("a.jsonl", prompt_records(2 * MOST_BATCH_LINES + 1))
        second_batch = (MOST_BATCH_LINES + 2, 2 * MOST_BATCH_LINES + 1)
        third_line = 2 * MOST_BATCH_LINES + 2
        first_transcript = label_batch_in_full(path, lines=(2, MOST_BATCH_LINES + 1), status="barred_call")
        second_transcript = label_batch_in_full(
            path, lines=(2, MOST_BATCH_LINES + 1), pass_name=SECOND_PASS_NAME, status="barred_call",
        )
        label_batch_in_full(path, lines=second_batch)
        label_batch_in_full(path, lines=second_batch, pass_name=SECOND_PASS_NAME)
        label_batch_in_full(path, lines=(third_line, third_line), model=NO_MODEL)
        write_raw_labeler_files("agent-x", "{not json")

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=SECOND_PASS_FLAGS)

        lines = parse_plan_output(stdout).heading_lines
        assert status == 4
        assert len(lines) == 7
        assert lines[0] == expected_stop_line("barred_call", path, first_transcript)
        assert lines[1].startswith(SECOND_PASS_STOPS_PREFIX)
        assert lines[2] == expected_stop_line("barred_call", path, second_transcript)
        assert lines[3] == unreadable_files_text(1)
        assert lines[4] == f"{MODELS_PREFIX}first pass sonnet 1, unknown 1; second pass sonnet 1"
        assert lines[5].startswith(f"{SHARED_FAMILY_WARNING_PREFIX}1.")
        assert lines[6].startswith(UNCONFIRMED_WARNING_PREFIX)

    @pytest.mark.parametrize("flags", _PLAN_FORMS)
    def test_a_first_pass_stop_alone_prints_no_naming_line(self, monkeypatch, capsys, single_prompt_file, flags):
        label_batch_in_full(single_prompt_file, status="barred_call")

        status, stdout, _stderr = run_plan(monkeypatch, capsys, single_prompt_file, flags=flags)

        assert status == 4
        assert SECOND_PASS_STOPS_PREFIX not in stdout

    @pytest.mark.parametrize("flags", _PLAN_FORMS)
    @pytest.mark.parametrize("damaged_pass", _PASS_NAMES)
    def test_an_unparsed_transcript_of_either_pass_raises(
        self, monkeypatch, capsys, single_prompt_file, damaged_pass, flags,
    ):
        label_batch_in_full(single_prompt_file, pass_name=damaged_pass, status="unparsed")

        with pytest.raises(json.JSONDecodeError):
            run_plan(monkeypatch, capsys, single_prompt_file, flags=flags)


class TestStopsEnd:
    @pytest.mark.parametrize(
        ("status", "stopped_pass"),
        [
            pytest.param("barred_call", None, id="first-pass-barred-call"),
            pytest.param("read_failed", SECOND_PASS_NAME, id="second-pass-read-failed"),
            pytest.param("unparsed", None, id="unparsed-first-pass-transcript"),
            pytest.param("unparsed", SECOND_PASS_NAME, id="unparsed-second-pass-transcript"),
        ],
    )
    def test_renaming_the_stopped_file_lists_every_batch_of_both_passes_again(
        self, monkeypatch, capsys, single_prompt_file, status, stopped_pass,
    ):
        label_batch_in_full(single_prompt_file, pass_name=stopped_pass, status=status)
        assert_stopped(monkeypatch, capsys, status, single_prompt_file)

        renamed = single_prompt_file.rename(single_prompt_file.with_name("renamed.jsonl"))

        for flags in ((), SECOND_PASS_FLAGS):
            exit_status, stdout, _stderr = run_plan(monkeypatch, capsys, renamed, flags=flags)
            assert exit_status == 3
            assert [batch["status"] for batch in parse_plan_output(stdout).batches] == ["missing"]


class TestReportAndSampleReadTheFirstPassAlone:
    @pytest.mark.parametrize("action", ["report", "sample"])
    @pytest.mark.parametrize(
        "status", ["barred_call", "unparsed"], ids=["second-pass-stop", "unparsed-second-pass-transcript"],
    )
    def test_a_second_pass_stop_or_unparsed_transcript_leaves_the_output_unchanged(
        self, monkeypatch, capsys, single_prompt_file, action, status,
    ):
        path = single_prompt_file
        label_batch(path, 2, 2, label_line(2, 0))
        before = run_action(monkeypatch, capsys, action, path)

        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, status=status)

        assert run_action(monkeypatch, capsys, action, path) == before
        assert before[0] == 0
        assert_stopped(monkeypatch, capsys, status, path)


class TestPassFlag:
    @pytest.mark.parametrize("value", ["third", "", "Second", "second\n"], ids=repr)
    def test_any_other_value_exits_2_before_a_file_is_read(self, monkeypatch, capsys, tmp_path, value):
        missing = tmp_path / "missing-candidates.jsonl"

        status, stdout, stderr = run_plan(monkeypatch, capsys, missing, flags=("--pass", value))

        assert status == 2
        assert stdout == ""
        assert "--pass" in stderr
        assert missing.name not in stderr

    @pytest.mark.parametrize("action", ["report", "sample"])
    def test_report_and_sample_do_not_take_the_flag(self, monkeypatch, capsys, single_prompt_file, action):
        status, stdout, stderr = run_action(monkeypatch, capsys, action, single_prompt_file, flags=SECOND_PASS_FLAGS)

        assert status == 2
        assert stdout == ""
        assert "unrecognized arguments: --pass" in stderr


def label_pass(path: Path, pass_name: str | None, models: list[str]) -> None:
    """One complete return per model, for the file's first batches in order."""
    for index, model in enumerate(models):
        label_batch_in_full(path, lines=full_batch(index), pass_name=pass_name, model=model)


def model_check(monkeypatch, capsys, path: Path) -> tuple[int, str, list[str]]:
    """`plan --pass second`'s exit status, `models:` line and `WARNING` lines."""
    status, stdout, _stderr = run_plan(monkeypatch, capsys, path, flags=SECOND_PASS_FLAGS)
    heading_lines = parse_plan_output(stdout).heading_lines
    (models_line,) = [line for line in heading_lines if line.startswith(MODELS_PREFIX)]
    return status, models_line, [line for line in heading_lines if line.startswith(WARNING_PREFIX)]


def assert_warnings(warnings: list[str], expected_starts: list[str]) -> None:
    assert len(warnings) == len(expected_starts), warnings
    for warning, expected_start in zip(warnings, expected_starts, strict=True):
        assert warning.startswith(expected_start)


def shared_warning_start(batch_count: int) -> str:
    return f"{SHARED_FAMILY_WARNING_PREFIX}{batch_count}."


class TestModelCheck:
    @pytest.mark.parametrize(
        ("batch_count", "first_models", "second_models", "models_text", "shared", "expected_status"),
        [
            pytest.param(
                3, [_SONNET, _SONNET, _OPUS], [_HAIKU],
                "first pass opus 1, sonnet 2; second pass haiku 1", 0, 3,
                id="more-labelled-batches-in-one-pass",
            ),
            pytest.param(
                2, [_SONNET, _SONNET], [_SONNET, _SONNET],
                "first pass sonnet 2; second pass sonnet 2", 2, 0,
                id="one-family-in-both",
            ),
            pytest.param(
                3, [_SONNET, _SONNET, _SONNET], [_SONNET, _OPUS, _OPUS],
                "first pass sonnet 3; second pass opus 2, sonnet 1", 1, 0,
                id="one-batch-shared",
            ),
            pytest.param(
                2, [_SONNET, _OPUS], [_OPUS, _SONNET],
                "first pass opus 1, sonnet 1; second pass opus 1, sonnet 1", 0, 0,
                id="two-families-swapped",
            ),
            pytest.param(
                1, ["some-vendor-model"], ["another-vendor-model"],
                "first pass other 1; second pass other 1", 1, 0,
                id="unrecognized-in-both",
            ),
            pytest.param(1, [_SONNET], [], "first pass sonnet 1; second pass none", 0, 3, id="no-second-pass-return"),
            pytest.param(1, [], [_SONNET], "first pass none; second pass sonnet 1", 0, 0, id="no-first-pass-return"),
        ],
    )
    def test_the_models_line_counts_batches_and_warns_on_a_shared_family(
        self, monkeypatch, capsys, make_candidate_file,
        batch_count, first_models, second_models, models_text, shared, expected_status,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(batch_count * MOST_BATCH_LINES))
        label_pass(path, None, first_models)
        label_pass(path, SECOND_PASS_NAME, second_models)

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == expected_status
        assert models_line == f"{MODELS_PREFIX}{models_text}"
        assert_warnings(warnings, [shared_warning_start(shared)] if shared else [])

    @pytest.mark.parametrize(
        ("first_return", "second_return", "expected_status"),
        [
            pytest.param(label_line(2, 0), labels_for(2, 3), 0, id="first-pass-incomplete"),
            pytest.param(labels_for(2, 3), label_line(2, 0), 3, id="second-pass-incomplete"),
        ],
    )
    def test_an_incomplete_batch_is_counted_and_can_share_a_family(
        self, monkeypatch, capsys, make_candidate_file, first_return, second_return, expected_status,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        label_batch(path, 2, 3, first_return, model=_SONNET)
        label_batch(path, 2, 3, second_return, pass_name=SECOND_PASS_NAME, model=_SONNET)

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == expected_status
        assert models_line == f"{MODELS_PREFIX}first pass sonnet 1; second pass sonnet 1"
        assert_warnings(warnings, [shared_warning_start(1)])

    def test_a_return_naming_two_families_counts_under_both(self, monkeypatch, capsys, single_prompt_file):
        path = single_prompt_file
        label_batch_in_full(path, model=_HAIKU)
        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, model=_OPUS, return_model=_SONNET)

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == 0
        assert models_line == f"{MODELS_PREFIX}first pass haiku 1; second pass opus 1, sonnet 1"
        assert warnings == []

    def test_only_the_latest_of_two_returns_under_one_sentence_counts(self, monkeypatch, capsys, single_prompt_file):
        path = single_prompt_file
        label_batch_in_full(path, model=_HAIKU)
        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, model=_OPUS, agent_id="agent-early")
        label_batch_in_full(
            path, pass_name=SECOND_PASS_NAME, model=_SONNET, agent_id="agent-late", timestamp=later_timestamp(),
        )

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == 0
        assert models_line == f"{MODELS_PREFIX}first pass haiku 1; second pass sonnet 1"
        assert warnings == []

    @pytest.mark.parametrize(
        ("first_model", "second_model", "models_text"),
        [
            pytest.param(NO_MODEL, _SONNET, "first pass unknown 1; second pass sonnet 1", id="first-pass"),
            pytest.param(_SONNET, NO_MODEL, "first pass sonnet 1; second pass unknown 1", id="second-pass"),
            pytest.param(NO_MODEL, NO_MODEL, "first pass unknown 1; second pass unknown 1", id="both"),
        ],
    )
    def test_an_unknown_family_is_never_shared_and_leaves_the_difference_unconfirmed(
        self, monkeypatch, capsys, single_prompt_file, first_model, second_model, models_text,
    ):
        path = single_prompt_file
        label_batch_in_full(path, model=first_model)
        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, model=second_model)

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == 0
        assert models_line == f"{MODELS_PREFIX}{models_text}"
        assert_warnings(warnings, [UNCONFIRMED_WARNING_PREFIX])

    @pytest.mark.parametrize(
        "model",
        [
            pytest.param(NO_MODEL, id="missing"),
            pytest.param(7, id="number"),
            pytest.param([_SONNET], id="list"),
            pytest.param({"id": _SONNET}, id="object"),
            pytest.param("", id="empty-string"),
            pytest.param("<synthetic>", id="only-synthetic"),
        ],
    )
    def test_a_return_with_no_readable_model_counts_as_unknown(self, monkeypatch, capsys, single_prompt_file, model):
        path = single_prompt_file
        label_batch_in_full(path, model=_SONNET)
        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, model=model)

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == 0
        assert models_line == f"{MODELS_PREFIX}first pass sonnet 1; second pass unknown 1"
        assert_warnings(warnings, [UNCONFIRMED_WARNING_PREFIX])

    def test_a_synthetic_record_among_real_ones_adds_nothing(self, monkeypatch, capsys, single_prompt_file):
        path = single_prompt_file
        label_batch_in_full(path, model=_HAIKU)
        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, model=_SONNET, return_model="<synthetic>")

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == 0
        assert models_line == f"{MODELS_PREFIX}first pass haiku 1; second pass sonnet 1"
        assert warnings == []

    def test_a_stopped_batch_is_in_no_count(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(2 * MOST_BATCH_LINES))
        label_batch_in_full(path, lines=full_batch(0), status="barred_call", model=_SONNET)
        label_batch_in_full(path, lines=full_batch(1), model=_SONNET)
        label_pass(path, SECOND_PASS_NAME, [_OPUS, _OPUS])

        status, models_line, warnings = model_check(monkeypatch, capsys, path)

        assert status == 4
        assert models_line == f"{MODELS_PREFIX}first pass sonnet 1; second pass opus 2"
        assert warnings == []

    @pytest.mark.parametrize("action", ["report", "sample"])
    @pytest.mark.parametrize(
        "write_kwargs",
        [
            pytest.param({"model": NO_MODEL}, id="missing"),
            pytest.param({"model": 7}, id="number"),
            pytest.param({"model": [_SONNET]}, id="list"),
            pytest.param({"model": {"id": _SONNET}}, id="object"),
        ],
    )
    def test_report_and_sample_print_the_same_whatever_the_model_field_holds(
        self, monkeypatch, capsys, single_prompt_file, action, write_kwargs,
    ):
        path = single_prompt_file
        label_batch_in_full(path)
        normal = run_action(monkeypatch, capsys, action, path)

        label_batch_in_full(path, **write_kwargs)

        assert normal[0] == 0
        assert run_action(monkeypatch, capsys, action, path) == normal

    @pytest.mark.parametrize("action", ["report", "sample"])
    def test_report_and_sample_print_the_same_when_an_assistant_message_is_not_an_object(
        self, monkeypatch, capsys, single_prompt_file, action,
    ):
        path = single_prompt_file
        transcript = label_batch_in_full(path)
        normal = run_action(monkeypatch, capsys, action, path)

        record = {"type": "assistant", "message": "no object", "timestamp": later_timestamp()}
        transcript.write_text(transcript.read_text() + json.dumps(record) + "\n")

        assert normal[0] == 0
        assert run_action(monkeypatch, capsys, action, path) == normal

    @pytest.mark.parametrize(
        ("action", "flags"),
        [("plan", SECOND_PASS_FLAGS), ("report", ()), ("sample", ())],
        ids=["plan-pass-second", "report", "sample"],
    )
    def test_an_unrecognized_model_string_reaches_neither_stream(
        self, monkeypatch, capsys, single_prompt_file, action, flags,
    ):
        path = single_prompt_file
        label_batch_in_full(path, model="SENTINEL-MODEL")
        label_batch_in_full(path, pass_name=SECOND_PASS_NAME, model="SENTINEL-MODEL")

        status, stdout, stderr = run_action(monkeypatch, capsys, action, path, flags=flags)

        assert status == 0
        if action == "plan":
            assert f"{MODELS_PREFIX}first pass other 1; second pass other 1" in stdout.splitlines()
        assert "SENTINEL" not in stdout + stderr

    def test_plan_without_the_flag_prints_no_models_line(self, monkeypatch, capsys, single_prompt_file):
        label_batch_in_full(single_prompt_file)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, single_prompt_file)

        assert MODELS_PREFIX not in stdout
