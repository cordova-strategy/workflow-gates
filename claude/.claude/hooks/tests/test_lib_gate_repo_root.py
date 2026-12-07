"""Tests for _lib_gate_repo_root_status_or_deny in _lib.sh and for the gates that call it."""
from __future__ import annotations

import os
import shlex
import subprocess

import pytest
from helpers import (
    HOOKS_DIR,
    bash_input,
    exitplanmode_input,
    run_hook_reason,
    write_input,
)

from ._lib_sh_helpers import (
    FAILING_CLOSED_CAUSE_MARKER,
    REPO_ROOT_LOOKUP_DENY_PREFIX,
    _assert_hook_allows,
    _run_lib_call,
    seed_live_active_marker,
)
from .test_bash_floor import HOOKS_DOC_GATE_DEADLOCK_RECOVERY

REQUIRE_PLAN_REVIEW_HOOK = HOOKS_DIR / "require-plan-review.sh"
REQUIRE_CODE_REVIEW_HOOK = HOOKS_DIR / "require-code-review.sh"
REQUIRE_READY_FOR_REVIEW_HOOK = HOOKS_DIR / "require-ready-for-review.sh"

# `$*` holds the whole argv, so a `-C <dir>` prefix does not change what matches.
_SHIM_MATCHES_REPO_ROOT_LOOKUP = '[[ " $* " == *" --show-toplevel "* ]]'

# Each builder takes the payload's cwd and returns a call that reaches the gate's repo-root lookup.
_GATE_CASES = [
    pytest.param(
        REQUIRE_PLAN_REVIEW_HOOK,
        lambda cwd: write_input(str(cwd / "notes.txt"), cwd=str(cwd)),
        id="require-plan-review",
    ),
    pytest.param(
        REQUIRE_CODE_REVIEW_HOOK,
        lambda cwd: bash_input("git commit -m x", cwd=str(cwd)),
        id="require-code-review",
    ),
    pytest.param(
        REQUIRE_READY_FOR_REVIEW_HOOK,
        lambda cwd: bash_input("git push origin feature", cwd=str(cwd)),
        id="require-ready-for-review",
    ),
]


def _status_phrase(status: str) -> str:
    return f"{REPO_ROOT_LOOKUP_DENY_PREFIX}{status},"


def _run_status_check(status: str) -> subprocess.CompletedProcess:
    """The `helper-returned:` line prints only when the helper returns, since a deny exits the shell first."""
    call = (
        "emit_deny() { printf '%s\\n' \"$1\"; }; "
        f"_lib_gate_repo_root_status_or_deny {shlex.quote(status)}; "
        "printf 'helper-returned:%s\\n' \"$?\""
    )
    return _run_lib_call(call, dict(os.environ))


def _assert_denies_for_failed_lookup(hook, payload, process_cwd, env) -> None:
    reason = run_hook_reason(hook, payload, cwd=process_cwd, extra_env=env)

    assert reason is not None, "the gate allowed silently"
    assert _status_phrase("1") in reason
    assert FAILING_CLOSED_CAUSE_MARKER in reason
    assert HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text in reason


@pytest.mark.parametrize("status", ["0", "128"])
def test_status_zero_or_128_returns_zero_without_deny(status):
    result = _run_status_check(status)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "helper-returned:0\n"


@pytest.mark.parametrize("status", ["", "abc", "1", "2", "124", "127", "137", "143"])
def test_any_other_status_denies_and_exits_zero(status):
    result = _run_status_check(status)

    assert result.returncode == 0, result.stderr
    assert "helper-returned:" not in result.stdout
    assert FAILING_CLOSED_CAUSE_MARKER in result.stdout
    assert HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text in result.stdout
    if status:
        assert _status_phrase(status) in result.stdout


