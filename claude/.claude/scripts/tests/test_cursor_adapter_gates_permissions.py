"""gate-settings-permissions.sh: the `Bash` entries of `~/.claude/settings.json`'s `permissions.deny` and `permissions.ask` on a
Shell call. The matching matrix is in hooks/tests/test_settings_permissions_lib.py; this file keeps one case per gate branch and
the checks that need the gate's read of the settings file, its texts or the shim."""

from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import (
    CLAUDE_DIR,
    HOOKS_DIR,
    REPO_ROOT,
    SETTINGS_BASE_JSON,
    build_path_without,
    read_input,
    run_hook,
    write_input,
)

from ._cursor_gate_verdicts import ALLOW, deny_reason_of, gate_denied_with, verdict_of
from ._cursor_gates_helpers import (
    CREDENTIAL_EXPOSURE_GATE,
    OUTCOME_ASK_IN_CHAT,
    OUTCOME_DENY,
    PRE_CALL_ALLOW,
    gate_payload,
    gates_env,
    run_gate_script,
    run_under_empty_home,
    shell_gate_payload,
)
from ._cursor_permissions_helpers import (
    ASK_COMMAND,
    ASK_TEXT,
    DENY_LEAD,
    DENY_TEXT,
    FAULT_TEXT,
    FIXTURE_ASK_COMMAND,
    FIXTURE_DENY_COMMAND,
    FIXTURE_NEAR_MISS,
    FIXTURE_PERMISSIONS,
    LIB_SOURCE_FAULT_TEXT,
    PERMISSIONS_GATE,
    PERMISSIONS_LABEL,
    PERMISSIONS_LIB_NAME,
    PIN_CALL_COMMAND,
    RECOVERY_CLAUSE,
    RECOVERY_HEADING,
    SETTINGS_SHAPE_FILTER,
    WORD_BARE_DENIED,
    WORD_GLOB_DENIED,
    WORD_UNLISTED,
    copy_gate_beside_hooks,
    home_env,
    write_settings,
)
from ._cursor_shim_helpers import _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    IS_ROOT,
    hook_args,
    read_log_lines,
    run_shim,
    shell_pre_payload,
    shim_json,
)

DOC = REPO_ROOT / "docs" / "cursor-adapter.md"
SHIPPED_SETTINGS = SETTINGS_BASE_JSON
PARITY_EXCEPTIONS = CLAUDE_DIR / "scripts" / "cursor-adapter" / "parity-exceptions.json"
FIXTURE_SETTINGS = {"permissions": FIXTURE_PERMISSIONS}
# Marks a case whose home holds no settings file at all.
NO_FILE = object()
COUNTING_COMMAND = "(cleanup-merged-branches --all-projects --dry-run | wc -l) 2>/dev/null"
PAYLOAD_TOKEN = "ZQXJ-payload-token-7731"
BIDI_OVERRIDE = "\N{RIGHT-TO-LEFT OVERRIDE}"
# 5,000 lines of 64 bytes, newline included, make a heredoc of about 320,000 bytes, large enough that bash writes the
# here-string of _lib_parse_tool_input_or_deny to a temp file.
LONG_COMMAND_LINES = 5000
LONG_COMMAND_LINE_WIDTH = 63

