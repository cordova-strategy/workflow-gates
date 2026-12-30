"""Tests for how update-claude-config-plugins.sh pulls the folder that in-place installs load from."""
from __future__ import annotations

import shlex
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import _run_git, commit_all, head_sha, init_git_repo, isolated_git_config_env

from ._update_claude_config_plugins_helpers import (
    NO_OUTDATED_COPIES_MESSAGE,
    NO_TTY_SKIP_MESSAGE,
    OUTDATED_LIST_HEADER,
    UPDATE_LOG_NAME,
    _make_installed_plugin,
    _make_marketplace_dir,
    _read_update_log,
    _run_with_installs,
)


@pytest.fixture(autouse=True)
def isolated_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keeps the host's git config out of both the fixture repos and the script under test."""
    for name, value in isolated_git_config_env(tmp_path / "home").items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("LC_ALL", "C")  # some tests assert git's English messages


def _publish(repo: Path, relative_path: str, content: str = "x\n") -> None:
    """Write one file in `repo` and commit it."""
    target = repo / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    commit_all(repo)


def _clone_with_upstream(tmp_path: Path, versions: dict[str, str]) -> tuple[Path, Path]:
    """Return (upstream, clone): a repo publishing a marketplace of `versions`, and a clone tracking it."""
    upstream = init_git_repo(tmp_path / "upstream", branch="main")
    _make_marketplace_dir(upstream, [{"name": name, "version": version} for name, version in versions.items()])
    _publish(upstream, "claude/.claude/hooks/existing-hook.sh")
    _publish(upstream, "claude/.local/bin/existing-wrapper")
    clone = tmp_path / "folder"
    _run_git(tmp_path, "clone", "-q", str(upstream), str(clone))
    init_git_repo(clone)
    return upstream, clone


def _in_place_install(folder: Path, name: str = "alpha") -> dict:
    return _make_installed_plugin(name, "1.0.0", scope="user", read_from_folder=folder)


def test_behind_folder_is_pulled_and_every_open_session_is_told_to_reload(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    old_short = _run_git(folder, "rev-parse", "--short", "HEAD").strip()
    _publish(upstream, "notes.txt")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 0
    assert head_sha(folder) == head_sha(upstream)
    new_short = _run_git(folder, "rev-parse", "--short", "HEAD").strip()
    assert f"Pulling {folder}..." in result.stderr
    assert f"Pulled {folder} from {old_short} to {new_short} on branch main" in result.stdout
    assert "Restart Claude Code or run /reload-plugins in each open session" in result.stdout
    assert 'README.md "Updating after git pull" in that folder' in result.stdout
    assert "./install.sh" not in result.stdout


def test_current_folder_is_reported_without_reload_advice(tmp_path: Path) -> None:
    _, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    short = _run_git(folder, "rev-parse", "--short", "HEAD").strip()

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 0
    assert f"{folder} is already current at {short} on branch main." in result.stdout
    assert "/reload-plugins" not in result.stdout


def test_copied_install_is_compared_with_the_pulled_version(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0", "beta": "1.0.0"})
    _make_marketplace_dir(upstream, [{"name": "alpha", "version": "1.0.0"}, {"name": "beta", "version": "2.0.0"}])
    commit_all(upstream)
    copied = _make_installed_plugin("beta", "1.0.0", scope="user")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder), copied], "--yes")

    assert result.returncode == 0
    assert [c["plugin"] for c in _read_update_log(tmp_path / UPDATE_LOG_NAME)] == ["beta@claude-config"]


def test_diverged_folder_is_not_rebased_and_copied_installs_are_still_updated(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0", "beta": "1.0.0"})
    _run_git(folder, "config", "pull.rebase", "true")
    _publish(upstream, "upstream-only.txt")
    _publish(folder, "local-only.txt")
    local_head = head_sha(folder)
    copied = _make_installed_plugin("beta", "0.9.0", scope="user")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder), copied], "--yes")

    assert result.returncode == 1
    assert head_sha(folder) == local_head
    assert "fatal: Not possible to fast-forward" in result.stderr
    assert f"git pull --ff-only failed in {folder}" in result.stderr
    assert [c["plugin"] for c in _read_update_log(tmp_path / UPDATE_LOG_NAME)] == ["beta@claude-config"]