@pytest.mark.parametrize(("hook", "build_payload"), _GATE_CASES)
def test_gate_allows_when_git_answers_outside_any_work_tree(isolated_home, non_repo_dir, hook, build_payload):
    real_lookup = subprocess.run(
        ["git", "-C", str(non_repo_dir), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert real_lookup.returncode == 128, f"premise: status {real_lookup.returncode}, {real_lookup.stderr}"

    _assert_hook_allows(hook, build_payload(non_repo_dir), non_repo_dir)


@pytest.mark.parametrize(("hook", "build_payload"), _GATE_CASES)
def test_gate_denies_when_the_repo_root_lookup_fails(
    isolated_home, non_repo_dir, git_timeout_shim, hook, build_payload
):
    """Real git answers 128 in this directory, so the deny also shows the stub matched the gate's lookup."""
    env = git_timeout_shim(_SHIM_MATCHES_REPO_ROOT_LOOKUP, exit_status=1)

    _assert_denies_for_failed_lookup(hook, build_payload(non_repo_dir), non_repo_dir, env)


def test_plan_review_denies_exit_plan_mode_when_the_repo_root_lookup_fails(
    isolated_home, non_repo_dir, git_timeout_shim
):
    env = git_timeout_shim(_SHIM_MATCHES_REPO_ROOT_LOOKUP, exit_status=1)
    payload = {**exitplanmode_input(), "cwd": str(non_repo_dir)}

    _assert_denies_for_failed_lookup(REQUIRE_PLAN_REVIEW_HOOK, payload, non_repo_dir, env)


@pytest.mark.parametrize(
    ("hook", "build_payload"), [case for case in _GATE_CASES if case.id != "require-ready-for-review"]
)
def test_git_c_gate_allows_when_the_session_cwd_does_not_exist(isolated_home, non_repo_dir, tmp_path, hook, build_payload):
    """`git -C <missing dir>` answers 128, so these two gates allow where require-ready-for-review denies."""
    _assert_hook_allows(hook, build_payload(tmp_path / "removed-dir"), non_repo_dir)


@pytest.mark.parametrize(
    "hook",
    [
        pytest.param(REQUIRE_PLAN_REVIEW_HOOK, id="require-plan-review"),
        pytest.param(REQUIRE_CODE_REVIEW_HOOK, id="require-code-review"),
        pytest.param(REQUIRE_READY_FOR_REVIEW_HOOK, id="require-ready-for-review"),
    ],
)
def test_gate_allows_an_ungated_bash_command_when_the_repo_root_lookup_would_fail(
    isolated_home, non_repo_dir, git_timeout_shim, hook
):
    """Fails if a gate moves its repo-root lookup above its tool-name or command filter."""
    env = git_timeout_shim(_SHIM_MATCHES_REPO_ROOT_LOOKUP, exit_status=1)

    _assert_hook_allows(hook, bash_input("git status", cwd=str(non_repo_dir)), non_repo_dir, extra_env=env)


def test_ready_for_review_live_marker_releases_a_push_when_the_repo_root_lookup_would_fail(
    isolated_home, non_repo_dir, git_timeout_shim
):
    """Fails if the gate moves its repo-root lookup above the live-marker release of a push."""
    session_id = "s"
    seed_live_active_marker(isolated_home, session_id)
    env = git_timeout_shim(_SHIM_MATCHES_REPO_ROOT_LOOKUP, exit_status=1)
    payload = bash_input("git push origin feature", session_id=session_id, cwd=str(non_repo_dir))

    _assert_hook_allows(REQUIRE_READY_FOR_REVIEW_HOOK, payload, non_repo_dir, extra_env=env)


def test_ready_for_review_denies_when_it_cannot_enter_the_session_cwd(isolated_home, non_repo_dir, tmp_path):
    payload = bash_input("git push origin feature", cwd=str(tmp_path / "removed-dir"))

    reason = run_hook_reason(REQUIRE_READY_FOR_REVIEW_HOOK, payload, cwd=non_repo_dir)

    assert reason is not None, "the gate allowed silently"
    assert _status_phrase("1") in reason
    assert FAILING_CLOSED_CAUSE_MARKER in reason
