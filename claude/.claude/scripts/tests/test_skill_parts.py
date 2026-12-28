"""skill_parts.py's command line: what `clear` may remove, and the id validator it shares with the bash hooks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import skill_part_probe_records as probe
import skill_parts
from helpers import (
    HOOKS_DIR,
    SCRIPTS_DIR,
    SKILL_PART_REFUSED_LINK_POSITIONS,
    SKILL_PART_REFUSED_LINK_TARGETS,
    assert_one_stderr_line,
    plant_refused_skill_part_link,
    skill_part_credit_dir,
    skill_part_credit_root,
    write_skill_part_credit,
)

_SCRIPT = SCRIPTS_DIR / "skill_parts.py"


def _run(*args: str, stdin: bytes = b"") -> subprocess.CompletedProcess:
    """Run the script as the hook does."""
    result = subprocess.run([sys.executable, "-I", str(_SCRIPT), *args], input=stdin, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout == b""
    return result


def _clear(config_dir: Path, *, session_id: str = probe.MAIN_SESSION_ID, context: str | None = "main"):
    context_args = [] if context is None else [f"--context={context}"]
    return _run("clear", f"--config-dir={config_dir}", f"--session={session_id}", *context_args)


def _record(config_dir: Path, payload: dict, *, session_id: str = probe.MAIN_SESSION_ID, context: str = "main"):
    return _run(
        "record",
        f"--config-dir={config_dir}",
        f"--session={session_id}",
        f"--context={context}",
        stdin=json.dumps(payload, ensure_ascii=False).encode(),
    )


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "config"
    directory.mkdir()
    return directory


@pytest.mark.parametrize("context_argument", ["main", None], ids=["named", "omitted"])
def test_clear_removes_one_contexts_credit_and_no_other(config_dir, context_argument):
    main_credit = write_skill_part_credit(config_dir, probe.MAIN_SESSION_ID)
    subagent_credit = write_skill_part_credit(config_dir, probe.MAIN_SESSION_ID, probe.SUBAGENT_AGENT_ID)
    other_session_credit = write_skill_part_credit(config_dir, probe.FORK_SESSION_ID)

    result = _clear(config_dir, context=context_argument)

    assert result.stderr == b""
    assert not main_credit.exists()
    assert subagent_credit.exists()
    assert other_session_credit.exists()


@pytest.mark.parametrize(
    ("session_id", "context"),
    [(probe.MAIN_SESSION_ID, ".."), ("..", "main"), (probe.MAIN_SESSION_ID, ""), ("", "main")],
    ids=["context-dot-dot", "session-dot-dot", "context-empty", "session-empty"],
)
def test_clear_refuses_an_id_that_would_reach_outside_the_session(config_dir, session_id, context):
    credit = write_skill_part_credit(config_dir, probe.MAIN_SESSION_ID)

    result = _clear(config_dir, session_id=session_id, context=context)

    assert_one_stderr_line(result)
    assert credit.exists()


@pytest.mark.parametrize("target_kind", SKILL_PART_REFUSED_LINK_TARGETS)
@pytest.mark.parametrize("position", SKILL_PART_REFUSED_LINK_POSITIONS)
def test_a_clear_a_refused_layout_blocks_removes_nothing(config_dir, position, target_kind):
    plant_refused_skill_part_link(
        config_dir, position, target_kind, session_id=probe.MAIN_SESSION_ID, part_name="ALPHA.md"
    )
    credit_dir = skill_part_credit_dir(config_dir, probe.MAIN_SESSION_ID)
    # Where the layout leaves a place to put one, a second credit that a clear following the link would remove.
    if position == "part" or target_kind == "directory":
        credit_dir.mkdir(parents=True, exist_ok=True)
        (credit_dir / "BETA_2.md").write_text("")
    entries_before = sorted(config_dir.parent.rglob("*"))

    result = _clear(config_dir)

    assert_one_stderr_line(result)
    assert sorted(config_dir.parent.rglob("*")) == entries_before


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores the mode")
def test_a_clear_whose_removal_fails_logs_one_line(config_dir):
    credit = write_skill_part_credit(config_dir, probe.MAIN_SESSION_ID)
    credit.parent.chmod(0o500)
    try:
        result = _clear(config_dir)

        assert_one_stderr_line(result)
        assert credit.exists()
    finally:
        credit.parent.chmod(0o700)


def test_an_id_starting_with_a_dash_is_not_read_as_a_flag(config_dir):
    part_path = "/placeholder/skills/code-review/parts/ALPHA.md"

    result = _record(config_dir, probe.claude_read_payload(part_path), session_id="-s", context="-c")

    assert result.stderr == b""
    assert (skill_part_credit_dir(config_dir, "-s", "-c") / "ALPHA.md").is_file()


@pytest.mark.parametrize(("session_id", "context"), [("..", "main"), (probe.MAIN_SESSION_ID, "../x")])
def test_record_with_an_unsafe_id_logs_one_line_and_writes_nothing(config_dir, session_id, context):
    result = _record(config_dir, probe.claude_read_payload(), session_id=session_id, context=context)

    assert_one_stderr_line(result)
    assert not skill_part_credit_root(config_dir).exists()


@pytest.mark.parametrize("stdin", [b"", b"not json", b"\xff\xfe\xff", b"[" * 100_000], ids=["empty", "text", "bytes", "deep"])
def test_record_of_an_unreadable_payload_logs_one_line(config_dir, stdin):
    result = _run(
        "record",
        f"--config-dir={config_dir}",
        f"--session={probe.MAIN_SESSION_ID}",
        "--context=main",
        stdin=stdin,
    )

    assert_one_stderr_line(result)
    assert not skill_part_credit_root(config_dir).exists()


@pytest.mark.parametrize("payload", [{}, {"tool_input": "text"}, {"tool_input": {"file_path": 7}}, []])
def test_record_of_a_payload_with_no_file_path_writes_nothing(config_dir, payload):
    result = _record(config_dir, payload)

    assert result.stderr == b""
    assert not skill_part_credit_root(config_dir).exists()


@pytest.mark.parametrize(("key", "value"), [("offset", "1"), ("limit", "100")])
def test_a_range_that_is_not_a_number_is_not_a_whole_read(config_dir, tmp_path, key, value):
    # The part must exist: an unreadable path is uncredited whatever `limit` holds.
    part_file = tmp_path / "skills" / "code-review" / "parts" / "ALPHA.md"
    part_file.parent.mkdir(parents=True)
    part_file.write_text("# Alpha\n")
    payload = probe.claude_read_payload(str(part_file))
    payload["tool_input"][key] = value

    _record(config_dir, payload)

    assert not skill_part_credit_root(config_dir).exists()


# ------------------------------------------------------------------ #
# The id validator                                                    #
# ------------------------------------------------------------------ #

_ID_CORPUS = [
    *(chr(code_point) for code_point in range(1, 128)),
    *probe.INVALID_IDS.values(),
    probe.MAIN_SESSION_ID,
    probe.SUBAGENT_AGENT_ID,
    "-leading-dash",
    "under_score",
    "trailing-newline\n",
    "two\nlines",
]


def test_the_bash_and_python_id_validators_agree():
    bash_body = (
        '. "$1"; shift; for candidate in "$@"; do '
        'if _lib_valid_session_id_component "$candidate"; then printf 1; else printf 0; fi; done'
    )
    bash_result = subprocess.run(
        ["bash", "-c", bash_body, "bash", str(HOOKS_DIR / "_lib.sh"), *_ID_CORPUS],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bash_result.returncode == 0, bash_result.stderr

    python_verdicts = "".join("1" if skill_parts.is_safe_component(candidate) else "0" for candidate in _ID_CORPUS)

    assert bash_result.stdout == python_verdicts
    assert "1" in python_verdicts and "0" in python_verdicts
