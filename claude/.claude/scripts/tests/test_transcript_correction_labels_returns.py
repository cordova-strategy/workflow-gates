"""The correction-labels command's cases that read a labeler transcript: the guard, returns, retry and stop, exit
wiring, labels, the quote check, report and sample.

The file checks, batch plan and `plan` listing are in test_transcript_correction_labels.py."""
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from _config_dir import config_dir
from transcript_analysis import correction_labels

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_candidates_helpers import ask_answer_record, ask_record, assistant_text, prompt, question_spec, ts
from ._correction_labels_helpers import (
    LABELER_AGENT_TYPE,
    NOTICE,
    SKILL_PATH,
    ExtraCall,
    content_key,
    dispatch_sentence,
    dropped_lines_text,
    file_lines,
    label_batch,
    label_line,
    label_whole_file,
    labeler_prompt,
    lead_lines,
    listed_text,
    meta_user_record,
    output_bytes,
    parse_plan,
    prompt_records,
    run_action,
    run_plan,
    status_counts,
    write_labeler_transcript,
    write_raw_labeler_files,
)

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file

_EARLIER = "2026-05-20T10:00:00.000Z"
_LATER = "2026-05-20T11:00:00.000Z"
_ACTIONS = ("plan", "report", "sample")
_SEVEN_ACTS = ("correction", "redirect", "delegate", "question", "new_information", "decision", "other")


def label_prompt_file(path: Path, act_of_line: Callable[[int], str] = lambda _line: "decision", **kwargs) -> None:
    """Label every line of a file of prompts, one transcript per batch of 20 lines."""
    last_line = len(file_lines(path))
    for first_line in range(2, last_line + 1, 20):
        batch_last = min(first_line + 19, last_line)
        labels = "\n".join(label_line(number, 0, act_of_line(number)) for number in range(first_line, batch_last + 1))
        label_batch(path, first_line, batch_last, labels, **kwargs)


def units_line(labelled: int, unlabelled: int, *, cannot_judge: int = 0) -> str:
    return f"units: labelled {labelled} (of which cannot_judge {cannot_judge}); unlabelled {unlabelled}"


def leads_line(total: int, quote_not_found: int) -> str:
    return f"leads: {total}; quote not found: {quote_not_found}"


def lead_locations(stdout: str) -> list[str]:
    """Each lead's leading `<file> line <n> unit <i>` field."""
    return [line.split(" | ", 1)[0] for line in lead_lines(stdout)]


def sample_unit_lines(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if line.split(". ", 1)[0].isdigit()]


def shown_line_numbers(stdout: str) -> list[int]:
    """The candidate-file line number of each unit sample shows, in the order it shows them."""
    return [int(line.split(" | ", 1)[0].split(" line ", 1)[1]) for line in sample_unit_lines(stdout)]


def arm_read_guard(guard_dir: Path) -> Path:
    guard_dir.mkdir(parents=True, exist_ok=True)
    guard = guard_dir / "data-file-read-guard.md"
    guard.write_text("armed\n")
    return guard


class TestReadGuard:
    @pytest.mark.parametrize("armed", [True, False], ids=["armed", "unarmed"])
    @pytest.mark.parametrize("location", ["active-config-dir", "home-claude-dir"])
    @pytest.mark.parametrize("action", _ACTIONS)
    def test_an_armed_guard_refuses_every_action_and_names_its_location(
        self, monkeypatch, capsys, tmp_path, isolated_home, make_candidate_file, action, location, armed,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        if location == "home-claude-dir":
            monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "other-config"))
        label_whole_file(path, label_line(2, 0))
        guard_dir = config_dir() if location == "active-config-dir" else isolated_home / ".claude"
        guard = arm_read_guard(guard_dir) if armed else guard_dir / "data-file-read-guard.md"

        status, stdout, stderr = run_action(monkeypatch, capsys, action, path)

        if armed:
            assert status == 2
            assert stdout == ""
            assert str(guard) in stderr
        else:
            assert status == 0
            assert stdout.splitlines()[0] == NOTICE


@pytest.fixture()
def make_single_prompt_file(make_candidate_file) -> Callable[[], Path]:
    """A builder for the file of one prompt, whose one batch `batch_sentence` names."""
    return lambda: make_candidate_file("a.jsonl", prompt_records(1))


@pytest.fixture()
def make_leads_file(make_candidate_file) -> Callable[[int, str], Path]:
    """A builder for a file of `lead_count` prompts, each labelled with `problem` and a quote of its own typed words."""

    def make(lead_count: int, problem: str) -> Path:
        path = make_candidate_file("a.jsonl", prompt_records(lead_count))
        labels = (label_line(number, 0, problems=(problem,), quote=f"ask {number - 1}") for number in range(2, lead_count + 2))
        label_whole_file(path, *labels)
        return path

    return make


