"""Shared scaffolding for tests that work with git repositories and worktrees: building them, and the
environments and processes those tests need."""
from __future__ import annotations

import contextlib
import os
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

from helpers import SKILLS_DIR, init_git_repo

# gh-credential env vars that must never leak from a contributor's real
# shell into a test's PATH-shimmed subprocess (see _base_test_env).
# NODE_AUTH_TOKEN is an npm-registry variable, not a gh one, but a container
# that provisions a classic PAT exports it carrying that identical secret,
# so it needs the same scrubbing.
_SENSITIVE_ENV_VARS = frozenset({
    "GH_TOKEN", "GH_HOST", "GH_REPO", "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_CONFIG_DIR",
    "CI_CHECKS_GH_TOKEN", "NODE_AUTH_TOKEN",
})


def _base_test_env() -> dict:
    """Inherited env with DIRENV_* and gh-credential vars stripped.

    Left as inherited, `direnv export bash` run from a test's tmp_path
    would emit the *revert* half of a contributor's real DIRENV_* diff,
    restoring a PATH without the test's own shim dir — the script's next
    `gh` call would be the contributor's real gh with their real token,
    against real GitHub.
    """
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("DIRENV_") and key not in _SENSITIVE_ENV_VARS
    }


_INHERITED_GIT_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def _clean_env(**overrides: str | None) -> dict[str, str]:
    """The base test env without inherited repository-selection variables; a None override removes the key."""
    env = {key: value for key, value in _base_test_env().items() if key not in _INHERITED_GIT_VARIABLES}
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, env=_clean_env(), capture_output=True, text=True, check=True
    ).stdout


def _git_commit_is_present(repo: Path, commit_sha: str, env: dict[str, str] | None = None) -> bool:
    return subprocess.run(
        ["git", "cat-file", "-e", f"{commit_sha}^{{commit}}"], cwd=repo, env=env, capture_output=True, timeout=60,
    ).returncode == 0


def _init_repo(path: Path, initial_branch: str = "main") -> None:
    """Initialise a git repo on `initial_branch` with a test identity and no commit."""
    # Defaulting the branch to "main" avoids depending on the system's
    # init.defaultBranch setting, which varies across git versions and CI environments.
    init_git_repo(path, branch=initial_branch)


# A skill name only a scratch repository tracks, which no allowlist read from this checkout may ever print.
OTHER_REPOSITORY_CANARY_SKILL = "canary-skill-of-the-other-repository"


def init_repository_tracking(
    repository_root: Path, *, tracked: Sequence[str], untracked: Sequence[str] = (),
) -> Path:
    """A git repository whose index holds the `tracked` relative paths and whose tree also holds the `untracked` ones."""
    _init_repo(repository_root)
    for relative_path in (*tracked, *untracked):
        tracked_file = repository_root / relative_path
        tracked_file.parent.mkdir(parents=True, exist_ok=True)
        tracked_file.write_text("---\nname: x\n---\n")
    if tracked:
        subprocess.run(["git", "add", "--", *tracked], cwd=repository_root, check=True)
    return repository_root


def init_repository_tracking_canary_skill(repository_root: Path) -> Path:
    """A git repository that tracks `OTHER_REPOSITORY_CANARY_SKILL` as a project skill."""
    return init_repository_tracking(
        repository_root, tracked=[f".claude/skills/{OTHER_REPOSITORY_CANARY_SKILL}/SKILL.md"],
    )


def first_skill_directory_on_disk() -> str:
    """The first skill directory name under `claude-skills/skills/`, read from disk and not from the git index the
    allowlist reads, so the expected name comes from a source the code under test does not read."""
    return min(path.parent.name for path in SKILLS_DIR.glob("*/SKILL.md"))


