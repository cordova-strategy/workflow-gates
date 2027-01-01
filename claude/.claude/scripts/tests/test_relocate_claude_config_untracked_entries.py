"""Tests for relocate-claude-config.sh's handling of the claude package's untracked top-level entries.

Both modes link the claude package in install.sh's form: no --adopt, and one --ignore for each top-level entry
git does not track. An untracked entry is left unlinked and untouched, whatever sits at its name in ~/.claude.
Like the other relocate tests, these run the real `stow` against a fake checkout and an isolated $HOME.
"""
from __future__ import annotations

import os
import shlex
from collections.abc import Callable
from pathlib import Path

import pytest
from shadow_module import plant_shadow_module

from ._relocate_helpers import (
    _CLAUDE_PACKAGE,
    _UNTRACKED_LISTING_WARNING_FRAGMENT,
    _checkout_tracking_settings_json,
    _checkout_with_untracked_entries,
    _claude_shim,
    _make_git_checkout,
    _make_repo,
    _relocation_args_for_mode,
    _run_script,
    _stow,
    _stow_spy,
    _stow_tree_folded,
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


def test_untracked_entry_list_failure_still_ignores_the_settings_render_names(tmp_path: Path) -> None:
    """With no listing to name the strays, the seeded ignores keep a stray settings file from reaching a home that
    holds a real rendered `settings.json`, which stow without --adopt would otherwise refuse as a conflict."""
    home = tmp_path / "home"
    checkout = _make_repo(tmp_path, "checkout")
    _stow(checkout, home)
    (home / ".claude" / "hooks").unlink()
    rendered_settings = home / ".claude" / "settings.json"
    rendered_settings.write_text('{"rendered": true}\n')
    stray_names = ("settings.json", "settings.json.bak", "settings.overlay.json")
    for stray_name in stray_names:
        (checkout / _CLAUDE_PACKAGE / stray_name).write_text("stray in the checkout\n")
    bin_dir, _, _ = _claude_shim(tmp_path)

    result = _run_script("--repair", "--allow-outside-home", str(checkout), home=home, bin_dir=bin_dir)

    assert result.returncode == 0, result.stderr
    assert _UNTRACKED_LISTING_WARNING_FRAGMENT in result.stderr
    assert (home / ".claude" / "hooks").resolve() == (checkout.resolve() / _CLAUDE_PACKAGE / "hooks")
    assert rendered_settings.read_text() == '{"rendered": true}\n'
    assert not rendered_settings.is_symlink()
    for stray_name in stray_names[1:]:
        assert not os.path.lexists(home / ".claude" / stray_name), stray_name


def test_unstow_ignores_only_untracked_entries_that_are_real_files(tmp_path: Path) -> None:
    """Stow 2.3.1 aborts an unstow at a real file where the package has an entry, so that entry is ignored.
    A link or a directory is not ignored, so the unstow still removes the package links at or under it."""
    home, old_repo = _checkout_with_untracked_entries(tmp_path)
    bin_dir, _, _ = _claude_shim(tmp_path)
    package_file_link_target = old_repo / _CLAUDE_PACKAGE / "filelink"
    package_file_link_target.write_text("untracked package file\n")
    (home / ".claude" / "filelink").symlink_to(os.path.relpath(package_file_link_target, home / ".claude"))
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, "primary")
    stow_spy_dir, stow_calls = _stow_spy(tmp_path)

    result = _run_script(*args, home=home, bin_dir=bin_dir, leading_path_dirs=[stow_spy_dir])

    assert result.returncode == 0, result.stderr
    unstow_calls = [line for line in stow_calls.read_text().splitlines() if " -D " in f" {line} "]
    assert len(unstow_calls) == 1
    assert "--ignore=^\\.claude/a\\.b$" in unstow_calls[0], "a real file is ignored"
    assert "--ignore=^\\.claude/projects$" not in unstow_calls[0], "a real directory is not ignored"
    assert "--ignore=^\\.claude/plans$" not in unstow_calls[0], "a link to a directory is not ignored"
    assert "--ignore=^\\.claude/filelink$" not in unstow_calls[0], "a link to a file is not ignored"
    assert not os.path.lexists(home / ".claude" / "filelink")


def test_failed_unstow_stops_before_the_move(tmp_path: Path) -> None:
    """A failed unstow, including the stow 2.3.1 abort on a real file, must stop the run before the move."""
    home, old_repo = _checkout_with_untracked_entries(tmp_path)
    bin_dir, _, _ = _claude_shim(tmp_path)
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, "primary")
    stow_spy_dir, _ = _stow_spy(tmp_path, fail_unstow=True)

    result = _run_script(*args, home=home, bin_dir=bin_dir, leading_path_dirs=[stow_spy_dir])

    assert result.returncode == 2, result.stderr
    assert "unstowing" in result.stdout
    assert "moving" not in result.stdout
    assert old_repo.is_dir() and not new_repo.exists()