_COMPLETE_RETURN = label_line(2, 0)
_NO_LABELS_RETURN = "I could not label this."
_UNRELATED_PROMPT = "Summarise the open issues."
_EXPLORE_META = json.dumps({"agentType": LABELER_AGENT_TYPE})
_ASSISTANT_ONLY_LINE = json.dumps({"type": "assistant", "message": {"content": []}}) + "\n"
_UNRELATED_PROMPT_LINE = json.dumps({"type": "user", "message": {"content": _UNRELATED_PROMPT}}) + "\n"
_GREP_CALL = ExtraCall("Grep", {"pattern": "needle"})


def batch_sentence(path: Path) -> str:
    """The dispatch sentence of the one batch of the file `make_single_prompt_file` builds."""
    return dispatch_sentence(2, 2, path, 1, content_key(path))


def write_return(path: Path, return_message: str | None, **kwargs) -> Path:
    """Write a labeler transcript, with the skill's three-line prompt, answering the one batch of `batch_sentence`."""
    return write_labeler_transcript(labeler_prompt(batch_sentence(path)), return_message, path, **kwargs)


def with_return(return_message: str | None = _COMPLETE_RETURN, **kwargs) -> Callable[[Path], Path]:
    """A row writing `write_return`'s transcript."""
    return lambda path: write_return(path, return_message, **kwargs)


def prompt_row(make_prompt: Callable[[str], str | list], **kwargs) -> Callable[[Path], Path]:
    """A row writing a complete return to the prompt `make_prompt` builds from the batch's dispatch sentence."""
    return lambda path: write_labeler_transcript(make_prompt(batch_sentence(path)), _COMPLETE_RETURN, path, **kwargs)


def prompt_with_sentence_at(sentence: str, position: int) -> str:
    """The three-line prompt with its sentence moved to line `position`, counting from 0. The last line is the default."""
    pointer_line, rule_line, _sentence = labeler_prompt(sentence).split("\n")
    lines = [pointer_line, rule_line]
    lines.insert(position, sentence)
    return "\n".join(lines)


def write_older_newer(path: Path, older_text: str | None, newer_text: str | None) -> None:
    """The newer return has the earlier write, the smaller agent id and another session under another project."""
    write_return(path, newer_text, agent_id="agent-a1", session="sess-1", project="proj-a", timestamp=_LATER)
    write_return(path, older_text, agent_id="agent-z9", session="sess-2", project="proj-b", timestamp=_EARLIER)


def write_stop_first(path: Path, **earlier_kwargs) -> None:
    write_return(path, _COMPLETE_RETURN, agent_id="agent-a1", timestamp=_EARLIER, **earlier_kwargs)
    write_return(path, _COMPLETE_RETURN, agent_id="agent-a2", timestamp=_LATER)


def beside_foreign(meta_text: str, transcript_text: str | None = None) -> Callable[[Path], None]:
    """A row writing the real return and, beside it, foreign labeler files that match no batch."""

    def write(path: Path) -> None:
        write_return(path, _COMPLETE_RETURN)
        write_raw_labeler_files("agent-x", meta_text, transcript_text)

    return write


def write_complete_beside_unrelated_explore(path: Path) -> None:
    write_return(path, _COMPLETE_RETURN)
    calls = [_GREP_CALL, ExtraCall("Glob", {"pattern": "*"}, "no access", True)]
    write_labeler_transcript(_UNRELATED_PROMPT, None, path, text_return="hi", agent_id="x", calls_before_candidate_read=calls)


def write_complete_then_change_content(path: Path) -> None:
    write_return(path, _COMPLETE_RETURN)
    path.write_text(path.read_text().replace("ask 1", "ask 7"))


