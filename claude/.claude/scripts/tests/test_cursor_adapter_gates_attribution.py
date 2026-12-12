"""Attribution: a subagent's call is checked as the entries in its direct parent's active set (requirement 8)."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import CANARY_CONTENT, CLAUDE_DIR, TRAVERSAL_SESSION_ID, plant_traversal_canary

from ._cursor_gates_helpers import (
    ABSENT_TYPE,
    ACTIVE_SET_DIR,
    AGENT_TOOLS_TABLE,
    CODE_WRITER_TYPE,
    DELETE_CASES,
    ENTRY_FIELD_MAX_CHARS,
    ENTRY_ID_KEY,
    ENTRY_MALFORMED,
    ENTRY_MAX_BYTES,
    ENTRY_PUBLISH_FAILED,
    ENTRY_TYPE_KEY,
    GATE,
    GATE_ANY_RULE_SENTENCE,
    GATE_BOOTSTRAP_FAULT_TEXT,
    GATE_DENYING_TYPES_TEXT,
    GATE_MALFORMED_FAULT_TEXT,
    NO_PARENT_FLAG_TEXT,
    PARENT_ID,
    PERMISSIVE_TYPE,
    PLAN_WRITER_QUOTED,
    PLAN_WRITER_TYPE,
    REFERENCE_CALLS,
    REVIEW_ONLY_TYPE,
    ROOT_ID,
    RUNNING_SIBLING_TEXT,
    SET_NOT_A_DIRECTORY_REPORT_TEXT,
    STALE_ENTRY_HEADING_TEXT,
    STALE_ENTRY_SENTENCE_TEXT,
    SUBAGENT_ID_C5,
    UNATTRIBUTED_HEADING_TEXT,
    UNATTRIBUTED_TEXT,
    UNREADABLE_ENTRY_REPORT_TEXT,
    UNREADABLE_TEXT,
    WEB_TOOLS_TYPE,
    active_set_count_line,
    attribution_args,
    classify_args,
    clear_active_sets,
    decision,
    entry_file_name,
    gates_env,
    is_deny,
    keyed_stand_in,
    last_line,
    marked,
    plant_entry,
    read_entry,
    reason_core,
    reference_verdict,
    run_classify,
    run_start,
    run_stop,
    run_with_seams,
    set_dir,
    set_names,
    start_payload,
    started_runs,
    stop_payload,
    tool_call,
    twin_verdict,
    unattributed_count_line,
    workspace_repo,
    write_call,
)
from ._cursor_shim_helpers import SHIM_MODULE, _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    file_tool_payload,
    hook_args,
    load_adapter,
    read_log_lines,
    run_shim,
    shell_pre_payload,
    write_hook_script,
)

GATED_TOOLS = ("Write", "Delete", "Shell", "Task")
PASSING_TOOLS = ("Read", "Grep")
# The tool map's passthrough tools: its WebFetch and WebSearch entries, and a name under its `MCP:` prefix class.
PASSTHROUGH_TOOLS = ("MCP:fixture-tool", "WebFetch", "WebSearch")
# Entry files the reader must take as unreadable: each value fails the entry rule, so the call denies.
UNREADABLE_ENTRY_BYTES = {
    "not-json": b"{not json",
    "array": b"[]",
    "no-type": json.dumps({ENTRY_ID_KEY: "x"}).encode(),
    "empty-type": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: ""}).encode(),
    "no-id": json.dumps({ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    "empty-id": json.dumps({ENTRY_ID_KEY: "", ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    "number-type": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: 5}).encode(),
    "number-id": json.dumps({ENTRY_ID_KEY: 5, ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    # A planted file meets the grammar a publish does.
    "type-with-bidi-override": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: "plan\N{RIGHT-TO-LEFT OVERRIDE}writer"}).encode(),
    "id-with-bidi-override": json.dumps({ENTRY_ID_KEY: "x\N{RIGHT-TO-LEFT OVERRIDE}", ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    "type-over-the-cap": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: "a" * (ENTRY_FIELD_MAX_CHARS + 1)}).encode(),
}
# The entry-file inputs the beside-permissive rows run, one per reader branch: the bytes branch by its name and the open
# failure branch as `open-<errno>`. `read_marked_set` decides the set once, and the alone rows pin each other input.
BESIDE_PERMISSIVE_INPUTS = ["not-json", "open-EACCES"]
# Spelled out from the `tools:` line of claude/.claude/agents/staff-sdet.md and of comment-discipline-reviewer.md.
REVIEWER_PAIR_TABLE = {
    "staff-sdet": ["Read", "Grep", "Glob", "Bash", "Write"],
    "comment-discipline-reviewer": ["Read", "Grep", "Glob", "Write"],
}
# Recorded tables the shim's shape check must refuse: a table that is not an object, and a type mapped to a string, to a list
# holding a number and to an object.
MALFORMED_TABLES = {
    "list": [[PERMISSIVE_TYPE, "Write"]],
    "type-to-string": {PERMISSIVE_TYPE: "Write"},
    "tools-list-holding-a-number": {PERMISSIVE_TYPE: ["Write", 5]},
    "type-to-object": {PERMISSIVE_TYPE: {"tools": ["Write"]}},
}
# Names the reader skips: each holds a valid entry, yet the set reads as empty.
PATH_SHAPED_VALUES = [TRAVERSAL_SESSION_ID, "ends-in-newline\n", "holds/a-slash"]
PATH_SHAPED_IDS = ["traversal", "newline", "slash"]
SKIPPED_NAMES = {
    "trailing-newline": "a" * 64 + "\n",
    "uppercase": "A" * 64,
    "short": "a" * 63,
    "long": "a" * 65,
}
# The sentence an unreadable-set deny adds for a cause that can be transient.
TRANSIENT_RETRY_TEXT = "The cause can be transient: retry this call once"
# A table whose types each list one member of a gate tool class, and one type that lists neither class.
TOOL_CLASS_TABLE = {
    "edit-only": ["Edit"],
    "multiedit-only": ["MultiEdit"],
    "task-only": ["Task"],
    "agent-only": ["Agent"],
    "read-only": ["Read"],
}


def _passthrough_call(root: Path, tool: str) -> dict:
    """A preToolUse payload for a tool the adapter passes through under its Cursor name."""
    return {**tool_call(root, "Read"), "tool_name": tool, "tool_input": {"query": "x"}}


def _marked_verdict(env, tmp_path: Path, root: Path, tool: str, parent_id: str = PARENT_ID) -> dict:
    return decision(run_classify(env, tmp_path, marked(tool_call(root, tool), parent_id)))


def _keyed_hook_verdict(env, tmp_path: Path, root: Path, tool: str) -> dict:
    """A marked call through an agent-keyed stand-in that passes every type, so only the shim's own verdict can deny."""
    args = hook_args("PreToolUse", script=keyed_stand_in(tmp_path, ""))
    return decision(run_shim(env, marked(tool_call(root, tool)), args, cwd=_scratch(tmp_path)))


