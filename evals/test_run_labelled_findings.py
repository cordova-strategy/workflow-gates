"""Tests for the labelled findings replay check. A stub replaces `msmr._run_claude_to_completion`, the function that
starts `claude` for a model call, so the argument building, stream reading and verdict parsing still run and no test
launches a model. A placeholder `claude` on `PATH` answers only the version check.
"""
from __future__ import annotations

import hashlib
import json
import os
import signal
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import measure_subagent_model_resolution as msmr
import pytest
import run_labelled_findings
from review_marks_test_helpers import (
    LABELLED_FINDINGS_DIR,
    LABELLED_FINDINGS_FILE_NAME,
    MARK_EXPECTED_BY_LABEL,
    hook_blocked_event,
    reply_events,
    write_program,
)

RULE_TEXT = "SYNTHETIC-RULE: fix what matters.\n"
REQUESTED_MODEL = "requested-model-id"
SECOND_RESOLVED_MODEL = "SECOND-RESOLVED-NAME"
CONFIG_DIR_VALUE = "/nonexistent/SECRET-CONFIG-DIR"
RULE_DIR_NAME = "SECRET-RULE-DIR"
CLI_STDERR = "SECRET-CLI-STDERR"
RESOLVED_MODEL = reply_events("")[0]["model"]
RECORDS = json.loads((LABELLED_FINDINGS_DIR / LABELLED_FINDINGS_FILE_NAME).read_text(encoding="utf-8"))
# These three get a different vote split in the vote-filing test.
FIX_RECORDS = [record for record in RECORDS if MARK_EXPECTED_BY_LABEL[record["label"]] == "fix"][:3]


@dataclass(frozen=True)
class Reply:
    events: list[dict]
    exit_status: int = 0
    timed_out: bool = False


def verdict_reply(verdict: str | None) -> Reply:
    """A reply whose last line is `Verdict: <verdict>`, or with no verdict line when `verdict` is None."""
    return Reply(reply_events("I cannot decide." if verdict is None else f"Reasoning.\nVerdict: {verdict}"))


def always(verdict: str) -> Callable[[dict, int], Reply]:
    return lambda _record, _call_number: verdict_reply(verdict)


@dataclass
class ClaudeStub:
    """Picks each answer from the record in the prompt and the number of calls that record has had."""

    respond: Callable[[dict, int], Reply]
    calls: list[dict] = field(default_factory=list)

    def __call__(self, command, cwd, timeout_s, *, outcome, stdin, env):
        prompt = stdin.read().decode("utf-8")
        record = next(record for record in RECORDS if f"Finding:\n{record['description']}\n\n" in prompt)
        call_number = 1 + sum(call["record_id"] == record["id"] for call in self.calls)
        reply = self.respond(record, call_number)
        self.calls.append({
            "record_id": record["id"], "prompt": prompt, "command": command, "env": dict(env), "cwd": cwd,
            "cwd_entries": os.listdir(cwd),
        })
        outcome.exit_status = reply.exit_status
        outcome.stderr_tail = CLI_STDERR
        return [json.dumps(event).encode() for event in reply.events], reply.timed_out


class Bench:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
        self.capsys = capsys
        self.monkeypatch = monkeypatch
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.install_claude("999.0.0 (Claude Code)")
        monkeypatch.setenv("PATH", str(self.bin))
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", CONFIG_DIR_VALUE)
        for name in ("CLAUDECODE", "CLAUDE_CODE_EFFORT_LEVEL", "GIT_DIR"):
            monkeypatch.setenv(name, "inherited")
        self.rule_dir = tmp_path / RULE_DIR_NAME
        self.rule_dir.mkdir()
        self.rule_file = self.rule_dir / "rule.md"
        self.rule_file.write_text(RULE_TEXT)
        self.stub = ClaudeStub(always("fix"))
        monkeypatch.setattr(msmr, "_run_claude_to_completion", self.stub)
        self.out = self.err = ""

    def install_claude(self, version_output: str) -> None:
        write_program(self.bin / "claude", f"print({version_output!r})\n")

    def run(
        self, *flags: str, respond: Callable[[dict, int], Reply] | None = None, rule_file: Path | None = None,
        through_main: bool = False,
    ) -> tuple[int, list | None]:
        """Rows are None through `main()`, which returns only the exit status."""
        if respond is not None:
            self.stub.respond = respond
        argv = ["--rule-file", str(rule_file or self.rule_file), "--model", REQUESTED_MODEL, *flags]
        if through_main:
            status, rows = run_labelled_findings.main(argv), None
        else:
            status, rows = run_labelled_findings.run_check(run_labelled_findings.parse_arguments(argv))
        captured = self.capsys.readouterr()
        self.out, self.err = captured.out, captured.err
        for hidden in (CONFIG_DIR_VALUE, RULE_DIR_NAME, RESOLVED_MODEL, SECOND_RESOLVED_MODEL):
            assert hidden not in self.out + self.err
        return status, rows

    def report(self) -> str:
        return self.out.partition("labelled findings replay")[2]


