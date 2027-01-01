"""Helpers shared by the relocate-claude-config.sh test modules.

Tests drive the REAL `stow`/`stow -D` binary (not a stub): stow's own symlink-adopt semantics are exactly
what the script's correctness depends on, and a fake stow would let a wrong working directory or -t/-d
targeting pass silently. This module shims the `claude` CLI on PATH, matching
test_update_claude_config_plugins.py's precedent. `_run_script` also shims `pgrep`, so that a session open
on the machine does not make a primary-form run refuse.

`_run_sourced` sources the script and calls its functions in one shell. It keeps the caller's PATH with no
`claude` shim, so a sourced call that can reach `claude` passes a `path=` that leads with a shim dir.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import textwrap
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import init_git_repo, isolated_git_env, link_bash_into, write_prewarmed_stub

from .conftest import _clean_env

_SCRIPT = Path(__file__).resolve().parents[1] / "relocate-claude-config.sh"
# The hang guard for the subprocess calls that pass it as `timeout`: a loop that never ends fails the test instead of stalling CI.
_SUBPROCESS_TIMEOUT_SECONDS = 60

# chmod 0o555 does not stop root from writing, so the unwritable-directory cases cannot fail as intended.
requires_non_root = pytest.mark.skipif(os.geteuid() == 0, reason="root ignores the read-only modes this case relies on")


# ---------------------------------------------------------------------------
# Fixtures: a fake claude-config checkout, real stow, and a claude CLI shim
# ---------------------------------------------------------------------------


def _make_repo(tmp_path: Path, name: str = "repo") -> Path:
    """A fake claude-config checkout with just enough shape for the script's
    canary check (.claude-plugin/marketplace.json), its own copy of the
    script under test (what the final `install -m 755` self-copy step
    reads from), one hook file (per-entry symlink probe target), and one
    ~/.local/bin wrapper (exercises stow's second target tree), plus one
    claude-skills package entry (the package every run also re-links)."""
    repo = tmp_path / name
    hooks_dir = repo / "claude" / ".claude" / "hooks"
    scripts_dir = repo / "claude" / ".claude" / "scripts"
    local_bin_dir = repo / "claude" / ".local" / "bin"
    plugin_dir = repo / ".claude-plugin"
    skill_dir = repo / "claude-skills" / "skills" / "example"
    hooks_dir.mkdir(parents=True)
    scripts_dir.mkdir(parents=True)
    local_bin_dir.mkdir(parents=True)
    plugin_dir.mkdir(parents=True)
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# example skill\n")

    (hooks_dir / "_lib.sh").write_text("# fake _lib.sh\n")
    shutil.copy2(_SCRIPT, scripts_dir / "relocate-claude-config.sh")
    (scripts_dir / "relocate-claude-config.sh").chmod(0o755)
    (local_bin_dir / "some-wrapper").write_text("#!/bin/bash\necho wrapper\n")
    (local_bin_dir / "some-wrapper").chmod(0o755)
    (plugin_dir / "marketplace.json").write_text('{"plugins": []}\n')
    return repo


def _fixture_env(tmp_path: Path) -> dict[str, str]:
    empty_xdg_config_home = tmp_path / "fixture-xdg-config-home"
    empty_xdg_config_home.mkdir(exist_ok=True)
    return isolated_git_env(_clean_env(), empty_xdg_config_home)


def _fixture_git(tmp_path: Path, cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=_fixture_env(tmp_path), capture_output=True, text=True, check=True
    ).stdout


def _make_git_checkout(tmp_path: Path, name: str = "old-repo", *, parent: Path | None = None) -> Path:
    repo = _make_repo(parent or tmp_path, name)
    init_git_repo(repo, branch="main", env=_fixture_env(tmp_path))
    _fixture_git(tmp_path, repo, "add", "-A")
    _fixture_git(tmp_path, repo, "commit", "-q", "-m", "seed")
    return repo


def _stow(repo: Path, home: Path, *, with_claude_skills: bool = False) -> subprocess.CompletedProcess:
    """Stow `repo`'s claude package into `home`, per-entry form (both
    target directories pre-created, matching install.sh's own tree-fold
    guard). `with_claude_skills` also stows the claude-skills package into
    ~/.claude with plain stow, as install.sh does, so ~/.claude/skills is one
    folded link into `repo`."""
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    (home / ".local" / "bin").mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["stow", "-v", "--adopt", "-t", str(home), "claude"],
        cwd=repo, check=True, capture_output=True, text=True, env=_script_env(home),
    )
    if with_claude_skills:
        # A real ~/.claude holds untracked state. With only stow-managed links
        # in it, `stow -D claude` refolds ~/.claude into a link to the
        # claude-skills package.
        (home / ".claude" / "untracked-state.txt").write_text("untracked\n")
        subprocess.run(
            ["stow", "-v", "-t", str(home / ".claude"), "claude-skills"],
            cwd=repo, check=True, capture_output=True, text=True, env=_script_env(home),
        )
    return result


_CLAUDE_PACKAGE = Path("claude") / ".claude"
_UNTRACKED_LISTING_WARNING_FRAGMENT = "could not list the untracked claude/.claude/ entries"

# Text the script prints that the test modules look for.
_UNSTOWING_FRAGMENT = "unstowing"
_MOVING_FRAGMENT = "moving"
_MV_FAILED_FRAGMENT = "mv failed"
_STOWING_AT_FRAGMENT = "stowing at"
_COULD_NOT_MOVE_FRAGMENT = "could not move"
_REAL_DIRECTORY_FRAGMENT = "is a real directory"
_CHECKOUT_MOVED_FRAGMENT = "The checkout moved to"
_DONE_FRAGMENT = "Done."
_RELINK_FAILED_FOR_FRAGMENT = "re-linking failed for:"
_NO_PRIMARY_RERUN_FRAGMENT = "The primary form must not be re-run."
_MARKETPLACE_ADD_FAILED_FRAGMENT = "marketplace registration failed adding"
_REMINDERS_FRAGMENT = "Reminders:"
_NOT_DONE_BY_COMMAND_FRAGMENT = "Not done by this command:"


def _checkout_with_untracked_entries(tmp_path: Path) -> tuple[Path, Path]:
    """Returns (home, checkout), the checkout stowed into home with these untracked entries planted afterwards:
    - `a.b`, a file whose name differs from the committed sibling `axb` only where the dot is, with a real file
      of the same name in ~/.claude;
    - `projects`, a directory that is not one of the names the script fixes, with a real directory of the same
      name in ~/.claude and a committed `.local/bin/projects` file whose path ends in that name;
    - `plans`, a directory, with ~/.claude/plans a relative link into it as Stow writes it;
    - a `__pycache__` file inside the committed `hooks`;
    - a top-level `.DS_Store`, which the stow always ignores, so the script gives it no notice.
    The root .gitignore names the first four, so each is ignored as well as untracked."""
    home = tmp_path / "home"
    checkout = _make_git_checkout(tmp_path, "old-repo")
    package = checkout / _CLAUDE_PACKAGE
    (package / "axb").write_text("tracked sibling\n")
    (checkout / "claude" / ".local" / "bin" / "projects").write_text("tracked wrapper\n")
    (checkout / ".gitignore").write_text("a.b\nprojects/\nplans/\n__pycache__/\n")
    _fixture_git(tmp_path, checkout, "add", "-A")
    _fixture_git(tmp_path, checkout, "commit", "-q", "-m", "tracked sibling and ignore file")
    _stow(checkout, home)
    (package / "a.b").write_text("package dotted file\n")
    (package / "projects").mkdir()
    (package / "projects" / "session.json").write_text("package project state\n")
    (package / "plans").mkdir()
    (package / "plans" / "plan.md").write_text("plan content\n")
    (package / "hooks" / "__pycache__").mkdir()
    (package / "hooks" / "__pycache__" / "_lib.pyc").write_text("bytecode\n")
    (package / ".DS_Store").write_text("package finder metadata\n")
    (home / ".claude" / "a.b").write_text("my dotted file\n")
    (home / ".claude" / "projects").mkdir()
    (home / ".claude" / "projects" / "mine.json").write_text("my project state\n")
    (home / ".claude" / "plans").symlink_to(os.path.relpath(package / "plans", home / ".claude"))
    return home, checkout


def _installed_git_checkout(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A home with a git checkout stowed into it, plus the claude shim dir. Returns (home, old_repo, bin_dir)."""
    home = tmp_path / "home"
    old_repo = _make_git_checkout(tmp_path)
    _stow(old_repo, home)
    bin_dir, _, _ = _claude_shim(tmp_path)
    return home, old_repo, bin_dir


