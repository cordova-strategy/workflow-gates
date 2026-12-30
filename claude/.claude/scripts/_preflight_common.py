"""The stdout write and child-process helpers that sibling scripts share."""
from __future__ import annotations

import subprocess
import sys


def _emit(lines: list[str]) -> None:
    # One write of UTF-8 bytes, so an encoding error never leaves partial output on stdout.
    sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _output_value(text: str) -> str:
    return text.removesuffix("\n")


def _run(argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    """The preflight scripts start every child process here. Child stderr is captured and never relayed.

    Output is decoded here, not by text mode, because text mode turns a lone CR or CRLF into "\\n".
    """
    completed = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    return subprocess.CompletedProcess(
        argv, completed.returncode, stdout=completed.stdout.decode("utf-8", errors="replace"), stderr=""
    )
