"""Tests for relocate-claude-config.sh's handling of the claude package's untracked top-level entries.

Both modes link the claude package in install.sh's form: no --adopt, and one --ignore for each top-level entry
git does not track. An untracked entry is left unlinked and untouched, whatever sits at its name in ~/.claude.
Like the other relocate tests, these run the real `stow` against a fake checkout and an isolated $HOME.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from ._relocate_helpers import (
    _CLAUDE_PACKAGE,
    _UNTRACKED_LISTING_WARNING_FRAGMENT,
    _checkout_with_untracked_entries,
    _claude_shim,
    _make_repo,
    _relocation_args_for_mode,
    _run_script,
    _stow,
)

_SKIP_NOTICE_FRAGMENT = "the claude stow is told to ignore"
_SKIP_NOTICE = (
    "[relocate-claude-config] the claude stow is told to ignore {path}. Its content stays at that path."
)


def _skip_notice_lines(stdout: str) -> list[str]:
    return sorted(line for line in stdout.splitlines() if _SKIP_NOTICE_FRAGMENT in line)


@pytest.mark.parametrize("mode", ["primary", "repair"])
def test_untracked_entries_are_left_unlinked_and_untouched(tmp_path: Path, mode: str) -> None:
    home, old_repo = _checkout_with_untracked_entries(tmp_path)
    bin_dir, _, _ = _claude_shim(tmp_path)
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, mode)
    # The listing names a pathspec relative to the checkout, so it must not depend on the caller's directory.
    checkout_subdirectory = (old_repo if mode == "primary" else new_repo) / "claude"

    result = _run_script(*args, home=home, bin_dir=bin_dir, cwd=checkout_subdirectory)

    package = new_repo.resolve() / _CLAUDE_PACKAGE
    user_dotted_file = home / ".claude" / "a.b"
    user_projects_dir = home / ".claude" / "projects"
    assert result.returncode == 0, result.stderr
    assert _UNTRACKED_LISTING_WARNING_FRAGMENT not in result.stderr
    assert not os.path.lexists(home / ".claude" / "plans")
    assert (package / "plans" / "plan.md").read_text() == "plan content\n"
    assert (package / "a.b").read_text() == "package dotted file\n"
    assert user_dotted_file.read_text() == "my dotted file\n"
    assert not user_dotted_file.is_symlink()
    assert user_projects_dir.is_dir() and not user_projects_dir.is_symlink()
    assert (user_projects_dir / "mine.json").read_text() == "my project state\n"
    assert (package / "projects" / "session.json").read_text() == "package project state\n"
    assert not os.path.lexists(user_projects_dir / "session.json")
    assert (home / ".local" / "bin" / "projects").resolve() == new_repo.resolve() / "claude" / ".local" / "bin" / "projects"
    assert (home / ".claude" / "axb").resolve() == (package / "axb").resolve()
    assert (home / ".claude" / "hooks").resolve() == (package / "hooks").resolve()
    assert _skip_notice_lines(result.stdout) == sorted(
        _SKIP_NOTICE.format(path=package / name) for name in ("a.b", "plans", "projects")
    )


def test_untracked_entry_list_failure_warns_and_still_links_the_tracked_entries(tmp_path: Path) -> None:
    """A checkout with no .git of its own fails the listing, so the run warns and the stow still links `hooks`."""
    home = tmp_path / "home"
    checkout = _make_repo(tmp_path, "checkout")
    _stow(checkout, home)
    # `--repair` leaves a live link alone, so only the run's own stow can bring `hooks` back.
    (home / ".claude" / "hooks").unlink()
    bin_dir, _, _ = _claude_shim(tmp_path)

    result = _run_script("--repair", "--allow-outside-home", str(checkout), home=home, bin_dir=bin_dir)

    assert result.returncode == 0, result.stderr
    assert _UNTRACKED_LISTING_WARNING_FRAGMENT in result.stderr
    assert (home / ".claude" / "hooks").resolve() == (checkout.resolve() / _CLAUDE_PACKAGE / "hooks")
