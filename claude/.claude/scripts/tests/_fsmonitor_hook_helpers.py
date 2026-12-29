"""Test setup for checking that a script's git calls run no `core.fsmonitor` program."""
from __future__ import annotations

import shlex
from pathlib import Path


def fsmonitor_marker_hook(tmp_path: Path) -> tuple[Path, Path]:
    """Returns (marker, hook): an fsmonitor hook that creates the marker whenever git runs it."""
    marker = tmp_path / "fsmonitor-ran"
    hook = tmp_path / "fsmonitor-hook"
    hook.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(marker))}\n")
    hook.chmod(0o755)
    return marker, hook
