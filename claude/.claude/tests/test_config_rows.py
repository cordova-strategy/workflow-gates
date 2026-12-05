from __future__ import annotations

from pathlib import Path

import config_rows
import pytest
from config_rows import append_config_rows


def test_a_second_call_for_another_key_keeps_the_first_row(tmp_path):
    config_dir = tmp_path / "profile"
    append_config_rows(config_dir, "handoff_nudge = false\n")
    state_file = append_config_rows(config_dir, "error_mode_nudge = true\n")
    assert state_file.read_text() == "handoff_nudge = false\nerror_mode_nudge = true\n"


def test_a_relative_config_dir_is_refused_before_anything_is_written(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="config_dir is relative"):
        append_config_rows(Path("profile"), "handoff_nudge = false\n")
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize(
    "path_parts",
    [("home", ".claude"), ("account", "profile"), ("account-link", "profile")],
    ids=["home_claude", "under_the_link_target", "through_the_link"],
)
def test_a_config_dir_in_a_real_config_directory_is_refused_before_anything_is_written(
    tmp_path, monkeypatch, path_parts
):
    (tmp_path / "account").mkdir()
    (tmp_path / "account-link").symlink_to(tmp_path / "account")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "account-link"))
    monkeypatch.setattr(config_rows, "_REAL_CONFIG_DIRS", config_rows._real_config_dirs())
    with pytest.raises(ValueError, match="lies in the real Claude config directory"):
        append_config_rows(tmp_path.joinpath(*path_parts), "handoff_nudge = false\n")
    assert sorted(tmp_path.rglob("*")) == [tmp_path / "account", tmp_path / "account-link"]


@pytest.mark.parametrize(
    "clear_config_dir_variable",
    [
        lambda monkeypatch: monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False),
        lambda monkeypatch: monkeypatch.setenv("CLAUDE_CONFIG_DIR", ""),
    ],
    ids=["unset", "empty"],
)
def test_the_home_config_directory_is_refused_when_claude_config_dir_is_unset_or_empty(
    tmp_path, monkeypatch, clear_config_dir_variable
):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    clear_config_dir_variable(monkeypatch)
    monkeypatch.setattr(config_rows, "_REAL_CONFIG_DIRS", config_rows._real_config_dirs())
    with pytest.raises(ValueError, match="lies in the real Claude config directory"):
        append_config_rows(tmp_path / "home" / ".claude", "handoff_nudge = false\n")
    assert not any(tmp_path.iterdir())


def test_the_constant_built_at_import_holds_the_real_home_config_directory():
    assert (Path.home() / ".claude").resolve() in config_rows._REAL_CONFIG_DIRS
