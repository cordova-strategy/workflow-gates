"""The adapter's own gates meet the `hooks/` gate invariants and run fail-closed."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, HOOKS_DIR, REPO_ROOT, _hook_class, build_path_without, skip_without_timeout_binary

from ._cursor_gates_helpers import (
    ADAPTER_DIR,
    AGENT_TOOLS_TABLE,
    ATTRIBUTE_START_LABEL,
    ATTRIBUTE_STOP_LABEL,
    GATE,
    GATE_ANY_RULE_SENTENCE,
    GATE_BOOTSTRAP_FAULT_TEXT,
    GATE_DENYING_TYPES_TEXT,
    GATE_EVERY_RULE_SENTENCE,
    GATE_JQ_UNAVAILABLE_TEXT,
    GATE_MALFORMED_FAULT_TEXT,
    NO_BASH_TYPE,
    PROCESS_TIMEOUT_SECONDS,
)

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import load_adapter, write_sh_script  # noqa: E402 (the import needs the sys.path entry above)

ADAPTER_GATES = (GATE,)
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


def _run_gate(gate: Path, stdin: bytes, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(gate)], input=stdin, capture_output=True, check=False, timeout=PROCESS_TIMEOUT_SECONDS, env=env)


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


class TestAdapterGateInvariants:
    def test_every_shell_script_of_the_adapter_is_a_gate_the_invariants_cover(self) -> None:
        """Every shell script in the adapter directory is a gate, so a new one fails here until `ADAPTER_GATES` lists it and
        the invariants below run on it."""
        assert {path.name for path in ADAPTER_DIR.glob("*.sh")} == {gate.name for gate in ADAPTER_GATES}

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    @pytest.mark.parametrize("case", list(MALFORMED_INPUTS))
    def test_malformed_input_denies(self, gate: Path, case: str) -> None:
        assert _is_deny_envelope(_run_gate(gate, MALFORMED_INPUTS[case]))

    @pytest.mark.parametrize("case", JQ_UNREADABLE_CASES)
    def test_an_unreadable_entry_list_or_table_denies_with_a_retry_once_way_out(self, case: str) -> None:
        reason = _deny_reason(_run_gate(GATE, MALFORMED_INPUTS[case]))
        assert GATE_MALFORMED_FAULT_TEXT in reason
        assert GATE_TRANSIENT_RETRY_TEXT in reason

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_a_deny_is_the_exit_zero_json_envelope_and_an_allow_prints_nothing(self, gate: Path) -> None:
        assert _is_deny_envelope(_run_gate(gate, json.dumps(VALID_PAYLOAD).encode()))
        allowed = _run_gate(gate, json.dumps({**VALID_PAYLOAD, "tool_name": "Read"}).encode())
        assert (allowed.returncode, allowed.stdout) == (0, b"")

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_jq_absent_denies_through_the_stderr_fallback(self, gate: Path, tmp_path: Path) -> None:
        """The PATH holds every utility but jq, so the deny comes from `_lib_emit_deny`'s fallback and not from the gate's
        bootstrap stub, which a PATH missing `dirname` would reach first."""
        farm = tmp_path / "path-without-jq"
        farm.mkdir()
        env = {**os.environ, "PATH": build_path_without("jq", farm)}
        result = _run_gate(gate, json.dumps({**VALID_PAYLOAD, "tool_name": "Read"}).encode(), env)
        assert result.returncode == 2
        assert GATE_JQ_UNAVAILABLE_TEXT in result.stderr.decode()
        assert GATE_BOOTSTRAP_FAULT_TEXT not in result.stderr.decode()

    @pytest.mark.timing
    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_a_hung_jq_denies_within_its_cap(self, gate: Path, tmp_path: Path) -> None:
        skip_without_timeout_binary()
        stubs = tmp_path / "stubs"
        stubs.mkdir()
        write_sh_script(stubs / "jq", "sleep 60\n")
        env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"}
        started = time.monotonic()
        result = _run_gate(gate, json.dumps({**VALID_PAYLOAD, "tool_name": "Read"}).encode(), env)
        assert time.monotonic() - started < HUNG_JQ_BOUND_SECONDS
        assert result.returncode == 2
        assert GATE_JQ_UNAVAILABLE_TEXT in result.stderr.decode()

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_a_below_floor_bash_denies(self, gate: Path, tmp_path: Path) -> None:
        """Raising the floor in a copied `_config.sh` past the running bash makes `_lib.sh` fail to source. The control run
        first shows the copied chain sources cleanly with the floor intact, so the deny cannot come from a copy defect."""
        gate_copy = tmp_path / "scripts" / "cursor-adapter" / gate.name
        hooks_copy = tmp_path / "hooks"
        gate_copy.parent.mkdir(parents=True)
        hooks_copy.mkdir()
        shutil.copy2(gate, gate_copy)
        for name in ("_lib.sh", "_config.sh"):
            shutil.copy2(HOOKS_DIR / name, hooks_copy / name)
        allowed_call = json.dumps({**VALID_PAYLOAD, "tool_name": "Read"}).encode()
        control = _run_gate(gate_copy, allowed_call)
        assert (control.returncode, control.stdout) == (0, b""), control.stderr
        floor_file = hooks_copy / "_config.sh"
        raised, replaced = re.subn(r"^_BASH_FLOOR_MAJOR=\d+$", "_BASH_FLOOR_MAJOR=99", floor_file.read_text(), flags=re.MULTILINE)
        assert replaced == 1
        floor_file.write_text(raised)
        result = _run_gate(gate_copy, allowed_call)
        assert result.returncode == 2 or _is_deny_envelope(result)
        assert GATE_BOOTSTRAP_FAULT_TEXT.encode() in result.stdout + result.stderr
        assert 'docs/hooks.md § "Gate deadlock recovery"'.encode() in result.stdout + result.stderr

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
        assert (result.returncode, result.stdout) == (0, b""), result.stderr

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

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_the_docs_tier_record_equals_the_gates_header(self, gate: Path) -> None:
        header = TIER_LINE.search(gate.read_text())
        assert header, f"{gate.name} has no tier line"
        assert f"- `{gate.name}`: `{header.group(1)}`." in DOC.read_text()

    @pytest.mark.parametrize("gate", ADAPTER_GATES, ids=lambda gate: gate.name)
    def test_the_gate_is_a_gate_class_hook(self, gate: Path) -> None:
        assert _hook_class(gate) == "gate"

    def test_every_generated_adapter_gate_entry_is_fail_closed(self) -> None:
        adapter = load_adapter()
        emitted = adapter.generate_entries(python_path="/p", registrations=[], listed_keys=set())
        gate_entries = [item for item in emitted if any(gate.name in item.entry["command"] for gate in ADAPTER_GATES)]
        assert [item.label for item in gate_entries] == ["classify"]
        assert all(item.fail_closed for item in gate_entries)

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
            assert item.entry["command"].endswith("printf '%s' '{}'; exit 0")