def _assert_unreadable_beside_permissive(tmp_path: Path, input_id: str, entry: str) -> None:
    """One readable `general-purpose` entry beside one unreadable entry, on the `classify` entry or an agent-keyed twin
    entry, each running a stand-in that touches a mark when it starts. The unreadable deny stays outside the union, so the
    gated calls deny and no run starts, and Read and Grep pass."""
    env = gates_env(tmp_path)
    root = _workspace(tmp_path)
    plant_entry(env, PERMISSIVE_TYPE, "readable")
    unreadable = "unreadable"
    seams = {}
    if input_id in UNREADABLE_ENTRY_BYTES:
        plant_entry(env, PERMISSIVE_TYPE, unreadable, raw=UNREADABLE_ENTRY_BYTES[input_id])
    else:
        plant_entry(env, PERMISSIVE_TYPE, unreadable)
        seams = {"read": {"errno": input_id.removeprefix("open-"), "only": entry_file_name(unreadable)}}
    stand_in = keyed_stand_in(tmp_path, "")
    args = classify_args(stand_in) if entry == "classify" else hook_args("PreToolUse", script=stand_in)
    for tool in ["Write", "Delete", "Shell", *PASSING_TOOLS]:
        output = decision(run_with_seams(env, tmp_path, marked(tool_call(root, tool)), args, seams))
        if tool in PASSING_TOOLS:
            assert output == {}, (tool, output)
        else:
            _assert_unreadable(output)
    assert started_runs(tmp_path) == []


def _assert_unattributed(output: dict) -> None:
    assert is_deny(output), output
    assert UNATTRIBUTED_TEXT in output["agent_message"]
    assert "outcome unattributed" in output["agent_message"]
    assert f'Recovery entry "{UNATTRIBUTED_HEADING_TEXT}"' in output["agent_message"]


def _assert_unreadable(output: dict) -> None:
    assert is_deny(output), output
    assert UNREADABLE_TEXT in output["agent_message"]
    assert "outcome active-set-unreadable" in output["agent_message"]
    assert f'Recovery entry "{STALE_ENTRY_HEADING_TEXT}"' in output["agent_message"]


def _assert_stale_install(output: dict) -> None:
    assert is_deny(output), output
    assert "outcome stale-install" in output["agent_message"]


def _adapter_report(env, removing: bool) -> list[str]:
    report = load_adapter().walk_active_sets(str(env.state_dir), removing=removing)
    return [*report.failures, *report.notes]


def _attribution_flags(env) -> list[str]:
    return load_adapter().attribution_log_lines(read_log_lines(env))


def _call_state(env) -> object:
    call = SHIM_MODULE.CallState()
    call.state_dir = str(env.state_dir)
    return call


