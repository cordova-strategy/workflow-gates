"""The required `tests` check in tests.yml must fail whenever a test pass does not succeed.

The workflow runs each pytest pass in its own `test-slice` matrix leg, and the gate tests again in `macos-gate-tests`.
The job id `tests` names the aggregate job that the tests.yml header ties to the required-check context.
Structural checks read the parsed workflow, and behavior tests execute `run:` bodies against stubs.
The invariants:

- every job's keys equal one expected literal, apart from the `test-slice` and `macos-gate-tests` steps and the
  aggregate step's `run:` body;
- each pytest step's `if:` is the install step's condition plus its own leg test, because conftest.py's
  require_direnv() hard-fails a pytest step that runs without the install step;
- the five work steps equal one expected literal, so a changed command, `shell:` or `env:` cannot turn a
  failed pass green. Keys: the install step by name, the jq presence step by its `jq` command, a pytest step
  by its `-m` marker expression, Lint by `ruff check`;
- the install step's `run:` is the one exemption from that literal, so an install-command edit needs no test
  edit, while its `name`, `if:` and every other key stay pinned;
- exactly one step has the id `detect` and it carries no `if:`, so no leg can skip its change detection;
- every step whose `if:` reads `steps.detect` comes after the detect step, so the condition sees its output;
- Lint runs in the `timing` leg only, so it reports once;
- the legs named across the steps' `if:` conditions equal the matrix legs;
- no `test-slice` step carries `continue-on-error`;
- the `macos-gate-tests` steps equal one expected list, so a removed step, a changed `if:`, an edited test step
  `run:` or an added `env:`, `shell:`, `working-directory:` or `continue-on-error:` fails;
- the macOS tool step puts only bash, `timeout` and `sha256sum` ahead of the system's tools;
- the macOS version step fails unless `timeout` and `sha256sum` are GNU's builds;
- the macOS test step runs both passes, deselects only the checks of the Ubuntu image, and fails when either pass fails;
- the aggregate step's `run:` body passes only when both jobs' results are `success`.

The literals are change detectors: a deliberate edit to a job's keys, a `test-slice` work step's command
(other than the install command, which its literal omits) or a macOS step updates them in the same change.
Each structural check also runs against permanent negative fixtures, which show that the check reads
the real workflow and can fail. A positive control, an install-command edit that must not raise,
shows that the install step's `run:` exemption is live.

These tests prove the workflow's parsed structure and the `run:` bodies' behavior against stubs. How GitHub Actions
evaluates `needs.<job>.result` for a failed or cancelled job or matrix leg, and whether `always()`
schedules the aggregate on a cancelled run, is covered only by observing a real run.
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
    CI_DETECT_STEP_ID,
    CI_MACOS_GATE_JOB_ID,
    CI_PIN_GIT_STEP_ID,
    CI_PIN_SHFMT_STEP_ID,
    CI_TEST_SLICE_JOB_ID,
    PIN_STEP_LOGGING_STUB,
    REPO_ROOT,
    ci_test_slice_job,
    ci_tests_workflow_jobs,
    completed_process_output,
    install_shell_exec_guard,
    pin_step_call_arguments,
    pin_step_calls_to,
    run_pin_step_script,
)


@pytest.fixture(autouse=True)
def _guard_shell_exec(monkeypatch):
    """This tree has no conftest, so each module installs the guard itself."""
    install_shell_exec_guard(monkeypatch)


_AGGREGATE_JOB_ID = "tests"
_INSTALL_STEP_NAME = "Install stow and direnv"
_JQ_STEP_IDENTITY = "jq"
_BASH = shutil.which("bash") or "bash"

# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 10

_SHARED_GATE_CONDITION = "steps.detect.outputs.changed == 'true'"
_PARALLEL_LEG_CONDITION = f"{_SHARED_GATE_CONDITION} && matrix.slice == 'parallel'"
_TIMING_LEG_CONDITION = f"{_SHARED_GATE_CONDITION} && matrix.slice == 'timing'"

_SCHEMA_MESSAGE = "jobs differ from the expected literal"
_FAIL_FAST_MESSAGE = "test-slice must set fail-fast to the boolean false"
_WORK_STEPS_MESSAGE = "work steps differ from the expected list"
_DETECT_STEP_MESSAGE = "the detect step must be the only step with its id and must carry no `if:`"
_DETECT_ORDER_MESSAGE = "every step whose `if:` reads steps.detect must come after the detect step"
_LEG_SET_MESSAGE = "legs named by step conditions differ from the matrix legs"
_CONTINUE_ON_ERROR_MESSAGE = "test-slice steps must not set continue-on-error"

# Every key and value of the jobs except the test-slice and macos-gate-tests steps and the aggregate step's `run:` body.
_EXPECTED_JOBS_WITHOUT_STEP_BODIES = {
    CI_TEST_SLICE_JOB_ID: {
        "runs-on": "ubuntu-24.04",
        "strategy": {"fail-fast": False, "matrix": {"slice": ["parallel", "timing"]}},
        "timeout-minutes": 30,
        "env": {"PYTEST_XDIST_AUTO_NUM_WORKERS": "${{ vars.PYTEST_XDIST_AUTO_NUM_WORKERS }}"},
    },
    CI_MACOS_GATE_JOB_ID: {
        "runs-on": "macos-15",
        "timeout-minutes": 45,
        "env": {"PYTEST_XDIST_AUTO_NUM_WORKERS": "${{ vars.PYTEST_XDIST_AUTO_NUM_WORKERS }}"},
    },
    _AGGREGATE_JOB_ID: {
        "needs": [CI_TEST_SLICE_JOB_ID, CI_MACOS_GATE_JOB_ID],
        "if": "always()",
        "runs-on": "ubuntu-24.04",
        "timeout-minutes": 5,
        "permissions": {},
        "steps": [
            {
                "name": "Require every test-slice leg and the macOS job to succeed",
                "env": {
                    "SLICE_RESULT": "${{ needs.test-slice.result }}",
                    "MACOS_RESULT": "${{ needs.macos-gate-tests.result }}",
                },
            },
        ],
    },
}

# (identity, step), sorted by identity.
_EXPECTED_WORK_STEPS = [
    (
        _INSTALL_STEP_NAME,
        {
            "name": _INSTALL_STEP_NAME,
            "if": _SHARED_GATE_CONDITION,
        },
    ),
    (
        _JQ_STEP_IDENTITY,
        {
            "name": "Require jq",
            "if": _SHARED_GATE_CONDITION,
            "run": "jq --version",
        },
    ),
    (
        "not timing",
        {
            "name": "Run tests (parallel)",
            "if": _PARALLEL_LEG_CONDITION,
            "run": 'pytest claude/.claude/ claude-skills/ plugins/ evals/ -v -m "not timing"',
        },
    ),
    (
        "ruff check",
        {
            "name": "Lint",
            "if": _TIMING_LEG_CONDITION,
            "run": "ruff check claude/.claude/ claude-skills/ plugins/ evals/",
        },
    ),
    (
        "timing",
        {
            "name": "Run tests (timing, serial)",
            "if": _TIMING_LEG_CONDITION,
            "run": "pytest claude/.claude/ claude-skills/ plugins/ evals/ -v -m timing -n0",
        },
    ),
]

_LEG_TEST = re.compile(r"matrix\.slice == '([^']+)'")


def _without_step_bodies(jobs: dict) -> dict:
    stripped = copy.deepcopy(jobs)
    stripped.get(CI_TEST_SLICE_JOB_ID, {}).pop("steps", None)
    stripped.get(CI_MACOS_GATE_JOB_ID, {}).pop("steps", None)
    for step in stripped.get(_AGGREGATE_JOB_ID, {}).get("steps", []):
        step.pop("run", None)
    return stripped


def _assert_jobs_match_expected_schema(jobs: dict) -> None:
    assert _without_step_bodies(jobs) == _EXPECTED_JOBS_WITHOUT_STEP_BODIES, (
        f"{_SCHEMA_MESSAGE}. Update the literal only with an edit that still fails `tests` "
        "whenever a test-slice leg or the macOS job does not succeed."
    )
    # `0 == False` in Python, so the equality above accepts `fail-fast: 0`.
    assert jobs[CI_TEST_SLICE_JOB_ID]["strategy"]["fail-fast"] is False, (
        f"{_FAIL_FAST_MESSAGE}: a failing leg would otherwise cancel the other and suppress its report"
    )


def _pytest_marker_expression(run: str) -> str:
    try:
        tokens = shlex.split(run)
    except ValueError:
        return "pytest (unparsable)"
    if "-m" in tokens and tokens.index("-m") + 1 < len(tokens):
        return tokens[tokens.index("-m") + 1]
    return "pytest (no -m)"


def _work_step_identity(step: dict) -> str | None:
    """The install step's name, or the command-derived identity of a jq, pytest or lint step; None for any other step.

    A jq, pytest or lint step is found by its command, not its name, so a rename cannot hide one.
    """
    if step.get("name") == _INSTALL_STEP_NAME:
        return _INSTALL_STEP_NAME
    words = str(step.get("run", "")).split()
    if words[:1] == ["jq"]:
        return _JQ_STEP_IDENTITY
    if words[:1] == ["pytest"]:
        return _pytest_marker_expression(step["run"])
    if words[:2] == ["ruff", "check"]:
        return "ruff check"
    return None


def _step_as_compared(identity: str, step: dict) -> dict:
    if identity != _INSTALL_STEP_NAME:
        return step
    return {key: value for key, value in step.items() if key != "run"}


def _assert_work_steps_gate_their_legs(test_slice_job: dict) -> None:
    steps = test_slice_job["steps"]
    work_steps = sorted(
        (
            (identity, _step_as_compared(identity, step))
            for step in steps
            if (identity := _work_step_identity(step)) is not None
        ),
        key=lambda pair: pair[0],
    )
    assert work_steps == _EXPECTED_WORK_STEPS, (
        f"{_WORK_STEPS_MESSAGE}; found {work_steps}. Each pytest step's `if:` must be the install step's "
        "condition plus its own leg test, and Lint must run in the timing leg only. A deliberate edit to a work "
        "step's command (pytest roots, flags, marker expression), a step name, or a step `if:` legitimately "
        "updates the expected literal."
    )

    detect_steps = [step for step in steps if step.get("id") == CI_DETECT_STEP_ID]
    assert len(detect_steps) == 1, (
        f"{_DETECT_STEP_MESSAGE}: found {len(detect_steps)} steps with id {CI_DETECT_STEP_ID!r}. "
        "Zero or two matches would otherwise read as a step with no `if:`."
    )
    assert "if" not in detect_steps[0], (
        f"{_DETECT_STEP_MESSAGE}: found `if: {detect_steps[0]['if']}`. "
        "A leg that skips detection runs none of its gated steps and finishes green."
    )
    detect_position = next(position for position, step in enumerate(steps) if step.get("id") == CI_DETECT_STEP_ID)
    for step in steps[:detect_position]:
        assert "steps.detect" not in str(step.get("if", "")), (
            f"{_DETECT_ORDER_MESSAGE}: step {step.get('name', step.get('id'))!r} runs before the "
            f"step with id {CI_DETECT_STEP_ID!r}. An output read before its step runs is empty, so the gated step skips."
        )

    legs_named_by_conditions = {
        leg
        for step in steps
        if isinstance(step.get("if"), str)
        for leg in _LEG_TEST.findall(step["if"])
    }
    matrix_legs = set(test_slice_job["strategy"]["matrix"]["slice"])
    assert legs_named_by_conditions == matrix_legs, (
        f"{_LEG_SET_MESSAGE}: conditions name {sorted(legs_named_by_conditions)}, matrix has {sorted(matrix_legs)}. "
        "A leg whose gated steps all skip finishes green."
    )

    steps_with_continue_on_error = [step.get("name", step.get("id")) for step in steps if "continue-on-error" in step]
    assert not steps_with_continue_on_error, f"{_CONTINUE_ON_ERROR_MESSAGE}: {steps_with_continue_on_error}"


def _step_with_name(job: dict, name: str) -> dict:
    return next(step for step in job["steps"] if step.get("name") == name)


def _step_with_id(job: dict, step_id: str) -> dict:
    return next(step for step in job["steps"] if step.get("id") == step_id)


def _parallel_and_timing_pytest_steps(job: dict) -> tuple[dict, dict]:
    return _step_with_name(job, "Run tests (parallel)"), _step_with_name(job, "Run tests (timing, serial)")


def _swap_pytest_run_bodies(job: dict) -> None:
    parallel_step, timing_step = _parallel_and_timing_pytest_steps(job)
    parallel_step["run"], timing_step["run"] = timing_step["run"], parallel_step["run"]


def _remove_parallel_step_leg_test(job: dict) -> None:
    parallel_step, _ = _parallel_and_timing_pytest_steps(job)
    parallel_step["if"] = _SHARED_GATE_CONDITION


def _append_or_true_to_timing_step(job: dict) -> None:
    _, timing_step = _parallel_and_timing_pytest_steps(job)
    timing_step["run"] += " || true"


def _gate_detect_step_to_the_parallel_leg(job: dict) -> None:
    _step_with_id(job, CI_DETECT_STEP_ID)["if"] = "matrix.slice == 'parallel'"


def _rename_detect_step_id(job: dict) -> None:
    _step_with_id(job, CI_DETECT_STEP_ID)["id"] = "detect-renamed"


def _add_second_step_with_the_detect_id(job: dict) -> None:
    # No `run:` and no install name, so the work-step pair list ignores it and the detect assertion is reached.
    job["steps"].append({"name": "Second detect", "id": CI_DETECT_STEP_ID})


def _move_detect_step_to_the_end(job: dict) -> None:
    job["steps"].append(job["steps"].pop(job["steps"].index(_step_with_id(job, CI_DETECT_STEP_ID))))


def _move_detect_step_after_the_first_gated_step(job: dict) -> None:
    steps = job["steps"]
    detect_step = steps.pop(steps.index(_step_with_id(job, CI_DETECT_STEP_ID)))
    first_gated_position = next(
        position for position, step in enumerate(steps) if "steps.detect" in str(step.get("if", ""))
    )
    steps.insert(first_gated_position + 1, detect_step)


def _jq_step(job: dict) -> dict:
    return _step_with_name(job, "Require jq")


def _delete_jq_step(job: dict) -> None:
    job["steps"].remove(_jq_step(job))


def _append_or_true_to_jq_step(job: dict) -> None:
    _jq_step(job)["run"] += " || true"


def _gate_jq_step_to_the_timing_leg(job: dict) -> None:
    _jq_step(job)["if"] = _TIMING_LEG_CONDITION


def _set_shell_on_install_step(job: dict) -> None:
    _step_with_name(job, _INSTALL_STEP_NAME)["shell"] = "bash"


def _change_install_step_run_body(job: dict) -> None:
    _step_with_name(job, _INSTALL_STEP_NAME)["run"] = "sudo apt-get install -y stow direnv\n"


def _add_third_leg_without_a_step(job: dict) -> None:
    job["strategy"]["matrix"]["slice"].append("extra")


def _set_continue_on_error_on_pin_git_step(job: dict) -> None:
    _step_with_id(job, CI_PIN_GIT_STEP_ID)["continue-on-error"] = True


def _use_job_status_as_slice_result(jobs: dict) -> None:
    jobs[_AGGREGATE_JOB_ID]["steps"][0]["env"]["SLICE_RESULT"] = "${{ job.status }}"


def _skip_aggregate_on_cancelled_run(jobs: dict) -> None:
    jobs[_AGGREGATE_JOB_ID]["if"] = "${{ !cancelled() }}"


def _name_test_slice_like_the_aggregate(jobs: dict) -> None:
    jobs[CI_TEST_SLICE_JOB_ID]["name"] = _AGGREGATE_JOB_ID


def _set_fail_fast_to_zero(jobs: dict) -> None:
    jobs[CI_TEST_SLICE_JOB_ID]["strategy"]["fail-fast"] = 0


def _drop_macos_job_from_aggregate_needs(jobs: dict) -> None:
    jobs[_AGGREGATE_JOB_ID]["needs"] = [CI_TEST_SLICE_JOB_ID]


def _read_slice_result_as_macos_result(jobs: dict) -> None:
    jobs[_AGGREGATE_JOB_ID]["steps"][0]["env"]["MACOS_RESULT"] = "${{ needs.test-slice.result }}"


def _make_macos_job_wait_for_test_slice(jobs: dict) -> None:
    jobs[CI_MACOS_GATE_JOB_ID]["needs"] = CI_TEST_SLICE_JOB_ID


def test_the_real_workflow_jobs_match_the_expected_schema() -> None:
    _assert_jobs_match_expected_schema(ci_tests_workflow_jobs())


@pytest.mark.parametrize(
    ("mutate", "expected_message"),
    [
        pytest.param(_use_job_status_as_slice_result, _SCHEMA_MESSAGE, id="aggregate-reads-job-status"),
        pytest.param(_skip_aggregate_on_cancelled_run, _SCHEMA_MESSAGE, id="aggregate-skips-on-cancelled-run"),
        pytest.param(_name_test_slice_like_the_aggregate, _SCHEMA_MESSAGE, id="test-slice-carries-a-name"),
        pytest.param(_set_fail_fast_to_zero, _FAIL_FAST_MESSAGE, id="fail-fast-is-zero-not-false"),
        pytest.param(_drop_macos_job_from_aggregate_needs, _SCHEMA_MESSAGE, id="aggregate-does-not-need-the-macos-job"),
        pytest.param(_read_slice_result_as_macos_result, _SCHEMA_MESSAGE, id="aggregate-reads-the-wrong-job-for-macos"),
        pytest.param(_make_macos_job_wait_for_test_slice, _SCHEMA_MESSAGE, id="macos-job-gains-needs"),
    ],
)
def test_the_schema_check_rejects_a_workflow_that_could_let_tests_pass_a_failed_leg(
    mutate: Callable[[dict], None], expected_message: str,
) -> None:
    jobs = copy.deepcopy(ci_tests_workflow_jobs())
    mutate(jobs)

    with pytest.raises(AssertionError, match=re.escape(expected_message)):
        _assert_jobs_match_expected_schema(jobs)


def test_the_real_test_slice_job_gates_each_work_step_to_its_leg() -> None:
    _assert_work_steps_gate_their_legs(ci_test_slice_job())


@pytest.mark.parametrize(
    ("mutate", "expected_message"),
    [
        pytest.param(_remove_parallel_step_leg_test, _WORK_STEPS_MESSAGE, id="parallel-step-loses-its-leg-test"),
        pytest.param(_swap_pytest_run_bodies, _WORK_STEPS_MESSAGE, id="pytest-run-bodies-swapped"),
        pytest.param(_append_or_true_to_timing_step, _WORK_STEPS_MESSAGE, id="timing-step-swallows-failure-with-or-true"),
        pytest.param(_set_shell_on_install_step, _WORK_STEPS_MESSAGE, id="install-step-gains-a-shell-key"),
        pytest.param(_delete_jq_step, _WORK_STEPS_MESSAGE, id="jq-step-deleted"),
        pytest.param(_append_or_true_to_jq_step, _WORK_STEPS_MESSAGE, id="jq-step-swallows-failure-with-or-true"),
        pytest.param(_gate_jq_step_to_the_timing_leg, _WORK_STEPS_MESSAGE, id="jq-step-runs-in-one-leg-only"),
        pytest.param(_gate_detect_step_to_the_parallel_leg, _DETECT_STEP_MESSAGE, id="detect-step-gains-an-if"),
        pytest.param(_rename_detect_step_id, _DETECT_STEP_MESSAGE, id="detect-step-id-renamed"),
        pytest.param(_add_second_step_with_the_detect_id, _DETECT_STEP_MESSAGE, id="detect-step-id-duplicated"),
        pytest.param(_move_detect_step_to_the_end, _DETECT_ORDER_MESSAGE, id="detect-step-moved-after-its-readers"),
        pytest.param(
            _move_detect_step_after_the_first_gated_step, _DETECT_ORDER_MESSAGE, id="detect-step-moved-one-step-too-late",
        ),
        pytest.param(_add_third_leg_without_a_step, _LEG_SET_MESSAGE, id="matrix-leg-without-a-gated-step"),
        pytest.param(
            _set_continue_on_error_on_pin_git_step, _CONTINUE_ON_ERROR_MESSAGE, id="continue-on-error-on-a-setup-step",
        ),
    ],
)
def test_the_gate_check_rejects_a_workflow_where_a_failed_pass_could_report_green(
    mutate: Callable[[dict], None], expected_message: str,
) -> None:
    test_slice_job = copy.deepcopy(ci_test_slice_job())
    mutate(test_slice_job)

    with pytest.raises(AssertionError, match=re.escape(expected_message)):
        _assert_work_steps_gate_their_legs(test_slice_job)


def test_the_gate_check_accepts_a_changed_install_step_run_body() -> None:
    test_slice_job = copy.deepcopy(ci_test_slice_job())
    _change_install_step_run_body(test_slice_job)

    _assert_work_steps_gate_their_legs(test_slice_job)


def _aggregate_run_body() -> str:
    aggregate_steps = ci_tests_workflow_jobs()[_AGGREGATE_JOB_ID]["steps"]
    assert len(aggregate_steps) == 1, f"expected the aggregate to hold one step, found {len(aggregate_steps)}"
    return aggregate_steps[0]["run"]


def _run_aggregate_step(
    tmp_path: Path, slice_result: str | None, macos_result: str | None
) -> subprocess.CompletedProcess:
    """Run the aggregate step's real `run:` body under bash with only PATH and, when given, the two results in its env.

    The env is never copied from os.environ, so an exported result variable or BASH_ENV cannot mask a case.
    PATH names an empty directory, so the body can use only shell builtins.
    """
    script_path = tmp_path / "aggregate-step.sh"
    script_path.write_text(_aggregate_run_body())
    empty_path_dir = tmp_path / "empty-path"
    empty_path_dir.mkdir()
    results = {"SLICE_RESULT": slice_result, "MACOS_RESULT": macos_result}
    env = {"PATH": str(empty_path_dir), **{name: value for name, value in results.items() if value is not None}}
    return subprocess.run(
        [_BASH, str(script_path)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )


def test_the_aggregate_step_exits_zero_when_both_jobs_succeeded(tmp_path: Path) -> None:
    result = _run_aggregate_step(tmp_path, "success", "success")

    assert result.returncode == 0, f"stderr: {result.stderr!r}"


@pytest.mark.parametrize("other_result", ["failure", "cancelled", "skipped", ""])
@pytest.mark.parametrize("failing_job", ["test-slice", "macos-gate-tests"])
def test_the_aggregate_step_exits_one_naming_any_result_other_than_success(
    tmp_path: Path, failing_job: str, other_result: str,
) -> None:
    results = {"test-slice": "success", "macos-gate-tests": "success", failing_job: other_result}

    result = _run_aggregate_step(tmp_path, results["test-slice"], results["macos-gate-tests"])

    assert result.returncode == 1
    assert f"test-slice finished as '{results['test-slice']}'" in result.stderr
    assert f"macos-gate-tests as '{results['macos-gate-tests']}'" in result.stderr


@pytest.mark.parametrize(
    ("slice_result", "macos_result", "unset_name"),
    [
        pytest.param(None, "success", "SLICE_RESULT", id="slice-result-unset"),
        pytest.param("success", None, "MACOS_RESULT", id="macos-result-unset"),
    ],
)
def test_the_aggregate_step_fails_when_a_result_is_unset(
    tmp_path: Path, slice_result: str | None, macos_result: str | None, unset_name: str,
) -> None:
    result = _run_aggregate_step(tmp_path, slice_result, macos_result)

    assert result.returncode == 1
    assert unset_name in result.stderr


def _macos_job() -> dict:
    return ci_tests_workflow_jobs()[CI_MACOS_GATE_JOB_ID]


_SKIP_NOTICE_CONDITION = "steps.detect.outputs.changed != 'true'"
_TOOL_STEP_NAME = "Install bash and coreutils"
_VERSION_STEP_NAME = "Report runner tool versions"
_GATE_RUN_STEP_NAME = "Run gate tests (parallel, then serial timing)"
_MACOS_STEPS_MESSAGE = "macos-gate-tests steps differ from the expected list"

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
# The serial pass runs even when the parallel pass fails, so one run reports both.
status=0
pytest "${gate_tests[@]}" -v -m "not timing" || status=1
pytest "${gate_tests[@]}" -v -m timing -n0 || status=1
exit "$status"
"""

