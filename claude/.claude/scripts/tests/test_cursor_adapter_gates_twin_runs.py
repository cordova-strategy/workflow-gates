"""The agent-keyed hooks: a marked call runs each agent-keyed hook once per distinct type in its parent's set."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, HOOKS_DIR, SETTINGS_BASE_JSON

from ._cursor_gates_helpers import (
    ABSENT_TYPE,
    CODE_WRITER_TYPE,
    GATE_EVERY_RULE_SENTENCE,
    LONG_SUBAGENT_ID,
    NO_BASH_QUOTED,
    NO_BASH_TYPE,
    PERMISSIVE_TYPE,
    PLAN_WRITER_TYPE,
    REFERENCE_CALLS,
    REVIEW_ONLY_TYPE,
    RUNNING_SIBLING_TEXT,
    SED_CLAUDE,
    STALE_ENTRY_SENTENCE_TEXT,
    TOOL_MAP_JSON,
    UNREADABLE_TEXT,
    Call,
    clear_active_sets,
    decision,
    entry_file_name,
    gates_env,
    is_deny,
    marked,
    plant_entry,
    reason_core,
    reference_verdict,
    run_classify,
    twin_verdict,
    workspace_repo,
)
from ._cursor_install_helpers import agent_file
from ._cursor_shim_helpers import SHIM_MODULE, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    load_adapter,
    load_json,
    recording_probe_script,
    shell_pre_payload,
)

CLASSES = {
    "review-only": REVIEW_ONLY_TYPE,
    "plan-writer": PLAN_WRITER_TYPE,
    "code-writer": CODE_WRITER_TYPE,
    "general-purpose": PERMISSIVE_TYPE,
    "absent": ABSENT_TYPE,
}
UNMARKED = "unmarked"
# Two ids whose digests sort in the order named, so a swap of the ids between two entries swaps which sorts first.
FIRST_ID, SECOND_ID = sorted(["alpha-subagent", "beta-subagent"], key=lambda value: entry_file_name(value))
# The files under claude/.claude/hooks/, `_lib.sh` apart, whose text names AGENT_TYPE or AGENT_ID or reads `.agent_type` or
# `.agent_id` through jq, each agent-keyed when the adapter delivers it and its PreToolUse verdict turns on the caller's type.
AGENT_FIELD_READERS = {
    "activate-handoff-bypass.sh": False,
    "advance-past-commit-stall.sh": False,
    # A SubagentStart hook: the start's own payload names the starting agent, so no active-set lookup stands in for it.
    "announce-branch-review-history.sh": False,
    "deny-plan-writer-off-plan-writes.sh": True,
    "deny-reviewer-tree-mutation.sh": True,
    "enforce-marker-script-shape.sh": True,
    "log-reviewer-round.sh": False,
    "nudge-error-mode-analysis.sh": False,
    "nudge-handoff-near-context-cap.sh": False,
    "nudge-long-turn-subagent.sh": False,
    "require-architect-consult.sh": False,
    "require-diff-size-prompt.sh": True,
    "require-review-orchestrator-routing.sh": False,
    "require-skill-part-read.sh": False,
    "send-back-skipped-self-review.sh": False,
    "track-skill-part-reads.sh": False,
}


# Per agent-keyed hook: the call and the denying class of the mixed-set row.
MIXED_SET_CALLS = {
    "deny-reviewer-tree-mutation.sh": ("reviewer-sed-i", "review-only"),
    "enforce-marker-script-shape.sh": ("marker-write", "review-only"),
    "deny-plan-writer-off-plan-writes.sh": ("plan-writer-off-plan-edit", "plan-writer"),
    "require-diff-size-prompt.sh": ("diff-size-ack", "code-writer"),
}


def _agents_not_listing(agents_directory: Path, tools: list[str]) -> list[str]:
    """The agents of the install allowlist table whose `tools:` list lacks one of `tools`. An agent with no `tools:` line
    is unrestricted, so it is not one."""
    table = load_adapter().agent_tools_table(str(agents_directory))
    return sorted(name for name, listed in table.items() if listed is not None and not set(tools) <= set(listed))


def _match_target_names(translated: list[dict]) -> list[str]:
    """The names the shim tests a tool-event matcher against, per translated tool."""
    return [
        name
        for tool in translated
        for name in SHIM_MODULE.match_targets("PreToolUse", tool, {}, SHIM_MODULE._overwrite_names(tool))
    ]


def _translated_tools(cursor_tools: list[str]) -> list[dict]:
    """The shim's own resolution of each Cursor tool name through the recorded tool map: its Claude name and aliases."""
    record = {"tool_map": load_json(TOOL_MAP_JSON)}
    translated = [SHIM_MODULE.resolve_tool(cursor_tool, record, None) for cursor_tool in cursor_tools]
    assert [tool["kind"] for tool in translated] == ["mapped"] * len(cursor_tools)
    return translated