@pytest.fixture
def bench(tmp_path, monkeypatch, capsys):
    return Bench(tmp_path, monkeypatch, capsys)


def test_a_dry_run_prints_the_planned_call_count_and_starts_no_claude(bench):
    (bench.bin / "claude").unlink()

    status, rows = bench.run("--reps", "3")

    assert status == 0
    assert rows == []
    assert f"model calls planned: {len(RECORDS) * 3}" in bench.out
    assert bench.stub.calls == []


@pytest.mark.parametrize("verdict", ["fix", "not"])
def test_each_label_expects_the_mark_the_shared_mapping_gives_it(bench, verdict):
    status, rows = bench.run("--execute", respond=always(verdict))

    assert status == 0
    assert len(rows) == len(RECORDS)
    for record, row in zip(RECORDS, rows, strict=True):
        expects_the_verdict = MARK_EXPECTED_BY_LABEL[record["label"]] == verdict
        assert row.result == (run_labelled_findings.AGREES if expects_the_verdict else run_labelled_findings.DIFFERS)


def test_votes_are_filed_under_the_record_that_got_them(bench):
    two_fix_one_not, one_fix_two_not, no_verdict_line = FIX_RECORDS

    def respond(record, call_number):
        if record is two_fix_one_not:
            return verdict_reply("fix" if call_number <= 2 else "not")
        if record is one_fix_two_not:
            return verdict_reply("fix" if call_number == 1 else "not")
        return verdict_reply(None if record is no_verdict_line else "fix")

    status, rows = bench.run("--reps", "3", "--execute", respond=respond)

    assert status == 0
    by_id = {row.record_id: row for row in rows}
    for record in RECORDS:
        row = by_id[record["id"]]
        if record is two_fix_one_not:
            assert (row.fix_count, row.not_count, row.result) == (2, 1, run_labelled_findings.AGREES)
        elif record is one_fix_two_not:
            assert (row.fix_count, row.not_count, row.result) == (1, 2, run_labelled_findings.DIFFERS)
        elif record is no_verdict_line:
            assert (row.fix_count, row.not_count, row.result) == (0, 0, run_labelled_findings.UNDECIDED)
        else:
            assert (row.fix_count, row.not_count) == (3, 0)
    # Every other record gets `fix` three times, so a record whose label expects `not` prints `differs`.
    printed_rows = bench.report().splitlines()
    for record in RECORDS:
        expected_mark = MARK_EXPECTED_BY_LABEL[record["label"]]
        if record is two_fix_one_not:
            votes_and_result = "fix 2, not 1 | agrees"
        elif record is one_fix_two_not:
            votes_and_result = "fix 1, not 2 | differs"
        elif record is no_verdict_line:
            votes_and_result = "fix 0, not 0 | undecided"
        else:
            votes_and_result = f"fix 3, not 0 | {'agrees' if expected_mark == 'fix' else 'differs'}"
        own_rows = [line for line in printed_rows if line.startswith(record["id"])]
        assert own_rows == [f"{record['id']} | {record['label']} | expects {expected_mark} | {votes_and_result}"]


def test_each_prompt_holds_the_rule_and_one_records_text_and_no_key_field(bench):
    bench.run("--execute")

    assert len(bench.stub.calls) == len(RECORDS)
    for record, call in zip(RECORDS, bench.stub.calls, strict=True):
        prompt = call["prompt"]
        assert RULE_TEXT in prompt
        assert record["description"] in prompt
        assert record["excerpt"] in prompt
        for other in RECORDS:
            if other is not record:
                assert other["description"] not in prompt
        for key_field in (record["label"], record["id"], record["defect_class"]):
            assert key_field not in prompt
        question = prompt.partition("<scenario>")[0]
        assert "Verdict: fix" in question
        assert "Verdict: not" in question


def test_the_location_and_hunk_sections_say_they_are_not_recorded(bench):
    bench.run("--execute")

    for call in bench.stub.calls:
        prompt = call["prompt"]
        _before, _heading, after_finding = prompt.partition("\n\nCited location:")
        location, _heading, after_location = after_finding.partition("\n\nExcerpt of the reviewed file:")
        _excerpt, _heading, hunks = after_location.partition("\n\nDiff hunks near the cited lines:")
        hunks = hunks.partition("\n</scenario>")[0]
        assert "not recorded" in location
        assert "not recorded" in hunks
        assert "(none)" not in prompt


def test_every_call_names_the_requested_model_and_runs_in_safe_mode(bench):
    bench.run("--execute")

    assert len(bench.stub.calls) == len(RECORDS)
    for call in bench.stub.calls:
        assert call["command"][call["command"].index("--model") + 1] == REQUESTED_MODEL
        assert "--safe-mode" in call["command"]


