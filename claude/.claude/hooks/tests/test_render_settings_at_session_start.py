"""Tests for render-settings-at-session-start.sh, which renders the session's account and shows what the render said."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from helpers import (
    HOOKS_DIR,
    SCRIPTS_DIR,
    run_additional_context_session_start_hook,
    session_start_matchers_registering,
    session_start_registered_timeouts,
)

from ._cursor_payloads import build_spec

_HOOK = HOOKS_DIR / "render-settings-at-session-start.sh"
_BASE = {"otherKey": "base-value"}


def _stale_account(tmp_path: Path) -> tuple[Path, Path]:
    """A HOME holding the scripts, and an account outside it whose settings.json predates its base."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "scripts").symlink_to(SCRIPTS_DIR)
    account = tmp_path / "account"
    account.mkdir()
    (account / "settings.base.json").write_text(json.dumps(_BASE))
    (account / "settings.json").write_text(json.dumps({"theme": "dark"}))
    return home, account


def _run_hook(home: Path, account: Path, payload: dict) -> subprocess.CompletedProcess:
    return run_additional_context_session_start_hook(
        _HOOK, payload, home, extra_env={"CLAUDE_CONFIG_DIR": str(account)}
    )


def _start_session(home: Path, account: Path, source: str) -> subprocess.CompletedProcess:
    return _run_hook(home, account, {"hook_event_name": "SessionStart", "source": source})


def _system_message(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert set(payload) == {"systemMessage"}
    return payload["systemMessage"]


@pytest.mark.parametrize("source", ["startup", "resume"])
def test_renders_the_account_and_reports_the_renders_disclosure(tmp_path: Path, source: str) -> None:
    home, account = _stale_account(tmp_path)

    message = _system_message(_start_session(home, account, source))

    assert message == (
        f"render-settings.sh: this render changed settings.json in {account} -- carried forward top-level keys: theme"
    )
    assert json.loads((account / "settings.json").read_text()) == {**_BASE, "theme": "dark"}


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"hook_event_name": "SessionStart", "source": "clear"}, id="clear"),
        pytest.param({"hook_event_name": "SessionStart", "source": "compact"}, id="compact"),
        pytest.param({"hook_event_name": "SessionStart"}, id="no-source"),
        pytest.param({"hook_event_name": "SessionEnd", "source": "startup"}, id="another-event"),
        pytest.param(build_spec("session_start", Path("/workspace")).cursor, id="cursor-session-start"),
    ],
)
def test_a_payload_the_hook_filters_out_renders_nothing(tmp_path: Path, payload: dict) -> None:
    home, account = _stale_account(tmp_path)
    prior_bytes = (account / "settings.json").read_bytes()

    result = _run_hook(home, account, payload)

    assert result.returncode == 0, result.stderr
    assert result.stdout == b""
    assert (account / "settings.json").read_bytes() == prior_bytes


def test_a_refused_overlay_is_reported_as_valid_json_and_exits_0(tmp_path: Path) -> None:
    """The refusal holds double quotes and is followed by a second line, which pasted-in JSON would break on."""
    home, account = _stale_account(tmp_path)
    (account / "settings.overlay.json").write_text(json.dumps({"model": "opus"}))

    message = _system_message(_start_session(home, account, "startup"))

    first_line, second_line = message.splitlines()
    assert "has top-level keys outside" in first_line
    assert '"What to put in settings.overlay.json"' in first_line
    assert second_line.startswith("ensure-settings-render.sh: render of ")


def test_an_up_to_date_account_prints_nothing(tmp_path: Path) -> None:
    home, account = _stale_account(tmp_path)
    _start_session(home, account, "startup")

    result = _start_session(home, account, "startup")

    assert result.returncode == 0, result.stderr
    assert result.stdout == b""


def test_registered_for_startup_and_resume_with_a_10_second_timeout() -> None:
    assert session_start_matchers_registering(_HOOK.name) == ["startup|resume"]
    assert session_start_registered_timeouts(_HOOK.name) == [10]
