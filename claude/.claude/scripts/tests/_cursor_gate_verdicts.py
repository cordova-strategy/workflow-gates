"""The readers of a gate script's PreToolUse output that the adapter's gate test files share."""

from __future__ import annotations

import json
import subprocess

from ._cursor_gates_helpers import reason_core


def is_deny_envelope(result: subprocess.CompletedProcess) -> bool:
    if result.returncode != 0 or not result.stdout.strip():
        return False
    output = json.loads(result.stdout)["hookSpecificOutput"]
    return output["hookEventName"] == "PreToolUse" and output["permissionDecision"] == "deny"


def deny_reason_of(result: subprocess.CompletedProcess) -> str:
    """The reason of a gate script's deny envelope, which must be exit 0 with a `PreToolUse` `deny` envelope."""
    assert is_deny_envelope(result), (result.returncode, result.stdout, result.stderr)
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]


def gate_denied_with(result: subprocess.CompletedProcess, text: str) -> bool:
    """True when the script's deny envelope carries `text` after its `Blocked by <label> gate: ` lead."""
    return is_deny_envelope(result) and reason_core(deny_reason_of(result)) == text


# A gate that allows prints nothing, and `verdict_of` reports that silence as this word.
ALLOW = "allow"


def verdict_of(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 0, (result.returncode, result.stderr)
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] if result.stdout else ALLOW
