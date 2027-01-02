"""Tests for relocate-claude-config.sh's marketplace registration step.

Covers sync_marketplace_registration: re-registering the plugin marketplace at
the destination, leaving an aliased registration alone, a missing `claude` CLI,
and failing `claude plugin marketplace` subcommands. The primary flow and the
other classes live in test_relocate_claude_config.py.
Shared fixtures live in _relocate_helpers.py.
"""
from __future__ import annotations

from pathlib import Path

from ._relocate_helpers import (
    _MANIFEST_NAME,
    _MARKETPLACE_ADD_FAILED_FRAGMENT,
    _claude_shim,
    _installed_copy_path,
    _make_basic_tools_dir,
    _make_repo,
    _read_log,
    _run_script,
    _stow,
)


class TestMarketplaceRegistrationOnRelocate:
    def test_relocate_reregisters_marketplace_when_previously_registered_elsewhere(
        self, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        old_repo = _make_repo(tmp_path, "old-repo")
        _stow(old_repo, home)
        stale_path = str(tmp_path / "some-other-old-location")
        bin_dir, remove_log, add_log = _claude_shim(
            tmp_path, [{"name": "claude-config", "source": "directory", "path": stale_path}]
        )

        new_repo = home / "new-repo"
        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir)

        assert result.returncode == 0, result.stderr
        assert _read_log(remove_log) == []
        assert _read_log(add_log) == [str(new_repo)]

    def test_relocate_leaves_marketplace_alone_when_recorded_path_aliases_destination(
        self, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        old_repo = _make_repo(tmp_path, "old-repo")
        _stow(old_repo, home)
        # The destination does not exist until the move finishes, so the alias
        # points at its parent and the recorded path adds the final name.
        home_alias = tmp_path / "home-alias"
        home_alias.symlink_to(home)
        aliased_destination = str(home_alias / "new-repo")
        bin_dir, remove_log, add_log = _claude_shim(
            tmp_path, [{"name": "claude-config", "source": "directory", "path": aliased_destination}]
        )

        new_repo = home / "new-repo"
        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir)

        assert result.returncode == 0, result.stderr
        assert "already registered at the correct path" in result.stdout
        assert _read_log(add_log) == []
        assert _read_log(remove_log) == []


# ---------------------------------------------------------------------------
# claude CLI availability and failure handling (sync_marketplace_registration)
# ---------------------------------------------------------------------------


class TestClaudeCliMissing:
    def test_claude_missing_does_not_abort_relocation_and_names_manual_followup(self, tmp_path: Path) -> None:
        """sync_marketplace_registration's `command -v claude` branch must
        not abort the relocation -- the filesystem move/re-stow is the part
        that actually matters -- and must print the exact manual follow-up
        command so a user without `claude` on PATH yet knows what to run
        once it is available."""
        home = tmp_path / "home"
        old_repo = _make_repo(tmp_path, "old-repo")
        _stow(old_repo, home)

        # A PATH with no `claude`, so `command -v claude` fails.
        # Mirrors test_cleanup_merged_branches.py's TestGhMissing technique.
        new_repo = home / "new-repo"
        result = _run_script(
            str(new_repo), home=home, pgrep_body=None, base_path=str(_make_basic_tools_dir(tmp_path))
        )

        assert result.returncode == 0, result.stderr
        assert new_repo.is_dir()
        assert "'claude' CLI not found on PATH" in result.stderr
        assert f'claude plugin marketplace add "{new_repo}" --scope user' in result.stderr
        assert (home / _MANIFEST_NAME).read_text().strip() == str(new_repo)


class TestMarketplaceSubcommandFailure:
    def test_repoint_failure_is_reported_and_does_not_abort_relocation(self, tmp_path: Path) -> None:
        """A failing `claude plugin marketplace add` over a path registered
        elsewhere is reported and does not abort finish_relocation's remaining
        steps (manifest write, self-copy refresh)."""
        home = tmp_path / "home"
        old_repo = _make_repo(tmp_path, "old-repo")
        _stow(old_repo, home)
        stale_path = str(tmp_path / "some-other-old-location")
        bin_dir, remove_log, _add_log = _claude_shim(
            tmp_path,
            [{"name": "claude-config", "source": "directory", "path": stale_path}],
            fail_subcommands=frozenset({"add"}),
        )

        new_repo = home / "new-repo"
        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir)

        assert result.returncode == 0, result.stderr
        assert new_repo.is_dir()
        assert "marketplace re-registration failed adding" in result.stderr
        assert f'claude plugin marketplace add "{new_repo}" --scope user' in result.stderr
        assert _read_log(remove_log) == []
        assert (home / _MANIFEST_NAME).read_text().strip() == str(new_repo)
        installed = _installed_copy_path(home)
        assert installed.is_file() and not installed.is_symlink()

    def test_initial_registration_add_failure_is_reported_and_does_not_abort_relocation(
        self, tmp_path: Path
    ) -> None:
        """A failing `claude plugin marketplace add` with no marketplace
        registered yet is reported under the initial-registration message, not
        the re-registration one, and does not abort the relocation."""
        home = tmp_path / "home"
        old_repo = _make_repo(tmp_path, "old-repo")
        _stow(old_repo, home)
        bin_dir, _remove_log, _add_log = _claude_shim(tmp_path, fail_subcommands=frozenset({"add"}))

        new_repo = home / "new-repo"
        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir)

        assert result.returncode == 0, result.stderr
        assert new_repo.is_dir()
        assert _MARKETPLACE_ADD_FAILED_FRAGMENT in result.stderr
        assert f'claude plugin marketplace add "{new_repo}" --scope user' in result.stderr
        assert (home / _MANIFEST_NAME).read_text().strip() == str(new_repo)
