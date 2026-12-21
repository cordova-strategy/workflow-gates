"""The credential scripts' arms: gate-credential-exposure.sh before a call, gate-credential-output.sh after it."""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR

from ._cursor_gates_helpers import (
    ABSENT,
    CREDENTIAL_DETECTION_CONTEXT,
    CREDENTIAL_EXPOSURE_FAULT_TEXT,
    CREDENTIAL_EXPOSURE_GATE,
    CREDENTIAL_GREP_DENY_TEXT,
    CREDENTIAL_GREP_LABEL,
    CREDENTIAL_MCP_LABEL,
    CREDENTIAL_OUTPUT_FAULT_LINE,
    CREDENTIAL_OUTPUT_GATE,
    CREDENTIAL_OUTPUT_LABEL,
    CREDENTIAL_READ_DENY_TEXT,
    CREDENTIAL_READ_LABEL,
    CREDENTIAL_SHELL_DENY_TEXT,
    CREDENTIAL_SHELL_LABEL,
    DATA_VOLUME_PREFIX,
    FAKE_CREDENTIAL,
    IS_MACOS,
    OUTCOME_CONTEXT,
    OUTCOME_DENY,
    OUTCOME_EXIT_NONZERO,
    OUTCOME_HOOK_OUTPUT_CAP,
    OUTCOME_PAYLOAD_MALFORMED,
    OUTCOME_PAYLOAD_OVER_CAP,
    POST_CALL_ALLOW,
    PRE_CALL_ALLOW,
    REDACTED_MARKER,
    gate_denied_with,
    gates_env,
    grep_gate_payload,
    mcp_result_text,
    post_gate_payload,
    post_spec,
    read_gate_payload,
    run_gate_script,
    run_under_empty_home,
    shell_gate_payload,
)
from ._cursor_shim_helpers import PAYLOAD_CAP, _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    ShimEnv,
    build_spec,
    hook_args,
    read_log_lines,
    recorded_tool_paths,
    run_shim,
    shim_json,
    write_hook_script,
)


def run_exposure(payload: object, env: dict | None = None) -> subprocess.CompletedProcess:
    return run_under_empty_home(CREDENTIAL_EXPOSURE_GATE, payload, env)


def run_output(payload: object, env: dict | None = None) -> subprocess.CompletedProcess:
    return run_under_empty_home(CREDENTIAL_OUTPUT_GATE, payload, env)


def exit_and_output(result: subprocess.CompletedProcess) -> tuple[int, bytes]:
    return result.returncode, result.stdout


def post_through_shim(env: ShimEnv, tmp_path: Path, tool_output: str, tool: str) -> dict:
    """The shim's output for a postToolUse `tool_output` under the `credential-output` entry."""
    args = hook_args("PostToolUse", mode="gate", script=CREDENTIAL_OUTPUT_GATE, label=CREDENTIAL_OUTPUT_LABEL, fail_closed=False)
    return shim_json(run_shim(env, post_spec(tmp_path, tool, tool_output), args, cwd=_scratch(tmp_path)))


