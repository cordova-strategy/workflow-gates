#!/usr/bin/env python3
"""Reads the marketplace and plugin JSON and compares versions, for update-claude-config-plugins.sh."""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from typing import TextIO


def _claude_config_installs(plugin_list: TextIO) -> Iterator[dict]:
    return (entry for entry in json.load(plugin_list) if entry.get('id', '').endswith('@claude-config'))


def print_install_location() -> None:
    marketplace = next((entry for entry in json.load(sys.stdin) if entry.get('name') == 'claude-config'), None)
    if marketplace is not None and marketplace.get('installLocation', ''):
        print(marketplace['installLocation'])


def print_installed_count() -> None:
    print(sum(1 for _ in _claude_config_installs(sys.stdin)))


def print_in_place_count() -> None:
    print(sum(1 for entry in _claude_config_installs(sys.stdin) if entry.get('readFromFolder')))


def print_installed_rows() -> None:
    for entry in _claude_config_installs(sys.stdin):
        name = entry.get('id', '').rsplit('@', 1)[0]
        version = entry.get('version', '')
        scope = entry.get('scope', '')
        project_path = entry.get('projectPath', '')
        read_from_folder = 1 if entry.get('readFromFolder') else 0
        print(f'{name}\t{version}\t{read_from_folder}\t{scope}\t{project_path}')


def print_manifest_sources(manifest_path: str) -> None:
    with open(manifest_path) as manifest_file:
        manifest = json.load(manifest_file)
    for plugin in manifest.get('plugins', []):
        name = plugin.get('name', '')
        source = plugin.get('source', '')
        # Normalize ./plugins/foo or /plugins/foo to plugins/foo
        source = re.sub(r'^\./', '', source).lstrip('/')
        if name and source:
            print(name, source)


def print_plugin_fields(plugin_json_path: str) -> None:
    with open(plugin_json_path) as plugin_file:
        plugin = json.load(plugin_file)
    version = plugin.get('version', '')
    description = plugin.get('description', '').replace('\n', ' ')
    print(version)
    print(description)


def _numeric_parts(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split('.') if part.isdigit())


def print_lower_version(installed: str, latest: str) -> None:
    print(installed if _numeric_parts(installed) <= _numeric_parts(latest) else latest)


_COMMANDS = {
    'install-location': print_install_location,
    'count-installed': print_installed_count,
    'count-in-place': print_in_place_count,
    'installed-rows': print_installed_rows,
    'manifest-sources': print_manifest_sources,
    'plugin-fields': print_plugin_fields,
    'lower-version': print_lower_version,
}

command, *command_args = sys.argv[1:]
_COMMANDS[command](*command_args)
