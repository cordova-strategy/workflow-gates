"""Tests for import-peer-worktrees.sh.

Runs the script as a subprocess against two clones, `live` and `peerside/peer`, of one bare origin.

Isolation: every script run sets `HOME` to a directory under `tmp_path` and runs under `isolated_git_env`, so neither
the contributor's `~/.claude-config-source` nor their global, XDG or system git config reaches the script.
The fixture's own git calls still run under the contributor's config.
Each clone sets `branch.autoSetupMerge=false`, an empty `core.hooksPath` and `maintenance.auto=false` in its own
config, so that config decides no upstream, hook or background maintenance.
`branch.autoSetupMerge=always` would give a branch made from a local branch an upstream on no remote the peer lists.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import bare_remote_with_default_branch, isolated_git_env

from ._branch_records_helpers import capture_source_state, requires_non_root, shim_path_env, write_cp_shim
from ._command_shim_helpers import _failing_tool_shims, _git_shim_that_fails_on_subcommand, _shim_match_count
from ._fsmonitor_hook_helpers import fsmonitor_marker_hook
from ._git_worktree_helpers import _clean_env, _commit_new_file, _git, _git_commit_is_present, _lock_worktree, _make_worktree
from ._worktree_lock_helpers import ADD_IN_FLIGHT_LOCK_REASON
from ._worktree_probe_helpers import no_git_reason

_SCRIPT = Path(__file__).parent.parent / "import-peer-worktrees.sh"
_USERINFO_URL = "https://user:placeholder@example.invalid/repo"
# worktree_is_clean's status call (_worktree-lib.sh), the one a peer status probe runs.
_STATUS = ("--no-optional-locks", "status", "--porcelain", "--ignore-submodules=none")
# The config pairs the script exports for every git call it makes.
_RUN_PAIRS = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "status.showUntrackedFiles", "GIT_CONFIG_VALUE_0": "normal"}
_RUN_PAIRS |= {"GIT_CONFIG_KEY_1": "core.fsmonitor", "GIT_CONFIG_VALUE_1": "false"}


class _Clones(NamedTuple):
    live: Path
    peer: Path
    home: Path
    env: dict[str, str]


class _ImportFixture(NamedTuple):
    clones: _Clones
    runner: Path
    feat: Path
    ticket: Path
    marker: Path
    run_env: dict[str, str]


def _make_clones(tmp_path: Path) -> _Clones:
    _, seed = bare_remote_with_default_branch(tmp_path)
    (seed / ".gitignore").write_text("agent-reviews/\n.claude/settings.local.json\n.claude/worktrees/\n")
    _git(seed, "add", ".gitignore")
    _git(seed, "commit", "-q", "-m", "ignore local state")
    _git(seed, "push", "-q", "origin", "main")
    empty_hooks = tmp_path / "empty-hooks"
    empty_hooks.mkdir()
    clones = (tmp_path / "live", tmp_path / "peerside" / "peer")
    for clone in clones:
        clone.parent.mkdir(exist_ok=True)
        subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(clone)], env=_clean_env(), check=True)
        for key, value in (("branch.autoSetupMerge", "false"), ("core.hooksPath", str(empty_hooks)),
                           ("maintenance.auto", "false"), ("user.email", "t@example.invalid"), ("user.name", "t")):
            _git(clone, "config", key, value)
    home = tmp_path / "home"
    home.mkdir()
    return _Clones(*clones, home, _isolated_env(tmp_path, home))


def _isolated_env(tmp_path: Path, home: Path) -> dict[str, str]:
    empty_xdg_config_home = tmp_path / "empty-xdg"
    empty_xdg_config_home.mkdir(exist_ok=True)
    return isolated_git_env(_clean_env(HOME=str(home)), empty_xdg_config_home)


def _set_parseable_origins(clones: _Clones) -> None:
    """Gives both clones origin URLs of different forms and letter case that parse as the same owner/repo."""
    _git(clones.live, "remote", "set-url", "origin", "git@github.com:example/repo.git")
    _git(clones.peer, "remote", "set-url", "origin", "https://github.com/Example/repo")


def _peer_worktree(peer: Path, branch: str, path: Path | None = None) -> Path:
    path = path or peer / ".claude" / "worktrees" / branch
    _git(peer, "branch", branch)
    _make_worktree(peer, branch, path)
    return path


def _branch_with_commit(repo: Path, branch: str, file_name: str) -> None:
    _git(repo, "checkout", "-q", "-b", branch)
    _commit_new_file(repo, file_name)
    _git(repo, "checkout", "-q", "main")


def _make_import_fixture(tmp_path: Path) -> _ImportFixture:
    clones = _make_clones(tmp_path)
    live, peer = clones.live, clones.peer
    feat = _peer_worktree(peer, "feat")
    ticket = _peer_worktree(peer, "ticket/name")
    for worktree in (feat, ticket):
        _commit_new_file(worktree, f"{worktree.name}.txt")
        (worktree / "agent-reviews" / "nested").mkdir(parents=True)
        (worktree / "agent-reviews" / "nested" / "review.md").write_text("finding\n")
        (worktree / ".claude").mkdir()
        (worktree / ".claude" / "settings.local.json").write_text("{}\n")
    # A merge value unlike refs/heads/feat, and on ticket/name a remote with no merge.
    _git(feat, "push", "-q", "-u", "origin", "feat:remote-feat")
    _git(peer, "config", "branch.ticket/name.remote", "origin")
    (peer / "agent-reviews").mkdir()
    (peer / "agent-reviews" / "main-review.md").write_text("finding\n")
    _set_parseable_origins(clones)
    marker, hook = fsmonitor_marker_hook(tmp_path)
    _git(peer, "config", "core.fsmonitor", str(hook))
    (clones.home / ".claude-config-source").write_text(f"{live}\n")
    runner = live / ".claude" / "worktrees" / "runner"
    _git(live, "worktree", "add", "-q", "-b", "runner", str(runner))
    # isolated_git_env drops GIT_CONFIG_PARAMETERS from its base, so these variables go on a copy of its result.
    run_env = {**clones.env, "GIT_CONFIG_PARAMETERS": f"'core.fsmonitor'='{hook}'", "GIT_CONFIG": str(peer / ".git" / "config")}
    run_env["GIT_OBJECT_DIRECTORY"] = str(peer / ".git" / "objects")
    return _ImportFixture(clones, runner, feat, ticket, marker, run_env)


def _run(cwd: Path, arguments: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run([str(_SCRIPT), *arguments], cwd=cwd, env=env, capture_output=True, text=True, check=False)


def _run_import(fixture: _ImportFixture, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """Runs from a live linked worktree, deeper than live main, with the peer's path relative to it."""
    relative_peer = os.path.relpath(fixture.clones.peer, fixture.runner)
    return _run(fixture.runner, [relative_peer], env or fixture.run_env)