def _agent_keyed_registrations(settings_path: Path) -> list:
    """The registrations of agent-keyed hooks under every event, read as the adapter reads settings.json."""
    registrations = load_adapter().read_registrations(str(settings_path))
    return [registration for registration in registrations if registration.script in SHIM_MODULE.AGENT_KEYED_HOOK_SCRIPTS]


def _matcher_selects_any(matcher: str | None, names: list[str]) -> bool:
    """Whether the shim's matcher decision selects one of the Claude `names`."""
    pattern = SHIM_MODULE.compile_matcher(matcher)
    return any(SHIM_MODULE.matcher_selects(pattern, name) for name in names)


def _selecting_registrations(settings_path: Path, names: list[str]) -> list[tuple[str, str, str | None]]:
    """The (event, script, matcher) of each agent-keyed registration whose matcher selects one of `names`."""
    return [
        (registration.event, registration.script, registration.matcher)
        for registration in _agent_keyed_registrations(settings_path)
        if _matcher_selects_any(registration.matcher, names)
    ]


class TestAgentKeyedTwinRuns:
    def test_the_agent_keyed_constant_matches_the_hooks_that_read_the_agent_fields(self) -> None:
        """A text-match tripwire: it misses a hook that reads the field under another name."""
        readers = sorted(
            path.name
            for path in HOOKS_DIR.glob("*.sh")
            if path.name != "_lib.sh" and re.search(r"AGENT_TYPE|AGENT_ID|\.agent_(type|id)\b", path.read_text(errors="replace"))
        )
        assert readers == sorted(AGENT_FIELD_READERS)
        keyed = {name for name, is_keyed in AGENT_FIELD_READERS.items() if is_keyed}
        assert keyed == set(SHIM_MODULE.AGENT_KEYED_HOOK_SCRIPTS)

    def test_every_agent_file_lists_each_tool_an_unattributed_call_passes(self, tmp_path: Path) -> None:
        """The shim passes these tools for a call whose subagent type is unknown, which skips no verdict only while each
        agent's `tools:` line already grants them."""
        passed_tools = [tool["claude"] for tool in _translated_tools(sorted(SHIM_MODULE.UNATTRIBUTED_PASS_TOOLS))]
        agents = CLAUDE_DIR / "agents"
        assert list(agents.glob("*.md"))
        assert _agents_not_listing(agents, passed_tools) == []

        fake_agents = tmp_path / "agents"
        agent_file(fake_agents, "lists-both.md", "name: lists-both\ntools: Grep, Read, Write\n")
        agent_file(fake_agents, "lacks-grep.md", "name: lacks-grep\ntools: Read, Write\n")
        agent_file(fake_agents, "no-tools-line.md", "name: no-tools-line\n")
        assert _agents_not_listing(fake_agents, passed_tools) == ["lacks-grep"]

    def test_no_agent_keyed_hook_registration_selects_a_tool_an_unattributed_call_passes(self, tmp_path: Path) -> None:
        """The shim passes these tools for a call whose subagent type is unknown, so an agent-keyed hook that a matcher
        selected for them would be skipped for such a call."""
        translated = _translated_tools(sorted(SHIM_MODULE.UNATTRIBUTED_PASS_TOOLS))
        passed_names = _match_target_names(translated)
        real_settings = SETTINGS_BASE_JSON
        assert {registration.script for registration in _agent_keyed_registrations(real_settings)} == set(
            SHIM_MODULE.AGENT_KEYED_HOOK_SCRIPTS
        )
        assert _selecting_registrations(real_settings, passed_names) == []

        def group(script: str, matcher: str | None, launcher: str = "") -> dict:
            hooks = [{"command": f"{launcher}~/.claude/hooks/{script}"}]
            return {"hooks": hooks} if matcher is None else {"matcher": matcher, "hooks": hooks}

        fake_settings = tmp_path / "settings.json"
        fake_settings.write_text(
            json.dumps(
                {
                    "hooks": {
                        "PreToolUse": [
                            group("deny-reviewer-tree-mutation.sh", "Edit|Read"),
                            group("deny-plan-writer-off-plan-writes.sh", None),
                            group("enforce-marker-script-shape.sh", "Bash"),
                            group("log-reviewer-round.sh", "Grep"),
                            group("enforce-marker-script-shape.sh", "*"),
                            group("enforce-marker-script-shape.sh", ".*"),
                            group("require-diff-size-prompt.sh", "Read|Write", launcher="bash "),
                        ],
                        "PostToolUse": [group("deny-reviewer-tree-mutation.sh", "Grep")],
                    }
                }
            )
        )
        assert _selecting_registrations(fake_settings, passed_names) == [
            ("PreToolUse", "deny-reviewer-tree-mutation.sh", "Edit|Read"),
            ("PreToolUse", "deny-plan-writer-off-plan-writes.sh", None),
            ("PreToolUse", "enforce-marker-script-shape.sh", "*"),
            ("PreToolUse", "enforce-marker-script-shape.sh", ".*"),
            ("PreToolUse", "require-diff-size-prompt.sh", "Read|Write"),
            ("PostToolUse", "deny-reviewer-tree-mutation.sh", "Grep"),
        ]

    def test_a_reference_verdict_on_a_root_under_the_hooks_scratch_exemption_fails_the_run(self, tmp_path: Path) -> None:
        """The hook exempts such a root's writes, so a deny read against it would be a pass and prove nothing."""
        with pytest.raises(pytest.fail.Exception, match="exempts from denial"):
            reference_verdict(gates_env(tmp_path), Path("/tmp/x"), REFERENCE_CALLS["reviewer-tracked-write"], None)

    @pytest.mark.parametrize("call_id", list(REFERENCE_CALLS))
    def test_each_twin_run_takes_the_hooks_own_verdict_for_each_entry_class(
        self, tmp_path: Path, request: pytest.FixtureRequest, call_id: str
    ) -> None:
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        for class_name, agent_type in [*CLASSES.items(), (UNMARKED, None)]:
            expected = "deny" if class_name in call.deny_for else "pass"
            agent = None if agent_type is None else (agent_type, LONG_SUBAGENT_ID)
            reference, reason = reference_verdict(env, root, call, agent)
            assert reference == expected, (class_name, reason)
            clear_active_sets(env)
            if agent_type is not None:
                plant_entry(env, agent_type, LONG_SUBAGENT_ID)
            twin = twin_verdict(env, tmp_path, root, call, marked_call=agent_type is not None)
            assert ("deny" if is_deny(twin) else "pass") == expected, (class_name, twin)
            if expected == "deny":
                assert reason_core(reason) in twin["agent_message"]
                assert f'"{agent_type}"' in twin["agent_message"]

    @staticmethod
    def _assert_mixed_set_denies_with_the_denying_types_reason(
        tmp_path: Path, request: pytest.FixtureRequest, call_id: str, denying_class: str
    ) -> None:
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        denier = CLASSES[denying_class]
        assert reference_verdict(env, root, call, (denier, FIRST_ID))[0] == "deny"
        assert reference_verdict(env, root, call, (PERMISSIVE_TYPE, FIRST_ID))[0] == "pass"
        texts = []
        for denier_id, permissive_id in ((FIRST_ID, SECOND_ID), (SECOND_ID, FIRST_ID)):
            clear_active_sets(env)
            plant_entry(env, PERMISSIVE_TYPE, permissive_id)
            plant_entry(env, denier, denier_id)
            output = twin_verdict(env, tmp_path, root, call, marked_call=True)
            assert is_deny(output)
            assert f'"{denier}"' in output["agent_message"]
            texts.append(output["agent_message"])
        assert texts[0] == texts[1]

    @pytest.mark.parametrize("hook", list(MIXED_SET_CALLS))
    def test_a_mixed_set_denies_with_the_denying_types_reason_whichever_entry_sorts_first(
        self, tmp_path: Path, request: pytest.FixtureRequest, hook: str
    ) -> None:
        call_id, denying_class = MIXED_SET_CALLS[hook]
        self._assert_mixed_set_denies_with_the_denying_types_reason(tmp_path, request, call_id, denying_class)

    def test_a_plan_writer_beside_general_purpose_denies_a_reviewer_gate_bash_call_whichever_entry_sorts_first(
        self, tmp_path: Path, request: pytest.FixtureRequest
    ) -> None:
        """The sibling bar: under the Cursor adapter, a plan-writer's `Bash` checks also land on a sibling's Shell call."""
        self._assert_mixed_set_denies_with_the_denying_types_reason(tmp_path, request, "reviewer-sed-i", "plan-writer")

    def test_two_deniers_on_a_marker_write_carry_the_reason_of_the_first_type_in_sorted_order(
        self, tmp_path: Path, request: pytest.FixtureRequest
    ) -> None:
        call = REFERENCE_CALLS["marker-write"]
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        first_type = min(REVIEW_ONLY_TYPE, CODE_WRITER_TYPE)
        texts = []
        for review_id, writer_id in ((FIRST_ID, SECOND_ID), (SECOND_ID, FIRST_ID)):
            clear_active_sets(env)
            plant_entry(env, REVIEW_ONLY_TYPE, review_id)
            plant_entry(env, CODE_WRITER_TYPE, writer_id)
            output = twin_verdict(env, tmp_path, root, call, marked_call=True)
            assert is_deny(output)
            texts.append(output["agent_message"])
        assert texts[0] == texts[1]
        assert f'"{first_type}"' in texts[0]

    def test_the_agent_tools_gate_names_both_denying_types_in_sorted_order(self, tmp_path: Path) -> None:
        """The reach control for the union's pass rows: the one row where the gate denies on a two-entry set."""
        env = gates_env(tmp_path, table={"zeta-reader": ["Read"], "alpha-reader": ["Read"]})
        root = _workspace(tmp_path)
        texts = []
        for zeta_id, alpha_id in ((FIRST_ID, SECOND_ID), (SECOND_ID, FIRST_ID)):
            clear_active_sets(env)
            plant_entry(env, "zeta-reader", zeta_id)
            plant_entry(env, "alpha-reader", alpha_id)
            output = decision(run_classify(env, tmp_path, marked(shell_pre_payload(root, "echo hello"))))
            assert is_deny(output)
            texts.append(output["agent_message"])
        assert texts[0] == texts[1]
        assert '"alpha-reader", "zeta-reader"' in texts[0]
        assert GATE_EVERY_RULE_SENTENCE in texts[0]
        assert RUNNING_SIBLING_TEXT not in texts[0]

    def test_the_agent_tools_gate_passes_a_no_bash_shell_call_beside_general_purpose(self, tmp_path: Path) -> None:
        """The gate takes the union of the set's lists, and `general-purpose` has no agent file, so it permits Shell."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        shell = marked(shell_pre_payload(root, "echo hello"))
        plant_entry(env, NO_BASH_TYPE, FIRST_ID)
        alone = decision(run_classify(env, tmp_path, shell))
        assert is_deny(alone), alone
        assert NO_BASH_QUOTED in alone["agent_message"]
        for no_bash_id, permissive_id in ((FIRST_ID, SECOND_ID), (SECOND_ID, FIRST_ID)):
            clear_active_sets(env)
            plant_entry(env, PERMISSIVE_TYPE, permissive_id)
            plant_entry(env, NO_BASH_TYPE, no_bash_id)
            assert decision(run_classify(env, tmp_path, shell)) == {}, (no_bash_id, permissive_id)

    def test_a_delete_from_a_no_bash_reviewer_passes_every_bar_beside_plan_architect_and_is_denied_alone(
        self, tmp_path: Path, request: pytest.FixtureRequest
    ) -> None:
        """The lent Delete, an accepted residual: the union holds `plan-architect`'s `Bash`, and the reviewer gate does not
        inspect the `rm` a Delete reaches the hooks as. A later closure must change this verdict."""
        call = REFERENCE_CALLS["delete-tracked-file"]
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        delete = marked(call.cursor(root))
        plant_entry(env, NO_BASH_TYPE, FIRST_ID)
        alone = decision(run_classify(env, tmp_path, delete))
        assert is_deny(alone), alone
        assert NO_BASH_QUOTED in alone["agent_message"]

        for no_bash_id, plan_writer_id in ((FIRST_ID, SECOND_ID), (SECOND_ID, FIRST_ID)):
            clear_active_sets(env)
            plant_entry(env, PLAN_WRITER_TYPE, plan_writer_id)
            plant_entry(env, NO_BASH_TYPE, no_bash_id)
            assert decision(run_classify(env, tmp_path, delete)) == {}, (no_bash_id, plan_writer_id)
            assert twin_verdict(env, tmp_path, root, call, marked_call=True) == {}, (no_bash_id, plan_writer_id)

    def test_a_writer_beside_a_review_only_sibling_takes_the_running_sibling_sentence_and_a_one_type_set_does_not(
        self, tmp_path: Path, request: pytest.FixtureRequest
    ) -> None:
        """The one-type controls run in this test, so the absence assertions cannot pass on a sentence constant that no
        longer matches the shim's."""
        call = REFERENCE_CALLS["reviewer-tracked-write"]
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        assert reference_verdict(env, root, call, (REVIEW_ONLY_TYPE, FIRST_ID))[0] == "deny"
        plant_entry(env, CODE_WRITER_TYPE, FIRST_ID)
        assert twin_verdict(env, tmp_path, root, call, marked_call=True) == {}
        one_type_sets = []
        for review_only_ids in ((FIRST_ID,), (FIRST_ID, SECOND_ID)):
            clear_active_sets(env)
            for review_only_id in review_only_ids:
                plant_entry(env, REVIEW_ONLY_TYPE, review_only_id)
            one_type_sets.append(twin_verdict(env, tmp_path, root, call, marked_call=True))
        clear_active_sets(env)
        plant_entry(env, CODE_WRITER_TYPE, FIRST_ID)
        plant_entry(env, REVIEW_ONLY_TYPE, SECOND_ID)

        mixed = twin_verdict(env, tmp_path, root, call, marked_call=True)

        assert is_deny(mixed), mixed
        assert f'"{REVIEW_ONLY_TYPE}"' in mixed["agent_message"]
        assert STALE_ENTRY_SENTENCE_TEXT in mixed["agent_message"]
        assert RUNNING_SIBLING_TEXT in mixed["agent_message"]
        for one_type in one_type_sets:
            assert is_deny(one_type), one_type
            assert f'"{REVIEW_ONLY_TYPE}"' in one_type["agent_message"]
            assert STALE_ENTRY_SENTENCE_TEXT in one_type["agent_message"]
            assert RUNNING_SIBLING_TEXT not in one_type["agent_message"]

    @pytest.mark.parametrize("hook", list(MIXED_SET_CALLS))
    def test_two_entries_of_one_type_with_different_ids_give_equal_verdicts(
        self, tmp_path: Path, request: pytest.FixtureRequest, hook: str
    ) -> None:
        call_id, denying_class = MIXED_SET_CALLS[hook]
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        denier = CLASSES[denying_class]
        first = reference_verdict(env, root, call, (denier, FIRST_ID))
        second = reference_verdict(env, root, call, (denier, SECOND_ID))
        assert first == second
        passing = reference_verdict(env, root, call, (PERMISSIVE_TYPE, FIRST_ID))
        assert passing == ("pass", "")

    @pytest.mark.parametrize("subagent_type", ["type\x1fshift", "type-with-newline\n"], ids=["unit-separator", "newline"])
    def test_a_planted_entry_whose_type_holds_a_control_character_reads_as_unreadable_and_denies(
        self, tmp_path: Path, subagent_type: str
    ) -> None:
        """A planted file meets the entry grammar a publish does, so the character never reaches a hook's input."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, subagent_type, LONG_SUBAGENT_ID)
        output = twin_verdict(env, tmp_path, root, REFERENCE_CALLS["plan-writer-off-plan-create"], marked_call=True)
        assert is_deny(output), output
        assert UNREADABLE_TEXT in output["agent_message"]


BYTE_FOR_BYTE_COMMAND = "bash -c 'printf \"%s\\n\" \"it'\\''s\" > /tmp/out.txt\necho d\u00e9j\u00e0'"


class TestShimCommandBytes:
    @pytest.mark.parametrize("marked_call", [True, False], ids=["marked", "unmarked"])
    def test_an_agent_keyed_hook_receives_the_agents_command_byte_for_byte(self, tmp_path: Path, marked_call: bool) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        record = tmp_path / "received.json"
        (tmp_path / "stand-in").mkdir()
        stand_in = recording_probe_script(tmp_path / "stand-in" / "deny-reviewer-tree-mutation.sh", record)
        if marked_call:
            plant_entry(env, PERMISSIVE_TYPE, LONG_SUBAGENT_ID)
        call = Call(stand_in.name, "Bash", lambda r: shell_pre_payload(r, BYTE_FOR_BYTE_COMMAND), "Bash", SED_CLAUDE, frozenset())
        assert twin_verdict(env, tmp_path, root, call, marked_call=marked_call, script=stand_in) == {}
        received = json.loads(record.read_text())
        assert received["tool_input"]["command"] == BYTE_FOR_BYTE_COMMAND
        if marked_call:
            assert (received["agent_type"], received["agent_id"]) == (PERMISSIVE_TYPE, entry_file_name(LONG_SUBAGENT_ID))
        else:
            assert "agent_type" not in received

    @pytest.mark.parametrize(
        "subagent_id",
        ["call-" + "0" * 36 + "-2\nfc_" + "1" * 36 + "_0", "\n", "\x00", "\x1f", "a\x1fb"],
        ids=["joined-newline", "lf-only", "nul-only", "unit-separator", "embedded-unit-separator"],
    )
    def test_an_agent_keyed_hook_receives_the_digest_of_every_id(self, tmp_path: Path, subagent_id: str) -> None:
        """The hook library's 0x1f-delimited parse would drop an LF-only or NUL-only id and shift fields on a 0x1f. The
        joined-newline id is the shape Cursor sends, which that parse reads intact."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        record = tmp_path / "received.json"
        (tmp_path / "stand-in").mkdir()
        stand_in = recording_probe_script(tmp_path / "stand-in" / "deny-reviewer-tree-mutation.sh", record)
        plant_entry(env, PERMISSIVE_TYPE, subagent_id)
        call = Call(stand_in.name, "Bash", lambda r: shell_pre_payload(r, BYTE_FOR_BYTE_COMMAND), "Bash", SED_CLAUDE, frozenset())

        assert twin_verdict(env, tmp_path, root, call, marked_call=True, script=stand_in) == {}

        received = json.loads(record.read_text())
        assert received["agent_type"] == PERMISSIVE_TYPE
        assert received["agent_id"] != ""
        assert received["agent_id"] == entry_file_name(subagent_id)