# Every macOS step in order, with every key it may carry. A `uses` value drops the action's commit SHA.
# A `run:` body is left out where another test holds it:
# - the detect and shfmt pin bodies equal test-slice's (test_ci_path_filter.py, test_shfmt_floor.py);
# - the tool and version step bodies execute below.
# test_shfmt_floor.py holds the pin step's env values, and test_ci_python_matches_dev_interpreter.py the Python version.
_EXPECTED_MACOS_STEPS = [
    {"uses": "actions/checkout", "with": {"fetch-depth": 0, "persist-credentials": False}},
    {"name": "Detect which checks the diff needs", "id": CI_DETECT_STEP_ID},
    {
        "name": "Skip — no test-relevant changes",
        "if": _SKIP_NOTICE_CONDITION,
        "run": 'echo "No test-relevant files changed; skipping the macOS gate tests."',
    },
    {"uses": "actions/setup-python", "if": _SHARED_GATE_CONDITION, "with": {}},
    {"name": "Install dependencies", "if": _SHARED_GATE_CONDITION, "run": "pip install -r requirements-dev.txt"},
    {"name": _TOOL_STEP_NAME, "if": _SHARED_GATE_CONDITION},
    # Tests that need jq skip without it.
    {"name": "Require jq", "if": _SHARED_GATE_CONDITION, "run": "jq --version"},
    {
        "name": "Install the pinned shfmt binary",
        "id": CI_PIN_SHFMT_STEP_ID,
        "if": _SHARED_GATE_CONDITION,
        "env": ["CI_SHFMT_PLATFORM", "CI_SHFMT_SHA256", "CI_SHFMT_VERSION"],
    },
    {"name": _VERSION_STEP_NAME, "if": _SHARED_GATE_CONDITION},
    {"name": _GATE_RUN_STEP_NAME, "if": _SHARED_GATE_CONDITION, "run": _EXPECTED_GATE_RUN_BODY},
]