_NO_SETTINGS_WARNING_FRAGMENT = "~/.claude has no settings.json, so no deny rules or hooks are active"


@pytest.mark.parametrize(
    ("mode", "stow_layout"),
    [
        pytest.param("primary", _stow, id="primary-linked-entry-by-entry"),
        pytest.param("primary", _stow_tree_folded, id="primary-linked-as-a-whole"),
        pytest.param("repair", _stow, id="repair-after-a-hand-move"),
    ],
)
def test_the_tracked_settings_json_is_put_back_as_a_regular_file(
    tmp_path: Path, mode: str, stow_layout: Callable[[Path, Path], object]
) -> None:
    home = tmp_path / "home"
    old_repo = _checkout_tracking_settings_json(tmp_path)
    stow_layout(old_repo, home)
    bin_dir, _, _ = _claude_shim(tmp_path)
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, mode)

    result = _run_script(*args, home=home, bin_dir=bin_dir)

    settings_json = home / ".claude" / "settings.json"
    assert result.returncode == 0, result.stderr
    assert not (home / ".claude").is_symlink()
    assert settings_json.is_file() and not settings_json.is_symlink()
    assert settings_json.read_bytes() == (new_repo / _CLAUDE_PACKAGE / "settings.json").read_bytes()
    assert _NO_SETTINGS_WARNING_FRAGMENT not in result.stderr


def test_a_checkout_without_the_settings_json_warns_and_writes_none(tmp_path: Path) -> None:
    home = tmp_path / "home"
    old_repo = _make_git_checkout(tmp_path, "old-repo")
    _stow(old_repo, home)
    bin_dir, _, _ = _claude_shim(tmp_path)
    _, args = _relocation_args_for_mode(tmp_path, home, old_repo, "primary")

    result = _run_script(*args, home=home, bin_dir=bin_dir)

    assert result.returncode == 0, result.stderr
    assert _NO_SETTINGS_WARNING_FRAGMENT in result.stderr
    assert not os.path.lexists(home / ".claude" / "settings.json")


def test_a_dangling_settings_json_link_warns_and_is_not_written_through(tmp_path: Path) -> None:
    home = tmp_path / "home"
    old_repo = _checkout_tracking_settings_json(tmp_path)
    (home / ".claude").mkdir(parents=True)
    missing_file = tmp_path / "missing-settings.json"
    (home / ".claude" / "settings.json").symlink_to(missing_file)
    (home / ".local" / "bin").mkdir(parents=True)
    bin_dir, _, _ = _claude_shim(tmp_path)
    # GNU cp refuses to write through a dangling link, so this stand-in for `cp -- <source> <destination>` writes through one.
    # Any other argument shape is recorded, because the script treats a failing cp as a skipped copy, which this case expects.
    unexpected_cp_record = tmp_path / "unexpected-cp-arguments"
    cp_shim = bin_dir / "cp"
    cp_shim.write_text(
        "#!/bin/sh\n"
        'if [ "$#" -ne 3 ] || [ "$1" != -- ]; then\n'
        f'    echo "$*" >> {shlex.quote(str(unexpected_cp_record))}\n'
        "    exit 1\n"
        "fi\n"
        'cat -- "$2" > "$3"\n'
    )
    cp_shim.chmod(0o755)
    _, args = _relocation_args_for_mode(tmp_path, home, old_repo, "primary")
    (home / ".claude-config-source").write_text(f"{old_repo}\n")

    result = _run_script(*args, home=home, bin_dir=bin_dir)

    assert not unexpected_cp_record.exists(), unexpected_cp_record.read_text()
    assert result.returncode == 0, result.stderr
    assert _NO_SETTINGS_WARNING_FRAGMENT in result.stderr
    assert (home / ".claude" / "settings.json").is_symlink()
    assert not missing_file.exists()


def test_re_module_in_the_callers_directory_is_not_imported(tmp_path: Path) -> None:
    home, old_repo = _checkout_with_untracked_entries(tmp_path)
    bin_dir, _, _ = _claude_shim(tmp_path)
    new_repo, args = _relocation_args_for_mode(tmp_path, home, old_repo, "primary")
    caller_directory = tmp_path / "caller"
    caller_directory.mkdir()
    import_record = plant_shadow_module(caller_directory, "re")

    result = _run_script(*args, home=home, bin_dir=bin_dir, cwd=caller_directory)

    assert not import_record.exists()
    assert result.returncode == 0, result.stderr
    assert _skip_notice_lines(result.stdout) == sorted(
        _SKIP_NOTICE.format(path=new_repo.resolve() / _CLAUDE_PACKAGE / name) for name in ("a.b", "plans", "projects")
    )
