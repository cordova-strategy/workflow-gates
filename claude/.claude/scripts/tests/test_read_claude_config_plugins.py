from __future__ import annotations

from pathlib import Path

import pytest
from helpers import SCRIPTS_DIR

from ._row_script_helpers import run_script_on_json_rows
from ._update_claude_config_plugins_helpers import (
    _make_installed_plugin,
    _make_marketplace_dir,
    _make_marketplace_list_entry,
)

_SCRIPT = SCRIPTS_DIR / "read-claude-config-plugins.py"


def _run(*command: str, rows: list[dict] | None = None) -> str:
    return run_script_on_json_rows(_SCRIPT, rows or [], *command)


def test_install_location_is_the_claude_config_marketplaces():
    marketplaces = [
        _make_marketplace_list_entry(Path("/fake/other"), name="other-marketplace"),
        _make_marketplace_list_entry(Path("/fake/claude-config")),
    ]

    assert _run("install-location", rows=marketplaces) == "/fake/claude-config\n"


@pytest.mark.parametrize(
    ("command", "count"),
    [("count-installed", "2\n"), ("count-in-place", "1\n")],
)
def test_counts_cover_only_claude_config_installs(command, count):
    elsewhere = _make_installed_plugin("gamma", "1.0.0", read_from_folder=Path("/fake/folder"))
    elsewhere["id"] = "gamma@other-marketplace"
    installs = [
        _make_installed_plugin("alpha", "1.0.0", read_from_folder=Path("/fake/folder")),
        _make_installed_plugin("beta", "1.0.0"),
        elsewhere,
    ]

    assert _run(command, rows=installs) == count


def test_installed_rows_are_tab_separated_with_the_project_path_last():
    installs = [
        _make_installed_plugin("alpha", "1.0.0", scope="project", project_path="/fake/repo"),
        _make_installed_plugin("beta", "2.0.0", scope="user", read_from_folder=Path("/fake/folder")),
    ]

    assert _run("installed-rows", rows=installs) == (
        "alpha\t1.0.0\t0\tproject\t/fake/repo\n"
        "beta\t2.0.0\t1\tuser\t\n"
    )


def test_manifest_sources_drop_the_leading_dot_slash(tmp_path: Path):
    manifest = tmp_path / "marketplace.json"
    manifest.write_text('{"plugins": [{"name": "alpha", "source": "./plugins/alpha"}]}')

    assert _run("manifest-sources", str(manifest)) == "alpha plugins/alpha\n"


def test_plugin_fields_are_the_version_then_the_description_on_one_line(tmp_path: Path):
    marketplace = _make_marketplace_dir(
        tmp_path, [{"name": "alpha", "version": "1.2.0", "description": "First line\nsecond line"}]
    )
    plugin_json = marketplace / "plugins" / "alpha" / ".claude-plugin" / "plugin.json"

    assert _run("plugin-fields", str(plugin_json)) == "1.2.0\nFirst line second line\n"


@pytest.mark.parametrize(
    ("installed", "latest"),
    [("1.9.0", "1.10.0"), ("1.10.0", "1.9.0")],
    ids=["installed-behind", "installed-ahead"],
)
def test_lower_version_compares_the_parts_as_numbers(installed, latest):
    assert _run("lower-version", installed, latest) == "1.9.0\n"
