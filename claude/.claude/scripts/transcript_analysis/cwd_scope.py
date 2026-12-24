"""Per-record `cwd` tests: containment in this repo's worktrees, for sessions filed under an ancestor of one, and
whether a detached-`HEAD` turn ran in its branch's checkout.

A session filed above the repo has a project directory no worktree slug matches, and that one directory can
hold sessions from several repos. A record's `cwd` field is what tells them apart. For when a session is filed
above the repo, see `docs/transcript-analysis.md` § "Terms".

No dependency on scope.py: it imports this module.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path, PurePosixPath
from typing import NamedTuple

# Each branch a session's main thread recorded, set-aside names left out, mapped to its home: the first absolute `cwd`
# it was recorded in, or None when no record of it carries one.
BranchHomes = dict[str, str | None]


class AncestorCwdScope(NamedTuple):
    """The project-dir names to read under per-record filtering, that filter, and what the reader keeps about each
    session before filtering it."""

    slugs: frozenset[str]
    record_in_repo: Callable[[dict], bool]
    # By transcript path: the branches read from all of a session's records, those the filter drops included.
    branch_homes_by_transcript: dict[Path, BranchHomes]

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
        branch_homes_by_transcript={},
    )


def _conventional_worktree_main_checkout(path: str) -> str | None:
    """The main checkout for the last `.claude/worktrees/<name>` segment of an absolute path at or under one, or None."""
    if not os.path.isabs(path):
        return None
    parts = PurePosixPath(path).parts
    for index in range(len(parts) - 3, 0, -1):
        if parts[index] == ".claude" and parts[index + 1] == "worktrees":
            return str(PurePosixPath(*parts[:index]))
    return None


def _valid_cwd(rec: dict) -> str | None:
    """A record's `cwd` when it is a string holding an absolute path, else None."""
    cwd = rec.get("cwd")
    return cwd if isinstance(cwd, str) and os.path.isabs(cwd) else None


def head_turn_ran_in_branch_checkout(turn_cwd: str | None, branch: str, branch_home: str) -> bool:
    """Whether a turn at `turn_cwd` ran in the worktree or main checkout of `branch`, first recorded at `branch_home`.

    Paths are compared as text, segment by segment, with no filesystem call, because reports read sessions whose
    directories are gone.
    """
    if turn_cwd is None:
        return False
    turn_path = PurePosixPath(turn_cwd)
    home_path = PurePosixPath(branch_home)
    home_checkout = _conventional_worktree_main_checkout(branch_home)
    turn_checkout = _conventional_worktree_main_checkout(turn_cwd)
    if turn_checkout is None:
        return turn_path.is_relative_to(home_checkout or branch_home)
    # The turn ran in a worktree, which counts only when it is the branch's own.
    if home_checkout is None:
        # A home outside every worktrees folder gives the branch the folder named for it in the main checkout. A home
        # below that checkout's root does not show where the root is, so the turn's path names it.
        return home_path.is_relative_to(turn_checkout) and turn_path.is_relative_to(
            PurePosixPath(turn_checkout, ".claude", "worktrees", branch)
        )
    return turn_checkout == home_checkout and (
        turn_path.is_relative_to(home_path) or home_path.is_relative_to(turn_path)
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