# Per shipped `Bash(...)` entry, a spelled-out command that it matches. Each dict's key set must equal its list's `Bash(` entries.
DENY_COMMANDS = {
    "sudo *": "sudo x",
    "sudo": "sudo",
    "brew install *": "brew install x",
    "brew tap *": "brew tap x",
    "brew reinstall *": "brew reinstall x",
    "gem install *": "gem install x",
    "cargo install *": "cargo install x",
    "go install *": "go install x",
    "gh extension install *": "gh extension install x",
    "mas install *": "mas install x",
    "pipx install *": "pipx install x",
    "apt-get install *": "apt-get install x",
    "apt install *": "apt install x",
    "yum install *": "yum install x",
    "dnf install *": "dnf install x",
    "apk add *": "apk add x",
    "zypper install *": "zypper install x",
}
ASK_COMMANDS = {
    "~/.claude/scripts/cleanup-merged-branches.sh": "~/.claude/scripts/cleanup-merged-branches.sh",
    "cleanup-merged-branches": "cleanup-merged-branches",
    "~/.claude/scripts/cleanup-merged-branches.sh --all-projects": "~/.claude/scripts/cleanup-merged-branches.sh --all-projects",
    "cleanup-merged-branches --all-projects": "cleanup-merged-branches --all-projects",
    "~/.claude/scripts/cleanup-merged-branches.sh --all-projects --dry-run": (
        "~/.claude/scripts/cleanup-merged-branches.sh --all-projects --dry-run"
    ),
    "cleanup-merged-branches --all-projects --dry-run": "cleanup-merged-branches --all-projects --dry-run",
    "~/.claude/scripts/cleanup-idle-open-pr-worktrees.sh": "~/.claude/scripts/cleanup-idle-open-pr-worktrees.sh",
    "cleanup-idle-open-pr-worktrees": "cleanup-idle-open-pr-worktrees",
    "update-claude-config-plugins *": "update-claude-config-plugins",
    "~/.claude/scripts/update-claude-config-plugins.sh *": "~/.claude/scripts/update-claude-config-plugins.sh --yes",
    "~/.claude/scripts/diff-size-ack.sh": "~/.claude/scripts/diff-size-ack.sh",
    "~/.claude/scripts/config-set.sh worktree_required false": "~/.claude/scripts/config-set.sh worktree_required false",
    "~/.claude/scripts/config-set.sh round_consult_gate false": "~/.claude/scripts/config-set.sh round_consult_gate false",
    "~/.claude/scripts/config-set.sh commit_stall_block false": "~/.claude/scripts/config-set.sh commit_stall_block false",
    "~/.claude/scripts/config-set.sh authorization_boundary_restore false": (
        "~/.claude/scripts/config-set.sh authorization_boundary_restore false"
    ),
}
ENV_FILE_STEMS = ("local", "production", "development", "staging", "test")
# Per shipped `Read(...)` entry, a spelled-out path that it matches, which a twin of the adapter must deny.
READ_PATHS = {
    "**/.env": "/work/.env",
    **{f"**/.env.{stem}": f"/work/.env.{stem}" for stem in ENV_FILE_STEMS},
    **{f"**/.env.{stem}.*": f"/work/.env.{stem}.backup" for stem in ENV_FILE_STEMS},
    "**/credentials.json": "/work/credentials.json",
    "**/.credentials.json": "/work/.credentials.json",
}
# Per shipped `Edit(...)` ask entry, a path under tmp_path that it matches, which the twin of the adapter must ask on.
EDIT_ASK_PATHS = {
    "//**/.claude/settings*.json": "project/.claude/settings.local.json",
    "//**/settings.overlay.json": "claude-accounts/other/settings.overlay.json",
    "//**/settings.json": "claude-accounts/other/settings.json",
}
EDIT_ASK_TWIN = HOOKS_DIR / "ask-review-permissions.sh"
READ_TWINS = (HOOKS_DIR / "deny-env-reads.sh", HOOKS_DIR / "deny-credential-file-reads.sh")
GAP_LIST_POINTER = 'docs/cursor-adapter.md § "Settings permissions"'


def run_with_settings(
    tmp_path: Path, settings: object, command: object = "ls", env: dict | None = None
) -> subprocess.CompletedProcess:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    if settings is not NO_FILE:
        write_settings(home, settings)
    return run_gate_script(PERMISSIONS_GATE, shell_gate_payload(command), home_env(home, env))


def bash_entries(entries: list[str]) -> set[str]:
    return {entry[len("Bash(") : -1] for entry in entries if entry.startswith("Bash(") and entry.endswith(")")}


def shipped_permissions() -> dict:
    return json.loads(SHIPPED_SETTINGS.read_text())["permissions"]


def link_shipped_settings(home: Path) -> None:
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    (home / ".claude" / "settings.json").symlink_to(SHIPPED_SETTINGS)


def copy_gate_beside(tmp_path: Path, lib_text: str | None) -> Path:
    gate_copy, hooks_copy = copy_gate_beside_hooks(PERMISSIONS_GATE, tmp_path)
    if lib_text is not None:
        (hooks_copy / PERMISSIONS_LIB_NAME).write_text(lib_text)
    return gate_copy


def run_copy(gate_copy: Path, tmp_path: Path, command: str) -> subprocess.CompletedProcess:
    home = tmp_path / "home"
    write_settings(home, FIXTURE_SETTINGS)
    return run_gate_script(gate_copy, shell_gate_payload(command), home_env(home))


