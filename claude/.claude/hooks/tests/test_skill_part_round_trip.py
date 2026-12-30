"""The gate and the recorder together: a deny names paths, and reading exactly those paths clears it, on each host."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import skill_part_probe_records as probe
from helpers import CODE_REVIEW_PART_NAMES, GATED_SKILL_NAME, SKILLS_DIR, link_shipped_skills

from ._cursor_payloads import (
    CHILD_CONVERSATION_ID,
    PARENT_CONVERSATION_ID,
    build_spec,
    hook_args,
    make_shim_env,
    run_shim,
    shell_pre_payload,
)
from ._skill_part_helpers import (
    LEDGER_SCRIPT_COMMAND,
    MARKER_SCRIPT_COMMAND,
    SKILL_PART_GATE_HOOK,
    SKILL_PART_GATED_COMMAND,
    SKILL_PART_NAMES,
    SKILL_PART_RECORDER_HOOK,
    first_markdown_path_in,
    make_skill_parts_config_dir,
    prepare_skills_dir,
    record_through_shim,
    run_skill_part_gate,
    run_skill_part_hook,
    skill_part_deny_reason,
    skill_part_path,
    skill_part_paths_in,
    skill_part_spine_path,
    skill_spine_text,
    write_gated_skill,
)


def _assert_names_spine_then_parts(reason: str, config_dir: Path) -> None:
    spine = first_markdown_path_in(reason)
    assert spine == skill_part_spine_path(config_dir)
    assert Path(spine).read_text() == skill_spine_text()
    assert skill_part_paths_in(reason) == [skill_part_path(config_dir, name) for name in SKILL_PART_NAMES]


# ------------------------------------------------------------------ #
# Claude Code                                                         #
# ------------------------------------------------------------------ #


def _claude_gate_reason(config_dir: Path, agent_id: str | None) -> str | None:
    result = run_skill_part_gate(SKILL_PART_GATED_COMMAND, config_dir, agent_id=agent_id)
    reason = skill_part_deny_reason(result)
    assert result.stderr == "", result.stderr
    if reason is None:
        assert result.stdout == ""
    return reason


def _claude_read_named_parts(config_dir: Path, reason: str, agent_id: str | None) -> None:
    for part_path in skill_part_paths_in(reason):
        payload = probe.claude_read_payload(part_path, agent_id=agent_id)
        result = run_skill_part_hook(SKILL_PART_RECORDER_HOOK, payload, config_dir)
        assert result.returncode == 0 and result.stderr == "", result.stderr


@pytest.mark.parametrize("link_skills", [False, True], ids=["plain", "linked-skills"])
def test_claude_code_main_context_and_subagent_each_clear_their_own_deny(tmp_path, link_skills):
    config_dir = make_skill_parts_config_dir(tmp_path, SKILL_PART_NAMES, link_skills=link_skills)
    main_reason = _claude_gate_reason(config_dir, None)
    _assert_names_spine_then_parts(main_reason, config_dir)
    subagent_reason = _claude_gate_reason(config_dir, probe.SUBAGENT_AGENT_ID)
    _assert_names_spine_then_parts(subagent_reason, config_dir)

    _claude_read_named_parts(config_dir, subagent_reason, probe.SUBAGENT_AGENT_ID)

    assert _claude_gate_reason(config_dir, probe.SUBAGENT_AGENT_ID) is None
    assert _claude_gate_reason(config_dir, None) == main_reason
    _claude_read_named_parts(config_dir, main_reason, None)
    assert _claude_gate_reason(config_dir, None) is None


# ------------------------------------------------------------------ #
# Cursor, through the shim                                            #
# ------------------------------------------------------------------ #


@pytest.fixture(params=[False, True], ids=["plain", "linked-skills"])
def shim_env(request, tmp_path: Path):
    env = make_shim_env(tmp_path)
    write_gated_skill(prepare_skills_dir(env.config_dir, tmp_path, linked=request.param), SKILL_PART_NAMES)
    return env


def _cursor_shell_call(context: str, root: Path) -> dict:
    if context == "main":
        return {**shell_pre_payload(root, SKILL_PART_GATED_COMMAND), "conversation_id": PARENT_CONVERSATION_ID}
    marked = build_spec("shell_pre_child", root).cursor
    return {**marked, "tool_input": {"command": SKILL_PART_GATED_COMMAND, "cwd": ""}}


def _cursor_read(context: str, part_path: str, root: Path) -> dict:
    if context == "main":
        return probe.cursor_read_payload(part_path, conversation_id=PARENT_CONVERSATION_ID, workspace_root=str(root))
    return probe.cursor_marked_read_payload(
        part_path,
        conversation_id=CHILD_CONVERSATION_ID,
        parent_conversation_id=PARENT_CONVERSATION_ID,
        workspace_root=str(root),
    )


def _cursor_gate_reason(env, payload: dict) -> str | None:
    args = hook_args("PreToolUse", script=SKILL_PART_GATE_HOOK, matcher="Bash", label="skill-part-read")
    result = run_shim(env, payload, args)
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    return output["agent_message"] if output.get("permission") == "deny" else None


@pytest.mark.parametrize(("reading_context", "other_context"), [("main", "marked"), ("marked", "main")])
def test_under_cursor_either_contexts_reads_clear_both_contexts_denies(
    shim_env, tmp_path, reading_context, other_context
):
    """A call carrying `parent_agent_id` shares its parent's credit. Its Read payload was never observed."""
    for context in (reading_context, other_context):
        reason = _cursor_gate_reason(shim_env, _cursor_shell_call(context, tmp_path))
        _assert_names_spine_then_parts(reason, shim_env.config_dir)

    for part_path in skill_part_paths_in(reason):
        record_through_shim(shim_env, _cursor_read(reading_context, part_path, tmp_path))

    for context in (reading_context, other_context):
        assert _cursor_gate_reason(shim_env, _cursor_shell_call(context, tmp_path)) is None