def _git_under(env: dict[str, str], repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=True).stdout.strip()


def _target(live: Path, branch: str) -> Path:
    return Path(os.path.realpath(live)) / ".claude" / "worktrees" / branch


def _imported(peer_path: Path, branch: str, live: Path, notes: str = "") -> str:
    return f"imported {branch}: {peer_path} -> {_target(live, branch)}{notes}"


def _held(branch: str, peer_path: Path, live_path: Path, uncommitted="no", lacks="no", notes="") -> str:
    return (
        f"held {branch}: {peer_path} and {live_path}; uncommitted changes: {uncommitted}; "
        f"commits the live branch lacks: {lacks}{notes}"
    )


def _import_record_lines(fixture: _ImportFixture, feat_notes: str = "") -> list[str]:
    live, peer = fixture.clones.live, fixture.clones.peer
    return [
        _held("main", peer, live),
        _imported(fixture.feat, "feat", live, feat_notes),
        _imported(fixture.ticket, "ticket/name", live),
    ]


def _assert_report(result: subprocess.CompletedProcess, expected: list[str], exit_status: int) -> None:
    lines = result.stdout.splitlines()
    assert sorted(lines) == sorted(expected), result.stderr
    if any(line.startswith("Import:") for line in expected):
        assert lines[-1].startswith("Import: complete")
    else:
        assert not any(line.startswith("Import:") for line in lines)
    assert result.returncode == exit_status, result.stderr


def _assert_no_fatal_line(result: subprocess.CompletedProcess) -> None:
    assert not any(line.startswith("fatal:") for line in result.stderr.splitlines()), result.stderr


def _assert_die_token(result: subprocess.CompletedProcess, token: str) -> None:
    assert (result.stderr.splitlines() or [""])[-1].startswith(f"import-peer-worktrees.sh: {token}: "), result.stderr


def _trees_equal(first: Path, second: Path) -> bool:
    return subprocess.run(["diff", "-r", str(first), str(second)], capture_output=True, check=False).returncode == 0


def _staging_entries(live: Path) -> list[Path]:
    """The copy's staging directories under the live common directory, named with the prefix the script's mktemp uses."""
    return sorted((live / ".git").glob("agent-reviews-import.*"))


def _cp_wrapper_env(tmp_path: Path, env: dict[str, str], after_real_cp: str) -> dict[str, str]:
    """Returns env with a `cp` first on PATH that runs the real cp, then the given shell lines."""
    wrapper_dir = tmp_path / "cp-wrapper"
    write_cp_shim(wrapper_dir, f'"$REAL_CP" "$@" || exit 1\n{after_real_cp}')
    return shim_path_env(env, wrapper_dir)


