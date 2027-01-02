"""Collect-only pytest runs, for tests that check which node ids an invocation selects."""

from __future__ import annotations

import subprocess
import sys

from helpers import REPO_ROOT

SHELL_LINT_TEST_NODE_ID = (
    "claude/.claude/hooks/tests/test_shellcheck.py::TestRepoIsClean::test_all_discovered_files_pass_shellcheck"
)

# Bounds a hung collection; no vendor value applies.
_COLLECTION_TIMEOUT_SECONDS = 120


def collected_node_ids(pytest_args: list[str]) -> list[str]:
    # `--verbosity=-1` overrides any `-v` in `pytest_args`, so collect-only prints one node id per line.
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", *pytest_args, "--collect-only", "--verbosity=-1"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False, timeout=_COLLECTION_TIMEOUT_SECONDS,
    )
    assert completed.returncode == 0, (
        f"collect-only of `pytest {' '.join(pytest_args)}` failed ({completed.returncode}); "
        f"stdout tail: {completed.stdout[-2000:]!r}; stderr tail: {completed.stderr[-2000:]!r}"
    )
    return [line.strip() for line in completed.stdout.splitlines() if "::" in line]
