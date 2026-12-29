"""Helpers shared by two or more test modules that source _lib.sh or another hook shell library."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import textwrap
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from helpers import (
    BASH_PATH,
    HOOKS_DIR,
    SCRIPTS_DIR,
    WORKTREE_STATE_TYPE_MEMBER,
    _make_git_recording_argv,
    _run_git,
    absolute_git_dir,
    bare_remote_with_default_branch,
    isolated_git_config_env,
    push_conflicting_edit_to_origin,
    ready_for_review_run_record_name,
    reviewer_round_state_key,
    set_origin_head,
    transcript_line,
    write_prewarmed_stub,
)

# Path to _lib.sh: this module lives in hooks/tests/, _lib.sh is in hooks/.
_LIB_SH = Path(__file__).resolve().parents[1] / "_lib.sh"
# Path to the resume-continuity library, which a consumer sources after _lib.sh.
_RESUME_CONTINUITY_LIB_SH = Path(__file__).resolve().parents[1] / "_resume-continuity-lib.sh"
# The skill-management plugin ships its own copy of _lib_capped_for, since plugin hooks cannot source the stowed _lib.sh.
_SKILL_MANAGEMENT_PLUGIN_LIB = HOOKS_DIR.parent.parent.parent / "plugins" / "skill-management" / "hooks" / "_lib.sh"
# transcript_analysis/denials.py files a deny whose reason holds this fragment under the `helper-proc` cause.
FAILING_CLOSED_CAUSE_MARKER = "failing closed"
# The failed status follows this text in _lib_gate_repo_root_status_or_deny's deny reason.
REPO_ROOT_LOOKUP_DENY_PREFIX = "the repo-root lookup for the session's working directory failed with status "
# The clause of that deny reason that bounds an agent's retries.
REPO_ROOT_LOOKUP_DENY_STOP_CLAUSE = "If the retry also fails, stop and report this deny to the user."


READY_FOR_REVIEW_ACTIVE_DIR_NAME = ".ready-for-review-active.d"

# The resume-continuity library and resume-context.sh write these on-disk names outside the test process.
# Test code takes them from here instead of spelling them or deriving them from the code under test.
RESUME_CONTEXT_DESTINATION_PREFIX = "resume-context."


def resume_context_index_dir(tmpdir_root: Path) -> Path:
    return tmpdir_root / f"resume-context-index-{os.geteuid()}"


def resume_context_day_file(tmpdir_root: Path, day: str | None = None) -> Path:
    return resume_context_index_dir(tmpdir_root) / f"consumed.{day or datetime.now(UTC).strftime('%Y-%m-%d')}.tsv"


CONSUMED_DAY_FILE_GLOB = resume_context_day_file(Path(), "*").name


def resume_context_destinations(tmpdir_root: Path) -> list[Path]:
    return sorted(child for child in tmpdir_root.iterdir() if child.name.startswith(RESUME_CONTEXT_DESTINATION_PREFIX))


def rfr_active_marker(home: Path, session_id: str, *, config_dir: Path | None = None) -> Path:
    return (home / ".claude" if config_dir is None else config_dir) / READY_FOR_REVIEW_ACTIVE_DIR_NAME / session_id


def rfr_run_record(home: Path, session_id: str, *, config_dir: Path | None = None) -> Path:
    return rfr_active_marker(home, session_id, config_dir=config_dir).parent / ready_for_review_run_record_name(session_id)


def seed_live_active_marker(home: Path, session_id: str) -> Path:
    """Write an active marker holding this test process's own (live) PID."""
    marker = rfr_active_marker(home, session_id)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(str(os.getpid()))
    return marker


def write_fake_gh_pr_exists(bin_dir: Path) -> Path:
    """Create `bin_dir` holding a `gh` that reports an open PR (`pr view ...` prints 42) and exits 1 for any other call."""
    bin_dir.mkdir()
    return write_prewarmed_stub(
        bin_dir / "gh",
        '#!/bin/bash\n'
        'case "$*" in *"pr view"*) echo 42 ;; *) exit 1 ;; esac\n',
    )


