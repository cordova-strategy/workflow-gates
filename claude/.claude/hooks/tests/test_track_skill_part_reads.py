"""track-skill-part-reads.sh: which Reads it credits, what it refuses to write, and its compact arm."""

from __future__ import annotations

import ast
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import skill_part_probe_records as probe
from helpers import (
    GATED_SKILL_NAME,
    REPO_ROOT,
    SKILL_PART_REFUSED_LINK_POSITIONS,
    SKILL_PART_REFUSED_LINK_TARGETS,
    path_with_failing_tool_shim,
    plant_refused_skill_part_link,
    skill_part_credit_dir,
    skill_part_credit_root,
    write_skill_part_credit,
)

from ._cursor_payloads import make_shim_env
from ._skill_part_helpers import (
    SKILL_PART_NAMES,
    SKILL_PART_RECORDER_HOOK,
    link_config_dir,
    make_skill_parts_config_dir,
    record_through_shim,
    run_skill_part_hook,
    skill_part_path,
    skill_part_spine_path,
    write_gated_skill,
)

_NO_RESPONSE_KEY = object()


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    return make_skill_parts_config_dir(tmp_path, SKILL_PART_NAMES)


def _part(config_dir: Path, part_name: str = "ALPHA.md") -> str:
    return skill_part_path(config_dir, part_name)


def _record(payload: dict | str, config_dir: Path, **kwargs):
    """Run the recorder and assert the two things every run of it keeps: exit 0 and an empty stdout."""
    result = run_skill_part_hook(SKILL_PART_RECORDER_HOOK, payload, config_dir, **kwargs)
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    return result


def _credits(config_dir: Path) -> list[str]:
    root = skill_part_credit_root(config_dir)
    return sorted(str(path.relative_to(root)) for path in root.rglob("*") if not path.is_dir())


def _credit_name(session_id: str = probe.MAIN_SESSION_ID, context: str = "main", part_name: str = "ALPHA.md") -> str:
    return f"{session_id}/{context}/{GATED_SKILL_NAME}/{part_name}"


@pytest.mark.parametrize(
    ("agent_id", "context"),
    [(None, "main"), (probe.SUBAGENT_AGENT_ID, probe.SUBAGENT_AGENT_ID)],
    ids=["main", "subagent"],
)
def test_a_whole_read_writes_an_empty_credit_file_for_its_context(config_dir, agent_id, context):
    result = _record(probe.claude_read_payload(_part(config_dir), agent_id=agent_id), config_dir)

    assert result.stderr == ""
    assert _credits(config_dir) == [_credit_name(context=context)]
    assert (skill_part_credit_dir(config_dir, probe.MAIN_SESSION_ID, context) / "ALPHA.md").read_bytes() == b""


@pytest.mark.parametrize(
    "response",
    [
        _NO_RESPONSE_KEY,
        {},
        "",
        {"type": "error", "message": "placeholder error"},
        42,
        "File unchanged since last read.",
    ],
    ids=["absent", "empty-object", "empty-string", "error", "unrecognized", "stub-like"],
)
def test_the_response_body_does_not_decide_the_credit(config_dir, response):
    # Refusing a stub would leave a deny no Read clears.
    payload = probe.claude_read_payload(_part(config_dir))
    if response is _NO_RESPONSE_KEY:
        del payload["tool_response"]
    else:
        payload["tool_response"] = response

    _record(payload, config_dir)

    assert _credits(config_dir) == [_credit_name()]


@pytest.mark.parametrize("tool_name", ["Write", "Edit", "Bash"])
def test_a_payload_naming_another_tool_is_not_credited(config_dir, tool_name):
    payload = probe.claude_read_payload(_part(config_dir))

    result = _record({**payload, "tool_name": tool_name}, config_dir)

    assert result.stderr == ""
    assert not skill_part_credit_root(config_dir).exists()
    _record(payload, config_dir)
    assert _credits(config_dir) == [_credit_name()]


@pytest.mark.parametrize(("offset", "credited"), [(0, True), (1, True), (2, False)])
def test_an_offset_above_one_is_not_a_whole_read(config_dir, offset, credited):
    _record(probe.claude_read_payload(_part(config_dir), offset=offset), config_dir)

    assert _credits(config_dir) == ([_credit_name()] if credited else [])


