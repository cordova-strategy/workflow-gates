"""Extraction of install.sh's marker-delimited blocks, and the tools its presence check requires."""
from __future__ import annotations

from helpers import REPO_ROOT

_INSTALL_SH = REPO_ROOT / "install.sh"

_PRESENCE_FIXTURE_START = "# INSTALL_TEST_FIXTURE: presence-check — start\n"
_PRESENCE_FIXTURE_END = "# INSTALL_TEST_FIXTURE: presence-check — end"

# Every tool in install.sh's presence-check loop.
PRESENCE_CHECK_TOOLS = ("stow", "git", "gh", "jq", "sha256sum", "claude", "python3")


def _extract_marked_block(fixture_start: str, fixture_end: str) -> str:
    install_text = _INSTALL_SH.read_text()
    start = install_text.find(fixture_start)
    assert start != -1, f"{fixture_start!r} not found in {_INSTALL_SH}"
    end = install_text.find(fixture_end, start)
    assert end != -1, f"{fixture_end!r} not found after start marker in {_INSTALL_SH}"
    return install_text[start + len(fixture_start) : end]


def _extract_presence_check_block() -> str:
    return _extract_marked_block(_PRESENCE_FIXTURE_START, _PRESENCE_FIXTURE_END)
