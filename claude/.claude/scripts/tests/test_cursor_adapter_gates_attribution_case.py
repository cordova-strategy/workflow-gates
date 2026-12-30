"""Attribution: an entry whose type differs only in letter case from an agent name meets that agent's limits and bars."""

from __future__ import annotations

from pathlib import Path

import pytest

from ._cursor_gates_helpers import (
    AGENT_TOOLS_TABLE,
    CODE_WRITER_TYPE,
    ENTRY_TYPE_KEY,
    LONG_SUBAGENT_ID,
    PERMISSIVE_TYPE,
    PLAN_WRITER_QUOTED,
    REFERENCE_CALLS,
    RUNNING_SIBLING_TEXT,
    _assert_stale_install,
    _marked_verdict,
    clear_active_sets,
    decision,
    gates_env,
    is_deny,
    last_line,
    marked,
    plant_entry,
    read_entry,
    reason_core,
    recorded_explore_tools,
    reference_verdict,
    run_classify,
    run_start,
    start_payload,
    tool_call,
    twin_verdict,
    workspace_repo,
)
from ._cursor_shim_helpers import SHIM_MODULE, _workspace

REVIEW_ONLY_TWIN_CALLS = ("reviewer-tracked-write", "marker-write")


def _table_with_explore() -> dict:
    """The shared table beside `Explore`'s list as `install` records it."""
    return {**AGENT_TOOLS_TABLE, "Explore": recorded_explore_tools()}


