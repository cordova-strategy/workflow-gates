"""hook-shim.py's `gate` mode: the keys it adds, the branches it shares with `hook` mode, its faults and its filters."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR

from ._cursor_gates_helpers import (
    CREDENTIAL_EXPOSURE_GATE,
    CREDENTIAL_GREP_LABEL,
    CREDENTIAL_MCP_LABEL,
    CREDENTIAL_OUTPUT_GATE,
    CREDENTIAL_OUTPUT_LABEL,
    CREDENTIAL_SHELL_LABEL,
    FAKE_CREDENTIAL,
    HOOKS_LIBRARY_FILES,
    OUTCOME_ASK,
    OUTCOME_ASK_IN_CHAT,
    OUTCOME_CONTEXT,
    OUTCOME_EXIT_NONZERO,
    OUTCOME_EXIT_TWO,
    OUTCOME_HOOK_OUTPUT_CAP,
    OUTCOME_NON_JSON,
    OUTCOME_OK,
    OUTCOME_SCRIPT_MISSING,
    OUTCOME_SCRIPT_NOT_EXECUTABLE,
    OUTCOME_SIGNAL,
    OUTCOME_TIMEOUT,
    OUTCOME_UNKNOWN_FIELD,
    PROTECTED_ADAPTER_FILES,
    SELF_PROTECTION_GATE,
    SELF_PROTECTION_LABEL,
    expected_protected_paths,
    gates_env,
    is_deny,
    mcp_result_text,
    post_spec,
    recording_gate,
)
from ._cursor_shim_helpers import SHIM_MODULE, _pin_prefix, _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    ShimEnv,
    build_spec,
    file_tool_payload,
    hook_args,
    load_adapter,
    read_log_lines,
    recorded_tool_paths_without_wrapper,
    run_audited,
    run_shim,
    shell_pre_payload,
    shim_json,
    shim_process_env,
    write_hook_script,
)

EVENT_CLAUDE_EVENT = {
    "preToolUse": "PreToolUse",
    "beforeShellExecution": "PreToolUse",
    "beforeReadFile": "PreToolUse",
    "postToolUse": "PostToolUse",
}
# The field size the large-field rows send.
LARGE_FIELD_CHARACTERS = 1_400_000
ASK_DOCUMENT = '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"why"}}'


def install_protected_paths(env: ShimEnv) -> dict:
    """Creates the user-level protected paths under the env's home and returns the list the self-protection gate guards."""
    cursor = env.home / ".cursor"
    script_dir = env.home / ".claude" / "scripts" / "cursor-adapter"
    script_dir.mkdir(parents=True)
    (cursor / "hooks.json").write_text("{}")
    for name in PROTECTED_ADAPTER_FILES:
        (script_dir / name).write_text("{}")
    hooks_dir = env.home / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    for name in HOOKS_LIBRARY_FILES:
        (hooks_dir / name).write_text("")
    return expected_protected_paths(env)


def run_gate(
    env: ShimEnv,
    tmp_path: Path,
    payload: object,
    script: Path,
    *,
    label: str = "test-gate",
    event: str = "preToolUse",
    fail_closed: bool | None = None,
    deadline: int = 10,
) -> subprocess.CompletedProcess:
    """Runs the shim in `gate` mode for a Cursor `event`. A postToolUse entry is informational unless a row says otherwise."""
    closed = event != "postToolUse" if fail_closed is None else fail_closed
    args = hook_args(EVENT_CLAUDE_EVENT[event], mode="gate", script=script, label=label, fail_closed=closed, deadline=deadline)
    data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return run_shim(env, data, args, cwd=_scratch(tmp_path))


EVENT_PAYLOADS = {
    "preToolUse": lambda root: file_tool_payload(root, "Write", str(root / "src" / "new.txt"), content="x"),
    "beforeShellExecution": lambda root: build_spec("shell_before_execution", root).cursor,
    "beforeReadFile": lambda root: build_spec("read_before_file", root).cursor,
    "postToolUse": lambda root: build_spec("shell_post", root).cursor,
}