def _stow_tree_folded(repo: Path, home: Path) -> subprocess.CompletedProcess:
    """Stow with ~/.claude deliberately NOT pre-created, so stow tree-folds
    it into a single symlink — the legacy form."""
    (home / ".local" / "bin").mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        ["stow", "-v", "--adopt", "-t", str(home), "claude"],
        cwd=repo, check=True, capture_output=True, text=True, env=_script_env(home),
    )


def _make_claude_shim(
    bin_dir: Path,
    marketplace_entries: list[dict],
    remove_log: Path,
    add_log: Path,
    fail_subcommands: frozenset[str] = frozenset(),
) -> None:
    """`fail_subcommands` may name only "add", which then exits non-zero
    instead of logging. No production path runs `remove`, so a test asserts
    its log stays empty."""
    marketplace_list_json = json.dumps(marketplace_entries)
    fail_subcommands_repr = repr(set(fail_subcommands))
    shim = textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys

        args = sys.argv[1:]
        fail_subcommands = {fail_subcommands_repr}

        def is_subcommand(*parts):
            return args[:len(parts)] == list(parts)

        if is_subcommand("plugin", "marketplace", "list") and "--json" in args:
            print({marketplace_list_json!r})
            sys.exit(0)

        if is_subcommand("plugin", "marketplace", "remove"):
            with open({str(remove_log)!r}, "a") as f:
                f.write(args[3] + chr(10))
            sys.exit(0)

        if is_subcommand("plugin", "marketplace", "add"):
            if "add" in fail_subcommands:
                print("simulated add failure", file=sys.stderr)
                sys.exit(1)
            # The path is passed as `--scope user -- <path>` (row H) so it is
            # always the last argument, regardless of flag order.
            with open({str(add_log)!r}, "a") as f:
                f.write(args[-1] + chr(10))
            sys.exit(0)

        print("Unhandled: " + str(args), file=sys.stderr)
        sys.exit(1)
    """)
    shim_path = bin_dir / "claude"
    shim_path.write_text(shim)
    shim_path.chmod(0o755)


def _read_log(log: Path) -> list[str]:
    if not log.exists():
        return []
    return [line for line in log.read_text().splitlines() if line]


def _script_env(home: Path, *path_dirs: Path) -> dict[str, str]:
    """The environment for a run against the fake `home`, with `path_dirs`
    (the claude shim dir, the installed-copy dir) ahead of the real PATH."""
    env = dict(os.environ)
    env["HOME"] = str(home)
    # Stow reads STOW_DIR ahead of its working directory, so an exported value would redirect every stow run.
    env.pop("STOW_DIR", None)
    if path_dirs:
        env["PATH"] = ":".join([*(str(path_dir) for path_dir in path_dirs), env["PATH"]])
    return env


def _write_shim(shim_dir: Path, name: str, body: str) -> Path:
    """Write `body` as the executable sh script `name` in `shim_dir`, and return the dir."""
    shim_dir.mkdir(exist_ok=True)
    write_prewarmed_stub(shim_dir / name, f"#!/bin/sh\n{body}")
    return shim_dir


# pgrep's status for "no process matched".
_PGREP_FINDS_NOTHING = "exit 1\n"


def _script_run_env(
    home: Path,
    *,
    bin_dir: Path | None = None,
    leading_path_dirs: Sequence[Path] = (),
    pgrep_body: str | None = _PGREP_FINDS_NOTHING,
    base_path: str | None = None,
) -> dict[str, str]:
    """The environment for a run of the whole script. PATH holds, in order, a `pgrep` stub running
    `pgrep_body` (none when it is None), `leading_path_dirs`, `bin_dir`, then `base_path` or the real PATH.
    The stub sits beside `home`, outside it."""
    path_dirs = [*leading_path_dirs, *([bin_dir] if bin_dir is not None else [])]
    if pgrep_body is not None:
        path_dirs.insert(0, _write_shim(home.parent / "pgrep-stub", "pgrep", pgrep_body))
    env = _script_env(home)
    if base_path is not None:
        env["PATH"] = base_path
    env["PATH"] = ":".join([*(str(path_dir) for path_dir in path_dirs), env["PATH"]])
    return env


def _run_script(
    *args: str,
    home: Path,
    bin_dir: Path | None = None,
    leading_path_dirs: Sequence[Path] = (),
    timeout: float | None = None,
    cwd: Path | None = None,
    pgrep_body: str | None = _PGREP_FINDS_NOTHING,
    base_path: str | None = None,
) -> subprocess.CompletedProcess:
    """Run the whole script against the fake `home`. `_script_run_env` builds its PATH, `timeout` ends a hung
    run as a failure, and `cwd` is the directory the script starts in."""
    env = _script_run_env(
        home, bin_dir=bin_dir, leading_path_dirs=leading_path_dirs, pgrep_body=pgrep_body, base_path=base_path
    )
    return subprocess.run(
        [str(_SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=timeout,
    )


def _last_nonempty_line(text: str) -> str:
    """The last line holding anything: the closing text ends with a newline."""
    return [line for line in text.splitlines() if line.strip()][-1]


def _claude_shim(
    tmp_path: Path,
    marketplace_entries: list[dict] | None = None,
    fail_subcommands: frozenset[str] = frozenset(),
) -> tuple[Path, Path, Path]:
    """Build a bin_dir with the claude shim installed; return (bin_dir, remove_log, add_log)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    remove_log = tmp_path / "remove.log"
    add_log = tmp_path / "add.log"
    _make_claude_shim(bin_dir, marketplace_entries or [], remove_log, add_log, fail_subcommands=fail_subcommands)
    return bin_dir, remove_log, add_log