@pytest.mark.parametrize(
    ("content", "limit", "credited"),
    [
        ("a\nb\nc\n", 4, True),
        ("a\nb\nc\n", 3, False),
        ("a\nb\nc", 3, True),
        ("a\nb\nc", 2, False),
    ],
    ids=["final-newline-at-count", "final-newline-one-short", "no-final-newline-at-count", "no-final-newline-one-short"],
)
def test_a_limit_must_reach_the_files_line_count(config_dir, content, limit, credited):
    Path(_part(config_dir)).write_text(content)

    _record(probe.claude_read_payload(_part(config_dir), limit=limit), config_dir)

    assert _credits(config_dir) == ([_credit_name()] if credited else [])


def test_a_limit_read_of_a_file_gone_at_record_time_is_not_credited(config_dir):
    Path(_part(config_dir)).unlink()

    _record(probe.claude_read_payload(_part(config_dir), limit=1000), config_dir)

    assert _credits(config_dir) == []


_REFUSED_PATH_SUFFIXES = {
    "skill-dot-dot": "skills/../parts/ALPHA.md",
    "name-dot-dot": "skills/code-review/parts/..",
    "name-holding-dot-dot": "skills/code-review/parts/AL..PHA.md",
    "skill-embedded-slash": "skills/code/review/parts/ALPHA.md",
    "name-embedded-slash": "skills/code-review/parts/AL/PHA.md",
    "skill-newline": "skills/code\nreview/parts/ALPHA.md",
    "name-newline": "skills/code-review/parts/ALPHA\n.md",
    "name-trailing-newline": "skills/code-review/parts/ALPHA.md\n",
    "skill-nul": "skills/code\0review/parts/ALPHA.md",
    "name-nul": "skills/code-review/parts/ALPHA\0.md",
    "trailing-slash": "skills/code-review/parts/ALPHA.md/",
    "not-markdown": "skills/code-review/parts/ALPHA.txt",
    "one-level-deeper": "skills/code-review/parts/sub/ALPHA.md",
    "not-under-skills": "agents/code-review/parts/ALPHA.md",
    # Holds `/parts/`, so the hook's first filter passes it and only the directory rule refuses it.
    "not-under-parts": "parts/skills/code-review/notes/ALPHA.md",
    **{f"refused-name-{name}": f"skills/code-review/parts/{name}" for name in probe.REFUSED_PART_NAMES},
}


@pytest.mark.parametrize("suffix", _REFUSED_PATH_SUFFIXES.values(), ids=_REFUSED_PATH_SUFFIXES.keys())
def test_a_path_that_is_not_a_part_is_not_credited(config_dir, suffix):
    result = _record(probe.claude_read_payload(f"{config_dir}/{suffix}"), config_dir)

    assert result.stderr == ""
    assert not skill_part_credit_root(config_dir).exists()


def test_a_whole_read_of_the_spine_is_not_credited(config_dir):
    result = _record(probe.claude_read_payload(skill_part_spine_path(config_dir)), config_dir)

    assert result.stderr == ""
    assert not skill_part_credit_root(config_dir).exists()


def test_another_skills_part_is_credited_under_that_skill_only(config_dir):
    (other_part,) = write_gated_skill(config_dir / "skills", ("ALPHA.md",), skill="other-skill")

    _record(probe.claude_read_payload(str(other_part)), config_dir)

    assert _credits(config_dir) == [f"{probe.MAIN_SESSION_ID}/main/other-skill/ALPHA.md"]


def test_a_read_through_a_linked_skills_dir_is_credited(tmp_path):
    config_dir = make_skill_parts_config_dir(tmp_path, SKILL_PART_NAMES, link_skills=True)

    _record(probe.claude_read_payload(_part(config_dir)), config_dir)

    assert _credits(config_dir) == [_credit_name()]


def test_a_config_dir_that_is_itself_a_link_is_accepted(config_dir):
    linked = link_config_dir(config_dir)

    result = _record(probe.claude_read_payload(_part(linked)), linked)

    assert result.stderr == ""
    assert _credits(config_dir) == [_credit_name()]


