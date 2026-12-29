"""Helpers shared by the tests of the `--this-repo` admission rule and of the scope resolution that uses it."""
import argparse

from .conftest import _asst, _write_jsonl

_MODEL = "claude-sonnet-4-6"
_WORKTREES_INFIX = "--claude-worktrees-"


def _write_session_dirs(root, *names):
    """One session per named project directory under `root`, with the directory name as its branch."""
    for name in names:
        project_dir = root / name
        project_dir.mkdir(parents=True)
        _write_jsonl(project_dir / "s.jsonl", [_asst(_MODEL, branch=name)])


def _branches_read(sessions):
    return sorted({rec["gitBranch"] for _jsonl, records in sessions for rec in records})


def _this_repo_args(slugs, **extra):
    return argparse.Namespace(this_repo=True, projects="*", _this_repo_slugs=slugs, **extra)
