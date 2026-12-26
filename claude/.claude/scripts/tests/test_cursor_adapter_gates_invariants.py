"""The adapter's own gates meet the `hooks/` gate invariants and run fail-closed."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, REPO_ROOT, _hook_class, build_path_without, skip_without_timeout_binary

from ._cursor_gates_helpers import (
    ADAPTER_DIR,
    AGENT_TOOLS_TABLE,
    ATTRIBUTE_START_LABEL,
    ATTRIBUTE_STOP_LABEL,
    CREDENTIAL_DETECTION_CONTEXT,
    CREDENTIAL_EXPOSURE_FAULT_TEXT,
    CREDENTIAL_EXPOSURE_GATE,
    CREDENTIAL_GREP_LABEL,
    CREDENTIAL_MCP_LABEL,
    CREDENTIAL_OUTPUT_FAULT_LINE,
    CREDENTIAL_OUTPUT_GATE,
    CREDENTIAL_OUTPUT_LABEL,
    CREDENTIAL_READ_LABEL,
    CREDENTIAL_SHELL_LABEL,
    FAKE_CREDENTIAL,
    GATE,
    GATE_ANY_RULE_SENTENCE,
    GATE_BOOTSTRAP_FAULT_TEXT,
    GATE_DENYING_TYPES_TEXT,
    GATE_EVERY_RULE_SENTENCE,
    GATE_JQ_UNAVAILABLE_TEXT,
    GATE_MALFORMED_FAULT_TEXT,
    NO_BASH_TYPE,
    POST_CALL_ALLOW,
    PRE_CALL_ALLOW,
    SELF_PROTECTION_GATE,
    SELF_PROTECTION_LABEL,
    gate_payload,
    grep_gate_payload,
    mcp_result_text,
    post_gate_payload,
    read_gate_payload,
    reason_core,
    run_under_empty_home,
    shell_gate_payload,
)
from ._cursor_install_helpers import COMMAND_GROUP_CLOSER, INFORMATIONAL_COMMAND_TAIL
from ._cursor_permissions_helpers import (
    FAULT_TEXT,
    FIXTURE_DENY_COMMAND,
    FIXTURE_NEAR_MISS,
    PERMISSIONS_GATE,
    PERMISSIONS_LABEL,
    PERMISSIONS_LIB_NAME,
    copy_gate_beside_hooks,
    run_under_fixture_home,
)

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import load_adapter, write_sh_script  # noqa: E402 (the import needs the sys.path entry above)

DOC = REPO_ROOT / "docs" / "cursor-adapter.md"
TIER_LINE = re.compile(r"^# tier-threat-model: (.+)$", re.MULTILINE)
# `_lib_jq` caps each jq call at 5 seconds (`_lib.sh`), so a hung jq ends well inside this bound.
HUNG_JQ_BOUND_SECONDS = 20
VALID_PAYLOAD = {
    "tool_name": "Bash",
    "tool_input": {"command": "ls"},
    "agents": [{"agent_type": NO_BASH_TYPE, "agent_id": "a"}],
    "agent_tools": {NO_BASH_TYPE: AGENT_TOOLS_TABLE[NO_BASH_TYPE]},
}
MALFORMED_INPUTS = {
    "empty": b"",
    "not-json": b"{not json",
    "array": b"[]",
    "no-agents": json.dumps({"tool_name": "Bash"}).encode(),
    "empty-agents": json.dumps({**VALID_PAYLOAD, "agents": []}).encode(),
    "table-not-an-object": json.dumps({**VALID_PAYLOAD, "agent_tools": []}).encode(),
    "type-not-a-string": json.dumps({**VALID_PAYLOAD, "agents": [{"agent_type": 5, "agent_id": "a"}]}).encode(),
    # The bad value sits under a type the call's entries do not name, which the gate must still refuse.
    "tools-list-holding-a-number": json.dumps(
        {**VALID_PAYLOAD, "agent_tools": {NO_BASH_TYPE: AGENT_TOOLS_TABLE[NO_BASH_TYPE], "other": ["Bash", 5]}}
    ).encode(),
    "type-mapped-to-an-object": json.dumps(
        {**VALID_PAYLOAD, "agent_tools": {NO_BASH_TYPE: AGENT_TOOLS_TABLE[NO_BASH_TYPE], "other": {"k": "Bash"}}}
    ).encode(),
}
# The inputs that parse as a tool call and fail the gate's own read of `agents` and `agent_tools`.
JQ_UNREADABLE_CASES = [
    "no-agents",
    "empty-agents",
    "table-not-an-object",
    "type-not-a-string",
    "tools-list-holding-a-number",
    "type-mapped-to-an-object",
]
GATE_TRANSIENT_RETRY_TEXT = "retry this call once, and if it is denied again, stop and tell the engineer in chat."
# A path the self-protection payloads name, which holds no protected path of the table's own.
WORKSPACE_TARGET = "/work/project/src/file.txt"
PROJECT_ROOT = "/work/project"


@dataclass(frozen=True)
class GateEntry:
    """One entry of an adapter gate: its label, script, Cursor event and matcher, the payloads that exercise it, and the
    verdict of each. A pre-call entry that fails denies, and `gate-credential-output.sh`'s two entries are informational."""

    label: str
    script: Path
    event: str
    matcher: str | None
    fail_closed: bool
    allow: Callable[[Path], dict]
    # What the script prints for its trigger: a deny or ask envelope's decision, or the output's hookSpecificOutput key.
    trigger: Callable[[Path], dict]
    verdict_key: str
    # Each malformed case differs from `allow` in exactly one field the entry reads. The value is a function of `allow`.
    malformed: dict[str, Callable[[dict], object]]
    # The deny text a malformed case takes, or None when the entry's malformed rows assert only a deny envelope.
    fault_text: str | None


