"""The agent-keyed twins: a marked call runs each agent-keyed hook once per distinct type in its parent's set (requirement 8)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, HOOKS_DIR

from ._cursor_gates_helpers import (
    ABSENT_TYPE,
    CODE_WRITER_TYPE,
    GATE_EVERY_RULE_SENTENCE,
    PERMISSIVE_TYPE,
    PLAN_WRITER_TYPE,
    REFERENCE_CALLS,
    REVIEW_ONLY_TYPE,
    RUNNING_SIBLING_TEXT,
    SED_CLAUDE,
    STALE_ENTRY_SENTENCE_TEXT,
    SUBAGENT_ID_C5,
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
from ._cursor_shim_helpers import SHIM_MODULE

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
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
# `.agent_id` through jq, each marked agent-keyed when its verdict on a PreToolUse call keys on the calling agent.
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
    "send-back-skipped-self-review.sh": False,
}


# Per agent-keyed hook: the call and the denying class of the mixed-set row.
MIXED_SET_CALLS = {
    "deny-reviewer-tree-mutation.sh": ("reviewer-sed-i", "review-only"),
    "enforce-marker-script-shape.sh": ("marker-write", "review-only"),
    "deny-plan-writer-off-plan-writes.sh": ("plan-writer-off-plan-edit", "plan-writer"),
    "require-diff-size-prompt.sh": ("diff-size-ack", "code-writer"),
}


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

    @pytest.mark.parametrize("call_id", list(REFERENCE_CALLS))
    def test_each_twin_run_takes_the_hooks_own_verdict_for_each_entry_class(self, tmp_path: Path, call_id: str) -> None:
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
        for class_name, agent_type in [*CLASSES.items(), (UNMARKED, None)]:
            expected = "deny" if class_name in call.deny_for else "pass"
            agent = None if agent_type is None else (agent_type, SUBAGENT_ID_C5)
            reference, reason = reference_verdict(env, root, call, agent)
            assert reference == expected, (class_name, reason)
            clear_active_sets(env)
            if agent_type is not None:
                plant_entry(env, agent_type, SUBAGENT_ID_C5)
            twin = twin_verdict(env, tmp_path, root, call, marked_call=agent_type is not None)
            assert ("deny" if is_deny(twin) else "pass") == expected, (class_name, twin)
            if expected == "deny":
                assert reason_core(reason) in twin["agent_message"]
                assert f'"{agent_type}"' in twin["agent_message"]

    @pytest.mark.parametrize("hook", list(MIXED_SET_CALLS))
    def test_a_mixed_set_denies_with_the_denying_types_reason_whichever_entry_sorts_first(
        self, tmp_path: Path, hook: str
    ) -> None:
        call_id, denying_class = MIXED_SET_CALLS[hook]
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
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

    def test_two_deniers_on_a_marker_write_carry_the_reason_of_the_first_type_in_sorted_order(self, tmp_path: Path) -> None:
        call = REFERENCE_CALLS["marker-write"]
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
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
        root = workspace_repo(tmp_path)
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

    def test_the_agent_tools_gate_passes_a_plan_architect_shell_call_beside_general_purpose(self, tmp_path: Path) -> None:
        """The gate takes the union of the set's lists, and `general-purpose` has no agent file, so it permits Shell."""
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
        shell = marked(shell_pre_payload(root, "echo hello"))
        plant_entry(env, PLAN_WRITER_TYPE, FIRST_ID)
        alone = decision(run_classify(env, tmp_path, shell))
        assert is_deny(alone), alone
        assert '"plan-architect"' in alone["agent_message"]
        for plan_writer_id, permissive_id in ((FIRST_ID, SECOND_ID), (SECOND_ID, FIRST_ID)):
            clear_active_sets(env)
            plant_entry(env, PERMISSIVE_TYPE, permissive_id)
            plant_entry(env, PLAN_WRITER_TYPE, plan_writer_id)
            assert decision(run_classify(env, tmp_path, shell)) == {}, (plan_writer_id, permissive_id)

    def test_a_writer_beside_a_review_only_sibling_takes_the_running_sibling_sentence_and_a_one_type_set_does_not(
        self, tmp_path: Path
    ) -> None:
        """The one-type controls run in this test, so the absence assertions cannot pass on a sentence constant that no
        longer matches the shim's."""
        call = REFERENCE_CALLS["reviewer-tracked-write"]
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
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
    def test_two_entries_of_one_type_with_different_ids_give_equal_verdicts(self, tmp_path: Path, hook: str) -> None:
        call_id, denying_class = MIXED_SET_CALLS[hook]
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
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
        root = workspace_repo(tmp_path)
        plant_entry(env, subagent_type, SUBAGENT_ID_C5)
        output = twin_verdict(env, tmp_path, root, REFERENCE_CALLS["plan-writer-off-plan-create"], marked_call=True)
        assert is_deny(output), output
        assert UNREADABLE_TEXT in output["agent_message"]


BYTE_FOR_BYTE_COMMAND = "bash -c 'printf \"%s\\n\" \"it'\\''s\" > /tmp/out.txt\necho d\u00e9j\u00e0'"


class TestShimCommandBytes:
    @pytest.mark.parametrize("marked_call", [True, False], ids=["marked", "unmarked"])
    def test_an_agent_keyed_hook_receives_the_agents_command_byte_for_byte(self, tmp_path: Path, marked_call: bool) -> None:
        env = gates_env(tmp_path)
        root = workspace_repo(tmp_path)
        record = tmp_path / "received.json"
        (tmp_path / "stand-in").mkdir()
        stand_in = recording_probe_script(tmp_path / "stand-in" / "deny-reviewer-tree-mutation.sh", record)
        if marked_call:
            plant_entry(env, PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        call = Call(stand_in.name, "Bash", lambda r: shell_pre_payload(r, BYTE_FOR_BYTE_COMMAND), "Bash", SED_CLAUDE, frozenset())
        assert twin_verdict(env, tmp_path, root, call, marked_call=marked_call, script=stand_in) == {}
        received = json.loads(record.read_text())
        assert received["tool_input"]["command"] == BYTE_FOR_BYTE_COMMAND
        if marked_call:
            assert (received["agent_type"], received["agent_id"]) == (PERMISSIVE_TYPE, SUBAGENT_ID_C5)
        else:
            assert "agent_type" not in received