def large_row(env: ShimEnv, root: Path, row_id: str, filler: str) -> tuple[str, dict, dict, str]:
    """(Cursor event, Cursor payload, the gate-stdin values expected at each key path, ceiling kind) of one class of large
    field: a file's content, a command or a tool's output that a gate reads, plus Write's content."""
    prefix = _pin_prefix(env, root)
    if row_id == "write-content":
        write = file_tool_payload(root, "Write", str(root / "src" / "big.txt"), content=filler)
        return "preToolUse", write, {("tool_input", "content"): filler}, "double"
    if row_id.startswith("shell-"):
        _, event, form = row_id.split("-")
        command = (prefix if form == "prefixed" else "") + filler
        if event == "preToolUse":
            payload = shell_pre_payload(root, command)
        else:
            payload = {**build_spec("shell_before_execution", root).cursor, "command": command}
        return event, payload, {("tool_input", "command"): filler}, "double"
    if row_id == "read-content":
        return "beforeReadFile", {**build_spec("read_before_file", root).cursor, "content": filler}, {}, "single"
    # The `tool_response` the translation gives each form: text stays text, JSON text of an object decodes to the object, and
    # JSON text of a string stays that text.
    form = row_id.removeprefix("post-")
    outputs = {
        "text": filler,
        "object": json.dumps({"k": filler}, ensure_ascii=False),
        "string": json.dumps(filler, ensure_ascii=False),
    }
    responses = {"text": filler, "object": {"k": filler}, "string": outputs["string"]}
    payload = {**build_spec("shell_post", root).cursor, "tool_output": outputs[form]}
    return "postToolUse", payload, {("tool_response",): responses[form]}, "double"


LARGE_ROW_IDS = [
    "write-content",
    "shell-preToolUse-plain",
    "shell-preToolUse-prefixed",
    "shell-beforeShellExecution-plain",
    "shell-beforeShellExecution-prefixed",
    "read-content",
    "post-text",
    "post-object",
    "post-string",
]