_BACKUP_DIR_REFUSAL_FRAGMENTS = {
    "symlink": "already exists as a symlink",
    "regular file": "exists and is not a directory",
}


def _plant_unusable_backup_dir(
    home: Path, tmp_path: Path, kind: str
) -> tuple[Callable[[], object], object]:
    """Make $BACKUP_DIR a symlink to an empty directory or a regular file.
    Returns `(observe, untouched)`: `observe()` reads what the guard must
    leave alone, and equals `untouched` until something writes there."""
    backup_path = home / ".claude-config-relocate-backup"
    if kind == "symlink":
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        backup_path.symlink_to(elsewhere)
        return (lambda: list(elsewhere.iterdir())), []
    backup_path.write_text("not a directory\n")
    return backup_path.read_text, "not a directory\n"


# A space, a single quote, `$x` and one unpaired backtick: a double-quoted
# print of this path either expands `$x` or fails to parse.
_AWKWARD_DESTINATION_NAME = "new repo's $x`"


def _words_bash_reads_from(line: str) -> list[str]:
    result = subprocess.run(
        ["bash", "-c", 'eval "set -- $1"; printf "%s\\0" "$@"', "_", line],
        capture_output=True, text=True, check=True,
    )
    return result.stdout.split("\0")[:-1]


def _installed_copy_path(home: Path) -> Path:
    return home / ".local" / "bin" / "relocate-claude-config"


