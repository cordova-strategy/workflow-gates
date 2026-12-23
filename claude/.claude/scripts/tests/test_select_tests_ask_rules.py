"""Pins the `permissions.ask` rules in this repository's `.claude/settings.json` that cover a full-suite run.
The test reads the declared rules and does not show that the harness prompts for a command.
"""
from __future__ import annotations

import json

import pytest
from helpers import REPO_ROOT

_PROJECT_SETTINGS_PATH = REPO_ROOT / ".claude" / "settings.json"


@pytest.mark.parametrize(
    "rule",
    ["Bash(scripts/venv-run.sh pytest claude/.claude/ *)", "Bash(scripts/venv-run.sh pytest)"],
    ids=["full-suite-roots", "pytest-with-no-argument"],
)
def test_a_full_suite_spelling_stays_an_ask_rule(rule):
    ask_rules = json.loads(_PROJECT_SETTINGS_PATH.read_text())["permissions"]["ask"]

    assert rule in ask_rules, f"{rule!r} is missing from permissions.ask in .claude/settings.json"