class TestAgentAttribution:
    # --- the empty set ---

    @pytest.mark.parametrize("tool", GATED_TOOLS)
    def test_a_marked_call_with_no_entry_under_its_parent_denies_with_the_unattributed_text(
        self, tmp_path: Path, tool: str
    ) -> None:
        env = gates_env(tmp_path)
        _assert_unattributed(_marked_verdict(env, tmp_path, _workspace(tmp_path), tool))

    @pytest.mark.parametrize("tool", PASSTHROUGH_TOOLS)
    def test_a_marked_mcp_or_web_call_with_no_entry_denies_with_the_unattributed_text(self, tmp_path: Path, tool: str) -> None:
        env = gates_env(tmp_path)
        _assert_unattributed(decision(run_classify(env, tmp_path, marked(_passthrough_call(_workspace(tmp_path), tool)))))

    @pytest.mark.parametrize("tool", PASSTHROUGH_TOOLS)
    def test_a_restricted_entry_is_denied_an_mcp_or_web_tool_its_list_omits(self, tmp_path: Path, tool: str) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, CODE_WRITER_TYPE, SUBAGENT_ID_C5)
        output = decision(run_classify(env, tmp_path, marked(_passthrough_call(_workspace(tmp_path), tool))))
        assert is_deny(output)
        assert f'the tool "{tool}" {GATE_DENYING_TYPES_TEXT} "{CODE_WRITER_TYPE}"' in output["agent_message"]

    @pytest.mark.parametrize("tool", PASSTHROUGH_TOOLS)
    @pytest.mark.parametrize("agent_type", [WEB_TOOLS_TYPE, "no-tools-line"])
    def test_an_entry_whose_list_holds_the_tool_or_that_has_no_list_passes_it(
        self, tmp_path: Path, tool: str, agent_type: str
    ) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, agent_type, SUBAGENT_ID_C5)
        assert decision(run_classify(env, tmp_path, marked(_passthrough_call(_workspace(tmp_path), tool)))) == {}

    def test_a_bidi_override_in_a_marked_mcp_tool_name_reaches_the_deny_text_escaped(self, tmp_path: Path) -> None:
        """The tool name is the MCP server's own string, so only the gate's echo keeps the override out of the deny."""
        env = gates_env(tmp_path)
        plant_entry(env, CODE_WRITER_TYPE, SUBAGENT_ID_C5)
        tool = "MCP:fixture\N{RIGHT-TO-LEFT OVERRIDE}tool"

        output = decision(run_classify(env, tmp_path, marked(_passthrough_call(_workspace(tmp_path), tool))))

        assert is_deny(output)
        assert "\N{RIGHT-TO-LEFT OVERRIDE}" not in output["agent_message"]
        assert f'the tool {json.dumps(tool)} {GATE_DENYING_TYPES_TEXT} "{CODE_WRITER_TYPE}"' in output["agent_message"]

    @pytest.mark.parametrize("tool", PASSING_TOOLS)
    def test_a_marked_read_or_grep_with_no_entry_passes(self, tmp_path: Path, tool: str) -> None:
        env = gates_env(tmp_path)
        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), tool) == {}

    def test_an_unmapped_tool_takes_the_unknown_tool_deny_before_attribution(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        payload = marked({**tool_call(_workspace(tmp_path), "Read"), "tool_name": "NeverMappedTool"})
        output = decision(run_classify(env, tmp_path, payload))
        assert is_deny(output)
        assert "outcome unknown-tool" in output["agent_message"]

    def test_the_unattributed_text_tells_the_agent_to_retry_once_and_then_tell_the_engineer(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        text = _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write")["agent_message"]
        assert "Retry this call once, and if it is denied again, stop and tell the engineer in chat." in text

    # --- a restricted entry, a nested spawn and the main agent ---

    def test_a_marked_call_under_a_restricted_entry_is_checked_as_that_entry(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, SUBAGENT_ID_C5)
        root = _workspace(tmp_path)
        shell = _marked_verdict(env, tmp_path, root, "Shell")
        assert is_deny(shell)
        assert PLAN_WRITER_QUOTED in shell["agent_message"]
        assert STALE_ENTRY_HEADING_TEXT in shell["agent_message"]
        assert RUNNING_SIBLING_TEXT not in shell["agent_message"]
        assert _marked_verdict(env, tmp_path, root, "Read") == {}

    def test_a_workspace_agent_sharing_a_harness_agents_name_is_checked_against_the_recorded_table(
        self, tmp_path: Path
    ) -> None:
        """Catches a reader of these two workspace files only, not one of `~/.cursor/agents/` or of a git toplevel above a
        subdirectory `cwd`."""
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, SUBAGENT_ID_C5)
        root = _workspace(tmp_path)
        payload = marked({**tool_call(root, "Shell"), "cwd": str(root)})
        assert str(root) in payload["workspace_roots"]
        assert payload["cwd"] == str(root)
        control = decision(run_classify(env, tmp_path, payload))
        assert is_deny(control), control
        assert "the allowlist table does not permit the tool" in control["agent_message"]
        assert PLAN_WRITER_QUOTED in control["agent_message"]
        assert STALE_ENTRY_HEADING_TEXT in control["agent_message"]
        # With no `tools:` line, a reader that took either file would give the agent every tool.
        for agents_directory in (root / ".claude" / "agents", root / ".cursor" / "agents"):
            agents_directory.mkdir(parents=True)
            (agents_directory / f"{PLAN_WRITER_TYPE}.md").write_text(f"---\nname: {PLAN_WRITER_TYPE}\n---\n")

        shared_name = decision(run_classify(env, tmp_path, payload))

        assert shared_name == control

    def test_a_nested_childs_call_is_checked_under_its_direct_parents_set_not_the_roots(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "sibling", parent_id=ROOT_ID)
        _assert_unattributed(_marked_verdict(env, tmp_path, _workspace(tmp_path), "Write", parent_id=PARENT_ID))

    def test_an_unmarked_write_passes_beside_a_stale_restricted_entry_under_its_own_conversation(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        payload = write_call(root)
        plant_entry(env, PLAN_WRITER_TYPE, SUBAGENT_ID_C5, parent_id=payload["conversation_id"])
        assert decision(run_classify(env, tmp_path, payload)) == {}

    def test_a_restricted_childs_permitted_tool_and_the_allow_side_pass(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        assert decision(run_start(env, tmp_path, start_payload(root, CODE_WRITER_TYPE))) == {}
        assert _marked_verdict(env, tmp_path, root, "Write") == {}
        assert _marked_verdict(env, tmp_path, root, "Delete") == {}

    def test_a_type_the_table_does_not_hold_meets_no_limit(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, ABSENT_TYPE, SUBAGENT_ID_C5)
        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), "Shell") == {}

    def test_an_agent_with_no_tools_line_gets_every_tool(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, "no-tools-line", SUBAGENT_ID_C5)
        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), "Shell") == {}

    # --- a running sibling: the union, and the Agent class outside it ---

    def test_a_reviewer_without_bash_beside_a_reviewer_with_it_passes_a_shell_call(self, tmp_path: Path) -> None:
        """Parity with Claude Code for `/code-review`'s parallel reviewers: the gate takes the union of the set's lists."""
        env = gates_env(tmp_path, table=REVIEWER_PAIR_TABLE)
        root = _workspace(tmp_path)
        shell = marked(shell_pre_payload(root, "ls"))
        plant_entry(env, "comment-discipline-reviewer", "reviewer-without-bash")
        alone = decision(run_classify(env, tmp_path, shell))
        assert is_deny(alone), alone
        assert '"comment-discipline-reviewer"' in alone["agent_message"]
        clear_active_sets(env)
        plant_entry(env, "staff-sdet", "reviewer-with-bash")
        web_fetch = decision(run_classify(env, tmp_path, marked(_passthrough_call(root, "WebFetch"))))
        assert is_deny(web_fetch), web_fetch
        assert '"staff-sdet"' in web_fetch["agent_message"]
        plant_entry(env, "comment-discipline-reviewer", "reviewer-without-bash")

        pair = decision(run_classify(env, tmp_path, shell))

        assert pair == {}

    def test_a_task_call_beside_a_sibling_whose_type_lacks_agent_takes_the_running_sibling_sentence_and_a_one_type_set_does_not(
        self, tmp_path: Path
    ) -> None:
        """The one-type controls run in this test, so the absence assertions cannot pass on a sentence constant that no
        longer matches the shim's."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "general-purpose-sibling")
        assert _marked_verdict(env, tmp_path, root, "Task") == {}
        clear_active_sets(env)
        one_type_sets = []
        for plan_architect_ids in (("plan-architect-first",), ("plan-architect-first", "plan-architect-second")):
            clear_active_sets(env)
            for plan_architect_id in plan_architect_ids:
                plant_entry(env, PLAN_WRITER_TYPE, plan_architect_id)
            one_type_sets.append(_marked_verdict(env, tmp_path, root, "Task"))
        clear_active_sets(env)
        plant_entry(env, PERMISSIVE_TYPE, "general-purpose-sibling")
        plant_entry(env, PLAN_WRITER_TYPE, "plan-architect-sibling")

        task = _marked_verdict(env, tmp_path, root, "Task")

        assert is_deny(task), task
        assert PLAN_WRITER_QUOTED in task["agent_message"]
        assert f'"{PERMISSIVE_TYPE}"' not in task["agent_message"]
        assert GATE_ANY_RULE_SENTENCE in task["agent_message"]
        assert STALE_ENTRY_SENTENCE_TEXT in task["agent_message"]
        assert RUNNING_SIBLING_TEXT in task["agent_message"]
        assert _marked_verdict(env, tmp_path, root, "Shell") == {}
        for one_type in one_type_sets:
            assert is_deny(one_type), one_type
            assert PLAN_WRITER_QUOTED in one_type["agent_message"]
            assert STALE_ENTRY_SENTENCE_TEXT in one_type["agent_message"]
            assert RUNNING_SIBLING_TEXT not in one_type["agent_message"]

    @pytest.mark.parametrize("fault", ["bootstrap", "malformed"])
    def test_a_task_call_the_gate_denies_on_a_fault_carries_no_running_sibling_sentence(
        self, tmp_path: Path, fault: str
    ) -> None:
        """A fault deny names no type, so only the gate's Agent-class rule deny takes the running-sibling sentence. The set
        holds two distinct types, and the real gate's rule deny over it is the control that carries the sentence."""
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, SUBAGENT_ID_C5)
        plant_entry(env, PERMISSIVE_TYPE, "general-purpose-sibling")
        task_call = marked(tool_call(_workspace(tmp_path), "Task"))
        control = decision(run_classify(env, tmp_path, task_call))
        assert is_deny(control), control
        assert GATE_ANY_RULE_SENTENCE in control["agent_message"]
        assert RUNNING_SIBLING_TEXT in control["agent_message"]
        if fault == "bootstrap":
            # A copy with no hooks directory two levels above it cannot source _lib.sh.
            script = tmp_path / "scripts" / "cursor-adapter" / GATE.name
            script.parent.mkdir(parents=True)
            shutil.copy2(GATE, script)
            fault_text = GATE_BOOTSTRAP_FAULT_TEXT
        else:
            # The real gate on the payload with its entries emptied, a shape the shim never sends.
            script = write_hook_script(tmp_path / GATE.name, f"jq -c '.agents = []' | {shlex.quote(str(GATE))}\n")
            fault_text = GATE_MALFORMED_FAULT_TEXT

        task = decision(run_classify(env, tmp_path, task_call, script=script))

        assert is_deny(task), task
        assert fault_text in task["agent_message"]
        assert RUNNING_SIBLING_TEXT not in task["agent_message"]

    def test_explores_tools_list_denies_a_cursor_write_and_passes_a_read(self, tmp_path: Path) -> None:
        """`Explore` is the harness agent whose list holds no member of the Write class, so the class's deny side guards it."""
        # The table `install` records, so the row checks the list a Cursor install carries.
        explore_tools = load_adapter().agent_tools_table(str(CLAUDE_DIR / "agents"))["Explore"]
        assert not {"Write", "Edit", "MultiEdit"} & set(explore_tools), explore_tools
        env = gates_env(tmp_path, table={"Explore": explore_tools})
        plant_entry(env, "Explore", SUBAGENT_ID_C5)
        root = _workspace(tmp_path)

        write = _marked_verdict(env, tmp_path, root, "Write")

        assert is_deny(write), write
        assert '"Explore"' in write["agent_message"]
        assert _marked_verdict(env, tmp_path, root, "Read") == {}

    @pytest.mark.parametrize(
        "spelled_out",
        [
            REVIEWER_PAIR_TABLE,
            {name: AGENT_TOOLS_TABLE[name] for name in (REVIEW_ONLY_TYPE, PLAN_WRITER_TYPE, CODE_WRITER_TYPE)},
        ],
        ids=["reviewer-pair", "roster"],
    )
    def test_each_spelled_out_roster_list_matches_its_agent_files_tools_line(self, spelled_out: dict) -> None:
        """The rows plant these lists in place of the recorded table, so a `tools:` edit that leaves them behind fails here
        and not silently in every row that uses them."""
        recorded = load_adapter().agent_tools_table(str(CLAUDE_DIR / "agents"))
        for name, tools in spelled_out.items():
            assert sorted(tools) == sorted(recorded[name]), name

    @pytest.mark.parametrize(
        ("agent_type", "tool", "passes"),
        [
            ("edit-only", "Write", True),
            ("multiedit-only", "Write", True),
            ("read-only", "Write", False),
            ("task-only", "Task", True),
            ("agent-only", "Task", True),
            ("read-only", "Task", False),
        ],
    )
    def test_one_member_of_a_tool_class_in_the_list_passes_the_classs_cursor_tool(
        self, tmp_path: Path, agent_type: str, tool: str, passes: bool
    ) -> None:
        """Write, Edit and MultiEdit are one class, and so are Agent and Task. Cursor's Task maps to Agent."""
        env = gates_env(tmp_path, table=TOOL_CLASS_TABLE)
        plant_entry(env, agent_type, SUBAGENT_ID_C5)
        output = _marked_verdict(env, tmp_path, _workspace(tmp_path), tool)
        assert is_deny(output) is not passes, output

    # --- a stale install ---

    def test_a_record_without_the_table_denies_a_marked_call_as_a_stale_install(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path, table=None)
        plant_entry(env, CODE_WRITER_TYPE, SUBAGENT_ID_C5)
        _assert_stale_install(_marked_verdict(env, tmp_path, _workspace(tmp_path), "Write"))

    def test_an_install_from_before_attribution_denies_an_empty_sets_write_as_stale_and_passes_its_read(
        self, tmp_path: Path
    ) -> None:
        """Such an install publishes no entry, so every set is empty, and the unattributed text would misname the cause."""
        env = gates_env(tmp_path, table=None)
        root = _workspace(tmp_path)
        _assert_stale_install(_marked_verdict(env, tmp_path, root, "Write"))
        assert _marked_verdict(env, tmp_path, root, "Read") == {}

    @pytest.mark.parametrize("shape", list(MALFORMED_TABLES))
    def test_a_recorded_table_that_is_present_but_malformed_denies_a_marked_write_as_a_stale_install(
        self, tmp_path: Path, shape: str
    ) -> None:
        """Only the shim's own shape check yields the stale-install outcome, so it discriminates here. The gate's own fault on
        a malformed table is a different deny."""
        root = _workspace(tmp_path)
        control_dir = tmp_path / "control"
        control_dir.mkdir()
        control_env = gates_env(control_dir)
        plant_entry(control_env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        assert _marked_verdict(control_env, control_dir, root, "Write") == {}
        env = gates_env(tmp_path, table=MALFORMED_TABLES[shape])
        plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)

        _assert_stale_install(_marked_verdict(env, tmp_path, root, "Write"))

        clear_active_sets(env)
        assert _marked_verdict(env, tmp_path, root, "Read") == {}
        _assert_stale_install(_marked_verdict(env, tmp_path, root, "Write"))

    def test_a_recorded_table_that_is_an_empty_object_passes_a_marked_write_because_no_type_meets_a_limit(
        self, tmp_path: Path
    ) -> None:
        """The shape check accepts `{}`, and a type absent from the table meets no limit."""
        env = gates_env(tmp_path, table={})
        plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write") == {}

    def test_a_classify_entry_with_no_gate_script_denies_an_empty_sets_write_as_stale(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        output = decision(run_classify(env, tmp_path, marked(write_call(_workspace(tmp_path))), script=None))
        _assert_stale_install(output)

    def test_the_stale_install_verdict_comes_after_the_read_pass_and_before_the_unattributed_one(self) -> None:
        verdict = SHIM_MODULE.unattributed_verdict
        assert verdict(SimpleNamespace(cursor_tool="Read"), "", False) is None
        for unreadable_cause in ("", "malformed"):
            with pytest.raises(SHIM_MODULE.Refusal) as raised:
                verdict(SimpleNamespace(cursor_tool="Write"), unreadable_cause, False)
            assert raised.value.outcome == "stale-install"

    # --- the subagentStart fixture and its log ---

    def test_a_start_publishes_its_subagent_id_unchanged_under_its_own_conversation_id(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        assert decision(run_start(env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE))) == {}
        entry = read_entry(env, SUBAGENT_ID_C5)
        assert entry[ENTRY_ID_KEY] == SUBAGENT_ID_C5
        assert entry[ENTRY_TYPE_KEY] == PLAN_WRITER_TYPE
        assert not set_dir(env, ROOT_ID).exists()
        assert last_line(env)["entry"] == "added"

    def test_a_start_with_no_parent_agent_id_is_logged_and_reported(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        run_start(env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE, parent_agent_id=None))
        assert last_line(env)["out"] == "no-parent"
        assert any(NO_PARENT_FLAG_TEXT in flag for flag in _attribution_flags(env))

    @pytest.mark.parametrize("field", ["subagent_type", "subagent_id"])
    @pytest.mark.parametrize(("value", "drop"), [(None, True), (None, False), (5, False)], ids=["absent", "null", "number"])
    def test_a_start_whose_field_is_absent_null_or_a_number_is_refused_as_a_missing_key(
        self, tmp_path: Path, field: str, value: object, drop: bool
    ) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        payload = start_payload(root, PLAN_WRITER_TYPE)
        if drop:
            del payload[field]
        else:
            payload[field] = value
        run_start(env, tmp_path, payload)
        assert last_line(env)["out"] == "missing-key"
        assert set_names(env) == []
        assert any("(missing-key)" in flag for flag in _attribution_flags(env))
        _assert_unattributed(_marked_verdict(env, tmp_path, root, "Write"))

    @pytest.mark.parametrize("field", ["subagent_type", "subagent_id"])
    def test_a_start_whose_field_is_empty_logs_a_malformed_entry(self, tmp_path: Path, field: str) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        run_start(env, tmp_path, {**start_payload(root, PLAN_WRITER_TYPE), field: ""})
        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_MALFORMED, f"{field}:empty")
        assert "hostwalk" not in line
        assert set_names(env) == []
        assert any(f"({ENTRY_MALFORMED} {field}:empty)" in flag for flag in _attribution_flags(env))
        _assert_unattributed(_marked_verdict(env, tmp_path, root, "Write"))

    @pytest.mark.parametrize("field", ["subagent_type", "subagent_id"])
    @pytest.mark.parametrize(
        "value",
        [
            "a" * (ENTRY_FIELD_MAX_CHARS + 1),
            "has\nnewline",
            "has\x00nul",
            "has\x7fdel",
            "has\x9fc1",
            "has\N{RIGHT-TO-LEFT OVERRIDE}bidi-override",
            "has\N{LINE SEPARATOR}line-separator",
            "has\N{PARAGRAPH SEPARATOR}paragraph-separator",
            # U+E0041, a tag character: category Cf outside the BMP, the usual carrier of invisible text.
            "has\U000e0041astral-tag",
        ],
        ids=[
            "over-the-cap",
            "newline",
            "nul",
            "del",
            "c1-control",
            "bidi-override",
            "line-separator",
            "paragraph-separator",
            "astral-tag",
        ],
    )
    def test_a_start_whose_field_is_over_the_length_cap_or_holds_a_refused_character_is_malformed_by_grammar(
        self, tmp_path: Path, field: str, value: str
    ) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE))
        assert last_line(env)["entry"] == "added"
        clear_active_sets(env)

        run_start(env, tmp_path, {**start_payload(root, PLAN_WRITER_TYPE), field: value})

        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_MALFORMED, f"{field}:grammar")
        assert "hostwalk" not in line
        assert set_names(env) == []
        assert any(f"({ENTRY_MALFORMED} {field}:grammar)" in flag for flag in _attribution_flags(env))

    @pytest.mark.parametrize("value", ["has space", "has\N{NO-BREAK SPACE}no-break-space"], ids=["space", "no-break-space"])
    def test_a_value_holding_a_space_or_no_break_space_is_valid_because_a_built_in_type_may_hold_one(
        self, value: str
    ) -> None:
        """Space (0x20) and U+00A0 sit either side of the refused control ranges and are not Cf, Zl or Zp."""
        assert SHIM_MODULE.is_valid_entry_value(value)

    def test_a_start_whose_fields_are_at_the_length_cap_publishes_an_entry_within_the_size_cap(self, tmp_path: Path) -> None:
        """The widest entry a start can publish: the most characters, each the widest JSON escape the shim writes."""
        env = gates_env(tmp_path)
        widest = "\U0001f600" * ENTRY_FIELD_MAX_CHARS

        run_start(env, tmp_path, start_payload(_workspace(tmp_path), widest, widest))

        assert last_line(env)["entry"] == "added"
        written = (set_dir(env) / entry_file_name(widest)).stat().st_size
        assert written <= ENTRY_MAX_BYTES
        assert SHIM_MODULE.read_active_set(str(env.state_dir), PARENT_ID) == ([(widest, widest)], "")

    @pytest.mark.parametrize("field", ["subagent_type", "subagent_id"])
    def test_an_empty_field_beside_a_passing_siblings_entry_takes_the_masking_pass(self, tmp_path: Path, field: str) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "sibling")
        run_start(env, tmp_path, {**start_payload(root, REVIEW_ONLY_TYPE), field: ""})
        assert _marked_verdict(env, tmp_path, root, "Write") == {}

    # --- unreadable entries ---

    @pytest.mark.parametrize("case", list(UNREADABLE_ENTRY_BYTES))
    def test_the_entry_rule_rejects_each_unreadable_shape(self, case: str) -> None:
        assert SHIM_MODULE.parse_active_entry(UNREADABLE_ENTRY_BYTES[case]) is None

    def test_the_entry_rule_takes_an_entry_holding_both_keys(self) -> None:
        data = json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode()
        assert SHIM_MODULE.parse_active_entry(data) == (PERMISSIVE_TYPE, "x")

    @pytest.mark.parametrize("tool", [*GATED_TOOLS, *PASSING_TOOLS])
    def test_the_unreadable_verdict_denies_gated_tools_and_passes_read_and_grep(self, tool: str) -> None:
        facts = SimpleNamespace(cursor_tool=tool)
        if tool in PASSING_TOOLS:
            assert SHIM_MODULE.unattributed_verdict(facts, "malformed", True) is None
            return
        with pytest.raises(SHIM_MODULE.Refusal) as raised:
            SHIM_MODULE.unattributed_verdict(facts, "malformed", True)
        assert (raised.value.outcome, raised.value.cause) == ("active-set-unreadable", "malformed")

    def test_a_planted_entry_type_holding_a_bidi_override_reads_as_malformed_and_never_reaches_a_deny(
        self, tmp_path: Path
    ) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x", raw=UNREADABLE_ENTRY_BYTES["type-with-bidi-override"])

        assert SHIM_MODULE.read_active_set(str(env.state_dir), PARENT_ID) == ([], SHIM_MODULE.MALFORMED_ENTRY_CAUSE)
        output = _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write")
        _assert_unreadable(output)
        assert "\N{RIGHT-TO-LEFT OVERRIDE}" not in output["agent_message"]

    def test_an_unreadable_entry_denies_a_write_names_its_cause_and_passes_a_read(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x", raw=UNREADABLE_ENTRY_BYTES["not-json"])
        output = _marked_verdict(env, tmp_path, root, "Write")
        _assert_unreadable(output)
        assert "The cause is malformed." in output["agent_message"]
        assert TRANSIENT_RETRY_TEXT not in output["agent_message"]
        assert last_line(env)["cause"] == "malformed"
        assert _marked_verdict(env, tmp_path, root, "Read") == {}
        assert any(UNREADABLE_ENTRY_REPORT_TEXT in line for line in _adapter_report(env, removing=False))

    @pytest.mark.parametrize("input_id", BESIDE_PERMISSIVE_INPUTS)
    def test_an_unreadable_entry_beside_a_permissive_entry_denies_on_the_classify_entry_and_starts_no_run(
        self, tmp_path: Path, input_id: str
    ) -> None:
        _assert_unreadable_beside_permissive(tmp_path, input_id, "classify")

    @pytest.mark.parametrize("errno_name", ["EACCES", "EISDIR", "EMFILE"])
    def test_an_entry_open_that_fails_reads_as_unreadable_and_names_its_errno(self, tmp_path: Path, errno_name: str) -> None:
        """EMFILE is in the shim's transient set, so its deny also tells the agent to retry once."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x")
        payload = marked(write_call(root))
        output = decision(run_with_seams(env, tmp_path, payload, classify_args(), {"read": {"errno": errno_name}}))
        _assert_unreadable(output)
        assert f"The cause is {errno_name}." in output["agent_message"]
        assert (TRANSIENT_RETRY_TEXT in output["agent_message"]) is (errno_name == "EMFILE")
        assert last_line(env)["cause"] == errno_name

    def test_a_set_listing_that_fails_reads_as_unreadable(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x")
        payload = marked(write_call(_workspace(tmp_path)))
        _assert_unreadable(decision(run_with_seams(env, tmp_path, payload, classify_args(), {"list": "EACCES"})))

    def test_a_regular_file_in_place_of_the_set_denies_and_a_start_under_it_fails_to_publish(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        set_dir(env).parent.mkdir(parents=True)
        set_dir(env).write_text("not a directory\n")
        _assert_unreadable(_marked_verdict(env, tmp_path, root, "Write"))
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE))
        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_PUBLISH_FAILED, "ENOTDIR")

    @pytest.mark.parametrize("level", ["active-set", "set"])
    def test_a_linked_level_denies_a_write_and_passes_a_read(self, tmp_path: Path, level: str) -> None:
        """The entry behind the link permits every tool, so a reader that followed the link would pass the Write."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        assert _marked_verdict(env, tmp_path, root, "Write") == {}
        linked = env.state_dir / ACTIVE_SET_DIR if level == "active-set" else set_dir(env)
        target = tmp_path / "link-target"
        linked.rename(target)
        linked.symlink_to(target)

        output = _marked_verdict(env, tmp_path, root, "Write")

        _assert_unreadable(output)
        assert "The cause is ENOTDIR." in output["agent_message"]
        assert _marked_verdict(env, tmp_path, root, "Read") == {}

    @pytest.mark.parametrize("shape", ["symlink", "fifo"])
    def test_an_entry_that_is_a_link_or_a_fifo_denies_a_write_and_passes_a_read(self, tmp_path: Path, shape: str) -> None:
        """The link's target holds a permissive entry, and a FIFO blocks a reader that opens it without O_NONBLOCK."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        name = entry_file_name(SUBAGENT_ID_C5)
        if shape == "symlink":
            target = plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5, name="link-target")
            (set_dir(env) / name).symlink_to(target)
        else:
            set_dir(env).mkdir(parents=True, mode=0o700)
            os.mkfifo(set_dir(env) / name)

        _assert_unreadable(_marked_verdict(env, tmp_path, root, "Write"))
        assert _marked_verdict(env, tmp_path, root, "Read") == {}

    def test_an_entry_with_an_unknown_third_key_reads_as_that_entry(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "x", extra={"future_key": [1, 2]})
        output = _marked_verdict(env, tmp_path, _workspace(tmp_path), "Shell")
        assert is_deny(output)
        assert PLAN_WRITER_QUOTED in output["agent_message"]

    def test_an_entry_over_the_size_cap_reads_as_unreadable_and_one_at_the_cap_reads(self, tmp_path: Path) -> None:
        """Both entries are valid JSON padded with trailing blanks, so only their size differs."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        valid = json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode()
        at_the_cap = plant_entry(env, PERMISSIVE_TYPE, "x", raw=valid + b" " * (ENTRY_MAX_BYTES - len(valid)))
        assert at_the_cap.stat().st_size == ENTRY_MAX_BYTES
        assert _marked_verdict(env, tmp_path, root, "Write") == {}
        at_the_cap.write_bytes(valid + b" " * (ENTRY_MAX_BYTES + 1 - len(valid)))

        output = _marked_verdict(env, tmp_path, root, "Write")

        _assert_unreadable(output)
        assert "The cause is EFBIG." in output["agent_message"]
        assert _marked_verdict(env, tmp_path, root, "Read") == {}
        assert f"active set {set_dir(env)}: EFBIG" in _adapter_report(env, removing=False)

    def test_a_listing_that_raises_enoent_reads_as_the_empty_set(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x")
        payload = marked(write_call(_workspace(tmp_path)))
        _assert_unattributed(decision(run_with_seams(env, tmp_path, payload, classify_args(), {"list": "ENOENT"})))

    @pytest.mark.parametrize("case", list(SKIPPED_NAMES))
    def test_a_name_outside_the_digest_shape_is_skipped(self, tmp_path: Path, case: str) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "x", name=SKIPPED_NAMES[case])
        assert SHIM_MODULE.read_active_set(str(env.state_dir), PARENT_ID) == ([], "")

    def test_an_entry_under_its_digest_name_is_read(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "x")
        assert SHIM_MODULE.read_active_set(str(env.state_dir), PARENT_ID) == ([(PLAN_WRITER_TYPE, "x")], "")

    def test_a_set_holding_only_a_skipped_name_takes_the_unattributed_verdict(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "x", name=SKIPPED_NAMES["uppercase"])
        _assert_unattributed(_marked_verdict(env, tmp_path, _workspace(tmp_path), "Write"))

    # --- `status` counts ---

    def test_status_counts_a_sets_entries_and_reports_a_set_it_cannot_list_without_raising(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "a")
        plant_entry(env, CODE_WRITER_TYPE, "b")
        broken = set_dir(env, ROOT_ID)
        broken.write_text("not a directory\n")
        lines = _adapter_report(env, removing=False)
        assert active_set_count_line(PARENT_ID, 2) in lines
        assert f"active set {broken}: {SET_NOT_A_DIRECTORY_REPORT_TEXT}" in lines

    @pytest.mark.parametrize(("tool", "denied_count"), [("Write", 1), ("Read", 0)])
    def test_status_counts_a_marked_call_the_classify_entry_denied_as_unattributed(
        self, tmp_path: Path, tool: str, denied_count: int
    ) -> None:
        """A marked Write under an empty set is one unattributed deny. A marked Read passes, so it is none and the line is
        not printed."""
        env = gates_env(tmp_path)

        _marked_verdict(env, tmp_path, _workspace(tmp_path), tool)

        line = load_adapter().unattributed_deny_count_line(read_log_lines(env))
        assert line == (unattributed_count_line(denied_count, 0) if denied_count else None)

    # --- the masking limit ---

    @pytest.mark.parametrize("cause", ["no-start", ENTRY_PUBLISH_FAILED])
    def test_masking_a_restricted_subagents_missing_entry_beside_a_general_purpose_sibling(
        self, tmp_path: Path, cause: str
    ) -> None:
        """Requirement 8's masking limit: beside a `general-purpose` sibling, a review-only subagent with no entry of its own
        meets none of its type's twin bars, marker release included. The Task call covers the Agent class, which
        `gate-agent-tools.sh` keeps outside its union."""
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "general-purpose-sibling")
        if cause == ENTRY_PUBLISH_FAILED:
            start = start_payload(root, REVIEW_ONLY_TYPE)
            assert decision(run_with_seams(env, tmp_path, start, attribution_args("start"), {"create": "EACCES"})) == {}
            assert (last_line(env)["entry"], last_line(env)["cause"]) == (ENTRY_PUBLISH_FAILED, "EACCES")
        assert set_names(env) == [entry_file_name("general-purpose-sibling")]
        twin_calls = [REFERENCE_CALLS[call_id] for call_id in ("reviewer-tracked-write", "marker-write")]
        task = marked(tool_call(root, "Task"))
        for call in twin_calls:
            assert twin_verdict(env, tmp_path, root, call, marked_call=True) == {}, call.hook
        assert decision(run_classify(env, tmp_path, task)) == {}

        plant_entry(env, REVIEW_ONLY_TYPE, SUBAGENT_ID_C5)

        for call in twin_calls:
            reference, reason = reference_verdict(env, root, call, (REVIEW_ONLY_TYPE, SUBAGENT_ID_C5))
            assert reference == "deny", (call.hook, reason)
            output = twin_verdict(env, tmp_path, root, call, marked_call=True)
            assert is_deny(output), (call.hook, output)
            assert reason_core(reason) in output["agent_message"]
            assert f'"{REVIEW_ONLY_TYPE}"' in output["agent_message"]
        assert is_deny(decision(run_classify(env, tmp_path, task)))

    # --- path-shaped values ---

    @pytest.mark.parametrize("value", PATH_SHAPED_VALUES, ids=PATH_SHAPED_IDS)
    def test_a_path_shaped_subagent_value_is_published_and_removed_under_its_digest_name(
        self, tmp_path: Path, value: str
    ) -> None:
        env = gates_env(tmp_path)
        document = {ENTRY_ID_KEY: value, ENTRY_TYPE_KEY: value}
        assert SHIM_MODULE.publish_active_entry(str(env.state_dir), PARENT_ID, document) == ""
        assert set_names(env) == [entry_file_name(value)]
        assert read_entry(env, value) == document
        call = _call_state(env)
        SHIM_MODULE.run_subagent_stop(call, SimpleNamespace(session_id=PARENT_ID), {"parent_agent_id": PARENT_ID, **document})
        assert (call.entry, set_names(env)) == ("removed", [])

    def test_a_traversal_shaped_subagent_value_runs_end_to_end_as_data(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        value = TRAVERSAL_SESSION_ID
        run_start(env, tmp_path, start_payload(root, value, value))
        assert set_names(env) == [entry_file_name(value)]
        assert read_entry(env, value) == {ENTRY_ID_KEY: value, ENTRY_TYPE_KEY: value}
        run_stop(env, tmp_path, stop_payload(root, value, value))
        assert set_names(env) == []
        assert last_line(env)["entry"] == "removed"

    @pytest.mark.parametrize("value", PATH_SHAPED_VALUES, ids=PATH_SHAPED_IDS)
    def test_a_path_shaped_parent_id_fails_the_grammar_at_each_handler(self, tmp_path: Path, value: str) -> None:
        env = gates_env(tmp_path)
        with pytest.raises(SHIM_MODULE.Refusal) as raised:
            SHIM_MODULE.session_id_of(marked(write_call(_workspace(tmp_path)), parent_id=value))
        assert raised.value.outcome == "session-id-grammar"
        call = _call_state(env)
        payload = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE, conversation_id=value)
        SHIM_MODULE.run_subagent_start(call, payload, {}, 0.0)
        assert (call.entry, call.cause) == (ENTRY_MALFORMED, "conversation_id:grammar")
        assert not (env.state_dir / ACTIVE_SET_DIR).exists()

    def test_a_traversal_shaped_parent_id_builds_no_path_end_to_end(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        value = TRAVERSAL_SESSION_ID
        before = sorted(path.name for path in env.state_dir.iterdir())
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE, conversation_id=value))
        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_MALFORMED, "conversation_id:grammar")
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE, parent_agent_id=value))
        assert last_line(env)["out"] == "session-id-grammar"
        run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE, parent_id=value))
        assert last_line(env)["out"] == "session-id-grammar"
        output = decision(run_classify(env, tmp_path, marked(write_call(root), parent_id=value)))
        assert is_deny(output)
        assert "parent_agent_id" in output["agent_message"]
        after = sorted(path.name for path in env.state_dir.iterdir())
        assert set(after) - set(before) <= {"shim.log", "first-call"}
        assert not (env.state_dir / ACTIVE_SET_DIR).exists()

    def test_a_traversal_canary_at_each_reachable_site_stays_untouched(self, tmp_path: Path) -> None:
        """One `..` lands at `<state dir>/canary` from a parent id and at `<state dir>/active-set/canary` from an entry
        name. A publish under the first would add a file inside it, so it is a directory that must stay empty. A publish
        or a stop at the second would replace or remove a file, so it is a file under `<home>/.claude`, where
        `plant_traversal_canary` plants."""
        env = gates_env(tmp_path, config_under_home=True)
        root = _workspace(tmp_path)
        (env.state_dir / ACTIVE_SET_DIR).mkdir()
        parent_site = env.state_dir / ACTIVE_SET_DIR / TRAVERSAL_SESSION_ID
        parent_site.mkdir()
        state = env.state_dir.relative_to(env.home / ".claude")
        entry_site = plant_traversal_canary(env.home, f"{state}/{ACTIVE_SET_DIR}/canary")
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE, conversation_id=TRAVERSAL_SESSION_ID))
        run_start(env, tmp_path, start_payload(root, TRAVERSAL_SESSION_ID, TRAVERSAL_SESSION_ID))
        run_classify(env, tmp_path, marked(write_call(root), TRAVERSAL_SESSION_ID))
        run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE, TRAVERSAL_SESSION_ID, parent_id=TRAVERSAL_SESSION_ID))
        run_stop(env, tmp_path, stop_payload(root, TRAVERSAL_SESSION_ID, TRAVERSAL_SESSION_ID))
        _adapter_report(env, removing=False)
        _adapter_report(env, removing=True)
        assert list(parent_site.iterdir()) == []
        assert entry_site.read_text() == CANARY_CONTENT

    def test_a_grammar_valid_85_character_parent_id_names_its_set(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        parent = "p" * 85
        run_start(env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE, conversation_id=parent))
        assert set_names(env, parent) == [entry_file_name(SUBAGENT_ID_C5)]

    # --- the Delete quoting matrix through gate-agent-tools.sh ---

    @pytest.mark.parametrize("case_id", list(DELETE_CASES))
    def test_a_delete_is_denied_to_an_agent_without_bash_and_passed_to_one_with_it(self, tmp_path: Path, case_id: str) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        payload = marked(file_tool_payload(root, "Delete", str(root / DELETE_CASES[case_id])))
        plant_entry(env, PLAN_WRITER_TYPE, SUBAGENT_ID_C5)
        denied = decision(run_classify(env, tmp_path, payload))
        assert is_deny(denied)
        assert PLAN_WRITER_QUOTED in denied["agent_message"]
        plant_entry(env, CODE_WRITER_TYPE, SUBAGENT_ID_C5)
        assert decision(run_classify(env, tmp_path, payload)) == {}


