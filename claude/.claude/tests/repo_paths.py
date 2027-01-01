"""The tracked-file listing and CI's skip list, for tests in more than one test tree."""

from __future__ import annotations

import subprocess

from helpers import REPO_ROOT

# The paths SKIP_REGEX in .github/workflows/tests.yml is meant to match.
# Spelled out rather than read from the workflow, so a change there fails test_ci_path_filter.py.
CI_SKIPPED_PATHS = frozenset({"LICENSE", "CHANGELOG.md", "CODE_OF_CONDUCT.md"})


def tracked_paths(*pathspecs: str) -> list[str]:
    """Repo-relative paths git tracks, limited to `pathspecs` when any are given."""
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *pathspecs],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [path for path in listing.split("\0") if path]