def _macos_step_as_compared(step: dict) -> dict:
    compared = copy.deepcopy(step)
    if "uses" in compared:
        compared["uses"] = compared["uses"].split("@")[0]
        compared.get("with", {}).pop("python-version", None)
    if compared.get("id") in (CI_DETECT_STEP_ID, CI_PIN_SHFMT_STEP_ID) or compared.get("name") in (
        _TOOL_STEP_NAME, _VERSION_STEP_NAME,
    ):
        compared.pop("run", None)
    if compared.get("id") == CI_PIN_SHFMT_STEP_ID and "env" in compared:
        compared["env"] = sorted(compared["env"])
    return compared


def _assert_macos_steps_match_the_expected_list(macos_job: dict) -> None:
    found_steps = [_macos_step_as_compared(step) for step in macos_job["steps"]]
    assert found_steps == _EXPECTED_MACOS_STEPS, (
        f"{_MACOS_STEPS_MESSAGE}; found {found_steps}. Update the literal only with an edit that still fails "
        "the job whenever the gate tests do not run and pass."
    )


def test_the_real_macos_job_steps_match_the_expected_list() -> None:
    _assert_macos_steps_match_the_expected_list(_macos_job())


def _gate_macos_detect_step(job: dict) -> None:
    _step_with_id(job, CI_DETECT_STEP_ID)["if"] = "false"


