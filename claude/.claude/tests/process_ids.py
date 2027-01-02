"""Process ids for tests in more than one test tree."""

from __future__ import annotations

import subprocess


def _dead_pid() -> int:
    """Not a guessed number, which a live process might hold."""
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid
