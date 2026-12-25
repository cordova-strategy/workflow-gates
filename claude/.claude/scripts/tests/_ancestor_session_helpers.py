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


def ancestor_scope_for(worktree_paths: list[str]) -> cwd_scope.AncestorCwdScope:
    """The ancestor-directory scope `--this-repo` builds for `worktree_paths`."""
    return cwd_scope.ancestor_cwd_scope(worktree_paths, scope._path_to_project_slug)
