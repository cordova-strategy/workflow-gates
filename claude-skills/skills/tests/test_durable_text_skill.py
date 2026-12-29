"""The durable-text rules live in one skill that the agents who write or review durable text preload."""
from __future__ import annotations

from pathlib import Path

import pytest
from _skill_md_helpers import (
    _AGENTS_DIR,
    _CODE_REVIEW_CHECKLIST_PATH,
    _GLOBAL_CLAUDE_MD,
    _heading_section_text,
)
from helpers import SKILLS_DIR

# Single source of truth for SKILL.md structural rules, imported as test_forked_skills.py does.
from validate_skill_structure import parse_frontmatter

_SKILL_NAME = "durable-text"
_SKILL_FILE = SKILLS_DIR / _SKILL_NAME / "SKILL.md"
_CLAUDE_MD_POINTER_LINE = f"The rules for code comments and durable in-repo docs live in the `{_SKILL_NAME}` skill."

_RULE_LEAD_INS = (
    "**Place prose where its reader and altitude match.**",
    "**No PR-defined terminology**",
    "**Self-test:**",
    "**No auto-memory citations.**",
    "**Don't restate the code.**",
    "**One line, not a paragraph.**",
    "**Split multi-fact comments.**",
)

_CODE_REVIEW_JUDGMENT_HEADING = "## Step 1.5 — Judgment-activation pass"

_PRELOAD_EXEMPT_AGENTS = {
    "Explore.md": "writes neither comments nor docs",
    "review-orchestrator.md": "loads the skill through /code-review Step 1.5",
    "skill-fidelity-reviewer.md": "checks whether skills ran, not prose",
}

_AGENT_FILES = sorted(_AGENTS_DIR.glob("*.md"))


def _preloaded_skills(agent_file: Path) -> list:
    return parse_frontmatter(agent_file).get("skills") or []


def test_claude_md_holds_the_pointer_sentence_on_exactly_one_line():
    pointer_lines = [line for line in _GLOBAL_CLAUDE_MD.read_text().splitlines() if line == _CLAUDE_MD_POINTER_LINE]
    assert len(pointer_lines) == 1, (
        f"{_GLOBAL_CLAUDE_MD}: expected exactly one line equal to {_CLAUDE_MD_POINTER_LINE!r}, found "
        f"{len(pointer_lines)}. The pointer wording is pinned deliberately: it is the only text in "
        f"CLAUDE.md saying what the `{_SKILL_NAME}` skill holds, and an imperative reword "
        f'("load the skill ...") would reach general-purpose agents. Whoever rewords the pointer must '
        "update _CLAUDE_MD_POINTER_LINE knowingly."
    )


def test_claude_md_pointer_is_the_only_text_under_its_h3():
    lines = _GLOBAL_CLAUDE_MD.read_text().splitlines()
    assert _CLAUDE_MD_POINTER_LINE in lines, f"{_GLOBAL_CLAUDE_MD}: no line equals {_CLAUDE_MD_POINTER_LINE!r}."
    pointer_index = lines.index(_CLAUDE_MD_POINTER_LINE)
    heading_above_index = next((index for index in range(pointer_index - 1, -1, -1) if lines[index].startswith("#")), None)
    heading_below_index = next((index for index in range(pointer_index + 1, len(lines)) if lines[index].startswith("#")), None)
    assert heading_above_index is not None and lines[heading_above_index].startswith("### "), (
        f"{_GLOBAL_CLAUDE_MD}: the nearest heading above the pointer must be an H3, found "
        f"{None if heading_above_index is None else lines[heading_above_index]!r}. The `§Durable text` reference "
        "would point at no heading that holds the pointer."
    )
    assert heading_below_index is not None and lines[heading_below_index].startswith("# "), (
        f"{_GLOBAL_CLAUDE_MD}: the nearest heading below the pointer must be an H1, found "
        f"{None if heading_below_index is None else lines[heading_below_index]!r}. The pointer must close "
        "Agent Core, and a `####` subheading would hold text of its own."
    )
    other_text = [
        line for line in lines[heading_above_index + 1 : heading_below_index] if line.strip() and line != _CLAUDE_MD_POINTER_LINE
    ]
    assert not other_text, (
        f"{_GLOBAL_CLAUDE_MD}: text other than the pointer sits under {lines[heading_above_index]!r}: {other_text}. "
        "Agent Core would carry any added imperative to general-purpose agents, and the `§Durable text` "
        "reference would point at a heading that no longer holds only the pointer."
    )


