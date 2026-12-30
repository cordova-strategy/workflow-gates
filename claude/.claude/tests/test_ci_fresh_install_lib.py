"""Direct tests for _ci-fresh-install-lib.sh: README blocks, install logs, gate decisions and the uv digest."""
from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest
from ci_fresh_install_helpers import (
    ADDING,
    ALREADY_REGISTERED,
    INSTALL_WARNING,
    INSTALLING,
    RE_REGISTERING,
    run_fresh_install_lib,
)
from helpers import completed_process_output, install_shell_exec_guard


@pytest.fixture(autouse=True)
def _guard_shell_exec(monkeypatch):
    """This tree has no conftest, so each module installs the guard itself."""
    install_shell_exec_guard(monkeypatch)


_START = "<!-- ci-fresh-install: demo — start -->"
_END = "<!-- ci-fresh-install: demo — end -->"
_FENCE = "```bash\nfirst command\nsecond command\n```"


def _extract(tmp_path: Path, readme_text: str):
    readme = tmp_path / "README.md"
    readme.write_text(readme_text, encoding="utf-8")
    return run_fresh_install_lib('extract_readme_block "$1" demo', str(readme))


def test_extracts_the_lines_of_the_fence_between_the_markers(tmp_path: Path) -> None:
    result = _extract(tmp_path, f"intro\n{_START}\n{_FENCE}\n{_END}\n```bash\nlater command\n```\n")

    assert result.returncode == 0, completed_process_output(result)
    assert result.stdout == "first command\nsecond command\n"


@pytest.mark.parametrize(
    "readme_text",
    [
        pytest.param(f"{_FENCE}\n{_END}\n", id="start-marker-missing"),
        pytest.param(f"{_START}\n{_FENCE}\n", id="end-marker-missing"),
        pytest.param(f"{_START}\n{_FENCE}\n{_END}\n{_START}\n", id="start-marker-twice"),
        pytest.param(f"{_START}\n{_FENCE}\n{_END}\n{_END}\n", id="end-marker-twice"),
        pytest.param(f"{_END}\n{_FENCE}\n{_START}\n", id="end-before-start"),
        pytest.param(f"{_START}\n{_END}\n", id="nothing-between"),
        pytest.param(f"{_START}\n```bash\n```\n{_END}\n", id="empty-fence"),
        pytest.param(f"{_START}\n```bash\n\n```\n{_END}\n", id="blank-fence"),
        pytest.param(f"{_START}\nfirst command\n{_END}\n", id="no-fence"),
        pytest.param(f"{_START}\nprose\n{_FENCE}\n{_END}\n", id="prose-before-the-fence"),
        pytest.param(f"{_START}\n{_FENCE}\n{_FENCE}\n{_END}\n", id="two-fences"),
    ],
)
def test_rejects_a_malformed_block(tmp_path: Path, readme_text: str) -> None:
    result = _extract(tmp_path, readme_text)

    assert result.returncode == 1, completed_process_output(result)
    assert result.stdout == ""
    assert "ERROR:" in result.stderr


def test_rejects_an_unreadable_readme(tmp_path: Path) -> None:
    result = run_fresh_install_lib('extract_readme_block "$1" demo', str(tmp_path / "absent.md"))

    assert result.returncode == 1, completed_process_output(result)
    assert "cannot read" in result.stderr


_MARKETPLACE_REGISTERED_LINE = f"  ✓ claude-config ({ALREADY_REGISTERED})"
_PLUGIN_INSTALLED_PHRASE = "@claude-config (already installed)"
_PLUGIN_INSTALLED_LINE = f"  ✓ x{_PLUGIN_INSTALLED_PHRASE}"
_REGISTERED_LINE = f"{_MARKETPLACE_REGISTERED_LINE}\n{_PLUGIN_INSTALLED_LINE}"


def _check_log(tmp_path: Path, function: str, log_text: str):
    log = tmp_path / "install.log"
    log.write_text(log_text, encoding="utf-8")
    return run_fresh_install_lib(f'{function} "$1"', str(log))


@pytest.mark.parametrize(
    ("function", "log_text"),
    [
        pytest.param("check_install_log_has_no_warning", f"=== claude-config Setup ===\n  {ADDING} x\n", id="first"),
        pytest.param("check_second_install_log", f"{_REGISTERED_LINE}\n  → managing PATH setup\n", id="second"),
    ],
)
def test_accepts_a_good_install_log(tmp_path: Path, function: str, log_text: str) -> None:
    result = _check_log(tmp_path, function, log_text)

    assert result.returncode == 0, completed_process_output(result)


