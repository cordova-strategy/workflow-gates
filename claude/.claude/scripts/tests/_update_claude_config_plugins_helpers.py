"""Fixtures shared by the update-claude-config-plugins.sh tests.

The claude CLI is replaced by a PATH shim that returns canned JSON for
marketplace list / plugin list and records plugin update calls. A fixture
marketplace directory provides the plugin.json files the script reads to
determine latest versions.
"""
from __future__ import annotations

import json
import os
import subprocess
import textwrap
from pathlib import Path

_SCRIPT = Path(__file__).parent.parent / "update-claude-config-plugins.sh"

NO_OUTDATED_COPIES_MESSAGE = "No outdated copied installs found among those checked."
OUTDATED_LIST_HEADER = "Outdated @claude-config plugins:"
NO_TTY_SKIP_MESSAGE = "(no TTY for prompt; rerun with --yes or from a terminal)"
UPDATE_LOG_NAME = "updates.log"


# ---------------------------------------------------------------------------
# Fixtures: fake marketplace directory
# ---------------------------------------------------------------------------

def _make_marketplace_dir(
    root: Path,
    plugins: list[dict],
) -> Path:
    """Create a fake claude-config marketplace directory at root.

    plugins is a list of dicts with keys:
      name        str   plugin name
      version     str   latest version
      description str   plugin description
      source      str   source subdir relative to root (default: "plugins/<name>")
    """
    marketplace_plugins = []
    for p in plugins:
        source = p.get("source", f"plugins/{p['name']}")
        marketplace_plugins.append({"name": p["name"], "source": f"./{source}"})

        plugin_dir = root / source / ".claude-plugin"
        plugin_dir.mkdir(parents=True, exist_ok=True)
        (plugin_dir / "plugin.json").write_text(json.dumps({
            "name": p["name"],
            "version": p["version"],
            "description": p.get("description", f"Description of {p['name']}"),
        }))

    manifest_dir = root / ".claude-plugin"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    (manifest_dir / "marketplace.json").write_text(json.dumps({
        "plugins": marketplace_plugins,
    }))
    return root


# ---------------------------------------------------------------------------
# Fixtures: fake claude CLI shim
# ---------------------------------------------------------------------------

def _make_marketplace_list_entry(location: Path, name: str = "claude-config") -> dict:
    return {"name": name, "source": "directory", "installLocation": str(location)}


def _make_claude_shim(
    bin_dir: Path,
    marketplace_location: Path,
    installed_plugins: list[dict],
    update_log: Path,
    fail_for_plugin_ids: frozenset[str] = frozenset(),
) -> None:
    """Write a fake claude executable to bin_dir.

    Handles:
      claude plugin marketplace list --json
      claude plugin marketplace update claude-config
      claude plugin list --json
      claude plugin update <plugin> --scope <scope>

    update_log records each "plugin update" invocation as a JSON line
    (plugin id, scope, cwd at call time, and outcome "success"/"failure").
    Plugin ids in fail_for_plugin_ids still get an update_log entry but the
    shim exits 1 instead of 0, simulating a failed update for that entry.
    """
    installed_json = json.dumps(installed_plugins)
    marketplace_list_json = json.dumps([_make_marketplace_list_entry(marketplace_location)])

    shim = textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import json, os, sys

        args = sys.argv[1:]
        FAIL_FOR_PLUGIN_IDS = {repr(sorted(fail_for_plugin_ids))}

        def is_subcommand(*parts):
            return args[:len(parts)] == list(parts)

        if is_subcommand("plugin", "marketplace", "list") and "--json" in args:
            print({repr(marketplace_list_json)})
            sys.exit(0)

        if is_subcommand("plugin", "marketplace", "update", "claude-config"):
            sys.exit(0)

        if is_subcommand("plugin", "list") and "--json" in args:
            print({repr(installed_json)})
            sys.exit(0)

        if is_subcommand("plugin", "update") and len(args) >= 5:
            plugin_id = args[2]
            # args: plugin update <id> --scope <scope>
            scope_idx = args.index("--scope") if "--scope" in args else -1
            scope = args[scope_idx + 1] if scope_idx >= 0 and scope_idx + 1 < len(args) else ""
            fails = plugin_id in FAIL_FOR_PLUGIN_IDS
            outcome = "failure" if fails else "success"
            with open({repr(str(update_log))}, "a") as f:
                f.write(json.dumps({{
                    "plugin": plugin_id,
                    "scope": scope,
                    "cwd": os.getcwd(),
                    "outcome": outcome,
                }}) + "\\n")
            if fails:
                print(f"ERROR: update failed for {{plugin_id}}", file=sys.stderr)
                sys.exit(1)
            sys.exit(0)

        print(f"Unhandled: {{args}}", file=sys.stderr)
        sys.exit(1)
    """)

    shim_path = bin_dir / "claude"
    shim_path.write_text(shim)
    shim_path.chmod(0o755)


def _run_script(
    *args: str,
    bin_dir: Path,
    cwd: Path,
    stdin_data: bytes | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    return subprocess.run(
        [str(_SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd),
        env=env,
        input=stdin_data.decode() if stdin_data is not None else None,
    )


def _run_with_installs(
    tmp_path: Path,
    folder: Path,
    installed: list[dict],
    *args: str,
    cwd: Path | None = None,
    stdin_data: bytes | None = None,
    fail_for_plugin_ids: frozenset[str] = frozenset(),
) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_claude_shim(bin_dir, folder, installed, tmp_path / UPDATE_LOG_NAME, fail_for_plugin_ids)
    return _run_script(*args, bin_dir=bin_dir, cwd=tmp_path if cwd is None else cwd, stdin_data=stdin_data)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read_update_log(update_log: Path) -> list[dict]:
    if not update_log.exists():
        return []
    return [json.loads(line) for line in update_log.read_text().splitlines() if line.strip()]


def _make_installed_plugin(
    name: str,
    version: str,
    scope: str = "project",
    project_path: str = "/fake/repo",
    read_from_folder: Path | None = None,
) -> dict:
    entry: dict = {
        "id": f"{name}@claude-config",
        "version": version,
        "scope": scope,
        "enabled": True,
        "installPath": f"/fake/cache/{name}/{version}",
    }
    if scope in ("project", "local"):
        entry["projectPath"] = project_path
    if read_from_folder is not None:
        entry["readFromFolder"] = str(read_from_folder / "plugins" / name)
    return entry