def _ungate_the_macos_test_step(job: dict) -> None:
    del _step_with_name(job, _GATE_RUN_STEP_NAME)["if"]


def _set_continue_on_error_on_the_macos_test_step(job: dict) -> None:
    _step_with_name(job, _GATE_RUN_STEP_NAME)["continue-on-error"] = True


def _set_env_on_the_macos_test_step(job: dict) -> None:
    _step_with_name(job, _GATE_RUN_STEP_NAME)["env"] = {"PYTEST_ADDOPTS": "--collect-only"}


def _set_shell_on_the_macos_test_step(job: dict) -> None:
    _step_with_name(job, _GATE_RUN_STEP_NAME)["shell"] = "bash -c true {0}"


def _set_working_directory_on_the_macos_test_step(job: dict) -> None:
    _step_with_name(job, _GATE_RUN_STEP_NAME)["working-directory"] = "docs"


def _delete_the_macos_version_step(job: dict) -> None:
    job["steps"].remove(_step_with_name(job, _VERSION_STEP_NAME))


def _export_pytest_addopts_in_the_macos_test_body(job: dict) -> None:
    test_step = _step_with_name(job, _GATE_RUN_STEP_NAME)
    test_step["run"] = "export PYTEST_ADDOPTS=--collect-only\n" + test_step["run"]


