"""Fixtures shared by the tests of the ledger reader: lines that make json.loads raise past a decode error, a
placeholder transcript path, runners for the real `review-ledger.sh append`, and the repo arrangement they run in."""
import subprocess
from pathlib import Path

import pytest
from helpers import SCRIPTS_DIR, init_git_repo_with_commit
from hooks.tests.conftest import _seed_session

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

    Every append passes `--pass-kind staged`, which the writer requires and none of these readers' cases depends on.
    The caller checks the returned process, because a case may expect the append to fail.
    """
    return subprocess.run(
        ["bash", str(_REVIEW_LEDGER_SH), "append", "code-review", "--pass-kind", "staged", *args],
        cwd=cwd, env=_clean_env(HOME=str(home), CLAUDE_CONFIG_DIR=None),
        capture_output=True, text=True, timeout=_APPEND_TIMEOUT_SECONDS,
    )


def append_finding(repo: Path, home: Path, finding: str, round_number: int) -> subprocess.CompletedProcess:
    """Appends one ADDRESS finding with the real writer. The caller checks the returned process."""
    return run_review_ledger_append(
        ["--finding", finding, "--disposition", "ADDRESS", "--rationale", "fixed inline", "--source", "foo.py:12",
         "--round", str(round_number), "--reviewer", "staff-sdet"],
        cwd=repo, home=home,
    )


def init_repo_with_seeded_session(
    repo_parent: Path, home: Path, session_id: str, *, on_feature_branch: bool = False, **seed_file_options: str,
) -> Path:
    """Creates `repo_parent / "repo"` with one commit on `main` and seeds `session_id` under `home`.

    The writer keys the ledger file by session on `main` and by branch on `feature`, which `on_feature_branch` checks out.
    `seed_file_options` (`file_name`, `content`) shape the committed seed file.
    """
    repo = init_git_repo_with_commit(repo_parent / "repo", branch="main", **seed_file_options)
    if on_feature_branch:
        subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
    _seed_session(home, session_id)
    return repo
