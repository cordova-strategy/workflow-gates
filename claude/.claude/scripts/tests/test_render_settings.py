"""Tests for render-settings.sh.

Each test builds its own scratch $CLAUDE_CONFIG_DIR under tmp_path and
invokes the real script via subprocess. Most tests need no shim, since the
script's main external dependency is jq. A test that needs a tool to fail shims
PATH through `path_with_failing_tool_shim` or `write_prelude_then_exec_real_shim`.

Rule 1-3 in docstrings refer to the numbered merge rules in
render-settings.sh's merge comment.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from helpers import (
    SETTINGS_BASE_JSON,
    dangling_settings_symlink_warning,
    heading_texts,
    link_bash_into,
    normalize_heading,
    path_with_failing_tool_shim,
    print_mode_json,
    run_with_open_stdin,
    session_start_render_hooks,
    write_prelude_then_exec_real_shim,
)

_SCRIPT = Path(__file__).resolve().parents[1] / "render-settings.sh"
_REPO_ROOT = Path(__file__).resolve().parents[4]
_AUTO_MODE_DOC = _REPO_ROOT / "docs" / "auto-mode.md"

# The overlay's closed top-level allowlist, excluding the conditionally
# admissible `permissions` -- see TestBaseOverlayDisjointness.
# TestBaseOverlayDisjointnessAtRuntime.test_overlay_allowed_keys_match_the_scripts_own_list
# binds this set to the script's own list.
OVERLAY_ALLOWED_TOP_LEVEL_KEYS = {"autoMode", "env", "skillListingBudgetFraction"}

# The overlay's exact-name env allowlist, written out independently of
# render-settings.sh so a widening of the script's list fails these tests.
ENV_ALLOWED_NAMES = {
    "ANTHROPIC_MODEL",
    "CLAUDE_CODE_EFFORT_LEVEL",
    "CLAUDE_CODE_ENABLE_TELEMETRY",
    "DISABLE_BUG_COMMAND",
    "DISABLE_FEEDBACK_COMMAND",
    "DISABLE_ERROR_REPORTING",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
    "DISABLE_TELEMETRY",
}


def _write_json(path: Path, content: dict | list) -> None:
    path.write_text(json.dumps(content))


def _run_script(
    *args: str,
    config_dir: Path,
    extra_env: dict[str, str | None] | None = None,
) -> subprocess.CompletedProcess:
    """Run the script with stdin held open, as the rc line does in a new shell.

    An `extra_env` value of None removes that variable from the environment.
    """
    env = dict(os.environ)
    env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    for name, value in (extra_env or {}).items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return run_with_open_stdin([str(_SCRIPT), *args], env=env, timeout=15)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _path_with_shim_first(bin_dir: Path) -> str:
    return f"{bin_dir}{os.pathsep}{os.environ['PATH']}"


def _print_mode_json_from_render_settings(print_mode_flag: str) -> list[str]:
    """The JSON list render-settings.sh prints for one of its `--print-*` flags."""
    return print_mode_json(_SCRIPT, print_mode_flag)


def _assert_refusal_lists_only(stderr: str, *, offending: str) -> None:
    """The refusal's offender list is exactly `offending`.

    Both list-format refusals (top-level keys, env names) close the allowed set
    with `}`, then give the offenders, then `-- refusing to render`. A valid
    sibling listed beside the offender breaks that adjacency.
    """
    assert f"}}: {offending} -- refusing to render" in stderr, (
        f"refusal does not list only {offending!r}: {stderr!r}"
    )


def _assert_base_leak_refusal_lists_only(stderr: str, *, overlay_file: Path, offending: str) -> None:
    """The base-leak guard's refusal lists exactly `offending`.

    A sibling key listed beside the offender, or a path that merely contains a
    key name, breaks the adjacency this asserts.
    """
    assert f"not overridden by {overlay_file}: {offending} -- must be overridden by" in stderr, (
        f"base-leak refusal does not list only {offending!r}: {stderr!r}"
    )


class TestNoOverlay:
    def test_renders_base_unchanged_when_overlay_absent(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base = {"permissions": {"deny": ["a", "b"]}, "hooks": {"PreToolUse": []}}
        _write_json(config_dir / "settings.base.json", base)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered == base

    def test_writes_two_space_indented_json_with_a_trailing_newline(self, tmp_path: Path) -> None:
        """The docs direct hand edits of the rendered settings.json, so it is written indented rather than as one compact line."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value", "nested": {"list": [1, 2]}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert (config_dir / "settings.json").read_text() == (
            "{\n"
            '  "otherKey": "base-value",\n'
            '  "nested": {\n'
            '    "list": [\n'
            "      1,\n"
            "      2\n"
            "    ]\n"
            "  }\n"
            "}\n"
        )