def test_import_carries_branches_upstream_and_reviews_and_writes_nothing_in_the_peer(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    base_env = fixture.clones.env
    # A tag on an imported tip, which a fetch without --no-tags would follow into live.
    _git(peer, "tag", "-a", "-m", "peer tag", "peer-tag", "feat")
    # A branch at main's tip with no commit of its own, so live has the tip but not the branch.
    fresh = _peer_worktree(peer, "fresh")
    # The fixture's own worktree add runs the peer's fsmonitor hook, so the marker is cleared before the script's run.
    fixture.marker.unlink(missing_ok=True)
    # A stat-dirty, unchanged tracked file, which a status run with optional locks on refreshes in the index.
    os.utime(peer / ".gitignore", ns=(1_000_000_000, 1_000_000_000))
    peer_before = capture_source_state(peer)
    tips = [_git_under(base_env, peer, "rev-parse", branch) for branch in ("feat", "ticket/name")]
    assert not any(_git_commit_is_present(live, tip, base_env) for tip in tips)

    result = _run_import(fixture)

    assert not {"GIT_CONFIG_PARAMETERS", "GIT_CONFIG", "GIT_OBJECT_DIRECTORY"} & base_env.keys()
    assert all(_git_commit_is_present(live, tip, base_env) for tip in tips)
    assert not (live / ".git" / "FETCH_HEAD").exists()
    _assert_report(
        result,
        [*_import_record_lines(fixture), _imported(fresh, "fresh", live), "stashes 0", "Import: complete, 0 items"],
        0,
    )
    _assert_no_fatal_line(result)
    assert _git_under(base_env, live, "tag", "--list") == ""
    for worktree, branch in ((fixture.feat, "feat"), (fixture.ticket, "ticket/name")):
        target = _target(live, branch)
        assert _git_under(base_env, target, "rev-parse", "HEAD") == _git_under(base_env, peer, "rev-parse", branch)
        assert _git_under(base_env, target, "symbolic-ref", "--short", "HEAD") == branch
        assert _trees_equal(worktree / "agent-reviews", target / "agent-reviews")
        assert not (target / ".claude" / "settings.local.json").exists()
    assert _git_under(base_env, live, "config", "branch.feat.remote") == "origin"
    assert _git_under(base_env, live, "config", "branch.feat.merge") == "refs/heads/remote-feat"
    unset_remote = ["git", "-C", str(live), "config", "--get", "branch.ticket/name.remote"]
    assert subprocess.run(unset_remote, env=base_env, capture_output=True, check=False).returncode == 1
    assert not os.path.lexists(live / "agent-reviews")
    assert not (live / ".claude" / "settings.local.json").exists()
    assert ".git/index" in peer_before
    assert capture_source_state(peer) == peer_before
    assert not fixture.marker.exists()

    # Positive controls:
    # - a status run with optional locks on rewrites the peer's index
    # - the hook fires from the peer's config
    # - the hook fires from a `-c`, past the script's config pairs
    optional_locks_on_env = {key: value for key, value in base_env.items() if key != "GIT_OPTIONAL_LOCKS"}
    subprocess.run(["git", "-C", str(peer), "status", "--porcelain"], env=optional_locks_on_env, check=True, capture_output=True)
    assert capture_source_state(peer)[".git/index"] != peer_before[".git/index"]
    assert fixture.marker.exists()
    fixture.marker.unlink()
    subprocess.run(["git", "-C", str(peer), *_STATUS], env={**fixture.run_env, **_RUN_PAIRS}, check=True, capture_output=True)
    assert fixture.marker.exists()


def test_status_probe_does_not_run_a_populated_submodules_own_fsmonitor(tmp_path):
    clones = _make_clones(tmp_path)
    _set_parseable_origins(clones)
    marker, hook = fsmonitor_marker_hook(tmp_path)
    peer_worktree = _peer_worktree(clones.peer, "with-submodule")
    # The origin repository serves as the submodule's own repository.
    _git(peer_worktree, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(tmp_path / "origin.git"), "sm")
    _git(peer_worktree, "commit", "-q", "-m", "add submodule")
    _git(peer_worktree / "sm", "config", "core.fsmonitor", str(hook))
    # Positive control: a status run without the script's config pairs runs the submodule's hook.
    subprocess.run(["git", "-C", str(peer_worktree), *_STATUS], env=clones.env, check=True, capture_output=True)
    assert marker.exists()
    marker.unlink()

    result = _run(clones.live, [str(clones.peer)], clones.env)

    assert _imported(peer_worktree, "with-submodule", clones.live) in result.stdout.splitlines(), result.stderr
    assert not marker.exists()


def _started_command_lines(trace_file: Path) -> list[list[str]]:
    """The argv of every process a GIT_TRACE2_EVENT file records starting, child processes included."""
    events = [json.loads(line) for line in trace_file.read_text().splitlines()]
    return [event["argv"] for event in events if event["event"] == "start"]


def _is_maintenance_run(argv: list[str]) -> bool:
    return argv[1:3] == ["maintenance", "run"]


def test_import_fetch_starts_no_background_maintenance(tmp_path):
    """Pins that the import's fetch passes the flag that stops auto maintenance. It cannot test that no
    maintenance outlives the run, because the detach overrides below make a started run finish in the foreground."""
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    for key, value in (("maintenance.auto", "true"), ("maintenance.autoDetach", "false"), ("gc.autoDetach", "false")):
        _git(live, "config", key, value)
    import_trace, control_trace = tmp_path / "import-trace.json", tmp_path / "control-trace.json"

    result = _run_import(fixture, {**fixture.run_env, "GIT_TRACE2_EVENT": str(import_trace)})
    # Positive control: a plain fetch in the same clone starts the maintenance run the import's fetch must not.
    plain_fetch = ["git", "-C", str(live), "fetch", "--quiet", str(peer), "refs/heads/main:refs/remotes/peer/main"]
    control_env = {**fixture.clones.env, "GIT_TRACE2_EVENT": str(control_trace)}
    subprocess.run(plain_fetch, env=control_env, check=True, capture_output=True)

    # The fetch ran to its end, because a failed fetch prints a `fetch failed` line in place of `imported`.
    assert _imported(fixture.feat, "feat", live) in result.stdout.splitlines(), result.stderr
    import_commands = _started_command_lines(import_trace)
    assert any("fetch" in argv and "refs/heads/feat:refs/heads/feat" in argv for argv in import_commands)
    assert not any(_is_maintenance_run(argv) for argv in import_commands)
    assert any(_is_maintenance_run(argv) for argv in _started_command_lines(control_trace))


def test_live_checkout_hook_run_by_the_import_sees_the_c_locale_whatever_the_caller_sets(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live_hooks = tmp_path / "live-hooks"
    live_hooks.mkdir()
    observed_locales = tmp_path / "observed-locales"
    post_checkout = live_hooks / "post-checkout"
    post_checkout.write_text(f'#!/bin/sh\necho "$LC_ALL" >> {shlex.quote(str(observed_locales))}\n')
    post_checkout.chmod(0o755)
    _git(fixture.clones.live, "config", "core.hooksPath", str(live_hooks))

    result = _run_import(fixture, {**fixture.run_env, "LC_ALL": "de_DE.UTF-8"})

    assert result.returncode == 0, result.stderr
    # One line per imported worktree: `feat` and `ticket/name`.
    assert observed_locales.read_text().split() == ["C", "C"]


def test_rerun_over_a_complete_import_writes_nothing(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live = fixture.clones.live
    assert _run_import(fixture).returncode == 0
    feat_target = _target(live, "feat")
    _lock_worktree(live, feat_target, "claude-code pid 4242 session example-session")
    (fixture.clones.home / ".claude-config-source").write_text(f"{tmp_path / 'moved-away'}\n")
    live_before = capture_source_state(live)

    result = _run_import(fixture)

    _assert_report(
        result,
        [
            _held("main", fixture.clones.peer, live),
            _held("feat", fixture.feat, feat_target),
            _held("ticket/name", fixture.ticket, _target(live, "ticket/name")),
            "stashes 0",
            "Import: complete, 0 items",
        ],
        0,
    )
    _assert_no_fatal_line(result)
    assert ".git/index" in live_before
    assert capture_source_state(live) == live_before


def test_report_names_each_skip_outside_tree_held_branch_unpushed_branch_and_stash(tmp_path):
    clones = _make_clones(tmp_path)
    live, peer = clones.live, clones.peer
    peerside = peer.parent
    _git(peer, "config", "status.showUntrackedFiles", "no")
    untracked = _peer_worktree(peer, "u")
    (untracked / "scratch.txt").write_text("scratch\n")
    detached = peerside / "detached"
    _git(peer, "worktree", "add", "-q", "--detach", str(detached))
    gone = _peer_worktree(peer, "gone")
    shutil.rmtree(gone)
    # git gives a locked record whose directory is gone no prunable reason.
    missing = _peer_worktree(peer, "m")
    held_missing = _peer_worktree(peer, "j")
    for record in (missing, held_missing):
        _lock_worktree(peer, record, None)
        shutil.rmtree(record)
    unborn = peer / ".claude" / "worktrees" / "o"
    _git(peer, "worktree", "add", "-q", "--orphan", "-b", "o", str(unborn))
    nested = _peer_worktree(peer, "a/b/c")
    dash = peer / ".claude" / "worktrees" / "dash"
    _git(peer, "worktree", "add", "-q", "--detach", str(dash))
    _git(dash, "update-ref", "refs/heads/-x", "HEAD")
    _git(dash, "symbolic-ref", "HEAD", "refs/heads/-x")
    file_target = _peer_worktree(peer, "t")
    diverged = _peer_worktree(peer, "d")
    _commit_new_file(diverged, "peer-d.txt")
    _branch_with_commit(live, "d", "live-d.txt")
    elsewhere = _peer_worktree(peer, "elsewhere", peerside / "peer-elsewhere")
    dangling = _peer_worktree(peer, "k")
    (dangling / "agent-reviews").mkdir()
    (dangling / "agent-reviews" / "gone-link").symlink_to(tmp_path / "nowhere")
    _branch_with_commit(peer, "n", "peer-n.txt")
    (peer / "f").write_text("stashed\n")
    _git(peer, "stash", "-q")
    (peer / "main-scratch.txt").write_text("scratch\n")
    held = _peer_worktree(peer, "h")
    _commit_new_file(held, "peer-h.txt")
    held_origin = _peer_worktree(peer, "q")
    held_lacking = _peer_worktree(peer, "l")
    _commit_new_file(held_lacking, "peer-l.txt")
    # A locked record keeps no prunable reason once its `.git` is gone, so the status probe is what fails.
    unprobed, held_unprobed = _peer_worktree(peer, "p"), _peer_worktree(peer, "r")
    for record in (unprobed, held_unprobed):
        _lock_worktree(peer, record, None)
        (record / ".git").unlink()
    live_h, live_l, live_q, live_r = (live / ".claude" / "worktrees" / branch for branch in ("h", "l", "q", "r"))
    for branch in ("h", "j", "l", "q", "r"):
        _git(live, "worktree", "add", "-q", "-b", branch, str(live / ".claude" / "worktrees" / branch))
    for branch in ("elsewhere", "h"):
        _git(peer, "config", f"branch.{branch}.remote", _USERINFO_URL)
        _git(peer, "config", f"branch.{branch}.merge", f"refs/heads/{branch}")
    link_target = tmp_path / "linked-reviews"
    link_target.mkdir()
    (link_target / "kept.md").write_text("kept\n")
    _git(live, "checkout", "-q", "-b", "e")
    (live / "agent-reviews").symlink_to(link_target)
    _git(live, "add", "-f", "agent-reviews")
    _git(live, "commit", "-q", "-m", "track agent-reviews as a link")
    _git(live, "checkout", "-q", "main")
    tracked_link = _peer_worktree(peer, "e")
    unfinished = _peer_worktree(peer, "f")
    for worktree in (tracked_link, unfinished):
        (worktree / "agent-reviews").mkdir()
        (worktree / "agent-reviews" / "review.md").write_text("finding\n")
    live_f = live / ".claude" / "worktrees" / "f"
    _git(live, "worktree", "add", "-q", "-b", "f", str(live_f))
    _lock_worktree(live, live_f, ADD_IN_FLIGHT_LOCK_REASON)
    (live / ".claude" / "worktrees" / "t").write_text("a file at the import target\n")
    _git(peer, "remote", "add", "second", "https://example.invalid/second.git")
    second = _peer_worktree(peer, "g")
    _git(peer, "config", "branch.g.remote", "second")
    _git(peer, "config", "branch.g.merge", "refs/heads/g")
    for branch in ("e", "q"):
        _git(peer, "config", f"branch.{branch}.remote", "origin")
        _git(peer, "config", f"branch.{branch}.merge", f"refs/heads/{branch}")
    # Live's own upstream for e, unlike the pair the peer's would write.
    _git(live, "config", "branch.e.remote", "origin")
    _git(live, "config", "branch.e.merge", "refs/heads/other")
    peerside_before = capture_source_state(peerside)
    link_target_before = capture_source_state(link_target)

    result = _run(live, [str(peer)], clones.env)

    _assert_report(
        result,
        [
            _held("main", peer, live, uncommitted="yes"),
            f"skipped {untracked}: uncommitted changes",
            f"outside {detached}",
            f"skipped {detached}: detached HEAD",
            f"skipped {gone}: directory gone (gitdir file points to non-existent location)",
            f"skipped {missing}: directory missing",
            f"skipped {held_missing}: directory missing",
            f"skipped {unborn}: branch has no commit",
            f"skipped {nested}: branch name has more than one /",
            f"skipped {dash}: branch name not usable",
            f"skipped {file_target}: {_target(live, 't')} exists and is not a directory",
            f"skipped {diverged}: fetch failed",
            f"outside {elsewhere}",
            _imported(elsewhere, "elsewhere", live, "; upstream not carried"),
            _imported(dangling, "k", live, "; agent-reviews not copied (not a plain directory)"),
            _held("h", held, live_h, lacks="yes", notes="; upstream not carried"),
            _held("l", held_lacking, live_l, lacks="yes"),
            f"skipped {unprobed}: {no_git_reason(unprobed)}",
            _held("r", held_unprobed, live_r, uncommitted="unknown"),
            _imported(tracked_link, "e", live, "; agent-reviews not copied (destination not created)"),
            _held("f", unfinished, live_f, notes="; live worktree unfinished"),
            _held("q", held_origin, live_q, notes="; upstream not carried (origin)"),
            _imported(second, "g", live, "; upstream not carried (second)"),
            "unpushed d",
            "unpushed h",
            "unpushed l",
            "unpushed n",
            "stashes 1",
            "Import: complete, 28 items",
        ],
        1,
    )
    assert _git_under(clones.env, live, "config", "branch.e.remote") == "origin"
    assert _git_under(clones.env, live, "config", "branch.e.merge") == "refs/heads/other"
    assert "placeholder" not in result.stdout + result.stderr
    assert not os.path.lexists(_target(live, "k") / "agent-reviews")
    assert not os.path.lexists(live_f / "agent-reviews")
    assert "kept.md" in link_target_before
    assert capture_source_state(link_target) == link_target_before
    assert "peer-elsewhere/.git" in peerside_before
    assert capture_source_state(peerside) == peerside_before


@pytest.mark.parametrize(
    ("refusal", "token"),
    [("different-origin", "origin"), ("no-origin", "origin"), ("live-worktree", "same-repo"), ("plain-directory", "no-peer"),
     ("stowed-checkout", "stowed-peer"), ("outside-any-checkout", "no-repo"), ("unparsable-peer-config", "no-peer")],
)
def test_refusal_writes_nothing_and_prints_no_import_line(tmp_path, refusal, token):
    clones = _make_clones(tmp_path)
    live, peer = clones.live, clones.peer
    cwd, argument, env = live, peer, clones.env
    if refusal == "different-origin":
        _git(peer, "remote", "set-url", "origin", _USERINFO_URL)
    elif refusal == "no-origin":
        _git(peer, "remote", "remove", "origin")
    elif refusal == "live-worktree":
        argument = live / ".claude" / "worktrees" / "x"
        _git(live, "worktree", "add", "-q", "-b", "x", str(argument))
    elif refusal == "plain-directory":
        argument = tmp_path / "plain"
        argument.mkdir()
    elif refusal == "stowed-checkout":
        # A linked worktree of the peer, so a comparison of top-level paths would not refuse it.
        argument = _peer_worktree(peer, "s")
        (clones.home / ".claude-config-source").write_text(f"{peer}\n")
    elif refusal == "unparsable-peer-config":
        (peer / ".git" / "config").write_text("[unterminated\n")
    else:
        cwd = tmp_path / "outside"
        cwd.mkdir()
    live_before = capture_source_state(live)

    result = _run(cwd, [str(argument)], env)

    _assert_report(result, [], 1)
    _assert_die_token(result, token)
    assert ".git/index" in live_before
    assert capture_source_state(live) == live_before
    if refusal == "different-origin":
        assert os.path.realpath(live) in result.stderr
        assert os.path.realpath(peer) in result.stderr
        assert "placeholder" not in result.stdout + result.stderr
    if refusal == "stowed-checkout":
        assert ".claude-config-source" in result.stderr
    if refusal == "unparsable-peer-config":
        # git's own reason stays visible above the no-peer token line.
        assert any(line.startswith("fatal: bad config line") for line in result.stderr.splitlines()), result.stderr


@pytest.mark.parametrize("arguments", [[], ["first", "second"], ["--dry-run"]], ids=["none", "two", "dry-run"])
def test_bad_arguments_exit_2_with_no_import_line(tmp_path, arguments):
    home = tmp_path / "home"
    home.mkdir()

    result = _run(tmp_path, arguments, _isolated_env(tmp_path, home))

    _assert_report(result, [], 2)
    _assert_die_token(result, "usage")


def test_abort_before_the_last_step_prints_no_import_line(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    shim_dir = _git_shim_that_fails_on_subcommand(tmp_path, "*for-each-ref*", exit_status=1)

    result = _run_import(fixture, shim_path_env(fixture.run_env, shim_dir))

    _assert_report(result, _import_record_lines(fixture), 1)
    _assert_die_token(result, "peer-read-failed")


# The run's first `worktree list` is the no-repo check, so the list-failed sites start at the second.
@pytest.mark.parametrize(
    ("failing_listing_number", "listed_checkout", "reports_main_record"),
    [
        pytest.param(2, "the peer", False, id="peer"),
        pytest.param(3, "the live checkout", False, id="live-before-the-records"),
        pytest.param(4, "the live checkout", True, id="live-after-an-add"),
    ],
)
def test_failed_worktree_listing_inside_a_repository_ends_the_run(
    tmp_path, failing_listing_number, listed_checkout, reports_main_record
):
    fixture = _make_import_fixture(tmp_path)
    shim_dir = _git_shim_that_fails_on_subcommand(
        tmp_path, "*worktree list*", exit_status=1, fail_only_match_number=failing_listing_number
    )

    result = _run_import(fixture, shim_path_env(fixture.run_env, shim_dir))

    assert _shim_match_count(shim_dir) == failing_listing_number
    expected_lines = [_held("main", fixture.clones.peer, fixture.clones.live)] if reports_main_record else []
    _assert_report(result, expected_lines, 1)
    _assert_die_token(result, "list-failed")
    assert result.stderr.splitlines()[-1].endswith(f"'git worktree list' failed in {listed_checkout}")


@requires_non_root
def test_add_failure_is_an_item_and_a_rerun_imports_the_branch(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    worktrees_dir = fixture.clones.live / ".claude" / "worktrees"
    worktrees_dir.chmod(0o555)
    try:
        failed = _run_import(fixture)
    finally:
        worktrees_dir.chmod(0o755)

    _assert_report(
        failed,
        [
            _held("main", fixture.clones.peer, fixture.clones.live),
            f"skipped {fixture.feat}: add failed",
            f"skipped {fixture.ticket}: add failed",
            "stashes 0",
            "Import: complete, 2 items",
        ],
        1,
    )
    _assert_report(_run_import(fixture), [*_import_record_lines(fixture), "stashes 0", "Import: complete, 0 items"], 0)


@requires_non_root
def test_copy_failure_is_an_item_until_a_rerun_finishes_the_copy(tmp_path):
    # No peer snapshot: capture_source_state raises on the unreadable file.
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    target = _target(live, "feat")
    unreadable = fixture.feat / "agent-reviews" / "nested" / "review.md"
    later_records = [_held("ticket/name", fixture.ticket, _target(live, "ticket/name")), "stashes 0"]
    unreadable.chmod(0)
    try:
        first = _run_import(fixture)
        first_records = _import_record_lines(fixture, "; agent-reviews not copied (copy failed)")
        _assert_report(first, [*first_records, "stashes 0", "Import: complete, 1 items"], 1)
        assert not os.path.lexists(target / "agent-reviews")
        # `ticket/name`'s copy succeeds in this run, so this pins the staging removal after a failed and a successful copy.
        assert _staging_entries(live) == []
        second = _run_import(fixture)
        _assert_report(
            second,
            [
                _held("main", peer, live),
                _held("feat", fixture.feat, target, notes="; agent-reviews not copied (copy failed)"),
                *later_records,
                "Import: complete, 1 items",
            ],
            1,
        )
    finally:
        unreadable.chmod(0o644)

    third = _run_import(fixture)

    _assert_report(
        third,
        [
            _held("main", peer, live),
            _held("feat", fixture.feat, target, notes="; agent-reviews copied"),
            *later_records,
            "Import: complete, 0 items",
        ],
        0,
    )
    assert _trees_equal(fixture.feat / "agent-reviews", target / "agent-reviews")


def test_copy_that_exits_zero_after_truncating_a_nested_file_is_caught_by_the_comparison(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    # Truncating after a real copy models a short write inside a subdirectory that cp still reports as success.
    short_write_env = _cp_wrapper_env(
        tmp_path, fixture.run_env, 'for destination; do :; done\n: > "$destination/nested/review.md"\n'
    )
    not_copied = "; agent-reviews not copied (copy failed)"

    result = _run_import(fixture, short_write_env)

    _assert_report(
        result,
        [
            _held("main", peer, live),
            _imported(fixture.feat, "feat", live, not_copied),
            _imported(fixture.ticket, "ticket/name", live, not_copied),
            "stashes 0",
            "Import: complete, 2 items",
        ],
        1,
    )
    assert not any(os.path.lexists(_target(live, branch) / "agent-reviews") for branch in ("feat", "ticket/name"))
    assert _staging_entries(live) == []


@requires_non_root
def test_failed_removal_of_the_staging_directory_leaves_it_and_does_not_end_the_run(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live = fixture.clones.live
    failing_rm_dir = _failing_tool_shims(tmp_path, "failing-rm", "rm")
    unreadable = fixture.feat / "agent-reviews" / "nested" / "review.md"
    unreadable.chmod(0)
    try:
        result = _run_import(fixture, shim_path_env(fixture.run_env, failing_rm_dir))
    finally:
        unreadable.chmod(0o644)

    _assert_report(
        result,
        [*_import_record_lines(fixture, "; agent-reviews not copied (copy failed)"), "stashes 0", "Import: complete, 1 items"],
        1,
    )
    assert not os.path.lexists(_target(live, "feat") / "agent-reviews")
    # The positive control for the staging glob that
    # test_copy_failure_is_an_item_until_a_rerun_finishes_the_copy reads through the same helper.
    assert _staging_entries(live) != []


def test_copy_killed_mid_run_leaves_no_agent_reviews_and_a_rerun_finishes_the_copy(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    target = _target(live, "feat")
    # An untracked file makes `ticket/name` a skip whichever order git lists the records in.
    (fixture.ticket / "untracked.txt").write_text("untracked\n")
    kill_after_copy_env = _cp_wrapper_env(tmp_path, fixture.run_env, 'kill -KILL "$PPID"\n')

    killed = _run_import(fixture, kill_after_copy_env)

    # The kill must reach the script, which is the shim's parent.
    assert killed.returncode == -signal.SIGKILL
    assert not os.path.lexists(target / "agent-reviews")

    rerun = _run_import(fixture)

    _assert_report(
        rerun,
        [
            _held("main", peer, live),
            _held("feat", fixture.feat, target, notes="; agent-reviews copied"),
            f"skipped {fixture.ticket}: uncommitted changes",
            "unpushed ticket/name",
            "stashes 0",
            "Import: complete, 2 items",
        ],
        1,
    )
    assert _trees_equal(fixture.feat / "agent-reviews", target / "agent-reviews")


def test_held_live_record_whose_directory_is_gone_is_an_item_and_creates_no_directory(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    target = _target(live, "feat")
    _assert_report(_run_import(fixture), [*_import_record_lines(fixture), "stashes 0", "Import: complete, 0 items"], 0)
    # Deleting the directory without `git worktree prune` leaves the live record registered.
    shutil.rmtree(target)

    result = _run_import(fixture)

    _assert_report(
        result,
        [
            _held("main", peer, live),
            _held("feat", fixture.feat, target, notes="; agent-reviews not copied (destination not created)"),
            _held("ticket/name", fixture.ticket, _target(live, "ticket/name")),
            "stashes 0",
            "Import: complete, 1 items",
        ],
        1,
    )
    assert not os.path.lexists(target)
    assert _staging_entries(live) == []


def test_entry_made_at_the_destination_after_the_check_is_kept_and_the_copy_is_an_item(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    target = _target(live, "feat")
    # An untracked file makes `ticket/name` a skip, so the shim runs for `feat` alone.
    (fixture.ticket / "untracked.txt").write_text("untracked\n")
    entry = target / "agent-reviews" / "entry.md"
    entry_made_after_copy_env = _cp_wrapper_env(
        tmp_path,
        fixture.run_env,
        f"mkdir -p {shlex.quote(str(entry.parent))} && echo kept > {shlex.quote(str(entry))} || exit 1\n",
    )

    result = _run_import(fixture, entry_made_after_copy_env)

    _assert_report(
        result,
        [
            _held("main", peer, live),
            _imported(fixture.feat, "feat", live, "; agent-reviews not copied (copy failed)"),
            f"skipped {fixture.ticket}: uncommitted changes",
            "unpushed ticket/name",
            "stashes 0",
            "Import: complete, 3 items",
        ],
        1,
    )
    assert entry.read_text() == "kept\n"
    assert list((target / "agent-reviews").iterdir()) == [entry]
    assert _staging_entries(live) == []


def test_two_peer_records_on_one_branch_import_one_and_report_the_other_held(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    target = _target(live, "feat")
    second_record = peer / ".claude" / "worktrees" / "feat-again"
    _git(peer, "worktree", "add", "-q", "--force", str(second_record), "feat")
    # Both records carry agent-reviews/, so whichever imports first copies it and the other has nothing to finish.
    (second_record / "agent-reviews").mkdir()
    (second_record / "agent-reviews" / "review.md").write_text("finding\n")

    result = _run_import(fixture)

    lines = result.stdout.splitlines()
    imported_records = [record for record in (fixture.feat, second_record) if _imported(record, "feat", live) in lines]
    assert len(imported_records) == 1, result.stdout
    held_record = second_record if imported_records[0] == fixture.feat else fixture.feat
    _assert_report(
        result,
        [
            _held("main", peer, live),
            _imported(imported_records[0], "feat", live),
            _held("feat", held_record, target),
            _imported(fixture.ticket, "ticket/name", live),
            "stashes 0",
            "Import: complete, 0 items",
        ],
        0,
    )
    assert os.path.isdir(target / "agent-reviews")


def _rerun_after_failed_feat_upstream_lines(fixture: _ImportFixture) -> list[str]:
    live = fixture.clones.live
    return [
        _held("main", fixture.clones.peer, live),
        _imported(fixture.feat, "feat", live),
        _held("ticket/name", fixture.ticket, _target(live, "ticket/name")),
        "stashes 0",
        "Import: complete, 0 items",
    ]


def test_upstream_write_failure_is_an_item_and_a_rerun_writes_both_keys(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    config_lock = live / ".git" / "config.lock"
    config_lock.write_text("")

    first = _run_import(fixture)

    config_lock.unlink()
    _assert_report(
        first,
        [
            _held("main", peer, live),
            f"skipped {fixture.feat}: upstream not written",
            _imported(fixture.ticket, "ticket/name", live),
            "stashes 0",
            "Import: complete, 1 items",
        ],
        1,
    )
    assert not os.path.lexists(_target(live, "feat"))

    second = _run_import(fixture)

    _assert_report(second, _rerun_after_failed_feat_upstream_lines(fixture), 0)
    assert _git_under(fixture.clones.env, live, "config", "branch.feat.remote") == "origin"
    assert _git_under(fixture.clones.env, live, "config", "branch.feat.merge") == "refs/heads/remote-feat"


def test_failed_remote_key_write_leaves_only_the_merge_key_and_a_rerun_writes_both(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, env = fixture.clones.live, fixture.clones.env
    shim_dir = _git_shim_that_fails_on_subcommand(tmp_path, "*config branch.feat.remote origin*", exit_status=1)

    first = _run_import(fixture, shim_path_env(fixture.run_env, shim_dir))

    assert f"skipped {fixture.feat}: upstream not written" in first.stdout.splitlines()
    assert _git_under(env, live, "config", "branch.feat.merge") == "refs/heads/remote-feat"
    unset_remote = ["git", "-C", str(live), "config", "--get", "branch.feat.remote"]
    assert subprocess.run(unset_remote, env=env, capture_output=True, check=False).returncode == 1

    second = _run_import(fixture)

    _assert_report(second, _rerun_after_failed_feat_upstream_lines(fixture), 0)
    assert _git_under(env, live, "config", "branch.feat.remote") == "origin"
    assert _git_under(env, live, "config", "branch.feat.merge") == "refs/heads/remote-feat"
