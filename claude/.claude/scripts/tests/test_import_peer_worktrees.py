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

import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import bare_remote_with_default_branch, isolated_git_env

from ._branch_records_helpers import capture_source_state, requires_non_root
from .conftest import _clean_env, _git, _git_shim_that_fails_on_subcommand, _make_worktree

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


def _peer_worktree(peer: Path, branch: str, path: Path | None = None) -> Path:
    path = path or peer / ".claude" / "worktrees" / branch
    _git(peer, "branch", branch)
    _make_worktree(peer, branch, path)
    return path


def _commit(repo: Path, file_name: str) -> None:
    (repo / file_name).write_text(f"{file_name}\n")
    _git(repo, "add", file_name)
    _git(repo, "commit", "-q", "-m", f"add {file_name}")


def _branch_with_commit(repo: Path, branch: str, file_name: str) -> None:
    """A commit on a new `branch` of `repo`'s main checkout, which then returns to main."""
    _git(repo, "checkout", "-q", "-b", branch)
    _commit(repo, file_name)
    _git(repo, "checkout", "-q", "main")


def _make_import_fixture(tmp_path: Path) -> _ImportFixture:
    clones = _make_clones(tmp_path)
    live, peer = clones.live, clones.peer
    feat = _peer_worktree(peer, "feat")
    ticket = _peer_worktree(peer, "ticket/name")
    for worktree in (feat, ticket):
        _commit(worktree, f"{worktree.name}.txt")
        (worktree / "agent-reviews" / "nested").mkdir(parents=True)
        (worktree / "agent-reviews" / "nested" / "review.md").write_text("finding\n")
        (worktree / ".claude").mkdir()
        (worktree / ".claude" / "settings.local.json").write_text("{}\n")
    # A merge value unlike refs/heads/feat, and on ticket/name a remote with no merge.
    _git(feat, "push", "-q", "-u", "origin", "feat:remote-feat")
    _git(peer, "config", "branch.ticket/name.remote", "origin")
    (peer / "agent-reviews").mkdir()
    (peer / "agent-reviews" / "main-review.md").write_text("finding\n")
    _git(live, "remote", "set-url", "origin", "git@github.com:example/repo.git")
    _git(peer, "remote", "set-url", "origin", "https://github.com/Example/repo")
    marker = tmp_path / "fsmonitor-ran"
    hook = tmp_path / "fsmonitor-hook"
    hook.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(marker))}\n")
    hook.chmod(0o755)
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


def _has_commit(env: dict[str, str], repo: Path, tip: str) -> bool:
    probe = ["git", "-C", str(repo), "cat-file", "-e", f"{tip}^{{commit}}"]
    return subprocess.run(probe, env=env, capture_output=True, check=False).returncode == 0


def _trees_equal(first: Path, second: Path) -> bool:
    return subprocess.run(["diff", "-r", str(first), str(second)], capture_output=True, check=False).returncode == 0


def test_import_carries_branches_upstream_and_reviews_and_writes_nothing_in_the_peer(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live, peer = fixture.clones.live, fixture.clones.peer
    base_env = fixture.clones.env
    peer_before = capture_source_state(peer)
    tips = [_git_under(base_env, peer, "rev-parse", branch) for branch in ("feat", "ticket/name")]
    assert not any(_has_commit(base_env, live, tip) for tip in tips)

    result = _run_import(fixture)

    assert not {"GIT_CONFIG_PARAMETERS", "GIT_CONFIG", "GIT_OBJECT_DIRECTORY"} & base_env.keys()
    assert all(_has_commit(base_env, live, tip) for tip in tips)
    _assert_report(result, [*_import_record_lines(fixture), "stashes 0", "Import: complete, 0 items"], 0)
    _assert_no_fatal_line(result)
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

    # Positive controls: the snapshot sees an index touch, and the hook fires from the peer's config and, past the
    # script's config pairs, from a `-c`.
    os.utime(peer / ".git" / "index", ns=(1_000_000_000, 1_000_000_000))
    assert capture_source_state(peer) != peer_before
    subprocess.run(["git", "-C", str(peer), *_STATUS], env=base_env, check=True, capture_output=True)
    assert fixture.marker.exists()
    fixture.marker.unlink()
    subprocess.run(["git", "-C", str(peer), *_STATUS], env={**fixture.run_env, **_RUN_PAIRS}, check=True, capture_output=True)
    assert fixture.marker.exists()


def test_rerun_over_a_complete_import_writes_nothing(tmp_path):
    fixture = _make_import_fixture(tmp_path)
    live = fixture.clones.live
    assert _run_import(fixture).returncode == 0
    feat_target = _target(live, "feat")
    admin_dir = Path(_git(feat_target, "rev-parse", "--absolute-git-dir").strip())
    (admin_dir / "locked").write_text("claude-code pid 4242 session example-session")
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
        _git(peer, "worktree", "lock", str(record))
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
    _commit(diverged, "peer-d.txt")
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
    _commit(held, "peer-h.txt")
    held_origin = _peer_worktree(peer, "q")
    live_h, live_q = (live / ".claude" / "worktrees" / branch for branch in ("h", "q"))
    for branch in ("h", "j", "q"):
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
    (Path(_git(live_f, "rev-parse", "--absolute-git-dir").strip()) / "locked").write_text("initializing")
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
            _imported(tracked_link, "e", live, "; agent-reviews not copied (destination not created)"),
            _held("f", unfinished, live_f, notes="; live worktree unfinished"),
            _held("q", held_origin, live_q, notes="; upstream not carried (origin)"),
            _imported(second, "g", live, "; upstream not carried (second)"),
            "unpushed d",
            "unpushed h",
            "unpushed n",
            "stashes 1",
            "Import: complete, 24 items",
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
     ("stowed-checkout", "stowed-peer"), ("outside-any-checkout", "no-repo")],
)
def test_refusal_writes_nothing_and_prints_no_import_line(tmp_path, refusal, token):
    clones = _make_clones(tmp_path)
    live, peer = clones.live, clones.peer
    cwd, argument = live, peer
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
    else:
        cwd = tmp_path / "outside"
        cwd.mkdir()
    live_before = capture_source_state(live)

    result = _run(cwd, [str(argument)], clones.env)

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

    result = _run_import(fixture, {**fixture.run_env, "PATH": f"{shim_dir}{os.pathsep}{fixture.run_env['PATH']}"})

    _assert_report(result, _import_record_lines(fixture), 1)
    _assert_die_token(result, "peer-read-failed")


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
