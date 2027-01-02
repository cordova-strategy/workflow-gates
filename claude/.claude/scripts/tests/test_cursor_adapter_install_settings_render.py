"""cursor-adapter.py's comparison of the rendered settings.json files with settings.base.json."""

from __future__ import annotations

import json
import os
import shlex
import subprocess

import pytest
from helpers import CLAUDE_DIR, SETTINGS_BASE_JSON

from . import _cursor_install_helpers as install_helpers
from ._cursor_install_helpers import World, use_settings

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
world = install_helpers.world

# Read at import, because the `world` fixture's PATH lacks commands that render-settings.sh runs, such as mktemp.
RENDER_PATH = os.environ["PATH"]


# --- the rendered settings files' hooks and permissions against settings.base.json ---


def _hooks_of(document: dict) -> list[dict]:
    return [hook for groups in document["hooks"].values() for group in groups for hook in group["hooks"]]


def _remove_one_hook(document: dict) -> None:
    for groups in document["hooks"].values():
        for group in groups:
            if group["hooks"]:
                group["hooks"].pop()
                return


def _add_one_hook(document: dict) -> None:
    next(group for groups in document["hooks"].values() for group in groups)["hooks"].append(
        {"type": "command", "command": "~/.claude/hooks/an-extra-hook.sh"}
    )


def _drop_on_failure_of_a_blocking_hook(document: dict) -> None:
    del next(hook for hook in _hooks_of(document) if hook.get("onFailure") == "block")["onFailure"]


def _change_a_timeout(document: dict) -> None:
    hook = next(hook for hook in _hooks_of(document) if "timeout" in hook)
    hook["timeout"] += 1


def _change_an_if_condition(document: dict) -> None:
    next(hook for hook in _hooks_of(document) if "if" in hook)["if"] = "Bash(an-unrelated-command *)"


def _change_a_command_directory(document: dict) -> None:
    hook = next(hook for hook in _hooks_of(document) if hook["command"].startswith("~/.claude/hooks/"))
    hook["command"] = hook["command"].replace("~/.claude/hooks/", "~/elsewhere/hooks/", 1)


def _change_a_matcher(document: dict) -> None:
    next(group for groups in document["hooks"].values() for group in groups if "matcher" in group)["matcher"] = "NotARealTool"


def _change_a_type(document: dict) -> None:
    next(hook for hook in _hooks_of(document) if hook["type"] == "command")["type"] = "prompt"


def _make_hooks_a_list(document: dict) -> None:
    document["hooks"] = []


def _check_world_with_regular_renders(world: World, monkeypatch: pytest.MonkeyPatch, rendered: dict) -> dict:
    """Points the adapter at a copy of the real base and replaces both rendered files with ones holding `rendered`."""
    base = json.loads(SETTINGS_BASE_JSON.read_text())
    use_settings(world, monkeypatch, base)
    for path in (world.home / ".claude" / "settings.json", world.config_dir / "settings.json"):
        path.unlink()
        path.write_text(json.dumps(rendered))
    return base


