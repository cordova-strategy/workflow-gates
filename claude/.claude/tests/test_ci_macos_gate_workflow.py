"""macos-gate-tests.yml runs the gate tests on a schedule, and must report a failure when they do not run and pass.

The required `tests` check does not include it, which test_ci_workflow_gates.py's job literal for tests.yml holds.
Structural checks read the parsed workflow, and behavior tests execute `run:` bodies against stubs.
The invariants:

- the job's keys, apart from its steps, equal one expected literal;
- the steps equal one expected list, so a removed step, an added `if:`, an edited test step `run:` or an added
  `env:`, `shell:`, `working-directory:` or `continue-on-error:` fails;
- the tool step puts only bash, `timeout` and `sha256sum` ahead of the system's tools;
- the version step fails unless `timeout` and `sha256sum` are GNU's builds;
- the test step runs both passes, deselects only tests that require what test-slice's Ubuntu setup provides,
  and fails when either pass fails.

The literals are change detectors: a deliberate edit to the job's keys, a step's keys or a `run:` body the
step list compares updates them in the same change.
Each structural check also runs against permanent negative fixtures, which show that the check reads
the real workflow and can fail.

These tests prove the job's parsed structure and the `run:` bodies' behavior against stubs. Whether GitHub
runs the schedule, and whether a hosted macOS runner acquires the job, is covered only by observing real runs.
"""
from __future__ import annotations

import copy
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import (
    CI_PIN_SHFMT_STEP_ID,
    CI_SHFMT_PLATFORM_ENV,
    CI_SHFMT_SHA256_ENV,
    CI_SHFMT_VERSION_ENV,
    REPO_ROOT,
    STEP_LOGGING_STUB,
    ci_macos_gate_job,
    ci_step_with_name,
    completed_process_output,
    install_shell_exec_guard,
    run_step_script_with_stubs,
    step_stub_call_arguments,
    step_stub_calls_to,
)


@pytest.fixture(autouse=True)
def _guard_shell_exec(monkeypatch):
    """This tree has no conftest, so each module installs the guard itself."""
    install_shell_exec_guard(monkeypatch)


# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 10

_JOB_KEYS_MESSAGE = "the job's keys differ from the expected literal"
_STEPS_MESSAGE = "macos-gate-tests steps differ from the expected list"

_EXPECTED_JOB_WITHOUT_STEPS = {
    "runs-on": "macos-15",
    "timeout-minutes": 45,
    "env": {"PYTEST_XDIST_AUTO_NUM_WORKERS": "${{ vars.PYTEST_XDIST_AUTO_NUM_WORKERS }}"},
}


def _assert_job_keys_match_the_expected_literal(job: dict) -> None:
    job_without_steps = {key: value for key, value in job.items() if key != "steps"}
    assert job_without_steps == _EXPECTED_JOB_WITHOUT_STEPS, f"{_JOB_KEYS_MESSAGE}: {job_without_steps}"


def test_the_real_job_keys_match_the_expected_literal() -> None:
    _assert_job_keys_match_the_expected_literal(ci_macos_gate_job())


def _set_continue_on_error_on_the_job(job: dict) -> None:
    job["continue-on-error"] = True


def _gate_the_job_off(job: dict) -> None:
    job["if"] = "false"


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(_set_continue_on_error_on_the_job, id="job-continues-on-error"),
        pytest.param(_gate_the_job_off, id="job-gains-an-if"),
    ],
)
def test_the_job_key_check_rejects_a_changed_key(mutate: Callable[[dict], None]) -> None:
    job = ci_macos_gate_job()
    mutate(job)

    with pytest.raises(AssertionError, match=re.escape(_JOB_KEYS_MESSAGE)):
        _assert_job_keys_match_the_expected_literal(job)


_TOOL_STEP_NAME = "Install bash and coreutils"
_VERSION_STEP_NAME = "Report runner tool versions"
_GATE_RUN_STEP_NAME = "Run gate tests (parallel, then serial timing)"

# Spelled out in full because an `export` or `unset` in the body can change what pytest runs or skips,
# and the stubbed pytest records only its arguments.
_EXPECTED_GATE_RUN_BODY = """\
set -euo pipefail
gate_tests=(
  claude/.claude/hooks/tests/
  plugins/lovable-cloud/tests/
  claude/.claude/scripts/tests/test_cursor_adapter_*.py
  --deselect claude/.claude/hooks/tests/test_git_floor.py::test_ci_git_equals_the_floor
  --deselect claude/.claude/hooks/tests/test_bash_floor.py::test_ci_bash_equals_the_floor
  --deselect claude/.claude/hooks/tests/test_split_command_words.py::test_ci_runner_has_gnu_xargs
  --deselect claude/.claude/hooks/tests/test_shellcheck.py::TestGateActuallyBites::\
test_xargs_zero_composition_exits_nonzero_on_empty_input
)
status=0
pytest "${gate_tests[@]}" -v -m "not timing" || status=1
pytest "${gate_tests[@]}" -v -m timing -n0 || status=1
exit "$status"
"""