class TestAgentKeyedHookVerdicts:
    """The shim's own verdicts in front of an agent-keyed hook, which starts only for a set it can check."""

    def test_a_marked_write_over_an_empty_set_denies_unattributed_and_starts_no_run(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        _assert_unattributed(_keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write"))
        assert started_runs(tmp_path) == []

    def test_a_marked_write_over_an_unreadable_entry_denies_and_starts_no_run(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x", raw=UNREADABLE_ENTRY_BYTES["not-json"])
        _assert_unreadable(_keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write"))
        assert started_runs(tmp_path) == []

    @pytest.mark.parametrize("input_id", BESIDE_PERMISSIVE_INPUTS)
    def test_an_unreadable_entry_beside_a_permissive_entry_denies_on_a_twin_entry_and_starts_no_run(
        self, tmp_path: Path, input_id: str
    ) -> None:
        _assert_unreadable_beside_permissive(tmp_path, input_id, "twin")

    @pytest.mark.parametrize("planted", [True, False], ids=["entry", "empty-set"])
    def test_a_record_without_the_table_denies_a_marked_write_as_a_stale_install(self, tmp_path: Path, planted: bool) -> None:
        env = gates_env(tmp_path, table=None)
        if planted:
            plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        _assert_stale_install(_keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write"))
        assert started_runs(tmp_path) == []

    def test_a_marked_write_over_a_permissive_entry_starts_one_run(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        assert _keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write") == {}
        assert len(started_runs(tmp_path)) == 1