@pytest.mark.parametrize(
    ("function", "log_text"),
    [
        pytest.param(
            "check_install_log_has_no_warning", f"[install] {INSTALL_WARNING} pgrep not found\n", id="first-warning"
        ),
        pytest.param(
            "check_install_log_has_no_warning",
            f"_config.sh: {INSTALL_WARNING} schema file not found or unreadable: x\n",
            id="first-warning-without-the-install-prefix",
        ),
        pytest.param("check_install_log_has_no_warning", "", id="first-empty-log"),
        pytest.param(
            "check_second_install_log", f"{_REGISTERED_LINE}\n[install] {INSTALL_WARNING} x\n", id="second-warning"
        ),
        pytest.param("check_second_install_log", "nothing about registration\n", id="second-not-registered"),
        pytest.param("check_second_install_log", f"{_REGISTERED_LINE}\n  {ADDING} x (y)\n", id="second-adds"),
        pytest.param(
            "check_second_install_log", f"{_REGISTERED_LINE}\n  {RE_REGISTERING} x: a\n", id="second-re-registers"
        ),
        pytest.param("check_second_install_log", f"{_REGISTERED_LINE}\n  {INSTALLING} x@y\n", id="second-installs"),
    ],
)
def test_rejects_a_bad_install_log(tmp_path: Path, function: str, log_text: str) -> None:
    result = _check_log(tmp_path, function, log_text)

    assert result.returncode == 1, completed_process_output(result)
    assert "ERROR:" in result.stderr


@pytest.mark.parametrize(
    ("log_text", "missing_phrase"),
    [
        pytest.param(f"{_PLUGIN_INSTALLED_LINE}\n", ALREADY_REGISTERED, id="no-marketplace-report"),
        pytest.param(f"{_MARKETPLACE_REGISTERED_LINE}\n", _PLUGIN_INSTALLED_PHRASE, id="no-plugin-report"),
    ],
)
def test_names_the_report_a_second_install_log_lacks(tmp_path: Path, log_text: str, missing_phrase: str) -> None:
    result = _check_log(tmp_path, "check_second_install_log", log_text)

    assert result.returncode == 1, completed_process_output(result)
    assert f"did not report '{missing_phrase}'" in result.stderr


_DENY_REASON = "Commit — the currently staged changes have not been reviewed."


def _hook_reply(decision: str, reason: str) -> str:
    output = {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}
    return json.dumps({"hookSpecificOutput": output})


def _check_decisions(commit_reply: str, status_reply: str):
    return run_fresh_install_lib('check_gate_decisions /gate-repo "$1" "$2"', commit_reply, status_reply)


def test_accepts_a_denied_commit_and_a_silent_git_status() -> None:
    result = _check_decisions(_hook_reply("deny", _DENY_REASON), "")

    assert result.returncode == 0, completed_process_output(result)


@pytest.mark.parametrize(
    ("commit_reply", "status_reply", "message"),
    [
        pytest.param("", "", "said nothing about an unreviewed git commit in /gate-repo", id="silent-on-commit"),
        pytest.param(_hook_reply("allow", _DENY_REASON), "", "did not deny the unreviewed commit", id="allow"),
        pytest.param(
            _hook_reply("deny", "could not source _lib.sh"),
            "",
            "did not deny the unreviewed commit",
            id="deny-without-the-phrase",
        ),
        pytest.param(
            _hook_reply("deny", _DENY_REASON),
            _hook_reply("deny", _DENY_REASON),
            "did not stay silent on git status",
            id="output-on-status",
        ),
    ],
)
def test_rejects_a_wrong_gate_decision(commit_reply: str, status_reply: str, message: str) -> None:
    result = _check_decisions(commit_reply, status_reply)

    assert result.returncode == 1, completed_process_output(result)
    assert message in result.stderr
    assert (status_reply or commit_reply) in result.stderr


_UV_MEMBER = "uv-x86_64-unknown-linux-gnu/uv"


@pytest.mark.parametrize("digest_is_pinned", [True, False], ids=["matching-digest", "digest-mismatch"])
def test_uv_is_extracted_only_from_an_archive_with_the_pinned_digest(tmp_path: Path, digest_is_pinned: bool) -> None:
    served = tmp_path / "served.tar.gz"
    payload = b"#!/bin/sh\n"
    with tarfile.open(served, "w:gz") as archive:
        member = tarfile.TarInfo(_UV_MEMBER)
        member.size = len(payload)
        archive.addfile(member, io.BytesIO(payload))
    destination = tmp_path / "work"
    destination.mkdir()
    pinned = hashlib.sha256(served.read_bytes()).hexdigest() if digest_is_pinned else "0" * 64

    # A shell function stands in for curl, writing the served archive to the path after -o.
    result = run_fresh_install_lib(
        'served="$1"; CI_UV_SHA256="$3"; curl() { while [[ "$1" != -o ]]; do shift; done; cp "$served" "$2"; }; '
        'fetch_pinned_uv "$2" || exit 1',
        str(served), str(destination), pinned,
    )

    assert (result.returncode == 0) is digest_is_pinned, completed_process_output(result)
    assert (destination / "uv").exists() is digest_is_pinned
