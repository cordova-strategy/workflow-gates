"""The Cursor adapter's active-set entry format and the allowlist table the gate tests plant, shared by the hooks and scripts
test trees.

A non-test module, like _cursor_payloads.py. Every planted entry comes from `plant_entry`, which spells the entry format out
as literals: the shim writes that format outside the process under test, so a test that took it from the shim's own
constants would pass whatever the shim wrote.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

# The entry format: the set's directory under the state dir, and the entry's keys.
ACTIVE_SET_DIR = "active-set"
ENTRY_ID_KEY = "subagent_id"
ENTRY_TYPE_KEY = "subagent_type"
ENTRY_HOST_KEY = "host_pid"
# The most characters a start's type or id may hold.
ENTRY_FIELD_MAX_CHARS = 256
# The most bytes an entry file may hold: two fields of 256 characters at 12 bytes each, plus 128 bytes for the keys and host PID.
ENTRY_MAX_BYTES = 6272
# The install record's key for the allowlist table.
AGENT_TOOLS_RECORD_KEY = "agent_tools"
# The Recovery entry headings that the shim's and the gate's attribution denies name.
STALE_ENTRY_HEADING_TEXT = "A stale active-set entry"
UNATTRIBUTED_HEADING_TEXT = "An unattributed-subagent deny"

PARENT_ID = "conv-0000-4000-8000-12"

# The roster types the rows use, and an allowlist table in the shape `install` records. `general-purpose` has no agent file.
REVIEW_ONLY_TYPE = "staff-backend-engineer"
# Holds Edit, which the allowlist gate treats as permitting a Write, so only `deny-plan-writer-off-plan-writes.sh` denies
# its Write. A Write-deny control needs a type without that class, such as WEB_TOOLS_TYPE.
PLAN_WRITER_TYPE = "plan-architect"
# A roster type whose `tools:` line omits Bash (claude/.claude/agents/comment-discipline-reviewer.md). It holds Write.
NO_BASH_TYPE = "comment-discipline-reviewer"
CODE_WRITER_TYPE = "code-writer"
PERMISSIVE_TYPE = "general-purpose"
# A table type whose list holds the MCP and web tools, named as the gate receives them.
WEB_TOOLS_TYPE = "web-reader"
AGENT_TOOLS_TABLE = {
    REVIEW_ONLY_TYPE: ["Read", "Grep", "Glob", "Bash", "Write"],
    PLAN_WRITER_TYPE: ["Read", "Grep", "Glob", "Bash", "Edit"],
    NO_BASH_TYPE: ["Read", "Grep", "Glob", "Write"],
    CODE_WRITER_TYPE: ["Read", "Grep", "Glob", "Bash", "Edit", "Write"],
    WEB_TOOLS_TYPE: ["Read", "MCP:fixture-tool", "WebFetch", "WebSearch"],
    "no-tools-line": None,
}


def entry_file_name(subagent_id: str) -> str:
    return hashlib.sha256(subagent_id.encode("utf-8")).hexdigest()


class HoldsStateDir(Protocol):
    """A shim env or an install world: anything naming the adapter's state dir."""

    @property
    def state_dir(self) -> Path: ...


def set_dir(env: HoldsStateDir, parent_id: str = PARENT_ID) -> Path:
    return env.state_dir / ACTIVE_SET_DIR / parent_id


def plant_entry(
    env: HoldsStateDir,
    subagent_type: str,
    subagent_id: str,
    *,
    parent_id: str = PARENT_ID,
    host_pid: object = None,
    raw: bytes | None = None,
    extra: dict | None = None,
    name: str | None = None,
) -> Path:
    """Writes one entry file under its digest name, or under `name`. `raw` replaces the file's bytes, and `host_pid` is
    stored as given."""
    directory = set_dir(env, parent_id)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / (name if name is not None else entry_file_name(subagent_id))
    if raw is None:
        document = {ENTRY_ID_KEY: subagent_id, ENTRY_TYPE_KEY: subagent_type, **(extra or {})}
        if host_pid is not None:
            document[ENTRY_HOST_KEY] = host_pid
        raw = json.dumps(document).encode()
    path.write_bytes(raw)
    return path
