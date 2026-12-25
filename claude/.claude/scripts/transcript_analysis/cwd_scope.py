"""Per-record `cwd` containment for sessions filed under an ancestor of this repo's worktrees.

A session filed above the repo has a project directory no worktree slug matches, and that one directory can
hold sessions from several repos. A record's `cwd` field is what tells them apart. For when a session is filed
above the repo, see `docs/transcript-analysis.md` § "Terms".

No dependency on scope.py: it imports this module.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple


class AncestorCwdScope(NamedTuple):
    """The project-dir names to read under per-record filtering, and that filter."""

    slugs: frozenset[str]
    record_in_repo: Callable[[dict], bool]

    def filtered_names(self, exact_slugs: Iterable[str]) -> frozenset[str]:
        """The names read under the filter. A name that is also an exact slug is read unfiltered instead."""
        return self.slugs.difference(exact_slugs)


def ancestor_directories(worktree_paths: Iterable[str]) -> list[Path]:
    """Every proper ancestor directory of each worktree path, as listed and as resolved, without duplicates.

    Both forms are included because the harness slugs the startup cwd it saw, which may be either spelling of a
    symlinked path.
    """
    ancestors: dict[Path, None] = {}
    for listed in worktree_paths:
        for path in (Path(listed), Path(listed).resolve()):
            for parent in path.parents:
                ancestors[parent] = None
    return list(ancestors)


def ancestor_cwd_scope(worktree_paths: Sequence[str], slug_for_path: Callable[[str], str]) -> AncestorCwdScope:
    """The project dirs of sessions filed above the worktrees, each read only for records whose cwd is in one.

    A name is an exact slug of an ancestor directory, never a glob, so a sibling checkout's directory is outside.
    """
    return AncestorCwdScope(
        slugs=frozenset(slug_for_path(str(ancestor)) for ancestor in ancestor_directories(worktree_paths)),
        record_in_repo=cwd_within_worktrees(worktree_paths),
    )


def cwd_within_worktrees(worktree_paths: Iterable[str]) -> Callable[[dict], bool]:
    """Build a predicate that is true for a record whose `cwd` is at or under one of `worktree_paths`.

    Both sides are resolved and compared by path segment, not `str.startswith`, so a sibling sharing a name
    prefix is outside. A line that is not an object, a record with no `cwd`, a non-string or relative one, or one that
    cannot be resolved is outside: the filter fails closed.
    """
    worktree_roots = tuple(Path(path).resolve() for path in worktree_paths)
    # Many records share one cwd value, so resolve each distinct value once.
    resolved_by_cwd: dict[str, Path | None] = {}

    def record_in_repo(rec: dict) -> bool:
        cwd = rec.get("cwd") if isinstance(rec, dict) else None
        if not isinstance(cwd, str) or not os.path.isabs(cwd):
            return False
        if cwd not in resolved_by_cwd:
            try:
                resolved_by_cwd[cwd] = Path(cwd).resolve()
            except (OSError, ValueError, RuntimeError):
                resolved_by_cwd[cwd] = None
        resolved = resolved_by_cwd[cwd]
        return resolved is not None and any(resolved == root or root in resolved.parents for root in worktree_roots)

    return record_in_repo