class TestGateMode:
    @pytest.mark.parametrize("event", list(EVENT_PAYLOADS))
    def test_the_cursor_and_protected_paths_keys_reach_the_gate_on_each_gate_event(self, tmp_path: Path, event: str) -> None:
        env = gates_env(tmp_path)
        protected = install_protected_paths(env)
        payload = EVENT_PAYLOADS[event](_workspace(tmp_path))
        script, saved = recording_gate(tmp_path)
        result = run_gate(env, tmp_path, payload, script, event=event)
        assert result.returncode == 0, result.stderr
        seen = json.loads(saved.read_text())
        assert seen["cursor"] == payload
        assert seen["protected_paths"] == protected

    def test_the_shims_stowed_adapter_directory_equals_the_adapters(self) -> None:
        assert SHIM_MODULE.STOWED_ADAPTER_RELATIVE_DIR == load_adapter().STOW_ADAPTER_RELATIVE_DIR

    @pytest.mark.parametrize("order", ["project-then-proj", "proj-then-project"])
    def test_a_workspace_root_that_is_not_absolute_reaches_the_gate_unchanged_in_either_order(
        self, tmp_path: Path, order: str
    ) -> None:
        """The case table's `proj` rows run the script directly, so this row is what fails a shim that hands the gate its
        canonical roots, which drop a root that is not absolute and so turn the fail-closed root deny off."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        payload = file_tool_payload(root, "Grep", str(root / "src"), target_key="path")
        payload["workspace_roots"] = [str(root), "proj"] if order == "project-then-proj" else ["proj", str(root)]
        script, saved = recording_gate(tmp_path)
        assert run_gate(env, tmp_path, payload, script).returncode == 0
        assert json.loads(saved.read_text())["cursor"] == payload

    def test_a_payload_that_holds_the_shims_own_keys_reaches_the_gate_with_the_shims_values(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        protected = install_protected_paths(env)
        payload = EVENT_PAYLOADS["preToolUse"](_workspace(tmp_path))
        payload["tool_input"]["cursor"] = {"fake": True}
        payload["tool_input"]["protected_paths"] = {"fake": True}
        script, saved = recording_gate(tmp_path)
        assert run_gate(env, tmp_path, payload, script).returncode == 0
        seen = json.loads(saved.read_text())
        assert seen["cursor"] == payload
        assert seen["protected_paths"] == protected

    @pytest.mark.parametrize("event", ["preToolUse", "beforeShellExecution"])
    @pytest.mark.parametrize("prefixed", [True, False])
    def test_a_shell_command_reaches_the_gate_stripped_of_the_pin_prefix(
        self, tmp_path: Path, event: str, prefixed: bool
    ) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        sent = (_pin_prefix(env, root) if prefixed else "") + "echo hello"
        payload = shell_pre_payload(root, sent)
        if event == "beforeShellExecution":
            payload = {**build_spec("shell_before_execution", root).cursor, "command": sent}
        script, saved = recording_gate(tmp_path)
        assert run_gate(env, tmp_path, payload, script, event=event).returncode == 0
        assert json.loads(saved.read_text())["tool_input"]["command"] == "echo hello"

    def test_a_gate_call_with_no_script_is_refused(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        args = hook_args("PreToolUse", mode="gate")
        result = run_shim(env, shell_pre_payload(_workspace(tmp_path), "ls"), args, cwd=_scratch(tmp_path))
        assert (result.returncode, result.stdout) == (1, b"")

    @pytest.mark.parametrize("event", ["beforeShellExecution", "preToolUse"])
    def test_an_ask_is_cursors_ask_on_before_shell_execution_and_the_ask_in_chat_deny_elsewhere(
        self, tmp_path: Path, event: str
    ) -> None:
        env = gates_env(tmp_path)
        script, _ = recording_gate(tmp_path, ASK_DOCUMENT)
        root = _workspace(tmp_path)
        payload = shell_pre_payload(root, "ls")
        if event == "beforeShellExecution":
            payload = build_spec("shell_before_execution", root).cursor
        output = shim_json(run_gate(env, tmp_path, payload, script, event=event))
        if event == "beforeShellExecution":
            assert output["permission"] == "ask"
            assert read_log_lines(env)[-1]["out"] == OUTCOME_ASK
        else:
            assert is_deny(output)
            assert "asks for the engineer's approval" in output["agent_message"]
            assert read_log_lines(env)[-1]["out"] == OUTCOME_ASK_IN_CHAT

    # --- the branches `gate` shares with `hook` ---

    def test_a_payload_whose_event_differs_from_the_claude_event_is_skipped(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        script, saved = recording_gate(tmp_path)
        args = hook_args("PostToolUse", mode="gate", script=script, label="test-gate")
        payload = shell_pre_payload(_workspace(tmp_path), "ls")
        assert shim_json(run_shim(env, payload, args, cwd=_scratch(tmp_path))) == {}
        assert not saved.exists()

    def test_a_tool_kind_outside_absent_mapped_and_mcp_is_skipped(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        script, saved = recording_gate(tmp_path)
        payload = shell_pre_payload(_workspace(tmp_path), "ls")
        payload["tool_name"] = "BrandNewTool"
        assert shim_json(run_gate(env, tmp_path, payload, script)) == {}
        assert not saved.exists()

    def test_a_write_on_an_existing_file_reaches_the_gate_named_write(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        existing = root / "src" / "existing.txt"
        existing.write_text("old")
        script, saved = recording_gate(tmp_path)
        run_gate(env, tmp_path, file_tool_payload(root, "Write", str(existing), content="new"), script)
        assert json.loads(saved.read_text())["tool_name"] == "Write"

    def test_a_record_with_no_wrapper_is_refused_as_hook_mode_refuses_it(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path, tool_paths=recorded_tool_paths_without_wrapper())
        script, saved = recording_gate(tmp_path)
        output = shim_json(run_gate(env, tmp_path, shell_pre_payload(_workspace(tmp_path), "ls"), script))
        assert is_deny(output)
        assert "outcome install-record" in output["agent_message"]
        assert not saved.exists()

    # --- faults: each logs its outcome, denies on a pre-call entry and prints `{}` on a postToolUse one ---

    FAULT_BODIES = {
        "exit-1": ("cat > /dev/null\nexit 1\n", OUTCOME_EXIT_NONZERO),
        "exit-126": ("cat > /dev/null\nexit 126\n", OUTCOME_EXIT_NONZERO),
        "exit-127": ("cat > /dev/null\nexit 127\n", OUTCOME_EXIT_NONZERO),
        "non-json": ("cat > /dev/null\nprintf 'not json'\n", OUTCOME_NON_JSON),
        "unknown-field": ('cat > /dev/null\nprintf \'{"bogus": 1}\'\n', OUTCOME_UNKNOWN_FIELD),
        "signal": ("cat > /dev/null\nkill -KILL $$\n", OUTCOME_SIGNAL),
        "hook-output-cap": ("cat > /dev/null\nhead -c 2000000 /dev/zero | tr '\\0' x\n", OUTCOME_HOOK_OUTPUT_CAP),
    }

    @pytest.mark.parametrize("fault", list(FAULT_BODIES))
    @pytest.mark.parametrize("event", ["preToolUse", "postToolUse"])
    def test_a_fault_denies_on_a_pre_call_entry_and_prints_the_empty_object_on_a_post_tool_use_entry(
        self, tmp_path: Path, fault: str, event: str
    ) -> None:
        body, outcome = self.FAULT_BODIES[fault]
        env = gates_env(tmp_path)
        script = write_hook_script(tmp_path / "faulty-gate.sh", body)
        output = shim_json(run_gate(env, tmp_path, EVENT_PAYLOADS[event](_workspace(tmp_path)), script, event=event))
        assert is_deny(output) if event == "preToolUse" else output == {}
        assert read_log_lines(env)[-1]["out"] == outcome

    @pytest.mark.parametrize("kind", ["script-missing", "script-not-executable"])
    @pytest.mark.parametrize("event", ["preToolUse", "postToolUse"])
    def test_a_script_that_is_missing_or_not_executable_takes_its_outcome_on_both_entry_kinds(
        self, tmp_path: Path, kind: str, event: str
    ) -> None:
        env = gates_env(tmp_path)
        script = tmp_path / "gate.sh"
        if kind == "script-not-executable":
            script.write_text("#!/bin/sh\nexit 0\n")
            script.chmod(0o644)
        output = shim_json(run_gate(env, tmp_path, EVENT_PAYLOADS[event](_workspace(tmp_path)), script, event=event))
        assert is_deny(output) if event == "preToolUse" else output == {}
        expected = OUTCOME_SCRIPT_MISSING if kind == "script-missing" else OUTCOME_SCRIPT_NOT_EXECUTABLE
        assert read_log_lines(env)[-1]["out"] == expected

    @pytest.mark.timing
    @pytest.mark.parametrize("event", ["preToolUse", "postToolUse"])
    def test_a_hook_that_outlives_the_deadline_takes_the_timeout_outcome(self, tmp_path: Path, event: str) -> None:
        env = gates_env(tmp_path)
        script = write_hook_script(tmp_path / "slow-gate.sh", "cat > /dev/null\nsleep 30\n")
        output = shim_json(run_gate(env, tmp_path, EVENT_PAYLOADS[event](_workspace(tmp_path)), script, event=event, deadline=2))
        assert is_deny(output) if event == "preToolUse" else output == {}
        assert read_log_lines(env)[-1]["out"] == OUTCOME_TIMEOUT

    @pytest.mark.parametrize("event", ["preToolUse", "postToolUse"])
    def test_exit_2_is_a_deny_on_a_pre_call_entry_and_additional_context_on_a_post_tool_use_entry(
        self, tmp_path: Path, event: str
    ) -> None:
        env = gates_env(tmp_path)
        script = write_hook_script(tmp_path / "blocking-gate.sh", "cat > /dev/null\nprintf 'blocked text' >&2\nexit 2\n")
        output = shim_json(run_gate(env, tmp_path, EVENT_PAYLOADS[event](_workspace(tmp_path)), script, event=event))
        if event == "preToolUse":
            assert is_deny(output)
            assert output["agent_message"] == "blocked text"
        else:
            assert output == {"additional_context": "blocked text"}
        assert read_log_lines(env)[-1]["out"] == OUTCOME_EXIT_TWO

    def test_a_gate_call_starts_one_process_the_wrapper(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        script, _ = recording_gate(tmp_path)
        args = hook_args("PreToolUse", mode="gate", script=script, label="test-gate")
        payload = json.dumps(EVENT_PAYLOADS["preToolUse"](_workspace(tmp_path))).encode()
        _, events, _ = run_audited(args, payload=payload, env=shim_process_env(env), cwd=_scratch(tmp_path))
        assert [event["event"] for event in events] == ["subprocess.Popen"]

    # --- the tool-name filter ---

    @pytest.mark.parametrize("which", ["self-protection-write", "self-protection-delete", "credential-shell", "credential-grep"])
    def test_an_mcp_named_call_prints_the_empty_object_and_the_same_payload_under_the_bare_name_is_denied(
        self, tmp_path: Path, which: str
    ) -> None:
        """Each pre-call entry's trigger under the `MCP:` name for a word its matcher holds, with the bare word as control."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        install_protected_paths(env)
        protected = str(env.home / ".cursor" / "rules" / "x.mdc")
        grep = file_tool_payload(root, "Grep", "unused", target_key="path")
        grep["tool_input"] = {"pattern": "needle", "glob": "**/.env"}
        grep["workspace_roots"] = [str(root)]
        label, script, mcp_name, payload = {
            "self-protection-write": (
                SELF_PROTECTION_LABEL,
                SELF_PROTECTION_GATE,
                "MCP:WriteFile",
                file_tool_payload(root, "Write", protected, content="x"),
            ),
            "self-protection-delete": (
                SELF_PROTECTION_LABEL,
                SELF_PROTECTION_GATE,
                "MCP:DeleteIssue",
                file_tool_payload(root, "Delete", protected),
            ),
            "credential-shell": (
                CREDENTIAL_SHELL_LABEL,
                CREDENTIAL_EXPOSURE_GATE,
                "MCP:ShellRunner",
                shell_pre_payload(root, "env"),
            ),
            "credential-grep": (CREDENTIAL_GREP_LABEL, CREDENTIAL_EXPOSURE_GATE, "MCP:GrepTool", grep),
        }[which]
        control = shim_json(run_gate(env, tmp_path, payload, script, label=label))
        assert is_deny(control), control
        under_mcp = {**copy.deepcopy(payload), "tool_name": mcp_name}
        assert shim_json(run_gate(env, tmp_path, under_mcp, script, label=label)) == {}

    @pytest.mark.parametrize(
        "tool, output_kind, verdict_key",
        [
            ("MCP:ShellRunner", "object", "updated_mcp_tool_output"),
            ("MCP:GrepTool", "object", "updated_mcp_tool_output"),
            ("Shell", "text", "additional_context"),
            ("Grep", "text", "additional_context"),
            ("Read", "text", None),
        ],
    )
    def test_each_post_tool_use_payload_gets_the_same_output_under_both_labels(
        self, tmp_path: Path, tool: str, output_kind: str, verdict_key: str | None
    ) -> None:
        """The script reads no label, so one payload gets one verdict under every label that runs it."""
        env = gates_env(tmp_path)
        spec_id = {"Grep": "grep_post", "Read": "read_post"}.get(tool, "shell_post")
        shaped_output = mcp_result_text(FAKE_CREDENTIAL) if output_kind == "object" else FAKE_CREDENTIAL
        spec = post_spec(tmp_path, tool, shaped_output, spec_id)
        outputs = [
            run_gate(env, tmp_path, spec, CREDENTIAL_OUTPUT_GATE, label=label, event="postToolUse").stdout
            for label in (CREDENTIAL_MCP_LABEL, CREDENTIAL_OUTPUT_LABEL)
        ]
        assert outputs[0] == outputs[1]
        parsed = json.loads(outputs[0])
        assert (verdict_key in parsed) if verdict_key else parsed == {}
        assert read_log_lines(env)[-1]["out"] == (OUTCOME_CONTEXT if verdict_key else OUTCOME_OK)

    # --- the large fields ---

    @pytest.mark.parametrize("filler_kind", ["ascii", "two-byte"])
    @pytest.mark.parametrize("row_id", LARGE_ROW_IDS)
    def test_the_gate_stdin_holds_each_copy_of_a_large_field_once_and_whole(
        self, tmp_path: Path, row_id: str, filler_kind: str
    ) -> None:
        """A ceiling bounds the stdin from above, so each row also compares every copy of its field with the value sent. The
        ceilings are chosen thresholds, not measurements: `ensure_ascii` writes a two-byte character as a six-byte escape."""
        ceilings = {"ascii": {"double": 2.1, "single": 1.1}, "two-byte": {"double": 6.3, "single": 3.3}}[filler_kind]
        filler = ("x" if filler_kind == "ascii" else "é") * LARGE_FIELD_CHARACTERS
        env = gates_env(tmp_path)
        event, payload, expected, kind = large_row(env, _workspace(tmp_path), row_id, filler)
        sent = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        script, saved = recording_gate(tmp_path)
        result = run_gate(env, tmp_path, sent, script, event=event)
        assert result.returncode == 0, result.stderr
        stdin_bytes = saved.read_bytes()
        seen = json.loads(stdin_bytes)
        assert seen["cursor"] == payload
        for key_path, value in expected.items():
            holder = seen
            for key in key_path:
                holder = holder[key]
            assert holder == value, key_path
        assert len(stdin_bytes) <= ceilings[kind] * len(sent)