def _plant_installed_copy(home: Path, source: Path = _SCRIPT) -> None:
    """Install `source` as ./install.sh installs the script: a real-file copy at mode 755."""
    installed_copy = _installed_copy_path(home)
    installed_copy.parent.mkdir(parents=True, exist_ok=True)
    installed_copy.unlink(missing_ok=True)
    shutil.copy2(source, installed_copy)
    installed_copy.chmod(0o755)


def _repair_command_prefix(home: Path) -> list[str]:
    """The words a printed --repair command starts with."""
    return ["env", "-u", "CLAUDE_CONFIG_DIR", str(_installed_copy_path(home)), "--repair"]


def _assert_ends_with_repair_command(output: str, home: Path) -> None:
    prefix = _repair_command_prefix(home)
    assert _words_bash_reads_from(_last_nonempty_line(output))[: len(prefix)] == prefix


def _assert_hooks_link_into(home: Path, checkout: Path) -> None:
    assert (home / ".claude" / "hooks").resolve() == (checkout / _CLAUDE_PACKAGE / "hooks").resolve()


def _run_printed_retry_line(
    first_run_stderr: str, home: Path, bin_dir: Path, timeout: float | None = None
) -> subprocess.CompletedProcess:
    """Run the line a failed run's stderr ends with, as a user would. It runs
    only when it names the fake home's installed copy and that copy is there,
    so it cannot reach a real installed one."""
    installed_copy = _installed_copy_path(home)
    assert installed_copy.is_file() and not installed_copy.is_symlink(), f"no regular-file installed copy at {installed_copy}"
    printed_line = _last_nonempty_line(first_run_stderr)
    assert str(installed_copy) in _words_bash_reads_from(printed_line), f"not the fake home's copy: {printed_line}"
    return subprocess.run(
        ["bash", "-c", printed_line],
        capture_output=True, text=True, check=False,
        env=_script_env(home, home / ".local" / "bin", bin_dir), timeout=timeout,
    )


