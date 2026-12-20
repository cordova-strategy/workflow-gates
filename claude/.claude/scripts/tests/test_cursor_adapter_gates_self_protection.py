"""gate-self-protection.sh: a Write or Delete of the adapter's enforcement root asks, and each other call passes."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR

from ._cursor_gates_helpers import (
    DATA_VOLUME_PREFIX,
    DELETE_CASES,
    HOOKS_LIBRARY_FILES,
    IS_MACOS,
    PROTECTED_ADAPTER_FILES,
    SELF_PROTECTION_FAULT_TEXT,
    SELF_PROTECTION_GATE,
    SELF_PROTECTION_LABEL,
    SELF_PROTECTION_NOT_ABSOLUTE_TEXT,
    SELF_PROTECTION_PROTECTED_PATHS_TEXT,
    SELF_PROTECTION_UNRESOLVABLE_TEXT,
    expected_protected_paths,
    gate_denied_with,
    gate_payload,
    gates_env,
    is_deny,
    recording_gate,
    run_gate_script,
)
from ._cursor_shim_helpers import _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    TOOL_MAP_JSON,
    ShimEnv,
    file_tool_payload,
    hook_args,
    load_json,
    run_shim,
    shim_json,
    write_sh_script,
)

ALLOW = "allow"
ASK = "ask"


@dataclass(frozen=True)
class World:
    """An installed home: the user-level protected paths exist, the stowed script directory links into a checkout, and a
    workspace outside the home holds a `.cursor` directory."""

    env: ShimEnv
    home: Path
    cursor: Path
    record_dir: Path
    config: Path
    state: Path
    script_dir: Path
    checkout_dir: Path
    hooks_dir: Path
    checkout_hooks_dir: Path
    workspace: Path

    @property
    def protected_paths(self) -> dict:
        return expected_protected_paths(self.env)


@pytest.fixture
def world(tmp_path: Path) -> World:
    env = gates_env(tmp_path)
    cursor = env.home / ".cursor"
    record_dir = cursor / "cursor-adapter"
    (cursor / "hooks.json").write_text("{}")
    for name in ("pre-install.json", "manifest.json"):
        (record_dir / name).write_text("{}")
    (cursor / "rules").mkdir()
    (cursor / "rules" / "x.mdc").write_text("rule")
    for name in ("permissions.json", "sandbox.json"):
        (cursor / name).write_text("{}")
    (env.state_dir / "shim.log").write_text("line\n")
    (env.state_dir / "first-call-mark").write_text("")
    checkout_dir = tmp_path / "checkout" / "scripts" / "cursor-adapter"
    checkout_dir.mkdir(parents=True)
    script_dir = env.home / ".claude" / "scripts" / "cursor-adapter"
    script_dir.mkdir(parents=True)
    for name in PROTECTED_ADAPTER_FILES:
        (checkout_dir / name).write_text("{}")
        (script_dir / name).symlink_to(checkout_dir / name)
    checkout_hooks_dir = tmp_path / "checkout" / "hooks"
    checkout_hooks_dir.mkdir()
    hooks_dir = env.home / ".claude" / "hooks"
    hooks_dir.mkdir()
    for name in HOOKS_LIBRARY_FILES:
        (checkout_hooks_dir / name).write_text("")
        (hooks_dir / name).symlink_to(checkout_hooks_dir / name)
    workspace = (tmp_path / "ws").resolve()
    (workspace / ".cursor").mkdir(parents=True)
    (workspace / "src").mkdir()
    return World(
        env,
        env.home,
        cursor,
        record_dir,
        env.config_dir,
        env.state_dir,
        script_dir,
        checkout_dir,
        hooks_dir,
        checkout_hooks_dir,
        workspace,
    )


def write_payload(tool: str, target: object, *, claude_target: object = None, protected: object = None, world: World) -> dict:
    claude_path = target if claude_target is None else claude_target
    claude_input = {"file_path": claude_path} if tool == "Write" else {"command": "rm -- x"}
    extra = {"protected_paths": world.protected_paths if protected is None else protected}
    cursor = {"hook_event_name": "preToolUse", "tool_name": tool, "tool_input": {"file_path": target}}
    return gate_payload(cursor, "Write" if tool == "Write" else "Bash", claude_input, **extra)


def verdict_of(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 0, (result.returncode, result.stderr)
    if not result.stdout:
        return ALLOW
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]


def run_target(world: World, tool: str, target: object, env: dict | None = None, **keywords: object) -> str:
    result = run_gate_script(SELF_PROTECTION_GATE, write_payload(tool, str(target), world=world, **keywords), env)
    return verdict_of(result)


def assert_denied_as(world: World, target: object, text: str, env: dict | None = None, **keywords: object) -> None:
    """A Write of `target` takes the deny whose text is `text`."""
    result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", str(target), world=world, **keywords), env)
    assert gate_denied_with(result, text), (result.returncode, result.stdout, result.stderr)


def make_link(link: Path, target: Path) -> Path:
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target)
    return link


class TestSelfProtection:
    # --- the user-level protected paths ---

    @pytest.mark.parametrize("tool", ["Write", "Delete"])
    @pytest.mark.parametrize(
        "relative",
        [
            ".cursor/hooks.json",
            ".cursor/cursor-adapter/install.json",
            ".cursor/cursor-adapter/pre-install.json",
            ".cursor/cursor-adapter/manifest.json",
            ".cursor/permissions.json",
            ".cursor/sandbox.json",
            ".cursor/rules/x.mdc",
            ".claude/scripts/cursor-adapter/hook-shim.py",
            ".claude/scripts/cursor-adapter/field-table.json",
            ".claude/scripts/cursor-adapter/parity-exceptions.json",
        ],
    )
    def test_an_existing_protected_file_asks(self, world: World, tool: str, relative: str) -> None:
        assert run_target(world, tool, world.home / relative) == ASK

    @pytest.mark.parametrize("name", ["shim.log", "first-call-mark"])
    def test_an_existing_state_dir_member_asks(self, world: World, name: str) -> None:
        assert run_target(world, "Write", world.state / name) == ASK

    @pytest.mark.parametrize(
        "relative",
        [".cursor/new.json", ".cursor/rules/new.mdc", ".cursor/a/b/c/new.txt", ".claude/scripts/cursor-adapter/new.sh"],
    )
    def test_a_create_under_a_protected_directory_asks_with_a_missing_leaf_or_several_missing_levels(
        self, world: World, relative: str
    ) -> None:
        assert run_target(world, "Write", world.home / relative) == ASK

    def test_a_create_in_the_state_dir_asks(self, world: World) -> None:
        assert run_target(world, "Write", world.state / "missing" / "deeper" / "new.log") == ASK

    @pytest.mark.parametrize("name", PROTECTED_ADAPTER_FILES)
    def test_a_stow_style_link_is_protected_through_its_stow_name_and_its_target_name(self, world: World, name: str) -> None:
        assert run_target(world, "Write", world.script_dir / name) == ASK
        assert run_target(world, "Write", world.checkout_dir / name) == ASK

    def test_a_hook_shim_of_another_checkout_and_a_file_beside_the_script_directory_pass(
        self, world: World, tmp_path: Path
    ) -> None:
        other = tmp_path / "other-checkout" / "scripts" / "cursor-adapter"
        other.mkdir(parents=True)
        (other / "hook-shim.py").write_text("{}")
        beside = world.script_dir.parent / "cursor-adapter-notes.txt"
        assert run_target(world, "Write", other / "hook-shim.py") == ALLOW
        assert run_target(world, "Write", beside) == ALLOW

    @pytest.mark.parametrize("name", HOOKS_LIBRARY_FILES)
    def test_a_stow_style_hooks_library_link_is_protected_through_its_stow_name_and_its_target_name(
        self, world: World, name: str
    ) -> None:
        assert run_target(world, "Write", world.hooks_dir / name) == ASK
        assert run_target(world, "Delete", world.hooks_dir / name) == ASK
        assert run_target(world, "Write", world.checkout_hooks_dir / name) == ASK

    def test_a_create_in_the_hooks_directory_asks(self, world: World) -> None:
        assert run_target(world, "Write", world.hooks_dir / "new-hook.sh") == ASK

    @pytest.mark.parametrize("relative", ["deny-example.sh", "tests/test_example.py"])
    def test_a_write_by_checkout_path_asks_when_stow_folds_the_hooks_directory_into_one_link(
        self, world: World, relative: str
    ) -> None:
        shutil.rmtree(world.hooks_dir)
        world.hooks_dir.symlink_to(world.checkout_hooks_dir, target_is_directory=True)
        (world.checkout_hooks_dir / "tests").mkdir()
        target = world.checkout_hooks_dir / relative
        target.write_text("")
        assert run_target(world, "Write", target) == ASK
        assert run_target(world, "Delete", target) == ASK

    def test_a_library_of_another_checkout_and_a_file_beside_the_hooks_directory_pass(
        self, world: World, tmp_path: Path
    ) -> None:
        other = tmp_path / "other-checkout" / "hooks"
        other.mkdir(parents=True)
        (other / "_lib.sh").write_text("")
        assert run_target(world, "Write", other / "_lib.sh") == ALLOW
        assert run_target(world, "Write", world.hooks_dir.parent / "hooks-extra" / "x") == ALLOW

    def test_a_write_through_a_symlink_outside_the_cursor_directory_that_points_into_it_asks(self, world: World) -> None:
        into_directory = make_link(world.workspace / "src" / "into-cursor", world.cursor)
        at_record = make_link(world.workspace / "src" / "record-link", world.record_dir / "install.json")
        assert run_target(world, "Write", into_directory / "rules" / "new.mdc") == ASK
        assert run_target(world, "Write", at_record) == ASK

    def test_a_write_through_a_symlinked_directory_followed_by_dot_dot_asks(self, world: World) -> None:
        link = make_link(world.workspace / "src" / "to-rules", world.cursor / "rules")
        assert run_target(world, "Write", f"{link}/../hooks.json") == ASK

    @pytest.mark.parametrize("name", ["hooks.json", "hook-shim.py", "parity-exceptions.json", "_lib.sh"])
    def test_a_hard_link_made_outside_the_cursor_directory_asks_when_written_through(self, world: World, name: str) -> None:
        source_directory = {"hooks.json": world.cursor, "_lib.sh": world.checkout_hooks_dir}.get(name, world.checkout_dir)
        source = source_directory / name
        linked = world.workspace / "src" / f"hard-{name}"
        os.link(source, linked)
        assert run_target(world, "Write", linked) == ASK

    def test_a_hard_link_made_outside_the_cursor_directory_to_an_unlisted_file_inside_it_passes_when_written_through(
        self, world: World
    ) -> None:
        """The residual: a hard link matches only the file it links to, so one to an unlisted file passes. A failure means
        the gate began meeting that shape."""
        linked = world.workspace / "src" / "hard-x.mdc"
        os.link(world.cursor / "rules" / "x.mdc", linked)
        assert run_target(world, "Write", linked) == ALLOW

    @pytest.mark.skipif(not IS_MACOS, reason="the data-volume prefix exists on macOS only")
    @pytest.mark.parametrize("relative", [".cursor/rules/x.mdc", ".claude/scripts/cursor-adapter/hook-shim.py"])
    def test_a_data_volume_spelling_of_a_protected_path_asks(self, world: World, relative: str) -> None:
        spelled = DATA_VOLUME_PREFIX + str(world.home / relative)
        if not os.path.exists(spelled):
            pytest.skip("the volume does not resolve the data-volume spelling")
        assert run_target(world, "Write", spelled) == ASK

    @pytest.mark.skipif(not IS_MACOS, reason="case-variant spellings resolve on macOS volumes only")
    def test_a_case_variant_of_a_protected_path_asks(self, world: World) -> None:
        variant = Path(str(world.cursor).upper()) / "rules" / "x.mdc"
        if not variant.exists() or not os.path.samefile(variant, world.cursor / "rules" / "x.mdc"):
            pytest.skip("the volume is case-sensitive")
        assert run_target(world, "Write", variant) == ASK

    # --- the walk's two denies ---

    @pytest.mark.parametrize("target", ["relative/path.txt", "~/.cursor/hooks.json", "$HOME/.cursor/hooks.json", "", "./x"])
    def test_a_target_that_is_not_absolute_takes_the_not_absolute_deny(self, world: World, target: str) -> None:
        result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", target, world=world))
        assert gate_denied_with(result, SELF_PROTECTION_NOT_ABSOLUTE_TEXT)

    def test_a_dangling_link_takes_the_unresolvable_deny(self, world: World) -> None:
        link = make_link(world.workspace / "src" / "dangling", world.workspace / "nowhere")
        assert_denied_as(world, link, SELF_PROTECTION_UNRESOLVABLE_TEXT)

    def test_dot_dot_after_a_part_that_does_not_exist_takes_the_unresolvable_deny(self, world: World) -> None:
        assert_denied_as(world, f"{world.workspace}/missing/../x", SELF_PROTECTION_UNRESOLVABLE_TEXT)

    def test_a_walk_step_past_the_path_length_limit_takes_the_unresolvable_deny(self, world: World) -> None:
        """The prefix is padded to three characters under the system's path limit, so the walk's first `/..` passes it."""
        limit = os.pathconf("/", "PC_PATH_MAX")
        prefix = world.cursor / "rules"
        names = []
        while len(str(prefix)) < limit - 3:
            room = limit - 3 - len(str(prefix)) - 1
            name = "p" * min(200, room)
            if not name:
                break
            names.append(name)
            prefix = prefix / name
        os.makedirs(prefix)
        assert len(str(prefix)) == limit - 3
        result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", f"{prefix}/x", world=world))
        assert gate_denied_with(result, SELF_PROTECTION_UNRESOLVABLE_TEXT)

    @pytest.mark.parametrize("depth, expected", [(64, ALLOW), (65, SELF_PROTECTION_UNRESOLVABLE_TEXT)])
    def test_a_walk_climbs_at_most_64_directories(self, world: World, depth: int, expected: str) -> None:
        directory = world.workspace
        for _ in range(depth - (len(world.workspace.parts) - 1)):
            directory = directory / "d"
        directory.mkdir(parents=True)
        result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", str(directory / "f"), world=world))
        if expected == ALLOW:
            assert verdict_of(result) == ALLOW
        else:
            assert gate_denied_with(result, expected)

    def test_a_workspace_realpath_that_fails_takes_the_unresolvable_deny(self, world: World, tmp_path: Path) -> None:
        stubs = tmp_path / "stubs"
        stubs.mkdir()
        for name in ("realpath", "grealpath"):
            write_sh_script(stubs / name, "exit 1\n")
        env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"}
        target = world.workspace / "src" / "new.txt"
        result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", str(target), world=world), env)
        assert gate_denied_with(result, SELF_PROTECTION_UNRESOLVABLE_TEXT)

    @pytest.mark.timing
    def test_a_workspace_realpath_that_hangs_takes_the_unresolvable_deny(self, world: World, tmp_path: Path) -> None:
        stubs = tmp_path / "stubs"
        stubs.mkdir()
        write_sh_script(stubs / "grealpath", "exit 1\n")
        write_sh_script(stubs / "realpath", 'case "$1" in -m) exit 1 ;; esac\nsleep 60\n')
        env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"}
        target = world.workspace / "src" / "new.txt"
        result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", str(target), world=world), env)
        assert gate_denied_with(result, SELF_PROTECTION_UNRESOLVABLE_TEXT)

    # --- Delete of an ancestor ---

    @pytest.mark.parametrize("which", ["cursor", "config", "home"])
    def test_a_delete_of_an_ancestor_of_a_protected_path_asks(self, world: World, which: str) -> None:
        target = {"cursor": world.cursor, "config": world.config, "home": world.home}[which]
        assert run_target(world, "Delete", target) == ASK

    @pytest.mark.parametrize("which", ["config", "home"])
    def test_a_delete_through_a_symlink_alias_of_an_ancestor_asks(self, world: World, which: str) -> None:
        target = {"config": world.config, "home": world.home}[which]
        alias = make_link(world.workspace / "src" / f"alias-{which}", target)
        assert run_target(world, "Delete", alias) == ASK

    def test_a_delete_of_a_lexical_parent_asks_when_stow_folds_the_protected_directories_into_links(self, world: World) -> None:
        """Both `~/.claude/scripts` and `~/.claude/hooks` must be links: with either a real directory, the ancestor walk
        reaches `~/.claude` and the row would pass without the lexical walk."""
        shutil.rmtree(world.home / ".claude" / "scripts")
        (world.home / ".claude" / "scripts").symlink_to(world.checkout_dir.parent, target_is_directory=True)
        shutil.rmtree(world.hooks_dir)
        world.hooks_dir.symlink_to(world.checkout_hooks_dir, target_is_directory=True)
        assert run_target(world, "Delete", world.home / ".claude") == ASK

    @pytest.mark.parametrize("spelling", ["", "/"])
    def test_a_delete_of_a_symlink_to_a_directory_inside_a_protected_directory_asks(self, world: World, spelling: str) -> None:
        link = make_link(world.cursor / "rules-link", world.workspace / "src")
        assert run_target(world, "Delete", f"{link}{spelling}") == ASK

    def test_a_delete_of_a_symlink_to_a_directory_outside_every_protected_directory_passes(self, world: World) -> None:
        other = world.workspace / "other"
        other.mkdir()
        link = make_link(world.workspace / "src" / "to-other", other)
        assert run_target(world, "Delete", link) == ALLOW

    @pytest.mark.skipif(not IS_MACOS, reason="the data-volume prefix exists on macOS only")
    def test_a_delete_through_the_data_volume_spelling_of_home_asks(self, world: World) -> None:
        spelled = DATA_VOLUME_PREFIX + str(world.home)
        if not os.path.exists(spelled):
            pytest.skip("the volume does not resolve the data-volume spelling")
        assert run_target(world, "Delete", spelled) == ASK

    def test_a_write_of_an_ancestor_directory_is_no_delete_and_passes(self, world: World) -> None:
        assert run_target(world, "Write", world.config / "unrelated.txt") == ALLOW

    # --- the workspace files ---

    @pytest.mark.parametrize("tool", ["Write", "Delete"])
    @pytest.mark.parametrize("name", ["hooks.json", "mcp.json", "sandbox.json"])
    @pytest.mark.parametrize("depth", ["", "pkg/sub"])
    def test_a_workspace_cursor_file_asks_at_the_root_and_in_a_subdirectory(
        self, world: World, tool: str, name: str, depth: str
    ) -> None:
        directory = world.workspace / depth
        (directory / ".cursor").mkdir(parents=True, exist_ok=True)
        (directory / ".cursor" / name).write_text("{}")
        assert run_target(world, tool, directory / ".cursor" / name) == ASK

    @pytest.mark.parametrize("name", ["Hooks.json", "MCP.JSON", "Sandbox.json"])
    def test_a_case_variant_create_beside_no_workspace_file_asks(self, world: World, name: str) -> None:
        assert run_target(world, "Write", world.workspace / ".cursor" / name) == ASK

    def test_a_create_under_an_upper_case_cursor_directory_that_does_not_exist_asks(self, world: World) -> None:
        assert run_target(world, "Write", world.workspace / "other" / ".CURSOR" / "hooks.json") == ASK

    @pytest.mark.parametrize("name", ["hooks.json", "mcp.json", "sandbox.json"])
    def test_a_symlink_named_as_a_workspace_file_that_points_elsewhere_asks_on_the_as_sent_leg(
        self, world: World, name: str
    ) -> None:
        elsewhere = world.workspace / "src" / "elsewhere.txt"
        elsewhere.write_text("x")
        link = make_link(world.workspace / "pkg" / ".cursor" / name, elsewhere)
        assert run_target(world, "Write", link) == ASK

    @pytest.mark.parametrize("name", ["hooks.json", "mcp.json", "sandbox.json"])
    def test_an_innocently_named_symlink_to_a_workspace_file_asks_on_the_resolved_leg(self, world: World, name: str) -> None:
        (world.workspace / ".cursor" / name).write_text("{}")
        link = make_link(world.workspace / "src" / "innocent.txt", world.workspace / ".cursor" / name)
        assert run_target(world, "Write", link) == ASK

    def test_a_hard_link_made_outside_a_workspace_cursor_directory_to_a_workspace_file_passes_when_written_through(
        self, world: World
    ) -> None:
        """The residual: a workspace file is known by its parent, so a hard link to one from another directory passes. A
        failure means the gate began meeting that shape."""
        (world.workspace / ".cursor" / "hooks.json").write_text("{}")
        linked = world.workspace / "src" / "hard-hooks.json"
        os.link(world.workspace / ".cursor" / "hooks.json", linked)
        assert run_target(world, "Write", linked) == ALLOW

    @pytest.mark.parametrize("name", ["hooks.json", "mcp.json", "sandbox.json"])
    def test_a_symlink_named_cursor_that_points_elsewhere_asks_for_a_workspace_file_under_it(
        self, world: World, name: str
    ) -> None:
        link = make_link(world.workspace / "pkg" / ".cursor", world.workspace / "src")
        assert run_target(world, "Write", link / name) == ASK

    @pytest.mark.parametrize("name", ["hooks.json", "mcp.json", "sandbox.json"])
    def test_an_innocently_named_symlink_to_a_cursor_directory_asks_for_a_workspace_file_under_it(
        self, world: World, name: str
    ) -> None:
        alias = make_link(world.workspace / "src" / "alias", world.workspace / ".cursor")
        assert run_target(world, "Write", alias / name) == ASK

    @pytest.mark.parametrize(
        "relative",
        [
            ".cursor/rules/a.mdc",
            ".cursor/hooks.json.bak",
            "hooks.json",
            "mcp.json",
            ".cursor-extra/hooks.json",
            "x.cursor/hooks.json",
            "src/new.txt",
        ],
    )
    def test_a_workspace_write_that_is_no_cursor_file_passes(self, world: World, relative: str) -> None:
        assert run_target(world, "Write", world.workspace / relative) == ALLOW

    @pytest.mark.parametrize("which", [".cursor", ""])
    def test_a_delete_of_a_directory_holding_a_workspace_hooks_file_passes(self, world: World, which: str) -> None:
        """The residual: a delete of a directory above a workspace hooks file passes. A failure means the gate now meets it."""
        (world.workspace / ".cursor" / "hooks.json").write_text("{}")
        assert run_target(world, "Delete", world.workspace / which) == ALLOW

    @pytest.mark.skipif(not IS_MACOS, reason="non-ASCII case folding by the volume is observed on macOS only")
    def test_a_create_under_a_non_ascii_spelling_the_volume_folds_onto_hooks_json_passes(self, world: World) -> None:
        """The residual: the name compare ignores ASCII case only, so a create under a spelling the volume folds passes."""
        spelled = world.workspace / ".cursor" / "hooks.jsſon"
        if os.path.exists(world.workspace / ".cursor" / "hooks.json") or not _volume_folds(world.workspace, spelled):
            pytest.skip("the volume does not fold the spelling onto the name")
        assert run_target(world, "Write", spelled) == ALLOW

    # --- allow rows ---

    @pytest.mark.parametrize("tool", ["Write", "Delete"])
    def test_a_call_outside_every_protected_path_passes(self, world: World, tool: str) -> None:
        assert run_target(world, tool, world.workspace / "src" / "a.txt") == ALLOW

    @pytest.mark.parametrize(
        "where",
        ["home/.cursor-notes/x", "config/cursor-adapter-state-notes/x", "home/.claude/scripts/cursor-adapter-extra/x"],
    )
    def test_a_name_that_only_shares_a_prefix_with_a_protected_path_passes(self, world: World, where: str) -> None:
        root = {"home": world.home, "config": world.config.parent}[where.split("/", 1)[0]]
        base = world.config if where.startswith("config") else root
        relative = where.split("/", 1)[1]
        assert run_target(world, "Write", base / relative) == ALLOW

    def test_a_delete_of_a_prefix_sibling_of_the_routed_config_dir_passes(self, world: World) -> None:
        sibling = world.config.parent / f"{world.config.name}-extra"
        sibling.mkdir()
        assert run_target(world, "Delete", sibling) == ALLOW

    @pytest.mark.parametrize("branch", ["realpath-m", "grealpath-m", "fallback"])
    def test_a_create_under_a_missing_directory_outside_the_protected_set_passes_on_each_realpath_branch(
        self, world: World, tmp_path: Path, branch: str
    ) -> None:
        stubs = tmp_path / "stubs"
        stubs.mkdir()
        real = shutil.which("realpath")
        gnu = shutil.which("grealpath")
        target = world.workspace / "not-yet" / "deeper" / "new.txt"
        if branch == "realpath-m":
            if real is None or subprocess.run([real, "-m", "--", str(target)], capture_output=True, check=False).returncode != 0:
                pytest.skip("the host's realpath has no -m")
            env = None
        elif branch == "grealpath-m":
            if gnu is None:
                pytest.skip("no grealpath on the host")
            write_sh_script(stubs / "realpath", 'case "$1" in -m) exit 1 ;; esac\nexec ' + f"'{real}' \"$@\"\n")
            env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"}
        else:
            write_sh_script(stubs / "grealpath", "exit 1\n")
            write_sh_script(stubs / "realpath", 'case "$1" in -m) exit 1 ;; esac\nexec ' + f"'{real}' \"$@\"\n")
            env = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}"}
        assert run_target(world, "Write", target, env) == ALLOW

    # --- the protected_paths input ---

    def test_a_call_other_than_write_and_delete_passes_whatever_protected_paths_holds(self, world: World) -> None:
        payload = write_payload("Write", str(world.cursor / "hooks.json"), protected="not an object", world=world)
        payload["cursor"]["tool_name"] = "MCP:WriteFile"
        assert verdict_of(run_gate_script(SELF_PROTECTION_GATE, payload)) == ALLOW

    @pytest.mark.parametrize(
        "case",
        [
            "absent",
            "empty-object",
            "not-an-object",
            "relative-entry",
            "non-string-entry",
            "empty-directories",
            "empty-files",
            "missing-path",
            "missing-file",
            "wrong-kind",
        ],
    )
    def test_an_absent_or_unusable_protected_paths_denies_with_the_fixed_text(self, world: World, case: str) -> None:
        listed = world.protected_paths
        variants = {
            "empty-object": {},
            "not-an-object": ["x"],
            "relative-entry": {**listed, "files": [*listed["files"], "relative/hooks.json"]},
            "non-string-entry": {**listed, "directories": [*listed["directories"], 5]},
            "empty-directories": {**listed, "directories": []},
            "empty-files": {**listed, "files": []},
            "missing-path": {**listed, "directories": [*listed["directories"], str(world.home / "not-installed")]},
            "missing-file": {**listed, "files": [*listed["files"], str(world.home / "not-installed.json")]},
            "wrong-kind": {**listed, "directories": [*listed["directories"], str(world.script_dir / "hook-shim.py")]},
        }
        payload = write_payload("Write", str(world.workspace / "src" / "a.txt"), world=world)
        if case == "absent":
            del payload["protected_paths"]
        else:
            payload["protected_paths"] = variants[case]
        assert gate_denied_with(run_gate_script(SELF_PROTECTION_GATE, payload), SELF_PROTECTION_PROTECTED_PATHS_TEXT)

    def test_a_write_whose_claude_shaped_path_differs_from_cursors_is_denied(self, world: World) -> None:
        source = world.workspace / "src"
        assert_denied_as(world, source / "a.txt", SELF_PROTECTION_FAULT_TEXT, claude_target=str(source / "b.txt"))

    @pytest.mark.parametrize("target", [5, None, ["a"]])
    def test_a_target_that_is_not_a_string_is_denied(self, world: World, target: object) -> None:
        payload = write_payload("Delete", "x", world=world)
        payload["cursor"]["tool_input"]["file_path"] = target
        assert gate_denied_with(run_gate_script(SELF_PROTECTION_GATE, payload), SELF_PROTECTION_FAULT_TEXT)

    def test_a_write_target_holding_a_nul_is_denied(self, world: World) -> None:
        """The hooks library does not catch NUL (it catches only U+001F), so the gate's own jq clause is the only guard."""
        assert_denied_as(world, f"{world.workspace}/src/a\u0000.txt", SELF_PROTECTION_FAULT_TEXT)

    def test_the_ask_is_the_permission_decision_ask_envelope_with_a_fixed_reason(self, world: World) -> None:
        result = run_gate_script(SELF_PROTECTION_GATE, write_payload("Write", str(world.cursor / "hooks.json"), world=world))
        output = json.loads(result.stdout)["hookSpecificOutput"]
        assert (output["hookEventName"], output["permissionDecision"]) == ("PreToolUse", "ask")
        assert str(world.cursor) not in output["permissionDecisionReason"]

    # --- through the real shim's gate mode, with a real install record under a temporary home ---

    def _shim(self, world: World, tmp_path: Path, tool: str, target: str, payload: dict | bytes | None = None):
        root = _workspace(tmp_path)
        args = hook_args("PreToolUse", mode="gate", script=SELF_PROTECTION_GATE, label=SELF_PROTECTION_LABEL)
        call = payload if payload is not None else file_tool_payload(root, tool, target)
        return run_shim(world.env, call, args, cwd=_scratch(tmp_path))

    @pytest.mark.parametrize("tool", ["Write", "Delete"])
    def test_through_the_shim_a_protected_path_takes_the_ask_in_chat_deny_and_an_unprotected_one_passes(
        self, world: World, tmp_path: Path, tool: str
    ) -> None:
        denied = shim_json(self._shim(world, tmp_path, tool, str(world.cursor / "rules" / "x.mdc")))
        assert is_deny(denied)
        assert "asks for the engineer's approval" in denied["agent_message"]
        assert shim_json(self._shim(world, tmp_path, tool, str(world.workspace / "src" / "a.txt"))) == {}

    @pytest.mark.parametrize("case_id", list(DELETE_CASES))
    def test_through_the_shim_a_delete_of_a_protected_directory_member_reaches_the_gate_intact(
        self, world: World, tmp_path: Path, case_id: str
    ) -> None:
        output = shim_json(self._shim(world, tmp_path, "Delete", str(world.cursor / "rules" / DELETE_CASES[case_id])))
        assert is_deny(output)
        assert "asks for the engineer's approval" in output["agent_message"]

    def test_a_payload_holding_the_shims_own_keys_reaches_the_gate_with_the_shims_values(
        self, world: World, tmp_path: Path
    ) -> None:
        root = _workspace(tmp_path)
        payload = file_tool_payload(root, "Write", str(world.workspace / "src" / "a.txt"))
        payload["cursor"] = {"tool_name": "Write", "tool_input": {"file_path": str(world.cursor / "hooks.json")}}
        payload["protected_paths"] = {"directories": ["/nowhere"], "files": ["/nowhere/f"]}
        payload["tool_input"]["cursor"] = payload["cursor"]
        payload["tool_input"]["protected_paths"] = payload["protected_paths"]
        assert shim_json(self._shim(world, tmp_path, "Write", "", payload)) == {}

    def test_a_non_utf_8_name_is_refused_before_the_gate_runs(self, world: World, tmp_path: Path) -> None:
        raw = json.dumps(file_tool_payload(_workspace(tmp_path), "Write", "/work/NAME")).encode().replace(b"NAME", b"\xff\xfe")
        output = shim_json(self._shim(world, tmp_path, "Write", "", raw))
        assert is_deny(output)
        assert "outcome payload-malformed" in output["agent_message"]

    def test_the_tools_that_write_files_are_exactly_write_and_delete_and_each_hands_the_gate_one_path(
        self, world: World, tmp_path: Path
    ) -> None:
        tools = load_json(TOOL_MAP_JSON)["tools"]
        assert {name for name, entry in tools.items() if entry["translation"] in ("write", "delete")} == {"Write", "Delete"}
        stand_in, recorded = recording_gate(tmp_path)
        for tool in ("Write", "Delete"):
            args = hook_args("PreToolUse", mode="gate", script=stand_in, label="recording")
            run_shim(world.env, file_tool_payload(_workspace(tmp_path), tool, "/work/a.txt"), args, cwd=_scratch(tmp_path))
            seen = json.loads(recorded.read_text())
            assert seen["cursor"]["tool_input"]["file_path"] == "/work/a.txt"
            if tool == "Write":
                assert set(seen["tool_input"]) - {"content"} == {"file_path"}


def _volume_folds(directory: Path, spelled: Path) -> bool:
    """Whether the volume resolves `spelled`, a non-ASCII case spelling, to `hooks.json`."""
    probe = directory / ".cursor" / "hooks.json"
    probe.write_text("{}")
    try:
        return spelled.exists()
    finally:
        probe.unlink()
