"""Tests for update-claude-config-plugins.sh."""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from helpers import init_git_repo

from ._update_claude_config_plugins_helpers import (
    NO_OUTDATED_COPIES_MESSAGE,
    NO_TTY_SKIP_MESSAGE,
    OUTDATED_LIST_HEADER,
    _make_claude_shim,
    _make_installed_plugin,
    _make_marketplace_dir,
    _read_update_log,
    _run_script,
)

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDryRun:
    def test_reports_outdated_plugin(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "my-plugin", "version": "2.0.0", "description": "A test plugin"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir,
            marketplace,
            [_make_installed_plugin("my-plugin", "1.0.0", project_path=str(repo))],
            update_log,
        )

        result = _run_script("--dry-run", "--yes", bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        assert "my-plugin" in result.stdout
        assert "1.0.0" in result.stdout
        assert "2.0.0" in result.stdout
        assert _read_update_log(update_log) == []

    def test_shows_description(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "p", "version": "1.1.0", "description": "Does useful things"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("p", "1.0.0", project_path=str(repo))],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=repo)

        assert "Does useful things" in result.stdout

    def test_locally_ahead_dev_copy_not_flagged(self, tmp_path: Path) -> None:
        """An installed version newer than the marketplace must not appear as outdated."""
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "dev-plugin", "version": "1.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("dev-plugin", "2.0.0-dev", project_path=str(repo))],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        assert "dev-plugin" not in result.stdout

    def test_all_current_exits_zero(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "stable", "version": "1.5.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("stable", "1.5.0", project_path=str(repo))],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        assert "up to date" in result.stdout


class TestAssumeYes:
    def test_updates_all_outdated_plugins(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "alpha", "version": "2.0.0"},
                {"name": "beta", "version": "3.1.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("alpha", "1.0.0", project_path=str(repo)),
                _make_installed_plugin("beta", "3.0.0", project_path=str(repo)),
            ],
            update_log,
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        calls = _read_update_log(update_log)
        assert len(calls) == 2
        assert any(c["plugin"] == "alpha@claude-config" for c in calls)
        assert any(c["plugin"] == "beta@claude-config" for c in calls)
        assert "loading straight from" not in result.stdout
        assert "git pull" not in result.stdout

    def test_passes_correct_scope_to_update(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "shared", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        home = tmp_path / "home"
        home.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("shared", "1.0.0", scope="user")],
            update_log,
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=home)

        assert result.returncode == 0
        calls = _read_update_log(update_log)
        assert len(calls) == 1
        assert calls[0]["scope"] == "user"

    def test_prints_restart_reminder(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "p", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("p", "1.0.0", project_path=str(repo))],
            update_log,
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=repo)

        assert "Restart Claude Code" in result.stdout


class TestNonTTY:
    def test_skips_updates_without_yes(self, tmp_path: Path) -> None:
        """Non-TTY stdin without --yes must not run any updates."""
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "p", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("p", "1.0.0", project_path=str(repo))],
            update_log,
        )

        # Passing stdin_data forces a non-TTY stdin in subprocess
        result = _run_script(bin_dir=bin_dir, cwd=repo, stdin_data=b"")

        assert result.returncode == 0
        assert _read_update_log(update_log) == []
        assert NO_TTY_SKIP_MESSAGE in result.stdout


class TestProjectScopeFiltering:
    def test_other_repos_project_plugins_excluded(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", project_path=str(other_repo))],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        assert "tool" not in result.stdout
        assert "--all-projects" in result.stdout
        assert "up to date" not in result.stdout
        assert NO_OUTDATED_COPIES_MESSAGE in result.stdout

    def test_skipped_note_prints_alongside_an_outdated_install(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("tool", "1.0.0", project_path=str(this_repo)),
                _make_installed_plugin("tool", "1.0.0", project_path=str(other_repo)),
            ],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        assert "were not checked" in result.stdout

    def test_project_entry_for_current_project_updated_from_its_project_path_when_run_from_a_subdirectory(
        self, tmp_path: Path
    ) -> None:
        """The update runs with cwd equal to the entry's projectPath, not the caller's cwd, which is only
        a subdirectory of it here."""
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = init_git_repo((tmp_path / "this-repo").resolve())
        subdirectory = this_repo / "nested" / "deeper"
        subdirectory.mkdir(parents=True)
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", scope="project", project_path=str(this_repo))],
            update_log,
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=subdirectory)

        assert result.returncode == 0
        calls = _read_update_log(update_log)
        assert len(calls) == 1
        assert calls[0]["plugin"] == "tool@claude-config"
        assert calls[0]["scope"] == "project"
        assert calls[0]["cwd"] == str(this_repo)

    def test_user_scope_plugins_always_included(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "global-tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        cwd = tmp_path / "any-dir"
        cwd.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("global-tool", "1.0.0", scope="user")],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=cwd)

        assert result.returncode == 0
        assert "global-tool" in result.stdout


