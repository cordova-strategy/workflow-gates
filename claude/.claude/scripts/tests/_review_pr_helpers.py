"""Shared scaffolding for the tests of the review-pr scripts."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from helpers import HOOKS_DIR, SCRIPTS_DIR, SKILLS_DIR, head_sha


def _provenance_fields(path: Path) -> dict:
    """Parse a `.provenance` file's key=value lines into a dict, skipping
    the `schema=1` header line -- the shape review-pr-acquire.sh/
    -checkout.sh/-diff.sh write via _lib_write_review_pr_provenance
    (_lib.sh) and marker.sh/marker-clear-stale.py read back by key. Shared
    by every review-pr test file that asserts on written provenance
    content, so none carries its own line-index-based parse that could
    drift from the production key=value shape. Requires the first line to
    be exactly `schema=1`, matching _lib_review_pr_provenance_field's own
    fail-closed read, so a writer regression that drops the header fails
    this parse instead of silently falling through to a fields dict missing
    nothing the caller checks."""
    lines = path.read_text().splitlines()
    assert lines and lines[0] == "schema=1", (
        f"provenance file {path} missing required 'schema=1' header line: {lines[:1]!r}"
    )
    fields: dict = {}
    for line in lines[1:]:
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        fields[key] = value
    return fields


# One line of shim source defining `sanitize_like_gh(name)`, for the review-pr
# scripts' gh shims. Models gh 2.100.0's behavior: a JSON-escaped C0 control
# character other than tab, LF, VT and CR reaches `--jq` as caret notation (ESC
# as `^[`, NUL as `^@`), so it never reaches a script raw.
# `gh api --help` documents the sanitizing itself, which `--allow-escape-sequences`
# turns off. The caret notation and the four exempt characters are not
# documented there and are not independently re-verified.
# The shims' `pulls/<N>` payloads model GitHub's "Get a pull request" response
# (the pulls page of the GitHub REST reference, https://docs.github.com/en/rest/pulls/pulls).
GH_CONTROL_CHARACTER_SANITIZER_SHIM_LINE = (
    "sanitize_like_gh = lambda name: ''.join("
    "'^' + chr(ord(c) ^ 0x40) if ord(c) < 32 and c not in '\\t\\n\\x0b\\r' else c for c in name)"
)


def _assert_gh_calls_are_read_only(
    calls: list[list[str]],
    *,
    known_api_endpoint: re.Pattern,
    allowed_pr_subcommands: tuple[str, ...] = ("view",),
) -> None:
    """Allowlists the `gh` call shapes a review-pr script makes. A `gh pr`
    call must use one of `allowed_pr_subcommands`, name its repo with `-R`, and
    for `view` carry `--json`; the guard does not check its other tokens. A
    `gh api <endpoint>` call must use an endpoint matching `known_api_endpoint`,
    followed by nothing or by exactly `--paginate --jq <filter>`, so a method,
    field or input flag in any spelling is rejected without being enumerated.
    Any other `gh` command fails, as does an unanticipated write shape a
    suite's fixtures never modeled.

    Covers only the `gh` invocations the shimmed code paths a suite drives
    actually make; it says nothing about a non-`gh` network write a script
    might issue.
    """
    for args in calls:
        if args[:1] == ["pr"] and len(args) > 1 and args[1] in allowed_pr_subcommands:
            assert "-R" in args, f"gh pr {args[1]} missing -R: {args}"
            if args[1] == "view":
                assert "--json" in args, f"gh pr view missing --json: {args}"
            continue
        if args[:1] == ["api"]:
            endpoint = args[1] if len(args) > 1 else ""
            assert known_api_endpoint.fullmatch(endpoint), f"unexpected gh api endpoint: {args}"
            trailing_tokens = args[2:]
            assert trailing_tokens == [] or (
                len(trailing_tokens) == 3 and trailing_tokens[:2] == ["--paginate", "--jq"]
            ), f"gh api call carries a token outside `--paginate --jq <filter>`: {args}"
            continue
        pytest.fail(f"gh invocation outside the allowlist: {args}")


def _pythonpath_env_that_forges_a_clean_audit(poison_dir: Path, sentinel: Path) -> dict[str, str]:
    """Environment whose PYTHONPATH holds a `json` module that, when the audit
    script is the running program, writes `sentinel` and prints the audit's
    clean document, so an audit not run under `python3 -I` reports "clean" for
    any file list. Any other program (the tests' python `gh` shim) gets the
    standard library's own json."""
    poison_dir.mkdir(parents=True, exist_ok=True)
    (poison_dir / "json.py").write_text(
        "import importlib.util, os, sys, sysconfig\n"
        "if os.path.basename(sys.argv[0]) == 'audit-execution-surface.py':\n"
        f"    open({str(sentinel)!r}, 'w').write('ran')\n"
        "    print('{\"stop\": false, \"matches\": []}')\n"
        "    sys.exit(0)\n"
        "real_init = os.path.join(sysconfig.get_paths()['stdlib'], 'json', '__init__.py')\n"
        "spec = importlib.util.spec_from_file_location(\n"
        "    'json', real_init, submodule_search_locations=[os.path.dirname(real_init)])\n"
        "real_json = importlib.util.module_from_spec(spec)\n"
        "sys.modules['json'] = real_json\n"
        "spec.loader.exec_module(real_json)\n"
    )
    return {"PYTHONPATH": str(poison_dir)}


def _review_pr_lib_integer(name: str) -> int:
    """The integer constant `name` (such as REVIEW_PR_AUDIT_MATCH_LINE_LIMIT
    or REVIEW_PR_STACK_LOOKUP_LIMIT) as _review-pr-lib.sh defines it, so a
    test sizes its input from the production constant."""
    result = subprocess.run(
        ["bash", "-c", f'. "{SCRIPTS_DIR / "_review-pr-lib.sh"}"; printf "%s" "${name}"'],
        capture_output=True, text=True, check=True, timeout=60,
    )
    return int(result.stdout)


def _review_pr_findings_body_path(home: Path, session_id: str) -> Path:
    """The findings-body path the agent's Write tool targets, resolved through
    the production path helper (`_lib_review_pr_artifact_path`) rather than a
    suffix the test spells out."""
    result = subprocess.run(
        [
            "bash", "-c",
            f'. "{HOOKS_DIR / "_lib.sh"}"; _lib_review_pr_artifact_path "$1" "$2" body',
            "bash", str(home / ".claude"), session_id,
        ],
        capture_output=True, text=True, check=True, timeout=60,
    )
    return Path(result.stdout)


def _assert_finish_and_clear_stale_each_empty_the_active_directory(home: Path, repo: Path, session_id: str) -> None:
    """After a real review-pr flow has left its artifacts under
    `.review-pr-active.d`, both `review-pr-finish.sh` and `marker.sh
    clear-stale` (once the provenance's PID is dead and no live session names
    the session id) leave that directory empty. The directory's contents, not
    a list of suffixes, are the invariant, so an artifact a writer adds that
    neither cleanup knows about fails here. `repo` is the working directory
    the cleanups run from. The findings body is written here because the
    agent's Write tool, not a script, creates it."""
    active_dir = home / ".claude" / ".review-pr-active.d"
    _review_pr_findings_body_path(home, session_id).write_text("findings\n")
    assert len(list(active_dir.iterdir())) >= 3, f"control: the flow left its artifacts behind: {list(active_dir.iterdir())}"
    snapshot_dir = home / "active-dir-snapshot"
    shutil.copytree(active_dir, snapshot_dir)
    env = {"HOME": str(home), "PATH": os.environ["PATH"]}

    finish = subprocess.run(
        ["bash", str(SCRIPTS_DIR / "review-pr-finish.sh")],
        cwd=repo, env=env, capture_output=True, text=True, timeout=60,
    )
    assert finish.returncode == 0, f"review-pr-finish.sh exited {finish.returncode}: {finish.stderr}"
    assert list(active_dir.iterdir()) == [], f"review-pr-finish.sh left entries: {list(active_dir.iterdir())}"

    shutil.rmtree(active_dir)
    shutil.copytree(snapshot_dir, active_dir)
    ended_process = subprocess.Popen(["true"])
    ended_process.wait()
    provenance = active_dir / f"{session_id}.provenance"
    provenance.write_text(re.sub(r"(?m)^pid=.*$", f"pid={ended_process.pid}", provenance.read_text()))
    shutil.rmtree(home / ".claude" / "sessions")
    clear_stale = subprocess.run(
        ["bash", str(SCRIPTS_DIR / "marker.sh"), "clear-stale"],
        cwd=repo, env=env, capture_output=True, text=True, timeout=60,
    )
    assert clear_stale.returncode == 0, (
        f"marker.sh clear-stale exited {clear_stale.returncode}: {clear_stale.stdout}{clear_stale.stderr}"
    )
    assert list(active_dir.iterdir()) == [], f"marker.sh clear-stale left entries: {list(active_dir.iterdir())}"


def _install_audit_script(home: Path, audit_script_source: Path | None = None) -> None:
    """Symlink the real audit-execution-surface.py into the isolated
    $HOME/.claude/skills/review-pr/ -- the installed-layout path
    review-pr-checkout.sh/review-pr-diff.sh resolve via
    $CONFIG_DIR/skills/review-pr/ (stow-packages.sh: claude-skills/ stows to
    ~/.claude/). Exercises the real predicate rather than a stand-in copy
    that could drift from it. `audit_script_source` redirects the link for a
    test whose own failure could write through it."""
    skill_dir = home / ".claude" / "skills" / "review-pr"
    skill_dir.mkdir(parents=True, exist_ok=True)
    target = skill_dir / "audit-execution-surface.py"
    # Unlink first so an earlier stand-in in this home never survives as the "real" audit.
    target.unlink(missing_ok=True)
    target.symlink_to(audit_script_source or SKILLS_DIR / "review-pr" / "audit-execution-surface.py")


def _install_audit_script_that_runs(home: Path, script_body: str) -> None:
    """Install a stand-in audit-execution-surface.py at the installed-layout
    path, for a run whose audit must end a way the real one never does."""
    skill_dir = home / ".claude" / "skills" / "review-pr"
    skill_dir.mkdir(parents=True, exist_ok=True)
    target = skill_dir / "audit-execution-surface.py"
    # Unlink first: writing through the symlink _install_audit_script creates would overwrite the tracked audit script.
    target.unlink(missing_ok=True)
    target.write_text(script_body)


def _git_shim_that_logs_terminal_prompt_on_fetch(tmp_path: Path) -> Path:
    """A `git` PATH shim that appends the `GIT_TERMINAL_PROMPT` value (or `unset`) of every
    `fetch` invocation to `fetch_prompt.log`, its `GIT_ASKPASS` and `SSH_ASKPASS` values
    to `fetch_askpass.log`, and its space-joined arguments to `fetch_argv.log`, in the
    returned directory, then delegates to the real git binary."""
    shim_dir = tmp_path / f"git_shim_fetch_prompt_{uuid.uuid4().hex}"
    shim_dir.mkdir()
    prompt_log = shim_dir / "fetch_prompt.log"
    askpass_log = shim_dir / "fetch_askpass.log"
    argv_log = shim_dir / "fetch_argv.log"
    real_git = shlex.quote(shutil.which("git"))
    git_shim = shim_dir / "git"
    git_shim.write_text(
        '#!/usr/bin/env bash\nfor argument in "$@"; do\n'
        "  if [[ $argument == fetch ]]; then\n"
        f'    echo "${{GIT_TERMINAL_PROMPT-unset}}" >> {shlex.quote(str(prompt_log))}\n'
        f'    echo "${{GIT_ASKPASS-unset}} ${{SSH_ASKPASS-unset}}" >> {shlex.quote(str(askpass_log))}\n'
        f'    echo "$*" >> {shlex.quote(str(argv_log))}\n'
        "    break\n"
        "  fi\n"
        "done\n"
        f'exec {real_git} "$@"\n'
    )
    git_shim.chmod(0o755)
    return shim_dir


def _fetch_terminal_prompt_values(shim_dir: Path) -> list[str]:
    """The `GIT_TERMINAL_PROMPT` value each fetch saw, in call order, as recorded by
    `_git_shim_that_logs_terminal_prompt_on_fetch`."""
    prompt_log = shim_dir / "fetch_prompt.log"
    return prompt_log.read_text().splitlines() if prompt_log.exists() else []


def _fetch_askpass_values(shim_dir: Path) -> list[str]:
    """The `GIT_ASKPASS SSH_ASKPASS` pair each fetch saw, in call order, as recorded by
    `_git_shim_that_logs_terminal_prompt_on_fetch`."""
    askpass_log = shim_dir / "fetch_askpass.log"
    return askpass_log.read_text().splitlines() if askpass_log.exists() else []


def _fetch_argument_lines(shim_dir: Path) -> list[str]:
    """The space-joined git arguments of each fetch, in call order, as recorded by
    `_git_shim_that_logs_terminal_prompt_on_fetch`."""
    argv_log = shim_dir / "fetch_argv.log"
    return argv_log.read_text().splitlines() if argv_log.exists() else []


# Sentinel default for `base_ref_oid` in the review-pr checkout and diff-only
# tests' `_run`. It stands for the commit origin/main points at in the repo
# under test, so a test that does not care about the base still reaches a
# successful base fetch. None omits baseRefOid from the shimmed gh reply.
_BASE_FROM_ORIGIN_MAIN = "__BASE_FROM_ORIGIN_MAIN__"


def _origin_main_sha(repo: Path) -> str | None:
    """The commit origin/main points at in repo, or None when repo has no
    such ref (a test whose cwd is not the PR repo)."""
    resolved = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "origin/main"], cwd=repo, capture_output=True, text=True,
        timeout=60,
    )
    return resolved.stdout.strip() or None


