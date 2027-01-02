"""Shared scaffolding for tests that run a script against stand-in commands on PATH, or that need a real tool
present or absent."""
from __future__ import annotations

import os
import shlex
import shutil
import textwrap
import uuid
from pathlib import Path

from helpers import CI_INSTALL_STOW_STEP_NAME, CI_ZSH_INSTALL_STEP, require_real_binary

from ._git_worktree_helpers import _base_test_env

# Tools the scripts under test (cleanup-merged-branches.sh, ci-watch.sh) and
# _worktree-lib.sh need on a normal (non-lsof, non-usage-error) run — mirrors
# TestGhMissing's min_bin list. mktemp and rm are ci-watch.sh's own additions.
# Both are unconditional on every run, backing its STDERR_FILE capture and
# matching EXIT trap. Symlinking only these into a curated directory keeps the
# absent-direnv PATH free of a real direnv without also losing any other
# tool that happens to share direnv's install directory (e.g. git, via the
# same package-manager prefix).
_TOOLS_NEEDED_WITHOUT_DIRENV = (
    "git", "python3", "bash", "grep", "awk", "sed", "dirname", "mktemp", "rm",
)


def require_direnv() -> None:
    """Guard for a test that needs a real direnv binary, not a shim."""
    require_real_binary("direnv", CI_INSTALL_STOW_STEP_NAME)


def require_zsh() -> None:
    """Guard for a test that needs a real zsh: skip locally when zsh isn't
    installed, but hard-fail in this repo's own CI.

    Checks only that a zsh is on PATH. It does not show that the workflow's
    pinned-zsh step ran, which a runner image that ships zsh would hide.
    """
    require_real_binary("zsh", CI_ZSH_INSTALL_STEP)


def _curated_path_without_direnv(tmp_path: Path) -> str:
    curated_dir = tmp_path / f"curated_bin_{uuid.uuid4().hex}"
    curated_dir.mkdir()
    for tool in _TOOLS_NEEDED_WITHOUT_DIRENV:
        tool_path = shutil.which(tool)
        if tool_path:
            (curated_dir / tool).symlink_to(tool_path)
    return str(curated_dir)


def _noop_direnv_shim_source() -> str:
    """Default direnv shim installed for every test: `export bash` exits 0
    with no output, modeling a directory with no identity-bearing .envrc.
    Tests exercising direnv's own export payload pass their own source via
    _shimmed_env's direnv_source parameter."""
    return textwrap.dedent("""\
        #!/usr/bin/env python3
        import sys
        sys.exit(0)
    """)


def _shimmed_env(
    tmp_path: Path,
    gh_shim_source_text: str,
    *,
    direnv_source: str | None = None,
    direnv_present: bool = True,
) -> dict:
    """Build the credential-scrubbed, PATH-shimmed env for a test's `gh` invocation.

    direnv_present=False replaces the inherited PATH with a curated
    directory holding only the tools the script needs, none of them
    `direnv` — deterministic on machines with and without direnv actually
    installed, and immune to direnv sharing an install prefix with a tool
    the script does need (e.g. git).
    """
    shim_dir = tmp_path / f"shim_{uuid.uuid4().hex}"
    shim_dir.mkdir()

    gh_shim = shim_dir / "gh"
    gh_shim.write_text(gh_shim_source_text)
    gh_shim.chmod(0o755)

    if direnv_present:
        direnv_shim = shim_dir / "direnv"
        direnv_shim.write_text(direnv_source or _noop_direnv_shim_source())
        direnv_shim.chmod(0o755)
        base_path = os.environ.get("PATH", "")
    else:
        base_path = _curated_path_without_direnv(tmp_path)

    new_path = os.pathsep.join([str(shim_dir), base_path])
    return {**_base_test_env(), "PATH": new_path}


def _direnv_shim_source_static_export(name: str, value: str) -> str:
    """direnv shim that unconditionally exports one NAME=VALUE on `export
    bash`, regardless of cwd — for tests that only need one export to
    reach (or be safely rejected by) the calling shell. Shared by
    test_cleanup_merged_branches.py and test_ci_watch.py's own direnv-
    resolution tests, so neither carries a second, possibly-drifting copy."""
    quoted_value = shlex.quote(value)
    return textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys
        args = sys.argv[1:]
        if args[:2] == ["export", "bash"]:
            print("export {name}={quoted_value}")
        sys.exit(0)
    """)


def _direnv_shim_source_unconditional_unset(name: str) -> str:
    """direnv shim that unconditionally emits `unset NAME` on `export
    bash`, regardless of cwd — models direnv leaving a container's
    identity behind when the current directory has no matching .envrc.
    Shared by test_cleanup_merged_branches.py and test_ci_watch.py's own
    direnv-resolution tests, so neither carries a second, possibly-drifting
    copy."""
    return textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys
        args = sys.argv[1:]
        if args[:2] == ["export", "bash"]:
            print("unset {name}")
        sys.exit(0)
    """)