@pytest.mark.parametrize("rule_lead_in", _RULE_LEAD_INS)
def test_claude_md_holds_no_rule_lead_in(rule_lead_in):
    occurrences = _GLOBAL_CLAUDE_MD.read_text().count(rule_lead_in)
    assert occurrences == 0, (
        f"{_GLOBAL_CLAUDE_MD}: found {occurrences} occurrence(s) of {rule_lead_in!r}. "
        f"The rules live only in {_SKILL_FILE}; CLAUDE.md holds the pointer."
    )


def test_skill_file_is_named_and_hidden_from_user_invocation():
    assert _SKILL_FILE.exists(), f"{_SKILL_FILE} is missing."
    frontmatter = parse_frontmatter(_SKILL_FILE)
    assert frontmatter.get("name") == _SKILL_NAME
    assert frontmatter.get("user-invocable") is False


def test_skill_frontmatter_holds_no_key_beyond_the_allowlist():
    # Security control: agents preload this skill, so a tool-granting key such as `allowed-tools` must not appear.
    allowed_keys = {"name", "description", "user-invocable"}
    unexpected_keys = sorted(set(parse_frontmatter(_SKILL_FILE)) - allowed_keys)
    assert not unexpected_keys, (
        f"{_SKILL_FILE}: frontmatter holds key(s) outside {sorted(allowed_keys)}: {unexpected_keys}. "
        "Whether a `skills:` preload honors such a key is unverified, so a preloaded skill keeps to these keys."
    )


@pytest.mark.parametrize("rule_lead_in", _RULE_LEAD_INS)
def test_skill_body_holds_each_rule_lead_in_exactly_once(rule_lead_in):
    occurrences = _SKILL_FILE.read_text().count(rule_lead_in)
    assert occurrences == 1, f"{_SKILL_FILE}: expected exactly one occurrence of {rule_lead_in!r}, found {occurrences}."


@pytest.mark.parametrize("agent_file", _AGENT_FILES, ids=lambda path: path.name)
def test_agent_preloads_the_skill_unless_exempt(agent_file):
    preloaded = _preloaded_skills(agent_file)
    if agent_file.name in _PRELOAD_EXEMPT_AGENTS:
        assert _SKILL_NAME not in preloaded, (
            f"{agent_file.name} is exempt ({_PRELOAD_EXEMPT_AGENTS[agent_file.name]}) "
            f"but lists `{_SKILL_NAME}` under `skills:`. Remove the preload or drop the exemption."
        )
    else:
        assert isinstance(preloaded, list) and _SKILL_NAME in preloaded, (
            f"{agent_file.name} does not preload `{_SKILL_NAME}`. Add it as a YAML list item under "
            f"`skills:`, or add {agent_file.name!r} to _PRELOAD_EXEMPT_AGENTS with a one-line reason."
        )


def test_every_exemption_names_an_existing_agent_file():
    missing = sorted(name for name in _PRELOAD_EXEMPT_AGENTS if not (_AGENTS_DIR / name).exists())
    assert not missing, f"_PRELOAD_EXEMPT_AGENTS names agent file(s) that do not exist in {_AGENTS_DIR}: {missing}"


@pytest.mark.parametrize("agent_file", _AGENT_FILES, ids=lambda path: path.name)
def test_every_preloaded_skill_resolves_to_a_skill_file(agent_file):
    unresolved = [
        skill_name for skill_name in _preloaded_skills(agent_file) if not (SKILLS_DIR / skill_name / "SKILL.md").exists()
    ]
    assert not unresolved, (
        f"{agent_file.name} preloads skill(s) with no SKILL.md under {SKILLS_DIR}: {unresolved}. "
        'Each plugin installs per project (`docs/skills.md` § "Project-scoped plugins"), so only a stowed skill '
        "reaches a user-scope agent in every project."
    )


def test_code_review_judgment_step_loads_the_skill():
    """Wiring-presence tripwire: it proves the load phrase exists, not that a run follows it."""
    step_text = _heading_section_text(_CODE_REVIEW_CHECKLIST_PATH, _CODE_REVIEW_JUDGMENT_HEADING).lower()
    load_phrase = f"load the `{_SKILL_NAME}` skill"
    assert load_phrase in step_text, (
        f"{_CODE_REVIEW_CHECKLIST_PATH}: {_CODE_REVIEW_JUDGMENT_HEADING!r} lacks {load_phrase!r}; naming "
        "the skill without a load step leaves the main session's durable-text edits without its rules."
    )
