"""Tests that check-claude-md-length.sh's byte cap leaves room under Codex's limit."""
from __future__ import annotations

from .test_check_claude_md_length import (
    _GLOBAL_CLAUDE_MD_BYTE_LIMIT_RE,
    CHECK_CLAUDE_MD_LENGTH_HOOK,
)

# The 32 KiB Codex project_doc_max_bytes default, recorded in
# claude-skills/skills/ai-instruction-and-memory-files/REFERENCES.md § "OpenAI".
CODEX_PROJECT_DOC_MAX_BYTES = 32768


def test_byte_limit_leaves_room_below_codex_project_doc_max_bytes():
    """Codex stops adding files once an AGENTS.md chain's combined size
    reaches project_doc_max_bytes, so a cap at or above that default
    leaves no room for the rest of the chain."""
    match = _GLOBAL_CLAUDE_MD_BYTE_LIMIT_RE.search(CHECK_CLAUDE_MD_LENGTH_HOOK.read_text())
    assert match, "GLOBAL_CLAUDE_MD_BYTE_LIMIT assignment not found in hook source"
    byte_limit = int(match.group(1))
    assert byte_limit < CODEX_PROJECT_DOC_MAX_BYTES, (
        f"hook byte limit {byte_limit} must stay strictly below the Codex "
        f"project_doc_max_bytes default {CODEX_PROJECT_DOC_MAX_BYTES}, "
        "or a chain's other files get no room"
    )