def _direnv_shim_source_exits_nonzero_with_unset_payload(name: str = "GH_TOKEN") -> str:
    """direnv shim modeling a non-`allow`ed .envrc: `export bash` exits 1
    but still writes an unset payload to stdout. The exit-status guard
    load_repo_environment (cleanup-merged-branches.sh) and
    resolve_ci_checks_gh_token (ci-watch.sh) both apply must discard this
    cleanly. name defaults to GH_TOKEN, matching every pre-existing call
    site's fixed payload; ci-watch.sh's own tests pass
    name="CI_CHECKS_GH_TOKEN"."""
    return textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys
        args = sys.argv[1:]
        if args[:2] == ["export", "bash"]:
            print("unset {name}")
            sys.exit(1)
        sys.exit(0)
    """)


def _direnv_shim_source_reads_stdin() -> str:
    """direnv shim modeling an .envrc that reads stdin — if a caller's
    `</dev/null` guard on its `export bash` eval regressed, this call would
    hang waiting for input that never comes. Shared by
    test_cleanup_merged_branches.py and test_ci_watch.py's own stdin-hang
    regression test, so neither carries a second, possibly-drifting copy."""
    return textwrap.dedent("""\
        #!/usr/bin/env python3
        import sys
        args = sys.argv[1:]
        if args[:2] == ["export", "bash"]:
            sys.stdin.read()
        sys.exit(0)
    """)


def _direnv_shim_source_stalls_without_reading_stdin(seconds: int) -> str:
    """direnv shim that sleeps `seconds` on `export bash` without reading
    stdin. Unlike _direnv_shim_source_reads_stdin above, this proves
    direnv_export_bash's wall-clock timeout cap fires on its own, not
    merely as a side effect of the `</dev/null` stdin guard."""
    return textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import sys
        import time
        args = sys.argv[1:]
        if args[:2] == ["export", "bash"]:
            time.sleep({seconds})
        sys.exit(0)
    """)


def _git_shim_that_fails_on_worktree_subcommand(
    tmp_path: Path, *subcommands: str, exit_status: int = 1
) -> Path:
    """A `git` PATH shim that fails only "git ... worktree <subcommand>"
    for each named subcommand (e.g. `add`, `remove`, `prune`) with
    `exit_status`, delegating every other invocation to the real git
    binary -- shared by the review-pr checkout and finish tests, each
    proving a failed worktree operation surfaces through that script's own
    exit code and stderr message. At least one subcommand is required: an
    empty list would emit a syntactically invalid shim."""
    if not subcommands:
        raise ValueError("name at least one worktree subcommand for the shim to fail")
    real_git = shutil.which("git")
    failing_conditions = " || ".join(
        f'[[ "$*" == *{shlex.quote(f"worktree {subcommand}")}* ]]' for subcommand in subcommands
    )
    shim_dir = tmp_path / f"git_shim_{uuid.uuid4().hex}"
    shim_dir.mkdir()
    git_shim = shim_dir / "git"
    git_shim.write_text(textwrap.dedent(f"""\
        #!/usr/bin/env bash
        if {failing_conditions}; then
          echo "synthetic worktree failure" >&2
          exit {exit_status}
        fi
        exec {shlex.quote(real_git)} "$@"
    """))
    git_shim.chmod(0o755)
    return shim_dir


