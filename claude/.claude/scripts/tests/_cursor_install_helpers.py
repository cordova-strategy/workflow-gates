"""The world the cursor-adapter.py install tests run in, and the helpers their files share.

Every test runs the adapter under a temporary home and PATH, in-process, with the tools a world links into its own bin
directory. Real processes start only for the probes, the self-check and the sessionStart entry, and tests that do not concern the
self-check or the shfmt check stub them."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import sys
import types
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, SETTINGS_BASE_JSON, ambient_umask, require_shfmt

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    ADAPTER_DIR,
    load_adapter,
    load_json,
    symlink_bin_dir,
    wrapper_name,
    write_sh_script,
)

RECORDED_AFTER_PYTHON = ("bash", "jq", "git", "ps", "sha256sum", "shfmt")
# The parity-exceptions entry's (kind, key) for the settings-permissions gate, spelled out here and not read from core.py.
PERMISSIONS_GATE_PARITY_KEY = ("adapter-gate", "gate-settings-permissions.sh")

TOOL_MAP_DRIFT_FINDING = "tool-map.json differs from the map the install recorded. Quit Cursor, re-run `install` and relaunch."
NOT_EXECUTABLE_FIX_SENTENCE = "Restore the file's execute mode in the checkout."
# Frontmatter the allowlist table reader refuses, each in one file named `<case>.md` beside a valid file named `a-valid.md`,
# which the reader takes first.
REFUSED_FRONTMATTER = {
    "missing-name": "tools: Read\n",
    "double-quoted-name": 'name: "quoted"\n',
    "single-quoted-tools": "name: quoted-tools\ntools: 'Read, Grep'\n",
    "flow-list-tools": "name: flow-list\ntools: [Read, Grep]\n",
    "inline-comment": "name: commented\ntools: Read, Grep # note\n",
    "repeated-key": "name: repeated\ntools: Read\ntools: Grep\n",
    "continued-value": "name: continued\ntools: Read\n  Grep\n",
    "empty-tools": "name: empty-tools\ntools:\n",
    "disallowed-tools": "name: disallowed\ndisallowedTools: Write\n",
    "disallowed-tools-beside-tools": "name: disallowed-beside\ntools: Read, Write\ndisallowedTools: Write\n",
    # A line the closed key grammar refuses, whatever key YAML would decode it to.
    "quoted-tools-key": 'name: quoted-key\n"tools": Read\n',
    "tagged-tools-key": "name: tagged-key\n!!str tools: Read\n",
    "name-outside-grammar": "name: has space\n",
    "duplicate-name": "name: valid\n",
}


def agent_file(directory: Path, file_name: str, frontmatter: str) -> Path:
    directory.mkdir(exist_ok=True)
    path = directory / file_name
    path.write_text(f"---\n{frontmatter}---\nThe agent's body.\n")
    return path


@dataclass
class Result:
    status: int
    out: str
    err: str


@dataclass
class World:
    tmp_path: Path
    home: Path
    config_dir: Path
    bin_dir: Path
    adapter: types.ModuleType

    @property
    def cursor_dir(self) -> Path:
        return self.home / ".cursor"

    @property
    def record_dir(self) -> Path:
        return self.cursor_dir / "cursor-adapter"

    @property
    def hooks_path(self) -> Path:
        return self.cursor_dir / "hooks.json"

    @property
    def state_dir(self) -> Path:
        return self.config_dir / "cursor-adapter-state"

    def run(self, *argv: str) -> Result:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = self.adapter.main(list(argv))
        return Result(status, out.getvalue(), err.getvalue())

    def install(self, *extra: str) -> Result:
        return self.run("install", "--config-dir", str(self.config_dir), "--acceptance-only", *extra)

    def snapshot(self) -> dict[str, tuple[bytes | None, int]]:
        """Every file and directory under the home and the config dir, with its bytes and mode."""
        seen: dict[str, tuple[bytes | None, int]] = {}
        for root in (self.cursor_dir, self.config_dir):
            for path in sorted([root, *root.rglob("*")]):
                if path.is_symlink():
                    seen[str(path)] = (os.readlink(path).encode(), 0)
                elif path.is_dir():
                    seen[str(path)] = (None, stat.S_IMODE(path.stat().st_mode))
                else:
                    seen[str(path)] = (path.read_bytes(), stat.S_IMODE(path.stat().st_mode))
        return seen

    def install_record(self) -> dict:
        return load_json(self.record_dir / "install.json")


def make_tool_bin(tmp_path: Path) -> Path:
    """A bin directory holding python3 (the base interpreter, so it is no virtual environment) and every other recorded tool.

    Its shfmt is the real build, so a report's shfmt check passes with no finding.
    A test that needs another shfmt replaces the link with `replace_tool` or `write_stub_shfmt`."""
    require_shfmt()
    directory = symlink_bin_dir(tmp_path, *RECORDED_AFTER_PYTHON, wrapper_name(), dirname="bin")
    (directory / "python3").symlink_to(os.path.realpath(sys.executable))
    return directory


def grant_parity(world: World, monkeypatch: pytest.MonkeyPatch, *, pending: bool) -> None:
    """Points the adapter at a parity file of the test's own, so a flip of the repository's file never changes a row."""
    document = load_json(ADAPTER_DIR / "parity-exceptions.json")
    document["entries"] = [entry for entry in document["entries"] if (entry["kind"], entry["key"]) != PERMISSIONS_GATE_PARITY_KEY]
    if pending:
        kind, key = PERMISSIONS_GATE_PARITY_KEY
        document["entries"].append({"kind": kind, "key": key, "reason": "pending-phase", "phase": "5a", "detail": "x"})
    path = world.tmp_path / "grant-parity.json"
    path.write_text(json.dumps(document))
    monkeypatch.setattr(world.adapter, "grant_exceptions_path", lambda: str(path))


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    # The installer refuses group- or world-writable targets, so files and directories must not inherit a 0002 umask.
    # The yield stays inside the with so the pin also covers hooks.json and state directories that test bodies create.
    with ambient_umask(0o022):
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        for name in ("scripts", "hooks"):
            (home / ".claude" / name).symlink_to(CLAUDE_DIR / name)
        # A base-only render is a regular file holding the base file's content.
        shutil.copyfile(SETTINGS_BASE_JSON, home / ".claude" / "settings.json")
        (home / ".cursor").mkdir()
        config_dir = tmp_path / "config"
        config_dir.mkdir(mode=0o700)
        shutil.copyfile(SETTINGS_BASE_JSON, config_dir / "settings.json")
        bin_dir = make_tool_bin(tmp_path)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("PATH", str(bin_dir))
        adapter_world = World(tmp_path, home, config_dir, bin_dir, load_adapter())
        # A row that does not test the grant keeps the grant pending, whatever the repository's own parity file lists.
        grant_parity(adapter_world, monkeypatch, pending=True)
        yield adapter_world


def stub_passing_self_check(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def passing_self_check(python_path, wrapper):
        interpreter = dict.fromkeys(world.adapter.SELF_CHECK_INTERPRETER_KEYS, 1)
        return world.adapter.SelfCheckResult({**interpreter, "executable": python_path}, [])

    monkeypatch.setattr(world.adapter, "run_self_check", passing_self_check)


@pytest.fixture
def fast_world_real_shfmt_check(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    """A world whose self-check is a stand-in that passes and whose reports still run the hooks' shfmt check, for tests about
    that check."""
    stub_passing_self_check(world, monkeypatch)
    return world


@pytest.fixture
def fast_world(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    """A world whose self-check and shfmt check are stand-ins that pass, for tests about the files `install` writes and the
    report lines that do not concern shfmt."""
    stub_passing_self_check(world, monkeypatch)
    monkeypatch.setattr(world.adapter, "shfmt_check_status", lambda bash_path, hooks_directory, **keywords: (0, ""))
    return world


def replace_tool(world: World, name: str, body: str) -> Path:
    link = world.bin_dir / name
    link.unlink()
    return write_sh_script(link, body)


def load_adapter_copy_with(world: World, file_name: str, content: str) -> None:
    """Replaces `world.adapter` with a copy of the adapter whose neighbouring file `file_name` holds `content`."""
    copy_root = world.tmp_path / "broken" / "claude" / ".claude" / "scripts"
    shutil.copytree(ADAPTER_DIR, copy_root / "cursor-adapter", ignore=shutil.ignore_patterns("__pycache__"))
    (copy_root / "cursor-adapter" / file_name).write_text(content)
    world.adapter = load_adapter(copy_root / "cursor-adapter" / "cursor-adapter.py", "cursor_adapter_broken_neighbour")


# The three reports that carry the tamper comparison. The last one reaches the agent as `additional_context`.
HOOK_ENV_SURFACE = "check --hook-env"
SURFACES = ["status", "check", HOOK_ENV_SURFACE]


def run_surface(world: World, surface: str) -> Result:
    """One report's output. For the sessionStart check it is the `additional_context` text."""
    result = world.run(*surface.split())
    if surface == HOOK_ENV_SURFACE:
        return Result(result.status, json.loads(result.out)["additional_context"], result.err)
    return result