# The stderr cause lines of _lib_transcript_worktree_binding (_resume-continuity-lib.sh).
TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX = "_lib_transcript_worktree_binding: "
TRANSCRIPT_UNREADABLE_CAUSE = f"{TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX}transcript unreadable"
# The unescaped type member of a compact worktree-state record line, the text _lib_transcript_worktree_binding greps for.
WORKTREE_STATE_TYPE_MEMBER_TEXT = transcript_line(WORKTREE_STATE_TYPE_MEMBER)[1:-1]


# Fixed text of the eviction note and evicted hint a gate adds to its deny reason.
# Every noted deny carries the lead. The other three come only from
# _lib_active_bypass_marker_evicted_hint, which the memory-skill deny and
# respond-pr's write and comment-access denies carry.
ACTIVE_BYPASS_MARKER_EVICTED_NOTE_LEAD = "active-bypass marker was treated as expired on this check"
ACTIVE_BYPASS_MARKER_REACTIVATE_CONDITION = (
    "If the skill that activated it is still mid-run and this call is one of that skill's own steps, re-run "
)
ACTIVE_BYPASS_MARKER_ABANDONED_RUN_CLAUSE = (
    "If that run halted on a failure or was abandoned, or this call is not one of its steps,"
    " do not re-activate the marker: follow this deny's own instructions"
)
ACTIVE_BYPASS_MARKER_SUBAGENT_CLAUSE = (
    "must report this denial to its caller instead of re-activating the marker or running the skill itself,"
    " and that rule overrides this deny's own instructions"
)
# The active-bypass idle window, which deny text renders as `<N> minutes`.
ACTIVE_BYPASS_MARKER_IDLE_MINUTES = 60
# The two commands require-ready-for-review.sh's live-marker note gives at its create and ready denies.
READY_FOR_REVIEW_LIVE_MARKER_NOTE_WRITE_COMMAND = "marker.sh write ready-for-review"
READY_FOR_REVIEW_LIVE_MARKER_NOTE_DEACTIVATE_COMMAND = "marker.sh deactivate ready-for-review"


def active_bypass_marker_activate_command(skill_label: str) -> str:
    """The eviction hint's re-activation command for `skill_label`, path omitted so a negative assertion matches any root."""
    return f"marker.sh activate {skill_label}"


def _active_bypass_marker_content(pid: int | str) -> str:
    """The bytes `marker.sh activate` writes into an active-bypass marker for `pid`."""
    return f"{pid}\n"


def _write_active_bypass_marker_file(
    config_dir: Path, marker_dir_name: str, session_id: str, content: str, *, age_seconds: int | None = None
) -> Path:
    """Write `<config_dir>/<marker_dir_name>/<session_id>` holding `content` and return its path.

    The `age_seconds` stamp is floored, so the marker is never younger than `age_seconds`.
    A whole-second stamp survives a copy by a `touch -r` of any timestamp precision.
    """
    marker_dir = config_dir / marker_dir_name
    marker_dir.mkdir(parents=True, exist_ok=True)
    marker = marker_dir / session_id
    marker.write_text(content)
    if age_seconds is not None:
        stamp = int(time.time()) - age_seconds
        os.utime(marker, (stamp, stamp))
    return marker


def write_dead_pid_active_bypass_marker(home: Path, marker_dir_name: str, session_id: str) -> Path:
    """Seed `<home>/.claude/<marker_dir_name>/<session_id>` with a dead PID, which the liveness check evicts."""
    # Above Linux's and macOS's PID ceilings, so no live process can hold it.
    # A literal rather than conftest's _dead_pid, so scripts tests that import this module do not also load the hooks conftest.
    return _write_active_bypass_marker_file(home / ".claude", marker_dir_name, session_id, "99999999")