def _unset_ci_in_the_macos_test_body(job: dict) -> None:
    test_step = _step_with_name(job, _GATE_RUN_STEP_NAME)
    test_step["run"] = "unset CI\n" + test_step["run"]


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(_gate_macos_detect_step, id="detect-step-gains-an-if"),
        pytest.param(_move_detect_step_to_the_end, id="detect-step-moved-after-its-readers"),
        pytest.param(_ungate_the_macos_test_step, id="test-step-loses-its-gate"),
        pytest.param(_set_continue_on_error_on_the_macos_test_step, id="test-step-continues-on-error"),
        pytest.param(_set_env_on_the_macos_test_step, id="test-step-gains-an-env"),
        pytest.param(_set_shell_on_the_macos_test_step, id="test-step-gains-a-shell"),
        pytest.param(_set_working_directory_on_the_macos_test_step, id="test-step-gains-a-working-directory"),
        pytest.param(_delete_the_macos_version_step, id="version-step-deleted"),
        pytest.param(_export_pytest_addopts_in_the_macos_test_body, id="test-body-exports-pytest-addopts"),
        pytest.param(_unset_ci_in_the_macos_test_body, id="test-body-unsets-ci"),
    ],
)
def test_the_macos_step_check_rejects_a_job_that_could_report_green_without_testing(
    mutate: Callable[[dict], None],
) -> None:
    macos_job = copy.deepcopy(_macos_job())
    mutate(macos_job)

    with pytest.raises(AssertionError, match=re.escape(_MACOS_STEPS_MESSAGE)):
        _assert_macos_steps_match_the_expected_list(macos_job)