_LOG_NAME = ".claude-config-relocate.log"
_MANIFEST_NAME = ".claude-config-source"


def _log_lines(home: Path) -> list[str]:
    """The run log's records. Split on the newline only, so a control character inside one stays visible."""
    return (home / _LOG_NAME).read_text().split("\n")[:-1]


def _make_basic_tools_dir(tmp_path: Path) -> Path:
    """A dir holding only bash and the external tools a run needs to finish, so a PATH naming it alone
    makes `command -v` fail for claude, git, pgrep, python3 and env."""
    min_bin = tmp_path / "min_bin"
    min_bin.mkdir()
    for tool in ("readlink", "dirname", "basename", "mv", "mkdir", "stow", "install", "cat", "head", "tr"):
        tool_path = shutil.which(tool)
        if tool_path:
            (min_bin / tool).symlink_to(tool_path)
    link_bash_into(min_bin)
    return min_bin


@dataclass
class _RealSkillsDirScenario:
    home: Path
    bin_dir: Path
    args: list[str]
    resolved_destination: Path
    expects_allow_flag: bool


def _build_real_skills_dir_failure(
    tmp_path: Path, mode: str, *, inside_home: bool = True, typed: str = "canonical"
) -> _RealSkillsDirScenario:
    """A checkout whose `~/.claude/skills` is a real directory holding user
    content, so the claude-skills re-link refuses it. `typed` is how the
    destination is spelled on the command line: canonical, with a `..`
    segment, or through a symlinked parent. The latter two resolve to the
    canonical form."""
    home = tmp_path / "home"
    old_repo = _make_repo(tmp_path, "old-repo")
    _stow(old_repo, home)
    user_skill_dir = home / ".claude" / "skills" / "mine"
    user_skill_dir.mkdir(parents=True)
    (user_skill_dir / "SKILL.md").write_text("# my own skill\n")
    bin_dir, _, _ = _claude_shim(tmp_path)

    resolved_destination = (home if inside_home else tmp_path) / _AWKWARD_DESTINATION_NAME
    typed_destination = str(resolved_destination)
    if typed == "dotdot":
        (home / "sub").mkdir()
        typed_destination = f"{home}/sub/../{_AWKWARD_DESTINATION_NAME}"
    elif typed == "symlinked-parent":
        (home / "real-parent").mkdir()
        (home / "link-parent").symlink_to(home / "real-parent")
        resolved_destination = home / "real-parent" / _AWKWARD_DESTINATION_NAME
        typed_destination = str(home / "link-parent" / _AWKWARD_DESTINATION_NAME)

    allow_flags = [] if inside_home else ["--allow-outside-home"]
    if mode == "repair":
        old_repo.rename(resolved_destination)
        args = ["--repair", *allow_flags, typed_destination]
    else:
        args = [*allow_flags, typed_destination]
    return _RealSkillsDirScenario(
        home=home,
        bin_dir=bin_dir,
        args=args,
        resolved_destination=resolved_destination,
        expects_allow_flag=not inside_home,
    )


def _backup_entry_names(home: Path) -> list[str]:
    backup_dir = home / ".claude-config-relocate-backup"
    return sorted(entry.name for entry in backup_dir.iterdir()) if backup_dir.exists() else []