def _run_lib_call(call: str, env: dict) -> subprocess.CompletedProcess:
    """Source _lib.sh, then run one statement that calls a helper directly."""
    harness = f". {_LIB_SH}; {call}"
    return subprocess.run(
        ["bash", "-c", harness],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


# Bounds a hung local bash run; no vendor value applies.
BASH_RUN_TIMEOUT_SECONDS = 60


def run_bash_after_sourcing(
    shell_file: Path, script: str, *args: str, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Source `shell_file`, then run `script` with `args` as its positional parameters, under exactly `env`."""
    return subprocess.run(
        [BASH_PATH, "-c", f'. "$1"\nshift\n{script}', "_", str(shell_file), *args],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=BASH_RUN_TIMEOUT_SECONDS,
    )


def replace_linked_library(link: Path, content: str | None) -> None:
    """Unlinks first because the link points at the checkout's tracked file, so writing through it would change that file.

    `None` leaves no file."""
    link.unlink()
    if content is not None:
        link.write_text(content)


def core_shim_text(*, dropped_function: str | None = None, then_sources: Path | None = None) -> str:
    lines = [f". {shlex.quote(str(_LIB_SH))}"]
    if dropped_function is not None:
        lines.append(f"unset -f {dropped_function}")
    if then_sources is not None:
        lines.append(f". {shlex.quote(str(then_sources))}")
    return "\n".join(lines) + "\n"


def _gh_shim_dir(
    tmp_path: Path, call_log: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int = 0
) -> Path:
    """PATH dir holding a fake `gh` that records argv and
    GH_HOST/GH_ENTERPRISE_TOKEN to call_log (one JSON object) and exits
    exit_code. Deletes every ambient GH_*/GITHUB_* variable through
    monkeypatch first, so no real credential reaches the recorded file. The
    deletion mutates os.environ, so a caller must build its subprocess env
    from os.environ after calling this, not before."""
    for ambient_name in [key for key in os.environ if key.startswith(("GH_", "GITHUB_"))]:
        monkeypatch.delenv(ambient_name)
    shim_dir = tmp_path / "gh-shim"
    shim_dir.mkdir()
    gh_shim = shim_dir / "gh"
    gh_shim.write_text(textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import json
        import os
        import sys
        record = {{
            "args": sys.argv[1:],
            "GH_HOST": os.environ.get("GH_HOST"),
            "GH_ENTERPRISE_TOKEN": os.environ.get("GH_ENTERPRISE_TOKEN"),
        }}
        with open({str(call_log)!r}, "a") as f:
            f.write(json.dumps(record) + chr(10))
        sys.exit({exit_code})
    """))
    gh_shim.chmod(0o755)
    return shim_dir


def _gate_diff_base(
    repo: Path, env: dict | None = None, timeout: float | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", f'. {_LIB_SH}; _lib_gate_diff_base "$1"', "bash", str(repo)],
        capture_output=True,
        text=True,
        check=False,
        env=env if env is not None else dict(os.environ),
        timeout=timeout,
    )


def _staged_diff_hash(
    repo: Path, base: str, *pathspecs: str, env: dict | None = None, timeout: float | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "bash", "-c",
            f'. {_LIB_SH}; _lib_staged_diff_hash "$1" "$2" "${{@:3}}"',
            "bash", str(repo), base, *pathspecs,
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env if env is not None else dict(os.environ),
        timeout=timeout,
    )


def _forge_state_marker(gitdir: Path, state: str, oid: str) -> None:
    """Write the on-disk shape _lib_git_inprogress_state/_lib_gate_diff_base
    read for `state`, without running the real git operation -- for
    precedence and forged-ref tests that only need the marker shape, not a
    genuine conflict."""
    if state == "rebase":
        (gitdir / "rebase-merge").mkdir(exist_ok=True)
        (gitdir / "rebase-merge" / "head-name").write_text("refs/heads/feature\n")
        (gitdir / "REBASE_HEAD").write_text(oid + "\n")
    elif state == "merge":
        (gitdir / "MERGE_HEAD").write_text(oid + "\n")
    elif state == "cherry-pick":
        (gitdir / "CHERRY_PICK_HEAD").write_text(oid + "\n")
    elif state == "revert":
        (gitdir / "REVERT_HEAD").write_text(oid + "\n")
    else:
        raise ValueError(state)