class TestReturnMatching:
    @pytest.mark.parametrize(
        ("write_returns", "expected_status"),
        [
            pytest.param(with_return(), "complete", id="control"),
            pytest.param(with_return(agent_type="general-purpose"), "missing", id="another-agent-type"),
            pytest.param(write_complete_then_change_content, "missing", id="same-name-new-content"),
            pytest.param(prompt_row(lambda s: labeler_prompt(f"{s} Also run the tests.")), "missing", id="trailing-text"),
            pytest.param(prompt_row(lambda s: labeler_prompt(f"Please do this: {s}")), "missing", id="leading-text"),
            pytest.param(prompt_row(lambda s: prompt_with_sentence_at(s, 0)), "complete", id="sentence-as-the-first-line"),
            pytest.param(prompt_row(lambda s: prompt_with_sentence_at(s, 1)), "complete", id="sentence-as-the-middle-line"),
            pytest.param(prompt_row(lambda s: s), "complete", id="sentence-as-the-whole-prompt"),
            pytest.param(prompt_row(lambda s: f"{labeler_prompt(s)}\n{s}"), "missing", id="sentence-on-two-lines"),
            pytest.param(prompt_row(lambda s: [{"type": "text", "text": labeler_prompt(s)}]), "complete", id="list-prompt"),
            pytest.param(
                prompt_row(labeler_prompt, records_before_prompt=[{"type": "summary", "summary": "earlier"}, meta_user_record()]),
                "complete",
                id="non-user-and-meta-records-before-the-prompt",
            ),
            pytest.param(
                lambda path: write_labeler_transcript(
                    _UNRELATED_PROMPT,
                    _COMPLETE_RETURN,
                    path,
                    calls_before_candidate_read=[ExtraCall("Read", {"file_path": SKILL_PATH}, batch_sentence(path))],
                ),
                "missing",
                id="sentence-only-in-a-later-read-result",
            ),
            pytest.param(lambda p: write_older_newer(p, _NO_LABELS_RETURN, _COMPLETE_RETURN), "complete", id="newer-complete"),
            pytest.param(lambda p: write_older_newer(p, _COMPLETE_RETURN, _NO_LABELS_RETURN), "incomplete", id="newer-wrong"),
            pytest.param(with_return(None), "incomplete", id="prompt-only"),
            pytest.param(with_return(text_return=_NO_LABELS_RETURN), "complete", id="return-call-over-text-block"),
            pytest.param(with_return(_NO_LABELS_RETURN, text_return=_COMPLETE_RETURN), "incomplete", id="call-over-text"),
            pytest.param(with_return(None, text_return=_COMPLETE_RETURN), "complete", id="text-block-return-with-no-return-call"),
            pytest.param(with_return(errored_return_message=_NO_LABELS_RETURN), "complete", id="errored-return-then-second"),
            pytest.param(with_return(calls_in_return_record=[_GREP_CALL]), "barred_call", id="call-in-the-return-calls-record"),
            pytest.param(beside_foreign("{not json"), "complete", id="meta-not-json"),
            pytest.param(beside_foreign('{"description": "x"}'), "complete", id="meta-without-agent-type"),
            pytest.param(beside_foreign('["Explore"]'), "complete", id="meta-top-level-list"),
            pytest.param(beside_foreign(_EXPLORE_META), "complete", id="meta-without-transcript"),
            pytest.param(beside_foreign(_EXPLORE_META, ""), "complete", id="empty-transcript"),
            pytest.param(beside_foreign(_EXPLORE_META, _ASSISTANT_ONLY_LINE), "complete", id="transcript-without-a-user-record"),
            pytest.param(beside_foreign(_EXPLORE_META, "{not json\n"), "complete", id="transcript-with-an-unparsable-first-line"),
            pytest.param(write_complete_beside_unrelated_explore, "complete", id="unrelated-prompt-with-calls-and-an-error"),
            pytest.param(beside_foreign(_EXPLORE_META, _UNRELATED_PROMPT_LINE + "[" * 100_000), "complete", id="deep-nesting"),
            pytest.param(lambda p: write_stop_first(p, read_error="Read denied"), "read_failed", id="earlier-read-error"),
            pytest.param(
                lambda p: write_stop_first(p, calls_before_candidate_read=[_GREP_CALL]), "barred_call", id="earlier-barred-call",
            ),
        ],
    )
    def test_the_batch_status_follows_the_returns_found(
        self, monkeypatch, capsys, make_single_prompt_file, write_returns, expected_status,
    ):
        path = make_single_prompt_file()
        write_returns(path)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        (totals,) = [line for line in stdout.splitlines() if line.startswith("batches:")]
        assert totals.startswith(f"batches: 1 {status_counts(**{expected_status: 1})};")

    def test_a_path_holding_u2028_still_matches_because_the_prompt_splits_on_line_feeds_only(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a\u2028b.jsonl", prompt_records(1))
        write_return(path, _COMPLETE_RETURN)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert f"batches: 1 {status_counts(complete=1)};" in stdout

    def test_a_prompt_holding_the_sentences_of_two_batches_belongs_to_neither(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(21))
        first_sentence = dispatch_sentence(2, 21, path, 20, content_key(path))
        second_sentence = dispatch_sentence(22, 22, path, 1, content_key(path))
        every_label = "\n".join(label_line(number, 0) for number in range(2, 23))
        write_labeler_transcript(f"{labeler_prompt(first_sentence)}\n{second_sentence}", every_label, path)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert parse_plan(stdout)[0].startswith(f"batches: 2 {status_counts(missing=2)};")

    @pytest.mark.parametrize(
        ("bad_line", "expected_error"),
        [(b'{"type": "assistant", "mess', json.JSONDecodeError), (b"\xff\xfe", UnicodeDecodeError)],
        ids=["cut-mid-line", "invalid-utf8"],
    )
    def test_a_line_past_the_prompt_of_a_matched_transcript_that_fails_to_parse_raises_so_the_action_exits_1(
        self, monkeypatch, capsys, make_single_prompt_file, bad_line, expected_error,
    ):
        path = make_single_prompt_file()
        transcript = write_return(path, _COMPLETE_RETURN)
        transcript.write_bytes(transcript.read_bytes() + bad_line + b"\n")

        with pytest.raises(expected_error):
            run_plan(monkeypatch, capsys, path)


class TestToolCalls:
    """A labeler may call only the Read of its rules, the Read of its batch's file and the return call."""

    @pytest.mark.parametrize(
        ("name", "tool_input", "expected_call"),
        [
            pytest.param("Glob", {"pattern": "*.jsonl"}, "Glob *.jsonl", id="glob"),
            pytest.param("Bash", {"command": "ls"}, "Bash", id="bash"),
            pytest.param("Grep", {"pattern": "needle"}, "Grep needle", id="grep-with-only-a-pattern"),
            pytest.param("Read", {"file_path": "{path}.other"}, "Read {path}.other", id="read-of-another-file"),
            pytest.param("Read", {"file_path": "/xcorrection-labels/SKILL.md"}, "Read /xcorrection-labels/SKILL.md", id="alike"),
            pytest.param("Read", {"offset": 2}, "Read", id="read-without-a-file-path"),
        ],
    )
    def test_any_other_call_makes_the_batch_barred_call_and_the_stop_line_names_it(
        self, monkeypatch, capsys, make_single_prompt_file, name, tool_input, expected_call,
    ):
        path = make_single_prompt_file()
        call_input = {key: value.format(path=path) if isinstance(value, str) else value for key, value in tool_input.items()}
        transcript = write_return(path, _COMPLETE_RETURN, calls_before_candidate_read=[ExtraCall(name, call_input)])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        call = expected_call.format(path=path)
        assert stdout.splitlines()[1] == f"barred_call: {path} | batches 1 | call: {call} | transcript: {transcript}"

    @pytest.mark.parametrize(("return_message", "text_return"), [(_COMPLETE_RETURN, None), (None, _COMPLETE_RETURN)])
    def test_a_grep_of_the_batch_file_is_barred_with_either_return_and_its_line_names_the_path_not_the_pattern(
        self, monkeypatch, capsys, make_single_prompt_file, return_message, text_return,
    ):
        path = make_single_prompt_file()
        grep = ExtraCall("Grep", {"pattern": "PATTERN-SENTINEL", "path": str(path)})
        transcript = write_return(path, return_message, text_return=text_return, calls_before_candidate_read=[grep])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        assert stdout.splitlines()[1] == f"barred_call: {path} | batches 1 | call: Grep {path} | transcript: {transcript}"

    def test_a_barred_calls_results_never_reach_any_output_and_an_errored_grep_is_barred_not_read_failed(
        self, monkeypatch, capsys, make_single_prompt_file,
    ):
        path = make_single_prompt_file()
        results = [ExtraCall("Grep", {"pattern": "a"}, "SENTINEL"), ExtraCall("Grep", {"pattern": "b"}, "SENTINEL", True)]
        write_return(path, _COMPLETE_RETURN, calls_before_candidate_read=results)

        for action in _ACTIONS:
            status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

            assert status == 4
            assert "SENTINEL" not in stdout
            assert action != "plan" or f"batches: 1 {status_counts(barred_call=1)};" in stdout

    @pytest.mark.parametrize(
        ("read_error_kwarg", "expected_call"),
        [("read_error", "Read {path}"), ("rules_read_error", f"Read {SKILL_PATH}")],
        ids=["candidate-read", "rules-read"],
    )
    def test_an_errored_read_is_read_failed_and_the_line_names_the_read_and_the_errors_first_line(
        self, monkeypatch, capsys, make_single_prompt_file, read_error_kwarg, expected_call,
    ):
        path = make_single_prompt_file()
        transcript = write_return(path, _COMPLETE_RETURN, **{read_error_kwarg: "Read denied by policy\nsecond line"})

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        call = expected_call.format(path=path)
        assert stdout.splitlines()[1] == (
            f"read_failed: {path} | batches 1 | call: {call} | error: Read denied by policy | transcript: {transcript}"
        )

    @pytest.mark.parametrize("placement", ["calls_before_candidate_read", "calls_after_candidate_read"])
    def test_a_barred_call_beside_an_errored_candidate_read_outranks_it(
        self, monkeypatch, capsys, make_single_prompt_file, placement,
    ):
        path = make_single_prompt_file()
        write_return(path, _COMPLETE_RETURN, read_error="Read denied", **{placement: [_GREP_CALL]})

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        assert stdout.splitlines()[1].startswith(f"barred_call: {path} | batches 1 | call: Grep needle | ")
        assert "read_failed:" not in stdout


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
            f"read_failed: {path} | batches 1 | call: Read {path} | error: Read denied by policy | transcript: {transcript}",
        ]
        if action == "plan":
            assert stdout.splitlines()[2].startswith(f"batches: 1 {status_counts(read_failed=1)}; {listed_text(0, 0)};")
            assert len(stdout.splitlines()) == 3

    def test_mixed_statuses_across_two_files_exit_4_and_print_one_stop_line_per_file_and_final_status(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        first = make_candidate_file("a.jsonl", prompt_records(21))
        second = make_candidate_file("b.jsonl", prompt_records(61, text_prefix="other"))
        long_slug = {"project": "p" * 200}  # Each transcript path then runs past 200 characters, whatever `tmp_path` is.
        escape_error = "denied \x1b[0m\u200bby hook " + "x" * 300 + "\nSECOND-LINE-SENTINEL"
        escape_pattern = "find \x1b[0m\u200bthis\nthing " + "x" * 300
        leads_of_second = "\n".join(
            label_line(number, 0, problems=("wrong",), quote=f"other {number - 1}") for number in range(22, 42)
        )
        label_batch(first, 2, 21, "\n".join(label_line(number, 0) for number in range(2, 22)), **long_slug)
        first_failed = label_batch(first, 22, 22, label_line(22, 0), read_error=escape_error, **long_slug)
        label_batch(second, 2, 21, "No labels.", **long_slug)
        second_barred = label_batch(
            second,
            22,
            41,
            leads_of_second,
            calls_before_candidate_read=[ExtraCall("Grep", {"pattern": escape_pattern}), ExtraCall("Glob", {"pattern": "*"})],
            **long_slug,
        )
        second_failed = label_batch(second, 42, 61, label_line(42, 0), read_error="second file denied", **long_slug)

        expected_error = "denied [0mby hook " + "x" * (200 - len("denied [0mby hook "))
        expected_pattern = "find [0mthis thing " + "x" * (200 - len("find [0mthis thing "))
        expected_stop_lines = [
            f"read_failed: {first} | batches 1 | call: Read {first} | error: {expected_error} | transcript: {first_failed}",
            f"barred_call: {second} | batches 1 | call: Grep {expected_pattern} | transcript: {second_barred}",
            f"read_failed: {second} | batches 1 | call: Read {second} | error: second file denied | transcript: {second_failed}",
        ]
        assert len(str(first_failed)) > 200
        for action in ("plan", "report"):
            status, stdout, _stderr = run_action(monkeypatch, capsys, action, first, second)

            assert status == 4
            assert stdout.splitlines()[:4] == [NOTICE, *expected_stop_lines]
            assert "SECOND-LINE-SENTINEL" not in stdout
            if action == "plan":
                counts = status_counts(missing=1, complete=1, incomplete=1, read_failed=2, barred_call=1)
                assert stdout.splitlines()[4] == f"batches: 6 {counts}; {listed_text(0, 0)}; {dropped_lines_text()}"
                assert len(stdout.splitlines()) == 5
            else:
                assert units_line(20, 62) in stdout.splitlines()
                assert leads_line(0, 0) in stdout.splitlines()

    def test_a_file_with_two_read_failed_batches_shows_the_earliest_transcripts_error(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(21))
        label_batch(path, 2, 21, label_line(2, 0), read_error="later error", timestamp=_LATER)
        label_batch(path, 22, 22, label_line(22, 0), read_error="earlier error", timestamp=_EARLIER)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert f"read_failed: {path} | batches 2 | call: Read {path} | error: earlier error | transcript: " in stdout


class TestExitWiring:
    @staticmethod
    def _prepare(path: Path, state: str) -> None:
        if state == "complete":
            label_whole_file(path, label_line(2, 0), label_line(3, 0))
        elif state == "incomplete":
            label_whole_file(path, label_line(2, 0))

    @pytest.mark.parametrize(
        ("state", "expected_status"),
        [("missing", 3), ("incomplete", 3), ("complete", 0)],
        ids=["missing", "incomplete", "complete"],
    )
    @pytest.mark.parametrize("action", _ACTIONS)
    def test_every_action_exits_by_the_batch_statuses_and_still_prints(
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
        path = make_candidate_file("a.jsonl", prompt_records(21))
        label_batch(path, 2, 21, "\n".join(label_line(number, 0) for number in range(2, 22)))
        stopping = {"calls_before_candidate_read": [_GREP_CALL]} if final_status == "barred_call" else {"read_error": "denied"}
        label_batch(path, 22, 22, label_line(22, 0), **stopping)

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        lines = stdout.splitlines()
        batches_line = f"batches: 2 {status_counts(complete=1, **{final_status: 1})};"
        assert status == 4
        assert lines[1].startswith(f"{final_status}: {path} | batches 1 | call: ")
        if action == "plan":
            assert len(lines) == 3
            assert lines[2].startswith(f"{batches_line} {listed_text(0, 0)};")
        if action == "report":
            assert any(line.startswith(batches_line) for line in lines)


class TestLabels:
    """Each row replaces the label lines for line 3 of a three-prompt file, whose lines 2 and 4 carry valid labels."""

    @pytest.mark.parametrize(
        ("middle_lines", "wrapper", "expected_labelled", "expected_cannot_judge"),
        [
            pytest.param([label_line(3, 0)], "```json", 3, 0, id="fence-with-language-tag"),
            pytest.param([label_line(3, 0)], "```", 3, 0, id="fence-without-language-tag"),
            pytest.param([label_line(3, 0, raw={"line": True})], None, 2, 0, id="boolean-line"),
            pytest.param([label_line(3, 0, raw={"unit": False})], None, 2, 0, id="boolean-unit"),
            pytest.param([label_line(3, 0, "reprimand")], None, 2, 0, id="unknown-act"),
            pytest.param([label_line(3, 0, "cannot_judge")], None, 3, 1, id="cannot-judge-without-problem"),
            pytest.param([label_line(3, 0, "cannot_judge", ("wrong",), "ask 2")], None, 2, 0, id="cannot-judge-with-problem"),
            pytest.param(
                [label_line(3, 0, problems=("options_did_not_fit",), quote="ask 2")],
                None,
                2,
                0,
                id="options-did-not-fit-on-prompt",
            ),
            pytest.param([label_line(3, 0, problems=("wrong",))], None, 2, 0, id="problem-without-quote"),
            pytest.param([label_line(3, 0, problems=("wrong",), quote="  \n ")], None, 2, 0, id="problem-with-blank-quote"),
            pytest.param([label_line(3, 0, problems=("wrong",), quote="a" * 301)], None, 2, 0, id="quote-of-301-characters"),
            pytest.param([label_line(3, 0, problems=("wrong",), quote="a" * 300)], None, 3, 0, id="quote-of-300-characters"),
            pytest.param([label_line(3, 0, problems=("wrong", "wrong"), quote="ask 2")], None, 2, 0, id="repeated-problem"),
            pytest.param([label_line(3, 0, problems=("invented",), quote="ask 2")], None, 2, 0, id="unknown-problem"),
            pytest.param([label_line(3, 0, quote=None)], None, 3, 0, id="null-quote-without-problem"),
            pytest.param([label_line(3, 0, quote="")], None, 3, 0, id="empty-quote-without-problem"),
            pytest.param([label_line(3, 0, quote="ask 2")], None, 2, 0, id="quote-without-problem"),
            pytest.param(["Line 3 is a decision."], None, 2, 0, id="prose-line"),
            pytest.param(["[3, 0, \"decision\"]"], None, 2, 0, id="array-line"),
            pytest.param([label_line(3, 0), label_line(3, 0, "redirect")], None, 2, 0, id="two-lines-naming-one-unit"),
            pytest.param([label_line(3, 0, raw={"note": "extra key"})], None, 3, 0, id="unknown-key-is-ignored"),
        ],
    )
    def test_a_bad_label_line_costs_only_its_own_unit(
        self, monkeypatch, capsys, make_candidate_file, middle_lines, wrapper, expected_labelled, expected_cannot_judge,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        lines = [label_line(2, 0), *middle_lines, label_line(4, 0)]
        return_text = "\n\n".join(lines) if wrapper is None else f"{wrapper}\n" + "\n".join(lines) + "\n```"
        label_whole_file(path, return_text)

        status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        expected_status = 0 if expected_labelled == 3 else 3
        assert status == expected_status
        unlabelled = 3 - expected_labelled
        assert units_line(expected_labelled, unlabelled, cannot_judge=expected_cannot_judge) in stdout.splitlines()

    def test_a_label_for_a_unit_in_another_batch_labels_nothing(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(21))
        every_unit = "\n".join(label_line(number, 0) for number in range(2, 23))
        label_batch(path, 2, 21, every_unit)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert units_line(20, 1) in stdout.splitlines()

    def test_a_unit_index_past_the_entries_of_its_question_line_labels_nothing(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        records = [
            prompt("first", 1, uuid="u1"),
            ask_record([question_spec("Which?")], minute=2),
            ask_answer_record(answers={"Which?": "Yes"}, timestamp=ts(3)),
        ]
        path = make_candidate_file("a.jsonl", records)
        label_whole_file(path, label_line(2, 0), label_line(3, 1))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert units_line(1, 1) in stdout.splitlines()


class TestQuoteCheck:
    # The selected second entry keeps the file from being held: the extractor holds a file whose every answer is typed.
    _ASKED_TYPED = [
        ask_record([question_spec("Which?", ("A", "B")), question_spec("Other?", ("A", "B"))], minute=1),
        ask_answer_record(answers={"Which?": "use   the\ncache instead", "Other?": "A"}, timestamp=ts(2)),
    ]
    _TWO_QUESTIONS = [
        ask_record([question_spec("Pick?", ("Alpha", "Beta")), question_spec("Typed?", ("Gamma", "Delta"))], minute=1),
        ask_answer_record(answers={"Pick?": "Alpha", "Typed?": "Alpha"}, timestamp=ts(2)),
    ]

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
                _ASKED_TYPED,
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

    def test_the_counts_name_batches_by_status_and_the_lines_dropped_from_batches(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        records = [prompt("kept", 1, uuid="u1"), prompt("x" * 24_100, 2, uuid="u2"), prompt("also kept", 3, uuid="u3")]
        first = make_candidate_file("a.jsonl", records)
        second = make_candidate_file("b.jsonl", records)
        label_batch(first, 2, 2, label_line(2, 0))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", first, second)

        batches_line = f"batches: 2 {status_counts(missing=1, complete=1)}; {dropped_lines_text(overlong=1, duplicate=3)}"
        assert batches_line in stdout.splitlines()

    def test_a_lead_page_holds_ten_leads_in_file_order_and_the_last_page_the_rest(
        self, monkeypatch, capsys, make_leads_file,
    ):
        twelve_leads = make_leads_file(12, "wrong")
        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads)
        _status, second_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", "2"))

        assert leads_line(12, 0) in first_page.splitlines()
        assert "leads 1-10 of 12" in first_page.splitlines()
        assert lead_lines(first_page)[0] == f'{twelve_leads} line 2 unit 0 | problems: wrong | quote: "ask 1" | reply: "ask 1"'
        assert lead_locations(first_page) == [f"{twelve_leads} line {n} unit 0" for n in range(2, 12)]
        assert "leads 11-12 of 12" in second_page.splitlines()
        assert lead_locations(second_page) == [f"{twelve_leads} line {n} unit 0" for n in (12, 13)]

    def test_a_question_lead_adds_its_question_text(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", TestQuoteCheck._ASKED_TYPED)
        label_whole_file(path, label_line(2, 0, problems=("options_did_not_fit",), quote="the cache"))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert lead_lines(stdout) == [
            f'{path} line 2 unit 0 | problems: options_did_not_fit | quote: "the cache"'
            ' | reply: "use the cache instead" | question: "Which?"'
        ]

    @pytest.mark.parametrize("page", ["3", "0", "-1"])
    def test_a_page_past_the_last_or_below_the_first_exits_2(self, monkeypatch, capsys, make_leads_file, page):
        twelve_leads = make_leads_file(12, "wrong")

        status, stdout, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", page))

        assert status == 2
        assert stdout == ""

    def test_a_report_without_leads_has_one_empty_page(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_whole_file(path, label_line(2, 0))

        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", path)
        status, _stdout, _stderr = run_action(monkeypatch, capsys, "report", path, flags=("--page", "2"))

        assert "leads 0 of 0" in first_page.splitlines()
        assert status == 2

    @pytest.mark.parametrize("action", _ACTIONS)
    def test_every_actions_first_line_is_the_notice(self, monkeypatch, capsys, make_candidate_file, action):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        label_whole_file(path, label_line(2, 0))

        _status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert stdout.splitlines()[0] == NOTICE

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
        if action == "report":
            assert len(stdout.splitlines()) == 8
            assert lead_lines(stdout)[0].endswith('quote: "fix[0m" | reply: "fix[0m the login"')
            assert lead_lines(stdout)[1].endswith('reply: "free[0m text" | question: "Which[0m one?"')
        else:
            assert len(stdout.splitlines()) == 4


class TestOutputBudget:
    def test_a_report_page_stops_at_the_budget_and_the_next_page_starts_at_the_next_lead(
        self, monkeypatch, capsys, make_leads_file,
    ):
        twelve_leads = make_leads_file(12, "wrong")
        _status, unbudgeted, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads)
        _status, unbudgeted_rest, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", "2"))
        leads = [*lead_lines(unbudgeted), *lead_lines(unbudgeted_rest)]
        fixed_bytes = output_bytes(*(line for line in unbudgeted.splitlines() if line not in leads))
        # One spare byte covers the wider header the page cut allows for.
        budget = fixed_bytes + 1 + output_bytes(leads[0], leads[1])
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        pages = []
        while (result := run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", str(len(pages) + 1))))[0] != 2:
            pages.append(result[1])

        assert "leads 1-2 of 12" in pages[0].splitlines()
        assert "leads 3-4 of 12" in pages[1].splitlines()
        assert all(len(page.encode("utf-8")) <= budget for page in pages)
        assert [lead for page in pages for lead in lead_lines(page)] == leads
        assert len(pages) >= 6

    def test_a_report_page_prints_its_first_lead_even_when_that_lead_alone_passes_the_budget(
        self, monkeypatch, capsys, make_leads_file,
    ):
        twelve_leads = make_leads_file(12, "wrong")
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", 1)
        _status, first_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads)
        _status, second_page, _stderr = run_action(monkeypatch, capsys, "report", twelve_leads, flags=("--page", "2"))

        assert "leads 1-1 of 12" in first_page.splitlines()
        assert lead_locations(first_page) == [f"{twelve_leads} line 2 unit 0"]
        assert "leads 2-2 of 12" in second_page.splitlines()
        assert lead_locations(second_page) == [f"{twelve_leads} line 3 unit 0"]

    def test_sample_shows_fewer_units_under_a_small_budget_and_acts_scores_only_those_shown(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(21))
        label_prompt_file(path, act_of_line=lambda number: _SEVEN_ACTS[number % len(_SEVEN_ACTS)])
        _status, unbudgeted, _stderr = run_action(monkeypatch, capsys, "sample", path)
        unit_lines = sample_unit_lines(unbudgeted)
        fixed_bytes = output_bytes(*(line for line in unbudgeted.splitlines() if line not in unit_lines))
        budget = fixed_bytes + output_bytes(*unit_lines[:5])
        assert budget < correction_labels._OUTPUT_BUDGET_BYTES
        monkeypatch.setattr(correction_labels, "_OUTPUT_BUDGET_BYTES", budget)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)
        shown = shown_line_numbers(stdout)
        acts = ",".join(_SEVEN_ACTS[number % len(_SEVEN_ACTS)] for number in shown)
        status, scored, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", acts))

        assert 1 <= len(shown) < 20
        assert shown == shown_line_numbers(unbudgeted)[: len(shown)]
        assert len(stdout.encode("utf-8")) <= budget
        assert status == 0
        assert f"act agreement: {len(shown)} of {len(shown)}" in scored.splitlines()


class TestSample:
    @staticmethod
    def _label(path: Path, act_of_line: Callable[[int], str] = lambda _number: "decision", **kwargs) -> None:
        label_prompt_file(path, act_of_line=act_of_line, **kwargs)

    def test_only_judged_units_appear_among_cannot_judge_unlabelled_over_long_and_duplicate_lines(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        records = [
            prompt("judged one", 1, uuid="u1"),
            prompt("cannot judge", 2, uuid="u2"),
            prompt("unlabelled", 3, uuid="u3"),
            prompt("x" * 24_100, 4, uuid="u4"),
            prompt("judged two", 5, uuid="u5"),
        ]
        first = make_candidate_file("a.jsonl", records)
        second = make_candidate_file("b.jsonl", records)
        label_batch(first, 2, 4, "\n".join([label_line(2, 0), label_line(3, 0, "cannot_judge")]), units=3)
        label_batch(first, 6, 6, label_line(6, 0))

        status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", first, second)

        assert status == 3
        assert "sample: showing 2 of 2 drawn units from 2 judged units" in stdout.splitlines()
        assert sorted(shown_line_numbers(stdout)) == [2, 6]

    @pytest.mark.parametrize(("pool", "expected_shown"), [(21, 20), (3, 3)])
    def test_a_pool_shows_at_most_20_units(self, monkeypatch, capsys, make_candidate_file, pool, expected_shown):
        path = make_candidate_file("a.jsonl", prompt_records(pool))
        self._label(path)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        assert len(sample_unit_lines(stdout)) == expected_shown
        assert [line.split(". ", 1)[0] for line in sample_unit_lines(stdout)] == [str(n) for n in range(1, expected_shown + 1)]
        assert f"sample: showing {expected_shown} of {expected_shown} drawn units from {pool} judged units" in stdout.splitlines()

    def test_the_draw_ignores_act_values_and_argument_order(self, monkeypatch, capsys, make_candidate_file):
        first = make_candidate_file("a.jsonl", prompt_records(15))
        second = make_candidate_file("b.jsonl", prompt_records(15, text_prefix="other"))
        self._label(first, act_of_line=lambda _number: "decision", tag="decided")
        self._label(second, act_of_line=lambda _number: "decision", tag="decided")
        _status, before, _stderr = run_action(monkeypatch, capsys, "sample", first, second)
        for each in (first, second):
            self._label(each, act_of_line=lambda number: _SEVEN_ACTS[number % 3], tag="relabelled", timestamp=_LATER)

        _status, after, _stderr = run_action(monkeypatch, capsys, "sample", second, first)

        assert len(sample_unit_lines(before)) == 20
        assert after == before

    def test_the_output_never_holds_an_act_value(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        self._label(path, act_of_line=lambda _number: "new_information")

        _status, units, _stderr = run_action(monkeypatch, capsys, "sample", path)
        _status, scored, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", "other,other,other"))

        assert "new_information" not in units
        assert "new_information" not in scored

    def test_acts_in_the_numbered_order_score_full_agreement_and_the_reverse_scores_less(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(4))
        act_by_line = {2: "correction", 3: "redirect", 4: "delegate", 5: "question"}
        self._label(path, act_of_line=act_by_line.__getitem__)
        _status, units, _stderr = run_action(monkeypatch, capsys, "sample", path)
        acts_in_order = [act_by_line[number] for number in shown_line_numbers(units)]

        _status, in_order, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", ",".join(acts_in_order)))
        _status, reversed_order, _stderr = run_action(
            monkeypatch, capsys, "sample", path, flags=("--acts", ",".join(reversed(acts_in_order))),
        )

        assert "act agreement: 4 of 4" in in_order.splitlines()
        assert "act agreement: 0 of 4" in reversed_order.splitlines()

    @pytest.mark.parametrize(
        "acts",
        ["decision,decision", "decision,decision,decision,decision", "decision,decision,bogus", "decision,decision,cannot_judge"],
        ids=["too-few", "too-many", "unknown-act", "cannot-judge"],
    )
    def test_a_wrong_length_or_unknown_acts_list_exits_2(self, monkeypatch, capsys, make_candidate_file, acts):
        path = make_candidate_file("a.jsonl", prompt_records(3))
        self._label(path)

        status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path, flags=("--acts", acts))

        assert status == 2
        assert stdout == ""

    def test_an_empty_pool_exits_3(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(2))
        self._label(path, act_of_line=lambda _number: "cannot_judge")

        status, stdout, _stderr = run_action(monkeypatch, capsys, "sample", path)

        assert status == 3
        assert "sample: showing 0 of 0 drawn units from 0 judged units" in stdout.splitlines()