def _replace(payload: dict, path: tuple[str, ...], value: object) -> dict:
    """A copy of `payload` with the nested key `path` set to `value`."""
    copied = json.loads(json.dumps(payload))
    holder = copied
    for key in path[:-1]:
        holder = holder[key]
    holder[path[-1]] = value
    return copied


def _without(payload: dict, path: tuple[str, ...]) -> dict:
    copied = json.loads(json.dumps(payload))
    holder = copied
    for key in path[:-1]:
        holder = holder[key]
    del holder[path[-1]]
    return copied


def _self_protection_world(tmp_path: Path) -> tuple[dict, str]:
    """A protected-paths object over paths that exist under `tmp_path`, and one path inside the first directory."""
    directory = tmp_path / "protected-dir"
    file = tmp_path / "protected-file.json"
    directory.mkdir(exist_ok=True)
    file.write_text("{}")
    return {"directories": [str(directory)], "files": [str(file)]}, str(directory / "member.txt")


def _self_protection_payload(target: str, protected: dict) -> dict:
    cursor = {"hook_event_name": "preToolUse", "tool_name": "Write", "tool_input": {"file_path": target}}
    return gate_payload(cursor, "Write", {"file_path": target}, protected_paths=protected)


def _self_protection_allow(tmp_path: Path) -> dict:
    protected, _ = _self_protection_world(tmp_path)
    return _self_protection_payload(WORKSPACE_TARGET, protected)


def _self_protection_trigger(tmp_path: Path) -> dict:
    protected, inside = _self_protection_world(tmp_path)
    return _self_protection_payload(inside, protected)


def _grep_allow(_: Path) -> dict:
    return grep_gate_payload({"path": f"{PROJECT_ROOT}/src"}, [PROJECT_ROOT])