class TestAgentTypeLetterCase:
    def test_a_published_lowercase_type_stays_as_sent_in_its_entry_and_is_checked_as_the_agent(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path, table=_table_with_explore())
        root = _workspace(tmp_path)
        assert decision(run_start(env, tmp_path, start_payload(root, "explore"))) == {}
        assert read_entry(env, LONG_SUBAGENT_ID)[ENTRY_TYPE_KEY] == "explore"

        write = _marked_verdict(env, tmp_path, root, "Write")

        assert is_deny(write), write
        assert '"Explore"' in write["agent_message"]
        assert last_line(env)["folded"] == "explore"

    def test_a_lowercase_entry_takes_the_exact_entrys_verdicts_from_the_gate(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path, table=_table_with_explore())
        root = _workspace(tmp_path)
        plant_entry(env, "explore", LONG_SUBAGENT_ID)
        folded_write = _marked_verdict(env, tmp_path, root, "Write")
        folded_read = _marked_verdict(env, tmp_path, root, "Read")
        clear_active_sets(env)
        plant_entry(env, "Explore", LONG_SUBAGENT_ID)

        exact_write = _marked_verdict(env, tmp_path, root, "Write")

        assert "folded" not in last_line(env)
        assert is_deny(exact_write), exact_write
        assert '"Explore"' in exact_write["agent_message"]
        assert folded_write == exact_write
        assert folded_read == _marked_verdict(env, tmp_path, root, "Read") == {}

    def test_a_lowercase_entry_passes_a_write_under_a_table_that_holds_no_agent_of_its_name(self, tmp_path: Path) -> None:
        """The control for this class's gate denies."""
        env = gates_env(tmp_path)
        plant_entry(env, "explore", LONG_SUBAGENT_ID)
        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write") == {}

    def test_a_lowercase_entry_beside_a_permissive_one_denies_a_task_call_with_the_running_sibling_sentence(
        self, tmp_path: Path
    ) -> None:
        env = gates_env(tmp_path, table=_table_with_explore())
        root = _workspace(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "general-purpose-sibling")
        assert _marked_verdict(env, tmp_path, root, "Task") == {}
        plant_entry(env, "explore", LONG_SUBAGENT_ID)

        task = _marked_verdict(env, tmp_path, root, "Task")

        assert is_deny(task), task
        assert '"Explore"' in task["agent_message"]
        assert RUNNING_SIBLING_TEXT in task["agent_message"]

    @pytest.mark.parametrize("call_id", REVIEW_ONLY_TWIN_CALLS)
    @pytest.mark.parametrize(("sent", "agent_name"), [("explore", "Explore"), ("plan", "Plan"), ("Plan", "Plan")])
    def test_a_review_only_agents_entry_meets_the_twins_under_the_agents_name(
        self, tmp_path: Path, request: pytest.FixtureRequest, sent: str, agent_name: str, call_id: str
    ) -> None:
        call = REFERENCE_CALLS[call_id]
        env = gates_env(tmp_path, table=_table_with_explore())
        root = workspace_repo(request)
        reference, reason = reference_verdict(env, root, call, (agent_name, LONG_SUBAGENT_ID))
        assert reference == "deny", reason
        plant_entry(env, sent, LONG_SUBAGENT_ID)

        twin = twin_verdict(env, tmp_path, root, call, marked_call=True)

        assert is_deny(twin), twin
        assert reason_core(reason) in twin["agent_message"]
        assert f'"{agent_name}"' in twin["agent_message"]
        assert twin_verdict(env, tmp_path, root, REFERENCE_CALLS["reviewer-findings-write"], marked_call=True) == {}

    def test_a_lowercase_plan_entry_meets_no_tool_limit_from_the_gate(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path, table=_table_with_explore())
        plant_entry(env, "plan", LONG_SUBAGENT_ID)

        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write") == {}
        assert last_line(env)["folded"] == "plan"

    def test_a_mixed_case_plan_writer_entry_is_denied_an_off_plan_edit(
        self, tmp_path: Path, request: pytest.FixtureRequest
    ) -> None:
        env = gates_env(tmp_path)
        root = workspace_repo(request)
        plant_entry(env, "Plan-Architect", LONG_SUBAGENT_ID)

        twin = twin_verdict(env, tmp_path, root, REFERENCE_CALLS["plan-writer-off-plan-edit"], marked_call=True)

        assert is_deny(twin), twin
        assert PLAN_WRITER_QUOTED in twin["agent_message"]

    def test_two_case_variants_of_one_agent_count_as_one_type(self, tmp_path: Path, request: pytest.FixtureRequest) -> None:
        """The two-type control runs in this test, so the absence assertion cannot pass on a sentence constant that no longer
        matches the shim's."""
        call = REFERENCE_CALLS["reviewer-tracked-write"]
        env = gates_env(tmp_path, table=_table_with_explore())
        root = workspace_repo(request)
        plant_entry(env, "explore", "lowercase-entry")
        plant_entry(env, "Explore", "exact-entry")

        one_type = twin_verdict(env, tmp_path, root, call, marked_call=True)

        clear_active_sets(env)
        plant_entry(env, "explore", "lowercase-entry")
        plant_entry(env, CODE_WRITER_TYPE, "code-writer-sibling")
        two_types = twin_verdict(env, tmp_path, root, call, marked_call=True)
        assert is_deny(one_type), one_type
        assert RUNNING_SIBLING_TEXT not in one_type["agent_message"]
        assert is_deny(two_types), two_types
        assert RUNNING_SIBLING_TEXT in two_types["agent_message"]

    def test_the_log_names_each_distinct_changed_type_in_sorted_order(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path, table=_table_with_explore())
        for subagent_id, sent in enumerate(("plan", "Explore", "EXPLORE", "plan")):
            plant_entry(env, sent, f"subagent-{subagent_id}")

        _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write")

        assert last_line(env)["folded"] == "EXPLORE+plan"

    def test_a_type_with_a_trailing_space_meets_no_limit(self, tmp_path: Path) -> None:
        """Pins an accepted gap: only letter case is ignored. A later closure of the gap must change this row."""
        env = gates_env(tmp_path, table=_table_with_explore())
        plant_entry(env, "explore ", LONG_SUBAGENT_ID)
        assert _marked_verdict(env, tmp_path, _workspace(tmp_path), "Write") == {}

    @pytest.mark.parametrize(
        "table",
        [{"Explore": ["Read"], "explore": ["Read"]}, {**AGENT_TOOLS_TABLE, "plan": ["Read"]}],
        ids=["two-table-names", "a-table-name-and-a-built-in-name"],
    )
    def test_a_recorded_table_with_names_equal_but_for_letter_case_denies_a_marked_write_as_a_stale_install(
        self, tmp_path: Path, table: dict
    ) -> None:
        env = gates_env(tmp_path, table=table)
        plant_entry(env, PERMISSIVE_TYPE, LONG_SUBAGENT_ID)
        _assert_stale_install(decision(run_classify(env, tmp_path, marked(tool_call(_workspace(tmp_path), "Write")))))

    @pytest.mark.parametrize(
        ("sent", "expected"),
        [
            ("explore", "Explore"),
            ("EXPLORE", "Explore"),
            ("Explore", "Explore"),
            ("plan", "Plan"),
            # U+017F, a long s, which case folding maps to `s`.
            ("\u017ftaff-sdet", "staff-sdet"),
            ("general-purpose", "general-purpose"),
            ("explore ", "explore "),
        ],
    )
    def test_the_fold_returns_the_agents_name_for_a_case_variant_and_any_other_type_as_read(
        self, sent: str, expected: str
    ) -> None:
        assert SHIM_MODULE.fold_agent_type(sent, {"Explore": None, "staff-sdet": None}) == expected
