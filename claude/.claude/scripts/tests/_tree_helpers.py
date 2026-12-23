"""File-tree helpers shared by the test-selection and timing-split tests."""
from __future__ import annotations

import subprocess
from pathlib import Path

from helpers import REPO_ROOT


def _write_tree(root: Path, files: dict[str, str]) -> list[str]:
    """Writes each repo-relative path under root and returns the paths sorted."""
    for relpath, content in files.items():
        path = root / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return sorted(files)


def _real_repo_files() -> list[str]:
    """Every tracked or untracked-and-unignored file on disk in this checkout."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    )
    return sorted(path for path in set(listed.stdout.split("\0")) if path and (REPO_ROOT / path).is_file())