class TestArmSelection:
    def test_a_write_call_on_pre_tool_use_allows_with_no_settings_file_present(self, tmp_path: Path) -> None:
        cursor = {"hook_event_name": "preToolUse", "tool_name": "Write", "tool_input": {"file_path": "/work/a.txt"}}
        payload = gate_payload(cursor, "Write", {"file_path": "/work/a.txt"})
        home = tmp_path / "home"
        home.mkdir()

        result = run_gate_script(PERMISSIONS_GATE, payload, home_env(home))

        assert (result.returncode, result.stdout) == PRE_CALL_ALLOW

    def test_a_payload_with_no_cursor_key_allows_with_no_settings_file_present(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()

        result = run_gate_script(
            PERMISSIONS_GATE, {"tool_name": "Bash", "tool_input": {"command": FIXTURE_DENY_COMMAND}}, home_env(home)
        )

        assert (result.returncode, result.stdout) == PRE_CALL_ALLOW


class TestVerdicts:
    def test_a_command_matching_a_deny_entry_gets_the_deny_envelope_with_the_deny_text(self, tmp_path: Path) -> None:
        result = run_with_settings(tmp_path, FIXTURE_SETTINGS, FIXTURE_DENY_COMMAND)

        assert verdict_of(result) == "deny"
        assert deny_reason_of(result) == DENY_LEAD + DENY_TEXT

    def test_a_command_matching_an_ask_entry_gets_the_ask_envelope_with_the_ask_text_alone(self, tmp_path: Path) -> None:
        result = run_with_settings(tmp_path, FIXTURE_SETTINGS, FIXTURE_ASK_COMMAND)

        assert verdict_of(result) == "ask"
        assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"] == ASK_TEXT

    def test_a_near_miss_of_the_glob_deny_entry_allows(self, tmp_path: Path) -> None:
        assert verdict_of(run_with_settings(tmp_path, FIXTURE_SETTINGS, FIXTURE_NEAR_MISS)) == ALLOW

    def test_a_command_on_both_lists_denies(self, tmp_path: Path) -> None:
        settings = {"permissions": {"deny": [f"Bash({ASK_COMMAND})"], "ask": [f"Bash({ASK_COMMAND})"]}}

        assert verdict_of(run_with_settings(tmp_path, settings, ASK_COMMAND)) == "deny"


class TestLibrary:
    def test_a_gate_beside_a_hooks_directory_with_no_lib_denies_with_the_lib_source_text(self, tmp_path: Path) -> None:
        result = run_copy(copy_gate_beside(tmp_path, None), tmp_path, FIXTURE_NEAR_MISS)

        assert verdict_of(result) == "deny"
        assert LIB_SOURCE_FAULT_TEXT in deny_reason_of(result)

    def test_a_gate_beside_an_empty_lib_file_denies_with_the_lib_source_text(self, tmp_path: Path) -> None:
        result = run_copy(copy_gate_beside(tmp_path, ""), tmp_path, FIXTURE_NEAR_MISS)

        assert verdict_of(result) == "deny"
        assert LIB_SOURCE_FAULT_TEXT in deny_reason_of(result)

    def test_a_lib_function_that_prints_another_word_takes_the_fault_deny(self, tmp_path: Path) -> None:
        lib_text = "settings_permissions_verdict() { printf 'allow\\n'; }\n"

        result = run_copy(copy_gate_beside(tmp_path, lib_text), tmp_path, FIXTURE_NEAR_MISS)

        assert gate_denied_with(result, FAULT_TEXT)

    def test_a_lib_function_that_prints_nothing_and_returns_zero_allows_as_the_control(self, tmp_path: Path) -> None:
        # The same copy, home and payload as the stray-word case, so only the verdict `case`'s default arm separates the two.
        lib_text = "settings_permissions_verdict() { return 0; }\n"

        result = run_copy(copy_gate_beside(tmp_path, lib_text), tmp_path, FIXTURE_NEAR_MISS)

        assert (result.returncode, result.stdout) == PRE_CALL_ALLOW

    def test_a_lib_function_that_returns_non_zero_takes_the_fault_deny(self, tmp_path: Path) -> None:
        result = run_copy(
            copy_gate_beside(tmp_path, "settings_permissions_verdict() { return 1; }\n"), tmp_path, FIXTURE_NEAR_MISS
        )

        assert gate_denied_with(result, FAULT_TEXT)


class TestRecordFraming:
    @pytest.mark.parametrize("command", [WORD_GLOB_DENIED, WORD_BARE_DENIED])
    def test_a_deny_entry_holding_a_newline_adds_no_record_for_either_half(self, tmp_path: Path, command: str) -> None:
        # An unskipped record would split into a deny `WORD_GLOB_DENIED` and an ask `WORD_BARE_DENIED`.
        entry = f"Bash({WORD_GLOB_DENIED}\nA{WORD_BARE_DENIED})"

        assert verdict_of(run_with_settings(tmp_path, {"permissions": {"deny": [entry]}}, command)) == ALLOW

    @pytest.mark.parametrize("command", [WORD_GLOB_DENIED, WORD_BARE_DENIED])
    def test_an_ask_entry_holding_a_newline_adds_no_record_for_either_half(self, tmp_path: Path, command: str) -> None:
        # An unskipped record would split into an ask `WORD_BARE_DENIED` and a deny `WORD_GLOB_DENIED`.
        entry = f"Bash({WORD_BARE_DENIED}\nD{WORD_GLOB_DENIED})"

        assert verdict_of(run_with_settings(tmp_path, {"permissions": {"ask": [entry]}}, command)) == ALLOW

    @pytest.mark.parametrize("list_name", ["deny", "ask"])
    def test_an_empty_bash_entry_matches_no_whitespace_only_fragment(self, tmp_path: Path, list_name: str) -> None:
        assert verdict_of(run_with_settings(tmp_path, {"permissions": {list_name: ["Bash()"]}}, "ls; ; ls")) == ALLOW

    @pytest.mark.parametrize(
        "permissions",
        [{"allow": []}, {"deny": ["Read(x)"]}, {"ask": ["Edit(x)"]}],
        ids=["no-bash-entry", "deny-only-file", "ask-only-file"],
    )
    def test_a_command_with_blank_lines_and_a_trailing_semicolon_allows_over_every_list_shape(
        self, tmp_path: Path, permissions: dict
    ) -> None:
        command = "ls\n\n   \nls; "

        assert verdict_of(run_with_settings(tmp_path, {"permissions": permissions}, command)) == ALLOW

    def test_a_bare_bash_entry_matches_nothing(self, tmp_path: Path) -> None:
        assert verdict_of(run_with_settings(tmp_path, {"permissions": {"deny": ["Bash"]}}, "ls")) == ALLOW


class TestSkippedEntries:
    def test_entries_outside_the_bash_form_and_an_allow_list_add_no_record_and_the_fixture_entries_still_apply(
        self, tmp_path: Path
    ) -> None:
        # `Bash(WORD_UNLISTED **` has no closing parenthesis, so an extractor that trims a trailing `)` only where present, or
        # none, would keep it as a pattern that `WORD_UNLISTED x` matches.
        settings = {
            "permissions": {
                "deny": [*FIXTURE_PERMISSIONS["deny"], f"Read({WORD_UNLISTED} *)", f"Bash({WORD_UNLISTED} **"],
                "ask": [*FIXTURE_PERMISSIONS["ask"], f"Edit({WORD_UNLISTED} *)"],
                "allow": [f"Bash({WORD_UNLISTED} *)"],
            }
        }

        verdicts = [
            verdict_of(run_with_settings(tmp_path, settings, command))
            for command in (f"{WORD_UNLISTED} x", FIXTURE_DENY_COMMAND, FIXTURE_ASK_COMMAND)
        ]

        assert verdicts == [ALLOW, "deny", "ask"]


class TestFaults:
    def test_an_unset_home_denies(self, tmp_path: Path) -> None:
        if Path("/.claude/settings.json").exists():
            pytest.skip("a settings file at /.claude would be the one a missing HOME reads")
        env = {name: value for name, value in os.environ.items() if name != "HOME"}

        assert gate_denied_with(run_gate_script(PERMISSIONS_GATE, shell_gate_payload("ls"), env), FAULT_TEXT)

    def test_an_empty_home_denies(self) -> None:
        if Path("/.claude/settings.json").exists():
            pytest.skip("a settings file at /.claude would be the one an empty HOME reads")

        result = run_gate_script(PERMISSIONS_GATE, shell_gate_payload("ls"), {**os.environ, "HOME": ""})
        assert gate_denied_with(result, FAULT_TEXT)

    @pytest.mark.parametrize(
        "content",
        [b"", b" \n\t\n", b"{not json", b"null", b"[]", b'"text"', b"{} {}", b'{"permissions":"x"} {}'],
        ids=["zero-bytes", "whitespace-only", "not-json", "null", "array", "string", "two-objects", "wrong-typed-then-valid"],
    )
    def test_a_settings_file_that_is_not_one_json_object_denies(self, tmp_path: Path, content: bytes) -> None:
        assert gate_denied_with(run_with_settings(tmp_path, content), FAULT_TEXT)

    def test_an_absent_settings_file_denies(self, tmp_path: Path) -> None:
        assert gate_denied_with(run_with_settings(tmp_path, NO_FILE), FAULT_TEXT)

    @pytest.mark.skipif(IS_ROOT, reason="root reads a mode 0 file")
    def test_an_unreadable_settings_file_denies(self, tmp_path: Path) -> None:
        run_with_settings(tmp_path, FIXTURE_SETTINGS)
        settings = tmp_path / "home" / ".claude" / "settings.json"
        settings.chmod(0)
        try:
            result = run_with_settings(tmp_path, NO_FILE)
        finally:
            settings.chmod(0o600)

        assert gate_denied_with(result, FAULT_TEXT)

    @pytest.mark.parametrize(
        "permissions",
        [
            "x",
            [],
            {"deny": "x"},
            {"deny": {"a": "b"}},
            {"deny": ["Bash(ls)", 5]},
            {"ask": "x"},
            {"ask": {"a": "b"}},
            {"ask": [5]},
        ],
        ids=[
            "permissions-string",
            "permissions-array",
            "deny-string",
            "deny-object",
            "deny-holding-a-number",
            "ask-string",
            "ask-object",
            "ask-holding-a-number",
        ],
    )
    def test_a_wrong_typed_permissions_value_denies_a_command_that_matches_nothing(
        self, tmp_path: Path, permissions: object
    ) -> None:
        assert gate_denied_with(run_with_settings(tmp_path, {"permissions": permissions}, "ls"), FAULT_TEXT)

    @pytest.mark.parametrize("command", [None, 5, ["ls"], {"a": "b"}], ids=["null", "number", "array", "object"])
    def test_a_command_that_is_not_a_string_denies(self, tmp_path: Path, command: object) -> None:
        assert gate_denied_with(run_with_settings(tmp_path, FIXTURE_SETTINGS, command), FAULT_TEXT)

    def test_a_command_that_is_absent_denies(self, tmp_path: Path) -> None:
        cursor = {"hook_event_name": "preToolUse", "tool_name": "Shell", "tool_input": {}}
        home = tmp_path / "home"
        write_settings(home, FIXTURE_SETTINGS)

        assert gate_denied_with(run_gate_script(PERMISSIONS_GATE, gate_payload(cursor, "Bash", {}), home_env(home)), FAULT_TEXT)

    def test_a_tr_less_path_denies_and_a_path_that_holds_every_utility_allows_as_the_control(self, tmp_path: Path) -> None:
        # The quote strip pipes through `tr`, so its failure must take the fault deny, not an empty fragment list.
        without_tr = tmp_path / "path-without-tr"
        without_tr.mkdir()
        full_mirror = tmp_path / "path-with-every-utility"
        full_mirror.mkdir()

        failing = run_with_settings(
            tmp_path, FIXTURE_SETTINGS, FIXTURE_NEAR_MISS, {**os.environ, "PATH": build_path_without("tr", without_tr)}
        )
        control = run_with_settings(
            tmp_path,
            FIXTURE_SETTINGS,
            FIXTURE_NEAR_MISS,
            {**os.environ, "PATH": build_path_without("no-utility-has-this-name", full_mirror)},
        )

        assert gate_denied_with(failing, FAULT_TEXT)
        assert (control.returncode, control.stdout) == PRE_CALL_ALLOW, control.stderr


class TestDocumentedAllows:
    """Each row documents the gate's behavior, not Claude Code parity: jq's `//` reads these values as absent."""

    @pytest.mark.parametrize(
        "settings",
        [
            {},
            {"permissions": {"allow": ["Bash(ls)"]}},
            {"permissions": None},
            {"permissions": {"deny": False}},
            {"permissions": {"ask": None}},
        ],
        ids=["no-permissions-key", "only-allow", "permissions-null", "deny-false", "ask-null"],
    )
    def test_a_file_that_names_no_deny_or_ask_entry_allows(self, tmp_path: Path, settings: dict) -> None:
        result = run_with_settings(tmp_path, settings, FIXTURE_DENY_COMMAND)

        assert (result.returncode, result.stdout) == PRE_CALL_ALLOW, result.stderr


class TestShippedSettings:
    @pytest.fixture
    def shipped_home(self, tmp_path: Path) -> Path:
        home = tmp_path / "home"
        link_shipped_settings(home)
        return home

    def _run(self, home: Path, command: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return run_gate_script(PERMISSIONS_GATE, shell_gate_payload(command), home_env(home, env))

    def test_a_benign_command_allows(self, shipped_home: Path) -> None:
        assert verdict_of(self._run(shipped_home, "true")) == ALLOW

    def test_a_shipped_deny_entrys_command_denies_with_the_deny_text(self, shipped_home: Path) -> None:
        result = self._run(shipped_home, DENY_COMMANDS["sudo *"])

        assert verdict_of(result) == "deny"
        assert deny_reason_of(result) == DENY_LEAD + DENY_TEXT

    def test_a_shipped_ask_entrys_command_asks(self, shipped_home: Path) -> None:
        assert verdict_of(self._run(shipped_home, ASK_COMMANDS["cleanup-merged-branches"])) == "ask"

    def test_a_config_dir_naming_a_decoy_with_conflicting_entries_changes_no_verdict(
        self, shipped_home: Path, tmp_path: Path
    ) -> None:
        decoy = tmp_path / "decoy-config-dir"
        decoy.mkdir()
        (decoy / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Bash(true)"], "ask": ["Bash(sudo x)"]}}))
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(decoy)}

        verdicts = [verdict_of(self._run(shipped_home, command, env)) for command in ("true", DENY_COMMANDS["sudo *"])]

        assert verdicts == [ALLOW, "deny"]

    def test_the_counting_command_of_the_listing_entry_asks(self, shipped_home: Path) -> None:
        assert verdict_of(self._run(shipped_home, COUNTING_COMMAND)) == "ask"

    def test_the_call_the_ask_text_tells_the_agent_to_run_allows_through_this_gate_and_the_credential_gate(
        self, shipped_home: Path
    ) -> None:
        permissions_result = self._run(shipped_home, PIN_CALL_COMMAND)
        credential_result = run_under_empty_home(CREDENTIAL_EXPOSURE_GATE, shell_gate_payload(PIN_CALL_COMMAND))

        assert (permissions_result.returncode, permissions_result.stdout) == PRE_CALL_ALLOW
        assert (credential_result.returncode, credential_result.stdout) == PRE_CALL_ALLOW


class TestLongCommand:
    @staticmethod
    def _heredoc(last_line: str) -> str:
        filler = "a" * LONG_COMMAND_LINE_WIDTH
        lines = [filler] * (LONG_COMMAND_LINES - 1) + [last_line]
        return "cat <<EOF\n" + "\n".join(lines) + "\nEOF"

    def test_a_heredoc_whose_last_line_matches_a_deny_entry_denies(self, tmp_path: Path) -> None:
        last_line = f"{FIXTURE_DENY_COMMAND} " + "x" * (LONG_COMMAND_LINE_WIDTH - len(FIXTURE_DENY_COMMAND) - 1)

        assert verdict_of(run_with_settings(tmp_path, FIXTURE_SETTINGS, self._heredoc(last_line))) == "deny"

    def test_the_same_heredoc_with_no_matching_line_allows_as_the_control(self, tmp_path: Path) -> None:
        assert verdict_of(run_with_settings(tmp_path, FIXTURE_SETTINGS, self._heredoc("a" * LONG_COMMAND_LINE_WIDTH))) == ALLOW


class TestNoPayloadQuoted:
    @pytest.mark.parametrize(
        ("first_line", "expected"),
        [
            (f'{FIXTURE_DENY_COMMAND} "{PAYLOAD_TOKEN}{BIDI_OVERRIDE}', "deny"),
            (f'{FIXTURE_ASK_COMMAND}; echo "{PAYLOAD_TOKEN}{BIDI_OVERRIDE}', "ask"),
        ],
        ids=["deny-first-line", "ask-first-line"],
    )
    def test_no_part_of_the_command_reaches_the_printed_text(self, tmp_path: Path, first_line: str, expected: str) -> None:
        command = f'{first_line}\necho "{PAYLOAD_TOKEN}{BIDI_OVERRIDE}'

        result = run_with_settings(tmp_path, FIXTURE_SETTINGS, command)

        assert verdict_of(result) == expected
        printed = result.stdout.decode() + result.stderr.decode()
        assert PAYLOAD_TOKEN not in printed
        # Neither the raw override nor its JSON escape, in either letter case, may reach stdout or stderr.
        assert BIDI_OVERRIDE not in printed
        assert "\\u202e" not in printed.lower()


class TestRecoveryEntry:
    def test_the_fault_text_names_the_recovery_entry_and_the_doc_holds_that_heading(self, tmp_path: Path) -> None:
        result = run_with_settings(tmp_path, b"{not json")

        assert RECOVERY_CLAUSE in deny_reason_of(result)
        assert f"\n### {RECOVERY_HEADING}\n" in DOC.read_text()

    def test_the_gate_script_and_the_docs_recovery_entry_each_hold_the_shape_filter_verbatim(self) -> None:
        assert SETTINGS_SHAPE_FILTER in PERMISSIONS_GATE.read_text()
        recovery_entry = DOC.read_text().split(f"\n### {RECOVERY_HEADING}\n", 1)[1].split("\n#", 1)[0]
        assert SETTINGS_SHAPE_FILTER in recovery_entry


class TestShippedParity:
    @pytest.mark.parametrize("list_name, commands", [("deny", DENY_COMMANDS), ("ask", ASK_COMMANDS)])
    def test_every_shipped_bash_entry_has_a_spelled_out_command(self, list_name: str, commands: dict) -> None:
        entries = bash_entries(shipped_permissions()[list_name])

        assert set(commands) == entries, (
            f"entries without a command: {sorted(entries - set(commands))}; commands without an entry: "
            f"{sorted(set(commands) - entries)}. Spell out one command per `Bash(...)` entry in "
            f"{list_name.upper()}_COMMANDS of this file."
        )

    @pytest.mark.parametrize("list_name, commands", [("deny", DENY_COMMANDS), ("ask", ASK_COMMANDS)])
    def test_each_shipped_bash_entrys_command_gets_its_verdict_over_a_file_holding_only_that_entry(
        self, tmp_path: Path, list_name: str, commands: dict
    ) -> None:
        failures = []
        for entry, command in commands.items():
            result = run_with_settings(tmp_path, {"permissions": {list_name: [f"Bash({entry})"]}}, command)
            if verdict_of(result) != list_name:
                failures.append(f"Bash({entry}) with the command {command!r}")

        assert not failures, (
            f"The gate cannot match these entries: {failures}. An entry in a form the gate lists as one it cannot match needs "
            f"another form or the engineer; {GAP_LIST_POINTER} lists the forms."
        )

    def test_no_shipped_ask_command_matches_a_shipped_deny_entry(self, tmp_path: Path) -> None:
        deny_only = {"permissions": {"deny": shipped_permissions()["deny"]}}

        verdicts = {command: verdict_of(run_with_settings(tmp_path, deny_only, command)) for command in ASK_COMMANDS.values()}

        assert set(verdicts.values()) == {ALLOW}, verdicts


class TestCarriers:
    def test_every_shipped_deny_entry_is_a_bash_entry_a_read_entry_or_a_listed_permission_deny_exception(self) -> None:
        parity = json.loads(PARITY_EXCEPTIONS.read_text())
        exception_keys = {entry["key"] for entry in parity["entries"] if entry["kind"] == "permission-deny"}

        uncarried = [
            entry
            for entry in shipped_permissions()["deny"]
            if not (entry.startswith(("Bash(", "Read(")) and entry.endswith(")")) and entry not in exception_keys
        ]

        assert not uncarried, (
            f"No carrier covers {uncarried}. Add a `permission-deny` key to parity-exceptions.json for each, or raise a new "
            "carrier to the engineer."
        )

    def test_every_shipped_ask_entry_that_is_not_a_bash_entry_has_a_spelled_out_path(self) -> None:
        entries = {
            entry
            for entry in shipped_permissions()["ask"]
            if not (entry.startswith("Bash(") and entry.endswith(")"))
        }
        spelled_out = {f"Edit({pattern})" for pattern in EDIT_ASK_PATHS}

        assert spelled_out == entries, (
            f"entries without a path: {sorted(entries - spelled_out)}; paths without an entry: "
            f"{sorted(spelled_out - entries)}. Name a path the twin asks on in EDIT_ASK_PATHS of this file, or raise a new "
            "carrier to the engineer."
        )

    @pytest.mark.parametrize("pattern", EDIT_ASK_PATHS)
    def test_the_twin_asks_on_a_write_of_each_shipped_edit_entrys_path_from_another_config_dir(
        self, tmp_path: Path, pattern: str
    ) -> None:
        other_account = tmp_path / "claude-accounts" / "other"
        other_account.mkdir(parents=True)
        (other_account / "settings.base.json").write_text("{}")
        session_config_dir = tmp_path / "session-config-dir"
        session_config_dir.mkdir()
        path = str(tmp_path / EDIT_ASK_PATHS[pattern])
        assert fnmatch.fnmatchcase(path, pattern.removeprefix("/")), f"Edit({pattern}) does not match the listed path {path!r}."

        decision = run_hook(EDIT_ASK_TWIN, write_input(path), extra_env={"CLAUDE_CONFIG_DIR": str(session_config_dir)})

        assert decision == "ask", f"Edit({pattern}) with the path {path!r}: the twin says {decision!r}."

    def test_every_shipped_read_entry_has_a_spelled_out_path(self) -> None:
        entries = {
            entry[len("Read(") : -1]
            for entry in shipped_permissions()["deny"]
            if entry.startswith("Read(") and entry.endswith(")")
        }

        assert set(READ_PATHS) == entries, (
            f"entries without a path: {sorted(entries - set(READ_PATHS))}; paths without an entry: "
            f"{sorted(set(READ_PATHS) - entries)}. Spell out one path per `Read(...)` entry in READ_PATHS of this file, if a "
            "twin denies it."
        )

    @pytest.mark.parametrize("entry", READ_PATHS)
    def test_a_twin_denies_a_read_of_each_shipped_read_entrys_path(self, entry: str) -> None:
        decisions = [run_hook(twin, read_input(READ_PATHS[entry])) for twin in READ_TWINS]

        assert "deny" in decisions, f"Read({entry}) with the path {READ_PATHS[entry]!r}: no twin denies it, {decisions}."


class TestThroughTheShim:
    def _call(self, tmp_path: Path, command: str) -> tuple[dict, dict]:
        env = gates_env(tmp_path)
        write_settings(env.home, FIXTURE_SETTINGS)
        args = hook_args("PreToolUse", mode="gate", script=PERMISSIONS_GATE, label=PERMISSIONS_LABEL, fail_closed=True)
        spec = shell_pre_payload(_workspace(tmp_path), command)
        output = shim_json(run_shim(env, spec, args, cwd=_scratch(tmp_path)))
        return output, read_log_lines(env)[-1]

    def test_a_deny_command_reaches_cursor_as_a_deny_with_the_deny_text(self, tmp_path: Path) -> None:
        output, log_line = self._call(tmp_path, FIXTURE_DENY_COMMAND)

        assert output["permission"] == "deny"
        assert output["agent_message"] == output["user_message"] == DENY_LEAD + DENY_TEXT
        assert (log_line["reg"], log_line["out"]) == (PERMISSIONS_LABEL, OUTCOME_DENY)

    def test_an_ask_command_reaches_cursor_as_a_deny_holding_the_ask_text(self, tmp_path: Path) -> None:
        output, log_line = self._call(tmp_path, FIXTURE_ASK_COMMAND)

        assert output["permission"] == "deny"
        assert ASK_TEXT in output["agent_message"]
        assert (log_line["reg"], log_line["out"]) == (PERMISSIONS_LABEL, OUTCOME_ASK_IN_CHAT)
