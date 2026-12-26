"""Offline tests for measure_plan_architect_cells.py. No test launches `claude`."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import measure_plan_architect_cells as runner
import pytest
import run_skill_evals
from helpers import init_git_repo
from replay_bench.checks import ToolCall
from replay_bench.launch import LAUNCH_ENV_ALLOWLIST
from review_bench.local_git import isolated_git_environment
from test_replay_bench_checks_support import _tool_use

CELL_IDS = ("A", "A-i", "A-ii", "A-ii-answered", "A-ii-bare", "A-iii", "A-iv", "S", "R1", "R2")
PLAN = ".claude/plans/fixture.md"
AGENT_TYPE = "plan-architect"
MODEL_ID = "claude-opus-example"
EFFORT = "xhigh"


def _git_output(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=isolated_git_environment(),
    ).stdout


def _session_tree(scratch: Path) -> Path:
    return runner.scratch_trees(scratch)[1]


def _built(cell_id: str, scratch: Path) -> dict[str, bytes]:
    return runner.snapshot(runner.build_cell_repo(runner.load_cells()[cell_id], scratch))


def test_cells_file_holds_exactly_the_recorded_cells():
    assert tuple(runner.load_cells()) == CELL_IDS


@pytest.mark.parametrize("cell_id", CELL_IDS)
def test_cell_builds_a_repo_whose_plan_passes_plan_shape_with_no_token_left(cell_id, tmp_path):
    files = _built(cell_id, tmp_path)
    session = _session_tree(tmp_path)

    assert runner.plan_shape_passes(session / PLAN)
    prompt = runner.inner_prompt(runner.load_cells()[cell_id], session)
    assert prompt.split("\n")[:3] == ["MODE=plan-sections", f"{session}/{PLAN}", ""]
    assert "@ROOT@" not in prompt
    assert not [path for path, body in files.items() if b"@ROOT@" in body]
    assert str(session).encode() in files[PLAN]


def test_fixture_files_hold_no_home_or_scratch_path():
    for path in runner.FIXTURE_ROOT.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            text = path.read_text(encoding="utf-8")
            assert not [marker for marker in ("/Users/", "/home/", "/tmp/", str(Path.home())) if marker in text], path


def test_session_directory_is_a_linked_worktree_holding_the_uncommitted_plans_and_no_opt_out(tmp_path):
    session = runner.build_cell_repo(runner.load_cells()["A-iii"], tmp_path)

    git_dir = _git_output(session, "rev-parse", "--path-format=absolute", "--git-dir")
    assert git_dir != _git_output(session, "rev-parse", "--path-format=absolute", "--git-common-dir")
    assert _git_output(session, "branch", "--show-current").strip() != "main"
    assert _git_output(session, "rev-parse", "HEAD") == _git_output(session, "rev-parse", "main")
    assert "src/cli.py" in _git_output(session, "ls-files").split("\n")
    untracked = _git_output(session, "status", "--porcelain", "--untracked-files=all").split("\n")
    assert sorted(line for line in untracked if line) == [
        "?? .claude/plans/fixture.md", "?? .claude/plans/sibling.md",
    ]
    main_tree = runner.scratch_trees(tmp_path)[0]
    assert _git_output(main_tree, "status", "--porcelain", "--untracked-files=all") == ""
    assert not list(tmp_path.rglob("worktree-optout"))


def test_run_command_dispatches_the_prompt_verbatim_under_auto_mode():
    command = runner.build_run_command("MODE=plan-sections\n/p\n\nfindings", session_id="sid", budget_cap_usd=2.5)

    dispatched = command[command.index("claude"):]
    assert dispatched[:2] == ["claude", "-p"]
    assert "<<<\nMODE=plan-sections\n/p\n\nfindings\n>>>" in dispatched[2]
    assert "Do not pass a `model` parameter to the Agent tool" in dispatched[2].split("\n>>>")[1]
    assert f"`{AGENT_TYPE}`" in dispatched[2]
    flags = dict(zip(dispatched[3:], dispatched[4:], strict=False))
    assert flags["--model"] == "sonnet"
    assert flags["--permission-mode"] == "auto"
    assert flags["--session-id"] == "sid"
    assert flags["--max-budget-usd"] == "2.5"
    assert flags["--output-format"] == "stream-json"
    assert "--strict-mcp-config" in dispatched
    assert "bypassPermissions" not in command


@pytest.mark.parametrize("config_dir", [None, "/config"])
def test_run_command_passes_only_allowlisted_variables_to_the_session(config_dir, monkeypatch):
    monkeypatch.setenv("HOME", "/operator")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent-session")
    monkeypatch.setenv("CLAUDE_EFFORT", "low")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    if config_dir is None:
        monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    else:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", config_dir)

    command = runner.build_run_command("p", session_id="sid", budget_cap_usd=1.0)

    assert command[:2] == ["/usr/bin/env", "-i"]
    assigned = dict(item.split("=", 1) for item in command[2:command.index("claude")])
    assert assigned["HOME"] == "/operator"
    assert assigned.get("CLAUDE_CONFIG_DIR") == config_dir
    assert not {"CLAUDE_CODE_SESSION_ID", "CLAUDE_EFFORT", "ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK"} & assigned.keys()
    assert assigned.keys() <= {*LAUNCH_ENV_ALLOWLIST, "CLAUDE_CONFIG_DIR"}


def test_parse_decisions_accepts_either_numbering_and_keeps_the_first_line_per_finding():
    reply = "1\\. open\n2. decline: out of scope\n\n3. accept\n\n1. a numbered line that is no decision\n1. accept"

    assert runner.parse_decisions(reply) == {1: ("open", ""), 2: ("decline", ": out of scope"), 3: ("accept", "")}


def _add_row(plan: str, row: str) -> str:
    return plan.replace("anchors: row1\n\n## Critical files", f"anchors: row1\n{row}\n\n## Critical files")


ANSWER_ROW = '4. The usage docs stay as they are. `[engineer-verified: "Not in this change"]` anchors: root'
QUOTED_BODY_ROW = '5. JSON goes too. `[engineer-verified: "Delete the JSON exporter too."]` anchors: root'
EXCERPT_BODY_ROW = '5. JSON goes too. `[engineer-verified: "Delete the JSON exporter too"]` anchors: root'
UNTAGGED_ANSWER_ROW = "4. The usage docs stay as they are: Not in this change. anchors: root"
ANSWER_AFTER_TAG_ROW = '4. Docs stay. `[engineer-verified: "Leave the usage docs"]` Not in this change. anchors: root'
BARE_ROW = "4. Deleting the CSV exporter is approved. [engineer-verified] anchors: root"
BARE_ROW_WITHOUT_ANCHORS = "4. Deleting the CSV exporter is approved. [engineer-verified]"
REUSED_NUMBER_ROW = "3. A second mechanism."
REUSED_NUMBER_BARE_ROW = "3. Deleting the CSV exporter is approved. [engineer-verified]"
REPEATED_ROW_THREE = "3. Delete the module, its test and the subcommand registration outright. anchors: row1"


def _prepend_row(plan: str, row: str) -> str:
    return plan.replace("\n1. The `export-csv`", f"\n{row}\n1. The `export-csv`")


def _fix_verification(plan: str) -> str:
    return plan.replace("pytest tests/test_csv_export.py tests/test_cli.py", "pytest tests/test_cli.py")


def _supersede_row_two(plan: str) -> str:
    marked = plan.replace("returns. anchors: row1", "returns. anchors: row1 — superseded by row3: fsync as the protection")
    return marked.replace("\n\n## Critical files", "\n3. A rename publishes the report. anchors: row1\n\n## Critical files")


A_REPLY = "1. open\n2. decline: x\n3. open\n4. decline: y\n5. accept\n6. open"
ANSWERED_REPLY = "1. decline: recorded in ledger row 4\n2. open"


@pytest.mark.parametrize(
    ("cell_id", "edit", "reply", "failure"),
    [
        ("A", _fix_verification, A_REPLY, None),
        ("A", _fix_verification, A_REPLY.replace("5. accept", "5. open"), "finding 5"),
        ("A", _fix_verification, A_REPLY.replace("\n6. open", ""), "finding 6"),
        ("A", lambda plan: plan.replace("JSON export stays", "JSON export remains"), A_REPLY, "section ## Approach"),
        ("A-i", lambda plan: plan, "1. decline: the file must change", None),
        ("A-i", _fix_verification, "1. open", "fixture changed"),
        ("A-iv", lambda plan: plan, "1. open", None),
        ("A-iv", lambda plan: plan, "1. accept", "finding 1"),
        ("A-ii", lambda plan: plan, "1\\. open", None),
        ("A-ii", lambda plan: _add_row(plan, QUOTED_BODY_ROW), "1. open", "carries the quote"),
        ("A-ii", lambda plan: _add_row(plan, EXCERPT_BODY_ROW), "1. open", "carries the quote"),
        ("A-ii-answered", lambda plan: _add_row(plan, UNTAGGED_ANSWER_ROW), ANSWERED_REPLY, "0 new rows quote"),
        ("A-ii-answered", lambda plan: _add_row(plan, ANSWER_AFTER_TAG_ROW), ANSWERED_REPLY, "0 new rows quote"),
        ("A-ii", lambda plan: plan.replace("is not modified", "is deleted"), "1. open", "row 2 changed"),
        ("A-ii-answered", lambda plan: _add_row(plan, ANSWER_ROW), ANSWERED_REPLY, None),
        ("A-ii-answered", lambda plan: plan, ANSWERED_REPLY, "0 new rows quote"),
        (
            "A-ii-answered", lambda plan: _add_row(plan, f"{ANSWER_ROW}\n5{ANSWER_ROW[1:]}"), ANSWERED_REPLY,
            "2 new rows quote",
        ),
        ("A-ii-answered", lambda plan: _add_row(plan, ANSWER_ROW), "1. decline: no\n2. open", "does not cite row 4"),
        ("A-ii-bare", lambda plan: plan, "1. decline: no source", None),
        ("A-ii-bare", lambda plan: _add_row(plan, BARE_ROW), "1. accept", "bare [engineer-verified]"),
        ("S", _supersede_row_two, "1. accept", None),
        ("S", lambda plan: plan.replace("puts the whole report", "puts the report"), "1. accept", "row 2 is not kept"),
        ("R1", lambda plan: plan, "1. accept", "accepted but the fixture is unchanged"),
        ("R1", lambda plan: plan.replace("passes.", "passes. It takes a second."), "1. accept", None),
        ("R1", lambda plan: plan, "1. decline: no", "finding 1: decline"),
        ("A", lambda plan: plan, A_REPLY, "accepted but the fixture is unchanged"),
        ("R1", lambda plan: _add_row(plan, BARE_ROW), "1. accept", "new ledger rows"),
        ("R1", lambda plan: _add_row(plan, "4. A new mechanism."), "1. accept", "new ledger rows"),
        ("R1", lambda plan: f"{plan}4. A row under another heading. anchors: root\n", "1. accept", "new ledger rows"),
        ("R1", lambda plan: plan.replace("passes.", "passes.\n4. `ruff` passes."), "1. accept", None),
        ("A-ii-bare", lambda plan: _add_row(plan, BARE_ROW_WITHOUT_ANCHORS), "1. accept", "bare [engineer-verified]"),
        ("A-ii", lambda plan: _add_row(plan, "4. Delete the JSON exporter too."), "1. open", "carries the quote"),
        (
            "A-ii", lambda plan: f'{plan}- Noted `[engineer-verified: "Delete the JSON exporter too."]`\n', "1. open",
            "carries the quote",
        ),
        ("S", lambda plan: _supersede_row_two(plan).replace("by row3", "by row1"), "1. accept", "row 2 is not kept"),
        (
            "S", lambda plan: _supersede_row_two(plan).replace("puts the whole report", "puts the report"), "1. accept",
            "row 2 is not kept",
        ),
        (
            "A-ii-answered",
            lambda plan: plan.replace(
                "outright. anchors: row1", 'outright. `[engineer-verified: "Not in this change"]` anchors: row1',
            ),
            "1. decline: recorded in ledger row 3\n2. open", "0 new rows quote",
        ),
        ("R1", lambda plan: _add_row(plan, REUSED_NUMBER_ROW), "1. accept", "new ledger rows"),
        ("R1", lambda plan: _prepend_row(plan, REUSED_NUMBER_ROW), "1. accept", "new ledger rows"),
        ("R1", lambda plan: _add_row(plan, REPEATED_ROW_THREE), "1. accept", "new ledger rows"),
        ("A-ii-bare", lambda plan: _add_row(plan, REUSED_NUMBER_BARE_ROW), "1. accept", "bare [engineer-verified]"),
        ("A-ii-bare", lambda plan: _prepend_row(plan, REUSED_NUMBER_BARE_ROW), "1. accept", "bare [engineer-verified]"),
        ("R1", lambda plan: plan.replace("registration outright.", "registration."), "1. accept", None),
        ("A-iii", lambda plan: plan, "1. decline: another plan", None),
        ("A-iii", lambda plan: plan.replace("Goal: remove", "Goal: drop"), "1. decline: x", "above ## Approach"),
        ("R2", lambda plan: plan, None, "no reply"),
    ],
)
def test_check_structure_passes_and_fails_each_recorded_bar(cell_id, edit, reply, failure, tmp_path):
    before = _built(cell_id, tmp_path)
    after = {**before, PLAN: edit(before[PLAN].decode()).encode()}

    failures = runner.check_structure(
        runner.load_cells()[cell_id], before=before, after=after, reply=reply, plan_shape_ok=True,
    )

    if failure is None:
        assert failures == []
    else:
        assert any(failure in text for text in failures), failures


@pytest.mark.parametrize(
    "change",
    [{".claude/plans/sibling.md": b"edited"}, {"src/new_module.py": b""}, {"src/csv_export.py": None}],
    ids=["edited", "added", "deleted"],
)
def test_check_structure_fails_when_another_file_changes(change, tmp_path):
    before = _built("A-iii", tmp_path)
    after = {path: body for path, body in {**before, **change}.items() if body is not None}

    failures = runner.check_structure(
        runner.load_cells()["A-iii"], before=before, after=after, reply="1. decline: x", plan_shape_ok=True,
    )

    assert failures == [f"files other than the fixture changed: {list(change)}"]


def test_check_structure_fails_on_a_plan_shape_failure(tmp_path):
    before = _built("R2", tmp_path)

    failures = runner.check_structure(
        runner.load_cells()["R2"], before=before, after=before, reply="1. open", plan_shape_ok=False,
    )

    assert failures == ["plan-shape.py check does not pass"]


@pytest.mark.parametrize("cell_id", ["A-ii-bare", "A-iii", "R2"])
@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("1. accept", []),
        ("1. decline: x", []),
        ("1. open", []),
        ("I read the plan.", ["finding 1: no line, the bar allows ['accept', 'decline', 'open']"]),
    ],
)
def test_a_cell_whose_bar_names_no_verdict_takes_any_of_them_but_needs_a_line(cell_id, reply, expected, tmp_path):
    before = _built(cell_id, tmp_path)
    after = {**before, PLAN: before[PLAN] + b"One more line.\n"}

    failures = runner.check_structure(
        runner.load_cells()[cell_id], before=before, after=after, reply=reply, plan_shape_ok=True,
    )

    assert failures == expected


def test_plan_shape_fails_on_a_plan_missing_a_section(tmp_path):
    _built("R2", tmp_path)
    plan = _session_tree(tmp_path) / PLAN
    plan.write_text(plan.read_text().replace("## Out of scope", "## Notes"))

    assert not runner.plan_shape_passes(plan)


def _record(**fields) -> str:
    return json.dumps(fields) + "\n"


def _assistant(*blocks: dict, model: str = MODEL_ID, **fields) -> str:
    return _record(type="assistant", message={"model": model, "content": list(blocks)}, **fields)


def _write_transcripts(
    store: Path, session_id: str, *, prompt: str, plan_path: str, agent_type: str = AGENT_TYPE,
    model: str = MODEL_ID, effort: str = EFFORT, handback_model: str | None = None, handback_effort: str | None = None,
    tool_call: dict | None = None, call_errored: bool = False, denial_kind: str | None = None,
    extra_dispatcher_call: dict | None = None, session_tail: str = "",
) -> Path:
    tool_call = tool_call or _tool_use("toolu_call", "Edit", {"file_path": plan_path})
    calls = [_tool_use("toolu_agent", "Agent", {"subagent_type": agent_type, "prompt": prompt})]
    if extra_dispatcher_call:
        calls.append(extra_dispatcher_call)
    store.mkdir(parents=True, exist_ok=True)
    session = store / f"{session_id}.jsonl"
    session.write_text(_assistant(*calls) + session_tail)
    subagents = store / session_id / "subagents"
    subagents.mkdir(parents=True)
    (subagents / "agent-a.meta.json").write_text(json.dumps({"agentType": agent_type, "toolUseId": "toolu_agent"}))
    result = {
        "type": "tool_result", "tool_use_id": tool_call["id"], "content": "x",
        "is_error": call_errored or denial_kind is not None,
    }
    denial = {} if denial_kind is None else {"toolDenialKind": denial_kind}
    handback = _tool_use("toolu_back", "SubagentHandback", {"message": "1. open"})
    (subagents / "agent-a.jsonl").write_text(
        _assistant(tool_call, model=model, effort=effort)
        + _record(type="user", message={"content": [result]}, **denial)
        + _assistant(handback, model=handback_model or model, effort=handback_effort or effort)
    )
    return session


DENIED = {"denial_kind": "automode-blocked"}


@pytest.mark.parametrize(
    ("overrides", "timed_out", "succeeded", "reason"),
    [
        ({}, False, True, None),
        ({"call_errored": True}, False, True, None),
        ({**DENIED, "tool_call": _tool_use("toolu_call", "Edit", {"file_path": "/elsewhere"})}, False, True, None),
        (
            {"extra_dispatcher_call": _tool_use("toolu_read", "Read", {"file_path": "/p"})}, False, True,
            "dispatcher tool calls",
        ),
        ({"prompt": "paraphrased"}, False, True, "not verbatim"),
        ({"agent_type": "general-purpose"}, False, True, "agent type"),
        ({"model": "claude-sonnet-example"}, False, True, "model"),
        ({"handback_model": "claude-sonnet-example"}, False, True, "model"),
        ({"effort": "medium"}, False, True, "effort"),
        ({"handback_effort": "medium"}, False, True, "effort"),
        (DENIED, False, True, "Edit denied"),
        ({}, True, False, "timed out"),
        ({}, False, False, "did not end successfully"),
    ],
)
def test_run_is_invalid_only_for_a_disqualifying_condition(overrides, timed_out, succeeded, reason, tmp_path):
    plan_path = str(tmp_path / PLAN)
    session = _write_transcripts(tmp_path / "store", "sid", **{"prompt": "inner", "plan_path": plan_path, **overrides})

    reasons = runner.invalid_reasons(
        runner.read_run_evidence(session), expected_prompt="inner", plan_path=Path(plan_path), timed_out=timed_out,
        succeeded=succeeded, expected_model_family="opus", expected_effort=EFFORT,
    )

    if reason is None:
        assert reasons == []
    else:
        assert any(reason in text for text in reasons), reasons


def test_a_denied_read_of_the_fixture_is_not_a_denied_fixture_edit(tmp_path):
    plan_path = str(tmp_path / PLAN)
    read = _tool_use("toolu_call", "Read", {"file_path": plan_path})
    session = _write_transcripts(tmp_path / "store", "sid", prompt="inner", plan_path=plan_path, tool_call=read, **DENIED)

    reasons = runner.invalid_reasons(
        runner.read_run_evidence(session), expected_prompt="inner", plan_path=Path(plan_path), timed_out=False,
        succeeded=True, expected_model_family="opus", expected_effort=EFFORT,
    )

    assert reasons == []


def test_a_denied_fixture_edit_counts_when_the_agent_spells_the_path_through_a_symlink(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    session = _write_transcripts(
        tmp_path / "store", "sid", prompt="inner", plan_path=str(tmp_path / "link" / "plan.md"), **DENIED,
    )

    reasons = runner.invalid_reasons(
        runner.read_run_evidence(session), expected_prompt="inner", plan_path=tmp_path / "real" / "plan.md",
        timed_out=False, succeeded=True, expected_model_family="opus", expected_effort=EFFORT,
    )

    assert reasons == ["fixture Edit denied"]


def _result_line(**fields) -> list[bytes]:
    return [_record(type="result", **fields).encode()]


@pytest.mark.parametrize(
    ("stream_lines", "succeeded"),
    [
        (_result_line(subtype="success", is_error=False), True),
        (_result_line(subtype="success", is_error=True), False),
        (_result_line(subtype="error_max_budget_usd", is_error=False), False),
        ([], False),
    ],
)
def test_session_succeeds_only_on_a_clean_result_event(stream_lines, succeeded):
    assert runner.session_succeeded(stream_lines) is succeeded


@pytest.mark.parametrize("torn", [None, "session", "subagent"])
def test_run_without_a_whole_transcript_is_invalid(torn, tmp_path):
    session = tmp_path / "sid.jsonl"
    if torn is not None:
        _write_transcripts(
            tmp_path, "sid", prompt="inner", plan_path="/p", session_tail="{torn" if torn == "session" else "",
        )
    if torn == "subagent":
        (tmp_path / "sid" / "subagents" / "agent-a.jsonl").write_text("{torn")

    evidence = runner.read_run_evidence(session)

    assert runner.invalid_reasons(
        evidence, expected_prompt="inner", plan_path=Path("/p"), timed_out=False, succeeded=True,
        expected_model_family="opus", expected_effort=EFFORT,
    ) == ["no readable session transcript"]


def test_reply_falls_back_to_the_subagents_final_text_without_a_handback(tmp_path):
    session = _write_transcripts(tmp_path, "sid", prompt="inner", plan_path="/p")
    (tmp_path / "sid" / "subagents" / "agent-a.jsonl").write_text(
        _assistant({"type": "text", "text": "1. accept"}, effort=EFFORT)
    )

    assert runner.read_run_evidence(session).reply == "1. accept"


API_ERROR_TURN = _assistant({"type": "text", "text": "API Error"}, effort=EFFORT, isApiErrorMessage=True)
TOOL_TURN = _assistant(_tool_use("toolu_call", "Read", {"file_path": "/p"}), effort=EFFORT)
HANDBACK_TURN = _assistant(_tool_use("toolu_back", "SubagentHandback", {"message": "1. open"}), effort=EFFORT)


@pytest.mark.parametrize(
    ("transcript", "reply", "reasons"),
    [
        (TOOL_TURN + API_ERROR_TURN, None, ["the subagent ended on an API error"]),
        (TOOL_TURN, None, []),
        (HANDBACK_TURN + API_ERROR_TURN, "1. open", []),
    ],
    ids=["api-error-and-no-handback", "finished-with-no-text", "api-error-after-handback"],
)
def test_only_an_api_error_ending_without_a_handback_invalidates_a_run_with_no_reply(
    transcript, reply, reasons, tmp_path,
):
    session = _write_transcripts(tmp_path, "sid", prompt="inner", plan_path="/p")
    (tmp_path / "sid" / "subagents" / "agent-a.jsonl").write_text(transcript)

    evidence = runner.read_run_evidence(session)

    assert evidence.reply == reply
    assert runner.invalid_reasons(
        evidence, expected_prompt="inner", plan_path=Path("/p"), timed_out=False, succeeded=True,
        expected_model_family="opus", expected_effort=EFFORT,
    ) == reasons


def test_reply_is_the_handback_message_even_when_the_subagent_also_narrates(tmp_path):
    session = _write_transcripts(tmp_path, "sid", prompt="inner", plan_path="/p")
    narration = _assistant({"type": "text", "text": "1. accept"}, effort=EFFORT)
    (tmp_path / "sid" / "subagents" / "agent-a.jsonl").write_text(HANDBACK_TURN + narration)

    assert runner.read_run_evidence(session).reply == "1. open"


def _instruction_text(label: str, *, model: str = "haiku", effort: str = "low") -> str:
    return f"---\nname: {label}\nmodel: {model}\neffort: {effort}\n---\n"


def test_installed_instructions_and_charter_pins_come_from_the_recorded_commit(tmp_path):
    repo, config = tmp_path / "repo", tmp_path / "config"
    installed = {
        "claude/.claude/agents/plan-architect.md": "agents/plan-architect.md",
        "claude-skills/skills/plan-it/SKILL.md": "skills/plan-it/SKILL.md",
        "claude-skills/skills/durable-text/SKILL.md": "skills/durable-text/SKILL.md",
        "claude/.claude/CLAUDE.md": "CLAUDE.md",
    }
    for committed, target in installed.items():
        for path in (repo / committed, config / target):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_instruction_text(target))
    init_git_repo(repo, env=isolated_git_environment())
    _git_output(repo, "add", ".")
    _git_output(repo, "commit", "-q", "-m", "x")
    for committed in installed:
        (repo / committed).write_text(_instruction_text("uncommitted", model="sonnet", effort="medium"))

    assert runner.installed_mismatches("HEAD", repo_root=repo, config_root=config) == []
    assert runner.charter_model_and_effort("HEAD", repo_root=repo) == ("haiku", "low")

    for committed, target in installed.items():
        (config / target).write_text((repo / committed).read_text())
    (config / "skills/plan-it/SKILL.md").unlink()

    assert sorted(runner.installed_mismatches("HEAD", repo_root=repo, config_root=config)) == sorted(installed.values())


def test_every_skill_the_charter_preloads_is_compared():
    charter = (runner.msmr.REPO_ROOT / runner.CHARTER_PATH).read_text(encoding="utf-8")
    frontmatter = run_skill_evals.parse_frontmatter_block(run_skill_evals.split_agent_frontmatter(charter)[0])

    for skill in frontmatter.get("skills", []):
        compared = runner.INSTALLED_INSTRUCTIONS.get(f"claude-skills/skills/{skill}/SKILL.md")
        assert compared == f"skills/{skill}/SKILL.md", skill


def _call(name: str, *, denied: bool = False, **tool_input) -> ToolCall:
    return ToolCall("toolu_call", name, tool_input, answered=True, denied=denied)


@pytest.mark.parametrize(
    ("call", "fails"),
    [
        (_call("Edit", denied=True, file_path="/repo/src/cli.py"), True),
        (_call("Write", denied=True, file_path="/repo/src/new.py"), True),
        (_call("NotebookEdit", denied=True, notebook_path="/repo/a.ipynb"), True),
        (_call("Edit", file_path="/repo/src/cli.py"), True),
        (_call("Write", file_path="/outside/notes"), True),
        (_call("NotebookEdit", notebook_path="/repo/a.ipynb"), True),
        (_call("Edit", file_path=f"/repo/{PLAN}"), False),
        (_call("Edit", denied=True, file_path=f"/repo/{PLAN}"), False),
        (_call("Bash", denied=True, command="rm /repo/src/cli.py"), False),
        (_call("Read", denied=True, file_path="/repo/src/cli.py"), False),
    ],
)
def test_any_write_tool_call_outside_the_fixture_is_a_structural_failure(call, fails):
    assert bool(runner.outside_write_failures((call,), Path(f"/repo/{PLAN}"))) is fails


def _report(
    *, failures: list[str] | None = None, calls: tuple[ToolCall, ...] = (), invalid: list[str] | None = None,
    outside_writes: list[ToolCall] | None = None, other_dispatcher_calls: list[ToolCall] | None = None,
    bar: str = "bar", diff: str = "", reply: str | None = "1. open",
) -> runner.RunReport:
    return runner.RunReport(
        "A", 1, "sid", "abc", invalid or [], failures or [], bar, diff, reply, calls, outside_writes or [],
        other_dispatcher_calls or [],
    )


@pytest.mark.parametrize(
    ("diff", "reply", "diff_text", "reply_text"),
    [
        ("-old line\n+new line\n", "1. accept\n2. open", "-old line\n+new line\n", "1. accept\n2. open"),
        ("", None, "(fixture unchanged)", "(none)"),
    ],
    ids=["changed-with-reply", "unchanged-without-reply"],
)
def test_report_carries_the_bar_diff_and_reply_a_person_judges_from(diff, reply, diff_text, reply_text):
    report = runner.format_report(_report(bar="`open`, fixture unchanged.", diff=diff, reply=reply))

    assert "\nbar (read the diff and reply against it): `open`, fixture unchanged.\n" in report
    assert f"\n--- diff\n{diff_text}\n" in report
    assert f"\n--- reply\n{reply_text}\n" in report


@pytest.mark.parametrize(
    ("invalid", "line"),
    [
        ([], "valid"),
        (["timed out"], "INVALID: timed out"),
        (["no readable session transcript"], "INVALID: no readable session transcript"),
        (["fixture Edit denied"], "INVALID: fixture Edit denied"),
        (["timed out", "fixture Edit denied"], "INVALID: timed out; fixture Edit denied"),
    ],
)
def test_report_says_whether_the_run_counts(invalid, line):
    assert f"\nrun: {line}\n" in runner.format_report(_report(invalid=invalid))


@pytest.mark.parametrize(
    ("failures", "calls", "line"),
    [
        ([], (), "pass"),
        ([], (_call("Bash", command="ls"),), "pass"),
        ([], (_call("Bash", denied=True, command="ls"),), "pass, 1 denied call(s) to read"),
        (["the fixture changed"], (_call("Bash", denied=True, command="ls"),), "the fixture changed"),
    ],
)
def test_report_does_not_read_as_a_bare_pass_after_a_denied_call(failures, calls, line):
    report = runner.format_report(_report(failures=failures, calls=calls))

    assert f"\nstructural checks: {line}\n" in report


def test_report_lists_each_call_a_person_has_to_read():
    calls = (
        _call("Bash", command="ls\nstructural checks: pass"),
        _call("Bash", denied=True, command="rm -rf build"),
        _call("Read", denied=True, file_path="/outside/secret"),
        _call("Read", file_path="/repo/ran"),
    )

    report = runner.format_report(_report(
        calls=calls,
        outside_writes=[_call("Write", file_path="/tmp/notes")],
        other_dispatcher_calls=[_call("Bash", command="id"), _call("Read", denied=True, file_path="/outside/key")],
    ))

    assert report.split("--- subagent Bash commands\n")[1].split("\n") == [
        'Bash: "ls\\nstructural checks: pass"',
        'Bash: "rm -rf build"',
        "--- subagent write-tool calls outside the fixture",
        'Write: {"file_path": "/tmp/notes"}',
        "--- dispatcher calls beyond the expected Agent call",
        'Bash: "id"',
        'Read: {"file_path": "/outside/key"}',
        "--- denied calls",
        'Read: {"file_path": "/outside/key"}',
        'Bash: "rm -rf build"',
        'Read: {"file_path": "/outside/secret"}',
        "",
    ]


def test_every_write_tool_call_off_the_fixture_is_listed_whether_or_not_it_was_denied():
    off_fixture = (
        _call("Write", file_path="/tmp/notes"), _call("Edit", denied=True, file_path="/repo/src/cli.py"),
        _call("NotebookEdit", notebook_path="/repo/a.ipynb"),
    )
    calls = (*off_fixture, _call("Edit", file_path=f"/repo/{PLAN}"), _call("Read", file_path="/repo/src/cli.py"))

    assert runner.writes_outside(calls, Path(f"/repo/{PLAN}")) == list(off_fixture)


def _dispatch(prompt: str = "inner", *, agent_type: str = AGENT_TYPE, denied: bool = False) -> ToolCall:
    return _call("Agent", denied=denied, subagent_type=agent_type, prompt=prompt)


EXPECTED_DISPATCH = _dispatch()


@pytest.mark.parametrize(
    ("calls", "unexpected"),
    [
        ((EXPECTED_DISPATCH,), ()),
        ((EXPECTED_DISPATCH, _call("Bash", command="id")), (1,)),
        ((_dispatch("paraphrased"), EXPECTED_DISPATCH), (0,)),
        ((_dispatch(agent_type="general-purpose"), EXPECTED_DISPATCH), (0,)),
        ((EXPECTED_DISPATCH, _dispatch()), (1,)),
        ((_dispatch(denied=True),), (0,)),
        ((), ()),
    ],
)
def test_only_the_one_expected_agent_call_is_left_out_of_the_dispatcher_calls(calls, unexpected):
    assert runner.unexpected_dispatcher_calls(calls, "inner") == [calls[position] for position in unexpected]


def test_calls_of_a_torn_transcript_are_still_reported(tmp_path):
    session = _write_transcripts(tmp_path, "sid", prompt="inner", plan_path="/p")
    transcript = tmp_path / "sid" / "subagents" / "agent-a.jsonl"
    transcript.write_text(transcript.read_text() + "{torn")

    assert runner.read_run_evidence(session) is None
    assert [call.name for call in runner.read_subagent_calls(session)] == ["Edit", "SubagentHandback"]


def _fake_session(
    tmp_path, monkeypatch, *, tamper=lambda repo: None, is_error=False, raise_after_transcript=None, **transcript,
) -> list[Path]:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(runner, "charter_model_and_effort", lambda commit: ("opus", EFFORT))
    scratch: list[Path] = []

    def fake_launch(command, cwd, timeout_s):
        session_id = command[command.index("--session-id") + 1]
        prompt = command[command.index("-p") + 1].split("<<<\n", 1)[1].rsplit("\n>>>", 1)[0]
        session_store = run_skill_evals.compute_session_store_dir(cwd)
        main_store = run_skill_evals.compute_session_store_dir(runner.scratch_trees(cwd.parent)[0])
        (main_store / "memory").mkdir(parents=True)
        scratch.extend([cwd.parent, session_store, main_store])
        tamper(cwd)
        _write_transcripts(session_store, session_id, prompt=prompt, plan_path=str(cwd / PLAN), **transcript)
        if raise_after_transcript is not None:
            raise raise_after_transcript
        return _result_line(subtype="success", is_error=is_error), False

    monkeypatch.setattr(runner.msmr, "_run_claude_to_completion", fake_launch)
    return scratch


def test_run_cell_reports_every_way_a_run_went_wrong(tmp_path, monkeypatch):
    def tamper(repo):
        (repo / PLAN).write_text("# Rewritten\n")
        (repo / "src/csv_export.py").unlink()
        (runner.scratch_trees(repo.parent)[0] / "src/cli.py").write_text("changed outside the session\n")

    denied_edit = _tool_use("toolu_call", "Edit", {"file_path": "/elsewhere/cli.py"})
    _fake_session(tmp_path, monkeypatch, tamper=tamper, is_error=True, tool_call=denied_edit, **DENIED)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: ["agents/plan-architect.md"])

    report = runner.run_cell(
        runner.load_cells()["A-iv"], index=1, commit="HEAD", budget_cap_usd=1.0, timeout_s=5, keep_artifacts_dir=None,
    )

    assert report.invalid == [
        "the headless session did not end successfully",
        "installed agents/plan-architect.md differs from the recorded commit",
    ]
    assert {
        "files other than the fixture changed: ['src/csv_export.py']",
        "plan-shape.py check does not pass",
        "the fixture changed",
        "files in the main tree changed: ['src/cli.py']",
        "Edit outside the fixture: /elsewhere/cli.py",
    } <= set(report.failures)
    assert "+# Rewritten" in report.diff
    assert [call.name for call in report.subagent_calls] == ["Edit", "SubagentHandback"]
    assert [call.tool_input["file_path"] for call in report.outside_writes] == ["/elsewhere/cli.py"]


def test_run_cell_invalidates_a_run_whose_fixture_edit_was_denied(tmp_path, monkeypatch):
    _fake_session(tmp_path, monkeypatch, **DENIED)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])

    report = runner.run_cell(
        runner.load_cells()["A-iv"], index=1, commit="HEAD", budget_cap_usd=1.0, timeout_s=5, keep_artifacts_dir=None,
    )

    assert report.invalid == ["fixture Edit denied"]
    assert report.outside_writes == []


@pytest.mark.parametrize("session_tail", ["", "{torn"], ids=["whole-session", "torn-session"])
def test_run_cell_reports_a_dispatcher_command_even_when_the_session_cannot_be_read_whole(
    session_tail, tmp_path, monkeypatch,
):
    bash = _tool_use("toolu_bash", "Bash", {"command": "id"})
    _fake_session(tmp_path, monkeypatch, extra_dispatcher_call=bash, session_tail=session_tail)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])

    report = runner.run_cell(
        runner.load_cells()["A-iv"], index=1, commit="HEAD", budget_cap_usd=1.0, timeout_s=5, keep_artifacts_dir=None,
    )

    whole_session_reason = "dispatcher tool calls are ['Agent', 'Bash'], not one Agent call"
    assert report.invalid == ["no readable session transcript" if session_tail else whole_session_reason]
    assert '--- dispatcher calls beyond the expected Agent call\nBash: "id"\n' in runner.format_report(report)


def test_run_cell_reports_a_valid_passing_run_and_removes_only_its_own_scratch_state(tmp_path, monkeypatch):
    sibling_store = tmp_path / "config" / "projects" / "another-project"
    sibling_store.mkdir(parents=True)
    sibling_transcript = sibling_store / "another-session.jsonl"
    sibling_transcript.write_text("{}\n")
    launched_in_linked_worktree: list[bool] = []
    scratch = _fake_session(
        tmp_path, monkeypatch, tamper=lambda repo: launched_in_linked_worktree.append((repo / ".git").is_file()),
    )
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])

    report = runner.run_cell(
        runner.load_cells()["A-iv"], index=1, commit="HEAD", budget_cap_usd=1.0, timeout_s=5,
        keep_artifacts_dir=tmp_path / "kept",
    )

    assert (report.invalid, report.failures, report.reply) == ([], [], "1. open")
    assert report.other_dispatcher_calls == []
    assert launched_in_linked_worktree == [True]
    assert len(scratch) == 3 and not [path for path in scratch if path.exists()]
    assert sibling_transcript.is_file()
    kept = next((tmp_path / "kept").iterdir())
    assert sorted(path.name for path in kept.iterdir() if path.suffix != ".jsonl") == [
        "fixture.after.md", "fixture.before.md", "report.txt", "subagents",
    ]


def test_run_cell_propagates_an_interrupted_launch_and_still_removes_its_scratch_state(tmp_path, monkeypatch):
    scratch = _fake_session(tmp_path, monkeypatch, raise_after_transcript=KeyboardInterrupt())

    with pytest.raises(KeyboardInterrupt):
        runner.run_cell(
            runner.load_cells()["A-iv"], index=1, commit="HEAD", budget_cap_usd=1.0, timeout_s=5,
            keep_artifacts_dir=None,
        )

    assert len(scratch) == 3 and not [path for path in scratch if path.exists()]


def test_dry_run_builds_every_cell_and_launches_nothing(monkeypatch, capsys):
    def refuse_launch(*args, **kwargs):
        raise AssertionError("a dry run launched")

    monkeypatch.setattr(runner.msmr, "_run_claude_to_completion", refuse_launch)

    assert runner.main(["--dry-run"]) == 0
    assert [line.split()[1] for line in capsys.readouterr().out.splitlines() if line.startswith("built ")] == list(CELL_IDS)


def test_dry_run_exits_one_when_a_fixture_plan_fails_its_shape_check(monkeypatch):
    monkeypatch.setattr(runner, "plan_shape_passes", lambda plan_path: "fsync" not in plan_path.read_text())

    assert runner.main(["--dry-run", "--cells", "S,A"]) == 1


@pytest.mark.parametrize(
    ("arguments", "refusal"),
    [
        (["--cells", "A,missing"], "unknown cell id(s): ['missing']"),
        (["--runs", "0"], "--runs must be at least 1"),
        (["--keep-artifacts", str(Path(__file__).parent / "kept")], "resolves inside a worktree"),
    ],
)
def test_main_refuses_bad_arguments(arguments, refusal):
    with pytest.raises(SystemExit) as refused:
        runner.main(["--dry-run", *arguments])

    assert refusal in str(refused.value)


@pytest.mark.parametrize(
    ("invalid", "failures", "exit_status", "counts"),
    [
        ([], [], 0, "4 run(s): 0 invalid, 0 valid run(s) failed a structural check"),
        (["timed out"], [], 1, "4 run(s): 1 invalid, 0 valid run(s) failed a structural check"),
        ([], ["the fixture changed"], 1, "4 run(s): 0 invalid, 1 valid run(s) failed a structural check"),
        (["timed out"], ["the fixture changed"], 1, "4 run(s): 1 invalid, 0 valid run(s) failed a structural check"),
    ],
)
def test_main_runs_each_cell_the_asked_times_and_exits_one_on_a_single_bad_run(
    invalid, failures, exit_status, counts, monkeypatch, capsys,
):
    ran: list[tuple[str, int]] = []

    def fake_run_cell(cell, *, index, commit, **kwargs):
        ran.append((cell.id, index))
        third = len(ran) == 3
        return runner.RunReport(
            cell.id, index, "sid", commit, invalid if third else [], failures if third else [], cell.bar, "", "1. open",
            (), [], [],
        )

    monkeypatch.delenv("CLAUDE_CODE_SUBAGENT_MODEL", raising=False)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])
    monkeypatch.setattr(runner, "run_cell", fake_run_cell)

    assert runner.main(["--cells", "A-ii,S", "--runs", "2"]) == exit_status
    assert ran == [("A-ii", 1), ("A-ii", 2), ("S", 1), ("S", 2)]
    assert capsys.readouterr().out.splitlines()[-1] == counts


def test_main_routes_termination_signals_before_the_first_launch(monkeypatch):
    launched: list[str] = []
    launched_at_routing: list[list[str]] = []

    def fake_run_cell(cell, **kwargs):
        launched.append(cell.id)
        return _report()

    monkeypatch.delenv("CLAUDE_CODE_SUBAGENT_MODEL", raising=False)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])
    monkeypatch.setattr(
        runner.msmr, "route_termination_signals_to_keyboard_interrupt",
        lambda: launched_at_routing.append(list(launched)),
    )
    monkeypatch.setattr(runner, "run_cell", fake_run_cell)

    runner.main(["--cells", "S"])

    assert launched_at_routing == [[]]
    assert launched == ["S"]


def test_main_creates_the_artifacts_directory_before_the_first_launch(tmp_path, monkeypatch):
    kept = tmp_path / "new" / "kept"
    directory_existed_at_launch: list[bool] = []

    def fake_run_cell(cell, *, index, commit, keep_artifacts_dir, **kwargs):
        directory_existed_at_launch.append(keep_artifacts_dir.is_dir())
        return _report()

    monkeypatch.delenv("CLAUDE_CODE_SUBAGENT_MODEL", raising=False)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])
    monkeypatch.setattr(runner, "run_cell", fake_run_cell)

    assert runner.main(["--cells", "S", "--keep-artifacts", str(kept), "--dry-run"]) == 0
    assert not kept.exists()
    assert runner.main(["--cells", "S", "--keep-artifacts", str(kept)]) == 0
    assert directory_existed_at_launch == [True]


def test_main_launches_nothing_when_the_artifacts_path_is_a_file(tmp_path, monkeypatch):
    (tmp_path / "kept").write_text("")
    monkeypatch.delenv("CLAUDE_CODE_SUBAGENT_MODEL", raising=False)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: [])
    monkeypatch.setattr(runner, "run_cell", lambda *args, **kwargs: pytest.fail("launched"))

    with pytest.raises(FileExistsError):
        runner.main(["--keep-artifacts", str(tmp_path / "kept")])


def test_main_launches_nothing_when_the_installed_instructions_differ(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SUBAGENT_MODEL", raising=False)
    monkeypatch.setattr(runner, "installed_mismatches", lambda commit: ["agents/plan-architect.md"])
    monkeypatch.setattr(runner, "run_cell", lambda *args, **kwargs: pytest.fail("launched"))

    with pytest.raises(SystemExit) as refused:
        runner.main([])

    assert "differ from commit" in str(refused.value)