def test_blocking_local_change_is_neither_stashed_nor_overwritten(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _publish(upstream, "claude/.local/bin/existing-wrapper", "upstream\n")
    _run_git(folder, "config", "merge.autostash", "true")
    old_head = head_sha(folder)
    (folder / "claude/.local/bin/existing-wrapper").write_text("local edit\n")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 1
    assert "would be overwritten by merge" in result.stderr
    assert head_sha(folder) == old_head
    assert (folder / "claude/.local/bin/existing-wrapper").read_text() == "local edit\n"
    assert _run_git(folder, "stash", "list") == ""


def test_unrelated_local_change_does_not_block_the_pull_under_pull_rebase(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _run_git(folder, "config", "pull.rebase", "true")
    _publish(upstream, "notes.txt")
    (folder / "claude/.local/bin/existing-wrapper").write_text("local edit\n")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 0
    assert head_sha(folder) == head_sha(upstream)
    assert (folder / "claude/.local/bin/existing-wrapper").read_text() == "local edit\n"


@pytest.mark.parametrize(
    ("installed_beta_version", "args", "stdin_data", "plugins_in_manifest", "exit_only_output"),
    [
        pytest.param("1.0.0", (), None, True, NO_OUTDATED_COPIES_MESSAGE, id="nothing-outdated"),
        pytest.param("0.9.0", (), b"\n", True, NO_TTY_SKIP_MESSAGE, id="no-tty-skip"),
        pytest.param(
            "0.9.0", (), None, False, "No plugins found in the claude-config marketplace manifest.",
            id="empty-manifest",
        ),
    ],
)
def test_failed_pull_exits_nonzero_from_every_early_exit(
    tmp_path: Path,
    installed_beta_version: str,
    args: tuple[str, ...],
    stdin_data: bytes | None,
    plugins_in_manifest: bool,
    exit_only_output: str,
) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0", "beta": "1.0.0"})
    _publish(upstream, "upstream-only.txt")
    if plugins_in_manifest:
        _publish(folder, "local-only.txt")
    else:
        _make_marketplace_dir(folder, [])
        commit_all(folder)
    copied = _make_installed_plugin("beta", installed_beta_version, scope="user")

    result = _run_with_installs(
        tmp_path, folder, [_in_place_install(folder), copied], *args, stdin_data=stdin_data
    )

    assert result.returncode == 1
    assert f"git pull --ff-only failed in {folder}" in result.stderr
    assert exit_only_output in result.stdout + result.stderr
    assert _read_update_log(tmp_path / UPDATE_LOG_NAME) == []


def test_dry_run_leaves_the_folder_and_its_remote_refs_alone(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _publish(upstream, "notes.txt")
    old_head = head_sha(folder)

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)], "--dry-run")

    assert result.returncode == 0
    assert f"would run git pull --ff-only in {folder}" in result.stdout
    assert "compared against the folder as it is now" in result.stdout
    assert f"Pulling {folder}" not in result.stderr
    assert head_sha(folder) == old_head
    assert _run_git(folder, "rev-parse", "origin/main").strip() == old_head


def _check_out_feature_branch_with_new_commits(upstream: Path, folder: Path) -> None:
    _run_git(upstream, "checkout", "-q", "-b", "feature")
    _run_git(folder, "fetch", "-q")
    _run_git(folder, "checkout", "-q", "feature")
    _publish(upstream, "notes.txt")


def _detach_head_with_new_commits(upstream: Path, folder: Path) -> None:
    _run_git(folder, "checkout", "-q", "--detach")
    _publish(upstream, "notes.txt")


def _unset_origin_head_with_new_commits(upstream: Path, folder: Path) -> None:
    _run_git(folder, "remote", "set-head", "origin", "--delete")
    _publish(upstream, "notes.txt")


def _point_origin_head_at_a_missing_ref_with_new_commits(upstream: Path, folder: Path) -> None:
    _run_git(folder, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/removed")
    _publish(upstream, "notes.txt")


def _rename_default_branch_with_new_commits_and_prune(upstream: Path, folder: Path) -> None:
    """Leaves origin/HEAD and the branch's upstream both unresolved, so the two compare equal."""
    _run_git(upstream, "branch", "-m", "main", "trunk")
    _publish(upstream, "notes.txt")
    # git 2.50.1's `fetch --prune` otherwise repoints a dangling origin/HEAD at the new default branch.
    _run_git(folder, "config", "remote.origin.followRemoteHEAD", "never")
    _run_git(folder, "fetch", "-q", "--prune")


@pytest.mark.parametrize(
    ("arrange_refusal", "expected_error"),
    [
        pytest.param(
            _check_out_feature_branch_with_new_commits,
            "upstream is refs/remotes/origin/feature; the remote's default branch "
            "(origin/HEAD) is refs/remotes/origin/main.",
            id="branch-tracks-a-non-default-branch",
        ),
        pytest.param(_unset_origin_head_with_new_commits, "git remote set-head origin --auto", id="origin-head-unset"),
        pytest.param(
            _point_origin_head_at_a_missing_ref_with_new_commits,
            "git remote set-head origin --auto",
            id="origin-head-dangling",
        ),
        pytest.param(
            _rename_default_branch_with_new_commits_and_prune,
            "upstream is missing; the remote's default branch (origin/HEAD) is missing. Check out a branch that "
            "tracks the remote's default branch, or pull by hand.\n"
            "To set origin/HEAD, run git remote set-head origin --auto in that folder.",
            id="default-branch-renamed-and-pruned",
        ),
        pytest.param(_detach_head_with_new_commits, "upstream is missing", id="detached-head"),
    ],
)
def test_folder_not_tracking_the_default_branch_is_not_pulled_and_copied_installs_are_still_updated(
    tmp_path: Path, arrange_refusal: Callable[[Path, Path], None], expected_error: str
) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0", "beta": "1.0.0"})
    arrange_refusal(upstream, folder)
    old_head = head_sha(folder)
    copied = _make_installed_plugin("beta", "0.9.0", scope="user")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder), copied], "--yes")

    assert result.returncode == 1
    assert head_sha(folder) == old_head
    assert f"Not pulled: {folder}" in result.stderr
    assert expected_error in result.stderr
    assert [c["plugin"] for c in _read_update_log(tmp_path / UPDATE_LOG_NAME)] == ["beta@claude-config"]


