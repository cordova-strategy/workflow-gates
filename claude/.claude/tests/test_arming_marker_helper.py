"""Contract tests for helpers.write_arming_marker."""

from __future__ import annotations

from pathlib import Path

import helpers  # the module binding lets the fixture patch `helpers.REPO_ROOT`, which `write_arming_marker` reads at call time
import pytest
from helpers import write_arming_marker


def _entries_under(root: Path) -> set[Path]:
    """Every file and directory under `root`, recursively, so a refused call that created a directory still shows."""
    return set(root.rglob("*"))


@pytest.fixture
def stand_in_live_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stands in for the live checkout, so a regressed guard writes under tmp_path, not the real tree."""
    live_root = tmp_path / "live"
    live_root.mkdir()
    monkeypatch.setattr(helpers, "REPO_ROOT", live_root)
    return live_root


def test_relative_marker_path_writes_an_empty_file_under_repo(tmp_path: Path) -> None:
    marker = write_arming_marker(tmp_path, ".claude/private-projects-optin")

    assert marker == tmp_path / ".claude" / "private-projects-optin"
    assert marker.is_file()
    assert marker.read_text() == ""


def test_existing_non_empty_file_at_marker_path_is_replaced_with_an_empty_file(tmp_path: Path) -> None:
    marker_path = tmp_path / ".claude" / "private-projects-optin"
    marker_path.parent.mkdir()
    marker_path.write_text("stale content")

    write_arming_marker(tmp_path, ".claude/private-projects-optin")

    assert marker_path.read_text() == ""


def test_nonexistent_non_toplevel_repo_gets_the_marker_and_its_directories(tmp_path: Path) -> None:
    repo = tmp_path / "not-yet" / "nested"

    marker = write_arming_marker(repo, ".claude/private-projects-optin")

    assert marker == repo / ".claude" / "private-projects-optin"
    assert marker.read_text() == ""


@pytest.mark.parametrize("repo_subpath", [".", ".claude", "claude"])
def test_repo_at_or_under_live_checkout_is_refused_and_nothing_is_written(
    tmp_path: Path, stand_in_live_root: Path, repo_subpath: str
) -> None:
    repo = stand_in_live_root / repo_subpath
    entries_before = _entries_under(tmp_path)

    with pytest.raises(ValueError, match="live checkout"):
        write_arming_marker(repo, "private-projects-optin")

    assert _entries_under(tmp_path) == entries_before


def test_ancestor_repo_with_path_walking_into_live_checkout_is_refused_and_nothing_is_written(
    tmp_path: Path, stand_in_live_root: Path
) -> None:
    ancestor = stand_in_live_root.parent
    entries_before = _entries_under(tmp_path)

    with pytest.raises(ValueError, match="live checkout"):
        write_arming_marker(ancestor, "live/.claude/private-projects-optin")

    assert _entries_under(tmp_path) == entries_before


def test_symlink_to_live_checkout_is_refused_as_the_repo_and_nothing_is_written(tmp_path: Path, stand_in_live_root: Path) -> None:
    repo_symlink = stand_in_live_root.parent / "repo-link"
    repo_symlink.symlink_to(stand_in_live_root, target_is_directory=True)
    entries_before = _entries_under(tmp_path)

    with pytest.raises(ValueError, match="live checkout"):
        write_arming_marker(repo_symlink, ".claude/private-projects-optin")

    assert _entries_under(tmp_path) == entries_before


def test_symlinked_claude_directory_pointing_outside_repo_is_refused_and_nothing_is_written(
    tmp_path: Path, stand_in_live_root: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_dir = tmp_path / "elsewhere"
    outside_dir.mkdir()
    (repo / ".claude").symlink_to(outside_dir, target_is_directory=True)
    entries_before = _entries_under(tmp_path)

    with pytest.raises(ValueError, match="inside the repo"):
        write_arming_marker(repo, ".claude/private-projects-optin")

    assert _entries_under(tmp_path) == entries_before


@pytest.mark.parametrize("marker_kind", ["absolute_outside_repo", "parent_traversal"])
def test_marker_path_outside_repo_is_refused_and_nothing_is_written(
    tmp_path: Path, stand_in_live_root: Path, marker_kind: str
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside_target = tmp_path / "elsewhere" / "marker"
    marker_relative_path = str(outside_target) if marker_kind == "absolute_outside_repo" else "../elsewhere/marker"
    entries_before = _entries_under(tmp_path)

    with pytest.raises(ValueError, match="inside the repo"):
        write_arming_marker(repo, marker_relative_path)

    assert _entries_under(tmp_path) == entries_before