@pytest.mark.parametrize("target_kind", SKILL_PART_REFUSED_LINK_TARGETS)
@pytest.mark.parametrize("position", SKILL_PART_REFUSED_LINK_POSITIONS)
def test_a_symlink_on_the_credit_path_is_not_written_through(config_dir, position, target_kind):
    plant_refused_skill_part_link(
        config_dir, position, target_kind, session_id=probe.MAIN_SESSION_ID, part_name="ALPHA.md"
    )
    entries_before = sorted(config_dir.parent.rglob("*"))

    result = _record(probe.claude_read_payload(_part(config_dir)), config_dir)

    assert len(result.stderr.splitlines()) == 1, result.stderr
    assert sorted(config_dir.parent.rglob("*")) == entries_before


def test_an_empty_agent_id_is_the_main_context(config_dir):
    _record({**probe.claude_read_payload(_part(config_dir)), "agent_id": ""}, config_dir)

    assert _credits(config_dir) == [_credit_name()]


@pytest.mark.parametrize("invalid_id", probe.INVALID_IDS.values(), ids=probe.INVALID_IDS.keys())
def test_an_invalid_session_id_writes_nothing(config_dir, invalid_id):
    _record(probe.claude_read_payload(_part(config_dir), session_id=invalid_id), config_dir)

    assert not skill_part_credit_root(config_dir).exists()


@pytest.mark.parametrize(
    "invalid_id",
    [value for value in probe.INVALID_IDS.values() if value],
    ids=[name for name, value in probe.INVALID_IDS.items() if value],
)
def test_an_invalid_agent_id_writes_nothing(config_dir, invalid_id):
    _record(probe.claude_read_payload(_part(config_dir), agent_id=invalid_id), config_dir)

    assert not skill_part_credit_root(config_dir).exists()


@pytest.mark.parametrize(
    ("stdin", "stderr_lines"), [("", 0), ('not json, naming /parts/ and "compact"', 1)], ids=["empty", "malformed"]
)
def test_unreadable_input_exits_zero_and_writes_nothing(config_dir, stdin, stderr_lines):
    result = _record(stdin, config_dir)

    assert len(result.stderr.splitlines()) == stderr_lines, result.stderr
    assert not skill_part_credit_root(config_dir).exists()


def test_a_payload_carrying_raw_non_ascii_bytes_is_credited(config_dir):
    content = "# Placeholder § heading\nplaceholder — line\n"
    Path(_part(config_dir)).write_text(content, encoding="utf-8")
    payload = probe.claude_read_payload(_part(config_dir), limit=content.count("\n") + 1)
    payload["tool_response"]["file"]["content"] = content

    result = _record(json.dumps(payload, ensure_ascii=False), config_dir)

    assert result.stderr == ""
    assert _credits(config_dir) == [_credit_name()]


def test_a_failed_credit_write_logs_one_line(config_dir):
    skill_part_credit_root(config_dir).write_text("a file where the credit directory goes\n")

    result = _record(probe.claude_read_payload(_part(config_dir)), config_dir)

    assert len(result.stderr.splitlines()) == 1, result.stderr


def test_a_recorder_that_exits_non_zero_is_logged_once(config_dir, tmp_path):
    failing_python = path_with_failing_tool_shim(tmp_path / "stub-bin", "python3")

    result = _record(probe.claude_read_payload(_part(config_dir)), config_dir, extra_env={"PATH": failing_python})

    assert len(result.stderr.splitlines()) == 1, result.stderr
    assert _credits(config_dir) == []


# Without its library the hook logs one line, unless the payload stops it before it loads the library.
@pytest.mark.parametrize(
    ("read_path", "stderr_lines"), [(_part, 1), (skill_part_spine_path, 0)], ids=["part-read", "other-read"]
)
def test_a_recorder_without_its_library_exits_zero(config_dir, tmp_path, read_path, stderr_lines):
    isolated_hook = tmp_path / SKILL_PART_RECORDER_HOOK.name
    shutil.copy2(SKILL_PART_RECORDER_HOOK, isolated_hook)

    result = run_skill_part_hook(isolated_hook, probe.claude_read_payload(read_path(config_dir)), config_dir)

    assert result.returncode == 0, result.stderr
    assert len(result.stderr.splitlines()) == stderr_lines, result.stderr
    assert not skill_part_credit_root(config_dir).exists()


