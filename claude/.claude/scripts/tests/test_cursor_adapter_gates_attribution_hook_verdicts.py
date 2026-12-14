"""The shim's own verdicts in front of an agent-keyed hook, which starts only for a set it can check."""

from __future__ import annotations

from pathlib import Path

import pytest

from ._cursor_gates_helpers import (
    BESIDE_PERMISSIVE_INPUTS,
    LONG_SUBAGENT_ID,
    PERMISSIVE_TYPE,
    UNREADABLE_ENTRY_BYTES,
    _assert_stale_install,
    _assert_unattributed,
    _assert_unreadable,
    _assert_unreadable_beside_permissive,
    decision,
    gates_env,
    hook_args,
    keyed_stand_in,
    marked,
    plant_entry,
    run_shim,
    started_runs,
    tool_call,
)
from ._cursor_shim_helpers import _scratch, _workspace


def _keyed_hook_verdict(env, tmp_path: Path, root: Path, tool: str) -> dict:
    """A marked call through an agent-keyed stand-in that passes every type, so only the shim's own verdict can deny."""
    args = hook_args("PreToolUse", script=keyed_stand_in(tmp_path, ""))
    return decision(run_shim(env, marked(tool_call(root, tool)), args, cwd=_scratch(tmp_path)))


class TestAgentKeyedHookVerdicts:
    def test_a_marked_write_over_an_empty_set_denies_unattributed_and_starts_no_run(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        _assert_unattributed(_keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write"))
        assert started_runs(tmp_path) == []

    def test_a_marked_write_over_an_unreadable_entry_denies_and_starts_no_run(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, "x", raw=UNREADABLE_ENTRY_BYTES["not-json"])
        _assert_unreadable(_keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write"))
        assert started_runs(tmp_path) == []

    @pytest.mark.parametrize("input_id", BESIDE_PERMISSIVE_INPUTS)
    def test_an_unreadable_entry_beside_a_permissive_entry_denies_on_a_twin_entry_and_starts_no_run(
        self, tmp_path: Path, input_id: str
    ) -> None:
        _assert_unreadable_beside_permissive(tmp_path, input_id, "twin")

    @pytest.mark.parametrize("planted", [True, False], ids=["entry", "empty-set"])
    def test_a_record_without_the_table_denies_a_marked_write_as_a_stale_install(self, tmp_path: Path, planted: bool) -> None:
        env = gates_env(tmp_path, table=None)
        if planted:
            plant_entry(env, PERMISSIVE_TYPE, LONG_SUBAGENT_ID)
        _assert_stale_install(_keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write"))
        assert started_runs(tmp_path) == []

    def test_a_marked_write_over_a_permissive_entry_starts_one_run(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        plant_entry(env, PERMISSIVE_TYPE, LONG_SUBAGENT_ID)
        assert _keyed_hook_verdict(env, tmp_path, _workspace(tmp_path), "Write") == {}
        assert len(started_runs(tmp_path)) == 1