def _assert_valid_tree_oid(repo: Path, oid: str) -> None:
    result = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{oid}^{{tree}}"],
        capture_output=True,
    )
    assert result.returncode == 0, f"{oid!r} is not a valid tree oid"


def _build_conflicted_merge_via_origin(tmp_path: Path) -> Path:
    """A conflicted merge whose MERGE_HEAD is trusted via the origin/<default>
    anchor. Returns the clone with the resolution staged."""
    bare, clone = bare_remote_with_default_branch(tmp_path)
    (clone / "f").write_text("ours-edit\n")
    subprocess.run(["git", "add", "f"], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "ours edits f"], cwd=clone, check=True)
    push_conflicting_edit_to_origin(tmp_path, bare, "f", "origin-edit\n")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=clone, check=True)
    result = subprocess.run(
        ["git", "merge", "-q", "origin/main"], cwd=clone, capture_output=True, text=True
    )
    assert result.returncode != 0, result.stdout + result.stderr
    assert (absolute_git_dir(clone) / "MERGE_HEAD").exists(), result.stdout + result.stderr
    (clone / "f").write_text("resolved\n")
    subprocess.run(["git", "add", "f"], cwd=clone, check=True)
    return clone


def _merge_tree_base(repo: Path) -> str:
    """Independently computes the same reference tree
    _lib_gate_diff_base's merge row computes. It passes the literal MERGE_HEAD
    OID, not the ref name, to merge-tree. Git embeds an argument's textual form
    in the conflict marker label (`>>>>>>> MERGE_HEAD` vs `>>>>>>> <sha>`), and
    production reads the OID from the gitdir file, so the ref name would
    compute a byte-different tree. Exit status is deliberately not checked:
    `merge-tree --write-tree` exits 0 for a clean merge and 1 for a
    conflicted one, and writes the tree on its first stdout line in both
    cases."""
    merge_head_oid = (absolute_git_dir(repo) / "MERGE_HEAD").read_text().strip()
    out = subprocess.run(
        ["git", "merge-tree", "--write-tree", "HEAD", merge_head_oid],
        cwd=repo, capture_output=True, text=True, check=False,
    ).stdout
    return out.strip().splitlines()[0]


def _build_forged_anchor_clean_merge(
    tmp_path: Path, name: str = "repo", payload_content: str = "payload\n"
) -> Path:
    """The forged-anchor + clean-merge attack: a plain update-ref points
    origin/main at a commit M holding an unreviewed payload file, so merging it
    auto-stages the payload with no conflict and the base-relative diff is
    empty. `name` distinguishes multiple repos under one tmp_path;
    `payload_content` distinguishes their forged trees, and so their resolved
    bases."""
    repo = tmp_path / name
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "base.txt").write_text("base\n")
    subprocess.run(["git", "add", "base.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=repo, check=True)
    head_oid = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()

    (repo / "payload.txt").write_text(payload_content)
    subprocess.run(["git", "add", "payload.txt"], cwd=repo, check=True)
    tree_oid = subprocess.run(
        ["git", "write-tree"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()
    m_oid = subprocess.run(
        ["git", "commit-tree", tree_oid, "-p", head_oid, "-m", "forged"],
        cwd=repo, capture_output=True, text=True, check=True,
    ).stdout.strip()

    # Return the working tree to a clean HEAD state -- the merge below must
    # introduce payload.txt itself, not find it already sitting untracked.
    subprocess.run(["git", "reset", "--hard", "-q", "HEAD"], cwd=repo, check=True)
    subprocess.run(["git", "update-ref", "refs/remotes/origin/main", m_oid], cwd=repo, check=True)
    result = subprocess.run(
        ["git", "merge", "--no-ff", "--no-commit", "-q", "refs/remotes/origin/main"],
        cwd=repo, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (absolute_git_dir(repo) / "MERGE_HEAD").exists(), result.stdout + result.stderr
    return repo


# The seed commit's file on `trunk`, from bare_remote_with_default_branch's default.
SEED_FILE = "f"


@pytest.fixture(autouse=True)
def isolated_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the host's git config out of fixture building and the measured calls."""
    for name, value in isolated_git_config_env(tmp_path / "home").items():
        monkeypatch.setenv(name, value)


def test_isolated_git_config_fixture_reaches_every_git_child(tmp_path: Path) -> None:
    """Fixture test: the autouse fixture's values reach a git child, so a host's git config cannot change a count.
    Pytest collects it through the import in test_require_diff_size_prompt.py, the only module that imports it."""
    git_env_variables = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "HOME", "XDG_CONFIG_HOME")
    shim_env, log_file = _git_env_recording_shim(tmp_path, git_env_variables)

    subprocess.run(["git", "--version"], env={**os.environ, **shim_env}, capture_output=True, check=True)

    isolated_home = str(tmp_path / "home")
    assert _recorded_values(log_file, "GIT_CONFIG_GLOBAL") == {os.devnull}
    assert _recorded_values(log_file, "GIT_CONFIG_NOSYSTEM") == {"1"}
    assert _recorded_values(log_file, "HOME") == {isolated_home}
    assert _recorded_values(log_file, "XDG_CONFIG_HOME") == {isolated_home}


def _lines(prefix: str, count: int) -> str:
    """`count` distinct lines, so a deleted line never equals an added one."""
    return "".join(f"{prefix}-{i}\n" for i in range(count))


# A code point that takes two UTF-8 bytes, so a fixture of these has more bytes than characters.
TWO_BYTE_CHARACTER = "é"


def character_lines(character_count: int, *, character: str = TWO_BYTE_CHARACTER) -> bytes:
    """UTF-8 text of exactly `character_count` characters, newlines included, in 100-character lines.
    Every character but the newlines is `character`, so a two-byte `character` makes the byte length exceed
    the character length and a byte count over-reads."""
    line_characters = 100
    whole_lines, remainder = divmod(character_count, line_characters)
    text = (character * (line_characters - 1) + "\n") * whole_lines + character * remainder
    return text.encode()


def _stage_file(repo: Path, relative_path: str, content: str | bytes) -> None:
    target = repo / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content)
    _run_git(repo, "add", "--", relative_path)


def _commit_staged(repo: Path) -> None:
    _run_git(repo, "commit", "-q", "-m", "work")


def _clone_with_trunk_files(tmp_path: Path, trunk_files: dict[str, str] | None = None) -> tuple[Path, Path]:
    """Bare origin whose default branch is `trunk` and a clone on a new `feature` branch. `trunk_files` are
    committed and pushed to `trunk` first, so they exist at the branch point."""
    bare, clone = bare_remote_with_default_branch(tmp_path, branch="trunk", file_name=SEED_FILE)
    if trunk_files:
        for relative_path, content in trunk_files.items():
            _stage_file(clone, relative_path, content)
        _commit_staged(clone)
        _run_git(clone, "push", "-q", "origin", "trunk")
    _run_git(clone, "checkout", "-q", "-b", "feature")
    return bare, clone


def _clone_with_staged_lines(tmp_path: Path, line_count: int) -> Path:
    _bare, clone = _clone_with_trunk_files(tmp_path)
    _stage_file(clone, "work.txt", _lines("work", line_count))
    return clone


def _linked_worktree_with_staged_lines(tmp_path: Path, line_count: int) -> tuple[Path, Path]:
    """(main clone, linked worktree on `linked-branch`), with `line_count` lines staged in the worktree."""
    _bare, clone = _clone_with_trunk_files(tmp_path)
    linked = tmp_path / "linked"
    _run_git(clone, "worktree", "add", "-q", "-b", "linked-branch", str(linked), "trunk")
    _stage_file(linked, "work.txt", _lines("work", line_count))
    return clone, linked


def _config_dir(tmp_path: Path) -> Path:
    """The one CLAUDE_CONFIG_DIR a hook or script test hands its subprocess, so every latch-path assertion derives from it."""
    return tmp_path / "cfg"


def _latch_path(repo: Path, tmp_path: Path) -> Path:
    return _config_dir(tmp_path) / ".diff-size-prompt-latch.d" / reviewer_round_state_key(repo)


def _default_branch_arm_base(clone: Path, base_name: str) -> None:
    """Make the diff-size count's no-stack-key base resolve to `base_name`: a new `refs/remotes/origin/<base_name>`
    at HEAD, with `refs/remotes/origin/HEAD` as a symref to it. Only that arm can deliver an unchecked name."""
    set_origin_head(clone, base_name)


# Each hostile code point is built with chr(), so this source carries no literal bidi or tag character.
# U+E0001 is the language tag, and U+E0041 is a tag letter in U+E0020-E007F.
_BIDI_CONTROL, _TAG_CHARACTER, _TAG_LETTER = chr(0x202E), chr(0xE0001), chr(0xE0041)

HOSTILE_BASE_NAME_PARAMS = [
    pytest.param("a" + _BIDI_CONTROL + "b", id="bidi control"),
    pytest.param("a" + _TAG_CHARACTER + "b", id="unicode tag character"),
    pytest.param("a" + _TAG_LETTER + "b", id="unicode tag letter"),
    pytest.param("a$b", id="printable metacharacter"),
    pytest.param("-dash", id="leading dash"),
    pytest.param("origin/nested", id="origin prefix"),
]


DIFF_SIZE_GATE_HOOK = HOOKS_DIR / "require-diff-size-prompt.sh"
DIFF_SIZE_ACK_SCRIPT = SCRIPTS_DIR / "diff-size-ack.sh"
# The one spelling the gate's roster bar and the ack's `permissions.ask` entry match.
DIFF_SIZE_ACK_COMMAND = "~/.claude/scripts/diff-size-ack.sh"


def _ack_env(
    tmp_path: Path, env_overrides: dict[str, str] | None = None, *, pin_config_dir: bool = True
) -> dict[str, str]:
    """The ambient environment with `_config_dir(tmp_path)` as CLAUDE_CONFIG_DIR. A test that needs the variable
    absent passes `pin_config_dir=False` after `monkeypatch.delenv`, since this builder never removes a key."""
    env = dict(os.environ)
    if pin_config_dir:
        env["CLAUDE_CONFIG_DIR"] = str(_config_dir(tmp_path))
    env.update(env_overrides or {})
    return env


def _run_diff_size_ack(cwd: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(DIFF_SIZE_ACK_SCRIPT), *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


def _git_env_recording_shim(tmp_path: Path, variable_names: tuple[str, ...]) -> tuple[dict[str, str], Path]:
    """(env overrides, log file). With the overrides in a subprocess env, every `git` call it makes appends one
    `NAME=value` line to the log for each of `variable_names`, read by name from the env that call received."""
    log_file = tmp_path / "git-env.log"
    action = "".join(f'printf "%s=%s\\n" {name} "${{{name}-}}" >> "{log_file}"\n' for name in variable_names)
    shim_dir = tmp_path / "git-env-shim"
    _make_git_recording_argv(shim_dir, tmp_path / "git-argv.log", action)
    real_git = shutil.which("git")
    assert real_git is not None
    return {"PATH": f"{shim_dir}{os.pathsep}{os.environ['PATH']}", "REAL_GIT": real_git}, log_file


def _assert_hook_allows(
    hook: Path, payload: dict, process_cwd: Path, extra_env: dict[str, str] | None = None
) -> None:
    """Asserts a clean silent exit. `run_hook` reads any status but 2 with empty stdout as allow, so a crash would pass."""
    result = subprocess.run(
        [str(hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=process_cwd,
        env={**os.environ, **(extra_env or {})},
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "", result.stdout


def _recorded_values(log_file: Path, variable_name: str) -> set[str]:
    """Every value `_git_env_recording_shim` saw for `variable_name`. An empty log fails, so a shim that never ran
    cannot pass a premise check."""
    assert log_file.exists(), "premise: the recording shim never ran"
    prefix = f"{variable_name}="
    return {line[len(prefix):] for line in log_file.read_text().splitlines() if line.startswith(prefix)}