# Every step in order, with every key it may carry.
# A `run:` body is left out where another test holds it:
# - the shfmt pin step's `run:` (test_shfmt_floor.py);
# - the tool and version step bodies execute below.
# test_shfmt_floor.py checks the pin step's version, platform and digest form, and
# test_ci_python_matches_dev_interpreter.py holds the Python version.
_EXPECTED_STEPS = [
    {"uses": "actions/checkout", "with": {"fetch-depth": 0, "persist-credentials": False}},
    {"uses": "actions/setup-python", "with": {}},
    {"name": "Install dependencies", "run": "pip install -r requirements-dev.txt"},
    {"name": _TOOL_STEP_NAME},
    {"name": "Require jq", "run": "jq --version"},
    {
        "name": "Install the pinned shfmt binary",
        "id": CI_PIN_SHFMT_STEP_ID,
        "env": [CI_SHFMT_PLATFORM_ENV, CI_SHFMT_SHA256_ENV, CI_SHFMT_VERSION_ENV],
    },
    {"name": _VERSION_STEP_NAME},
    {"name": _GATE_RUN_STEP_NAME, "run": _EXPECTED_GATE_RUN_BODY},
]


def _step_as_compared(step: dict) -> dict:
    compared = copy.deepcopy(step)
    if "uses" in compared:
        compared["uses"] = compared["uses"].split("@")[0]
        compared.get("with", {}).pop("python-version", None)
    if compared.get("id") == CI_PIN_SHFMT_STEP_ID or compared.get("name") in (_TOOL_STEP_NAME, _VERSION_STEP_NAME):
        compared.pop("run", None)
    if compared.get("id") == CI_PIN_SHFMT_STEP_ID and "env" in compared:
        compared["env"] = sorted(compared["env"])
    return compared


def _assert_steps_match_the_expected_list(job: dict) -> None:
    found_steps = [_step_as_compared(step) for step in job["steps"]]
    assert found_steps == _EXPECTED_STEPS, (
        f"{_STEPS_MESSAGE}; found {found_steps}. Update the literal only with an edit that still fails "
        "the job whenever the gate tests do not run and pass."
    )


def test_the_real_job_steps_match_the_expected_list() -> None:
    _assert_steps_match_the_expected_list(ci_macos_gate_job())


def _gate_the_test_step_off(job: dict) -> None:
    ci_step_with_name(job, _GATE_RUN_STEP_NAME)["if"] = "false"


def _set_continue_on_error_on_the_test_step(job: dict) -> None:
    ci_step_with_name(job, _GATE_RUN_STEP_NAME)["continue-on-error"] = True


def _set_env_on_the_test_step(job: dict) -> None:
    ci_step_with_name(job, _GATE_RUN_STEP_NAME)["env"] = {"PYTEST_ADDOPTS": "--collect-only"}


def _set_shell_on_the_test_step(job: dict) -> None:
    ci_step_with_name(job, _GATE_RUN_STEP_NAME)["shell"] = "bash -c true {0}"


def _set_working_directory_on_the_test_step(job: dict) -> None:
    ci_step_with_name(job, _GATE_RUN_STEP_NAME)["working-directory"] = "docs"


def _delete_the_version_step(job: dict) -> None:
    job["steps"].remove(ci_step_with_name(job, _VERSION_STEP_NAME))


def _export_pytest_addopts_in_the_test_body(job: dict) -> None:
    test_step = ci_step_with_name(job, _GATE_RUN_STEP_NAME)
    test_step["run"] = "export PYTEST_ADDOPTS=--collect-only\n" + test_step["run"]


def _unset_ci_in_the_test_body(job: dict) -> None:
    test_step = ci_step_with_name(job, _GATE_RUN_STEP_NAME)
    test_step["run"] = "unset CI\n" + test_step["run"]


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(_gate_the_test_step_off, id="test-step-gains-an-if"),
        pytest.param(_set_continue_on_error_on_the_test_step, id="test-step-continues-on-error"),
        pytest.param(_set_env_on_the_test_step, id="test-step-gains-an-env"),
        pytest.param(_set_shell_on_the_test_step, id="test-step-gains-a-shell"),
        pytest.param(_set_working_directory_on_the_test_step, id="test-step-gains-a-working-directory"),
        pytest.param(_delete_the_version_step, id="version-step-deleted"),
        pytest.param(_export_pytest_addopts_in_the_test_body, id="test-body-exports-pytest-addopts"),
        pytest.param(_unset_ci_in_the_test_body, id="test-body-unsets-ci"),
    ],
)
def test_the_step_check_rejects_a_job_that_could_report_green_without_testing(
    mutate: Callable[[dict], None],
) -> None:
    job = ci_macos_gate_job()
    mutate(job)

    with pytest.raises(AssertionError, match=re.escape(_STEPS_MESSAGE)):
        _assert_steps_match_the_expected_list(job)