ENTRIES = (
    GateEntry(
        "classify",
        GATE,
        "preToolUse",
        None,
        True,
        lambda _: {**VALID_PAYLOAD, "tool_name": "Read"},
        lambda _: VALID_PAYLOAD,
        "permissionDecision",
        {},
        None,
    ),
    GateEntry(
        SELF_PROTECTION_LABEL,
        SELF_PROTECTION_GATE,
        "preToolUse",
        "^(Write|Delete)$",
        True,
        _self_protection_allow,
        _self_protection_trigger,
        "permissionDecision",
        {
            "claude-tool-input-not-an-object": lambda payload: _replace(payload, ("tool_input",), "x"),
            "cursor-tool-input-not-an-object": lambda payload: _replace(payload, ("cursor", "tool_input"), "x"),
        },
        None,
    ),
    GateEntry(
        CREDENTIAL_READ_LABEL,
        CREDENTIAL_EXPOSURE_GATE,
        "beforeReadFile",
        None,
        True,
        lambda _: read_gate_payload("clean text"),
        lambda _: read_gate_payload(f"token {FAKE_CREDENTIAL}"),
        "permissionDecision",
        {
            "content-absent": lambda payload: _without(payload, ("cursor", "content")),
            "content-not-a-string": lambda payload: _replace(payload, ("cursor", "content"), 5),
        },
        CREDENTIAL_EXPOSURE_FAULT_TEXT,
    ),
    GateEntry(
        CREDENTIAL_SHELL_LABEL,
        CREDENTIAL_EXPOSURE_GATE,
        "preToolUse",
        "^Shell$",
        True,
        lambda _: shell_gate_payload("ls -la"),
        lambda _: shell_gate_payload("env"),
        "permissionDecision",
        {"tool-input-not-an-object": lambda payload: _replace(payload, ("tool_input",), "x")},
        CREDENTIAL_EXPOSURE_FAULT_TEXT,
    ),
    GateEntry(
        CREDENTIAL_GREP_LABEL,
        CREDENTIAL_EXPOSURE_GATE,
        "preToolUse",
        "^Grep$",
        True,
        _grep_allow,
        lambda _: grep_gate_payload({"glob": "**/.env", "path": f"{PROJECT_ROOT}/src"}, [PROJECT_ROOT]),
        "permissionDecision",
        {"tool-input-not-an-object": lambda payload: _replace(payload, ("tool_input",), "x")},
        CREDENTIAL_EXPOSURE_FAULT_TEXT,
    ),
    GateEntry(
        PERMISSIONS_LABEL,
        PERMISSIONS_GATE,
        "preToolUse",
        "^Shell$",
        True,
        lambda _: shell_gate_payload(FIXTURE_NEAR_MISS),
        lambda _: shell_gate_payload(FIXTURE_DENY_COMMAND),
        "permissionDecision",
        {
            "command-not-a-string": lambda payload: _replace(payload, ("tool_input", "command"), 5),
            "claude-tool-input-not-an-object": lambda payload: _replace(payload, ("tool_input",), "x"),
            "cursor-not-an-object": lambda payload: _replace(payload, ("cursor",), "x"),
        },
        FAULT_TEXT,
    ),
    GateEntry(
        CREDENTIAL_MCP_LABEL,
        CREDENTIAL_OUTPUT_GATE,
        "postToolUse",
        "MCP:",
        False,
        lambda _: post_gate_payload("MCP:server-tool", mcp_result_text("clean")),
        lambda _: post_gate_payload("MCP:server-tool", mcp_result_text(FAKE_CREDENTIAL)),
        "updatedToolOutput",
        {},
        None,
    ),
    GateEntry(
        CREDENTIAL_OUTPUT_LABEL,
        CREDENTIAL_OUTPUT_GATE,
        "postToolUse",
        "Shell|Grep",
        False,
        lambda _: post_gate_payload("Shell", "clean text"),
        lambda _: post_gate_payload("Shell", f"token {FAKE_CREDENTIAL}"),
        "additionalContext",
        {},
        None,
    ),
)
PRE_CALL_ENTRIES = tuple(entry for entry in ENTRIES if entry.fail_closed)
ADAPTER_GATES = tuple(dict.fromkeys(entry.script for entry in ENTRIES))
GATE_CLASS_SCRIPTS = tuple(script for script in ADAPTER_GATES if script != CREDENTIAL_OUTPUT_GATE)
# One entry of each script, the one whose allow payload the script-level rows run.
FIRST_ENTRY_OF = {script: next(entry for entry in ENTRIES if entry.script == script) for script in ADAPTER_GATES}
# The tier line each gate-class script's header carries, spelled out here and not read from the header. The output script
# is informational and carries none.
EXPECTED_TIERS = {
    "gate-agent-tools.sh": "cooperative, untrusted-input",
    "gate-self-protection.sh": "cooperative, untrusted-input",
    "gate-credential-exposure.sh": "cooperative, untrusted-input, irreversible",
    "gate-settings-permissions.sh": "cooperative, untrusted-input, irreversible",
}
# Every gate entry's (label, script, event, Cursor matcher, fail-closed), by equality. Only the output script's two
# postToolUse entries are informational, and each preToolUse matcher is anchored.
EXPECTED_GATE_ENTRIES = {
    ("classify", "gate-agent-tools.sh", "preToolUse", None, True),
    ("self-protection", "gate-self-protection.sh", "preToolUse", "^(Write|Delete)$", True),
    ("credential-read", "gate-credential-exposure.sh", "beforeReadFile", None, True),
    ("credential-shell", "gate-credential-exposure.sh", "preToolUse", "^Shell$", True),
    ("credential-grep", "gate-credential-exposure.sh", "preToolUse", "^Grep$", True),
    ("permissions-deny", "gate-settings-permissions.sh", "preToolUse", "^Shell$", True),
    ("credential-mcp", "gate-credential-output.sh", "postToolUse", "MCP:", False),
    ("credential-output", "gate-credential-output.sh", "postToolUse", "Shell|Grep", False),
}
# The names each gate matcher selects when Cursor applies it as an unanchored search, from the tools a gate names and one
# `MCP:` name per word a matcher holds.
SELECTION_NAMES = (
    "Write",
    "Delete",
    "Read",
    "Grep",
    "Shell",
    "MCP:WriteFile",
    "MCP:DeleteIssue",
    "MCP:ReadFile",
    "MCP:GrepTool",
    "MCP:ShellRunner",
)
EXPECTED_SELECTION = {
    "^(Write|Delete)$": {"Write", "Delete"},
    "^Shell$": {"Shell"},
    "^Grep$": {"Grep"},
    "MCP:": {"MCP:WriteFile", "MCP:DeleteIssue", "MCP:ReadFile", "MCP:GrepTool", "MCP:ShellRunner"},
    "Shell|Grep": {"Shell", "Grep", "MCP:GrepTool", "MCP:ShellRunner"},
}