def test_an_unresolvable_config_dir_writes_nothing(config_dir, tmp_path):
    working_dir = tmp_path / "working-dir"
    working_dir.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    entries_before = sorted(tmp_path.rglob("*"))

    _record(
        probe.claude_read_payload(_part(config_dir)),
        config_dir,
        extra_env={"CLAUDE_CONFIG_DIR": "relative/config", "HOME": str(home_dir)},
        cwd=working_dir,
    )

    assert sorted(tmp_path.rglob("*")) == entries_before


def test_parallel_reads_in_one_message_each_credit(config_dir):
    payloads = [probe.claude_read_payload(_part(config_dir, part_name)) for part_name in SKILL_PART_NAMES]

    with ThreadPoolExecutor(max_workers=len(payloads)) as pool:
        list(pool.map(lambda payload: _record(payload, config_dir), payloads))

    assert _credits(config_dir) == [_credit_name(part_name=part_name) for part_name in SKILL_PART_NAMES]


# ------------------------------------------------------------------ #
# Compact arm                                                         #
# ------------------------------------------------------------------ #

_MAIN_CREDIT = _credit_name()
_SUBAGENT_CREDIT = _credit_name(context=probe.SUBAGENT_AGENT_ID)
_OTHER_SESSION_CREDIT = _credit_name(session_id=probe.FORK_SESSION_ID)
_SEEDED_CREDITS = sorted([_MAIN_CREDIT, _SUBAGENT_CREDIT, _OTHER_SESSION_CREDIT])


def _seed_credits(config_dir: Path) -> None:
    write_skill_part_credit(config_dir, probe.MAIN_SESSION_ID)
    write_skill_part_credit(config_dir, probe.MAIN_SESSION_ID, probe.SUBAGENT_AGENT_ID)
    write_skill_part_credit(config_dir, probe.FORK_SESSION_ID)


@pytest.mark.parametrize(
    ("agent_id", "cleared_credit"),
    [(None, _MAIN_CREDIT), (probe.SUBAGENT_AGENT_ID, _SUBAGENT_CREDIT)],
    ids=["main", "subagent"],
)
def test_a_compaction_clears_only_the_context_it_names(config_dir, agent_id, cleared_credit):
    _seed_credits(config_dir)

    result = _record(probe.claude_session_start_payload("compact", agent_id=agent_id), config_dir)

    assert result.stderr == ""
    assert _credits(config_dir) == [credit for credit in _SEEDED_CREDITS if credit != cleared_credit]


@pytest.mark.parametrize("source", ["startup", "resume", "clear", "fork", None])
def test_no_other_session_start_source_clears(config_dir, source):
    _seed_credits(config_dir)
    payload = probe.claude_session_start_payload(source or "startup")
    if source is None:
        del payload["source"]
    # Carries the text the hook's first filter looks for, so only the `source` check stands between it and a clear.
    payload["placeholder_note"] = "compact"

    result = _record(payload, config_dir)

    assert result.stderr == ""
    assert _credits(config_dir) == _SEEDED_CREDITS


def test_a_compaction_of_a_context_with_no_credit_is_silent(config_dir):
    result = _record(probe.claude_session_start_payload("compact"), config_dir)

    assert result.stderr == ""
    assert not skill_part_credit_root(config_dir).exists()


def test_a_refused_clear_logs_one_line_and_leaves_the_credit(config_dir):
    plant_refused_skill_part_link(
        config_dir, "part", "file", session_id=probe.MAIN_SESSION_ID, part_name="ALPHA.md"
    )
    (skill_part_credit_dir(config_dir, probe.MAIN_SESSION_ID) / "BETA_2.md").write_text("")
    credits_before = _credits(config_dir)

    result = _record(probe.claude_session_start_payload("compact"), config_dir)

    assert len(result.stderr.splitlines()) == 1, result.stderr
    assert _credits(config_dir) == credits_before


# ------------------------------------------------------------------ #
# A payload field that cannot be read                                 #
# ------------------------------------------------------------------ #


