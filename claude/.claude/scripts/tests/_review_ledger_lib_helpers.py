"""Runners that call `_review-ledger-lib.sh` functions, and a ledger-file writer, for the tests of that library."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from pathlib import Path

from helpers import CLAUDE_DIR, SCRIPTS_DIR

_HOOKS_LIB = CLAUDE_DIR / "hooks" / "_lib.sh"
_LIB = SCRIPTS_DIR / "_review-ledger-lib.sh"


def _bash(
    body: str, *, stdin: str | None = None, env: dict | None = None, cwd: Path | None = None,
) -> subprocess.CompletedProcess:
    """Run `body` after sourcing the two libs under `set -u`. The process exit
    status is the last command's. Output is decoded without newline
    translation, so a carriage return in a rendered PR body survives."""
    script = f"set -u\n. {shlex.quote(str(_HOOKS_LIB))}\n. {shlex.quote(str(_LIB))}\n{body}\n"
    completed = subprocess.run(
        ["bash", "-c", script], capture_output=True, input=None if stdin is None else stdin.encode(),
        env={**os.environ, **(env or {})}, cwd=cwd, check=False,
    )
    return subprocess.CompletedProcess(
        completed.args, completed.returncode, completed.stdout.decode(), completed.stderr.decode(),
    )


def _call(function: str, *args: str, **kwargs) -> subprocess.CompletedProcess:
    return _bash(f"{function} " + " ".join(shlex.quote(arg) for arg in args), **kwargs)


def _write_ledger(path: Path, rows: list[dict], *, raw_lines: list[str] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(row) for row in rows] + (raw_lines or [])
    path.write_text("".join(line + "\n" for line in lines))
    return path