def _commit(repo: Path, message: str = "commit") -> None:
    (repo / "file.txt").write_text(message + "\n")
    subprocess.run(["git", "add", "file.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True)


def _make_repo_with_remote(tmp_path: Path, default_branch: str = "main") -> tuple[Path, Path]:
    """Return (local_repo, bare_remote) with origin configured and default branch set."""
    bare = tmp_path / "remote.git"
    bare.mkdir()
    subprocess.run(["git", "init", "--bare", "-q", f"--initial-branch={default_branch}"], cwd=bare, check=True)

    local = tmp_path / "local"
    _init_repo(local, initial_branch=default_branch)
    _commit(local, "init")
    subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=local, check=True)
    subprocess.run(["git", "push", "-q", "-u", "origin", default_branch], cwd=local, check=True)
    # Set origin/HEAD so a caller relying on it can resolve the default branch
    subprocess.run(["git", "remote", "set-head", "origin", default_branch], cwd=local, check=True)
    return local, bare


_STACKED_BRANCH = "feat/own"


def _commit_new_file(repo: Path, file_name: str) -> None:
    (repo / file_name).write_text(f"{file_name} content\n")
    subprocess.run(["git", "add", file_name], cwd=repo, env=_clean_env(), check=True)
    subprocess.run(["git", "commit", "-q", "-m", f"add {file_name}"], cwd=repo, env=_clean_env(), check=True)


def _make_stacked_repo(tmp_path: Path, stack_base: str = "stack", *, key_value: str | None = None) -> tuple[Path, Path]:
    """Three tiers: the default tip, `stack_base` adding base.txt, and
    _STACKED_BRANCH (checked out) adding own.txt. Both branches are pushed.
    The branch's gh-merge-base key is set to stack_base unless key_value
    overrides it."""
    local, bare = _make_repo_with_remote(tmp_path)
    subprocess.run(["git", "checkout", "-q", "-b", stack_base], cwd=local, check=True)
    _commit_new_file(local, "base.txt")
    subprocess.run(["git", "push", "-q", "origin", stack_base], cwd=local, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", _STACKED_BRANCH], cwd=local, check=True)
    _commit_new_file(local, "own.txt")
    subprocess.run(["git", "push", "-q", "origin", _STACKED_BRANCH], cwd=local, check=True)
    subprocess.run(
        ["git", "config", f"branch.{_STACKED_BRANCH}.gh-merge-base", stack_base if key_value is None else key_value],
        cwd=local, check=True,
    )
    return local, bare


def _make_feature_branch(repo: Path, branch_name: str, return_to: str = "main") -> None:
    """Create and push a feature branch in repo, then return to return_to."""
    subprocess.run(["git", "checkout", "-q", "-b", branch_name], cwd=repo, check=True)
    _commit(repo, f"work on {branch_name}")
    subprocess.run(["git", "push", "-q", "origin", branch_name], cwd=repo, check=True)
    subprocess.run(["git", "checkout", "-q", return_to], cwd=repo, check=True)


def _make_worktree(repo: Path, branch_name: str, wt_path: Path) -> None:
    """Add a linked worktree for branch_name at wt_path."""
    subprocess.run(
        ["git", "worktree", "add", str(wt_path), branch_name],
        cwd=repo,
        check=True,
    )


# The submodule's path, and also its `.gitmodules` name because `submodule add` gets no `--name`.
_SUBMODULE_NAME = "sm"


def _make_submodule_worktree(
    tmp_path: Path, branch: str, wt_path: Path, *, populate: bool
) -> tuple[Path, Path]:
    """Return (local_repo, bare_remote) where `branch` is checked out in a
    linked worktree at wt_path whose tree carries one submodule, `_SUBMODULE_NAME`.
    With populate=True the submodule is initialized in the worktree, so
    `git worktree remove` refuses it; otherwise it stays uninitialized."""
    submodule_remote = tmp_path / "submodule-remote.git"
    submodule_remote.mkdir()
    subprocess.run(["git", "init", "--bare", "-q", "--initial-branch=main"], cwd=submodule_remote, check=True)
    submodule_seed = tmp_path / "submodule-seed"
    _init_repo(submodule_seed)
    _commit(submodule_seed, "submodule content")
    subprocess.run(["git", "push", "-q", str(submodule_remote), "main"], cwd=submodule_seed, check=True)

    local, bare = _make_repo_with_remote(tmp_path)
    allow_file_protocol = ["git", "-c", "protocol.file.allow=always"]
    subprocess.run(
        [*allow_file_protocol, "submodule", "add", "-q", str(submodule_remote), _SUBMODULE_NAME], cwd=local, check=True,
    )
    subprocess.run(["git", "commit", "-q", "-m", "add submodule"], cwd=local, check=True)
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)
    _make_feature_branch(local, branch)
    subprocess.run(["git", "branch", "-D", branch], cwd=bare, check=True)
    _make_worktree(local, branch, wt_path)
    if populate:
        subprocess.run([*allow_file_protocol, "submodule", "update", "--init", "-q"], cwd=wt_path, check=True)
    return local, bare


def _lock_worktree(repo: Path, wt_path: Path, reason: str | None) -> None:
    """`git worktree lock` wt_path, with `--reason` when reason is not None."""
    command = ["git", "worktree", "lock", str(wt_path)]
    if reason is not None:
        command += ["--reason", reason]
    subprocess.run(command, cwd=repo, env=_clean_env(), check=True, capture_output=True)


def _break_worktree_git_link(wt_path: Path) -> None:
    """Point wt_path's `.git` file at a git dir that does not exist, so every git
    command run inside the worktree fails."""
    (wt_path / ".git").write_text("gitdir: /nonexistent/gitdir\n")


def _make_runner_worktree_with_main_on(repo: Path, runner_path: Path, branch_in_main_checkout: str) -> None:
    """Add a linked worktree at runner_path on a new branch `feat/runner`, then check
    out branch_in_main_checkout in repo. A script run from runner_path is in a
    linked worktree while the main checkout holds branch_in_main_checkout."""
    subprocess.run(
        ["git", "worktree", "add", "-q", "-b", "feat/runner", str(runner_path), "main"],
        cwd=repo, check=True,
    )
    subprocess.run(["git", "checkout", "-q", branch_in_main_checkout], cwd=repo, check=True)


def _worktree_lock_states(repo: Path) -> dict[Path, bool]:
    """Map each worktree `git worktree list --porcelain` registers for repo, by
    resolved path, to whether its record carries a `locked` line."""
    listing = subprocess.run(
        ["git", "worktree", "list", "--porcelain"], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout
    lock_states: dict[Path, bool] = {}
    for record in listing.strip().split("\n\n"):
        lines = record.splitlines()
        worktree_path = Path(lines[0].removeprefix("worktree ")).resolve()
        lock_states[worktree_path] = any(line == "locked" or line.startswith("locked ") for line in lines[1:])
    return lock_states


def _leave_modules_directory_in_worktree_git_dir(wt_path: Path) -> None:
    """Create an empty `modules` directory in the linked worktree's own git dir,
    the leftover that makes `git worktree remove` refuse the worktree."""
    worktree_git_dir = subprocess.run(
        ["git", "rev-parse", "--absolute-git-dir"], cwd=wt_path, capture_output=True, text=True, check=True,
    ).stdout.strip()
    (Path(worktree_git_dir) / "modules").mkdir()


def _make_worktree_without_git_entry(tmp_path: Path, *, locked: bool = False) -> tuple[Path, Path]:
    """Return (local_repo, wt_path): a clean linked worktree for `feat/no-dot-git`,
    nested in the main checkout the way this repo lays them out, with its `.git`
    file removed. The main checkout excludes the nested directory from its status,
    so a status run that walks up from the worktree reports a clean repo. The
    worktree is locked first when `locked` is set."""
    local, _ = _make_repo_with_remote(tmp_path)
    _make_feature_branch(local, "feat/no-dot-git")
    wt_path = local / ".claude" / "worktrees" / "no-dot-git-tree"
    _make_worktree(local, "feat/no-dot-git", wt_path)
    if locked:
        _lock_worktree(local, wt_path, None)
    with (local / ".git" / "info" / "exclude").open("a") as exclude_file:
        exclude_file.write(".claude/\n")
    (wt_path / ".git").unlink()
    return local, wt_path


@contextlib.contextmanager
def _live_process_in(cwd: Path) -> Iterator[subprocess.Popen]:
    """Run a sleeping process with working directory `cwd`, so the worktree-in-use
    check sees a live process there; terminate and reap it on exit."""
    holder = subprocess.Popen(["sleep", "120"], cwd=str(cwd))
    try:
        yield holder
    finally:
        holder.terminate()
        holder.wait()


def _dead_pid() -> int:
    """Return a pid that is guaranteed not to be running."""
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid
