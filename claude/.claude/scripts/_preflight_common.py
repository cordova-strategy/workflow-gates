from __future__ import annotations

import re
import subprocess
import sys


def _emit(lines: list[str]) -> None:
    # One write of UTF-8 bytes, so an encoding error never leaves partial output on stdout.
    sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _output_value(text: str) -> str:
    return text.removesuffix("\n")


def _fullmatches(pattern: str, value: str) -> bool:
    # fullmatch, not a `$`-anchored match, because `$` accepts a trailing newline.
    return re.fullmatch(pattern, value) is not None


def _run(argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    """The preflight scripts start every child process here.

    Output is decoded here, not by text mode, because text mode turns a lone CR or CRLF into "\\n".
    """
    completed = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    return subprocess.CompletedProcess(
        argv, completed.returncode, stdout=completed.stdout.decode("utf-8", errors="replace"), stderr=""
    )