@pytest.mark.parametrize("event", ["read", "compaction"])
def test_a_failed_field_read_is_not_taken_for_an_absent_field(config_dir, tmp_path, event):
    _seed_credits(config_dir)
    if event == "read":
        payload = probe.claude_read_payload(_part(config_dir, "BETA_2.md"), agent_id=probe.SUBAGENT_AGENT_ID)
    else:
        payload = probe.claude_session_start_payload("compact", agent_id=probe.SUBAGENT_AGENT_ID)
    # Only a jq program that reads `agent_id` fails, as one failed call among several would.
    failing_jq = path_with_failing_tool_shim(tmp_path / "stub-bin", "jq", "*agent_id*")

    result = _record(payload, config_dir, extra_env={"PATH": failing_jq})

    assert len(result.stderr.splitlines()) == 1, result.stderr
    assert _credits(config_dir) == _SEEDED_CREDITS


# ------------------------------------------------------------------ #
# Cursor                                                              #
# ------------------------------------------------------------------ #


@pytest.fixture
def shim_env(tmp_path: Path):
    env = make_shim_env(tmp_path)
    write_gated_skill(env.config_dir / "skills", SKILL_PART_NAMES)
    return env


@pytest.mark.parametrize(
    "content_length",
    [probe.CURSOR_WHOLE_CONTENT_LENGTH, probe.CURSOR_RANGED_CONTENT_LENGTH],
    ids=["whole", "ranged"],
)
def test_a_cursor_read_through_the_shim_credits_under_the_conversation_id(shim_env, tmp_path, content_length):
    """The ranged case is an accepted gap: the payload carries neither `offset` nor `limit`, so it credits as whole.

    require-skill-part-read.sh's header and `docs/cursor-adapter.md` § "Parity with Claude Code" record it.
    """
    payload = probe.cursor_read_payload(
        _part(shim_env.config_dir), content_length=content_length, workspace_root=str(tmp_path)
    )

    record_through_shim(shim_env, payload)

    assert _credits(shim_env.config_dir) == [_credit_name(session_id=probe.CURSOR_CONVERSATION_ID)]


def test_a_cursor_read_carrying_offset_and_limit_is_not_credited(shim_env, tmp_path):
    ranged = probe.cursor_ranged_input_read_payload(
        _part(shim_env.config_dir), offset=1, limit=1, workspace_root=str(tmp_path)
    )

    record_through_shim(shim_env, ranged)

    assert _credits(shim_env.config_dir) == []
    record_through_shim(shim_env, probe.cursor_read_payload(_part(shim_env.config_dir), workspace_root=str(tmp_path)))
    assert _credits(shim_env.config_dir) == [_credit_name(session_id=probe.CURSOR_CONVERSATION_ID)]


def test_an_untranslated_cursor_read_credits_under_its_native_session_id(config_dir):
    """The input of the copy Cursor's Claude Code import runs."""
    _record(probe.cursor_read_payload(_part(config_dir)), config_dir)

    assert _credits(config_dir) == [_credit_name(session_id=probe.CURSOR_NATIVE_SESSION_ID)]


# ------------------------------------------------------------------ #
# Redaction of the recorded shapes                                    #
# ------------------------------------------------------------------ #

_MACHINE_DETAIL_MARKERS = (
    "/Users/", "/home/", "/root/", "/private/", "/Volumes/", "\\Users\\", "claude-accounts", "@",
)


@pytest.mark.parametrize(
    "path",
    [Path(probe.__file__), REPO_ROOT / "docs" / "skill-part-loading-behavior.md"],
    ids=["fixture-module", "findings-doc"],
)
def test_the_recorded_shapes_carry_no_machine_path_or_address(path):
    text = path.read_text()

    assert [marker for marker in _MACHINE_DETAIL_MARKERS if marker in text] == []


def test_every_absolute_path_in_the_fixture_module_is_a_placeholder():
    tree = ast.parse(Path(probe.__file__).read_text())
    absolute_paths = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("/")
    ]

    assert absolute_paths, "no absolute path found, so the scan has drifted from the module"
    assert [path for path in absolute_paths if not path.startswith("/placeholder/")] == []