class TestMarketplaceNotConfigured:
    def test_exits_nonzero_with_message(self, tmp_path: Path) -> None:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()

        # Shim returns empty marketplace list (no claude-config entry)
        shim = textwrap.dedent("""\
            #!/usr/bin/env python3
            import json, sys
            args = sys.argv[1:]
            if args[:3] == ["plugin", "marketplace", "list"] and "--json" in args:
                print("[]")
                sys.exit(0)
            sys.exit(1)
        """)
        shim_path = bin_dir / "claude"
        shim_path.write_text(shim)
        shim_path.chmod(0o755)

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=tmp_path)

        assert result.returncode == 1
        assert "claude-config" in result.stderr.lower() or "not configured" in result.stderr.lower()


class TestAllProjects:
    def test_other_repos_project_plugins_included(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", project_path=str(other_repo))],
            update_log,
        )

        result = _run_script("--all-projects", "--dry-run", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        assert "tool" in result.stdout
        assert str(other_repo) in result.stdout
        assert "were not checked" not in result.stdout

    def test_update_runs_with_cwd_set_to_project_path(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", project_path=str(other_repo))],
            update_log,
        )

        result = _run_script("--all-projects", "--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        calls = _read_update_log(update_log)
        assert len(calls) == 1
        assert calls[0]["plugin"] == "tool@claude-config"
        assert calls[0]["scope"] == "project"
        assert calls[0]["cwd"] == str(other_repo.resolve())

    def test_missing_project_path_skipped_with_warning(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        missing_repo = tmp_path / "deleted-repo"  # never created on disk

        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", project_path=str(missing_repo))],
            update_log,
        )

        result = _run_script("--all-projects", "--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 1
        assert _read_update_log(update_log) == []
        assert str(missing_repo) in result.stderr

    def test_one_failure_does_not_block_other_project_updates(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "flaky", "version": "2.0.0"},
                {"name": "stable", "version": "2.0.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        repo_a = tmp_path / "repo-a"
        repo_a.mkdir()
        repo_b = tmp_path / "repo-b"
        repo_b.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("flaky", "1.0.0", project_path=str(repo_a)),
                _make_installed_plugin("stable", "1.0.0", project_path=str(repo_b)),
            ],
            update_log,
            fail_for_plugin_ids=frozenset({"flaky@claude-config"}),
        )

        result = _run_script("--all-projects", "--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 1
        calls = {c["plugin"]: c for c in _read_update_log(update_log)}
        assert set(calls) == {"flaky@claude-config", "stable@claude-config"}
        assert calls["flaky@claude-config"]["outcome"] == "failure"
        assert calls["flaky@claude-config"]["cwd"] == str(repo_a.resolve())
        assert calls["stable@claude-config"]["outcome"] == "success"
        assert calls["stable@claude-config"]["cwd"] == str(repo_b.resolve())
        assert "flaky" in result.stderr

    def test_user_scope_entries_run_without_cd_alongside_project_sweep(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "tool", "version": "2.0.0"},
                {"name": "global-tool", "version": "2.0.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("tool", "1.0.0", project_path=str(other_repo)),
                _make_installed_plugin("global-tool", "1.0.0", scope="user"),
            ],
            update_log,
        )

        result = _run_script("--all-projects", "--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        calls = {c["plugin"]: c for c in _read_update_log(update_log)}
        assert set(calls) == {"tool@claude-config", "global-tool@claude-config"}
        assert calls["tool@claude-config"]["scope"] == "project"
        assert calls["tool@claude-config"]["cwd"] == str(other_repo.resolve())
        assert calls["global-tool@claude-config"]["scope"] == "user"
        assert calls["global-tool@claude-config"]["cwd"] == str(this_repo.resolve())


class TestLocalScope:
    """Local-scope entries carry a projectPath and follow project-scope handling."""

    def test_local_entry_for_current_project_updated_from_its_project_path_when_run_from_a_subdirectory(
        self, tmp_path: Path
    ) -> None:
        """The update runs with cwd equal to the entry's projectPath, not the caller's cwd, which is only
        a subdirectory of it here."""
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = init_git_repo((tmp_path / "this-repo").resolve())
        subdirectory = this_repo / "nested" / "deeper"
        subdirectory.mkdir(parents=True)
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", scope="local", project_path=str(this_repo))],
            update_log,
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=subdirectory)

        assert result.returncode == 0
        calls = _read_update_log(update_log)
        assert len(calls) == 1
        assert calls[0]["plugin"] == "tool@claude-config"
        assert calls[0]["scope"] == "local"
        assert calls[0]["cwd"] == str(this_repo)

    def test_dry_run_lists_a_local_entry_with_its_scope_and_path(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", scope="local", project_path=str(this_repo))],
            update_log,
        )

        result = _run_script("--dry-run", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        assert f"(scope: local, path: {this_repo})" in result.stdout
        assert _read_update_log(update_log) == []

    def test_local_entry_for_other_project_not_offered_without_all_projects(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", scope="local", project_path=str(other_repo))],
            update_log,
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        assert "tool" not in result.stdout
        assert _read_update_log(update_log) == []

    def test_all_projects_updates_local_entry_from_its_own_project_path(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "tool", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        other_repo = tmp_path / "other-repo"
        other_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [_make_installed_plugin("tool", "1.0.0", scope="local", project_path=str(other_repo))],
            update_log,
        )

        result = _run_script("--all-projects", "--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 0
        calls = _read_update_log(update_log)
        assert len(calls) == 1
        assert calls[0]["scope"] == "local"
        assert calls[0]["cwd"] == str(other_repo.resolve())

    def test_all_projects_local_failure_does_not_block_later_updates(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "flaky", "version": "2.0.0"},
                {"name": "stable", "version": "2.0.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        repo_a = tmp_path / "repo-a"
        repo_a.mkdir()
        repo_b = tmp_path / "repo-b"
        repo_b.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("flaky", "1.0.0", scope="local", project_path=str(repo_a)),
                _make_installed_plugin("stable", "1.0.0", scope="local", project_path=str(repo_b)),
            ],
            update_log,
            fail_for_plugin_ids=frozenset({"flaky@claude-config"}),
        )

        result = _run_script("--all-projects", "--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 1
        calls = {c["plugin"]: c for c in _read_update_log(update_log)}
        assert calls["flaky@claude-config"]["outcome"] == "failure"
        assert calls["stable@claude-config"]["outcome"] == "success"
        assert calls["stable@claude-config"]["cwd"] == str(repo_b.resolve())

    def test_failed_local_update_without_all_projects_is_counted_and_later_updates_still_run(
        self, tmp_path: Path
    ) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "flaky", "version": "2.0.0"},
                {"name": "stable", "version": "2.0.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("flaky", "1.0.0", scope="local", project_path=str(this_repo)),
                _make_installed_plugin("stable", "1.0.0", scope="local", project_path=str(this_repo)),
            ],
            update_log,
            fail_for_plugin_ids=frozenset({"flaky@claude-config"}),
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 1
        calls = {c["plugin"]: c for c in _read_update_log(update_log)}
        assert calls["flaky@claude-config"]["outcome"] == "failure"
        assert calls["stable@claude-config"]["outcome"] == "success"
        assert "update failed for flaky" in result.stderr
        assert "Restart Claude Code" in result.stdout


class TestUserScopeFailure:
    def test_failed_user_update_is_counted_and_later_updates_still_run(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "flaky", "version": "2.0.0"},
                {"name": "stable", "version": "2.0.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        this_repo = tmp_path / "this-repo"
        this_repo.mkdir()
        _make_claude_shim(
            bin_dir, marketplace,
            [
                _make_installed_plugin("flaky", "1.0.0", scope="user"),
                _make_installed_plugin("stable", "1.0.0", scope="user"),
            ],
            update_log,
            fail_for_plugin_ids=frozenset({"flaky@claude-config"}),
        )

        result = _run_script("--yes", bin_dir=bin_dir, cwd=this_repo)

        assert result.returncode == 1
        calls = {c["plugin"]: c for c in _read_update_log(update_log)}
        assert calls["flaky@claude-config"]["outcome"] == "failure"
        assert calls["stable@claude-config"]["outcome"] == "success"
        assert "update failed for flaky" in result.stderr


class TestBadArguments:
    def test_unknown_flag_exits_2(self, tmp_path: Path) -> None:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()

        result = _run_script("--unknown-flag", bin_dir=bin_dir, cwd=tmp_path)

        assert result.returncode == 2


class TestReadFromFolder:
    @pytest.mark.parametrize("scope", ["user", "project", "local"])
    def test_in_place_install_is_not_updated(self, tmp_path: Path, scope: str) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "alpha", "version": "2.0.0"}],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        entry = _make_installed_plugin(
            "alpha", "1.0.0", scope=scope,
            project_path="" if scope == "user" else str(repo), read_from_folder=marketplace
        )
        _make_claude_shim(bin_dir, marketplace, [entry], update_log)

        result = _run_script("--yes", bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        assert "1 @claude-config install(s) recorded as loading straight from" in result.stdout
        assert OUTDATED_LIST_HEADER not in result.stdout
        assert "up to date" not in result.stdout
        assert not update_log.exists()

    def test_note_prints_outside_the_installs_project(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "alpha", "version": "2.0.0"}],
        )
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        entry = _make_installed_plugin("alpha", "1.0.0", project_path=str(tmp_path / "repo"), read_from_folder=marketplace)
        _make_claude_shim(bin_dir, marketplace, [entry], tmp_path / "updates.log")

        result = _run_script(bin_dir=bin_dir, cwd=elsewhere)

        assert result.returncode == 0
        assert "need no plugin update" in result.stdout
        assert NO_OUTDATED_COPIES_MESSAGE in result.stdout
        assert "were not checked" not in result.stdout

    def test_copied_install_is_still_updated_beside_an_in_place_one(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [
                {"name": "alpha", "version": "2.0.0"},
                {"name": "beta", "version": "2.0.0"},
                {"name": "gamma", "version": "2.0.0"},
            ],
        )
        update_log = tmp_path / "updates.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        in_place = _make_installed_plugin("alpha", "1.0.0", project_path=str(repo), read_from_folder=marketplace)
        copied = _make_installed_plugin("beta", "1.0.0", project_path=str(repo))
        second_in_place = _make_installed_plugin("gamma", "2.0.0", project_path=str(repo), read_from_folder=marketplace)
        _make_claude_shim(bin_dir, marketplace, [in_place, copied, second_in_place], update_log)

        result = _run_script("--yes", bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        assert [c["plugin"] for c in _read_update_log(update_log)] == ["beta@claude-config"]
        assert f"2 @claude-config install(s) recorded as loading straight from {marketplace}," in result.stdout

    def test_current_copied_install_beside_an_in_place_one_reports_none_outdated(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "alpha", "version": "2.0.0"}, {"name": "beta", "version": "2.0.0"}],
        )
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        in_place = _make_installed_plugin("alpha", "1.0.0", project_path=str(repo), read_from_folder=marketplace)
        copied = _make_installed_plugin("beta", "2.0.0", project_path=str(repo))
        _make_claude_shim(bin_dir, marketplace, [in_place, copied], tmp_path / "updates.log")

        result = _run_script(bin_dir=bin_dir, cwd=repo)

        assert result.returncode == 0
        assert NO_OUTDATED_COPIES_MESSAGE in result.stdout

    def test_other_marketplaces_in_place_install_is_not_counted(self, tmp_path: Path) -> None:
        marketplace = _make_marketplace_dir(
            tmp_path / "marketplace",
            [{"name": "alpha", "version": "2.0.0"}],
        )
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        entry = _make_installed_plugin(
            "alpha", "1.0.0", scope="user", read_from_folder=Path("/fake/other-marketplace")
        )
        entry["id"] = "alpha@other-marketplace"
        _make_claude_shim(bin_dir, marketplace, [entry], tmp_path / "updates.log")

        result = _run_script(bin_dir=bin_dir, cwd=tmp_path)

        assert result.returncode == 0
        assert "No @claude-config plugins are installed in this project." in result.stdout
        assert "loading straight from" not in result.stdout


def test_module_in_the_working_directory_is_not_imported(tmp_path: Path) -> None:
    marketplace = _make_marketplace_dir(tmp_path / "marketplace", [{"name": "alpha", "version": "1.0.0"}])
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "json.py").write_text("open('imported-from-cwd', 'w').close()\n")
    _make_claude_shim(
        bin_dir, marketplace, [_make_installed_plugin("alpha", "1.0.0", scope="user")], tmp_path / "updates.log"
    )

    result = _run_script(bin_dir=bin_dir, cwd=repo)

    assert not (repo / "imported-from-cwd").exists()
    assert result.returncode == 0
    assert "up to date" in result.stdout
