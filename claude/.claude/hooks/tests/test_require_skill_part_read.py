"""require-skill-part-read.sh: which commands it gates, what credit releases them, and when it allows."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import skill_part_probe_records as probe
from helpers import (
    GATED_SKILL_NAME,
    SKILL_PART_CREDIT_DIR_NAME,
    SKILL_PART_REFUSED_LINK_POSITIONS,
    SKILL_PART_REFUSED_LINK_TARGETS,
    assert_one_stderr_line,
    marker_sh_array,
    plant_refused_skill_part_link,
    skill_part_credit_dir,
    skill_part_credit_root,
    write_skill_part_credit,
)

from ._cursor_payloads import IS_ROOT, shell_pre_payload
from ._skill_part_helpers import (
    LEDGER_SCRIPT_COMMAND,
    MARKER_SCRIPT_COMMAND,
    SKILL_PART_GATE_HOOK,
    SKILL_PART_GATED_COMMAND,
    SKILL_PART_NAMES,
    first_markdown_path_in,
    link_config_dir,
    make_skill_parts_config_dir,
    run_skill_part_gate,
    run_skill_part_hook,
    skill_part_deny_reason,
    skill_part_path,
    skill_part_paths_in,
    skill_part_spine_path,
    skill_spine_text,
    write_gated_skill,
)

CLOSING_WRITE_NAMES = ("code-review", "cumulative-review", "review-pr")

MARKER = MARKER_SCRIPT_COMMAND
LEDGER = LEDGER_SCRIPT_COMMAND
GATED_COMMAND = SKILL_PART_GATED_COMMAND

_FINDING_FLAGS = "--finding 'placeholder' --rationale 'placeholder' --source src/a.py:1 --round 1 --pass-kind staged"
_APPENDS = {
    "append-address": f"{LEDGER} append code-review --disposition ADDRESS {_FINDING_FLAGS}",
    "append-defer": (
        f"{LEDGER} append code-review --disposition DEFER --defer-criterion orthogonal-scope {_FINDING_FLAGS}"
    ),
    "append-settled": f"{LEDGER} append code-review --disposition SETTLED --decided-by plan-architect {_FINDING_FLAGS}",
    "append-clean": f"{LEDGER} append code-review --disposition CLEAN --round 1 --pass-kind staged",
    "append-consult": f"{LEDGER} append code-review --disposition CONSULT --rationale noise --round 3 --pass-kind staged",
    "append-stop": f"{LEDGER} append code-review --disposition STOP --stop placeholder --rationale x --round 1",
    "append-engineer-answer": (
        f"{LEDGER} append code-review --disposition SETTLED --decided-by engineer --engineer-quote 'yes' {_FINDING_FLAGS}"
    ),
    "append-variable-target": f'{LEDGER} append "$TARGET" --disposition CLEAN --round 1',
}
_CLOSING_WRITES = {f"write-{name}": f"{MARKER} write {name}" for name in CLOSING_WRITE_NAMES}


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    return make_skill_parts_config_dir(tmp_path, SKILL_PART_NAMES)


def _credit(
    config_dir: Path,
    part_names: tuple[str, ...] = SKILL_PART_NAMES,
    context: str = "main",
    session_id: str = probe.MAIN_SESSION_ID,
) -> None:
    for part_name in part_names:
        write_skill_part_credit(config_dir, session_id, context, part_name)


def _gate_payload(payload: dict, config_dir: Path):
    return run_skill_part_hook(SKILL_PART_GATE_HOOK, payload, config_dir)


def _assert_allows_silently(result) -> None:
    assert skill_part_deny_reason(result) is None
    assert result.stderr == ""


def _assert_allows_with_one_line(result) -> None:
    assert skill_part_deny_reason(result) is None
    assert_one_stderr_line(result)


# ------------------------------------------------------------------ #
# Inert until the skill has a part                                    #
# ------------------------------------------------------------------ #

_DOCUMENTED_COMMANDS = {
    **_APPENDS,
    **{f"write-{name}": f"{MARKER} write {name}" for name in marker_sh_array("WRITE_SKILLS")},
}


@pytest.mark.parametrize("has_session_id", [True, False], ids=["valid-id", "no-session-id"])
@pytest.mark.parametrize("parts_dir_holds", [None, probe.REFUSED_PART_NAMES], ids=["no-parts-dir", "refused-names-only"])
@pytest.mark.parametrize("command", _DOCUMENTED_COMMANDS.values(), ids=_DOCUMENTED_COMMANDS.keys())
def test_every_documented_command_passes_while_the_skill_has_no_part(tmp_path, command, parts_dir_holds, has_session_id):
    config_dir = tmp_path / "config"
    skill_dir = config_dir / "skills" / GATED_SKILL_NAME
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(skill_spine_text())
    if parts_dir_holds:
        (skill_dir / "parts").mkdir()
        for file_name in parts_dir_holds:
            (skill_dir / "parts" / file_name).write_text("# refused\n")
    payload = probe.claude_bash_payload(command)
    if not has_session_id:
        del payload["session_id"]

    _assert_allows_silently(_gate_payload(payload, config_dir))


# ------------------------------------------------------------------ #
# The deny, and the credit that clears it                             #
# ------------------------------------------------------------------ #


def test_the_deny_names_the_spine_first_then_exactly_the_parts(config_dir):
    reason = skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir))

    assert first_markdown_path_in(reason) == skill_part_spine_path(config_dir)
    assert skill_part_paths_in(reason) == [skill_part_path(config_dir, name) for name in SKILL_PART_NAMES]


def test_a_partly_credited_context_is_told_only_the_unread_parts(config_dir):
    _credit(config_dir, ("ALPHA.md",))

    reason = skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir))

    assert first_markdown_path_in(reason) == skill_part_spine_path(config_dir)
    assert skill_part_paths_in(reason) == [skill_part_path(config_dir, "BETA_2.md")]


def test_every_part_credited_allows_without_the_spine(config_dir):
    _credit(config_dir)
    Path(skill_part_spine_path(config_dir)).unlink()

    _assert_allows_silently(run_skill_part_gate(GATED_COMMAND, config_dir))


@pytest.mark.parametrize(
    "sentence",
    [
        "Read that file whole first if the skill's step order is not in your context",
        "with the Read tool, whole, with no offset or limit, because a Bash read does not count, then retry",
        "If the retry's deny lists the same parts again, the recorder is not crediting, "
        "so stop and report this deny to the engineer",
        f"Do not write under {SKILL_PART_CREDIT_DIR_NAME}, and do not write a marker by hand",
        "A subagent's credit is its own, and its parent's reads do not count",
    ],
    ids=["spine", "read-whole", "stop-and-report", "no-hand-writes", "own-credit"],
)
def test_the_deny_states_each_instruction(config_dir, sentence):
    assert sentence in skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir))


def test_only_the_gated_skills_part_files_are_required(config_dir):
    for file_name in probe.REFUSED_PART_NAMES:
        (config_dir / "skills" / GATED_SKILL_NAME / "parts" / file_name).write_text("# refused\n")
    write_gated_skill(config_dir / "skills", ("GAMMA.md",), skill="other-skill")

    reason = skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir))

    assert [name for name in (*probe.REFUSED_PART_NAMES, "GAMMA.md", "other-skill") if name in reason] == []


@pytest.mark.parametrize(
    ("credited_agent_id", "asking_agent_id"),
    [
        (None, probe.SUBAGENT_AGENT_ID),
        (probe.SUBAGENT_AGENT_ID, None),
        (probe.SUBAGENT_AGENT_ID, probe.SIBLING_AGENT_ID),
    ],
    ids=["subagent-on-parents-credit", "parent-on-subagents-credit", "sibling-subagents"],
)
def test_credit_belongs_to_one_context(config_dir, credited_agent_id, asking_agent_id):
    _credit(config_dir, context=credited_agent_id or "main")

    _assert_allows_silently(run_skill_part_gate(GATED_COMMAND, config_dir, agent_id=credited_agent_id))
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir, agent_id=asking_agent_id)) is not None


def test_credit_belongs_to_one_session(config_dir):
    _credit(config_dir, session_id=probe.FORK_SESSION_ID)
    fork_call = probe.claude_bash_payload(GATED_COMMAND, session_id=probe.FORK_SESSION_ID)

    _assert_allows_silently(_gate_payload(fork_call, config_dir))
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir)) is not None


# ------------------------------------------------------------------ #
# Which commands are gated                                            #
# ------------------------------------------------------------------ #

_COMMAND_SHAPES = {
    "other-write-first": f"{MARKER} write skill-review && {MARKER} write code-review && git commit -m placeholder",
    "other-write-second": f"{MARKER} write code-review && {MARKER} write skill-review && git commit -m placeholder",
    "two-appends": f"{_APPENDS['append-clean']} && {_APPENDS['append-clean']}",
    "glued-semicolon": f"x;{GATED_COMMAND}",
    "glued-and": f"x&&{GATED_COMMAND}",
    "substitution": f"$({GATED_COMMAND})",
    "quoted-substitution": f'echo "$({GATED_COMMAND})"',
    "environment-prefix": f"PLACEHOLDER=1 {GATED_COMMAND}",
    "sudo-prefix": f"sudo {GATED_COMMAND}",
    "absolute-path": "/placeholder/scripts/marker.sh write code-review",
    "commit-chain": f"{GATED_COMMAND} && git commit -m placeholder",
    "pass-kind-before-target": f"{LEDGER} append --pass-kind staged code-review --disposition CLEAN --round 1",
    "pass-kind-after-target": f"{LEDGER} append code-review --pass-kind staged --disposition CLEAN --round 1",
    "pass-kind-last": f"{LEDGER} append code-review --disposition CLEAN --round 1 --pass-kind staged",
    # A mention that starts a fragment is gated too: it costs a Read, never a skip.
    "quoted-mention": "echo 'note; review-ledger.sh append'",
    "continued-before-append": f"{LEDGER} \\\nappend code-review --disposition CLEAN --round 1",
    "continued-before-write": f"{MARKER} \\\n  write code-review",
    "continued-before-the-name": f"{MARKER} write \\\ncode-review",
    "continued-inside-the-script-name": "~/.claude/scripts/review-led\\\nger.sh append code-review --disposition CLEAN",
    # A comment does not continue, so the second line runs.
    "after-a-comment-ending-in-a-backslash": f"# placeholder \\\n{GATED_COMMAND}",
}
_GATED_COMMANDS = {**_APPENDS, **_CLOSING_WRITES, **_COMMAND_SHAPES}


@pytest.mark.parametrize("command", _GATED_COMMANDS.values(), ids=_GATED_COMMANDS.keys())
def test_a_gated_command_is_denied_until_every_part_is_credited(config_dir, command):
    assert skill_part_deny_reason(run_skill_part_gate(command, config_dir)) is not None

    _credit(config_dir)

    _assert_allows_silently(run_skill_part_gate(command, config_dir))


def test_the_closing_write_names_are_names_marker_sh_writes():
    assert set(CLOSING_WRITE_NAMES) <= set(marker_sh_array("WRITE_SKILLS"))


def test_marker_sh_array_fails_on_an_array_marker_sh_does_not_declare():
    with pytest.raises(AssertionError, match="printed nothing"):
        marker_sh_array("UNDECLARED_ARRAY")


@pytest.mark.parametrize(
    "skill_name", [name for name in marker_sh_array("WRITE_SKILLS") if name not in CLOSING_WRITE_NAMES]
)
def test_a_write_of_any_other_marker_name_is_allowed(config_dir, skill_name):
    _assert_allows_silently(run_skill_part_gate(f"{MARKER} write {skill_name}", config_dir))


# Each is a documented gap in the gate's header, allowed although a shell would run the gated command.
_DOCUMENTED_GAPS = {
    "wrapper-shell": f"bash -c '{GATED_COMMAND}'",
    "eval": f"eval '{GATED_COMMAND}'",
    "brace-expansion": f"{MARKER} write {{code-review,}}",
    "after-then": f"if true; then {GATED_COMMAND}; fi",
    "after-do": f"for attempt in 1; do {GATED_COMMAND}; done",
    "after-if": f"if {GATED_COMMAND}; then :; fi",
    "after-negation": f"! {GATED_COMMAND}",
    "after-brace": f"{{ {GATED_COMMAND}; }}",
    "after-bare-ampersand": f"true & {GATED_COMMAND}",
    "name-in-a-variable": f'{MARKER} write "$SKILL_NAME"',
    "wrapped-below-a-comment-ending-in-a-backslash": f"# placeholder \\\n{MARKER} \\\nwrite code-review",
    "wrapped-below-an-escaped-backslash": f"echo placeholder \\\\\n{MARKER} \\\nwrite code-review",
}


@pytest.mark.parametrize("command", _DOCUMENTED_GAPS.values(), ids=_DOCUMENTED_GAPS.keys())
def test_documented_gap_is_allowed(config_dir, command):
    _assert_allows_silently(run_skill_part_gate(command, config_dir))


# ------------------------------------------------------------------ #
# Ids                                                                 #
# ------------------------------------------------------------------ #

_NON_EMPTY_INVALID_IDS = {name: value for name, value in probe.INVALID_IDS.items() if value}
_UNUSABLE_IDS = {
    "session-absent": {"session_id": None},
    **{f"session-{name}": {"session_id": value} for name, value in probe.INVALID_IDS.items()},
    **{f"agent-{name}": {"agent_id": value} for name, value in _NON_EMPTY_INVALID_IDS.items()},
}


@pytest.mark.parametrize("ids", _UNUSABLE_IDS.values(), ids=_UNUSABLE_IDS.keys())
def test_an_unusable_id_denies_with_stop_and_report_naming_no_file(config_dir, ids):
    _credit(config_dir)
    payload = probe.claude_bash_payload(GATED_COMMAND)
    for key, value in ids.items():
        if value is None:
            del payload[key]
        else:
            payload[key] = value

    reason = skill_part_deny_reason(_gate_payload(payload, config_dir))

    assert "no usable session or context id" in reason
    assert "stop and report this deny to the engineer" in reason
    assert [fragment for fragment in ("SKILL.md", "parts", *SKILL_PART_NAMES) if fragment in reason] == []


def test_an_empty_agent_id_is_the_main_context(config_dir):
    _credit(config_dir)

    _assert_allows_silently(_gate_payload({**probe.claude_bash_payload(GATED_COMMAND), "agent_id": ""}, config_dir))


# ------------------------------------------------------------------ #
# Credit-path layouts                                                 #
# ------------------------------------------------------------------ #


@pytest.mark.parametrize("target_kind", SKILL_PART_REFUSED_LINK_TARGETS)
@pytest.mark.parametrize("position", SKILL_PART_REFUSED_LINK_POSITIONS)
def test_a_symlink_on_the_credit_path_allows_with_one_line(config_dir, position, target_kind):
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir)) is not None
    shutil.rmtree(skill_part_credit_root(config_dir))
    plant_refused_skill_part_link(
        config_dir, position, target_kind, session_id=probe.MAIN_SESSION_ID, part_name="ALPHA.md"
    )

    _assert_allows_with_one_line(run_skill_part_gate(GATED_COMMAND, config_dir))


def test_a_config_dir_that_is_itself_a_link_denies_until_credited(config_dir):
    linked = link_config_dir(config_dir)
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, linked)) is not None

    _credit(config_dir)

    _assert_allows_silently(run_skill_part_gate(GATED_COMMAND, linked))


def test_a_linked_skills_dir_is_named_by_its_lexical_path(tmp_path):
    config_dir = make_skill_parts_config_dir(tmp_path, SKILL_PART_NAMES, link_skills=True)

    reason = skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir))

    assert skill_part_paths_in(reason) == [skill_part_path(config_dir, name) for name in SKILL_PART_NAMES]


@pytest.mark.parametrize("entry_kind", ["directory", "non-empty-file"])
def test_an_entry_of_a_parts_name_credits_whatever_its_type(config_dir, entry_kind):
    _credit(config_dir, ("ALPHA.md",))
    entry = skill_part_credit_dir(config_dir, probe.MAIN_SESSION_ID) / "BETA_2.md"
    if entry_kind == "directory":
        entry.mkdir()
    else:
        entry.write_text("placeholder\n")

    _assert_allows_silently(run_skill_part_gate(GATED_COMMAND, config_dir))


# ------------------------------------------------------------------ #
# Fail posture                                                        #
# ------------------------------------------------------------------ #


def test_an_untranslated_cursor_shell_call_is_not_gated(config_dir, tmp_path):
    cursor_call = shell_pre_payload(tmp_path, GATED_COMMAND)

    _assert_allows_silently(_gate_payload(cursor_call, config_dir))
    assert skill_part_deny_reason(_gate_payload({**cursor_call, "tool_name": "Bash"}, config_dir)) is not None


@pytest.mark.parametrize(
    "command",
    ["echo placeholder", f"{LEDGER} show", f"{MARKER} check code-review", "cat marker.sh"],
    ids=["names-neither", "ledger-read", "marker-check", "names-the-script-as-an-argument"],
)
def test_a_command_that_runs_neither_gated_call_is_allowed(config_dir, command):
    _assert_allows_silently(run_skill_part_gate(command, config_dir))


def test_a_command_naming_neither_script_is_never_matched(config_dir, sed_split_stage_shim):
    # A command that reaches the matcher under this shim makes the gate report a failed matcher.
    _assert_allows_silently(run_skill_part_gate("echo placeholder", config_dir, extra_env=sed_split_stage_shim(0)))


def test_no_command_is_matched_while_the_skill_has_no_part(tmp_path, sed_split_stage_shim):
    config_dir = make_skill_parts_config_dir(tmp_path, ())

    # With a part, this shim makes the gate report a failed matcher.
    _assert_allows_silently(run_skill_part_gate(GATED_COMMAND, config_dir, extra_env=sed_split_stage_shim(0)))


def test_a_failed_command_matcher_allows_with_one_line(config_dir, sed_split_stage_shim):
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir)) is not None

    result = run_skill_part_gate(GATED_COMMAND, config_dir, extra_env=sed_split_stage_shim(0))

    _assert_allows_with_one_line(result)
    assert result.stderr == "require-skill-part-read: command matcher failed (status 2); allowing\n"


def test_an_unresolvable_config_dir_allows(config_dir):
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir)) is not None

    unresolvable = {"CLAUDE_CONFIG_DIR": "relative/config"}
    _assert_allows_silently(run_skill_part_gate(GATED_COMMAND, config_dir, extra_env=unresolvable))


def _make_unusable_part(path: Path, kind: str) -> None:
    if kind == "directory":
        path.mkdir()
    elif kind == "dangling-link":
        path.symlink_to(path.with_name("absent-target"))
    else:
        path.write_text("# unreadable\n")
        path.chmod(0o000)


_UNUSABLE_PART_KINDS = [
    "directory",
    "dangling-link",
    pytest.param("unreadable", marks=pytest.mark.skipif(IS_ROOT, reason="root ignores the mode")),
]


@pytest.mark.parametrize("kind", _UNUSABLE_PART_KINDS)
def test_a_part_that_is_not_a_readable_file_is_skipped_by_name(config_dir, kind):
    unusable_part = Path(skill_part_path(config_dir, "GAMMA.md"))
    _make_unusable_part(unusable_part, kind)

    result = run_skill_part_gate(GATED_COMMAND, config_dir)

    assert skill_part_paths_in(skill_part_deny_reason(result)) == [
        skill_part_path(config_dir, name) for name in SKILL_PART_NAMES
    ]
    assert_one_stderr_line(result)
    assert str(unusable_part) in result.stderr


@pytest.mark.parametrize("kind", _UNUSABLE_PART_KINDS)
def test_a_skill_whose_only_part_is_unusable_allows(tmp_path, kind):
    config_dir = make_skill_parts_config_dir(tmp_path, ())
    _make_unusable_part(Path(skill_part_path(config_dir, "GAMMA.md")), kind)

    _assert_allows_with_one_line(run_skill_part_gate(GATED_COMMAND, config_dir))


def test_a_credit_dir_that_cannot_be_created_allows_with_one_line(config_dir):
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir)) is not None
    shutil.rmtree(skill_part_credit_root(config_dir))
    skill_part_credit_root(config_dir).write_text("a file where the credit directory goes\n")

    _assert_allows_with_one_line(run_skill_part_gate(GATED_COMMAND, config_dir))


@pytest.mark.skipif(IS_ROOT, reason="root ignores the mode")
def test_a_credit_dir_that_cannot_be_written_allows_with_one_line(config_dir):
    assert skill_part_deny_reason(run_skill_part_gate(GATED_COMMAND, config_dir)) is not None
    credit_dir = skill_part_credit_dir(config_dir, probe.MAIN_SESSION_ID)
    credit_dir.chmod(0o500)
    try:
        _assert_allows_with_one_line(run_skill_part_gate(GATED_COMMAND, config_dir))
    finally:
        credit_dir.chmod(0o700)


def test_the_gate_creates_the_context_credit_dir(config_dir):
    result = run_skill_part_gate(GATED_COMMAND, config_dir, agent_id=probe.SUBAGENT_AGENT_ID)

    assert skill_part_deny_reason(result) is not None
    assert skill_part_credit_dir(config_dir, probe.MAIN_SESSION_ID, probe.SUBAGENT_AGENT_ID).is_dir()


def test_without_claude_config_dir_the_gate_reads_the_home_config_dir(tmp_path):
    config_dir = tmp_path / ".claude"
    write_gated_skill(config_dir / "skills", SKILL_PART_NAMES)

    reason = skill_part_deny_reason(
        run_skill_part_gate(GATED_COMMAND, config_dir, extra_env={"CLAUDE_CONFIG_DIR": "", "HOME": str(tmp_path)})
    )

    assert first_markdown_path_in(reason) == skill_part_spine_path(config_dir)