# ------------------------------------------------------------------ #
# The shipped spine and parts                                         #
# ------------------------------------------------------------------ #

_LEDGER_APPEND = f"{LEDGER_SCRIPT_COMMAND} append code-review"
_CLEAN_APPEND = f"{_LEDGER_APPEND} --disposition CLEAN --round 1"
_ADDRESS_APPEND = f"{_LEDGER_APPEND} --finding 'placeholder' --disposition ADDRESS --round 1"
_PARENT_ANSWER_APPENDS = (
    f"{_LEDGER_APPEND} --disposition STOP --stop 'placeholder-rule' --rationale 'option'",
    f"{_LEDGER_APPEND} --finding 'placeholder' --disposition STOP --rationale 'option'",
    f"{_LEDGER_APPEND} --finding 'placeholder' --disposition SETTLED --decided-by engineer",
)


def _closing_commands(marker_name: str, pass_kind: str) -> tuple[str, str]:
    return (f"{_CLEAN_APPEND} --pass-kind {pass_kind}", f"{MARKER_SCRIPT_COMMAND} write {marker_name}")


# Each context that runs a gated command, from the skill and agent files.
_CALL_SITES = [
    pytest.param(None, (_CLEAN_APPEND, SKILL_PART_GATED_COMMAND), id="main-inline-round"),
    pytest.param(probe.SUBAGENT_AGENT_ID, (_CLEAN_APPEND, SKILL_PART_GATED_COMMAND), id="review-orchestrator"),
    pytest.param(None, (_ADDRESS_APPEND,), id="main-no-match-fix"),
    pytest.param(None, _closing_commands("cumulative-review", "cumulative"), id="ready-for-review"),
    pytest.param(None, _closing_commands("review-pr", "review-pr"), id="review-pr"),
]


@pytest.fixture
def shipped_config_dir(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    link_shipped_skills(config_dir)
    return config_dir


def _assert_names_shipped_spine_then_parts(reason: str, config_dir: Path) -> None:
    spine = first_markdown_path_in(reason)
    assert spine == skill_part_spine_path(config_dir)
    assert Path(spine).samefile(SKILLS_DIR / GATED_SKILL_NAME / "SKILL.md")
    assert skill_part_paths_in(reason) == [skill_part_path(config_dir, name) for name in CODE_REVIEW_PART_NAMES]


def _claude_real_read_payload(part_path: str, agent_id: str | None) -> dict:
    content = Path(part_path).read_text()
    line_count = content.count("\n") + 1
    payload = probe.claude_read_payload(part_path, agent_id=agent_id)
    payload["tool_response"]["file"].update(content=content, numLines=line_count, totalLines=line_count)
    return payload


def _assert_denied_until_shipped_parts_are_read(
    config_dir: Path, agent_id: str | None, commands: tuple[str, ...]
) -> None:
    for command in commands:
        reason = skill_part_deny_reason(run_skill_part_gate(command, config_dir, agent_id=agent_id))
        assert reason is not None, command
        _assert_names_shipped_spine_then_parts(reason, config_dir)

    for part_path in skill_part_paths_in(reason):
        payload = _claude_real_read_payload(part_path, agent_id)
        result = run_skill_part_hook(SKILL_PART_RECORDER_HOOK, payload, config_dir)
        assert result.returncode == 0 and result.stderr == "", result.stderr

    for command in commands:
        assert skill_part_deny_reason(run_skill_part_gate(command, config_dir, agent_id=agent_id)) is None, command


@pytest.mark.parametrize(("agent_id", "commands"), _CALL_SITES)
def test_each_call_site_clears_its_deny_by_reading_the_shipped_parts(shipped_config_dir, agent_id, commands):
    _assert_denied_until_shipped_parts_are_read(shipped_config_dir, agent_id, commands)


def test_a_routed_round_leaves_the_parent_to_read_the_shipped_parts_before_its_answer_append(shipped_config_dir):
    _assert_denied_until_shipped_parts_are_read(
        shipped_config_dir, probe.SUBAGENT_AGENT_ID, (_CLEAN_APPEND, SKILL_PART_GATED_COMMAND)
    )

    _assert_denied_until_shipped_parts_are_read(shipped_config_dir, None, _PARENT_ANSWER_APPENDS)


def test_under_cursor_reading_every_shipped_part_clears_the_deny(tmp_path):
    env = make_shim_env(tmp_path)
    link_shipped_skills(env.config_dir)
    shell_call = _cursor_shell_call("main", tmp_path)
    reason = _cursor_gate_reason(env, shell_call)
    _assert_names_shipped_spine_then_parts(reason, env.config_dir)

    for part_path in skill_part_paths_in(reason):
        payload = probe.cursor_read_payload(
            part_path,
            conversation_id=PARENT_CONVERSATION_ID,
            content_length=len(Path(part_path).read_text()),
            workspace_root=str(tmp_path),
        )
        record_through_shim(env, payload)

    assert _cursor_gate_reason(env, shell_call) is None
