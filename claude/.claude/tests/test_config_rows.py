from __future__ import annotations

from config_rows import append_config_rows


def test_a_second_call_for_another_key_keeps_the_first_row(tmp_path):
    config_dir = tmp_path / "profile"
    append_config_rows(config_dir, "handoff_nudge = false\n")
    state_file = append_config_rows(config_dir, "error_mode_nudge = true\n")
    assert state_file.read_text() == "handoff_nudge = false\nerror_mode_nudge = true\n"