_BREW_STUB = (
    STEP_LOGGING_STUB
    + """case "$1" in
  --prefix) echo "$STUB_BREW_ROOT/$2" ;;
  install) [ -z "${STUB_BREW_INSTALL_FAILS:-}" ] || exit 1 ;;
esac
"""
)


def _run_tool_step(
    tmp_path: Path, *, env_overrides: dict[str, str] | None = None
) -> tuple[subprocess.CompletedProcess, list[str]]:
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    for tool in ("mkdir", "ln"):
        real_tool = shutil.which(tool)
        assert real_tool, f"no {tool} on PATH"
        (stub_dir / tool).symlink_to(real_tool)
    return run_step_script_with_stubs(
        tmp_path,
        ci_step_with_name(ci_macos_gate_job(), _TOOL_STEP_NAME)["run"],
        stub_dir=stub_dir,
        stub_texts={"brew": _BREW_STUB},
        env={
            "PATH": str(stub_dir),
            "RUNNER_TEMP": str(tmp_path / "runner-temp"),
            "GITHUB_PATH": str(tmp_path / "github-path"),
            "STUB_BREW_ROOT": str(tmp_path / "brew"),
            **(env_overrides or {}),
        },
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )


def test_the_tool_step_puts_only_bash_timeout_and_sha256sum_first_on_path(tmp_path: Path) -> None:
    result, call_log = _run_tool_step(tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    brew_calls = [step_stub_call_arguments(line) for line in step_stub_calls_to(call_log, "brew")]
    assert [call for call in brew_calls if call[0] == "install"] == [["install", "bash", "coreutils"]]
    tool_dir = Path((tmp_path / "github-path").read_text().strip())
    brew_root = tmp_path / "brew"
    assert {entry.name: os.readlink(entry) for entry in tool_dir.iterdir()} == {
        "bash": f"{brew_root}/bash/bin/bash",
        "timeout": f"{brew_root}/coreutils/libexec/gnubin/timeout",
        "sha256sum": f"{brew_root}/coreutils/libexec/gnubin/sha256sum",
    }


def test_the_tool_step_fails_without_touching_path_when_brew_install_fails(tmp_path: Path) -> None:
    result, _ = _run_tool_step(tmp_path, env_overrides={"STUB_BREW_INSTALL_FAILS": "1"})

    assert result.returncode != 0, completed_process_output(result)
    assert not (tmp_path / "github-path").exists()


_TOOLS_THE_VERSION_STEP_LOCATES = (
    "awk", "sed", "grep", "xargs", "stat", "date", "tr", "readlink", "sort", "realpath", "grealpath",
)


def _run_version_step(
    tmp_path: Path, *, non_gnu_tool: str | None = None
) -> tuple[subprocess.CompletedProcess, Path]:
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    # Stubs, because `grealpath` is not on every machine.
    stubbed_located_tools = ("realpath", "grealpath")
    for tool in _TOOLS_THE_VERSION_STEP_LOCATES:
        if tool in stubbed_located_tools:
            continue
        real_tool = shutil.which(tool)
        assert real_tool, f"no {tool} on PATH"
        (stub_dir / tool).symlink_to(real_tool)
    stub_texts = {command: STEP_LOGGING_STUB for command in ("bash", "git", "gh", "sysctl", *stubbed_located_tools)}
    for tool in ("timeout", "sha256sum"):
        vendor = "uutils" if tool == non_gnu_tool else "GNU"
        stub_texts[tool] = STEP_LOGGING_STUB + f"echo '{tool} ({vendor} coreutils) 9.0'\n"
    result, _ = run_step_script_with_stubs(
        tmp_path,
        ci_step_with_name(ci_macos_gate_job(), _VERSION_STEP_NAME)["run"],
        stub_dir=stub_dir,
        stub_texts=stub_texts,
        env={"PATH": str(stub_dir)},
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )
    return result, stub_dir


def test_the_version_step_prints_where_each_text_and_file_tool_resolves(tmp_path: Path) -> None:
    result, stub_dir = _run_version_step(tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    expected_paths = {str(stub_dir / tool) for tool in _TOOLS_THE_VERSION_STEP_LOCATES}
    assert expected_paths <= set(result.stdout.splitlines()), completed_process_output(result)


@pytest.mark.parametrize("non_gnu_tool", ["timeout", "sha256sum"])
def test_the_version_step_fails_on_a_non_gnu_build(tmp_path: Path, non_gnu_tool: str) -> None:
    result, _ = _run_version_step(tmp_path, non_gnu_tool=non_gnu_tool)

    assert result.returncode != 0, completed_process_output(result)


# Tests that require what test-slice's Ubuntu setup provides, the only ones the job may leave out.
_UBUNTU_SETUP_CHECKS = (
    "claude/.claude/hooks/tests/test_git_floor.py::test_ci_git_equals_the_floor",
    "claude/.claude/hooks/tests/test_bash_floor.py::test_ci_bash_equals_the_floor",
    "claude/.claude/hooks/tests/test_split_command_words.py::test_ci_runner_has_gnu_xargs",
    "claude/.claude/hooks/tests/test_shellcheck.py::TestGateActuallyBites::"
    "test_xargs_zero_composition_exits_nonzero_on_empty_input",
)

# Stand-ins for the Cursor adapter test files the step's glob expands to.
_CURSOR_ADAPTER_TEST_FILES = (
    "claude/.claude/scripts/tests/test_cursor_adapter_first.py",
    "claude/.claude/scripts/tests/test_cursor_adapter_second.py",
)

_PYTEST_STUB = (
    STEP_LOGGING_STUB
    + """previous=""
for argument in "$@"; do
  [ "$previous" = "-m" ] && [ "$argument" = "${STUB_PYTEST_FAILING_PASS:-}" ] && exit 1
  previous="$argument"
done
"""
)


def _run_gate_test_step(
    tmp_path: Path, *, failing_pass: str | None = None
) -> tuple[subprocess.CompletedProcess, list[str]]:
    work_dir = tmp_path / "checkout"
    for relative_path in _CURSOR_ADAPTER_TEST_FILES:
        (work_dir / relative_path).parent.mkdir(parents=True, exist_ok=True)
        (work_dir / relative_path).write_text("")
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    step_run = ci_step_with_name(ci_macos_gate_job(), _GATE_RUN_STEP_NAME)["run"]
    env = {"PATH": str(stub_dir)}
    if failing_pass is not None:
        env["STUB_PYTEST_FAILING_PASS"] = failing_pass
    return run_step_script_with_stubs(
        tmp_path,
        f"cd {shlex.quote(str(work_dir))}\n{step_run}",
        stub_dir=stub_dir,
        stub_texts={"pytest": _PYTEST_STUB},
        env=env,
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )


def test_the_job_runs_a_parallel_then_a_serial_pass_over_the_gate_tests(tmp_path: Path) -> None:
    result, call_log = _run_gate_test_step(tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    selection = [
        "claude/.claude/hooks/tests/",
        "plugins/lovable-cloud/tests/",
        *_CURSOR_ADAPTER_TEST_FILES,
        *(word for node_id in _UBUNTU_SETUP_CHECKS for word in ("--deselect", node_id)),
    ]
    assert [step_stub_call_arguments(line) for line in call_log] == [
        [*selection, "-v", "-m", "not timing"],
        [*selection, "-v", "-m", "timing", "-n0"],
    ]


@pytest.mark.parametrize("failing_pass", ["not timing", "timing"])
def test_the_test_step_fails_when_either_pass_fails_and_still_runs_both(tmp_path: Path, failing_pass: str) -> None:
    result, call_log = _run_gate_test_step(tmp_path, failing_pass=failing_pass)

    assert result.returncode == 1, completed_process_output(result)
    assert len(step_stub_calls_to(call_log, "pytest")) == 2, call_log


def test_every_check_the_job_deselects_is_a_collected_test() -> None:
    """pytest ignores a `--deselect` that prefix-matches no node id (`pytest_collection_modifyitems` in
    `_pytest/main.py`), so a renamed test would fail only on the macOS runner."""
    test_files = sorted({node_id.split("::")[0] for node_id in _UBUNTU_SETUP_CHECKS})

    # Bounds a hung collection; no vendor value applies.
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", *test_files, "-n0", "--collect-only", "--verbosity=-1"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False, timeout=120,
    )

    assert completed.returncode == 0, completed_process_output(completed)
    collected_node_ids = {line.strip() for line in completed.stdout.splitlines() if "::" in line}
    assert set(_UBUNTU_SETUP_CHECKS) <= collected_node_ids, set(_UBUNTU_SETUP_CHECKS) - collected_node_ids
