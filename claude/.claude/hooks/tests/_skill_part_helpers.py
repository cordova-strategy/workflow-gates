"""Builders shared by the suites of track-skill-part-reads.sh and require-skill-part-read.sh,
and the pathspecs the skill-review gate covers.

The credit-directory layout, which a suite outside this tree also needs, is in `helpers`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import skill_part_probe_records as probe
from helpers import GATED_SKILL_NAME, HOOKS_DIR, SKILL_PART_GATED_COMMAND, SKILL_PART_STEM_PATTERN

from ._cursor_payloads import hook_args, run_shim

SKILL_PART_NAMES = ("ALPHA.md", "BETA_2.md")
# The git pathspec by which require-skill-review.sh and marker.sh gate a skill's parts.
SKILL_PARTS_PATHSPEC = "claude-skills/skills/*/parts/*.md"
SKILL_REVIEW_PATHSPECS = (
    "claude-skills/skills/**/SKILL.md",
    "plugins/*/skills/**/SKILL.md",
    "skills/**/SKILL.md",
    ".claude/skills/**/SKILL.md",
    "claude-skills/skills/plan-review/ROUTING.md",
    SKILL_PARTS_PATHSPEC,
)
MARKER_SCRIPT_COMMAND = SKILL_PART_GATED_COMMAND.partition(" ")[0]
LEDGER_SCRIPT_COMMAND = "~/.claude/scripts/review-ledger.sh"
SKILL_PART_RECORDER_HOOK = HOOKS_DIR / "track-skill-part-reads.sh"
SKILL_PART_GATE_HOOK = HOOKS_DIR / "require-skill-part-read.sh"
SKILL_PART_RECORDER_SHIM_ARM = {
    "script": SKILL_PART_RECORDER_HOOK,
    "matcher": "Read",
    "label": "skill-part-reads",
    "fail_closed": False,
}


def skill_part_path(config_dir: Path, part_name: str) -> str:
    """The gated skill's part, by the lexical path the deny names."""
    return str(config_dir / "skills" / GATED_SKILL_NAME / "parts" / part_name)


def skill_part_spine_path(config_dir: Path) -> str:
    """The gated skill's `SKILL.md`, by the lexical path the deny names."""
    return str(config_dir / "skills" / GATED_SKILL_NAME / "SKILL.md")


def skill_spine_text(skill: str = GATED_SKILL_NAME) -> str:
    return f"# {skill} spine\n"


def write_gated_skill(skills_dir: Path, part_names: tuple[str, ...], skill: str = GATED_SKILL_NAME) -> list[Path]:
    parts_dir = skills_dir / skill / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    (parts_dir.parent / "SKILL.md").write_text(skill_spine_text(skill))
    part_paths = [parts_dir / part_name for part_name in part_names]
    for part_path in part_paths:
        part_path.write_text(f"# {part_path.stem}\nplaceholder line\n")
    return part_paths


def prepare_skills_dir(config_dir: Path, root: Path, *, linked: bool) -> Path:
    """`linked` reproduces the stow layout."""
    skills_dir = config_dir / "skills"
    if linked:
        stowed_skills_dir = root / "checkout" / "skills"
        stowed_skills_dir.mkdir(parents=True)
        skills_dir.symlink_to(stowed_skills_dir)
    return skills_dir


def make_skill_parts_config_dir(root: Path, part_names: tuple[str, ...], *, link_skills: bool = False) -> Path:
    config_dir = root / "config"
    config_dir.mkdir(parents=True)
    write_gated_skill(prepare_skills_dir(config_dir, root, linked=link_skills), part_names)
    return config_dir


def link_config_dir(config_dir: Path) -> Path:
    """The one symlink on a credit path that both hooks accept."""
    link = config_dir.with_name(f"{config_dir.name}-link")
    link.symlink_to(config_dir)
    return link


def skill_part_paths_in(text: str) -> list[str]:
    return re.findall(rf"/\S*/skills/[-A-Za-z0-9_]+/parts/{SKILL_PART_STEM_PATTERN}\.md", text)


def first_markdown_path_in(text: str) -> str:
    found = re.search(r"/\S+?\.md", text)
    assert found, f"no absolute .md path in {text!r}"
    return found.group(0)


def run_skill_part_hook(
    hook: Path, payload: dict | str, config_dir: Path, *, extra_env: dict | None = None, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOME": str(config_dir.parent), "CLAUDE_CONFIG_DIR": str(config_dir), **(extra_env or {})}
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        [str(hook)], input=stdin, capture_output=True, text=True, encoding="utf-8", env=env, cwd=cwd, check=False
    )


def run_skill_part_gate(
    command: str, config_dir: Path, *, agent_id: str | None = None, extra_env: dict | None = None
) -> subprocess.CompletedProcess:
    payload = probe.claude_bash_payload(command, agent_id=agent_id)
    return run_skill_part_hook(SKILL_PART_GATE_HOOK, payload, config_dir, extra_env=extra_env)


def skill_part_deny_reason(result: subprocess.CompletedProcess) -> str | None:
    """A gate that runs always exits 0."""
    assert result.returncode == 0, result.stderr
    if not result.stdout.strip():
        return None
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny", output
    return output["permissionDecisionReason"]


def record_through_shim(shim_env, payload: dict) -> None:
    result = run_shim(shim_env, payload, hook_args("PostToolUse", **SKILL_PART_RECORDER_SHIM_ARM))
    assert result.returncode == 0, result.stderr