class Crash(BaseException):
    """A kill between two writes. It is no Exception, because a killed process runs no handler for one."""


def crash_at(world: World, monkeypatch: pytest.MonkeyPatch, point: str) -> None:
    def crash(name: str) -> None:
        if name == point:
            raise Crash(name)

    monkeypatch.setattr(world.adapter, "crash_hook", crash)


def stop_crashing(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(world.adapter, "crash_hook", None)


ORIGINAL_HOOKS = b'{"version": 1, "hooks": {"stop": [{"command": "echo mine"}]}, "extra": [1, 2]}\n'


def hooks_document(world: World) -> dict:
    return json.loads(world.hooks_path.read_text())


def save_hooks(world: World, document: dict) -> None:
    world.hooks_path.write_text(json.dumps(document))


def find_entry(world: World, document: dict, label: str) -> tuple[str, int]:
    for event, items in document["hooks"].items():
        for index, item in enumerate(items):
            if world.adapter.ownership(item) == "owned" and world.adapter.label_of(item) == label:
                return event, index
    raise AssertionError(label)


def mutate_remove(document, event, index):
    del document["hooks"][event][index]


# The group delimiters and the informational tail of a rendered command, spelled out so that a change in the renderer fails
# a test.
COMMAND_GROUP_OPENER = "{ "
COMMAND_GROUP_CLOSER = "; }"
INFORMATIONAL_COMMAND_TAIL = "printf '%s' '{}'; exit 0"


def mutate_bare_guard(document, event, index):
    """The command grammar also owns a bare guard."""
    entry = document["hooks"][event][index]
    entry["command"] = entry["command"].removeprefix(COMMAND_GROUP_OPENER).removesuffix(COMMAND_GROUP_CLOSER)


def use_settings(world: World, monkeypatch: pytest.MonkeyPatch, document: dict) -> Path:
    settings = world.tmp_path / "shaped-settings.json"
    settings.write_text(json.dumps(document))
    monkeypatch.setattr(world.adapter, "settings_base_json_path", lambda: str(settings))
    return settings
