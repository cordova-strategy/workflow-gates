"""Attribution: the id of a subagentStart is screened by length only, because Cursor joins two call ids with a newline."""

from __future__ import annotations

from pathlib import Path

from ._cursor_gates_helpers import (
    ENTRY_ADDED,
    ENTRY_FIELD_MAX_CHARS,
    ENTRY_ID_KEY,
    ENTRY_MALFORMED,
    PARENT_ID,
    PLAN_WRITER_TYPE,
    gates_env,
    last_line,
    run_start,
    set_names,
    start_payload,
)
from ._cursor_shim_helpers import SHIM_MODULE, _workspace


class TestEntryId:
    def test_a_start_whose_id_joins_two_call_ids_with_a_newline_publishes_an_entry(self, tmp_path: Path) -> None:
        """The shape Grok Build 3.36 sends: two synthetic call ids joined by U+000A, 85 characters in all."""
        env = gates_env(tmp_path)
        joined = "call-" + "0" * 36 + "-2\nfc_" + "1" * 36 + "_0"

        run_start(env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE, joined))

        assert last_line(env)["entry"] == ENTRY_ADDED
        assert SHIM_MODULE.read_active_set(str(env.state_dir), PARENT_ID) == ([(PLAN_WRITER_TYPE, joined)], "")

    def test_a_start_whose_id_is_over_the_length_cap_is_malformed_by_grammar(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)

        run_start(env, tmp_path, start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE, "a" * (ENTRY_FIELD_MAX_CHARS + 1)))

        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_MALFORMED, f"{ENTRY_ID_KEY}:grammar")
        assert set_names(env) == []