def test_dry_run_over_a_refused_folder_reports_the_refusal(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0", "beta": "1.0.0"})
    _check_out_feature_branch_with_new_commits(upstream, folder)
    copied = _make_installed_plugin("beta", "0.9.0", scope="user")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder), copied], "--dry-run")

    assert result.returncode == 1
    assert OUTDATED_LIST_HEADER in result.stdout
    assert f"Not pulled: {folder}" in result.stderr
    assert "would run git pull" not in result.stdout


def test_folder_without_in_place_installs_is_not_pulled(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _publish(upstream, "notes.txt")
    old_head = head_sha(folder)

    result = _run_with_installs(tmp_path, folder, [_make_installed_plugin("alpha", "1.0.0", scope="user")])

    assert result.returncode == 0
    assert head_sha(folder) == old_head
    assert "git pull" not in result.stdout


@pytest.mark.parametrize("folder_name", ["plain-folder", "outer/nested-folder"])
def test_folder_that_is_not_a_checkout_top_level_is_left_to_the_user(tmp_path: Path, folder_name: str) -> None:
    """The nested case sits inside a clone that is behind, so a pull would move the outer repository."""
    upstream, outer = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    outer = outer.rename(tmp_path / "outer")
    _publish(upstream, "notes.txt")
    outer_head = head_sha(outer)
    folder = _make_marketplace_dir(tmp_path / folder_name, [{"name": "alpha", "version": "1.0.0"}])

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 0
    assert (
        f"Not pulled: {folder} could not be confirmed as the top level of a git checkout with a commit; "
        "any git error is above."
    ) in result.stdout
    assert "Update it yourself" in result.stdout
    assert "/reload-plugins in each open session" in result.stdout
    assert head_sha(outer) == outer_head


def test_git_error_from_the_checkout_check_is_shown(tmp_path: Path) -> None:
    folder = _make_marketplace_dir(tmp_path / "folder", [{"name": "alpha", "version": "1.0.0"}])

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert "fatal: not a git repository" in result.stderr


def test_pull_with_no_tty_turns_off_git_credential_prompts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _publish(upstream, "notes.txt")
    seen_by_pull = tmp_path / "pull-env"
    post_merge = folder / ".git/hooks/post-merge"
    post_merge.parent.mkdir(exist_ok=True)
    post_merge.write_text(
        "#!/usr/bin/env bash\n"
        'printf "%s|%s|%s" "${GIT_TERMINAL_PROMPT-unset}" "${GIT_ASKPASS-unset}" "${SSH_ASKPASS-unset}"'
        f" > {shlex.quote(str(seen_by_pull))}\n"
    )
    post_merge.chmod(0o755)
    monkeypatch.delenv("GIT_TERMINAL_PROMPT", raising=False)
    monkeypatch.setenv("GIT_ASKPASS", "host-askpass")
    monkeypatch.setenv("SSH_ASKPASS", "host-askpass")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)], stdin_data=b"")

    assert result.returncode == 0
    assert seen_by_pull.read_text() == "0||"


def test_checkout_without_a_commit_is_left_to_the_user(tmp_path: Path) -> None:
    folder = init_git_repo(tmp_path / "folder")
    _make_marketplace_dir(folder, [{"name": "alpha", "version": "1.0.0"}])

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 0
    assert f"Not pulled: {folder} " in result.stdout


def test_inherited_git_dir_does_not_retarget_the_pull(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _publish(upstream, "notes.txt")
    unrelated = init_git_repo(tmp_path / "unrelated", branch="main")
    _publish(unrelated, "unrelated.txt")
    monkeypatch.setenv("GIT_DIR", str(unrelated / ".git"))

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    monkeypatch.delenv("GIT_DIR")
    assert result.returncode == 0
    assert head_sha(folder) == head_sha(upstream)


def test_new_stowed_entries_are_named_with_the_install_notice(tmp_path: Path) -> None:
    upstream, folder = _clone_with_upstream(tmp_path, {"alpha": "1.0.0"})
    _publish(upstream, "claude/.claude/new-directory/file.md")
    _publish(upstream, "claude/.local/bin/new-wrapper")
    _publish(upstream, "claude/.claude/hooks/nested-new-hook.sh")

    result = _run_with_installs(tmp_path, folder, [_in_place_install(folder)])

    assert result.returncode == 0
    listed = [line for line in result.stdout.splitlines() if line.startswith("  ")]
    assert listed == ["  claude/.claude/new-directory", "  claude/.local/bin/new-wrapper"]
    assert f"need ./install.sh run in {folder}" in result.stdout
    assert 'README.md "Updating after git pull"' in result.stdout
