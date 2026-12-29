"""The correction-labels command's cases that read a labeler transcript: which transcript answers which batch, the
tool-call and Read-error stops, unreadable subagent files, the folder listing, and the labels a return gives, end to end.

The validation rules of one label line are in test_transcript_correction_labels_returns_labels.py. The file checks,
batch plan, `plan` listing, read guard, retry, exit wiring and stop lines are in test_transcript_correction_labels.py."""
import json
import os
import stat
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from _config_dir import config_dir

from . import _correction_candidates_helpers as candidates_helpers
from . import _correction_labels_helpers as labels_helpers
from ._correction_candidates_helpers import ask_answer_record, ask_record, prompt, question_spec, ts
from ._correction_labels_helpers import (
    ACTIONS,
    BATCHES_PREFIX,
    DEFAULT_TIMESTAMP,
    LABELER_AGENT_TYPE,
    NESTED_LINE,
    NOTICE,
    REFUSAL_PREFIX,
    SKILL_PATH,
    UNREADABLE_FILES_PREFIX,
    ExtraCall,
    batches_text,
    content_key,
    dispatch_sentence,
    label_line,
    label_whole_file,
    labeler_prompt,
    labels_for,
    later_timestamp,
    meta_user_record,
    parse_plan,
    prompt_records,
    run_action,
    run_plan,
    stop_line,
    units_line,
    unreadable_files_text,
    write_labeler_transcript,
    write_raw_labeler_files,
)
from .conftest import _two_declared_roots

# The fixtures live once in the helper modules. An import would trip F811 on every test parameter that names one.
stubbed_git_check = candidates_helpers.stubbed_git_check
out_dir = candidates_helpers.out_dir
isolated_home = labels_helpers.isolated_home
make_candidate_file = labels_helpers.make_candidate_file
recursion_on_nested_line = labels_helpers.recursion_on_nested_line

_EARLIER = DEFAULT_TIMESTAMP
_LATER = later_timestamp()


@pytest.fixture()
def make_single_prompt_file(make_candidate_file) -> Callable[[], Path]:
    """A builder for the file of one prompt, whose one batch `batch_sentence` names."""
    return lambda: make_candidate_file("a.jsonl", prompt_records(1))


_COMPLETE_RETURN = label_line(2, 0)
_NO_LABELS_RETURN = "I could not label this."
_UNRELATED_PROMPT = "Summarise the open issues."
_EXPLORE_META = json.dumps({"agentType": LABELER_AGENT_TYPE})
_ASSISTANT_ONLY_LINE = json.dumps({"type": "assistant", "message": {"content": []}}) + "\n"
_UNRELATED_PROMPT_LINE = json.dumps({"type": "user", "message": {"content": _UNRELATED_PROMPT}}) + "\n"


_TEXT_BLOCK_WITHOUT_A_STRING_LINE = (
    json.dumps({"type": "user", "message": {"content": [{"type": "text", "text": None}]}}) + "\n"
)
_GREP_CALL = labels_helpers.GREP_CALL


def batch_sentence(path: Path) -> str:
    """The dispatch sentence of the one batch of the file `make_single_prompt_file` builds."""
    return dispatch_sentence(2, 2, path, 1, content_key(path))


def write_return(path: Path, return_message: str | None, **kwargs) -> Path:
    """Write a labeler transcript, prompted by `labeler_prompt`, answering the one batch of `batch_sentence`."""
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


def write_complete_beside_unrelated_explore(path: Path) -> None:
    write_return(path, _COMPLETE_RETURN)
    calls = [_GREP_CALL, ExtraCall("Glob", {"pattern": "*"}, "no access", True)]
    write_labeler_transcript(_UNRELATED_PROMPT, None, path, text_return="hi", agent_id="x", calls_before_candidate_read=calls)


def write_complete_then_change_content(path: Path) -> None:
    write_return(path, _COMPLETE_RETURN)
    path.write_text(path.read_text().replace("ask 1", "ask 7"))


def rewrite_timestamps(transcript: Path, timestamp: str | None) -> None:
    """Sets every record's timestamp to `timestamp`, or removes it when that is None."""
    records = [json.loads(line) for line in transcript.read_text().splitlines()]
    for record in records:
        if timestamp is None:
            record.pop("timestamp", None)
        else:
            record["timestamp"] = timestamp
    transcript.write_text("".join(json.dumps(record) + "\n" for record in records))


