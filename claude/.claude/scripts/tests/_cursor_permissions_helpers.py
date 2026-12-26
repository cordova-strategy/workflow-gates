"""What the settings-permissions gate's test files share: its path, label and texts, a fixture `permissions` object, and the
planting of a home that holds a `~/.claude/settings.json`."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from helpers import HOOKS_DIR

from ._cursor_gates_helpers import ADAPTER_DIR, HOOKS_LIBRARY_FILES, run_gate_script

PERMISSIONS_GATE = ADAPTER_DIR / "gate-settings-permissions.sh"
PERMISSIONS_LABEL = "permissions-deny"
PERMISSIONS_LIB_NAME = "_settings-permissions-lib.sh"

# The texts the gate prints, spelled out here and not read from the script. None of them quotes part of the payload.
DENY_LEAD = "Blocked by settings-permissions gate: "
DENY_TEXT = (
    "this command matches a permissions.deny entry of ~/.claude/settings.json, so it is denied. Do not run it or a variant "
    "of it. If the task needs the command, the engineer runs it in a separate terminal outside this session. A line of the "
    "command text that starts with the command of an entry, such as a message or heredoc body line, is enough to match. Put "
    "such text in a file that you write with your file-write tool, and pass the file by path."
)
ASK_TEXT = (
    "this command matches a permissions.ask entry of ~/.claude/settings.json, which the engineer must approve. The engineer "
    "runs the command in a separate terminal outside this session, from the working directory of this session and with the "
    'CLAUDE_CONFIG_DIR of this session. Get both values from one Shell call that runs pwd and echo "$CLAUDE_CONFIG_DIR", and '
    "give them to the engineer in chat with the command. Do no step that needs the command until the engineer says it ran. "
    "Once the engineer says it ran, go on with the task without running the command yourself."
)
LIB_SOURCE_FAULT_TEXT = "could not source _settings-permissions-lib.sh"
RECOVERY_HEADING = "A permissions-deny fault on every Shell call"
RECOVERY_CLAUSE = f'Recovery entry "{RECOVERY_HEADING}" in docs/cursor-adapter.md of the claude-config repository'
FAULT_TEXT = (
    "could not check this call against the permissions in ~/.claude/settings.json, for example because that file is absent, "
    "unreadable or not valid JSON, so it is denied. Retry this call once, since a write in progress can cause it. If it is "
    f"denied again, stop and tell the engineer in chat. The engineer follows {RECOVERY_CLAUSE}."
)
# The one Shell call the ask text tells the agent to run, for the working directory and the routed config dir.
PIN_CALL_COMMAND = 'pwd && echo "$CLAUDE_CONFIG_DIR"'
# The gate's validity guard, and the diagnostic the doc's Recovery entry gives as `jq -e -s '<filter>' ~/.claude/settings.json`.
SETTINGS_SHAPE_FILTER = (
    'length == 1 and (.[0] | type == "object" and ((.permissions // {}) | type == "object" and '
    'all((.deny // []), (.ask // []); type == "array" and all(type == "string"))))'
)

# Stand-in command words that no shipped entry holds.
WORD_GLOB_DENIED = "frobnicate"
WORD_BARE_DENIED = "widget"
WORD_UNLISTED = "gizmo"
ASK_COMMAND = "tune dial"
GLOB_DENY_ENTRY = f"{WORD_GLOB_DENIED} *"
FIXTURE_PERMISSIONS = {
    "deny": [f"Bash({GLOB_DENY_ENTRY})", f"Bash({WORD_BARE_DENIED})"],
    "ask": [f"Bash({ASK_COMMAND})"],
}
# The glob deny entry's matching command, the ask entry's command, and the glob deny entry's near miss.
FIXTURE_DENY_COMMAND = f"{WORD_GLOB_DENIED} x"
FIXTURE_ASK_COMMAND = ASK_COMMAND
FIXTURE_NEAR_MISS = f"{WORD_GLOB_DENIED}s x"


def copy_gate_beside_hooks(gate: Path, tmp_path: Path, extra_library_files: tuple[str, ...] = ()) -> tuple[Path, Path]:
    """Copies `gate` to `<tmp_path>/scripts/cursor-adapter/` beside `<tmp_path>/hooks/`, which holds a copy of each hooks
    library file the gates need and of each of `extra_library_files`. Returns the gate copy and the hooks copy."""
    gate_copy = tmp_path / "scripts" / "cursor-adapter" / gate.name
    hooks_copy = tmp_path / "hooks"
    gate_copy.parent.mkdir(parents=True)
    hooks_copy.mkdir()
    shutil.copy2(gate, gate_copy)
    for name in (*HOOKS_LIBRARY_FILES, *extra_library_files):
        shutil.copy2(HOOKS_DIR / name, hooks_copy / name)
    return gate_copy, hooks_copy


def write_settings(home: Path, content: object) -> None:
    """Writes `<home>/.claude/settings.json` from raw bytes, or as JSON from any other value."""
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())


def home_env(home: Path, base: dict | None = None) -> dict:
    """An environment, from `base` or the process's own, whose `HOME` is `home`."""
    return {**(os.environ if base is None else base), "HOME": str(home)}


def run_under_fixture_home(script: Path, payload: object, env: dict | None = None) -> subprocess.CompletedProcess:
    """Runs `script` under a home whose settings file holds the fixture `permissions`, with `env` as the base environment."""
    with tempfile.TemporaryDirectory() as home:
        write_settings(Path(home), {"permissions": FIXTURE_PERMISSIONS})
        return run_gate_script(script, payload, home_env(Path(home), env))
