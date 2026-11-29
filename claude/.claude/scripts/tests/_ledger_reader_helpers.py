"""Fixtures shared by the tests of the ledger reader: lines that make json.loads raise past a decode error, a
placeholder transcript path, and a runner for the real `review-ledger.sh append`."""
import subprocess
from pathlib import Path

import pytest
from helpers import SCRIPTS_DIR

from .conftest import _clean_env

_REVIEW_LEDGER_SH = SCRIPTS_DIR / "review-ledger.sh"
# Only has to exceed an append's normal latency under the parallel pass; no external document specifies it.
_APPEND_TIMEOUT_SECONDS = 60

OVER_LIMIT_INTEGER_LINE = '{"id": ' + "1" * 5000 + "}"
# Nested far past any interpreter's recursion limit, so no stack size or version change makes this line parse.
DEEPLY_NESTED_LINE = "[" * 3_000_000 + "]" * 3_000_000
_CASES = [
    ("deeply-nested", DEEPLY_NESTED_LINE, RecursionError),
    ("integer-over-the-digit-limit", OVER_LIMIT_INTEGER_LINE, ValueError),
]
LINES_OVER_DECODER_LIMITS = [pytest.param(line, error, id=case_id) for case_id, line, error in _CASES]
HOSTILE_LINES = [pytest.param(line, id=case_id) for case_id, line, _ in _CASES]


def fake_transcript_path(config_dir_root: Path, session_id: str) -> Path:
    """A placeholder transcript path: the ledger lookup reads only its stem
    (the session id) and walks three parents up to the config-dir root."""
    jsonl = config_dir_root / "projects" / "-home-user-testrepo" / f"{session_id}.jsonl"
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    jsonl.write_text("")
    return jsonl


def run_review_ledger_append(args: list[str], *, cwd: Path, home: Path) -> subprocess.CompletedProcess:
    """Runs the real `review-ledger.sh append code-review` with HOME set and CLAUDE_CONFIG_DIR unset.

    The environment comes from `_clean_env`, which drops direnv, gh-token and GIT_* variables.
    The run has a 60-second timeout.
    The caller checks the returned process, because a case may expect the append to fail.
    """
    return subprocess.run(
        ["bash", str(_REVIEW_LEDGER_SH), "append", "code-review", *args],
        cwd=cwd, env=_clean_env(HOME=str(home), CLAUDE_CONFIG_DIR=None),
        capture_output=True, text=True, timeout=_APPEND_TIMEOUT_SECONDS,
    )