# `--prefix <formula>` prints a per-formula directory under STUB_BREW_ROOT.
# `install` exits 1 when STUB_BREW_INSTALL_FAILS is set.
_BREW_STUB = (
    PIN_STEP_LOGGING_STUB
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
    return run_pin_step_script(
        tmp_path,
        _step_with_name(_macos_job(), _TOOL_STEP_NAME)["run"],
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


def test_the_macos_tool_step_puts_only_bash_timeout_and_sha256sum_first_on_path(tmp_path: Path) -> None:
    result, call_log = _run_tool_step(tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    brew_calls = [pin_step_call_arguments(line) for line in pin_step_calls_to(call_log, "brew")]
    assert [call for call in brew_calls if call[0] == "install"] == [["install", "bash", "coreutils"]]
    tool_dir = Path((tmp_path / "github-path").read_text().strip())
    brew_root = tmp_path / "brew"
    assert {entry.name: os.readlink(entry) for entry in tool_dir.iterdir()} == {
        "bash": f"{brew_root}/bash/bin/bash",
        "timeout": f"{brew_root}/coreutils/libexec/gnubin/timeout",
        "sha256sum": f"{brew_root}/coreutils/libexec/gnubin/sha256sum",
    }


def test_the_macos_tool_step_fails_without_touching_path_when_brew_install_fails(tmp_path: Path) -> None:
    result, _ = _run_tool_step(tmp_path, env_overrides={"STUB_BREW_INSTALL_FAILS": "1"})

    assert result.returncode != 0, completed_process_output(result)
    assert not (tmp_path / "github-path").exists()


_TOOLS_THE_VERSION_STEP_LOCATES = ("awk", "sed", "grep", "xargs", "stat", "date", "tr", "readlink", "sort")


def _run_version_step(
    tmp_path: Path, *, non_gnu_tool: str | None = None
) -> tuple[subprocess.CompletedProcess, Path]:
    """Run the version step with real text tools and stubs for the rest; `non_gnu_tool` reports another vendor."""
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    for tool in _TOOLS_THE_VERSION_STEP_LOCATES:
        real_tool = shutil.which(tool)
        assert real_tool, f"no {tool} on PATH"
        (stub_dir / tool).symlink_to(real_tool)
    stub_texts = {command: PIN_STEP_LOGGING_STUB for command in ("bash", "git", "gh", "sysctl")}
    for tool in ("timeout", "sha256sum"):
        vendor = "uutils" if tool == non_gnu_tool else "GNU"
        stub_texts[tool] = PIN_STEP_LOGGING_STUB + f"echo '{tool} ({vendor} coreutils) 9.0'\n"
    result, _ = run_pin_step_script(
        tmp_path,
        _step_with_name(_macos_job(), _VERSION_STEP_NAME)["run"],
        stub_dir=stub_dir,
        stub_texts=stub_texts,
        env={"PATH": str(stub_dir)},
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )
    return result, stub_dir


def test_the_macos_version_step_prints_where_each_text_and_file_tool_resolves(tmp_path: Path) -> None:
    result, stub_dir = _run_version_step(tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    expected_paths = {str(stub_dir / tool) for tool in _TOOLS_THE_VERSION_STEP_LOCATES}
    assert expected_paths <= set(result.stdout.splitlines()), completed_process_output(result)


@pytest.mark.parametrize("non_gnu_tool", ["timeout", "sha256sum"])
def test_the_macos_version_step_fails_on_a_non_gnu_build(tmp_path: Path, non_gnu_tool: str) -> None:
    result, _ = _run_version_step(tmp_path, non_gnu_tool=non_gnu_tool)

    assert result.returncode != 0, completed_process_output(result)


# Checks that compare the runner with the Ubuntu image, the only ones the macOS job may leave out.
_UBUNTU_IMAGE_CHECKS = (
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

# Exits 1 for the pass whose `-m` expression is STUB_PYTEST_FAILING_PASS.
_PYTEST_STUB = (
    PIN_STEP_LOGGING_STUB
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
    step_run = _step_with_name(_macos_job(), _GATE_RUN_STEP_NAME)["run"]
    env = {"PATH": str(stub_dir)}
    if failing_pass is not None:
        env["STUB_PYTEST_FAILING_PASS"] = failing_pass
    return run_pin_step_script(
        tmp_path,
        f"cd {shlex.quote(str(work_dir))}\n{step_run}",
        stub_dir=stub_dir,
        stub_texts={"pytest": _PYTEST_STUB},
        env=env,
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )


def test_the_macos_job_runs_a_parallel_then_a_serial_pass_over_the_gate_tests(tmp_path: Path) -> None:
    result, call_log = _run_gate_test_step(tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    selection = [
        "claude/.claude/hooks/tests/",
        "plugins/lovable-cloud/tests/",
        *_CURSOR_ADAPTER_TEST_FILES,
        *(word for node_id in _UBUNTU_IMAGE_CHECKS for word in ("--deselect", node_id)),
    ]
    assert [pin_step_call_arguments(line) for line in call_log] == [
        [*selection, "-v", "-m", "not timing"],
        [*selection, "-v", "-m", "timing", "-n0"],
    ]


@pytest.mark.parametrize("failing_pass", ["not timing", "timing"])
def test_the_macos_test_step_fails_when_either_pass_fails_and_still_runs_both(tmp_path: Path, failing_pass: str) -> None:
    result, call_log = _run_gate_test_step(tmp_path, failing_pass=failing_pass)

    assert result.returncode == 1, completed_process_output(result)
    assert len(pin_step_calls_to(call_log, "pytest")) == 2, call_log


def test_every_check_the_macos_job_deselects_is_a_collected_test() -> None:
    """pytest ignores a `--deselect` that matches nothing, so a renamed test would fail only on the macOS runner."""
    test_files = sorted({node_id.split("::")[0] for node_id in _UBUNTU_IMAGE_CHECKS})

    # Bounds a hung collection; no vendor value applies.
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", *test_files, "-n0", "--collect-only", "--verbosity=-1"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False, timeout=120,
    )

    assert completed.returncode == 0, completed_process_output(completed)
    collected_node_ids = {line.strip() for line in completed.stdout.splitlines() if "::" in line}
    assert set(_UBUNTU_IMAGE_CHECKS) <= collected_node_ids, set(_UBUNTU_IMAGE_CHECKS) - collected_node_ids