def test_the_recursion_fixture_makes_only_the_nested_line_raise_and_parses_any_other_text(recursion_on_nested_line):
    with pytest.raises(RecursionError):
        json.loads(NESTED_LINE)
    assert json.loads("[[]]") == [[]]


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
            pytest.param(write_complete_beside_unrelated_explore, "complete", id="unrelated-prompt-with-calls-and-an-error"),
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

        (totals,) = [line for line in stdout.splitlines() if line.startswith(BATCHES_PREFIX)]
        assert totals.startswith(f"{batches_text(1, **{expected_status: 1})};")

    def test_a_path_holding_u2028_still_matches_because_the_prompt_splits_on_line_feeds_only(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a\u2028b.jsonl", prompt_records(1))
        write_return(path, _COMPLETE_RETURN)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert f"{batches_text(1, complete=1)};" in stdout

    def test_a_prompt_holding_the_sentences_of_two_batches_belongs_to_neither(self, monkeypatch, capsys, make_candidate_file):
        path = make_candidate_file("a.jsonl", prompt_records(labels_helpers.MOST_BATCH_LINES + 1))
        first_last_line = labels_helpers.MOST_BATCH_LINES + 1
        first_sentence = dispatch_sentence(2, first_last_line, path, labels_helpers.MOST_BATCH_LINES, content_key(path))
        second_sentence = dispatch_sentence(first_last_line + 1, first_last_line + 1, path, 1, content_key(path))
        every_label = labels_for(2, first_last_line + 1)
        write_labeler_transcript(f"{labeler_prompt(first_sentence)}\n{second_sentence}", every_label, path)

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert parse_plan(stdout)[0].startswith(f"{batches_text(2, missing=2)};")

    @pytest.mark.parametrize("timestamp", [None, "not-a-timestamp"], ids=["absent", "unparsable"])
    def test_a_return_with_no_usable_timestamp_raises_rather_than_ordering_by_transcript_path(
        self, monkeypatch, capsys, make_single_prompt_file, timestamp,
    ):
        path = make_single_prompt_file()
        rewrite_timestamps(write_return(path, _COMPLETE_RETURN), timestamp)

        with pytest.raises(ValueError, match="usable timestamp"):
            run_plan(monkeypatch, capsys, path)


class TestUnreadableFiles:
    """A subagent file the scan cannot read is counted on a line of its own and never stops the action."""

    @pytest.mark.parametrize(
        ("write_foreign_files", "expected_unreadable"),
        [
            pytest.param(lambda: write_raw_labeler_files("agent-x", "{not json"), 1, id="meta-not-json"),
            pytest.param(lambda: write_raw_labeler_files("agent-x", _EXPLORE_META), 1, id="explore-meta-without-transcript"),
            pytest.param(
                lambda: write_raw_labeler_files("agent-x", _EXPLORE_META, "{not json\n"),
                1,
                id="unparsable-line-before-the-prompt",
            ),
            pytest.param(
                lambda: write_raw_labeler_files("agent-x", _EXPLORE_META, _TEXT_BLOCK_WITHOUT_A_STRING_LINE),
                1,
                id="prompt-with-a-text-block-without-a-string",
            ),
            pytest.param(
                lambda: (write_raw_labeler_files("agent-x", _EXPLORE_META), write_raw_labeler_files("agent-y", "{not json")),
                2,
                id="two-files",
            ),
            pytest.param(lambda: write_raw_labeler_files("agent-x", '{"description": "x"}'), 0, id="meta-without-agent-type"),
            pytest.param(lambda: write_raw_labeler_files("agent-x", '["Explore"]'), 0, id="meta-top-level-list"),
            pytest.param(lambda: write_raw_labeler_files("agent-x", _EXPLORE_META, ""), 0, id="empty-transcript"),
            pytest.param(
                lambda: write_raw_labeler_files("agent-x", _EXPLORE_META, _ASSISTANT_ONLY_LINE),
                0,
                id="transcript-without-a-prompt",
            ),
            pytest.param(
                lambda: write_raw_labeler_files("agent-x", json.dumps({"agentType": "general-purpose"}), "{not json\n"),
                0,
                id="another-agent-type-with-an-unparsable-transcript",
            ),
            pytest.param(
                lambda: write_raw_labeler_files("agent-x", _EXPLORE_META, _UNRELATED_PROMPT_LINE + "{not json\n"),
                0,
                id="unparsable-line-after-an-unrelated-prompt",
            ),
            pytest.param(
                lambda: write_raw_labeler_files("agent-x", _EXPLORE_META, _UNRELATED_PROMPT_LINE + NESTED_LINE),
                0,
                id="deeply-nested-line-after-an-unrelated-prompt-is-never-parsed",
            ),
        ],
    )
    def test_the_count_line_follows_the_notice_and_reads_the_count_of_files_left_unread(
        self, monkeypatch, capsys, make_candidate_file, recursion_on_nested_line, write_foreign_files, expected_unreadable,
    ):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        write_return(path, _COMPLETE_RETURN)
        write_foreign_files()

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        lines = stdout.splitlines()
        assert status == 0
        assert lines[0] == NOTICE
        if expected_unreadable:
            assert lines[1] == unreadable_files_text(expected_unreadable)
        else:
            assert not any(line.startswith(UNREADABLE_FILES_PREFIX) for line in lines)

    @pytest.mark.parametrize("action", ACTIONS)
    def test_every_action_prints_the_count_line_after_the_notice(self, monkeypatch, capsys, make_candidate_file, action):
        path = make_candidate_file("a.jsonl", prompt_records(1))
        write_return(path, _COMPLETE_RETURN)
        label_whole_file(path, _COMPLETE_RETURN, pass_name=labels_helpers.SECOND_PASS_NAME)
        write_raw_labeler_files("agent-x", "{not json")

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == 0
        assert stdout.splitlines()[:2] == [NOTICE, unreadable_files_text(1)]

    def test_a_transcript_that_cannot_be_opened_is_counted(self, monkeypatch, capsys, make_single_prompt_file):
        path = make_single_prompt_file()
        write_raw_labeler_files("agent-x", _EXPLORE_META)
        (config_dir() / "projects" / "proj-a" / "sess-1" / "subagents" / "agent-x.jsonl").mkdir()

        _status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert stdout.splitlines()[1] == unreadable_files_text(1)

    def test_the_count_line_follows_the_stop_lines(self, monkeypatch, capsys, make_single_prompt_file):
        path = make_single_prompt_file()
        transcript = write_return(path, _COMPLETE_RETURN, calls_before_candidate_read=[_GREP_CALL])
        write_raw_labeler_files("agent-x", "{not json")

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        assert stdout.splitlines()[:3] == [
            NOTICE,
            stop_line("barred_call", path, "Grep needle", transcript),
            unreadable_files_text(1),
        ]

    def test_an_unreadable_file_that_answered_a_batch_leaves_it_missing_and_listed_for_dispatch(
        self, monkeypatch, capsys, make_single_prompt_file,
    ):
        path = make_single_prompt_file()
        transcript = write_return(path, _COMPLETE_RETURN)
        transcript.write_bytes(b"{not json\n" + transcript.read_bytes())

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        notice, unreadable_line, _totals, *batch_lines = stdout.splitlines()
        batches = [json.loads(batch_line) for batch_line in batch_lines]
        assert status == 3
        assert (notice, unreadable_line) == (NOTICE, unreadable_files_text(1))
        assert [(batch["first_line"], batch["status"]) for batch in batches] == [(2, "missing")]

    def test_a_run_with_no_batch_never_scans_the_account_so_no_unreadable_file_is_counted(
        self, monkeypatch, capsys, make_candidate_file,
    ):
        path = make_candidate_file("a.jsonl", [])
        write_raw_labeler_files("agent-x", "{not json")

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 0
        assert not any(line.startswith(UNREADABLE_FILES_PREFIX) for line in stdout.splitlines())


@pytest.fixture()
def make_unreadable() -> Iterator[Callable[[Path], None]]:
    """A builder that strips every permission from a directory, and restores each one it stripped at teardown.

    Skips the test where the account can still list a directory with no permissions, as root can.
    """
    stripped: list[tuple[Path, int]] = []

    def make(directory: Path) -> None:
        stripped.append((directory, stat.S_IMODE(directory.stat().st_mode)))
        directory.chmod(0)
        try:
            os.scandir(directory).close()
        except PermissionError:
            return
        pytest.skip("this account can list a directory with no permissions, as root can")

    yield make
    for directory, mode in reversed(stripped):
        directory.chmod(mode)


class TestFolderListing:
    """A folder on the way to a `subagents` folder that exists but cannot be listed refuses where an absent one is empty."""

    @pytest.mark.parametrize(
        "unreadable_folder",
        [
            pytest.param(lambda: config_dir() / "projects", id="projects"),
            pytest.param(lambda: config_dir() / "projects" / "proj-a" / "sess-1" / "subagents", id="subagents-folder"),
        ],
    )
    def test_a_folder_that_exists_but_cannot_be_listed_exits_2_before_any_output(
        self, monkeypatch, capsys, make_single_prompt_file, make_unreadable, unreadable_folder,
    ):
        path = make_single_prompt_file()
        write_return(path, _COMPLETE_RETURN)
        make_unreadable(unreadable_folder())

        status, stdout, stderr = run_plan(monkeypatch, capsys, path)

        assert status == 2
        assert stdout == ""
        assert stderr.startswith(f"{REFUSAL_PREFIX}cannot list the active config directory's subagent transcripts")

    @pytest.mark.parametrize("action", ACTIONS)
    def test_every_action_refuses_a_folder_that_cannot_be_listed(
        self, monkeypatch, capsys, make_single_prompt_file, make_unreadable, action,
    ):
        path = make_single_prompt_file()
        write_return(path, _COMPLETE_RETURN)
        make_unreadable(config_dir() / "projects")

        status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

        assert status == 2
        assert stdout == ""

    def test_an_unreadable_folder_beside_a_readable_one_still_exits_2(
        self, monkeypatch, capsys, make_single_prompt_file, make_unreadable,
    ):
        path = make_single_prompt_file()
        write_return(path, _COMPLETE_RETURN, project="proj-a")
        write_return(path, _COMPLETE_RETURN, project="proj-b", agent_id="agent-b1")
        make_unreadable(config_dir() / "projects" / "proj-b")

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 2
        assert stdout == ""

    def test_an_absent_projects_folder_is_an_empty_listing_that_leaves_every_batch_missing(
        self, monkeypatch, capsys, make_single_prompt_file,
    ):
        path = make_single_prompt_file()
        assert not (config_dir() / "projects").exists()

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 3
        assert f"{batches_text(1, missing=1)};" in stdout

    def test_a_file_among_the_project_folders_and_a_session_without_subagents_are_no_error(
        self, monkeypatch, capsys, make_single_prompt_file,
    ):
        path = make_single_prompt_file()
        write_return(path, _COMPLETE_RETURN)
        projects_dir = config_dir() / "projects"
        (projects_dir / ".DS_Store").write_text("")
        (projects_dir / "proj-a" / "sess-1.jsonl").write_text("{}\n")
        (projects_dir / "proj-a" / "sess-without-subagents").mkdir()

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 0
        assert f"{batches_text(1, complete=1)};" in stdout


class TestActiveAccountOnly:
    """The scan reads the active config directory alone, even when other account roots are declared."""

    @pytest.mark.parametrize(
        ("return_root", "expected_exit", "expected_status"),
        [
            pytest.param("active", 0, "complete", id="control-return-in-the-active-root"),
            pytest.param("declared", 3, "missing", id="return-in-another-declared-root"),
        ],
    )
    def test_a_return_under_another_declared_root_leaves_the_batch_missing(
        self, tmp_path, monkeypatch, capsys, make_single_prompt_file, return_root, expected_exit, expected_status,
    ):
        path = make_single_prompt_file()
        # The helper re-points scope.PROJECTS_DIR, which the candidate-file extractor in the line above reads.
        _active_projects, declared_projects = _two_declared_roots(tmp_path, monkeypatch)
        if return_root == "declared":
            with monkeypatch.context() as declared_account:
                declared_account.setenv("CLAUDE_CONFIG_DIR", str(declared_projects.parent))
                write_return(path, _COMPLETE_RETURN)
        else:
            write_return(path, _COMPLETE_RETURN)

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == expected_exit
        assert f"{batches_text(1, **{expected_status: 1})};" in stdout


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
        assert stdout.splitlines()[1] == stop_line("barred_call", path, call, transcript)

    @pytest.mark.parametrize(
        ("block_type", "name", "tool_input", "expected_call"),
        [
            pytest.param("server_tool_use", "web_search", {"query": "x"}, "web_search", id="server-tool-use"),
            pytest.param("mcp_tool_use", "Read", {"file_path": "{path}"}, "Read {path}", id="mcp-tool-use-named-like-a-read"),
        ],
    )
    def test_a_call_block_of_another_type_ending_in_tool_use_is_barred_even_when_named_like_an_allowed_call(
        self, monkeypatch, capsys, make_single_prompt_file, block_type, name, tool_input, expected_call,
    ):
        path = make_single_prompt_file()
        call_input = {key: value.format(path=path) for key, value in tool_input.items()}
        call = ExtraCall(name, call_input, block_type=block_type)
        transcript = write_return(path, _COMPLETE_RETURN, calls_before_candidate_read=[call])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        assert stdout.splitlines()[1] == stop_line("barred_call", path, expected_call.format(path=path), transcript)

    def test_a_block_that_is_not_a_call_is_not_barred_whatever_it_names(self, monkeypatch, capsys, make_single_prompt_file):
        path = make_single_prompt_file()
        thinking_block = ExtraCall("Grep", {"pattern": "needle"}, block_type="thinking")
        write_return(path, _COMPLETE_RETURN, calls_before_candidate_read=[thinking_block])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 0
        assert f"{batches_text(1, complete=1)};" in stdout

    @pytest.mark.parametrize(("return_message", "text_return"), [(_COMPLETE_RETURN, None), (None, _COMPLETE_RETURN)])
    def test_a_grep_of_the_batch_file_is_barred_with_either_return_and_its_line_names_the_path_not_the_pattern(
        self, monkeypatch, capsys, make_single_prompt_file, return_message, text_return,
    ):
        path = make_single_prompt_file()
        grep = ExtraCall("Grep", {"pattern": "PATTERN-SENTINEL", "path": str(path)})
        transcript = write_return(path, return_message, text_return=text_return, calls_before_candidate_read=[grep])

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        assert stdout.splitlines()[1] == stop_line("barred_call", path, f"Grep {path}", transcript)

    def test_a_barred_calls_results_never_reach_any_output_and_an_errored_grep_is_barred_not_read_failed(
        self, monkeypatch, capsys, make_single_prompt_file,
    ):
        path = make_single_prompt_file()
        results = [ExtraCall("Grep", {"pattern": "a"}, "SENTINEL"), ExtraCall("Grep", {"pattern": "b"}, "SENTINEL", True)]
        write_return(path, _COMPLETE_RETURN, calls_before_candidate_read=results)

        for action in ACTIONS:
            status, stdout, _stderr = run_action(monkeypatch, capsys, action, path)

            assert status == 4
            assert "SENTINEL" not in stdout
            assert action != "plan" or f"{batches_text(1, barred_call=1)};" in stdout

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
        assert stdout.splitlines()[1] == stop_line("read_failed", path, call, transcript, error="Read denied by policy")

    @pytest.mark.parametrize("placement", ["calls_before_candidate_read", "calls_after_candidate_read"])
    def test_a_barred_call_beside_an_errored_candidate_read_outranks_it(
        self, monkeypatch, capsys, make_single_prompt_file, placement,
    ):
        path = make_single_prompt_file()
        transcript = write_return(path, _COMPLETE_RETURN, read_error="Read denied", **{placement: [_GREP_CALL]})

        status, stdout, _stderr = run_plan(monkeypatch, capsys, path)

        assert status == 4
        assert stdout.splitlines()[1] == stop_line("barred_call", path, "Grep needle", transcript)
        assert "read_failed:" not in stdout


class TestLabels:
    """A label line that fails validation, or names a unit its batch lacks, labels nothing and leaves the others counted."""

    @pytest.mark.parametrize(
        "middle_lines",
        [
            pytest.param(["Line 3 is a decision."], id="prose-line"),
            pytest.param(
                [label_line(3, 0, problems=("options_did_not_fit",), quote="ask 2")], id="options-did-not-fit-on-a-prompt-unit",
            ),
        ],
    )
    def test_a_bad_label_line_costs_only_its_own_unit(self, monkeypatch, capsys, make_candidate_file, middle_lines):
        """Each row replaces the label lines for line 3 of a three-prompt file, whose lines 2 and 4 carry valid labels."""
        path = make_candidate_file("a.jsonl", prompt_records(3))
        lines = [label_line(2, 0), *middle_lines, label_line(4, 0)]
        label_whole_file(path, "\n\n".join(lines))

        status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert status == 3
        assert units_line(2, 1) in stdout.splitlines()

    def test_a_label_for_a_unit_in_another_batch_labels_nothing(self, monkeypatch, capsys, make_candidate_file):
        most_lines = labels_helpers.MOST_BATCH_LINES
        path = make_candidate_file("a.jsonl", prompt_records(most_lines + 1))
        every_unit = labels_for(2, most_lines + 2)
        labels_helpers.label_batch(path, 2, most_lines + 1, every_unit)

        _status, stdout, _stderr = run_action(monkeypatch, capsys, "report", path)

        assert units_line(most_lines, 1) in stdout.splitlines()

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