def test_replies_and_the_report_heading_are_printed(bench):
    rule_sha256_prefix = hashlib.sha256(RULE_TEXT.encode()).hexdigest()[:12]

    def respond(record, call_number):
        events = reply_events("SYNTHETIC-REASONING\nVerdict: fix")
        if record is RECORDS[0] and call_number == 2:
            events[0]["model"] = SECOND_RESOLVED_MODEL
        return Reply(events)

    bench.run("--reps", "3", "--execute", respond=respond)
    two_models = bench.out
    bench.run("--reps", "1", "--execute", respond=always("fix"))

    assert "SYNTHETIC-REASONING\nVerdict: fix" in two_models
    for phrase in (f"requested model: {REQUESTED_MODEL}", "reps: 3", "resolved models: 2", f"sha256: {rule_sha256_prefix}"):
        assert phrase in two_models
    assert "resolved models: 1" in bench.out
    assert "reps: 1" in bench.out


def test_the_child_keeps_the_callers_config_dir_and_drops_the_variables_that_override_the_run(bench):
    bench.run("--execute")

    for call in bench.stub.calls:
        assert call["env"]["CLAUDE_CONFIG_DIR"] == CONFIG_DIR_VALUE
        assert call["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"] == "1"
        for dropped in ("CLAUDECODE", "CLAUDE_CODE_EFFORT_LEVEL", "GIT_DIR"):
            assert dropped not in call["env"]
        assert call["cwd_entries"] == []


@pytest.mark.parametrize(
    ("status_word", "failed_call"),
    [
        ("failed, exit 1", Reply(reply_events("SECRET-API-ERROR\nVerdict: fix"), exit_status=1)),
        # A child killed on timeout reports the negative of the signal number.
        ("timeout, exit -9", Reply([], exit_status=-signal.SIGKILL, timed_out=True)),
    ],
)
def test_a_failed_or_timed_out_call_exits_1_and_still_reports_the_other_reps(bench, status_word, failed_call):
    affected = FIX_RECORDS[0]

    def respond(record, call_number):
        return failed_call if record is affected and call_number == 2 else verdict_reply("fix")

    status, rows = bench.run("--reps", "3", "--execute", respond=respond)

    assert status == 1
    assert f"[10/27] {affected['id']} rep 2: {status_word}\n" in bench.out
    assert "requested model:" in bench.out
    row = next(row for row in rows if row.record_id == affected["id"])
    assert (row.fix_count, row.not_count) == (2, 0)
    assert "SECRET-API-ERROR" not in bench.out + bench.err
    assert CLI_STDERR not in bench.out + bench.err
    assert bench.run("--execute", respond=lambda _record, _call_number: failed_call, through_main=True)[0] == 1


@pytest.mark.parametrize(
    ("stopping_reply", "hidden", "reason"),
    [
        (
            Reply(reply_events("Verdict: fix", tools=("mcp__SECRET__lookup",))), "mcp__SECRET__lookup",
            "the model session offered or used a tool",
        ),
        (
            Reply([hook_blocked_event("SECRET-HOOK-REASON")]), "SECRET-HOOK-REASON",
            "a hook blocked the claude -p prompt",
        ),
    ],
    ids=["tool-offered", "hook-blocked"],
)
def test_a_tool_or_a_hook_block_stops_the_run_after_one_call_with_no_report(bench, stopping_reply, hidden, reason):
    status, rows = bench.run("--execute", respond=lambda _record, _call_number: stopping_reply)

    assert status == 2
    assert rows == []
    assert len(bench.stub.calls) == 1
    assert f"stopped at {RECORDS[0]['id']} rep 1: {reason}" in bench.err
    assert "requested model:" not in bench.out
    assert hidden not in bench.out + bench.err


def test_a_failed_preflight_check_refuses_the_run_before_any_model_call(bench, monkeypatch):
    refusals = []

    (bench.bin / "claude").unlink()
    refusals.append((bench.run("--execute"), bench.err))
    bench.install_claude("999.0.0 (Claude Code)")
    monkeypatch.setenv("PATH", f"{bench.bin}{os.pathsep}relative-entry")
    refusals.append((bench.run("--execute"), bench.err))
    monkeypatch.setenv("PATH", str(bench.bin))
    bench.install_claude("1.0.0 (Claude Code)")
    refusals.append((bench.run("--execute"), bench.err))

    assert [outcome for outcome, _reason in refusals] == [(2, [])] * 3
    reasons = [reason for _outcome, reason in refusals]
    assert len(set(reasons)) == 3
    assert all(len(reason.strip().splitlines()) == 1 for reason in reasons)
    assert bench.stub.calls == []


@pytest.mark.parametrize(
    ("make_rule_file", "class_name"),
    [
        (lambda directory: directory, "IsADirectoryError"),
        (lambda directory: _write_bytes(directory / "not-utf8.md", b"\xff\xfe"), "UnicodeDecodeError"),
    ],
    ids=["directory", "not-utf8"],
)
def test_an_unreadable_rule_file_exits_2_naming_only_the_exception_class(bench, make_rule_file, class_name):
    rule_file = make_rule_file(bench.rule_dir)

    status, _rows = bench.run("--execute", rule_file=rule_file, through_main=True)

    assert status == 2
    assert bench.err == f"{class_name}\n"
    assert bench.stub.calls == []


def _write_bytes(path: Path, content: bytes) -> Path:
    path.write_bytes(content)
    return path