def _run_gate(gate: Path, stdin: bytes, env: dict | None = None) -> subprocess.CompletedProcess:
    # The settings gate reads `$HOME/.claude/settings.json`, so it alone runs under a home that holds one. Its name keys the
    # choice, so the below-floor row's copy of it gets the same home.
    if gate.name == PERMISSIONS_GATE.name:
        return run_under_fixture_home(gate, stdin, env)
    return run_under_empty_home(gate, stdin, env)


def _run_entry(entry: GateEntry, payload: object, env: dict | None = None) -> subprocess.CompletedProcess:
    return _run_gate(entry.script, payload if isinstance(payload, bytes) else json.dumps(payload).encode(), env)


def _is_deny_envelope(result: subprocess.CompletedProcess) -> bool:
    if result.returncode != 0 or not result.stdout.strip():
        return False
    output = json.loads(result.stdout)["hookSpecificOutput"]
    return output["hookEventName"] == "PreToolUse" and output["permissionDecision"] == "deny"


def _deny_reason(result: subprocess.CompletedProcess) -> str:
    assert _is_deny_envelope(result), (result.returncode, result.stdout, result.stderr)
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]


def _gate_payload(tool_name: str, table: dict) -> bytes:
    """A gate payload with one entry per table type, each type's id its own name."""
    agents = [{"agent_type": agent_type, "agent_id": agent_type} for agent_type in table]
    return json.dumps({"tool_name": tool_name, "tool_input": {}, "agents": agents, "agent_tools": table}).encode()


def _allow_of(entry: GateEntry) -> tuple[int, bytes]:
    return POST_CALL_ALLOW if entry.event == "postToolUse" else PRE_CALL_ALLOW


def _script_entry_id(entry: GateEntry) -> str:
    return entry.label


