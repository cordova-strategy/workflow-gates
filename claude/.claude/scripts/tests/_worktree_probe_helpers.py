"""Text that _worktree-lib.sh's probes set in WORKTREE_PROBE_REASON and their callers print."""


def no_git_reason(worktree_path) -> str:
    return f"{worktree_path} has no .git"
