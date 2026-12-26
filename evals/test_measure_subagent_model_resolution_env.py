"""Tests for the environment `_run_claude_to_completion` gives its child, against real `env` children."""
from __future__ import annotations

from pathlib import Path

import measure_subagent_model_resolution as msmr
import pytest


def test_a_given_env_is_the_childs_whole_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SYNTHETIC_FROM_THE_PARENT", "set")

    lines, _ = msmr._run_claude_to_completion(
        ["/usr/bin/env"], tmp_path, 10, env={"ONLY_VARIABLE": "only value", "CLAUDECODE": "1"},
    )

    assert sorted(lines) == [b"CLAUDECODE=1", b"ONLY_VARIABLE=only value"]


def test_without_an_env_the_child_gets_the_parents_without_git_local_vars_or_claudecode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SYNTHETIC_FROM_THE_PARENT", "set")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("GIT_DIR", str(tmp_path))

    lines, _ = msmr._run_claude_to_completion(["/usr/bin/env"], tmp_path, 10)

    assert b"SYNTHETIC_FROM_THE_PARENT=set" in lines
    assert not [line for line in lines if line.startswith((b"CLAUDECODE=", b"GIT_DIR="))]