class TestAdapterGateInvariants:
    def test_every_shell_script_of_the_adapter_is_a_gate_the_invariants_cover(self) -> None:
        """Every shell script in the adapter directory is a gate, so a new one fails here until `ENTRIES` lists it and the
        invariants below run on it."""
        assert {path.name for path in ADAPTER_DIR.glob("*.sh")} == {gate.name for gate in ADAPTER_GATES}

    @pytest.mark.parametrize("entry", ENTRIES, ids=_script_entry_id)
    def test_a_valid_allow_payload_gives_the_entrys_exact_allow_and_runs_first(self, entry: GateEntry, tmp_path: Path) -> None:
        result = _run_entry(entry, entry.allow(tmp_path))
        assert (result.returncode, result.stdout) == _allow_of(entry), result.stderr

    @pytest.mark.parametrize("entry", PRE_CALL_ENTRIES, ids=_script_entry_id)
    @pytest.mark.parametrize("case", ["empty", "not-json", "array"])
    def test_malformed_input_denies(self, entry: GateEntry, case: str) -> None:
        assert _is_deny_envelope(_run_entry(entry, MALFORMED_INPUTS[case]))

    @pytest.mark.parametrize(
        "entry, case",
        [(entry, case) for entry in ENTRIES for case in entry.malformed],
        ids=lambda value: value if isinstance(value, str) else value.label,
    )
    def test_each_entrys_malformed_case_denies_with_the_scripts_fault_text(
        self, entry: GateEntry, case: str, tmp_path: Path
    ) -> None:
        result = _run_entry(entry, entry.malformed[case](entry.allow(tmp_path)))
        assert _is_deny_envelope(result), (result.returncode, result.stdout, result.stderr)
        if entry.fault_text is not None:
            assert reason_core(_deny_reason(result)) == entry.fault_text

    @pytest.mark.parametrize("case", JQ_UNREADABLE_CASES)
    def test_an_unreadable_entry_list_or_table_denies_with_a_retry_once_way_out(self, case: str) -> None:
        reason = _deny_reason(_run_gate(GATE, MALFORMED_INPUTS[case]))
        assert GATE_MALFORMED_FAULT_TEXT in reason
        assert GATE_TRANSIENT_RETRY_TEXT in reason

    @pytest.mark.parametrize("entry", ENTRIES, ids=_script_entry_id)
    def test_a_trigger_payload_gets_the_entrys_verdict_as_the_documented_envelope(self, entry: GateEntry, tmp_path: Path) -> None:
        result = _run_entry(entry, entry.trigger(tmp_path))
        assert result.returncode == 0, result.stderr
        output = json.loads(result.stdout)["hookSpecificOutput"]
        expected_name = "PostToolUse" if entry.event == "postToolUse" else "PreToolUse"
        assert output["hookEventName"] == expected_name
        assert entry.verdict_key in output
        if entry.label == SELF_PROTECTION_LABEL:
            assert output["permissionDecision"] == "ask"
        elif entry.event != "postToolUse":
            assert output["permissionDecision"] == "deny"
        if entry.label == CREDENTIAL_OUTPUT_LABEL:
            assert output["additionalContext"] == CREDENTIAL_DETECTION_CONTEXT

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_jq_absent_takes_the_scripts_fault_outcome(self, gate: Path, tmp_path: Path) -> None:
        """The PATH holds every utility but jq, so a gate-class script's deny comes from `_lib_emit_deny`'s fallback and not
        from the bootstrap stub, which a PATH missing `dirname` would reach first."""
        farm = tmp_path / "path-without-jq"
        farm.mkdir()
        entry = FIRST_ENTRY_OF[gate]
        env = {**os.environ, "PATH": build_path_without("jq", farm)}
        result = _run_entry(entry, entry.allow(tmp_path), env)
        if gate == CREDENTIAL_OUTPUT_GATE:
            assert (result.returncode, result.stdout, result.stderr.decode().strip()) == (1, b"", CREDENTIAL_OUTPUT_FAULT_LINE)
            return
        assert result.returncode == 2
        assert GATE_JQ_UNAVAILABLE_TEXT in result.stderr.decode()
        assert GATE_BOOTSTRAP_FAULT_TEXT not in result.stderr.decode()

    @pytest.mark.timing
    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_a_hung_jq_takes_the_scripts_fault_outcome_within_its_cap(self, gate: Path, tmp_path: Path) -> None:
        skip_without_timeout_binary()
        stubs = tmp_path / "stubs"
        stubs.mkdir()
        write_sh_script(stubs / "jq", "sleep 60\n")
        env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"}
        entry = FIRST_ENTRY_OF[gate]
        started = time.monotonic()
        result = _run_entry(entry, entry.allow(tmp_path), env)
        assert time.monotonic() - started < HUNG_JQ_BOUND_SECONDS
        if gate == CREDENTIAL_OUTPUT_GATE:
            assert (result.returncode, result.stdout, result.stderr.decode().strip()) == (1, b"", CREDENTIAL_OUTPUT_FAULT_LINE)
            return
        assert result.returncode == 2
        assert GATE_JQ_UNAVAILABLE_TEXT in result.stderr.decode()

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_a_below_floor_bash_takes_the_scripts_fault_outcome(self, gate: Path, tmp_path: Path) -> None:
        """Raising the floor in a copied `_config.sh` past the running bash makes `_lib.sh` fail to source. The control run
        first shows the copied chain sources cleanly with the floor intact, so the fault cannot come from a copy defect."""
        gate_copy, hooks_copy = copy_gate_beside_hooks(gate, tmp_path, (PERMISSIONS_LIB_NAME,))
        entry = FIRST_ENTRY_OF[gate]
        allowed_call = json.dumps(entry.allow(tmp_path)).encode()
        control = _run_gate(gate_copy, allowed_call)
        assert (control.returncode, control.stdout) == _allow_of(entry), control.stderr
        floor_file = hooks_copy / "_config.sh"
        raised, replaced = re.subn(r"^_BASH_FLOOR_MAJOR=\d+$", "_BASH_FLOOR_MAJOR=99", floor_file.read_text(), flags=re.MULTILINE)
        assert replaced == 1
        floor_file.write_text(raised)
        result = _run_gate(gate_copy, allowed_call)
        if gate == CREDENTIAL_OUTPUT_GATE:
            assert (result.returncode, result.stdout, result.stderr.decode().strip()) == (1, b"", CREDENTIAL_OUTPUT_FAULT_LINE)
            return
        assert result.returncode == 2 or _is_deny_envelope(result)
        assert GATE_BOOTSTRAP_FAULT_TEXT.encode() in result.stdout + result.stderr
        assert 'docs/hooks.md § "Gate deadlock recovery"'.encode() in result.stdout + result.stderr

    @pytest.mark.parametrize("entry", PRE_CALL_ENTRIES, ids=_script_entry_id)
    def test_a_deny_is_the_exit_zero_json_envelope_and_an_allow_prints_nothing(self, entry: GateEntry, tmp_path: Path) -> None:
        if entry.label != SELF_PROTECTION_LABEL:
            assert _is_deny_envelope(_run_entry(entry, entry.trigger(tmp_path)))
        allowed = _run_entry(entry, entry.allow(tmp_path))
        assert (allowed.returncode, allowed.stdout) == PRE_CALL_ALLOW

    def test_a_tool_name_holding_a_quote_reaches_the_deny_text_json_quoted(self) -> None:
        tool_name = 'MCP:server"with a quote'
        result = _run_gate(GATE, json.dumps({**VALID_PAYLOAD, "tool_name": tool_name}).encode())
        assert _is_deny_envelope(result)
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        assert f"the tool {json.dumps(tool_name)} {GATE_DENYING_TYPES_TEXT}" in reason

    def test_a_type_holding_a_quote_and_a_backslash_reaches_the_deny_text_as_one_json_string(self) -> None:
        agent_type = 'x", "plan-architect\\y'
        reason = _deny_reason(_run_gate(GATE, _gate_payload("Bash", {agent_type: ["Read"]})))
        assert f"{GATE_DENYING_TYPES_TEXT} {json.dumps(agent_type)} of this conversation" in reason

    @pytest.mark.parametrize("field", ["tool_name", "agent_type"])
    def test_a_bidi_override_in_a_tool_name_or_a_type_reaches_the_deny_text_escaped(self, field: str) -> None:
        override = "\N{RIGHT-TO-LEFT OVERRIDE}"
        tool_name = f"MCP:server{override}name" if field == "tool_name" else "Bash"
        agent_type = f"type{override}name" if field == "agent_type" else NO_BASH_TYPE
        reason = _deny_reason(_run_gate(GATE, _gate_payload(tool_name, {agent_type: AGENT_TOOLS_TABLE[NO_BASH_TYPE]})))
        assert override not in reason
        assert "\\u202e" in reason

    # --- the rule matrix, on the gate's own stdin ---

    @pytest.mark.parametrize("tool_name", ["Agent", "Task"])
    def test_a_set_whose_every_type_permits_the_agent_class_passes_its_call(self, tool_name: str) -> None:
        table = {"agent-lister": ["Read", "Agent"], "task-lister": ["Read", "Task"]}
        result = _run_gate(GATE, _gate_payload(tool_name, table))
        assert (result.returncode, result.stdout) == PRE_CALL_ALLOW, result.stderr

    def test_a_null_list_type_beside_a_restricted_one_denies_a_task_call_naming_only_the_restricted_type(self) -> None:
        reason = _deny_reason(_run_gate(GATE, _gate_payload("Task", {"no-tools-line": None, "reader": ["Read"]})))
        assert f'{GATE_DENYING_TYPES_TEXT} "reader" of this conversation' in reason
        assert '"no-tools-line"' not in reason
        assert GATE_ANY_RULE_SENTENCE in reason
        assert GATE_EVERY_RULE_SENTENCE not in reason

    def test_a_tool_no_type_in_the_set_permits_denies_with_the_every_rule_sentence(self) -> None:
        reason = _deny_reason(_run_gate(GATE, _gate_payload("Bash", {"alpha-reader": ["Read"], "zeta-reader": ["Read"]})))
        assert f'{GATE_DENYING_TYPES_TEXT} "alpha-reader", "zeta-reader" of this conversation' in reason
        assert GATE_EVERY_RULE_SENTENCE in reason
        assert GATE_ANY_RULE_SENTENCE not in reason

    # --- the record and the classes ---

    @pytest.mark.parametrize("gate", GATE_CLASS_SCRIPTS, ids=lambda gate: gate.name)
    def test_the_docs_tier_record_equals_the_gates_header_and_the_expected_literal(self, gate: Path) -> None:
        header = TIER_LINE.search(gate.read_text())
        assert header, f"{gate.name} has no tier line"
        assert header.group(1) == EXPECTED_TIERS[gate.name]
        assert f"- `{gate.name}`: `{header.group(1)}`." in DOC.read_text()

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_the_hook_class_is_gate_except_for_the_informational_output_script(self, gate: Path) -> None:
        assert _hook_class(gate) == ("informational" if gate == CREDENTIAL_OUTPUT_GATE else "gate")

    def test_every_generated_adapter_gate_entry_matches_the_expected_set_by_equality(self) -> None:
        adapter = load_adapter()
        emitted = adapter.generate_entries(python_path="/p", registrations=[], listed_keys=set())
        seen = set()
        for item in emitted:
            script = adapter.parse_command(item.entry["command"]).argument_value("--script")
            if script is not None and os.path.basename(script) in {gate.name for gate in ADAPTER_GATES}:
                assert item.fail_closed == ("failClosed" in item.entry)
                seen.add((item.label, os.path.basename(script), item.event, item.entry.get("matcher"), item.fail_closed))
        assert seen == EXPECTED_GATE_ENTRIES
        assert {(entry.label, entry.script.name, entry.event, entry.matcher, entry.fail_closed) for entry in ENTRIES} == seen

    def test_each_gate_matcher_selects_exactly_the_literal_names_as_cursor_applies_it(self) -> None:
        adapter = load_adapter()
        emitted = adapter.generate_entries(python_path="/p", registrations=[], listed_keys=set())
        gate_names = {gate.name for gate in ADAPTER_GATES}
        matchers = set()
        for item in emitted:
            script = adapter.parse_command(item.entry["command"]).argument_value("--script")
            if script is not None and os.path.basename(script) in gate_names and "matcher" in item.entry:
                matchers.add(item.entry["matcher"])
        assert matchers == set(EXPECTED_SELECTION)
        for matcher in matchers:
            assert {name for name in SELECTION_NAMES if re.search(matcher, name)} == EXPECTED_SELECTION[matcher], matcher

    def test_the_attribution_entries_are_informational(self) -> None:
        """A failed start or stop leaves its subagent's calls to the unattributed verdict, which denies."""
        adapter = load_adapter()
        emitted = adapter.generate_entries(python_path="/p", registrations=[], listed_keys=set())
        attribution = [item for item in emitted if item.label in (ATTRIBUTE_START_LABEL, ATTRIBUTE_STOP_LABEL)]
        assert [item.event for item in attribution] == ["subagentStart", "subagentStop"]
        for item in attribution:
            assert not item.fail_closed
            assert "failClosed" not in item.entry
            assert "--fail-open" in item.entry["command"]
            assert item.entry["command"].endswith(f"{INFORMATIONAL_COMMAND_TAIL}{COMMAND_GROUP_CLOSER}")

    def test_the_credential_output_entries_are_informational_and_fail_open(self) -> None:
        adapter = load_adapter()
        emitted = adapter.generate_entries(python_path="/p", registrations=[], listed_keys=set())
        output_items = [item for item in emitted if item.label in (CREDENTIAL_MCP_LABEL, CREDENTIAL_OUTPUT_LABEL)]
        assert [item.event for item in output_items] == ["postToolUse", "postToolUse"]
        for item in output_items:
            assert not item.fail_closed
            assert "failClosed" not in item.entry
            assert "--fail-open" in item.entry["command"]
