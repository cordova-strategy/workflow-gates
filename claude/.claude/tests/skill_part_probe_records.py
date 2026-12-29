"""Claude Code's and Cursor's hook payloads in the shapes `docs/skill-part-loading-behavior.md` records.

Every value is synthetic. The skill-part recorder, gate and round-trip suites import it.
It holds plain values and functions that return them.
"""

from __future__ import annotations

import json

PLACEHOLDER_ROOT = "/placeholder/"
PLACEHOLDER_CWD = PLACEHOLDER_ROOT + "project"
PLACEHOLDER_TRANSCRIPT_PATH = PLACEHOLDER_ROOT + "transcripts/session.jsonl"
PLACEHOLDER_PART_PATH = PLACEHOLDER_ROOT + "config/skills/code-review/parts/ALPHA.md"

MAIN_SESSION_ID = "synthetic-main-session-01"
FORK_SESSION_ID = "synthetic-fork-session-02"
SUBAGENT_AGENT_ID = "a0000000000000001"
SIBLING_AGENT_ID = "a0000000000000002"

INVALID_IDS = {
    "non-ascii-letter": "session-é",
    "non-ascii-digit": "session-١",
    "dot": "session.1",
    "slash": "session/1",
    "space": "session 1",
    "empty": "",
}

# File names that are not a skill part's: a part's stem is `[A-Z][A-Z0-9_]*` and its suffix `.md`.
REFUSED_PART_NAMES = ("notes_A.md", "checklist.md", "_HIDDEN.md", "2ND.md", "WITH-DASH.md", "ACCENT_É.md")

CURSOR_CONVERSATION_ID = "conv-0000-4000-8000-11"
CURSOR_NATIVE_SESSION_ID = "conv-0000-4000-8000-12"
# The `content_length` a whole Read and a five-line Read of the probe file reported.
CURSOR_WHOLE_CONTENT_LENGTH = 17981
CURSOR_RANGED_CONTENT_LENGTH = 254


def _claude_context(hook_event_name: str, session_id: str, agent_id: str | None) -> dict:
    """The keys Claude Code's tool events share. A subagent's event adds `agent_id` and `agent_type`."""
    context = {
        "cwd": PLACEHOLDER_CWD,
        "effort": {"level": "medium"},
        "context_window": {"context_window_size": 200000},
        "hook_event_name": hook_event_name,
        "model": "placeholder-model",
        "permission_mode": "default",
        "prompt_id": "prompt-placeholder",
        "session_id": session_id,
        "tool_use_id": "tool-use-placeholder",
        "transcript_path": PLACEHOLDER_TRANSCRIPT_PATH,
    }
    if agent_id is not None:
        context["agent_id"] = agent_id
        context["agent_type"] = "placeholder-agent"
    return context


def claude_read_response(file_path: str) -> dict:
    content = "# Placeholder heading\nplaceholder line\n"
    line_count = content.count("\n") + 1
    return {
        "type": "text",
        "file": {
            "content": content,
            "filePath": file_path,
            "numLines": line_count,
            "startLine": 1,
            "totalLines": line_count,
        },
    }


def claude_read_payload(
    file_path: str = PLACEHOLDER_PART_PATH,
    *,
    session_id: str = MAIN_SESSION_ID,
    agent_id: str | None = None,
    offset: int | None = None,
    limit: int | None = None,
) -> dict:
    """A PostToolUse Read. A ranged one adds `offset` and `limit` to `tool_input`."""
    tool_input: dict = {"file_path": file_path}
    if offset is not None:
        tool_input["offset"] = offset
    if limit is not None:
        tool_input["limit"] = limit
    return {
        **_claude_context("PostToolUse", session_id, agent_id),
        "duration_ms": 5,
        "tool_name": "Read",
        "tool_input": tool_input,
        "tool_response": claude_read_response(file_path),
    }


def claude_bash_payload(command: str, *, session_id: str = MAIN_SESSION_ID, agent_id: str | None = None) -> dict:
    """A PreToolUse Bash. Only the main context's carries `tool_input.description`."""
    tool_input = {"command": command}
    if agent_id is None:
        tool_input["description"] = "placeholder description"
    return {**_claude_context("PreToolUse", session_id, agent_id), "tool_name": "Bash", "tool_input": tool_input}


def claude_session_start_payload(source: str, *, session_id: str = MAIN_SESSION_ID, agent_id: str | None = None) -> dict:
    """A SessionStart of `source`. A subagent's own compaction carries the main context's session id."""
    payload: dict = {
        "cwd": PLACEHOLDER_CWD,
        "hook_event_name": "SessionStart",
        "session_id": session_id,
        "source": source,
        "transcript_path": PLACEHOLDER_TRANSCRIPT_PATH,
    }
    if source == "compact":
        payload["model"] = "placeholder-model"
        payload["prompt_id"] = "prompt-placeholder"
        if agent_id is not None:
            payload["agent_id"] = agent_id
            payload["agent_type"] = "placeholder-agent"
    elif source in ("resume", "fork"):
        payload["context_tokens"] = 1000
        payload["estimated_cache_write_usd"] = 0.01
        payload["prompt_cache_likely_expired"] = False
        payload["seconds_since_last_response"] = 5
    return payload


def cursor_read_payload(
    file_path: str = PLACEHOLDER_PART_PATH,
    *,
    conversation_id: str = CURSOR_CONVERSATION_ID,
    content_length: int = CURSOR_WHOLE_CONTENT_LENGTH,
    workspace_root: str = PLACEHOLDER_CWD,
) -> dict:
    """Cursor's `postToolUse` Read. A whole and a ranged Read differ only by `content_length`."""
    return {
        "conversation_id": conversation_id,
        "generation_id": "generation-placeholder",
        "session_id": CURSOR_NATIVE_SESSION_ID,
        "tool_use_id": "tool-use-placeholder",
        "model_id": "headless",
        "cursor_version": "headless",
        "model": "headless",
        "duration": 5,
        "hook_event_name": "postToolUse",
        "tool_name": "Read",
        # The capture cut `file_path` to its last four components, so this absolute form is invented.
        "tool_input": {"file_path": file_path},
        "tool_output": json.dumps({"file_path": file_path, "content_length": content_length}),
        # The capture dropped the next three fields, so their values and types are invented.
        "transcript_path": PLACEHOLDER_TRANSCRIPT_PATH,
        "user_email": "placeholder-user",
        "workspace_roots": [workspace_root],
    }


def cursor_marked_read_payload(
    file_path: str,
    *,
    conversation_id: str,
    parent_conversation_id: str,
    workspace_root: str = PLACEHOLDER_CWD,
) -> dict:
    """A marked call's Read, never observed: no captured payload carried `parent_agent_id`."""
    payload = cursor_read_payload(file_path, conversation_id=conversation_id, workspace_root=workspace_root)
    payload["parent_agent_id"] = parent_conversation_id
    return payload


def cursor_ranged_input_read_payload(
    file_path: str,
    *,
    offset: int,
    limit: int,
    conversation_id: str = CURSOR_CONVERSATION_ID,
    workspace_root: str = PLACEHOLDER_CWD,
) -> dict:
    """A Read whose `tool_input` holds `offset` and `limit`, never observed: each captured one held `file_path` alone."""
    payload = cursor_read_payload(file_path, conversation_id=conversation_id, workspace_root=workspace_root)
    payload["tool_input"] = {"file_path": file_path, "offset": offset, "limit": limit}
    return payload