def _git_shim_that_fails_on_subcommand(
    tmp_path: Path, args_glob: str, *, exit_status: int, fail_only_match_number: int | None = None
) -> Path:
    """A `git` PATH shim that fails any invocation whose space-joined
    arguments match the bash glob `args_glob` with `exit_status` and a
    synthetic stderr line, and delegates every other invocation to the real
    git binary. With `fail_only_match_number`, only the Nth matching
    invocation (1-based) fails and every other match reaches the real git.
    Each matching invocation appends one line to `matches.log` in the returned
    directory, so a test can count them."""
    shim_dir = tmp_path / f"git_shim_on_subcommand_{uuid.uuid4().hex}"
    shim_dir.mkdir()
    match_log = shim_dir / "matches.log"
    spaces_escaped_glob = args_glob.replace(" ", "\\ ")
    real_git = shlex.quote(shutil.which("git"))
    if fail_only_match_number is not None and fail_only_match_number < 1:
        raise ValueError(f"fail_only_match_number is 1-based, got {fail_only_match_number}")
    failing_match_number = 0 if fail_only_match_number is None else fail_only_match_number
    git_shim = shim_dir / "git"
    git_shim.write_text(
        f'#!/usr/bin/env bash\nif [[ "$*" == {spaces_escaped_glob} ]]; then\n'
        f'  echo "$*" >> {shlex.quote(str(match_log))}\n'
        "  match_number=0\n"
        f'  while IFS= read -r _; do match_number=$((match_number + 1)); done < {shlex.quote(str(match_log))}\n'
        f'  if [[ {failing_match_number} != 0 && $match_number != {failing_match_number} ]]; then exec {real_git} "$@"; fi\n'
        f'  echo "synthetic git failure" >&2\n  exit {exit_status}\nfi\n'
        f'exec {real_git} "$@"\n'
    )
    git_shim.chmod(0o755)
    return shim_dir


def _shim_match_count(shim_dir: Path) -> int:
    """How many invocations `_git_shim_that_fails_on_subcommand`'s glob matched."""
    match_log = shim_dir / "matches.log"
    return len(match_log.read_text().splitlines()) if match_log.exists() else 0


def _shim_call_logging_command(calls_log: Path) -> str:
    """The shell line a shim script runs first to append its arguments, one per line then a
    blank line, to calls_log. _read_logged_calls reads that format back."""
    append_arguments = "for argument in \"$@\"; do printf '%s\\n' \"$argument\"; done; printf '\\n'"
    return f"{{ {append_arguments}; }} >> {shlex.quote(str(calls_log))}\n"


def _read_logged_calls(calls_log: Path) -> list[list[str]]:
    """The argument list of each call a shim wrote to calls_log, empty when it never ran."""
    if not calls_log.exists():
        return []
    return [call.splitlines() for call in calls_log.read_text().split("\n\n") if call]


def _make_gh_pr_view_shim(
    shim_dir: Path, *, reply: str = "", exit_status: int = 1, stderr_line: str | None = None
) -> Path:
    """Write an executable `gh` into shim_dir that answers only
    `gh pr view --json state,baseRefName --jq '.state, .baseRefName'`, comparing
    each argument, never a joined string. That call prints `reply` verbatim and
    exits `exit_status`, after printing `stderr_line` to stderr when it is given.
    Any other argv exits 1 with no output. Every call appends its arguments, one
    per line, then a blank line, to the returned log (a call with an empty
    argument is not representable). Rebuilding the shim clears the log."""
    shim_dir.mkdir(parents=True, exist_ok=True)
    calls_log = shim_dir / "gh-calls.log"
    reply_file = shim_dir / "gh-reply.txt"
    calls_log.unlink(missing_ok=True)
    reply_file.write_bytes(reply.encode())
    stderr_command = f"printf '%s\\n' {shlex.quote(stderr_line)} >&2\n  " if stderr_line is not None else ""
    gh_shim = shim_dir / "gh"
    gh_shim.write_text(
        "#!/bin/sh\n"
        f"{_shim_call_logging_command(calls_log)}"
        "if [ \"$#\" -eq 6 ] && [ \"$1\" = pr ] && [ \"$2\" = view ] && [ \"$3\" = --json ] \\\n"
        "  && [ \"$4\" = state,baseRefName ] && [ \"$5\" = --jq ] && [ \"$6\" = '.state, .baseRefName' ]; then\n"
        f"  {stderr_command}cat {shlex.quote(str(reply_file))}\n"
        f"  exit {exit_status}\n"
        "fi\n"
        "exit 1\n"
    )
    gh_shim.chmod(0o755)
    return calls_log


def _failing_tool_shims(tmp_path: Path, dir_name: str, *tools: str) -> Path:
    """Return a new PATH-prepend directory under tmp_path, named from `dir_name` plus a
    unique suffix, whose shim for each of `tools` exits 1 with no output, as if the
    tool were present but broken."""
    shim_dir = tmp_path / f"{dir_name}_{uuid.uuid4().hex}"
    shim_dir.mkdir()
    for tool in tools:
        shim = shim_dir / tool
        shim.write_text("#!/bin/sh\nexit 1\n")
        shim.chmod(0o755)
    return shim_dir