def _relocation_args_for_mode(tmp_path: Path, home: Path, old_repo: Path, mode: str) -> tuple[Path, list[str]]:
    """The destination and script args for a relocation run. Primary moves the
    checkout itself; repair first renames it to the destination, as if moved
    outside a Claude Code session."""
    if mode == "primary":
        new_repo = home / "new-repo"
        return new_repo, [str(new_repo)]
    new_repo = tmp_path / "new-repo"
    old_repo.rename(new_repo)
    return new_repo, ["--repair", "--allow-outside-home", str(new_repo)]


_BASH = shutil.which("bash") or "bash"


def _intercepting_function(tool: str, condition: str, body: str | None = None) -> str:
    """Bash text for a function that shadows `tool`. `condition` tests `$destination` (the last
    argument) and `$forced` (a flag argument before `--` holds an `f`). `body` runs when it holds
    and defaults to failing with a real-shaped message that names the destination."""
    if body is None:
        body = f"printf '{tool}: %s: Permission denied\\n' \"$destination\" >&2; return 1"
    return (
        f"{tool}() {{\n"
        '  local destination="${!#}" forced=false arg\n'
        '  for arg in "$@"; do\n'
        '    case "$arg" in --) break ;; -*f*) forced=true ;; esac\n'
        "  done\n"
        f"  if {condition}; then {body}; fi\n"
        f'  command {tool} "$@"\n'
        "}\n"
    )


@dataclass
class _SourcedRun:
    returncode: int
    stdout: str
    stderr: str
    call_outputs: list[str]
    call_statuses: list[int]
    tail: str


_CALL_MARKER = re.compile(r"\n@@CALL (\d+) (\d+)@@\n")


def _run_sourced(
    home: Path,
    steps: list[str | list[str]],
    *,
    cwd: Path,
    prelude: str = "",
    bare: bool = False,
    path: str | None = None,
) -> _SourcedRun:
    """Source the script and run `steps` in one shell: a `str` is a bash fragment, a `list` is one call's
    argv. A marker line after each call ends its output slice. By default each call is an `if` condition,
    as production runs the units, so errexit is off. `bare` calls it plain with errexit on, as production
    calls the runner."""
    lines = ['source "$1"', prelude]
    call_count = 0
    for step in steps:
        if isinstance(step, str):
            lines.append(step)
            continue
        command = shlex.join(step)
        if bare:
            lines += [command, "status=0"]
        else:
            lines.append(f"if {command}; then status=0; else status=$?; fi")
        lines.append(f'printf "\\n@@CALL {call_count} %s@@\\n" "$status"')
        call_count += 1
    env = _script_env(home)
    if path is not None:
        env["PATH"] = path
    completed = subprocess.run(
        [_BASH, "-c", "\n".join(lines), "relocate-claude-config", str(_SCRIPT)],
        cwd=cwd, capture_output=True, text=True, env=env, check=False, timeout=_SUBPROCESS_TIMEOUT_SECONDS,
    )
    parts = _CALL_MARKER.split(completed.stdout)
    return _SourcedRun(
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        call_outputs=parts[0::3][:-1],
        call_statuses=[int(status) for status in parts[2::3]],
        tail=parts[-1],
    )


def _stow_spy(tmp_path: Path, fail_unstow: bool = False) -> tuple[Path, Path]:
    """Build a dir holding a `stow` shim that logs each call's arguments, then runs the real stow.
    With `fail_unstow`, a call that unstows (`-D`) logs, then exits 2 without running stow.
    Returns (shim_dir, calls_log), for `leading_path_dirs`."""
    shim_dir = tmp_path / "stow-spy"
    shim_dir.mkdir()
    calls_log = tmp_path / "stow-calls.log"
    unstow_guard = '[ "$1" = -D ] && exit 2\n' if fail_unstow else ""
    shim = shim_dir / "stow"
    shim.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$*\" >> \"{calls_log}\"\n"
        f"{unstow_guard}"
        f"exec \"{shutil.which('stow')}\" \"$@\"\n"
    )
    shim.chmod(0o755)
    return shim_dir, calls_log
