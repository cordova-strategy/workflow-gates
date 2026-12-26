"""Synthetic review-marks stores that the runner and scorer test files share.

Directory and file names are spelled out here rather than imported, so a renamed store path fails a test.
"""
from __future__ import annotations

import json
from pathlib import Path

PATCH_NEAR_AND_FAR = """\
diff --git a/src/widget.py b/src/widget.py
index 111..222 100644
--- a/src/widget.py
+++ b/src/widget.py
@@ -9,2 +9,3 @@ def near_the_citation():
 context_near
+added_near
 context_near_after
@@ -900,2 +901,3 @@ def far_from_the_citation():
 context_far
+added_far
 context_far_after
"""


def use_two_roots(monkeypatch, tmp_path: Path) -> tuple[Path, Path]:
    """Two empty config dirs declared in a synthetic roots file, the first one active. The first also sorts first, so
    its cases and projects are numbered first."""
    roots = (tmp_path / "config-one", tmp_path / "config-two")
    for root in roots:
        root.mkdir()
    roots_file = tmp_path / "transcript-config-dirs"
    roots_file.write_text("".join(f"{root}\n" for root in roots))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(roots_file))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(roots[0]))
    return roots


def key_path(root: Path, repo_dir: str, item: str) -> Path:
    return root / "review-eval-keys" / repo_dir / item / "key.json"


def write_key(root: Path, repo_dir: str, item: str, **fields) -> None:
    record = {
        "item": int(item.removeprefix("item-")), "mark": "fix", "tier": "fix", "label_flags": [], "stratum": "A",
        "logged_disposition": "ADDRESS", "project": "project-alpha", "cluster": "cluster-a", "repo": "/nonexistent/repo",
        **fields,
    }
    path = key_path(root, repo_dir, item)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record))


def case_dir(root: Path, repo_dir: str, item: str) -> Path:
    return root / "review-eval-cases" / repo_dir / item


def write_case(
    root: Path, repo_dir: str, item: str, *, finding: str = "SYNTHETIC-FINDING", source: str = "src/widget.py:10-11",
    excerpt: str = "10: SYNTHETIC-EXCERPT\n", hunks: str = PATCH_NEAR_AND_FAR,
) -> Path:
    directory = case_dir(root, repo_dir, item)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "finding.json").write_text(json.dumps({"finding": finding, "source": source}))
    (directory / "excerpt.txt").write_text(excerpt)
    (directory / "hunks.patch").write_text(hunks)
    return directory


def results_root(root: Path) -> Path:
    return root / "review-eval-results"


def result_path(root: Path, arm: str, repo_dir: str, item: str, rep: int) -> Path:
    return results_root(root) / arm / repo_dir / item / f"rep-{rep}.json"


def write_result(
    root: Path, arm: str, repo_dir: str, item: str, rep: int, verdict: str | None, *, status: str = "ok",
    model: str = "model-x", rule_sha256: str = "a" * 64, resolved_model: str = "model-x-resolved",
    unruled_prompt_sha256: str = "c" * 64,
) -> None:
    path = result_path(root, arm, repo_dir, item, rep)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "status": status, "verdict": verdict, "model": model, "rule_sha256": rule_sha256,
        "resolved_model": resolved_model, "unruled_prompt_sha256": unruled_prompt_sha256,
    }))
