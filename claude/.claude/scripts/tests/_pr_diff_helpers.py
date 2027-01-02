"""Git and shim helpers, mostly for the tests of pr-diff-against-base.sh and of the review-reuse library it sources."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest
from helpers import DIFF_FILE_LINE_PREFIX, isolated_git_env

from ._git_worktree_helpers import _clean_env, _git

# Path to the script under test (resolved relative to this file)
_SCRIPT = Path(__file__).parent.parent / "pr-diff-against-base.sh"


def _mv_shim_source(fail_when_path_contains: str) -> str:
    """Return source for an `mv` shim that fails only when one of its
    arguments contains fail_when_path_contains, delegating to the real mv
    otherwise -- lets a test force one mv call to fail (mktemp having
    already succeeded) while a different mv call in the same run still
    succeeds normally."""
    real_mv = shutil.which("mv")
    assert real_mv is not None
    return textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import subprocess
        import sys
        args = sys.argv[1:]
        if any({fail_when_path_contains!r} in a for a in args):
            sys.exit(1)
        sys.exit(subprocess.run([{real_mv!r}] + args).returncode)
    """)


def _make_mv_shim(tmp_path: Path, fail_when_path_contains: str) -> Path:
    shim_dir = tmp_path / "mv_shim"
    shim_dir.mkdir()
    (shim_dir / "mv").write_text(_mv_shim_source(fail_when_path_contains))
    (shim_dir / "mv").chmod(0o755)
    return shim_dir


def _env_with_shim_dir(shim_dir: Path) -> dict[str, str]:
    return {**os.environ, "PATH": os.pathsep.join([str(shim_dir), os.environ["PATH"]])}


def _run_script(
    repo: Path,
    env: dict,
    *,
    staged: bool = False,
    record: bool = False,
    diff_file: bool = False,
    extra_args: list[str] | None = None,
) -> subprocess.CompletedProcess:
    args = [str(_SCRIPT)]
    if staged:
        args.append("--staged")
    if record:
        args.append("--record")
    if diff_file:
        args.append("--diff-file")
    if extra_args:
        args.extend(extra_args)
    return subprocess.run(
        args, cwd=str(repo), env=env, capture_output=True, text=True, check=False,
    )


def _repo_hash(repo: Path) -> str:
    repo_root = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return hashlib.sha256(repo_root.encode()).hexdigest()


def _diff_file_announced_path(stderr: str) -> str:
    """Extract the path from stderr's `DIFF_FILE: <path>` line.

    Raises rather than returning None on absence -- an unconditional lookup,
    not a generator expression that would let a caller's assertion pass
    vacuously against a script that silently dropped the flag."""
    path_line_start = f"{DIFF_FILE_LINE_PREFIX} "
    for line in stderr.splitlines():
        if line.startswith(path_line_start):
            return line[len(path_line_start) :]
    raise AssertionError(f"no {DIFF_FILE_LINE_PREFIX} line in stderr: {stderr!r}")


def _isolate_ambient_git_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Apply helpers.isolated_git_env to this process, so every git call a test makes or causes runs under it."""
    isolated = isolated_git_env(_clean_env(), tmp_path / "empty-xdg-config-home")
    for name in set(os.environ) - set(isolated):
        monkeypatch.delenv(name)
    for name, value in isolated.items():
        monkeypatch.setenv(name, value)


def _git_output(repo: Path, *args: str) -> str:
    """Stripped stdout of a git call in `repo` that must succeed."""
    return _git(repo, *args).strip()


def _commit_files(repo: Path, message: str, files: dict[str, str | bytes]) -> str:
    for relative_path, content in files.items():
        target = repo / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode() if isinstance(content, str) else content)
    _git_output(repo, "add", "-A")
    _git_output(repo, "commit", "-q", "-m", message)
    return _git_output(repo, "rev-parse", "HEAD")


def _commit_on_main(repo: Path, files: dict[str, str | bytes], *, remove: tuple[str, ...] = ()) -> None:
    _git_output(repo, "checkout", "-q", "main")
    for relative_path in remove:
        _git_output(repo, "rm", "-q", relative_path)
    _commit_files(repo, "move main", files)
    _git_output(repo, "checkout", "-q", "feat")


def _land_on_main_and_rebase(repo: Path, commit: str) -> None:
    """Land a copy of `commit` on main, so the rebase drops the branch's own as already applied."""
    _git_output(repo, "checkout", "-q", "main")
    _git_output(repo, "cherry-pick", commit)
    _git_output(repo, "checkout", "-q", "feat")
    _git_output(repo, "rebase", "-q", "main")
    assert _git_output(repo, "rev-list", "--count", "main..feat") == "1", "control: the rebase dropped the fix"


def _stack_on_parent(repo: Path) -> None:
    _git_output(repo, "checkout", "-q", "-b", "parent", "main")
    _commit_files(repo, "parent", {"parent.txt": "added by the parent\n"})
    _git_output(repo, "checkout", "-q", "-B", "feat", "parent")


def _squash_merge_parent(repo: Path) -> None:
    _git_output(repo, "checkout", "-q", "main")
    _git_output(repo, "merge", "-q", "--squash", "parent")
    _git_output(repo, "commit", "-q", "-m", "squash parent")
    _git_output(repo, "checkout", "-q", "feat")


def _numbered_lines(replacements: dict[int, str] | None = None) -> str:
    """Twenty lines `line 1` to `line 20`, each number in `replacements` carrying its text instead."""
    replacements = replacements or {}
    return "".join(f"{replacements.get(number, f'line {number}')}\n" for number in range(1, 21))


def _start_conflicted_sync(repo: Path, *sync_args: str) -> None:
    result = subprocess.run(["git", *sync_args], cwd=repo, capture_output=True, text=True, check=False)
    assert result.returncode == 1, f"control: expected a conflict: {result.stdout}{result.stderr}"


def _finish_conflicted_rebase(repo: Path, resolutions: dict[str, str | bytes]) -> None:
    for relative_path, content in resolutions.items():
        target = repo / relative_path
        target.write_bytes(content.encode() if isinstance(content, str) else content)
    _git_output(repo, "add", "-A")
    result = subprocess.run(
        ["git", "rebase", "--continue"], cwd=repo, env={**os.environ, "GIT_EDITOR": "true"},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, f"rebase --continue failed: {result.stdout}{result.stderr}"
