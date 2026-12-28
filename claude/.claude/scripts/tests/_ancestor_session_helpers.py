"""The corpus shared by the tests of the --this-repo arm that reads sessions filed above a
worktree.

The corpus is synthetic. This repo's worktree is `/w/parent/repo`, a foreign repo sits beside it at
`/w/parent/other`, and the sessions under test were started in `/w/parent`. Claude Code names a project
directory by replacing every non-alphanumeric character of the startup cwd with `-`, so the names below are
spelled out here instead of computed.
"""
from transcript_analysis import cwd_scope, scope

WORKTREE_PATH = "/w/parent/repo"
WORKTREE_SUBDIRECTORY_PATH = "/w/parent/repo/src/deep"
FOREIGN_PATH = "/w/parent/other"
# A checkout beside this repo whose name only starts with this repo's name.
SIBLING_PREFIX_PATH = "/w/parent/repo-fork"
# A linked worktree nested under the main one, so the main worktree's own slug is also an ancestor slug.
NESTED_WORKTREE_PATH = "/w/parent/repo/.claude/worktrees/feat"

WORKTREE_SLUG = "-w-parent-repo"
PARENT_SLUG = "-w-parent"
GRANDPARENT_SLUG = "-w"
SIBLING_PREFIX_SLUG = "-w-parent-repo-fork"
FOREIGN_SLUG = "-w-parent-other"


def with_cwd(rec: dict, cwd: str | None) -> dict:
    """Set a record's `cwd` in place and return it. `None` leaves the record without the field."""
    if cwd is not None:
        rec["cwd"] = cwd
    return rec


def assistant_turn_with_cwd(
    cwd: str | None, *, branch: str, minute: int | None, sidechain: bool = False, content: list | None = None,
) -> dict:
    # Imported here because conftest imports this module, so a top-level import would be circular.
    from .conftest import _asst, _attr_ts

    ts = None if minute is None else _attr_ts(minute)
    return with_cwd(_asst("claude-sonnet-5", branch=branch, sidechain=sidechain, ts=ts, content=content), cwd)


def _turn(cwd: str | None, *, text: str = "t", branch: str = "feat", minute: int | None = None) -> dict:
    return assistant_turn_with_cwd(cwd, branch=branch, minute=minute, content=[{"type": "text", "text": text}])


def _texts(records: list[dict]) -> list[str]:
    return [rec["message"]["content"][0]["text"] for rec in records]


def ancestor_scope_for(worktree_paths: list[str]) -> cwd_scope.AncestorCwdScope:
    """The ancestor-directory scope `--this-repo` builds for `worktree_paths`."""
    return cwd_scope.ancestor_cwd_scope(worktree_paths, scope._path_to_project_slug)