class TestCredentialArms:
    # --- credential-read ---

    def test_a_read_whose_content_holds_a_shape_takes_the_fixed_deny_text(self) -> None:
        result = run_exposure(read_gate_payload(f"token = {FAKE_CREDENTIAL}\n"))
        assert gate_denied_with(result, CREDENTIAL_READ_DENY_TEXT)
        assert FAKE_CREDENTIAL not in result.stdout.decode() + result.stderr.decode()

    @pytest.mark.parametrize("content", ["plain text\n", "", "multi\nline\ntext", "éè multibyte"])
    def test_a_read_whose_content_is_clean_or_empty_passes(self, content: str) -> None:
        assert exit_and_output(run_exposure(read_gate_payload(content))) == PRE_CALL_ALLOW

    @pytest.mark.parametrize("shape", ["pem", "aws"])
    def test_other_shapes_the_library_recognizes_deny_too(self, shape: str) -> None:
        text = {"pem": "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----",
            "aws": "AKIA" + "A1B2C3D4E5F6G7H8",
        }[shape]
        assert gate_denied_with(run_exposure(read_gate_payload(text)), CREDENTIAL_READ_DENY_TEXT)

    # --- credential-mcp ---

    def _redacted_object(self, text: str, **keywords: object) -> dict:
        result = run_output(post_gate_payload("MCP:server-tool", mcp_result_text(text, **keywords)))
        assert result.returncode == 0, result.stderr
        output = json.loads(result.stdout)
        return output["hookSpecificOutput"]["updatedToolOutput"] if output else {}

    def test_a_shape_in_a_text_part_is_redacted_and_the_rest_of_the_object_is_kept(self) -> None:
        redacted = self._redacted_object(f"key {FAKE_CREDENTIAL} end")
        assert redacted == {"content": [{"type": "text", "text": f"key {REDACTED_MARKER} end"}], "isError": False}

    def test_a_clean_result_in_spaced_form_prints_the_empty_object_so_it_is_never_rewritten(self) -> None:
        assert exit_and_output(run_output(post_gate_payload("MCP:server-tool", mcp_result_text("clean")))) == POST_CALL_ALLOW

    def test_a_shape_spelled_with_escapes_is_matched_in_the_decoded_form(self) -> None:
        escaped = "".join(f"\\u{ord(char):04x}" if index < 3 else char for index, char in enumerate(FAKE_CREDENTIAL))
        raw = '{"content": [{"type": "text", "text": "' + escaped + '"}], "isError": false}'
        result = run_output(post_gate_payload("MCP:server-tool", raw))
        assert FAKE_CREDENTIAL not in json.dumps(json.loads(result.stdout))
        assert REDACTED_MARKER in result.stdout.decode()

    def test_several_shapes_in_one_output_are_each_redacted(self) -> None:
        redacted = self._redacted_object(f"{FAKE_CREDENTIAL} and again {FAKE_CREDENTIAL}")
        assert redacted["content"][0]["text"] == f"{REDACTED_MARKER} and again {REDACTED_MARKER}"

    def test_a_shape_beside_multibyte_text_is_redacted_and_the_text_kept(self) -> None:
        assert self._redacted_object(f"éファイル {FAKE_CREDENTIAL}")["content"][0]["text"] == (
            f"éファイル {REDACTED_MARKER}"
        )

    def test_an_error_result_with_a_shape_is_redacted_and_keeps_its_flag(self) -> None:
        redacted = self._redacted_object(FAKE_CREDENTIAL, is_error=True)
        assert redacted["isError"] is True
        assert redacted["content"][0]["text"] == REDACTED_MARKER

    def test_a_shape_used_as_an_object_key_survives_while_the_text_part_beside_it_is_redacted(self) -> None:
        """The library's redaction rewrites string values and not keys. A failure here means it began rewriting keys, and the
        doc's Limitations line on that case goes."""
        raw = json.dumps({"content": [{"type": "text", "text": FAKE_CREDENTIAL}], "structuredContent": {FAKE_CREDENTIAL: 1}})
        output = json.loads(run_output(post_gate_payload("MCP:server-tool", raw)).stdout)
        redacted = output["hookSpecificOutput"]["updatedToolOutput"]
        assert redacted["content"][0]["text"] == REDACTED_MARKER
        assert redacted["structuredContent"] == {FAKE_CREDENTIAL: 1}

    NOT_AN_OBJECT = ["not json", "", "   ", '{"content": [', "null", "7", '["a", "b"]', '"just a string"']

    @pytest.mark.parametrize("tool_output", NOT_AN_OBJECT)
    def test_an_mcp_output_that_is_not_json_text_of_an_object_exits_1_with_the_fault_line(self, tool_output: str) -> None:
        result = run_output(post_gate_payload("MCP:server-tool", tool_output))
        assert (result.returncode, result.stdout, result.stderr.decode().strip()) == (1, b"", CREDENTIAL_OUTPUT_FAULT_LINE)

    @pytest.mark.parametrize("tool_output", NOT_AN_OBJECT)
    def test_the_same_values_under_shell_are_the_detection_arms_control_and_print_the_empty_object(
        self, tool_output: str
    ) -> None:
        assert exit_and_output(run_output(post_gate_payload("Shell", tool_output))) == POST_CALL_ALLOW

    # --- credential-output ---

    @pytest.mark.parametrize("tool", ["Shell", "Grep"])
    def test_a_shaped_shell_or_grep_output_gets_the_detection_context_alone(self, tool: str) -> None:
        result = run_output(post_gate_payload(tool, f"line {FAKE_CREDENTIAL}\n"))
        assert json.loads(result.stdout) == {
            "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": CREDENTIAL_DETECTION_CONTEXT}
        }
        assert FAKE_CREDENTIAL not in result.stdout.decode()

    @pytest.mark.parametrize("tool", ["Shell", "Grep"])
    @pytest.mark.parametrize(
        "output",
        [
            "clean text\n",
            json.dumps({"a": {"b": 1, "c": [1, 2]}, "d": "x"}),
            json.dumps([{"a": 1}, {"b": 2}, "c"]),
        ],
        ids=["text", "nested-object-spaced", "array-spaced"],
    )
    def test_a_clean_output_prints_the_empty_object_whatever_its_form(self, tool: str, output: str) -> None:
        assert exit_and_output(run_output(post_gate_payload(tool, output))) == POST_CALL_ALLOW

    def test_a_unicode_escape_in_json_text_of_an_object_is_matched_decoded(self, tmp_path: Path) -> None:
        """Through the shim, so `tool_response` is the shim's own decode of `tool_output`."""
        escaped = "\\u0067hp_" + FAKE_CREDENTIAL[4:]
        shaped = '{"text": "' + escaped + '"}'
        assert json.loads(shaped)["text"] == FAKE_CREDENTIAL
        env = gates_env(tmp_path)
        assert "additional_context" in post_through_shim(env, tmp_path, shaped, "Shell")
        assert post_through_shim(env, tmp_path, 'not json "' + escaped + '"', "Shell") == {}

    @pytest.mark.parametrize(
        "tool, key",
        [("MCP:server-tool", "updatedToolOutput"), ("Shell", "additionalContext")],
        ids=[CREDENTIAL_MCP_LABEL, CREDENTIAL_OUTPUT_LABEL],
    )
    def test_a_unit_separator_in_the_input_does_not_change_either_postToolUse_entrys_verdict(self, tool: str, key: str) -> None:
        output = mcp_result_text(FAKE_CREDENTIAL) if tool.startswith("MCP:") else f"x {FAKE_CREDENTIAL}"
        payload = post_gate_payload(tool, output)
        payload["tool_input"] = {"command": "ls\x1fx", "file_path": "/a\x1fb"}
        assert key in json.loads(run_output(payload).stdout)["hookSpecificOutput"]

    @pytest.mark.parametrize("tool", ["Read", "WebFetch", "MCPish", "mcp:lower", ""])
    def test_a_tool_no_arm_takes_prints_the_empty_object_even_with_a_shape_in_its_output(self, tool: str) -> None:
        assert exit_and_output(run_output(post_gate_payload(tool, f"x {FAKE_CREDENTIAL}"))) == POST_CALL_ALLOW

    def test_the_arm_comes_from_the_cursor_tool_name_and_not_the_claude_shaped_one(self) -> None:
        payload = post_gate_payload("Read", mcp_result_text(FAKE_CREDENTIAL))
        payload["cursor"]["tool_name"] = "MCP:ShellRunner"
        assert "updatedToolOutput" in json.loads(run_output(payload).stdout)["hookSpecificOutput"]

    # --- the Shell arm ---

    DENIED_SHELL = [
        "env",
        "env 2>&1",
        "env > /tmp/x",
        "env 2>/dev/null",
        "2>&1 gh auth token",
        "2>&1 /usr/bin/gh auth token",
        "2>&1 git credential fill",
        "2>&1 security find-generic-password -s x -w",
        "/usr/bin/env",
        "ENV",
        "/usr/bin/ENV",
        "gh auth token",
        "GH auth token",
        "/opt/bin/Gh auth token",
        "gh auth status --show-token",
        "gh auth status -t",
        "GH auth status -t",
        "git credential fill",
        "GIT credential fill",
        "/usr/bin/Git credential fill",
        "security find-generic-password -w",
        "SECURITY find-internet-password -w",
        "/usr/bin/Security find-generic-password -wa account",
        "env GH_HOST=h gh auth token",
        "sudo env",
        "env -0",
        "SUDO gh auth token",
        '"gh" auth token',
        "true && git credential fill",
        "gh auth status --show-token=true",
    ]
    ALLOWED_SHELL = [
        "gh AUTH token",
        "gh auth status --SHOW-TOKEN",
        "git credential FILL",
        "security find-generic-password -W",
        "2>&1 security find-generic-password -s x",
        "ENV ls",
        "env ls",
        "env -0 ls",
        "gh auth status --show-token-x=1",
        "ls -la",
        "",
    ]
    # The residual the doc's Limitations names: each passes, so a failing row means the arm began reaching that shape.
    RESIDUAL_SHELL = [
        "bash -c 'gh auth token'",
        "true & gh auth token",
        "if true; then gh auth token; fi",
        "{ gh auth token; }",
        "g=gh; $g auth token",
        "echo $(gh auth token) x",
        "sudo -u root gh auth token",
        "env -u NAME",
        "printenv",
        "gh auth \\\ntoken",
    ]

    @pytest.mark.parametrize("command", DENIED_SHELL)
    def test_a_command_that_prints_a_credential_by_construction_takes_the_shell_deny_text(self, command: str) -> None:
        assert gate_denied_with(run_exposure(shell_gate_payload(command)), CREDENTIAL_SHELL_DENY_TEXT)

    @pytest.mark.parametrize("command", [*ALLOWED_SHELL, *RESIDUAL_SHELL])
    def test_a_command_matching_no_shell_deny_trigger_passes(self, command: str) -> None:
        assert exit_and_output(run_exposure(shell_gate_payload(command))) == PRE_CALL_ALLOW

    @pytest.mark.skipif(not IS_MACOS, reason="the volume's fold of a non-ASCII name is observed on macOS only")
    def test_a_non_ascii_case_variant_of_a_tool_name_passes_the_ascii_fold(self, tmp_path: Path) -> None:
        marker = tmp_path / "probe-s"
        marker.write_text("")
        if not (tmp_path / "probe-ſ").exists():
            pytest.skip("the volume does not fold the non-ASCII spelling onto the ASCII name")
        assert exit_and_output(run_exposure(shell_gate_payload("ſecurity find-generic-password -w"))) == PRE_CALL_ALLOW

    @pytest.mark.parametrize("command", [5, None, ["env"], ABSENT])
    def test_a_command_that_is_not_a_string_takes_the_fault_text(self, command: object) -> None:
        payload = shell_gate_payload("ls")
        if command is ABSENT:
            del payload["tool_input"]["command"]
        else:
            payload["tool_input"]["command"] = command
        assert gate_denied_with(run_exposure(payload), CREDENTIAL_EXPOSURE_FAULT_TEXT)

    # --- the fault rule: each failed child call ---

    EXPOSURE_CASES = {
        "read-allow": lambda world: read_gate_payload("clean text"),
        "read-deny": lambda world: read_gate_payload(f"x {FAKE_CREDENTIAL}"),
        "shell-allow": lambda world: shell_gate_payload("ls -la"),
        "shell-deny": lambda world: shell_gate_payload("gh auth token"),
        "grep-allow": lambda world: grep_gate_payload({"path": str(world / "proj")}, [str(world / "proj")]),
        "grep-deny": lambda world: grep_gate_payload({"path": str(world / ".kube")}, [str(world / "proj")]),
    }
    OUTPUT_CASES = {
        "mcp-clean": lambda: post_gate_payload("MCP:server-tool", mcp_result_text("clean")),
        "mcp-shaped": lambda: post_gate_payload("MCP:server-tool", mcp_result_text(FAKE_CREDENTIAL)),
        "shell-clean": lambda: post_gate_payload("Shell", "clean"),
        "shell-shaped": lambda: post_gate_payload("Shell", FAKE_CREDENTIAL),
        "grep-clean": lambda: post_gate_payload("Grep", "clean"),
        "grep-shaped": lambda: post_gate_payload("Grep", FAKE_CREDENTIAL),
    }

    def _stub_environment(self, tmp_path: Path, fail_at: int) -> tuple[dict, Path]:
        """An environment whose `jq` records each call's argv and fails the `fail_at`th call alone, or none when 0."""
        stub = recording_jq_stub(tmp_path, f'[ "$n" = "{fail_at}" ] && exit 1')
        return {**os.environ, "PATH": f"{stub.parent}:{os.environ['PATH']}"}, stub.parent / "record"

    def _fault_run(self, script: Path, payload: dict, tmp_path: Path, fail_at: int) -> tuple[subprocess.CompletedProcess, str]:
        (tmp_path / f"run-{fail_at}").mkdir()
        env, record = self._stub_environment(tmp_path / f"run-{fail_at}", fail_at)
        env["HOME"] = str(tmp_path / "home")
        result = run_gate_script(script, payload, env)
        return result, record.read_text() if record.exists() else ""

    @pytest.mark.parametrize("case", list(EXPOSURE_CASES))
    def test_no_failed_jq_call_of_the_pre_call_script_yields_an_allow(self, tmp_path: Path, case: str) -> None:
        (tmp_path / "home" / "proj").mkdir(parents=True)
        (tmp_path / "home" / ".kube").mkdir()
        payload = self.EXPOSURE_CASES[case](tmp_path / "home")
        control, record = self._fault_run(CREDENTIAL_EXPOSURE_GATE, payload, tmp_path, 0)
        calls = record.count(RECORD_SEPARATOR)
        assert calls >= 1
        assert (control.returncode == 0 and control.stdout == b"") == case.endswith("-allow"), case
        if case == "read-deny":
            assert "--arg pattern" in record
        for failed in range(1, calls + 1):
            result, _ = self._fault_run(CREDENTIAL_EXPOSURE_GATE, payload, tmp_path, failed)
            denied_by_envelope = (
                result.returncode == 0
                and bool(result.stdout)
                and json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
            )
            assert result.returncode == 2 or denied_by_envelope, (case, failed, result.returncode, result.stdout)

    @pytest.mark.parametrize("case", list(OUTPUT_CASES))
    def test_every_failed_jq_call_of_the_output_script_exits_1_with_the_fault_line_and_no_output(
        self, tmp_path: Path, case: str
    ) -> None:
        payload = self.OUTPUT_CASES[case]()
        control, record = self._fault_run(CREDENTIAL_OUTPUT_GATE, payload, tmp_path, 0)
        assert control.returncode == 0
        calls = record.count(RECORD_SEPARATOR)
        assert calls >= 1
        if case.endswith("shaped"):
            assert "--arg pattern" in record
        for failed in range(1, calls + 1):
            result, _ = self._fault_run(CREDENTIAL_OUTPUT_GATE, payload, tmp_path, failed)
            assert (result.returncode, result.stdout, result.stderr.decode().strip()) == (1, b"", CREDENTIAL_OUTPUT_FAULT_LINE)

    # --- through the shim ---

    def _read_spec(self, tmp_path: Path, content: str) -> dict:
        spec = copy.deepcopy(build_spec("read_before_file", _workspace(tmp_path)).cursor)
        spec["content"] = content
        return spec

    def _gate_args(self, event: str, script: Path, label: str, *, fail_closed: bool) -> list[str]:
        return hook_args(event, mode="gate", script=script, label=label, fail_closed=fail_closed)

    def _assert_shape_absent(self, result: subprocess.CompletedProcess, env: ShimEnv) -> None:
        log = env.log_path.read_text() if env.log_path.exists() else ""
        assert FAKE_CREDENTIAL not in result.stdout.decode() + result.stderr.decode() + log

    def test_the_three_deny_texts_are_the_only_reason_cursor_relays_for_each_arms_real_trigger(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        shell = copy.deepcopy(build_spec("shell_pre", root).cursor)
        shell["tool_input"] = {"command": "env"}
        grep = copy.deepcopy(build_spec("grep_pre", root).cursor)
        grep["tool_input"] = {"pattern": "x", "path": str(env.home)}
        grep["workspace_roots"] = [str(root)]
        for label, spec, text in (
            (CREDENTIAL_READ_LABEL, self._read_spec(tmp_path, FAKE_CREDENTIAL), CREDENTIAL_READ_DENY_TEXT),
            (CREDENTIAL_SHELL_LABEL, shell, CREDENTIAL_SHELL_DENY_TEXT),
            (CREDENTIAL_GREP_LABEL, grep, CREDENTIAL_GREP_DENY_TEXT),
        ):
            args = self._gate_args("PreToolUse", CREDENTIAL_EXPOSURE_GATE, label, fail_closed=True)
            output = shim_json(run_shim(env, spec, args, cwd=_scratch(tmp_path)))
            assert output["permission"] == "deny"
            assert output["agent_message"] == output["user_message"] == f"Blocked by credential-exposure gate: {text}"

    def test_a_failed_pattern_call_on_the_read_entry_takes_the_fault_text_and_leaks_nothing(self, tmp_path: Path) -> None:
        stub = recording_jq_stub(tmp_path, 'case "$*" in *"--arg pattern"*) exit 1 ;; esac')
        env = gates_env(tmp_path, tool_paths={"jq": str(stub), **{k: v for k, v in recorded_tool_paths().items() if k != "jq"}})
        args = self._gate_args("PreToolUse", CREDENTIAL_EXPOSURE_GATE, CREDENTIAL_READ_LABEL, fail_closed=True)
        result = run_shim(env, self._read_spec(tmp_path, FAKE_CREDENTIAL), args, cwd=_scratch(tmp_path))
        assert "--arg pattern" in (stub.parent / "record").read_text()
        output = shim_json(result)
        assert output["agent_message"] == f"Blocked by credential-exposure gate: {CREDENTIAL_EXPOSURE_FAULT_TEXT}"
        assert read_log_lines(env)[-1]["out"] == OUTCOME_DENY
        self._assert_shape_absent(result, env)

    def test_a_failed_pattern_call_on_the_mcp_entry_prints_the_empty_object_and_logs_exit_nonzero(self, tmp_path: Path) -> None:
        stub = recording_jq_stub(tmp_path, 'case "$*" in *"--arg pattern"*) exit 1 ;; esac')
        env = gates_env(tmp_path, tool_paths={"jq": str(stub), **{k: v for k, v in recorded_tool_paths().items() if k != "jq"}})
        args = self._gate_args("PostToolUse", CREDENTIAL_OUTPUT_GATE, CREDENTIAL_MCP_LABEL, fail_closed=False)
        spec = post_spec(tmp_path, "MCP:server-tool", mcp_result_text(FAKE_CREDENTIAL))
        result = run_shim(env, spec, args, cwd=_scratch(tmp_path))
        assert "--arg pattern" in (stub.parent / "record").read_text()
        assert shim_json(result) == {}
        assert read_log_lines(env)[-1]["out"] == OUTCOME_EXIT_NONZERO
        self._assert_shape_absent(result, env)

    @pytest.mark.parametrize("entry", ["read", "mcp"])
    def test_a_malformed_payload_and_an_oversize_one_leak_no_shape(self, tmp_path: Path, entry: str) -> None:
        env = gates_env(tmp_path)
        if entry == "read":
            args = self._gate_args("PreToolUse", CREDENTIAL_EXPOSURE_GATE, CREDENTIAL_READ_LABEL, fail_closed=True)
            spec = self._read_spec(tmp_path, FAKE_CREDENTIAL)
            big = {**spec, "content": FAKE_CREDENTIAL + "x" * (PAYLOAD_CAP + 1)}
        else:
            args = self._gate_args("PostToolUse", CREDENTIAL_OUTPUT_GATE, CREDENTIAL_MCP_LABEL, fail_closed=False)
            spec = post_spec(tmp_path, "MCP:server-tool", mcp_result_text(FAKE_CREDENTIAL))
            big = {**spec, "tool_output": mcp_result_text(FAKE_CREDENTIAL + "x" * (PAYLOAD_CAP + 1))}
        malformed = json.dumps(spec).encode()[:-1]
        for data, outcome in ((malformed, OUTCOME_PAYLOAD_MALFORMED), (json.dumps(big).encode(), OUTCOME_PAYLOAD_OVER_CAP)):
            result = run_shim(env, data, args, cwd=_scratch(tmp_path))
            assert result.returncode == 0
            assert (shim_json(result) == {}) == (entry == "mcp")
            assert read_log_lines(env)[-1]["out"] == outcome
            self._assert_shape_absent(result, env)

    # --- end to end, and the shim's output cap ---

    def test_through_the_shim_an_mcp_shape_returns_the_redacted_object_and_a_clean_output_the_empty_object(
        self, tmp_path: Path
    ) -> None:
        env = gates_env(tmp_path)
        args = self._gate_args("PostToolUse", CREDENTIAL_OUTPUT_GATE, CREDENTIAL_MCP_LABEL, fail_closed=False)
        shaped = shim_json(run_shim(env, post_spec(tmp_path, "MCP:t", mcp_result_text(FAKE_CREDENTIAL)), args))
        assert shaped == {
            "updated_mcp_tool_output": {"content": [{"type": "text", "text": REDACTED_MARKER}], "isError": False}
        }
        assert read_log_lines(env)[-1]["out"] == OUTCOME_CONTEXT
        for output in (mcp_result_text("clean"), "not json"):
            assert shim_json(run_shim(env, post_spec(tmp_path, "MCP:t", output), args)) == {}

    @pytest.mark.timing
    @pytest.mark.parametrize("size, replaced", [(768 * 1024, True), (1_400_000, False)], ids=["below-the-cap", "past-the-cap"])
    def test_a_large_mcp_output_completes_within_half_the_deadline(self, tmp_path: Path, size: int, replaced: bool) -> None:
        env = gates_env(tmp_path)
        args = self._gate_args("PostToolUse", CREDENTIAL_OUTPUT_GATE, CREDENTIAL_MCP_LABEL, fail_closed=False)
        spec = post_spec(tmp_path, "MCP:t", mcp_result_text("x" * size + FAKE_CREDENTIAL))
        started = time.monotonic()
        result = run_shim(env, spec, args, cwd=_scratch(tmp_path))
        assert time.monotonic() - started < HALF_DEADLINE_SECONDS
        output = shim_json(result)
        assert ("updated_mcp_tool_output" in output) == replaced
        assert read_log_lines(env)[-1]["out"] == (OUTCOME_CONTEXT if replaced else OUTCOME_HOOK_OUTPUT_CAP)
        if replaced:
            assert FAKE_CREDENTIAL not in json.dumps(output)
        else:
            assert output == {}


# `record` separates the argv of two calls, which hold newlines in a jq program.
RECORD_SEPARATOR = "\x1e"
# Half the shim's default 10-second deadline (`DEFAULT_DEADLINE_SECONDS`), the bound a large call must finish within.
HALF_DEADLINE_SECONDS = 5


def recording_jq_stub(tmp_path: Path, failing_condition: str) -> Path:
    """A `jq` that numbers each call as `$n`, records its argv beside itself, runs `failing_condition` before the call, and
    hands the call to the real `jq` by absolute path."""
    directory = tmp_path / "jq-stub"
    directory.mkdir(exist_ok=True)
    real = shutil.which("jq")
    count, record = directory / "count", directory / "record"
    body = (
        f'n=$(( $(cat "{count}" 2>/dev/null || echo 0) + 1 )); echo "$n" > "{count}"\n'
        f"printf '%s\\x1e' \"$*\" >> \"{record}\"\n"
        f"{failing_condition}\n"
        f"exec '{real}' \"$@\"\n"
    )
    return write_hook_script(directory / "jq", body)


@dataclass(frozen=True)
class GrepWorld:
    """A home with fake credential stores, a project, and a directory outside the home holding a `.config/gh` store."""

    home: Path
    project: Path
    outside: Path
    env: dict

    def grep(self, tool_input: object, roots: object = ABSENT) -> subprocess.CompletedProcess:
        """A Grep with `roots` as its workspace roots: the project alone by default, and no `workspace_roots` key for None."""
        return run_exposure(grep_gate_payload(tool_input, [str(self.project)] if roots is ABSENT else roots), self.env)


@pytest.fixture
def grep_world(tmp_path: Path) -> GrepWorld:
    home = tmp_path / "home"
    for relative in (".aws", ".docker", ".kube", ".config/gh", ".config/clean", ".configx", ".ssh", "proj", "src", "a-home/.x"):
        (home / relative).mkdir(parents=True)
    (home / ".ssh" / "deploy_key").write_text("x")
    (home / ".ssh" / "deploy_key.pub").write_text("x")
    outside = tmp_path / "outside"
    (outside / ".config" / "gh").mkdir(parents=True)
    (outside / "clean").mkdir()
    (tmp_path / "ho").mkdir()
    return GrepWorld(home, home / "proj", outside, {**os.environ, "HOME": str(home)})


def grep_denied(world: GrepWorld, tool_input: object, roots: object = ABSENT) -> bool:
    result = world.grep(tool_input, roots)
    if exit_and_output(result) == PRE_CALL_ALLOW:
        return False
    assert gate_denied_with(result, CREDENTIAL_GREP_DENY_TEXT), (result.returncode, result.stdout, result.stderr)
    return True


KEYS = pytest.mark.parametrize("key", ["file_path", "path"])


class TestCredentialGrepArm:
    @KEYS
    def test_a_clean_project_directory_passes(self, grep_world: GrepWorld, key: str) -> None:
        assert not grep_denied(grep_world, {key: str(grep_world.project)})

    @KEYS
    @pytest.mark.parametrize("relative", [".aws", ".docker", ".kube", ".config/gh", ".ssh"])
    def test_a_store_directory_denies_and_so_does_a_subdirectory_or_a_case_variant(
        self, grep_world: GrepWorld, key: str, relative: str
    ) -> None:
        directory = grep_world.home / relative
        assert grep_denied(grep_world, {key: str(directory)})
        assert grep_denied(grep_world, {key: str(directory / "sub" / "deeper")})
        assert grep_denied(grep_world, {key: str(grep_world.home / relative.upper())})

    @KEYS
    def test_a_name_that_only_starts_like_a_store_directory_passes(self, grep_world: GrepWorld, key: str) -> None:
        (grep_world.home / ".awsx").mkdir()
        assert not grep_denied(grep_world, {key: str(grep_world.home / ".awsx")})
        assert not grep_denied(grep_world, {key: str(grep_world.home / ".config" / "clean")})

    @KEYS
    def test_a_credential_file_path_denies(self, grep_world: GrepWorld, key: str) -> None:
        assert grep_denied(grep_world, {key: str(grep_world.project / ".env")})
        assert grep_denied(grep_world, {key: str(grep_world.home / ".ssh" / "deploy_key")})
        assert not grep_denied(grep_world, {key: str(grep_world.home / ".ssh" / "deploy_key.pub")})

    def test_a_credential_glob_with_no_path_key_denies_and_a_case_variant_too(self, grep_world: GrepWorld) -> None:
        assert grep_denied(grep_world, {"glob": "**/.env"})
        assert grep_denied(grep_world, {"glob": "**/.ENV"})
        assert not grep_denied(grep_world, {"glob": "**/.envrc"})

    def test_a_glob_that_matches_a_credential_name_without_spelling_it_passes(self, grep_world: GrepWorld) -> None:
        """The residual the doc's Limitations names: a failure means the arm began judging globs in pattern direction."""
        (grep_world.project / ".env").write_text("x")
        assert not grep_denied(grep_world, {"glob": "*nv"})

    def test_both_path_keys_are_judged_whichever_holds_the_credential(self, grep_world: GrepWorld) -> None:
        clean, bad = str(grep_world.project), str(grep_world.project / ".env")
        assert grep_denied(grep_world, {"file_path": clean, "path": bad})
        assert grep_denied(grep_world, {"file_path": bad, "path": clean})
        assert not grep_denied(grep_world, {"file_path": clean, "path": clean})

    @KEYS
    def test_a_path_and_a_glob_are_judged_each_alone(self, grep_world: GrepWorld, key: str) -> None:
        clean = str(grep_world.project)
        assert grep_denied(grep_world, {key: clean, "glob": "**/.env"})
        assert grep_denied(grep_world, {key: str(grep_world.project / ".env"), "glob": "*.py"})
        assert not grep_denied(grep_world, {key: clean, "glob": "*.py"})

    @KEYS
    def test_an_explicit_null_names_no_target(self, grep_world: GrepWorld, key: str) -> None:
        assert grep_denied(grep_world, {key: None, "glob": "**/.env"})
        assert not grep_denied(grep_world, {key: str(grep_world.project), "glob": None})
        assert not grep_denied(grep_world, {key: None})

    @KEYS
    def test_a_split_target_that_neither_field_matches_alone_denies(self, grep_world: GrepWorld, key: str) -> None:
        config = str(grep_world.outside / ".config")
        assert grep_denied(grep_world, {key: config, "glob": "gh/hosts.yml"})
        assert not grep_denied(grep_world, {key: config, "glob": "*.toml"})

    @KEYS
    def test_a_split_target_through_a_link_denies_on_the_resolved_join(self, grep_world: GrepWorld, key: str) -> None:
        link = grep_world.project / "to-config"
        link.symlink_to(grep_world.outside / ".config")
        clean_link = grep_world.project / "to-clean"
        clean_link.symlink_to(grep_world.outside / "clean")
        assert grep_denied(grep_world, {key: str(link), "glob": "gh/hosts.yml"})
        assert not grep_denied(grep_world, {key: str(clean_link), "glob": "gh/hosts.yml"})

    @KEYS
    def test_a_symlink_to_a_store_directory_denies(self, grep_world: GrepWorld, key: str) -> None:
        link = grep_world.project / "to-aws"
        link.symlink_to(grep_world.home / ".aws")
        clean_link = grep_world.project / "to-clean"
        clean_link.symlink_to(grep_world.outside / "clean")
        assert grep_denied(grep_world, {key: str(link)})
        assert not grep_denied(grep_world, {key: str(clean_link)})

    @KEYS
    def test_the_home_its_ancestors_and_its_config_directory_deny(self, grep_world: GrepWorld, key: str) -> None:
        home = grep_world.home
        for target in (home, home / ".config", home.parent, Path("/"), Path(str(home).upper())):
            if str(target).upper() == str(home).upper() and not os.path.exists(target):
                continue
            assert grep_denied(grep_world, {key: str(target)}), target
        assert not grep_denied(grep_world, {key: str(home.parent / "ho")})
        assert not grep_denied(grep_world, {key: str(home / ".configx")})
        assert not grep_denied(grep_world, {key: str(home / ".config" / "clean")})

    @KEYS
    def test_a_home_that_is_a_link_is_compared_by_its_resolved_form(
        self, grep_world: GrepWorld, key: str, tmp_path: Path
    ) -> None:
        link = tmp_path / "home-link"
        link.symlink_to(grep_world.home)
        env = {**grep_world.env, "HOME": str(link)}
        result = run_exposure(grep_gate_payload({key: str(grep_world.home)}, [str(grep_world.project)]), env)
        assert gate_denied_with(result, CREDENTIAL_GREP_DENY_TEXT)
        sibling = tmp_path / f"{grep_world.home.name}x"
        sibling.mkdir()
        sibling_call = grep_gate_payload({key: str(sibling)}, [str(grep_world.project)])
        assert exit_and_output(run_exposure(sibling_call, env)) == PRE_CALL_ALLOW

    @KEYS
    def test_a_tilde_form_stands_for_the_home(self, grep_world: GrepWorld, key: str) -> None:
        assert grep_denied(grep_world, {key: "~"})
        assert grep_denied(grep_world, {key: "~/.config"})
        assert not grep_denied(grep_world, {key: "~/proj"})

    @KEYS
    def test_a_relative_path_is_judged_against_every_root(self, grep_world: GrepWorld, key: str) -> None:
        home = str(grep_world.home)
        assert grep_denied(grep_world, {key: ".."}, [str(grep_world.project)])
        assert not grep_denied(grep_world, {key: ".."}, [str(grep_world.home / "a-home" / ".x")])
        for roots in ([str(grep_world.project), home], [home, str(grep_world.project)], [], None):
            assert grep_denied(grep_world, {key: ".config"}, roots)
        assert not grep_denied(grep_world, {key: ".config"}, [str(grep_world.project), str(grep_world.home / "src")])
        for roots in ([home], [home, str(grep_world.project)], []):
            assert not grep_denied(grep_world, {key: "src"}, roots)

    IMPLICIT_ROOTS = ["home-alone", "empty", "absent", "project-then-home", "home-then-project"]

    @pytest.mark.parametrize("shape", IMPLICIT_ROOTS)
    @pytest.mark.parametrize("tool_input", [{}, {"path": None}, {"file_path": None}, {"glob": "*.py"}], ids=str)
    def test_a_search_that_names_no_path_is_judged_by_its_roots_or_the_home(
        self, grep_world: GrepWorld, shape: str, tool_input: dict
    ) -> None:
        home, project = str(grep_world.home), str(grep_world.project)
        roots = {
            "home-alone": [home],
            "empty": [],
            "absent": None,
            "project-then-home": [project, home],
            "home-then-project": [home, project],
        }[shape]
        payload = grep_gate_payload(tool_input, roots)
        assert gate_denied_with(run_exposure(payload, grep_world.env), CREDENTIAL_GREP_DENY_TEXT)
        assert exit_and_output(run_exposure(grep_gate_payload(tool_input, [project]), grep_world.env)) == PRE_CALL_ALLOW

    @pytest.mark.parametrize("roots", [["proj"], ["{project}", "proj"], ["proj", "{project}"]])
    def test_a_root_that_is_not_absolute_takes_the_fault_text_whatever_the_call_names(
        self, grep_world: GrepWorld, roots: list
    ) -> None:
        shaped = [str(grep_world.project) if root == "{project}" else root for root in roots]
        result = run_exposure(grep_gate_payload({"path": str(grep_world.project)}, shaped), grep_world.env)
        assert gate_denied_with(result, CREDENTIAL_EXPOSURE_FAULT_TEXT)

    @pytest.mark.parametrize(
        "tool_input",
        [{"file_path": 5}, {"path": 5}, {"glob": 5}, {"path": ["a"]}, {"glob": {"a": 1}}, {"path": True}, "not an object"],
        ids=str,
    )
    def test_a_key_that_is_present_and_neither_null_nor_a_string_takes_the_fault_text(
        self, grep_world: GrepWorld, tool_input: object
    ) -> None:
        assert gate_denied_with(grep_world.grep(tool_input), CREDENTIAL_EXPOSURE_FAULT_TEXT)

    @pytest.mark.parametrize("field", ["glob-unit-separator", "root-unit-separator", "path-nul"])
    def test_a_unit_separator_or_nul_in_a_field_takes_the_fault_text(self, grep_world: GrepWorld, field: str) -> None:
        """The arm joins its fields with U+001F, so a value that holds one would shift the field boundaries."""
        project = str(grep_world.project)
        tool_input, roots = {
            "glob-unit-separator": ({"glob": "*.py\x1f/nowhere"}, []),
            "root-unit-separator": ({"glob": "*.py"}, [project + "\x1fx"]),
            "path-nul": ({"path": project + "\x00x"}, [project]),
        }[field]
        assert gate_denied_with(grep_world.grep(tool_input, roots), CREDENTIAL_EXPOSURE_FAULT_TEXT)

    @pytest.mark.skipif(not IS_MACOS, reason="the data-volume prefix exists on macOS only")
    @pytest.mark.parametrize("which", ["home", "parent", "config"])
    def test_a_data_volume_spelling_of_the_home_passes_the_home_check(self, grep_world: GrepWorld, which: str) -> None:
        """The residual the doc's Limitations names: a failure means the arm began meeting that spelling."""
        target = {"home": grep_world.home, "parent": grep_world.home.parent, "config": grep_world.home / ".config"}[which]
        spelled = DATA_VOLUME_PREFIX + str(target)
        if not os.path.exists(spelled) or not os.path.samefile(spelled, target):
            pytest.skip("the volume does not resolve the data-volume spelling")
        assert grep_denied(grep_world, {"path": str(target)})
        assert not grep_denied(grep_world, {"path": spelled})

    # --- through the shim ---

    def _shim(self, env: ShimEnv, tmp_path: Path, tool_input: dict, roots: list | None) -> dict:
        spec = copy.deepcopy(build_spec("grep_pre", _workspace(tmp_path)).cursor)
        spec["tool_input"] = {"pattern": "needle", **tool_input}
        if roots is None:
            del spec["workspace_roots"]
        else:
            spec["workspace_roots"] = roots
        args = hook_args("PreToolUse", mode="gate", script=CREDENTIAL_EXPOSURE_GATE, label=CREDENTIAL_GREP_LABEL)
        return shim_json(run_shim(env, spec, args, cwd=_scratch(tmp_path)))

    @pytest.mark.parametrize("roots", [[], None])
    def test_through_the_shim_a_search_with_no_path_and_no_root_is_judged_at_the_home_and_denied(
        self, tmp_path: Path, roots: list | None
    ) -> None:
        output = self._shim(gates_env(tmp_path), tmp_path, {}, roots)
        assert output["permission"] == "deny"
        assert CREDENTIAL_GREP_DENY_TEXT in output["agent_message"]

    def test_through_the_shim_both_path_keys_are_judged_with_a_passing_control(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        bad = str(root / ".env")
        clean = str(root / "src")
        for tool_input in ({"file_path": clean, "path": bad}, {"file_path": bad, "path": clean}):
            assert self._shim(env, tmp_path, tool_input, [str(root)])["permission"] == "deny"
        assert self._shim(env, tmp_path, {"file_path": clean, "path": clean}, [str(root)]) == {}