class TestOverlayMerge:
    def test_overlay_array_replaces_base_array_rather_than_concatenating(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {"autoMode": {"environment": ["$defaults", "base-only-entry"]}},
        )
        _write_json(
            config_dir / "settings.overlay.json",
            {"autoMode": {"environment": ["$defaults", "overlay-entry"]}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["autoMode"]["environment"] == ["$defaults", "overlay-entry"]

    @pytest.mark.parametrize("argument", ["--help", "does-not-exist.json"])
    def test_any_argument_is_refused_without_rendering(self, tmp_path: Path, argument: str) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})

        result = _run_script(argument, config_dir=config_dir)

        assert result.returncode == 2
        assert "takes no arguments" in result.stderr
        assert not (config_dir / "settings.json").exists()

    def test_overlay_autoMode_entirely_replaces_base_autoMode(self, tmp_path: Path) -> None:
        """Confirms the merge of an overlay-allowed key is shallow whole-
        value replacement (jq `+`), not a deep merge -- the overlay's
        autoMode entirely replaces base's rather than combining with it."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {"autoMode": {"environment": ["$defaults", "base-only-entry"]}},
        )
        _write_json(
            config_dir / "settings.overlay.json",
            {"autoMode": {"environment": ["$defaults"]}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["autoMode"] == {"environment": ["$defaults"]}


class TestJqCannotRun:
    """A jq that cannot run says nothing about the input, so the render must
    not blame the file: it names jq, and a genuinely malformed input still
    gets the not-valid-JSON message."""

    @staticmethod
    def _make_configs(tmp_path: Path) -> Path:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        return config_dir

    def test_absent_jq_is_reported_as_jq_not_running_rather_than_invalid_json(
        self, tmp_path: Path
    ) -> None:
        config_dir = self._make_configs(tmp_path)
        empty_bin = tmp_path / "bash-only-bin"
        empty_bin.mkdir()
        link_bash_into(empty_bin)

        result = _run_script(config_dir=config_dir, extra_env={"PATH": str(empty_bin)})

        assert result.returncode != 0
        assert "jq could not run" in result.stderr
        assert "not valid JSON" not in result.stderr
        assert not (config_dir / "settings.json").exists()

    @pytest.mark.parametrize("jq_exit_status", [126, 127])
    @pytest.mark.parametrize(
        ("failing_operand_suffix", "unexamined_file"),
        [("settings.base.json", "settings.base.json"), ("settings.overlay.json", "settings.overlay.json")],
        ids=["base-check", "overlay-check"],
    )
    def test_jq_exiting_126_or_127_names_jq_for_the_base_and_the_overlay_check(
        self,
        tmp_path: Path,
        jq_exit_status: int,
        failing_operand_suffix: str,
        unexamined_file: str,
    ) -> None:
        config_dir = self._make_configs(tmp_path)
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        shim_path = path_with_failing_tool_shim(
            tmp_path / "jq-shim-bin", "jq", f"*{failing_operand_suffix}", jq_exit_status
        )

        result = _run_script(config_dir=config_dir, extra_env={"PATH": shim_path})

        assert result.returncode != 0
        assert f"jq could not run (exit {jq_exit_status}" in result.stderr
        assert f"{unexamined_file} was not examined" in result.stderr
        assert "not valid JSON" not in result.stderr
        assert not (config_dir / "settings.json").exists()

    def test_malformed_base_is_still_reported_as_invalid_json(self, tmp_path: Path) -> None:
        config_dir = self._make_configs(tmp_path)
        (config_dir / "settings.base.json").write_text("{not valid json")

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "not valid JSON" in result.stderr
        assert "jq could not run" not in result.stderr


class TestOverlayValidation:
    def test_rejected_keys_closed_set_message_names_the_key_not_its_value(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(
            config_dir / "settings.overlay.json",
            {
                "autoMode": {"environment": ["$defaults"]},
                "leakedToken": "sk-should-never-appear",
            },
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "leakedToken" in result.stderr
        assert "sk-should-never-appear" not in result.stderr
        assert not (config_dir / "settings.json").exists()

    def test_rejected_key_hint_separates_carried_forward_keys_from_reverted_ones(self, tmp_path: Path) -> None:
        """The render reverts hooks, statusLine, and skillOverrides, so the hint
        must not say a rejected key carries forward without that distinction."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"hooks": {}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "that settings.base.json does not define, such as model or enabledPlugins" in result.stderr
        assert "reverts a key that settings.base.json defines, such as hooks, statusLine, or skillOverrides" in result.stderr
        assert 'docs/auto-mode.md\'s "What to put in settings.overlay.json" section' in result.stderr
        cited = re.search(r'docs/auto-mode\.md\'s "([^"]+)" section', result.stderr)
        assert cited, f"hint does not cite a docs/auto-mode.md section: {result.stderr!r}"
        assert normalize_heading(cited.group(1)) in heading_texts(_AUTO_MODE_DOC.read_text()), (
            f"hint cites {cited.group(1)!r}, which is not a heading in docs/auto-mode.md"
        )
        assert "which carries it forward" not in result.stderr

    @pytest.mark.parametrize("two_document_file_name", ["settings.base.json", "settings.overlay.json"])
    def test_file_holding_two_json_objects_is_refused_by_name_before_the_leak_guard(
        self, tmp_path: Path, two_document_file_name: str
    ) -> None:
        """The refusal names the two-object file, not base as leaking an overlay-owned key."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"skillListingBudgetFraction": 0.5})
        two_document_file = config_dir / two_document_file_name
        two_document_file.write_text(
            '{"skillListingBudgetFraction": 0.5}\n{"skillListingBudgetFraction": 0.6}\n'
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 1
        assert f"{two_document_file} is not valid JSON or not a JSON object" in result.stderr
        assert "overlay-owned" not in result.stderr
        assert not (config_dir / "settings.json").exists()


class TestOverlayAllowlist:
    """Closed top-level allowlist plus the exact-name env allowlist."""

    @pytest.mark.parametrize(
        "bad_name",
        [
            "BASH_ENV",
            "NODE_OPTIONS",
            "LD_PRELOAD",
            "PATH",
            "DYLD_INSERT_LIBRARIES",
            "DYLD_LIBRARY_PATH",
            "PYTHONPATH",
            "GIT_SSH_COMMAND",
            "ANTHROPIC_BASE_URL",
            "ANTHROPIC_CUSTOM_HEADERS",
            "CLAUDE_CODE_SHELL_PREFIX",
        ],
    )
    def test_env_name_outside_allowlist_is_rejected(self, tmp_path: Path, bad_name: str) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": {bad_name: "x"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert bad_name in result.stderr
        assert "outside the allowed set" in result.stderr
        assert not (config_dir / "settings.json").exists()

    @pytest.mark.parametrize(
        "near_miss_name",
        [
            "ANTHROPIC_",
            "CLAUDE_CODE_",
            "DISABLE_",
            "ANTHROPIC",
            "anthropic_model",
            "Anthropic_Model",
            "ANTHROPIC_MODELS",
            "ANTHROPIC_MODEL-X",
            "X_ANTHROPIC_MODEL",
            "DISABLE_TELEMETR",
            "DISABLE_TELEMETRY_X",
            "DISABLE_TELEMETRY ",
            "ANTHROPIC_MODEL\n",
            "\nANTHROPIC_MODEL",
        ],
    )
    def test_env_name_near_miss_of_an_allowed_name_is_rejected(
        self, tmp_path: Path, near_miss_name: str
    ) -> None:
        """Literal near-misses of the allowed names, so a prefix match, a
        case-insensitive match, or a line-anchored match each fail one of
        these."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": {near_miss_name: "x"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "outside the allowed set" in result.stderr
        assert not (config_dir / "settings.json").exists()

    @pytest.mark.parametrize(
        "allowed_name",
        sorted(ENV_ALLOWED_NAMES),
    )
    def test_each_allowed_env_name_with_a_string_value_is_accepted(
        self, tmp_path: Path, allowed_name: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": {allowed_name: "some-value"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["env"][allowed_name] == "some-value"

    def test_env_refusal_names_the_allowed_set_and_the_shell_profile_alternative(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"HTTPS_PROXY": "http://proxy.example"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        for allowed_name in ENV_ALLOWED_NAMES:
            assert allowed_name in result.stderr
        assert "shell profile" in result.stderr
        assert "secret-store-backed credential helper" in result.stderr

    def test_the_allowed_set_the_script_enforces_equals_the_pinned_set(self) -> None:
        """A name added to the script fails here even when no deny fixture
        names it."""
        script_names = _print_mode_json_from_render_settings("--print-env-allowed-names")

        assert len(script_names) == len(set(script_names)), f"duplicate allowed names: {script_names}"
        assert set(script_names) == ENV_ALLOWED_NAMES, (
            "A PR that changes OVERLAY_ENV_ALLOWED_NAMES_JSON must give users one step in CHANGELOG.md. "
            "Added name: before `git pull`, copy its value from settings.json into settings.overlay.json. "
            "Each render then refuses until the pull, and leaves settings.json alone. "
            "Removed name: delete it from settings.overlay.json and then from settings.json, before or after the pull."
        )

    def test_env_mixing_an_allowed_name_with_a_disallowed_one_is_rejected_and_keeps_prior_render(
        self, tmp_path: Path
    ) -> None:
        """A guard that accepted when any key was allowed would render this."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        prior_render = '{"prior": "render"}\n'
        (config_dir / "settings.json").write_text(prior_render)
        _write_json(
            config_dir / "settings.overlay.json",
            {"env": {"DISABLE_TELEMETRY": "1", "NODE_OPTIONS": "x"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        # NODE_OPTIONS sorts after the allowed name, so a check that looked
        # only at the first key would accept this overlay. The refusal lists
        # it alone, not the allowed name beside it.
        _assert_refusal_lists_only(result.stderr, offending="NODE_OPTIONS")
        assert (config_dir / "settings.json").read_text() == prior_render

    def test_empty_env_object_is_accepted(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": {}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text())["env"] == {}
        assert "dropped" not in result.stderr

    @pytest.mark.parametrize(
        "credential_name",
        [
            "ANTHROPIC_AUTH_TOKEN",
            "ANTHROPIC_API_KEY",
            "CLAUDE_CODE_OAUTH_TOKEN",
            "ANTHROPIC_CLIENT_SECRET",
            "CLAUDE_CODE_SOME_KEY",
            "ANTHROPIC__KEY",
        ],
    )
    def test_refused_credential_shaped_env_key_never_echoes_its_value_and_keeps_prior_render(
        self, tmp_path: Path, credential_name: str
    ) -> None:
        """A credential-shaped name is refused as an unlisted name, the
        diagnostic names the key and never the value, and a prior render stays
        byte-identical."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        prior_content = json.dumps({"otherKey": "stale-value"})
        (config_dir / "settings.json").write_text(prior_content)
        _write_json(config_dir / "settings.overlay.json", {"env": {credential_name: "sk-ant-example"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "outside the allowed set" in result.stderr
        assert credential_name in result.stderr
        assert "shell profile" in result.stderr
        assert "sk-ant-example" not in result.stderr
        assert (config_dir / "settings.json").read_text() == prior_content

    def test_non_object_env_value_is_rejected_with_diagnostic_not_jq_error(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": "not-an-object"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "non-object env value" in result.stderr
        assert "jq: error" not in result.stderr

    def test_null_env_value_is_rejected_with_diagnostic_not_jq_error(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"env": None})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "non-object env value" in result.stderr
        assert "jq: error" not in result.stderr

    def test_non_object_permissions_value_is_rejected_with_diagnostic_not_jq_error(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"permissions": "not-an-object"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "non-object permissions value" in result.stderr
        assert "jq: error" not in result.stderr

    def test_null_permissions_value_is_rejected_with_diagnostic_not_jq_error(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"permissions": None})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "non-object permissions value" in result.stderr
        assert "jq: error" not in result.stderr

    @pytest.mark.parametrize(
        "bad_key",
        [
            "hooks",
            "statusLine",
            "enabledPlugins",
            "extraKnownMarketplaces",
            "skillOverrides",
            "model",
            "notAllowed",
        ],
    )
    def test_overlay_top_level_key_outside_allowlist_is_rejected(self, tmp_path: Path, bad_key: str) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {bad_key: "x"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        _assert_refusal_lists_only(result.stderr, offending=bad_key)
        assert not (config_dir / "settings.json").exists()

    def test_overlay_with_only_autoMode_and_skillListingBudgetFraction_is_accepted(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(
            config_dir / "settings.overlay.json",
            {"autoMode": {"environment": ["$defaults"]}, "skillListingBudgetFraction": 0.2},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["autoMode"] == {"environment": ["$defaults"]}
        assert rendered["skillListingBudgetFraction"] == 0.2


class TestOverlayValueShapes:
    """autoMode must be a JSON object and skillListingBudgetFraction a finite
    JSON number. A violation is refused like an env or defaultMode violation; the
    deny arms are listed in _OVERLAY_REFUSAL_FIXTURES, and
    test_each_overlay_refusal_leaves_the_prior_render_byte_identical asserts the
    prior render stays byte-identical."""

    def test_object_auto_mode_is_accepted(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text())["autoMode"] == {}

    @pytest.mark.parametrize("fraction", [0, 0.2, 2.5])
    def test_numeric_skill_listing_budget_fraction_is_accepted_without_a_range_check(
        self, tmp_path: Path, fraction: float
    ) -> None:
        """docs/skills.md documents skillListingBudgetFraction as a fraction
        of the context window (default 0.01). Only finiteness and the JSON type are
        checked, so the out-of-range 2.5 still passes."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"skillListingBudgetFraction": fraction})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["skillListingBudgetFraction"] == fraction

    @pytest.mark.parametrize(
        ("overlay_content", "refusal_fragment"),
        [
            ({"autoMode": "not-an-object"}, "non-object autoMode value"),
            (
                {"skillListingBudgetFraction": "not-a-number"},
                "skillListingBudgetFraction that is not a finite number",
            ),
        ],
        ids=["auto-mode-string", "skill-listing-budget-fraction-string"],
    )
    def test_wrongly_typed_value_is_refused_with_diagnostic_not_jq_error(
        self, tmp_path: Path, overlay_content: dict, refusal_fragment: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", overlay_content)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert refusal_fragment in result.stderr
        assert "jq: error" not in result.stderr
        assert not (config_dir / "settings.json").exists()


class TestDefaultModeNestedException:
    """permissions.defaultMode is a narrow, value-guarded nested
    exception outside the top-level allowlist."""

    @pytest.mark.parametrize("accepted_mode", ["default", "plan"])
    def test_accepted_default_mode_overrides_merged_result(self, tmp_path: Path, accepted_mode: str) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"deny": ["a"]}})
        _write_json(config_dir / "settings.overlay.json", {"permissions": {"defaultMode": accepted_mode}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["permissions"]["defaultMode"] == accepted_mode
        assert rendered["permissions"]["deny"] == ["a"]

    def test_base_set_default_mode_is_overridden_by_overlay_accepted_value(self, tmp_path: Path) -> None:
        """Confirms the nested override applies on top of rule 1's
        wholesale permissions merge even when base already sets the path."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {"permissions": {"deny": ["a"], "defaultMode": "default"}},
        )
        _write_json(config_dir / "settings.overlay.json", {"permissions": {"defaultMode": "plan"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["permissions"]["defaultMode"] == "plan"
        assert rendered["permissions"]["deny"] == ["a"]

    @pytest.mark.parametrize("refused_mode", ["bypassPermissions", "acceptEdits", "auto", "dontAsk"])
    def test_refusal_names_accepted_set_and_points_at_activating_section_without_claiming_a_route(
        self, tmp_path: Path, refused_mode: str
    ) -> None:
        """docs/auto-mode.md documents no route for dontAsk, so the hint must
        not promise a flag or file that works for every refused value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"permissions": {"defaultMode": refused_mode}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert f'sets permissions.defaultMode="{refused_mode}"' in result.stderr
        assert "the accepted values are {default, plan}" in result.stderr
        assert 'docs/auto-mode.md\'s "Activating" section' in result.stderr
        cited = re.search(r'docs/auto-mode\.md\'s "([^"]+)" section', result.stderr)
        assert cited, f"hint does not cite a docs/auto-mode.md section: {result.stderr!r}"
        assert normalize_heading(cited.group(1)) in heading_texts(_AUTO_MODE_DOC.read_text()), (
            f"hint cites {cited.group(1)!r}, which is not a heading in docs/auto-mode.md"
        )
        assert "--permission-mode" not in result.stderr
        assert "settings.local.json" not in result.stderr

    @pytest.mark.parametrize(
        "non_string_mode",
        [
            ["plan"],
            ["default"],
            ["default", "plan"],
            [],
            1,
            True,
            None,
            {"mode": "plan"},
        ],
        ids=["array-plan", "array-default", "array-both", "empty-array", "number", "bool", "null", "object"],
    )
    def test_non_string_default_mode_is_refused_and_leaves_prior_render_untouched(
        self, tmp_path: Path, non_string_mode: object
    ) -> None:
        """jq's index() matches a subarray, so an array holding an accepted
        value would pass a bare membership check. Every non-string type must
        be refused before that check, with the prior render byte-identical."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        prior_content = json.dumps({"otherKey": "stale-value"})
        (config_dir / "settings.json").write_text(prior_content)
        _write_json(config_dir / "settings.overlay.json", {"permissions": {"defaultMode": non_string_mode}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "non-string permissions.defaultMode" in result.stderr
        assert (config_dir / "settings.json").read_text() == prior_content

    def test_default_mode_does_not_reopen_deny(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"deny": ["Bash(sudo *)"]}})
        _write_json(config_dir / "settings.overlay.json", {"permissions": {"defaultMode": "plan"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["permissions"]["deny"] == ["Bash(sudo *)"]


# One entry per overlay refusal arm: (overlay content or raw text, stderr
# fragment naming the refusal). Every arm must leave a prior render untouched.
_OVERLAY_REFUSAL_FIXTURES = {
    "malformed-json": ("{not valid json", "not valid JSON"),
    "non-object-overlay": ([1, 2], "not a JSON object"),
    "key-outside-closed-set": ({"notAllowed": "x"}, "notAllowed"),
    "permissions-non-object": ({"permissions": "not-an-object"}, "non-object permissions value"),
    "permissions-null": ({"permissions": None}, "non-object permissions value"),
    "permissions-empty-object": ({"permissions": {}}, "does not set defaultMode"),
    "permissions-extra-key-only": ({"permissions": {"deny": []}}, "outside {defaultMode}: deny"),
    "permissions-extra-key-beside-mode": (
        {"permissions": {"defaultMode": "plan", "deny": []}},
        "outside {defaultMode}: deny",
    ),
    "default-mode-non-string": ({"permissions": {"defaultMode": ["plan"]}}, "non-string permissions.defaultMode"),
    "default-mode-bypass": ({"permissions": {"defaultMode": "bypassPermissions"}}, "not accepted"),
    "default-mode-accept-edits": ({"permissions": {"defaultMode": "acceptEdits"}}, "not accepted"),
    "default-mode-auto": ({"permissions": {"defaultMode": "auto"}}, "not accepted"),
    "default-mode-dont-ask": ({"permissions": {"defaultMode": "dontAsk"}}, "not accepted"),
    "default-mode-unknown": ({"permissions": {"defaultMode": "not-a-real-mode"}}, "not-a-real-mode"),
    "env-non-object": ({"env": "not-an-object"}, "non-object env value"),
    "env-null": ({"env": None}, "non-object env value"),
    "env-name-outside-allowlist": ({"env": {"BASH_ENV": "x"}}, "outside the allowed set"),
    "env-credential-named": ({"env": {"ANTHROPIC_API_KEY": "sk-ant-example"}}, "outside the allowed set"),
    "env-non-string-value": ({"env": {"DISABLE_TELEMETRY": 1}}, "non-string env value(s) for: DISABLE_TELEMETRY"),
    "auto-mode-string": ({"autoMode": "not-an-object"}, "non-object autoMode value"),
    "auto-mode-null": ({"autoMode": None}, "non-object autoMode value"),
    "auto-mode-array": ({"autoMode": ["$defaults"]}, "non-object autoMode value"),
    "skill-listing-budget-fraction-string": (
        {"skillListingBudgetFraction": "not-a-number"},
        "skillListingBudgetFraction that is not a finite number",
    ),
    "skill-listing-budget-fraction-null": (
        {"skillListingBudgetFraction": None},
        "skillListingBudgetFraction that is not a finite number",
    ),
    "skill-listing-budget-fraction-bool": (
        {"skillListingBudgetFraction": True},
        "skillListingBudgetFraction that is not a finite number",
    ),
    "skill-listing-budget-fraction-array": (
        {"skillListingBudgetFraction": [0.2]},
        "skillListingBudgetFraction that is not a finite number",
    ),
    # json.dumps writes these as the bare tokens NaN and Infinity, which jq parses as numbers.
    "skill-listing-budget-fraction-nan": (
        {"skillListingBudgetFraction": float("nan")},
        "skillListingBudgetFraction that is not a finite number",
    ),
    "skill-listing-budget-fraction-infinity": (
        {"skillListingBudgetFraction": float("inf")},
        "skillListingBudgetFraction that is not a finite number",
    ),
}


# One entry per unusable-base arm: (base content, raw text, or None for an
# absent file; stderr fragment naming the refusal). Every arm must leave a
# prior render untouched.
_BASE_FAILURE_FIXTURES = {
    "base-missing": (None, "not found"),
    "base-with-conflict-markers": (
        "<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> other-branch\n",
        "not valid JSON or not a JSON object",
    ),
    "base-non-object-json": ([1, 2], "not valid JSON or not a JSON object"),
}


# With no overlay the render equals base, so as the prior render this value
# makes the leaking render identical to it.
_LEAKING_BASE_EQUAL_TO_ITS_OWN_RENDER = {
    "otherKey": "base-value",
    "autoMode": {"environment": ["$defaults", "base-only-entry"]},
}

# One entry per base-leak shape: (base content, overlay content or None for no
# overlay file, key list the guard names, prior render content or None for the
# class's default prior). The equal-prior arm fails if the guard runs after the
# skip-identical exit, which would pass the leaking render as unchanged.
_BASE_LEAK_REFUSAL_FIXTURES = {
    "auto-mode-no-overlay-file": (
        {"autoMode": {"environment": ["$defaults", "base-only-entry"]}},
        None,
        "autoMode",
        None,
    ),
    "env-empty-overlay": ({"env": {"DISABLE_TELEMETRY": "0"}}, {}, "env", None),
    "fraction-beside-an-overridden-sibling": (
        {"skillListingBudgetFraction": 0.2, "env": {"DISABLE_TELEMETRY": "0"}},
        {"env": {"DISABLE_TELEMETRY": "1"}},
        "skillListingBudgetFraction",
        None,
    ),
    "prior-render-equals-the-leaking-merge": (
        _LEAKING_BASE_EQUAL_TO_ITS_OWN_RENDER,
        None,
        "autoMode",
        _LEAKING_BASE_EQUAL_TO_ITS_OWN_RENDER,
    ),
}


class TestRefusalPreservesPriorRender:
    """An overlay or base validation failure must not touch the pre-existing
    $target, so the live settings.json keeps its deny rules and hooks. A write
    placed after a late validation, or a check added after the merge, fails the
    arm it precedes."""

    _PRIOR_RENDER = {"permissions": {"deny": ["Bash(sudo *)"]}, "hooks": {"PreToolUse": []}}

    @pytest.mark.parametrize(
        ("overlay_content", "refusal_fragment"),
        list(_OVERLAY_REFUSAL_FIXTURES.values()),
        ids=list(_OVERLAY_REFUSAL_FIXTURES),
    )
    def test_each_overlay_refusal_leaves_the_prior_render_byte_identical(
        self, tmp_path: Path, overlay_content: object, refusal_fragment: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        prior_content = json.dumps(self._PRIOR_RENDER)
        target.write_text(prior_content)
        overlay = config_dir / "settings.overlay.json"
        if isinstance(overlay_content, str):
            overlay.write_text(overlay_content)
        else:
            _write_json(overlay, overlay_content)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert refusal_fragment in result.stderr
        assert "an existing settings.json keeps its previous deny rules and hooks" in result.stderr
        assert "base changes are not delivered until the overlay is fixed" in result.stderr
        assert target.read_text() == prior_content

    @pytest.mark.parametrize(
        ("base_content", "overlay_content", "offending", "prior_render"),
        list(_BASE_LEAK_REFUSAL_FIXTURES.values()),
        ids=list(_BASE_LEAK_REFUSAL_FIXTURES),
    )
    def test_each_base_leak_refusal_leaves_the_prior_render_byte_identical(
        self,
        tmp_path: Path,
        base_content: dict,
        overlay_content: dict | None,
        offending: str,
        prior_render: dict | None,
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", base_content)
        target = config_dir / "settings.json"
        prior_content = json.dumps(self._PRIOR_RENDER if prior_render is None else prior_render)
        target.write_text(prior_content)
        overlay = config_dir / "settings.overlay.json"
        if overlay_content is not None:
            _write_json(overlay, overlay_content)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        _assert_base_leak_refusal_lists_only(result.stderr, overlay_file=overlay, offending=offending)
        assert target.read_text() == prior_content

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_unreadable_overlay_leaves_the_prior_render_byte_identical(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        prior_content = json.dumps(self._PRIOR_RENDER)
        target.write_text(prior_content)
        overlay = config_dir / "settings.overlay.json"
        _write_json(overlay, {"autoMode": {"environment": ["$defaults"]}})
        overlay.chmod(0o000)
        try:
            result = _run_script(config_dir=config_dir)
        finally:
            overlay.chmod(0o644)

        assert result.returncode != 0
        assert "not readable" in result.stderr
        assert target.read_text() == prior_content

    def test_dangling_symlink_overlay_is_refused_and_leaves_the_prior_render_byte_identical(
        self, tmp_path: Path
    ) -> None:
        """A link that does not resolve is a broken overlay, not an absent
        one; rendering base-only would silently drop the overlay's keys."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        prior_content = json.dumps(self._PRIOR_RENDER)
        target.write_text(prior_content)
        (config_dir / "settings.overlay.json").symlink_to(config_dir / "no-such-overlay.json")

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "symlink that does not resolve" in result.stderr
        assert "an existing settings.json keeps its previous deny rules and hooks" in result.stderr
        assert target.read_text() == prior_content

    @pytest.mark.parametrize("overlay_shape", ["directory", "fifo", "symlink_to_directory"])
    def test_non_regular_overlay_is_refused_without_a_chmod_and_leaves_the_prior_render_byte_identical(
        self, tmp_path: Path, overlay_shape: str
    ) -> None:
        """A non-regular type passes the existence check, so only the type check
        keeps the overlay chmod from narrowing it, or the target it links to."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        prior_content = json.dumps(self._PRIOR_RENDER)
        target.write_text(prior_content)
        overlay = config_dir / "settings.overlay.json"
        if overlay_shape == "directory":
            overlay.mkdir()
            overlay_object = overlay
        elif overlay_shape == "fifo":
            # A regressed regular-file check would fail this shape via run_with_open_stdin's TimeoutExpired, not an assertion:
            # jq blocks opening the writer-less FIFO, and process.kill() reaches only the bash child, orphaning that jq.
            os.mkfifo(overlay)
            overlay_object = overlay
        else:
            overlay_object = tmp_path / "overlay-target-directory"
            overlay_object.mkdir()
            overlay.symlink_to(overlay_object)
        overlay_object.chmod(0o755)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 1
        assert "not a regular file" in result.stderr
        assert (overlay_object.stat().st_mode & 0o777) == 0o755
        assert target.read_text() == prior_content

    @pytest.mark.parametrize(
        ("base_content", "refusal_fragment"),
        list(_BASE_FAILURE_FIXTURES.values()),
        ids=list(_BASE_FAILURE_FIXTURES),
    )
    def test_each_base_failure_leaves_the_prior_render_byte_identical(
        self, tmp_path: Path, base_content: object, refusal_fragment: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base = config_dir / "settings.base.json"
        if isinstance(base_content, str):
            base.write_text(base_content)
        elif base_content is not None:
            _write_json(base, base_content)
        target = config_dir / "settings.json"
        prior_content = json.dumps(self._PRIOR_RENDER)
        target.write_text(prior_content)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert refusal_fragment in result.stderr
        assert target.read_text() == prior_content


class TestMissingBaseNamesTheRemedy:
    """A profile gets settings.base.json from the stow, not from this script,
    so the not-found refusal tells the caller to stow into the profile."""

    def test_missing_base_refusal_names_the_stow_remedy_and_writes_nothing(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "profile"
        config_dir.mkdir()

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 1
        assert "settings.base.json not found" in result.stderr
        assert f"whatever stows claude-config into {config_dir} first" in result.stderr
        assert not (config_dir / "settings.json").exists()
        assert not (config_dir / "settings.json").is_symlink()

    def test_missing_base_refusal_leaves_a_dangling_settings_json_symlink_dangling(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "profile"
        config_dir.mkdir()
        target = config_dir / "settings.json"
        missing_destination = tmp_path / "never-created.json"
        target.symlink_to(missing_destination)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 1
        assert target.is_symlink()
        assert os.readlink(target) == str(missing_destination)
        assert not target.exists()
        assert not missing_destination.exists()


class TestRootRefusesForeignOwnedConfigDir:
    """A root render would leave a root-owned 0600 settings.json in another
    user's profile. A test cannot become root, so it supplies the effective uid
    through the script's `--check-config-dir-owner` mode. The root directory is
    owned by root, so it stands in for a config dir that a non-root test user
    does not own. A suite that runs as root chowns a scratch directory to
    another uid instead. A non-root CI run cannot execute the real-entrypoint
    test, so the call-site wiring is pinned only where the suite runs as root."""

    ROOT_UID = "0"
    ANOTHER_USERS_UID = "1000"

    @pytest.fixture
    def directory_not_owned_by_test_user(self, tmp_path: Path) -> Path:
        if os.geteuid() != 0:
            return Path("/")
        foreign_owned_dir = tmp_path / "foreign-owned"
        foreign_owned_dir.mkdir()
        os.chown(foreign_owned_dir, int(self.ANOTHER_USERS_UID), -1)
        return foreign_owned_dir

    @staticmethod
    def _check_owner(euid: str, config_dir: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(_SCRIPT), "--check-config-dir-owner", euid, str(config_dir)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

    def test_root_is_refused_a_config_dir_it_does_not_own(self, directory_not_owned_by_test_user: Path) -> None:
        result = self._check_owner(self.ROOT_UID, directory_not_owned_by_test_user)

        assert result.returncode == 1
        assert "running as root" in result.stderr
        assert f"{directory_not_owned_by_test_user} is not owned by root" in result.stderr
        assert "refusing to render" in result.stderr

    def test_root_is_allowed_a_config_dir_it_owns(self, tmp_path: Path) -> None:
        """Bash `-O` tests the process's effective uid, so a directory the
        test user just created counts as owned by the supplied root uid."""
        owned_dir = tmp_path / "cfg"
        owned_dir.mkdir()

        result = self._check_owner(self.ROOT_UID, owned_dir)

        assert result.returncode == 0, result.stderr
        assert result.stderr == ""

    def test_non_root_is_not_refused_a_config_dir_another_user_owns(self, directory_not_owned_by_test_user: Path) -> None:
        result = self._check_owner(self.ANOTHER_USERS_UID, directory_not_owned_by_test_user)

        assert result.returncode == 0, result.stderr
        assert result.stderr == ""

    @pytest.mark.skipif(
        os.geteuid() != 0,
        reason="chown to another uid needs root, and CI runs non-root, so this runs only where the suite runs as root",
    )
    def test_root_render_of_a_foreign_owned_config_dir_exits_before_any_write(self, tmp_path: Path) -> None:
        """The refusal must precede the overlay chmod, mktemp and mv."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base_file = config_dir / "settings.base.json"
        overlay_file = config_dir / "settings.overlay.json"
        _write_json(base_file, {"permissions": {"deny": ["a"]}})
        _write_json(overlay_file, {"env": {"DISABLE_TELEMETRY": "1"}})
        overlay_file.chmod(0o644)  # any mode other than the 0600 the render's chmod would set
        foreign_uid = int(self.ANOTHER_USERS_UID)
        for owned_path in (config_dir, base_file, overlay_file):
            os.chown(owned_path, foreign_uid, -1)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 1
        assert f"{config_dir} is not owned by root" in result.stderr
        assert "refusing to render" in result.stderr
        assert not (config_dir / "settings.json").exists()
        assert list(config_dir.glob("settings.json.*")) == []
        assert (overlay_file.stat().st_mode & 0o777) == 0o644


class TestOverlayChmodHardening:
    """The overlay chmod runs before the validation checks below it, so
    rejection must not skip the hardening -- see render-settings.sh."""

    def test_overlay_is_chmod_600_after_a_successful_render(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        overlay = config_dir / "settings.overlay.json"
        _write_json(overlay, {"autoMode": {"environment": ["$defaults"]}})
        overlay.chmod(0o644)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert (overlay.stat().st_mode & 0o777) == 0o600

    def test_overlay_is_chmod_600_when_malformed_json_is_rejected(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        overlay = config_dir / "settings.overlay.json"
        overlay.write_text("{not valid json")
        overlay.chmod(0o644)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert (overlay.stat().st_mode & 0o777) == 0o600

    def test_overlay_is_chmod_600_when_disallowed_key_is_rejected(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        overlay = config_dir / "settings.overlay.json"
        _write_json(overlay, {"autoMode": {"environment": ["$defaults"]}, "notAllowed": "x"})
        overlay.chmod(0o644)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert (overlay.stat().st_mode & 0o777) == 0o600

    def test_overlay_is_chmod_600_when_env_name_outside_allowlist_is_rejected(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        overlay = config_dir / "settings.overlay.json"
        _write_json(overlay, {"env": {"PATH": "/x"}})
        overlay.chmod(0o644)

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert (overlay.stat().st_mode & 0o777) == 0o600


class TestChmodPortability:
    """The overlay chmod passes no `--`, so a chmod that rejects every `--` is not tripped."""

    @staticmethod
    def _write_bsd_style_chmod_shim(bin_dir: Path) -> None:
        """A chmod that rejects any literal `--` argument, stricter than BSD
        chmod (which rejects only one after the mode), and otherwise runs the
        real chmod."""
        write_prelude_then_exec_real_shim(
            bin_dir,
            "chmod",
            'for arg in "$@"; do\n'
            '  if [ "$arg" = "--" ]; then\n'
            '    echo "chmod: illegal option -- --" >&2\n'
            "    exit 1\n"
            "  fi\n"
            "done\n",
        )

    def test_bsd_style_chmod_shim_reports_no_warning_and_leaves_mode_600(self, tmp_path: Path) -> None:
        """CI runs Linux, where the real chmod accepts `--`, so this needs a
        fake chmod that rejects it to make the rule enforceable on every push."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        overlay = config_dir / "settings.overlay.json"
        _write_json(overlay, {"autoMode": {"environment": ["$defaults"]}})
        overlay.chmod(0o644)

        fake_bin = tmp_path / "fake-bin"
        self._write_bsd_style_chmod_shim(fake_bin)

        result = _run_script(
            config_dir=config_dir,
            extra_env={"PATH": _path_with_shim_first(fake_bin)},
        )

        assert result.returncode == 0, result.stderr
        assert "could not chmod 600" not in result.stderr
        assert (overlay.stat().st_mode & 0o777) == 0o600


class TestChmodFailureDoesNotAbortRender:
    def test_failing_overlay_chmod_warns_and_still_renders_base_with_overlay(self, tmp_path: Path) -> None:
        """The overlay chmod is hygiene, so its failure must not withhold the base's `permissions.deny` and hooks."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        fake_bin = tmp_path / "fake-bin"
        write_prelude_then_exec_real_shim(fake_bin, "chmod", 'echo "chmod: injected failure" >&2\nexit 1\n')

        result = _run_script(
            config_dir=config_dir,
            extra_env={"PATH": _path_with_shim_first(fake_bin)},
        )

        assert result.returncode == 0, result.stderr
        assert "warning: could not chmod 600" in result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == {
            "otherKey": "base-value",
            "autoMode": {"environment": ["$defaults"]},
        }


class TestMergeFailure:
    def test_failing_merge_call_refuses_and_leaves_a_prior_settings_json(
        self, tmp_path: Path
    ) -> None:
        """The merge call is the only jq call that receives `baseOwned`."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        prior_content = json.dumps({"otherKey": "stale-value"})
        (config_dir / "settings.json").write_text(prior_content)
        fake_bin = tmp_path / "fake-bin"
        write_prelude_then_exec_real_shim(
            fake_bin,
            "jq",
            'for arg in "$@"; do\n  [ "$arg" = "baseOwned" ] && exit 5\ndone\n',
        )

        result = _run_script(
            config_dir=config_dir,
            extra_env={"PATH": _path_with_shim_first(fake_bin)},
        )

        assert result.returncode != 0
        assert "merge of" in result.stderr
        assert "failed" in result.stderr
        assert (config_dir / "settings.json").read_text() == prior_content


class TestRevalidationFailure:
    def test_failing_revalidation_of_the_written_temp_file_refuses_and_leaves_no_temp_file(
        self, tmp_path: Path
    ) -> None:
        """The shim fails only a jq call whose last argument is a `settings.json.<suffix>`
        temp path, the post-write re-parse, so the render reaches that check."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        prior_content = json.dumps({"otherKey": "stale-value"})
        (config_dir / "settings.json").write_text(prior_content)
        fake_bin = tmp_path / "fake-bin"
        write_prelude_then_exec_real_shim(
            fake_bin,
            "jq",
            'last_arg="${@: -1}"\ncase "$last_arg" in */settings.json.*) exit 5 ;; esac\n',
        )

        result = _run_script(
            config_dir=config_dir,
            extra_env={"PATH": _path_with_shim_first(fake_bin)},
        )

        assert result.returncode != 0
        assert "failed re-validation" in result.stderr
        assert (config_dir / "settings.json").read_text() == prior_content
        assert sorted(entry.name for entry in config_dir.iterdir()) == ["settings.base.json", "settings.json"]


class TestDirectoryAtTarget:
    """A directory at $target must not silently absorb the rendered file."""

    def test_directory_at_target_refuses_render_without_moving_file_inside_it(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        target = config_dir / "settings.json"
        target.mkdir()

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        assert "is a directory" in result.stderr
        assert "this render changed" not in result.stderr
        assert target.is_dir()
        assert list(target.iterdir()) == []
        assert sorted(entry.name for entry in config_dir.iterdir()) == [
            "settings.base.json",
            "settings.json",
            "settings.overlay.json",
        ]


class TestWritePathFailures:
    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_unwritable_config_dir_fails_loudly_with_no_partial_settings_json(
        self, tmp_path: Path
    ) -> None:
        """The failure carries render-settings.sh's own diagnostic, not
        mktemp's raw stderr. No settings.json exists yet, so mktemp itself is
        the first step to fail."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        config_dir.chmod(0o500)
        try:
            result = _run_script(config_dir=config_dir)
        finally:
            config_dir.chmod(0o755)

        assert result.returncode != 0
        assert "render-settings.sh:" in result.stderr
        assert not (config_dir / "settings.json").exists()

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_unwritable_config_dir_leaves_a_pre_existing_settings_json_untouched(
        self, tmp_path: Path
    ) -> None:
        """The prior file differs from the render's output, since an
        identical render exits before mktemp."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        prior_content = json.dumps({"otherKey": "stale-value", "theme": "dark"})
        (config_dir / "settings.json").write_text(prior_content)
        config_dir.chmod(0o500)
        try:
            result = _run_script(config_dir=config_dir)
        finally:
            config_dir.chmod(0o755)

        assert result.returncode != 0
        assert "render-settings.sh:" in result.stderr
        assert (config_dir / "settings.json").read_text() == prior_content


    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_failed_write_over_an_unusable_prior_prints_neither_the_warning_nor_the_disclosure(
        self, tmp_path: Path
    ) -> None:
        """The prior-unusable warning and the changed-render disclosure both
        say the render replaced settings.json, so a render that fails before
        the replace must print neither."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        unusable_prior = "{not valid json"
        (config_dir / "settings.json").write_text(unusable_prior)
        config_dir.chmod(0o500)
        try:
            result = _run_script(config_dir=config_dir)
        finally:
            config_dir.chmod(0o755)

        assert result.returncode == 1
        assert "could not create a temp file" in result.stderr
        assert "was not readable as a JSON object" not in result.stderr
        assert "this render changed" not in result.stderr
        assert (config_dir / "settings.json").read_text() == unusable_prior

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_failed_write_over_a_dangling_prior_prints_neither_the_warning_nor_the_disclosure(
        self, tmp_path: Path
    ) -> None:
        """Both notices report a render that landed, so a render that fails
        before the replace must print neither."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        target = config_dir / "settings.json"
        target.symlink_to(config_dir / "no-such-file.json")
        config_dir.chmod(0o500)
        try:
            result = _run_script(config_dir=config_dir)
        finally:
            config_dir.chmod(0o755)

        assert result.returncode == 1
        assert "could not create a temp file" in result.stderr
        assert dangling_settings_symlink_warning(target) not in result.stderr
        assert "this render changed" not in result.stderr
        assert target.is_symlink()
        assert not target.exists()

    def test_landed_replace_exits_zero_when_stderr_cannot_take_the_notices(
        self, tmp_path: Path
    ) -> None:
        """install.sh and ensure-settings-render.sh read a non-zero exit as
        "not rendered", so a closed stderr must not turn a landed replace
        into a failure. The unparseable prior and the overlay make the render
        print both the prior-unusable warning and the disclosure."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        (config_dir / "settings.json").write_text("{not valid json")
        env = dict(os.environ)
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)

        result = run_with_open_stdin(["bash", "-c", '"$0" 2>&-', str(_SCRIPT)], env=env, timeout=15)

        assert result.returncode == 0
        assert json.loads((config_dir / "settings.json").read_text()) == {
            "otherKey": "base-value",
            "autoMode": {"environment": ["$defaults"]},
        }

    def test_landed_replace_over_a_dangling_prior_exits_zero_when_stderr_is_closed(
        self, tmp_path: Path
    ) -> None:
        """The dangling prior and the overlay make the render print both the
        dangling-symlink warning and the disclosure, as in the unparseable-prior
        case above."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})
        target = config_dir / "settings.json"
        target.symlink_to(config_dir / "no-such-file.json")
        env = dict(os.environ)
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)

        result = run_with_open_stdin(["bash", "-c", '"$0" 2>&-', str(_SCRIPT)], env=env, timeout=15)

        assert result.returncode == 0
        assert not target.is_symlink()
        assert json.loads(target.read_text()) == {
            "otherKey": "base-value",
            "autoMode": {"environment": ["$defaults"]},
        }


class TestIdempotency:
    def test_second_render_of_unchanged_inputs_leaves_output_byte_identical(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})

        first = _run_script(config_dir=config_dir)
        assert first.returncode == 0, first.stderr
        first_hash = _sha256(config_dir / "settings.json")

        second = _run_script(config_dir=config_dir)
        assert second.returncode == 0, second.stderr
        second_hash = _sha256(config_dir / "settings.json")

        assert first_hash == second_hash

    def test_unchanged_render_does_not_rewrite_a_regular_settings_json(self, tmp_path: Path) -> None:
        """An identical render exits before the temp-file replace, so the
        file keeps its inode and mtime and an app write cannot be lost to a
        no-op rewrite."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        first = _run_script(config_dir=config_dir)
        assert first.returncode == 0, first.stderr
        os.utime(target, ns=(1_000_000_000, 1_000_000_000))
        inode_before = target.stat().st_ino

        second = _run_script(config_dir=config_dir)

        assert second.returncode == 0, second.stderr
        assert target.stat().st_ino == inode_before
        assert target.stat().st_mtime_ns == 1_000_000_000

    def test_semantically_equal_prior_file_is_left_byte_identical(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        pretty_prior = json.dumps({"otherKey": "base-value"}, indent=4)
        (config_dir / "settings.json").write_text(pretty_prior)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert (config_dir / "settings.json").read_text() == pretty_prior

    def test_changed_render_replaces_the_file(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "new-value"})
        (config_dir / "settings.json").write_text(json.dumps({"otherKey": "old-value"}))

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == {"otherKey": "new-value"}

    def test_changed_render_leaves_settings_json_at_mode_600(self, tmp_path: Path) -> None:
        """The replace installs the mode-600 file `mktemp` creates, so a
        wider prior mode does not carry over."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "new-value"})
        target = config_dir / "settings.json"
        target.write_text(json.dumps({"otherKey": "old-value"}))
        target.chmod(0o644)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads(target.read_text()) == {"otherKey": "new-value"}
        assert stat.S_IMODE(target.stat().st_mode) == 0o600

    def test_unchanged_render_leaves_the_existing_mode_alone(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        first = _run_script(config_dir=config_dir)
        assert first.returncode == 0, first.stderr
        target.chmod(0o644)

        second = _run_script(config_dir=config_dir)

        assert second.returncode == 0, second.stderr
        assert stat.S_IMODE(target.stat().st_mode) == 0o644

    def test_unchanged_render_still_replaces_a_symlink_with_a_regular_file(self, tmp_path: Path) -> None:
        """The skip applies only to a regular file: a symlink whose target
        already holds the rendered content is still replaced, so a later
        write cannot go through it."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        real_file = tmp_path / "real-settings.json"
        _write_json(real_file, {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        target.symlink_to(real_file)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert not target.is_symlink()
        assert json.loads(target.read_text()) == {"otherKey": "base-value"}

    def test_concurrent_renders_of_the_same_inputs_both_succeed_with_the_full_output(
        self, tmp_path: Path
    ) -> None:
        """Both racers write identical bytes, so the content check cannot
        tell an atomic replace from a non-atomic one. A pass is not proof of
        atomicity."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base = {"otherKey": "base-value"}
        _write_json(config_dir / "settings.base.json", base)
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["racer"]}})
        expected = {**base, "autoMode": {"environment": ["racer"]}}

        env = dict(os.environ)
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)
        procs = [
            subprocess.Popen(
                [str(_SCRIPT)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            for _ in range(2)
        ]
        try:
            results = [proc.communicate(timeout=30) for proc in procs]
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()

        for proc, (_, stderr) in zip(procs, results, strict=True):
            assert proc.returncode == 0, stderr

        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered == expected, (
            f"settings.json must hold the full merge output; got {rendered!r}"
        )

    def test_each_render_stages_in_its_own_temp_file_beside_the_target(
        self, tmp_path: Path
    ) -> None:
        """A temp name shared between invocations would let two concurrent
        renders truncate each other's file. The mv shim records the path each
        render stages before the replace, so the check needs no race. The shim
        reads the staged path from `$2`, so it assumes the script calls
        `mv -- <staged> <target>`."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        staged_paths_log = tmp_path / "staged-paths.log"
        fake_bin = tmp_path / "fake-bin"
        write_prelude_then_exec_real_shim(
            fake_bin,
            "mv",
            f'[ -e "$2" ] && printf "%s\\n" "$2" >> "{staged_paths_log}"\n',
        )
        extra_env = {"PATH": _path_with_shim_first(fake_bin)}

        for base_value in ("first-render", "second-render"):
            _write_json(config_dir / "settings.base.json", {"otherKey": base_value})
            result = _run_script(config_dir=config_dir, extra_env=extra_env)
            assert result.returncode == 0, result.stderr

        staged_paths = [Path(line) for line in staged_paths_log.read_text().splitlines()]
        assert len(staged_paths) == 2, f"each render must stage once; got {staged_paths!r}"
        assert staged_paths[0] != staged_paths[1]
        for staged_path in staged_paths:
            assert staged_path.parent == config_dir
            assert staged_path.name.startswith("settings.json.")
            assert not staged_path.exists()
        assert sorted(entry.name for entry in config_dir.iterdir()) == ["settings.base.json", "settings.json"]


class TestThemeTuiPreservation:
    """theme/tui are written directly into the live settings.json by
    Claude Code's /theme and /tui commands, not by base or overlay, so a
    render must carry forward the target's pre-existing values instead of
    discarding them. An instance of rule 3's general fallback, not a
    hardcoded special case."""

    def test_prior_target_theme_and_tui_survive_the_render(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(
            config_dir / "settings.json",
            {"theme": "dark", "tui": True, "otherKey": "stale-value"},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered == {"otherKey": "base-value", "theme": "dark", "tui": True}

    def test_prior_target_theme_and_tui_are_not_overridden_by_unrelated_base_changes(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "new-base-value"})
        _write_json(
            config_dir / "settings.json",
            {"theme": "light", "tui": False, "otherKey": "old-base-value"},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["theme"] == "light"
        assert rendered["tui"] is False
        assert rendered["otherKey"] == "new-base-value"

    def test_no_prior_target_renders_without_theme_or_tui_keys(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert "theme" not in rendered
        assert "tui" not in rendered

    def test_prior_target_without_theme_or_tui_keys_renders_without_them(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.json", {"otherKey": "stale-value"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert "theme" not in rendered
        assert "tui" not in rendered

    def test_prior_target_null_theme_is_omitted_while_tui_survives(self, tmp_path: Path) -> None:
        """A null-valued carried key is treated as absent. This holds for
        every top-level key rule 3 might carry forward, theme and tui
        included."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(
            config_dir / "settings.json",
            {"theme": None, "tui": "fullscreen", "otherKey": "stale-value"},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert "theme" not in rendered
        assert rendered["tui"] == "fullscreen"

    def test_prior_target_with_only_theme_set_renders_without_a_tui_key(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(config_dir / "settings.json", {"theme": "solarized"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["theme"] == "solarized"
        assert "tui" not in rendered

    def test_malformed_prior_target_is_tolerated_not_treated_as_a_render_failure(
        self, tmp_path: Path
    ) -> None:
        """A corrupted prior file means nothing to carry forward. It must
        not block producing a good new one."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        (config_dir / "settings.json").write_text('{not valid json, "prior-content-marker"')

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered == {"otherKey": "base-value"}
        assert "was not readable as a JSON object" in result.stderr
        assert "prior-content-marker" not in result.stderr

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_unreadable_prior_target_warns_that_it_was_replaced_without_carry_forward(
        self, tmp_path: Path
    ) -> None:
        """A prior file the render cannot read self-heals to base, and the
        warning is the only trace that its carried keys were not preserved."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        _write_json(target, {"enabledPlugins": {"example@market": True}})
        target.chmod(0o000)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "was not readable as a JSON object" in result.stderr
        assert str(target) in result.stderr
        assert json.loads(target.read_text()) == {"otherKey": "base-value"}

    @pytest.mark.parametrize(
        "unusable_prior_text",
        ["", "   \n\t\n", "null", "[]", '"x"', "42", "true", '{"a": 1} {"b": 2}'],
        ids=["zero-byte", "whitespace-only", "null", "array", "string", "number", "bool", "two-values"],
    )
    def test_empty_or_non_object_prior_target_renders_as_no_prior_state(
        self, tmp_path: Path, unusable_prior_text: str
    ) -> None:
        """A zero-byte file (a truncated write) or a non-object JSON value
        carries nothing forward, and must not block the render that would
        repair it."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        (config_dir / "settings.json").write_text(unusable_prior_text)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == {"otherKey": "base-value"}
        assert "was not readable as a JSON object" in result.stderr

    def test_empty_base_render_still_repairs_a_non_object_prior_target(self, tmp_path: Path) -> None:
        """With an empty-object base, the render's output equals the
        fallback no-prior-state value, so only the prior-is-an-object check
        keeps the skip-write from leaving a garbage file in place."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {})
        (config_dir / "settings.json").write_text("[]")

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == {}

    def test_dangling_symlink_prior_target_is_tolerated_and_replaced_with_a_regular_file(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        target = config_dir / "settings.json"
        target.symlink_to(tmp_path / "does-not-exist.json")

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert not target.is_symlink()
        rendered = json.loads(target.read_text())
        assert rendered == {"otherKey": "base-value"}

    def test_repeated_renders_with_unchanged_theme_and_tui_stay_byte_identical(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(
            config_dir / "settings.json",
            {"theme": "dark", "tui": True, "otherKey": "stale-value"},
        )

        first = _run_script(config_dir=config_dir)
        assert first.returncode == 0, first.stderr
        first_hash = _sha256(config_dir / "settings.json")

        second = _run_script(config_dir=config_dir)
        assert second.returncode == 0, second.stderr
        second_hash = _sha256(config_dir / "settings.json")

        assert first_hash == second_hash


class TestOverlaySymlinkIsFollowed:
    def test_symlinked_overlay_to_a_valid_file_is_rendered_and_stays_a_symlink(
        self, tmp_path: Path
    ) -> None:
        """Only an overlay link that does not resolve is refused; a link to a
        valid overlay elsewhere renders like a regular file, and the render
        leaves the link in place."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        real_overlay = tmp_path / "elsewhere" / "real-overlay.json"
        real_overlay.parent.mkdir()
        _write_json(real_overlay, {"autoMode": {"environment": ["$defaults", "linked-entry"]}})
        overlay_link = config_dir / "settings.overlay.json"
        overlay_link.symlink_to(real_overlay)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["autoMode"] == {"environment": ["$defaults", "linked-entry"]}
        assert overlay_link.is_symlink()
        assert overlay_link.resolve() == real_overlay.resolve()


class TestSymlinkWriteThroughRefusal:
    def test_target_symlink_is_replaced_not_written_through(self, tmp_path: Path) -> None:
        """The critical write-safety case: if settings.json is still a
        symlink into some other file when the render runs, the render must
        replace the symlink itself -- never write through it. The canary
        file's own "canary" key is an unclaimed top-level key, so it
        carries forward under rule 3 like any other prior-render key --
        that is designed behavior, not a leak."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})

        canary = tmp_path / "canary.json"
        canary_original_content = json.dumps({"canary": "untouched"})
        canary.write_text(canary_original_content)
        target = config_dir / "settings.json"
        target.symlink_to(canary)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert canary.read_text() == canary_original_content
        assert not target.is_symlink()
        assert json.loads(target.read_text()) == {
            "otherKey": "base-value",
            "canary": "untouched",
        }


class TestShallowCarryForward:
    """Cases covering carry-forward rules 1-3."""

    def test_base_owned_key_wins_over_prior_files_value(self, tmp_path: Path) -> None:
        """Rule 1: a key base sets wins over whatever the prior render had."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"deny": ["current"]}})
        _write_json(config_dir / "settings.json", {"permissions": {"deny": ["stale"]}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["permissions"] == {"deny": ["current"]}

    def test_nested_key_removed_from_base_does_not_survive_from_prior_file(
        self, tmp_path: Path
    ) -> None:
        """Rule 1, the deep-merge resurrection guard: a nested path present
        in the prior render but absent from base's current permissions
        object must not survive -- top-level-only merging, never jq `*`."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"deny": ["a"]}})
        _write_json(
            config_dir / "settings.json",
            {"permissions": {"deny": ["a", "b", "old-removed-hook-path"]}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["permissions"] == {"deny": ["a"]}

    @pytest.mark.parametrize(
        ("overlay_allowed_key", "prior_value"),
        [
            ("autoMode", {"environment": ["$defaults"]}),
            ("env", {"DISABLE_TELEMETRY": "1"}),
            ("skillListingBudgetFraction", 0.2),
        ],
    )
    def test_overlay_allowed_key_absent_from_overlay_stays_absent(
        self, tmp_path: Path, overlay_allowed_key: str, prior_value: object
    ) -> None:
        """Rule 2: deleting an overlay-allowed key from the overlay (the
        prescribed way to disable it) must actually take effect on the next
        render, not resurrect the prior render's value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.json",
            {overlay_allowed_key: prior_value, "otherKey": "v"},
        )
        # No settings.overlay.json this render.

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert overlay_allowed_key not in rendered

    def test_unclaimed_top_level_key_carries_forward(self, tmp_path: Path) -> None:
        """Rule 3, the general fallback: model, once absent from both base
        and overlay, needs no key-specific case -- it carries forward
        exactly like any other unclaimed top-level key."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {"model": "opus", "otherKey": "v"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["model"] == "opus"

    @pytest.mark.parametrize("plugin_key", ["enabledPlugins", "extraKnownMarketplaces"])
    def test_plugin_keys_base_does_not_define_carry_forward(self, tmp_path: Path, plugin_key: str) -> None:
        """register-marketplace.sh reads these keys from the rendered file, so
        they must survive a render rather than be treated as base-owned."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {plugin_key: {"example": True}, "otherKey": "v"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text())[plugin_key] == {"example": True}

    def test_theme_and_tui_carry_forward_under_rule_3(self, tmp_path: Path) -> None:
        """Rule 3: theme and tui carry forward like any other unclaimed key.
        See TestThemeTuiPreservation for the full theme/tui suite."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {"theme": "dark", "tui": True, "otherKey": "v"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["theme"] == "dark"
        assert rendered["tui"] is True

    def test_model_and_effort_keys_written_by_the_app_carry_forward_when_overlay_sets_neither(
        self, tmp_path: Path
    ) -> None:
        """Rule 3 carries the keys /model and /effort write."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "1"}})
        _write_json(
            config_dir / "settings.json",
            {
                "model": "opus",
                "modelSettings": {"claude-opus-5-5": {"effortLevel": "xhigh"}},
                "otherKey": "v",
            },
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["model"] == "opus"
        assert rendered["modelSettings"] == {"claude-opus-5-5": {"effortLevel": "xhigh"}}


class TestEnvCarryForward:
    def test_prior_env_name_outside_the_allowlist_survives_the_render(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "env": {"HTTPS_PROXY": "http://proxy.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["env"] == {"HTTPS_PROXY": "http://proxy.example"}
        assert result.stderr == ""

    def test_allowlisted_prior_name_the_overlay_does_not_set_is_dropped_beside_a_carried_one(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "env": {"ANTHROPIC_MODEL": "old-pin", "HTTPS_PROXY": "http://proxy.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["env"] == {"HTTPS_PROXY": "http://proxy.example"}
        assert "dropped env keys: env.ANTHROPIC_MODEL" in result.stderr

    def test_overlay_value_wins_over_the_prior_value_and_merges_with_carried_names(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "from-overlay"}})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "env": {"DISABLE_TELEMETRY": "from-prior", "HTTPS_PROXY": "http://proxy.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["env"] == {"DISABLE_TELEMETRY": "from-overlay", "HTTPS_PROXY": "http://proxy.example"}

    def test_disclosure_names_a_carried_env_name_without_its_value(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "new"})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "old", "env": {"HTTPS_PROXY": "http://value-never-printed.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "carried forward env keys: env.HTTPS_PROXY" in result.stderr
        assert "value-never-printed" not in result.stderr

    @pytest.mark.parametrize(
        "prior_env",
        [{"HTTPS_PROXY": None}, "not-an-object", ["HTTPS_PROXY"]],
        ids=["null-value", "string-env", "array-env"],
    )
    def test_prior_env_holding_nothing_to_carry_renders_without_env(self, tmp_path: Path, prior_env: object) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {"otherKey": "v", "env": prior_env})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == {"otherKey": "v"}


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    keys = [key for key, _ in pairs]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    assert not duplicates, f"duplicate JSON keys: {duplicates}"
    return dict(pairs)


class TestBaseFileShape:
    def test_base_file_has_no_duplicate_keys_at_any_depth(self) -> None:
        """json.load keeps only the last of two same-named keys, so a duplicate
        silently drops the first block's entries from the rendered file."""
        json.loads(SETTINGS_BASE_JSON.read_text(), object_pairs_hook=_reject_duplicate_keys)

    @pytest.mark.parametrize(
        "text",
        [
            '{"a": 1, "a": 2}',
            '{"outer": {"a": 1, "a": 2}}',
            '{"outer": [{"x": 1}, {"a": 1, "a": 2}]}',
        ],
        ids=["top-level", "nested-object", "object-in-list"],
    )
    def test_duplicate_key_helper_rejects_a_duplicate_at_every_depth(self, text: str) -> None:
        with pytest.raises(AssertionError, match="duplicate JSON keys"):
            json.loads(text, object_pairs_hook=_reject_duplicate_keys)

    def test_duplicate_key_helper_accepts_a_repeated_array_value(self) -> None:
        json.loads('{"a": [1, 1], "b": 1}', object_pairs_hook=_reject_duplicate_keys)


class TestBaseOverlayDisjointness:
    """Regression guard: git merge-tree's auto-merge can silently land one
    of the overlay's allowed keys into base with no conflict marker."""

    def test_base_top_level_keys_disjoint_from_overlay_allowed_keys(self) -> None:
        base_keys = set(json.loads(SETTINGS_BASE_JSON.read_text()).keys())
        overlap = base_keys & OVERLAY_ALLOWED_TOP_LEVEL_KEYS
        assert overlap == set(), f"settings.base.json sets overlay-allowed key(s): {overlap}"


# The real base's top-level keys that are deliberately not base-owned: if base
# drops one, the live file's value carries forward instead of being removed.
# A new base key must be added here or to render-settings.sh's base-owned set,
# so the choice is made on purpose.
BASE_KEYS_DELIBERATELY_NOT_BASE_OWNED = {
    "attribution",
    "disableArtifact",
    "disableWorkflows",
    "syncClaudeAiSkills",
}


class TestBaseOwnedKeysBinding:
    """render-settings.sh's base-owned key set, bound to the real base file."""

    def test_base_owned_keys_not_defined_by_the_real_base_are_exactly_the_expected_set(self) -> None:
        """A base-owned key that base does not define is deleted on every
        render, so none may be listed: the expected set is empty."""
        base_keys = set(json.loads(SETTINGS_BASE_JSON.read_text()))
        undefined_but_owned = set(_print_mode_json_from_render_settings("--print-base-owned-keys")) - base_keys
        assert undefined_but_owned == set()

    def test_every_real_base_key_is_base_owned_or_deliberately_carried_forward(self) -> None:
        base_keys = set(json.loads(SETTINGS_BASE_JSON.read_text()))
        base_owned = set(_print_mode_json_from_render_settings("--print-base-owned-keys"))
        assert base_keys - base_owned == BASE_KEYS_DELIBERATELY_NOT_BASE_OWNED

    def test_real_bases_default_mode_is_absent_or_one_the_overlay_may_set(self) -> None:
        """The render checks `permissions.defaultMode` against the accepted set
        for the overlay only, so a base value passes through unvalidated and
        reaches every stow consumer. Written out independently of the script."""
        base_permissions = json.loads(SETTINGS_BASE_JSON.read_text()).get("permissions", {})
        assert base_permissions.get("defaultMode", "default") in {"default", "plan"}

    def test_real_base_renders_to_itself_with_no_overlay_and_no_prior_file(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        real_base = json.loads(SETTINGS_BASE_JSON.read_text())

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == real_base

    def test_real_base_floor_survives_a_prior_file_that_tampered_with_it(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        real_base = json.loads(SETTINGS_BASE_JSON.read_text())
        _write_json(
            config_dir / "settings.json",
            {"permissions": {"deny": []}, "hooks": {}, "statusLine": {"type": "none"}, "theme": "dark"},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        for floor_key in ("permissions", "hooks", "statusLine", "skillOverrides"):
            assert rendered[floor_key] == real_base[floor_key], floor_key
        assert rendered["theme"] == "dark"

    def test_base_owned_key_absent_from_base_is_dropped_and_named_not_carried(self, tmp_path: Path) -> None:
        """A base-owned key never comes from the prior file, even when base
        no longer defines it, and the drop is announced."""
        for base_owned_key in _print_mode_json_from_render_settings("--print-base-owned-keys"):
            config_dir = tmp_path / f"cfg-{base_owned_key}"
            config_dir.mkdir()
            _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
            _write_json(config_dir / "settings.json", {"otherKey": "v", base_owned_key: "stale"})

            result = _run_script(config_dir=config_dir)

            assert result.returncode == 0, result.stderr
            assert base_owned_key not in json.loads((config_dir / "settings.json").read_text())
            assert f"dropped top-level keys: {base_owned_key}" in result.stderr


class TestGeneratedFilesAreGitignored:
    """The render's settings.json.* temp file and the overlay (which can hold env
    values) can sit inside the stow package directory, so neither may be
    stageable from there."""

    @pytest.mark.parametrize(
        "ignored_path",
        [
            "claude/.claude/settings.json.AbC123",
            "claude/.claude/settings.overlay.json",
        ],
    )
    def test_generated_file_in_the_package_directory_is_ignored(self, ignored_path: str) -> None:
        result = subprocess.run(
            ["git", "-C", str(_REPO_ROOT), "check-ignore", "-q", ignored_path],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        assert result.returncode == 0, f"{ignored_path} is not gitignored: {result.stderr}"

    def test_tracked_base_file_is_not_ignored(self) -> None:
        # --no-index: without it, check-ignore never reports a tracked path, so
        # this case could not fail whatever .gitignore says.
        result = subprocess.run(
            ["git", "-C", str(_REPO_ROOT), "check-ignore", "-q", "--no-index", "claude/.claude/settings.base.json"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        assert result.returncode == 1


class TestBaseOverlayDisjointnessAtRuntime:
    # Base env names are unconstrained: the script never validates base env.
    _OVERLAY_ALLOWED_KEY_VALUES = {
        "autoMode": {"environment": ["$defaults", "base-only-entry"]},
        "env": {"DISABLE_TELEMETRY": "base-env-sentinel-value"},
        "skillListingBudgetFraction": 0.2,
    }
    # Base string values a refusal must not echo to stderr.
    _BASE_VALUE_SENTINELS = ("base-only-entry", "base-env-sentinel-value")
    # The env name must be on OVERLAY_ENV_ALLOWED_NAMES_JSON, or the overlay is
    # refused on that separate ground.
    _OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES = {
        "autoMode": {"environment": ["$defaults"]},
        "env": {"DISABLE_TELEMETRY": "1"},
        "skillListingBudgetFraction": 0.4,
    }

    def _assert_refused_naming_only(
        self, result: subprocess.CompletedProcess, config_dir: Path, offending: str
    ) -> None:
        assert result.returncode != 0
        _assert_base_leak_refusal_lists_only(
            result.stderr, overlay_file=config_dir / "settings.overlay.json", offending=offending
        )
        for base_value_sentinel in self._BASE_VALUE_SENTINELS:
            assert base_value_sentinel not in result.stderr
        assert not (config_dir / "settings.json").exists()

    def test_base_value_sentinels_are_values_the_fixtures_write_into_base(self) -> None:
        """A sentinel absent from the base fixtures would make the stderr
        absence check in _assert_refused_naming_only pass vacuously."""
        base_fixture_text = json.dumps(self._OVERLAY_ALLOWED_KEY_VALUES)

        for base_value_sentinel in self._BASE_VALUE_SENTINELS:
            assert base_value_sentinel in base_fixture_text

    def test_overlay_allowed_keys_match_the_scripts_own_list(self) -> None:
        """A key added to the script fails here, so the parametrized cases and
        _OVERLAY_ALLOWED_KEY_VALUES must be extended with it."""
        script_keys = _print_mode_json_from_render_settings("--print-overlay-allowed-keys")

        assert len(script_keys) == len(set(script_keys)), f"duplicate overlay-allowed keys: {script_keys}"
        assert set(script_keys) == OVERLAY_ALLOWED_TOP_LEVEL_KEYS

    def test_base_owned_and_overlay_allowed_keys_are_disjoint(self) -> None:
        """The guard reads the raw overlay but the merge strips base-owned keys
        from it, so a key in both sets would pass the guard and then render
        base's value."""
        base_owned = set(_print_mode_json_from_render_settings("--print-base-owned-keys"))
        overlay_allowed = set(_print_mode_json_from_render_settings("--print-overlay-allowed-keys"))
        overlap = base_owned & overlay_allowed

        assert overlap == set(), f"keys both base-owned and overlay-allowed: {overlap}"

    @pytest.mark.parametrize("overlay_key", sorted(OVERLAY_ALLOWED_TOP_LEVEL_KEYS))
    def test_base_key_overridden_by_matching_overlay_key_is_accepted(
        self, tmp_path: Path, overlay_key: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {overlay_key: self._OVERLAY_ALLOWED_KEY_VALUES[overlay_key]},
        )
        override_value = self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES[overlay_key]
        _write_json(config_dir / "settings.overlay.json", {overlay_key: override_value})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered[overlay_key] == override_value

    @pytest.mark.parametrize("overlay_key", sorted(OVERLAY_ALLOWED_TOP_LEVEL_KEYS))
    def test_base_key_with_no_overlay_file_is_refused(
        self, tmp_path: Path, overlay_key: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {overlay_key: self._OVERLAY_ALLOWED_KEY_VALUES[overlay_key]},
        )

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending=overlay_key)

    @pytest.mark.parametrize("overlay_key", sorted(OVERLAY_ALLOWED_TOP_LEVEL_KEYS))
    def test_base_key_with_overlay_present_but_not_overriding_it_is_refused(
        self, tmp_path: Path, overlay_key: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {overlay_key: self._OVERLAY_ALLOWED_KEY_VALUES[overlay_key]},
        )
        _write_json(config_dir / "settings.overlay.json", {})

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending=overlay_key)

    @pytest.mark.parametrize(
        "overlay_key, vacuous_value",
        [
            ("autoMode", {}),
            ("env", {}),
        ],
        ids=[
            "autoMode-empty-object",
            "env-empty-object",
        ],
    )
    def test_overlay_key_present_with_a_vacuous_value_still_counts_as_an_override(
        self, tmp_path: Path, overlay_key: str, vacuous_value: object
    ) -> None:
        """Any overlay value that passes type validation, including {}, counts
        as an override, because jq's top-level `+` fully replaces base's value.
        A null overlay value is refused upstream (`_OVERLAY_REFUSAL_FIXTURES`),
        so it has no case here."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {overlay_key: self._OVERLAY_ALLOWED_KEY_VALUES[overlay_key]},
        )
        _write_json(config_dir / "settings.overlay.json", {overlay_key: vacuous_value})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered[overlay_key] == vacuous_value

    def test_two_base_set_keys_partially_overridden_names_only_the_unoverridden_one(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {
                "autoMode": self._OVERLAY_ALLOWED_KEY_VALUES["autoMode"],
                "env": self._OVERLAY_ALLOWED_KEY_VALUES["env"],
            },
        )
        _write_json(
            config_dir / "settings.overlay.json",
            {"autoMode": self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES["autoMode"]},
        )

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending="env")

    def test_several_unoverridden_base_keys_are_listed_comma_joined_in_sorted_order(
        self, tmp_path: Path
    ) -> None:
        """The expected order differs from base's file order, so a guard that
        lists keys in base's insertion order (`keys_unsorted`) fails."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {
                key: self._OVERLAY_ALLOWED_KEY_VALUES[key]
                for key in ("skillListingBudgetFraction", "env", "autoMode")
            },
        )
        _write_json(
            config_dir / "settings.overlay.json",
            {"env": self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES["env"]},
        )

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending="autoMode, skillListingBudgetFraction")

    @pytest.mark.parametrize("overlay_key", sorted(OVERLAY_ALLOWED_TOP_LEVEL_KEYS))
    def test_real_base_plus_a_leaked_overlay_key_is_refused(self, tmp_path: Path, overlay_key: str) -> None:
        """A textual git merge of two branches that each add a key can land an
        overlay-owned key in the real base file."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        real_base = json.loads(SETTINGS_BASE_JSON.read_text())
        assert overlay_key not in real_base
        _write_json(
            config_dir / "settings.base.json",
            {**real_base, overlay_key: self._OVERLAY_ALLOWED_KEY_VALUES[overlay_key]},
        )

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending=overlay_key)

    def test_overlay_allowed_key_names_nested_inside_a_base_owned_key_are_not_a_leak(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base = {"permissions": {"deny": ["Bash(sudo *)"], **self._OVERLAY_ALLOWED_KEY_VALUES}}
        _write_json(config_dir / "settings.base.json", base)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == base

    def test_two_base_set_keys_both_overridden_is_accepted_with_overlay_values(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {
                "autoMode": self._OVERLAY_ALLOWED_KEY_VALUES["autoMode"],
                "env": self._OVERLAY_ALLOWED_KEY_VALUES["env"],
            },
        )
        _write_json(
            config_dir / "settings.overlay.json",
            {
                "autoMode": self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES["autoMode"],
                "env": self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES["env"],
            },
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["autoMode"] == self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES["autoMode"]
        assert rendered["env"] == self._OVERLAY_ALLOWED_KEY_OVERRIDE_VALUES["env"]

    @pytest.mark.parametrize("overlay_key", sorted(OVERLAY_ALLOWED_TOP_LEVEL_KEYS))
    def test_base_key_set_to_null_with_no_overlay_override_is_refused(
        self, tmp_path: Path, overlay_key: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {overlay_key: None})

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending=overlay_key)

    def test_zero_valued_base_skill_listing_budget_fraction_is_refused(self, tmp_path: Path) -> None:
        """The guard decides on whether base sets the key, never on its value, so 0 is refused like any other."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"skillListingBudgetFraction": 0})

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending="skillListingBudgetFraction")

    @pytest.mark.parametrize("overlay_key", ["autoMode", "env"])
    def test_empty_base_block_with_no_overlay_file_is_refused(self, tmp_path: Path, overlay_key: str) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {overlay_key: {}})

        result = _run_script(config_dir=config_dir)

        self._assert_refused_naming_only(result, config_dir, offending=overlay_key)

    def test_base_key_that_only_overlaps_an_overlay_allowed_name_is_not_a_leak(self, tmp_path: Path) -> None:
        """`envFile` and `autoModeNotes` contain an allowed name; `nv` and `Mode`
        are fragments of one. Substring matching in either direction flags them."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base = {"envFile": "base-value", "autoModeNotes": "base-value", "nv": "base-value", "Mode": "base-value"}
        _write_json(config_dir / "settings.base.json", base)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "overlay-owned key(s)" not in result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == base

    def test_base_default_mode_with_no_overlay_file_passes_through(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        base = {"permissions": {"deny": ["a"], "defaultMode": "plan"}}
        _write_json(config_dir / "settings.base.json", base)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["permissions"]["defaultMode"] == "plan"


class TestBaseLeakGuardFailsClosed:
    @staticmethod
    def _write_failing_null_input_jq_shim(bin_dir: Path, *, also_fail_diagnostic_call: bool) -> None:
        """Exits 5 (a jq runtime error) for the guard's call, the only one
        passing both `-n` and `-e`. With `also_fail_diagnostic_call` it fails
        every null-input call, which adds the offender-listing call (`-rn`)."""
        null_input_flags = "-n|-rn" if also_fail_diagnostic_call else "-n"
        failing_call_condition = (
            '[ "$null_input" = 1 ]'
            if also_fail_diagnostic_call
            else '[ "$null_input" = 1 ] && [ "$exit_status" = 1 ]'
        )
        write_prelude_then_exec_real_shim(
            bin_dir,
            "jq",
            "null_input=0\n"
            "exit_status=0\n"
            'for arg in "$@"; do\n'
            '  case "$arg" in\n'
            f"    {null_input_flags}) null_input=1 ;;\n"
            "    -e) exit_status=1 ;;\n"
            "  esac\n"
            "done\n"
            f"{failing_call_condition} && exit 5\n",
        )

    def _render_leak_free_base_under_shim(
        self, tmp_path: Path, *, also_fail_diagnostic_call: bool
    ) -> tuple[subprocess.CompletedProcess, Path]:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        control_result = _run_script(config_dir=config_dir)
        assert control_result.returncode == 0, control_result.stderr
        (config_dir / "settings.json").unlink()
        fake_bin = tmp_path / "fake-bin"
        self._write_failing_null_input_jq_shim(fake_bin, also_fail_diagnostic_call=also_fail_diagnostic_call)

        result = _run_script(
            config_dir=config_dir,
            extra_env={"PATH": _path_with_shim_first(fake_bin)},
        )
        return result, config_dir

    def test_jq_error_in_the_guard_refuses_a_base_that_leaks_nothing(self, tmp_path: Path) -> None:
        result, config_dir = self._render_leak_free_base_under_shim(tmp_path, also_fail_diagnostic_call=False)

        assert result.returncode != 0
        assert "overlay-owned key(s)" in result.stderr, result.stderr
        assert not (config_dir / "settings.json").exists()

    def test_jq_error_in_the_offender_listing_names_jq_as_unavailable(self, tmp_path: Path) -> None:
        result, config_dir = self._render_leak_free_base_under_shim(tmp_path, also_fail_diagnostic_call=True)

        assert result.returncode != 0
        assert "overlay-owned key(s)" in result.stderr, result.stderr
        assert "<unavailable: jq error>" in result.stderr
        assert not (config_dir / "settings.json").exists()


class TestEnabledKeyDeletion:
    """enabled is outside the overlay allowlist, so an overlay carrying it is
    refused like any other unrecognized key."""

    def test_enabled_false_is_refused_as_an_unrecognized_key(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "base-value"})
        _write_json(
            config_dir / "settings.overlay.json",
            {"enabled": False, "skillListingBudgetFraction": 0.5},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode != 0
        _assert_refusal_lists_only(result.stderr, offending="enabled")
        assert not (config_dir / "settings.json").exists()


class TestStderrDisclosure:
    """The stderr-disclosure contract: change-triggered, and no env value ever
    printed. Env keys and top-level keys are named by key only; dropped
    permissions entries print their rule text, which is what lets a user
    recover a dropped rule."""

    def test_no_change_produces_no_disclosure_line(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": {"environment": ["$defaults"]}})

        first = _run_script(config_dir=config_dir)
        assert first.returncode == 0, first.stderr

        second = _run_script(config_dir=config_dir)
        assert second.returncode == 0, second.stderr
        assert "this render changed settings.json" not in second.stderr

    def test_disclosure_names_carried_forward_top_level_keys(self, tmp_path: Path) -> None:
        """A prior top-level key that neither base nor the overlay defines is named."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v1"})
        _write_json(config_dir / "settings.json", {"theme": "dark", "otherKey": "v0"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "this render changed settings.json" in result.stderr
        assert "carried forward top-level keys: theme" in result.stderr

    def test_disclosure_names_newly_applied_overlay_env_keys_by_dotted_path(
        self, tmp_path: Path
    ) -> None:
        """An overlay env key new to the render is named as `env.<NAME>`."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "https://x"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "env.DISABLE_TELEMETRY" in result.stderr

    def test_disclosure_names_overlay_set_default_mode(self, tmp_path: Path) -> None:
        """An overlay-set `permissions.defaultMode` is named with its value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"permissions": {"defaultMode": "plan"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "permissions.defaultMode=plan" in result.stderr

    @pytest.mark.parametrize(
        "prior_render",
        [
            {"otherKey": "v"},
            {"otherKey": "v", "autoMode": {"environment": ["$defaults"]}},
        ],
        ids=["applied-with-no-prior-value", "changed-from-a-different-prior-value"],
    )
    def test_overlay_auto_mode_is_named_without_its_value(
        self, tmp_path: Path, prior_render: dict
    ) -> None:
        """autoMode's value is free-form text, so the disclosure names the key
        and never the value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", prior_render)
        _write_json(
            config_dir / "settings.overlay.json",
            {"autoMode": {"environment": ["$defaults", "internal-host-marker"]}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "overlay keys applied or changed: autoMode" in result.stderr
        assert "internal-host-marker" not in result.stderr

    def test_disclosure_names_a_carried_forward_key_and_a_new_overlay_env_key_together(
        self, tmp_path: Path
    ) -> None:
        """A newly added overlay env key is named even when a top-level key is
        carried forward in the same render."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "https://x"}})
        _write_json(config_dir / "settings.json", {"theme": "dark", "otherKey": "v"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "carried forward top-level keys: theme" in result.stderr
        assert "env.DISABLE_TELEMETRY" in result.stderr

    def test_env_value_never_appears_in_disclosure_only_the_dotted_path_does(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.overlay.json",
            {"env": {"DISABLE_TELEMETRY": "https://secret-marker.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "env.DISABLE_TELEMETRY" in result.stderr
        assert "secret-marker.example" not in result.stderr

    def test_changed_overlay_env_value_names_the_key_but_not_either_value(self, tmp_path: Path) -> None:
        """The redirect shape: a key already in the prior render whose value
        the overlay now changes."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.overlay.json",
            {"env": {"DISABLE_TELEMETRY": "https://new-marker.example"}},
        )
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "env": {"DISABLE_TELEMETRY": "https://old-marker.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "overlay env keys applied or changed: env.DISABLE_TELEMETRY" in result.stderr
        assert "new-marker.example" not in result.stderr
        assert "old-marker.example" not in result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered["env"] == {"DISABLE_TELEMETRY": "https://new-marker.example"}

    def test_unchanged_overlay_env_value_is_not_named_when_another_key_changes(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "new"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "https://same.example"}})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "old", "env": {"DISABLE_TELEMETRY": "https://same.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text())["otherKey"] == "new"
        assert "env." not in result.stderr

    def test_unchanged_overlay_auto_mode_is_not_named_when_another_key_changes(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        same_auto_mode = {"environment": ["$defaults", "unchanged-marker"]}
        _write_json(config_dir / "settings.base.json", {"otherKey": "new"})
        _write_json(config_dir / "settings.overlay.json", {"autoMode": same_auto_mode})
        _write_json(config_dir / "settings.json", {"otherKey": "old", "autoMode": same_auto_mode})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text())["otherKey"] == "new"
        assert "overlay keys applied or changed" not in result.stderr

    def test_dropped_top_level_key_is_named_without_its_value(self, tmp_path: Path) -> None:
        """Rule 2: the overlay no longer carries autoMode, so the prior render's
        autoMode is dropped. The drop is named by key, never by value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "autoMode": {"environment": ["dropped-marker"]}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "dropped top-level keys: autoMode" in result.stderr
        assert "dropped-marker" not in result.stderr

    def test_dropped_permissions_entries_are_named(self, tmp_path: Path) -> None:
        """Rule 1 replaces permissions wholesale, so a user-added entry in the
        live file is dropped, including a tightening deny entry, and the drop
        is announced."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(
            config_dir / "settings.base.json",
            {"permissions": {"deny": ["Bash(sudo *)"], "allow": ["Read"]}},
        )
        _write_json(
            config_dir / "settings.json",
            {
                "permissions": {
                    "deny": ["Bash(sudo *)", "Bash(user-added-deny)"],
                    "allow": ["Read", "Bash(user-added-allow)"],
                    "defaultMode": "acceptEdits",
                }
            },
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert 'permissions.deny["Bash(user-added-deny)"]' in result.stderr
        assert 'permissions.allow["Bash(user-added-allow)"]' in result.stderr
        assert "permissions.defaultMode" in result.stderr
        assert "acceptEdits" not in result.stderr
        assert 'permissions.deny["Bash(sudo *)"]' not in result.stderr

    def test_dropped_permissions_array_entries_are_named_when_base_has_no_such_field(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"deny": ["a"]}})
        _write_json(config_dir / "settings.json", {"permissions": {"deny": ["a"], "ask": ["Edit"]}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert 'permissions.ask["Edit"]' in result.stderr

    def test_removing_an_overlay_model_pin_drops_it_and_names_the_key_without_its_value(
        self, tmp_path: Path
    ) -> None:
        """A pin deleted from the overlay is not carried forward from the
        prior render, and the drop is named by key, never by value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "1"}})
        _write_json(
            config_dir / "settings.json",
            {
                "otherKey": "v",
                "env": {"DISABLE_TELEMETRY": "1", "ANTHROPIC_MODEL": "pin-marker"},
            },
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text())["env"] == {"DISABLE_TELEMETRY": "1"}
        assert "dropped env keys: env.ANTHROPIC_MODEL" in result.stderr
        assert "pin-marker" not in result.stderr

    def test_dropped_env_key_is_named_next_to_a_newly_applied_overlay_env_key(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_ERROR_REPORTING": "1"}})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "env": {"DISABLE_TELEMETRY": "1"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "dropped env keys: env.DISABLE_TELEMETRY" in result.stderr
        assert "overlay env keys applied or changed: env.DISABLE_ERROR_REPORTING" in result.stderr

    def test_env_keys_the_render_keeps_are_not_named_as_dropped(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "new"})
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "https://same.example"}})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "old", "env": {"DISABLE_TELEMETRY": "https://same.example"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "dropped env keys" not in result.stderr

    def test_a_wholly_dropped_env_object_names_each_key_and_not_env_itself(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "env": {"DISABLE_TELEMETRY": "first-marker", "ANTHROPIC_MODEL": "second-marker"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "dropped env keys: env.ANTHROPIC_MODEL, env.DISABLE_TELEMETRY" in result.stderr
        assert "dropped top-level keys" not in result.stderr
        assert "first-marker" not in result.stderr
        assert "second-marker" not in result.stderr

    def test_a_dropped_non_object_env_is_named_once_as_a_top_level_key(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {"otherKey": "v", "env": "string-marker"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "dropped top-level keys: env" in result.stderr
        assert "dropped env keys" not in result.stderr
        assert "string-marker" not in result.stderr

    def test_a_wholly_dropped_permissions_object_is_named_once_as_a_top_level_key(
        self, tmp_path: Path
    ) -> None:
        """Base ships no permissions, so the prior object is dropped whole.
        It is named once as the top-level key, never again per entry."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(
            config_dir / "settings.json",
            {"otherKey": "v", "permissions": {"allow": ["Bash(user-added-allow)"], "defaultMode": "plan"}},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "dropped top-level keys: permissions" in result.stderr
        assert "dropped permissions entries" not in result.stderr
        assert "user-added-allow" not in result.stderr

    @pytest.mark.parametrize("prior_env", [{}, {"DISABLE_TELEMETRY": None}], ids=["empty", "only-nulls"])
    def test_a_prior_env_object_holding_no_value_is_not_reported_as_dropped(
        self, tmp_path: Path, prior_env: dict
    ) -> None:
        """Such an env object holds nothing to lose, so reporting it would
        dilute the drop lines that matter."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {"otherKey": "v", "env": prior_env})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "env" not in json.loads((config_dir / "settings.json").read_text())
        assert "dropped" not in result.stderr

    @pytest.mark.parametrize(
        "dropped_rule",
        [
            'Bash(grep -E "x\\|y" *)',
            "Bash(echo h\u00e9llo)",
            {"tool": "obj", "args": ["a", "b"]},
        ],
        ids=["quote-and-backslash", "non-ascii", "object-entry"],
    )
    def test_dropped_permissions_rule_text_round_trips_through_json(
        self, tmp_path: Path, dropped_rule: object
    ) -> None:
        """The printed rule text is what lets a user recover the rule, so the
        bracketed text must parse back to exactly the dropped value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"allow": []}})
        _write_json(config_dir / "settings.json", {"permissions": {"allow": [dropped_rule]}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        disclosure_line = result.stderr.strip().splitlines()[-1]
        bracketed = disclosure_line.split("dropped permissions entries: permissions.allow[", 1)[1]
        assert json.loads(bracketed.removesuffix("]")) == dropped_rule

    @pytest.mark.parametrize(
        ("floor_key", "user_edited_value"),
        [
            ("hooks", {"PreToolUse": [], "PostToolUse": [{"matcher": "Bash", "hooks": []}]}),
            ("statusLine", {"type": "command", "command": "user-statusline"}),
            ("skillOverrides", {"base-skill": "off", "user-skill": "name-only"}),
        ],
    )
    def test_user_edit_under_a_base_owned_nested_key_is_reverted_without_a_message(
        self, tmp_path: Path, floor_key: str, user_edited_value: object
    ) -> None:
        """The disclosure does not look inside hooks, statusLine, or
        skillOverrides: base's value replaces the whole prior value and
        stderr stays silent. docs/auto-mode.md states this."""
        base = {
            "hooks": {"PreToolUse": []},
            "statusLine": {"type": "command", "command": "base-statusline"},
            "skillOverrides": {"base-skill": "off"},
        }
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", base)
        _write_json(config_dir / "settings.json", {**base, floor_key: user_edited_value})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.json").read_text()) == base
        assert result.stderr == ""
        assert result.stdout == ""

    @pytest.mark.parametrize("base_defined_key", sorted(BASE_KEYS_DELIBERATELY_NOT_BASE_OWNED))
    def test_live_edit_to_a_base_defined_key_is_reverted_without_a_message(
        self, tmp_path: Path, base_defined_key: str
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        real_base = json.loads(SETTINGS_BASE_JSON.read_text())
        _write_json(config_dir / "settings.json", {base_defined_key: "user-edited-marker"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        rendered = json.loads((config_dir / "settings.json").read_text())
        assert rendered[base_defined_key] == real_base[base_defined_key]
        assert "dropped" not in result.stderr
        assert "carried forward" not in result.stderr
        assert "user-edited-marker" not in result.stderr

    def test_first_render_with_no_prior_file_is_silent(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert result.stderr == ""
        assert result.stdout == ""
        assert not (config_dir / "settings.json").is_symlink()

    def test_first_render_over_a_dangling_symlink_without_an_overlay_prints_only_the_warning(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        target = config_dir / "settings.json"
        target.symlink_to(config_dir / "no-such-file.json")

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert result.stderr == dangling_settings_symlink_warning(target)
        assert result.stdout == ""
        assert not target.is_symlink()
        assert json.loads(target.read_text()) == json.loads(SETTINGS_BASE_JSON.read_text())

    def test_first_render_over_a_dangling_symlink_with_an_overlay_env_key_prints_the_warning_and_the_disclosure(
        self, tmp_path: Path
    ) -> None:
        """The empty prior makes every overlay key newly applied, so the
        disclosure follows the warning and names the env key without its value."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "value-never-printed"}})
        target = config_dir / "settings.json"
        target.symlink_to(config_dir / "no-such-file.json")

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        warning = dangling_settings_symlink_warning(target)
        assert result.stderr.startswith(warning)
        disclosure_lines = result.stderr.removeprefix(warning).splitlines()
        assert len(disclosure_lines) == 1, result.stderr
        assert "overlay env keys applied or changed: env.DISABLE_TELEMETRY" in disclosure_lines[0]
        assert "value-never-printed" not in result.stderr

    def test_first_render_with_an_overlay_key_and_no_prior_file_prints_only_the_disclosure(
        self, tmp_path: Path
    ) -> None:
        """A missing settings.json is not a dangling symlink, so it gets no
        warning, but its overlay keys are still newly applied."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        _write_json(config_dir / "settings.overlay.json", {"env": {"DISABLE_TELEMETRY": "value-never-printed"}})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        disclosure_lines = result.stderr.splitlines()
        assert len(disclosure_lines) == 1, result.stderr
        assert "overlay env keys applied or changed: env.DISABLE_TELEMETRY" in disclosure_lines[0]
        assert "warning" not in result.stderr
        assert "value-never-printed" not in result.stderr

    def test_steady_state_carry_of_an_already_carried_key_is_silent(self, tmp_path: Path) -> None:
        """Pins that a key carried on a previous render and unchanged since
        produces no disclosure and no write, since the output equals the
        prior file."""
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v"})
        _write_json(config_dir / "settings.json", {"otherKey": "v", "apiKeyHelper": "helper"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert result.stderr == ""
        assert result.stdout == ""

    def test_carried_forward_key_value_never_appears_in_disclosure_only_the_name_does(
        self, tmp_path: Path
    ) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"otherKey": "v1"})
        _write_json(
            config_dir / "settings.json",
            {"theme": "should-not-leak-in-stderr", "otherKey": "v0"},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "carried forward top-level keys: theme" in result.stderr
        assert "should-not-leak-in-stderr" not in result.stderr


class TestShellStartupIoContract:
    """The script runs in every new interactive shell, so it must write nothing
    to stdout. _run_script holds stdin open, so a render that reads it times out."""

    def test_changed_render_with_overlay_writes_nothing_to_stdout(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"permissions": {"deny": ["Bash(sudo *)"]}})
        _write_json(
            config_dir / "settings.overlay.json",
            {
                "autoMode": {"environment": ["$defaults"]},
                "env": {"DISABLE_TELEMETRY": "1"},
                "permissions": {"defaultMode": "plan"},
                "skillListingBudgetFraction": 0.2,
            },
        )
        _write_json(config_dir / "settings.json", {"theme": "dark"})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert "this render changed settings.json" in result.stderr
        assert result.stdout == ""


class TestDisclosureNamesNonDefaultProfile:
    """The disclosure line names its config dir unless that dir is the default
    profile, $HOME/.claude, so a log that collects several profiles' renders
    stays attributable per line."""

    _DEFAULT_PROFILE_PREFIX = "render-settings.sh: this render changed settings.json -- "

    @staticmethod
    def _seed_carry_forward(config_dir: Path) -> None:
        """Seeds a prior render holding a key base lacks, so the render discloses a carry-forward."""
        _write_json(config_dir / "settings.base.json", {"otherKey": "v1"})
        _write_json(config_dir / "settings.json", {"theme": "dark", "otherKey": "v0"})

    def test_non_default_target_is_named_in_the_disclosure_line(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        config_dir = tmp_path / "profile"
        config_dir.mkdir()
        self._seed_carry_forward(config_dir)

        result = _run_script(config_dir=config_dir, extra_env={"HOME": str(home)})

        assert result.returncode == 0, result.stderr
        assert f"this render changed settings.json in {config_dir} -- " in result.stderr

    @pytest.mark.parametrize("spelling", ["plain", "trailing-slash", "symlink"])
    def test_default_profile_keeps_the_unnamed_disclosure_line(
        self, tmp_path: Path, spelling: str
    ) -> None:
        """Compares by file identity (-ef), so a spelling that string equality
        would call different still counts as the default profile."""
        home = tmp_path / "home"
        default_profile = home / ".claude"
        default_profile.mkdir(parents=True)
        self._seed_carry_forward(default_profile)
        spelled_config_dir = {
            "plain": str(default_profile),
            "trailing-slash": f"{default_profile}/",
            "symlink": str(tmp_path / "profile-link"),
        }[spelling]
        if spelling == "symlink":
            (tmp_path / "profile-link").symlink_to(default_profile)

        # extra_env's CLAUDE_CONFIG_DIR overrides config_dir's, so the script sees the spelled path.
        result = _run_script(
            config_dir=default_profile,
            extra_env={"HOME": str(home), "CLAUDE_CONFIG_DIR": spelled_config_dir},
        )

        assert result.returncode == 0, result.stderr
        assert self._DEFAULT_PROFILE_PREFIX in result.stderr

    def test_unset_config_dir_renders_the_home_default_profile_with_the_unnamed_disclosure_line(
        self, tmp_path: Path
    ) -> None:
        """The single-profile consumer's shell exports no CLAUDE_CONFIG_DIR, so the
        script falls back to $HOME/.claude and must not label it."""
        home = tmp_path / "home"
        default_profile = home / ".claude"
        default_profile.mkdir(parents=True)
        self._seed_carry_forward(default_profile)

        result = _run_script(
            config_dir=default_profile,
            extra_env={"HOME": str(home), "CLAUDE_CONFIG_DIR": None},
        )

        assert result.returncode == 0, result.stderr
        assert self._DEFAULT_PROFILE_PREFIX in result.stderr
        assert json.loads((default_profile / "settings.json").read_text())["theme"] == "dark"

    def test_unset_home_with_config_dir_set_renders_and_names_the_config_dir(
        self, tmp_path: Path
    ) -> None:
        """Removes HOME rather than blanking it: `${HOME:-}` must not abort under
        `set -u`, and an empty HOME is a different case from an unset one."""
        config_dir = tmp_path / "profile"
        config_dir.mkdir()
        self._seed_carry_forward(config_dir)

        result = _run_script(config_dir=config_dir, extra_env={"HOME": None})

        assert result.returncode == 0, result.stderr
        assert f"this render changed settings.json in {config_dir} -- " in result.stderr


class TestOverlaySeedFromPrior:
    """The first render over a user's own settings.json moves the values the overlay accepts into a new overlay."""

    @staticmethod
    def _profile(tmp_path: Path, prior: dict, *, base: dict | None = None) -> Path:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", base or {"hooks": session_start_render_hooks()})
        _write_json(config_dir / "settings.json", prior)
        return config_dir

    @staticmethod
    def _seed_lines(stderr: str) -> list[str]:
        return [line for line in stderr.splitlines() if line.startswith("render-settings.sh: seeded ")]

    def test_seeds_only_accepted_values_over_a_link_and_names_no_value(self, tmp_path: Path) -> None:
        prior = {
            "autoMode": {"environment": ["$defaults", "automode-sentinel"]},
            "skillListingBudgetFraction": 0.0375,
            "env": {"DISABLE_TELEMETRY": "telemetry-sentinel", "HAND_SET_NAME": "hand-set-sentinel"},
            "permissions": {"defaultMode": "auto"},
        }
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        _write_json(config_dir / "settings.base.json", {"hooks": session_start_render_hooks()})
        linked_file = tmp_path / "package-settings.json"
        _write_json(linked_file, prior)
        linked_bytes = linked_file.read_bytes()
        target = config_dir / "settings.json"
        target.symlink_to(linked_file)
        overlay = config_dir / "settings.overlay.json"

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads(overlay.read_text()) == {
            "autoMode": {"environment": ["$defaults", "automode-sentinel"]},
            "skillListingBudgetFraction": 0.0375,
            "env": {"DISABLE_TELEMETRY": "telemetry-sentinel"},
        }
        assert stat.S_IMODE(overlay.stat().st_mode) == 0o600
        assert self._seed_lines(result.stderr) == [
            f"render-settings.sh: seeded {overlay} from {target} with: "
            "autoMode, skillListingBudgetFraction, env.DISABLE_TELEMETRY"
        ]
        for value in ("automode-sentinel", "0.0375", "telemetry-sentinel", "hand-set-sentinel"):
            assert value not in result.stderr
        assert "defaultMode" not in json.loads(target.read_text()).get("permissions", {})
        assert linked_file.read_bytes() == linked_bytes

        second = _run_script(config_dir=config_dir)

        assert second.returncode == 0, second.stderr
        assert second.stderr == ""

    def test_seeds_an_accepted_default_mode_which_survives_the_render(self, tmp_path: Path) -> None:
        config_dir = self._profile(tmp_path, {"permissions": {"defaultMode": "plan"}})
        overlay = config_dir / "settings.overlay.json"

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads(overlay.read_text()) == {"permissions": {"defaultMode": "plan"}}
        assert self._seed_lines(result.stderr) == [
            f"render-settings.sh: seeded {overlay} from {config_dir / 'settings.json'} with: permissions.defaultMode"
        ]
        assert json.loads((config_dir / "settings.json").read_text())["permissions"]["defaultMode"] == "plan"

    @pytest.mark.parametrize(
        "prior",
        [
            pytest.param({"autoMode": {"environment": ["$defaults"]}}, id="autoMode"),
            pytest.param({"skillListingBudgetFraction": 0.5}, id="skillListingBudgetFraction"),
            pytest.param({"env": {"DISABLE_TELEMETRY": "1"}}, id="env"),
            pytest.param({"permissions": {"defaultMode": "default"}}, id="defaultMode"),
        ],
    )
    def test_one_overlay_owned_value_seeds_exactly_that_key(self, tmp_path: Path, prior: dict) -> None:
        config_dir = self._profile(tmp_path, prior)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.overlay.json").read_text()) == prior

    @pytest.mark.parametrize(
        "wrong_typed",
        [
            pytest.param({"autoMode": "on"}, id="non-object-autoMode"),
            pytest.param({"skillListingBudgetFraction": "0.5"}, id="non-numeric-fraction"),
            pytest.param({"env": {"DISABLE_TELEMETRY": 1}}, id="non-string-env-value"),
            pytest.param({"permissions": {"defaultMode": ["plan"]}}, id="array-defaultMode"),
        ],
    )
    def test_a_wrong_typed_value_is_left_out_and_later_renders_still_run(
        self, tmp_path: Path, wrong_typed: dict
    ) -> None:
        """A seeded value the overlay check refuses would stop every later render."""
        valid = {"env": {"CLAUDE_CODE_ENABLE_TELEMETRY": "1"}}
        prior = {**wrong_typed, **valid}
        if "env" in wrong_typed:
            prior["env"] = {**wrong_typed["env"], **valid["env"]}
        config_dir = self._profile(tmp_path, prior)

        first = _run_script(config_dir=config_dir)
        second = _run_script(config_dir=config_dir)

        assert first.returncode == 0, first.stderr
        assert second.returncode == 0, second.stderr
        assert json.loads((config_dir / "settings.overlay.json").read_text()) == valid

    @pytest.mark.parametrize("not_an_object", ["a-string", ["a-list"]], ids=["string", "list"])
    @pytest.mark.parametrize("key", ["permissions", "env"])
    def test_a_non_object_permissions_or_env_does_not_stop_the_other_values(
        self, tmp_path: Path, key: str, not_an_object: object
    ) -> None:
        config_dir = self._profile(tmp_path, {key: not_an_object, "skillListingBudgetFraction": 0.5})

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert json.loads((config_dir / "settings.overlay.json").read_text()) == {"skillListingBudgetFraction": 0.5}

    def test_failed_overlay_write_refuses_and_leaves_settings_json_as_it_was(self, tmp_path: Path) -> None:
        config_dir = self._profile(tmp_path, {"env": {"DISABLE_TELEMETRY": "1"}})
        target = config_dir / "settings.json"
        prior_bytes = target.read_bytes()
        fake_bin = tmp_path / "fake-bin"
        write_prelude_then_exec_real_shim(
            fake_bin,
            "mv",
            'for last_argument; do :; done\n'
            'case "$last_argument" in */settings.overlay.json) echo "mv: injected failure" >&2; exit 1 ;; esac\n',
        )

        result = _run_script(config_dir=config_dir, extra_env={"PATH": _path_with_shim_first(fake_bin)})

        assert result.returncode != 0
        assert f"could not write {config_dir / 'settings.overlay.json'}" in result.stderr
        assert target.read_bytes() == prior_bytes
        assert sorted(path.name for path in config_dir.iterdir()) == ["settings.base.json", "settings.json"]

    def test_an_existing_empty_overlay_is_left_as_it_is(self, tmp_path: Path) -> None:
        config_dir = self._profile(tmp_path, {"env": {"DISABLE_TELEMETRY": "1"}})
        overlay = config_dir / "settings.overlay.json"
        overlay.write_text("{}")

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert overlay.read_text() == "{}"
        assert self._seed_lines(result.stderr) == []

    def test_a_dangling_overlay_link_is_left_as_it_is(self, tmp_path: Path) -> None:
        config_dir = self._profile(tmp_path, {"env": {"DISABLE_TELEMETRY": "1"}})
        overlay = config_dir / "settings.overlay.json"
        missing_file = tmp_path / "missing-overlay.json"
        overlay.symlink_to(missing_file)

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 1, result.stderr
        assert overlay.is_symlink()
        assert not missing_file.exists()

    @pytest.mark.parametrize(
        ("base_hooks", "prior_hooks"),
        [
            pytest.param({}, {}, id="base-does-not-register-the-hook"),
            pytest.param(
                session_start_render_hooks(), session_start_render_hooks(), id="prior-already-registers-the-hook"
            ),
        ],
    )
    def test_no_overlay_is_seeded(self, tmp_path: Path, base_hooks: dict, prior_hooks: dict) -> None:
        config_dir = self._profile(
            tmp_path,
            {"hooks": prior_hooks, "env": {"DISABLE_TELEMETRY": "1"}},
            base={"hooks": base_hooks},
        )

        result = _run_script(config_dir=config_dir)

        assert result.returncode == 0, result.stderr
        assert not (config_dir / "settings.overlay.json").exists()

    def test_real_base_seeds_once_and_a_deleted_overlay_stays_deleted(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "cfg"
        config_dir.mkdir()
        shutil.copy(SETTINGS_BASE_JSON, config_dir / "settings.base.json")
        target = config_dir / "settings.json"
        _write_json(target, {"env": {"DISABLE_TELEMETRY": "1"}})
        overlay = config_dir / "settings.overlay.json"

        first = _run_script(config_dir=config_dir)

        assert first.returncode == 0, first.stderr
        assert json.loads(overlay.read_text()) == {"env": {"DISABLE_TELEMETRY": "1"}}
        assert json.loads(target.read_text())["env"] == {"DISABLE_TELEMETRY": "1"}

        overlay.unlink()
        second = _run_script(config_dir=config_dir)

        assert second.returncode == 0, second.stderr
        assert not overlay.exists()
        assert "env" not in json.loads(target.read_text())