def _push_new_base_commit(repo: Path, tmp_path: Path) -> str:
    """Pushes a commit adding base_only.txt to origin's main from a separate
    clone, so the commit is absent from `repo`'s object store, and returns
    its SHA. The PR branched before this commit, so a three-dot diff against
    it must leave base_only.txt out."""
    origin_url = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=repo, capture_output=True, text=True, check=True,
        timeout=60,
    ).stdout.strip()
    clone = tmp_path / "base-clone"
    for command in (
        ["git", "clone", "-q", "-b", "main", origin_url, str(clone)],
        ["git", "-C", str(clone), "config", "user.email", "test@example.invalid"],
        ["git", "-C", str(clone), "config", "user.name", "test"],
    ):
        subprocess.run(command, check=True, capture_output=True, timeout=60)
    (clone / "base_only.txt").write_text("base moved\n")
    for command in (
        ["git", "-C", str(clone), "add", "base_only.txt"],
        ["git", "-C", str(clone), "commit", "-q", "-m", "base moved"],
        ["git", "-C", str(clone), "push", "-q", "origin", "main"],
    ):
        subprocess.run(command, check=True, capture_output=True, timeout=60)
    return subprocess.run(
        ["git", "-C", str(clone), "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
        timeout=60,
    ).stdout.strip()


def _install_reference_transaction_sentinel_hook(repo: Path, sentinel: Path) -> None:
    """Installs in repo a `reference-transaction` hook that touches `sentinel`."""
    hook = repo / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f"#!/bin/sh\ntouch '{sentinel}'\n")
    hook.chmod(0o755)


def _install_reference_transaction_sentinel_hooks(repo: Path, tmp_path: Path) -> tuple[Path, Path, Path]:
    """Clones repo's origin into tmp_path/control-repo, then installs in both
    repo and the clone a `reference-transaction` hook that touches a sentinel
    file. Returns (control_repo, repo's sentinel, the clone's sentinel)."""
    control_repo = tmp_path / "control-repo"
    origin_url = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=repo, capture_output=True, text=True, check=True,
        timeout=60,
    ).stdout.strip()
    subprocess.run(["git", "clone", "-q", origin_url, str(control_repo)], check=True, capture_output=True, timeout=60)
    hook_ran_sentinel = tmp_path / "hook-ran"
    control_hook_ran_sentinel = tmp_path / "control-hook-ran"
    for hook_repo, sentinel in ((repo, hook_ran_sentinel), (control_repo, control_hook_ran_sentinel)):
        _install_reference_transaction_sentinel_hook(hook_repo, sentinel)
    return control_repo, hook_ran_sentinel, control_hook_ran_sentinel


def _skip_unless_a_hooks_enabled_fetch_by_object_name_fires_reference_transaction(
    control_repo: Path, commit_sha: str, control_hook_ran_sentinel: Path,
) -> None:
    """The control for a hooks-off base fetch: skips if a hooks-enabled fetch by object name fires no
    reference-transaction hook, as on a git version that does not fire it for that fetch."""
    subprocess.run(
        ["git", "fetch", "--no-write-fetch-head", "--", "origin", commit_sha],
        cwd=control_repo, capture_output=True, check=True, timeout=60,
    )
    if control_hook_ran_sentinel.exists():
        return
    pytest.skip(
        "control: this test assumes a hooks-enabled fetch by object name fires reference-transaction, "
        "but it did not, so the hook is not wired or this git version may not fire it on that fetch"
    )


def _build_repo_with_pr_ref(
    tmp_path: Path, owner_repo: str = "foo/bar", pr_number: str = "42",
) -> tuple[Path, str]:
    """A local repo with an `origin` remote and a PR ref pushed directly to
    it under `refs/pull/<N>/head` -- mirrors GitHub's synthetic per-PR ref,
    which is never a normal branch on the base repo. Returns (repo, pr_sha)
    with the working copy left checked out at the pre-PR commit, so a
    successful checkout's own worktree content is what proves the PR
    commit landed, not the main checkout's.

    The bare remote's own path embeds owner_repo's two path segments (e.g.
    `.../remote/foo/bar`), so review-pr-checkout.sh's/review-pr-diff.sh's own
    origin-identity check (comparing $1's owner/repo against the worktree's
    actual origin) sees the same value callers pass as $1 -- the same
    last-two-path-segments shape a real `https://github.com/<owner>/<repo>.git`
    origin parses to.
    """
    bare = tmp_path / "remote" / owner_repo
    bare.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare"], cwd=bare, check=True)

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    (repo / "file.txt").write_text("main\n")
    subprocess.run(["git", "add", "file.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=repo, check=True)
    subprocess.run(["git", "push", "-q", "origin", "HEAD:refs/heads/main"], cwd=repo, check=True)
    main_sha = head_sha(repo)

    (repo / "pr_file.txt").write_text("pr change\n")
    subprocess.run(["git", "add", "pr_file.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "pr commit"], cwd=repo, check=True)
    pr_sha = head_sha(repo)
    subprocess.run(["git", "push", "-q", "origin", f"HEAD:refs/pull/{pr_number}/head"], cwd=repo, check=True)
    subprocess.run(["git", "reset", "-q", "--hard", main_sha], cwd=repo, check=True)

    return repo, pr_sha