class TestSettingsRenderFindings:
    @pytest.mark.parametrize(
        "mutate",
        [
            _remove_one_hook,
            _add_one_hook,
            _drop_on_failure_of_a_blocking_hook,
            _change_a_timeout,
            _change_an_if_condition,
            _change_a_command_directory,
            _change_a_matcher,
            _change_a_type,
            _make_hooks_a_list,
        ],
        ids=[
            "a-hook-removed",
            "an-extra-hook",
            "on-failure-removed-from-a-blocking-hook",
            "a-changed-timeout",
            "a-changed-if",
            "a-changed-command-directory",
            "a-changed-matcher",
            "a-changed-type",
            "hooks-is-not-an-object",
        ],
    )
    def test_a_render_whose_hooks_differ_from_the_base_is_reported_once_per_file(
        self, world: World, monkeypatch: pytest.MonkeyPatch, mutate
    ) -> None:
        stale = json.loads(SETTINGS_BASE_JSON.read_text())
        mutate(stale)
        _check_world_with_regular_renders(world, monkeypatch, stale)
        bare_path = world.home / ".claude" / "settings.json"
        routed_path = world.config_dir / "settings.json"

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)})

        assert len(findings) == 2
        assert findings[0].startswith(f"bare ~/.claude/settings.json at {bare_path} registers different hooks")
        assert findings[1].startswith(f"the routed config dir's settings.json at {routed_path} registers different hooks")

    def test_a_routed_config_dir_that_is_the_bare_claude_dir_gets_the_bare_fix_sentence_for_both_findings(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stale = {"hooks": {}}
        _check_world_with_regular_renders(world, monkeypatch, stale)
        bare_config_dir = world.home / ".claude"

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(bare_config_dir)})

        # One hooks finding and one permissions finding for each of the two files.
        assert len(findings) == 4
        for finding in findings:
            assert finding.endswith(world.adapter.RENDER_FIX_SENTENCE), finding
            assert "CLAUDE_CONFIG_DIR=" not in finding

    def test_a_current_render_with_extra_top_level_keys_in_another_order_is_not_reported(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        base = json.loads(SETTINGS_BASE_JSON.read_text())
        rendered = {"theme": "dark", "model": "sonnet", **{key: base[key] for key in reversed(list(base))}}
        rendered["hooks"] = dict(reversed(base["hooks"].items()))
        _check_world_with_regular_renders(world, monkeypatch, rendered)

        assert world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)}) == []

    @pytest.mark.parametrize(
        ("rendered_permissions", "counts"),
        [
            ({"deny": ["Bash(denied-one *)"], "ask": ["Bash(asked-one *)", "Bash(asked-two *)"]}, "deny: 1, ask: 0"),
            ({"deny": ["Bash(denied-one *)", "Bash(denied-two *)"], "ask": ["Bash(asked-one *)"]}, "deny: 0, ask: 1"),
            (
                {"deny": ["Bash(denied-one *)", "Bash(denied-two *)", "Bash(asked-two *)"], "ask": ["Bash(asked-one *)"]},
                "deny: 0, ask: 1",
            ),
            ({"deny": "Bash(denied-one *)"}, "deny: 2, ask: 2"),
            ([], "deny: 2, ask: 2"),
            (None, "deny: 2, ask: 2"),
        ],
        ids=[
            "a-deny-entry-missing",
            "an-ask-entry-missing",
            "an-ask-entry-only-under-deny",
            "deny-not-a-list",
            "permissions-not-an-object",
            "permissions-absent",
        ],
    )
    def test_a_render_that_lacks_a_base_deny_or_ask_entry_is_reported_once_per_file(
        self, world: World, monkeypatch: pytest.MonkeyPatch, rendered_permissions, counts: str
    ) -> None:
        base = {
            "hooks": {},
            "permissions": {
                "deny": ["Bash(denied-one *)", "Bash(denied-two *)"],
                "ask": ["Bash(asked-one *)", "Bash(asked-two *)"],
            },
        }
        use_settings(world, monkeypatch, base)
        rendered = {"hooks": {}} if rendered_permissions is None else {"hooks": {}, "permissions": rendered_permissions}
        bare_path = world.home / ".claude" / "settings.json"
        routed_path = world.config_dir / "settings.json"
        for path in (bare_path, routed_path):
            path.write_text(json.dumps(rendered))

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)})

        assert len(findings) == 2
        lacks = f"lacks permissions entries that settings.base.json holds ({counts}). "
        assert findings[0].startswith(f"bare ~/.claude/settings.json at {bare_path} {lacks}")
        assert findings[0].endswith(world.adapter.RENDER_FIX_SENTENCE)
        assert findings[1].startswith(f"the routed config dir's settings.json at {routed_path} {lacks}")
        assert f"CLAUDE_CONFIG_DIR={world.config_dir} " in findings[1]

    def test_the_suggested_render_command_quotes_a_routed_config_dir_with_a_space(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        use_settings(world, monkeypatch, {"hooks": {}})
        (world.home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {}}))
        routed_dir = world.home / "routed profile"

        [finding] = world.adapter.settings_render_findings({"routed_config_dir": str(routed_dir)})

        suggested_command = finding.split("`")[1]
        assert shlex.split(suggested_command)[0] == f"CLAUDE_CONFIG_DIR={routed_dir}"

    def test_entries_only_the_rendered_file_holds_are_not_reported(self, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
        use_settings(world, monkeypatch, {"hooks": {}, "permissions": {"deny": ["Bash(denied-one *)"]}})
        rendered = {
            "hooks": {},
            "permissions": {
                "allow": ["Bash(allowed-one *)"],
                "ask": ["Bash(asked-one *)"],
                "deny": ["Bash(added-later *)", "Bash(denied-one *)"],
                "defaultMode": "plan",
            },
        }
        for path in (world.home / ".claude" / "settings.json", world.config_dir / "settings.json"):
            path.write_text(json.dumps(rendered))

        assert world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)}) == []

    def test_what_render_settings_writes_from_the_real_base_and_an_overlay_is_not_reported(self, world: World) -> None:
        for config_dir in (world.home / ".claude", world.config_dir):
            (config_dir / "settings.base.json").write_bytes(SETTINGS_BASE_JSON.read_bytes())
            (config_dir / "settings.overlay.json").write_text(json.dumps({"permissions": {"defaultMode": "plan"}}))
            (config_dir / "settings.json").write_text("{}")
            subprocess.run(
                [str(CLAUDE_DIR / "scripts" / "render-settings.sh")],
                env={**os.environ, "PATH": RENDER_PATH, "CLAUDE_CONFIG_DIR": str(config_dir)},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=True,
            )
            assert json.loads((config_dir / "settings.json").read_text())["permissions"]["defaultMode"] == "plan"

        assert world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)}) == []

    @pytest.mark.parametrize(
        "base_permissions",
        [[], {"deny": "Bash(denied-one *)"}, {"ask": None}],
        ids=["permissions-not-an-object", "deny-not-a-list", "ask-null"],
    )
    def test_a_base_whose_permissions_cannot_be_read_is_the_only_finding(
        self, world: World, monkeypatch: pytest.MonkeyPatch, base_permissions
    ) -> None:
        shaped_base = use_settings(world, monkeypatch, {"hooks": {}, "permissions": base_permissions})

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)})

        assert findings == [
            f"The permissions member of {shaped_base} is not an object whose deny and ask are lists. "
            "The rendered settings.json files cannot be compared with it."
        ]

    def test_a_settings_json_symlinked_to_the_base_is_not_reported(self, world: World) -> None:
        # The check follows links (os.path.isfile and a JSON read), so a link to the base reads as a current render.
        # The render replaces a link with a regular file, but the check does not tell the two apart.
        for path in (world.home / ".claude" / "settings.json", world.config_dir / "settings.json"):
            path.unlink()
            path.symlink_to(SETTINGS_BASE_JSON)

        assert world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)}) == []

    def test_an_unreadable_base_is_the_only_finding(self, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
        absent_base = world.tmp_path / "absent-base.json"
        monkeypatch.setattr(world.adapter, "settings_base_json_path", lambda: str(absent_base))

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)})

        assert findings == [f"{absent_base} does not exist. The rendered settings.json files cannot be compared with it."]

    def test_a_base_whose_hooks_is_not_an_object_is_the_only_finding(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shaped_base = use_settings(world, monkeypatch, {"hooks": []})

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)})

        assert findings == [
            f"The hooks member of {shaped_base} is not a JSON object. "
            "The rendered settings.json files cannot be compared with it."
        ]

    def test_a_malformed_rendered_file_is_reported_with_its_label_and_path_and_the_other_file_is_not(
        self, world: World
    ) -> None:
        routed_path = world.config_dir / "settings.json"
        routed_path.unlink()
        routed_path.write_text("{not json")

        findings = world.adapter.settings_render_findings({"routed_config_dir": str(world.config_dir)})

        assert len(findings) == 1
        assert findings[0].startswith(f"the routed config dir's settings.json: {routed_path} cannot be read as JSON")
