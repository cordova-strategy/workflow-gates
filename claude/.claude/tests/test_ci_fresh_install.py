"""fresh-install.yml and wsl-install.yml run README.md's install blocks.

These tests hold what those runs depend on and the containment checks below, which compare only the container start step
in full.

Whether the install works on a fresh Ubuntu is covered only by the workflows' own runs.
"""
from __future__ import annotations

import re
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest
import yaml
from ci_fresh_install_helpers import (
    ADDING,
    ALREADY_REGISTERED,
    INSTALL_WARNING,
    INSTALLING,
    RE_REGISTERING,
    run_fresh_install_lib,
)
from helpers import (
    HOOKS_DIR,
    REPO_ROOT,
    bash_input,
    ci_step_with_name,
    ci_tests_workflow,
    completed_process_output,
    init_git_repo_with_commit,
    install_shell_exec_guard,
    run_hook_reason,
    setup_python_steps,
)


@pytest.fixture(autouse=True)
def _guard_shell_exec(monkeypatch):
    """This tree has no conftest, so each module installs the guard itself."""
    install_shell_exec_guard(monkeypatch)


_README = REPO_ROOT / "README.md"
_WORKFLOW_PATH = ".github/workflows/fresh-install.yml"
_WSL_WORKFLOW_PATH = ".github/workflows/wsl-install.yml"


def _lib_value(name: str) -> str:
    result = run_fresh_install_lib(f'printf "%s" "${name}"')
    assert result.returncode == 0, completed_process_output(result)
    return result.stdout


def _readme_block(name: str) -> list[str]:
    result = run_fresh_install_lib('extract_readme_block "$1" "$2"', str(_README), name)
    assert result.returncode == 0, completed_process_output(result)
    return result.stdout.splitlines()


def test_the_readme_package_block_extracts() -> None:
    assert any(line.startswith("sudo apt install ") for line in _readme_block("ubuntu-packages"))


def test_the_script_installs_the_python_minor_the_suite_runs_on() -> None:
    pins = {step["with"]["python-version"] for _, step in setup_python_steps(ci_tests_workflow())}

    assert pins == {_lib_value("CI_PYTHON_VERSION")}


def test_the_readme_quickstart_clones_the_url_the_script_redirects_to_the_bundle() -> None:
    assert f"git clone {_lib_value('CI_README_CLONE_URL')} ~/claude-config" in _readme_block("quickstart")


def test_the_gate_gives_an_unreviewed_commit_the_phrase_the_script_expects(tmp_path: Path, monkeypatch) -> None:
    repo = init_git_repo_with_commit(tmp_path / "repo", content="first\n")
    (repo / "f.txt").write_text("second\n")
    subprocess.run(["git", "add", "f.txt"], cwd=repo, check=True)
    # With this unset and an empty HOME, no review marker on this machine can allow the commit.
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)

    reason = run_hook_reason(
        HOOKS_DIR / "require-code-review.sh", bash_input("git commit -m change"), cwd=repo, home=tmp_path / "home"
    )

    assert reason is not None
    assert _lib_value("CI_GATE_DENY_PHRASE") in reason


_REGISTER_SCRIPT = "claude/.claude/scripts/register-marketplace.sh"


# A reworded message would make its log check always pass or always fail.
@pytest.mark.parametrize(
    ("emitter", "phrase"),
    [
        ("install.sh", INSTALL_WARNING),
        ("install.sh", INSTALLING),
        (_REGISTER_SCRIPT, INSTALLING),
        (_REGISTER_SCRIPT, ADDING),
        (_REGISTER_SCRIPT, RE_REGISTERING),
        (_REGISTER_SCRIPT, ALREADY_REGISTERED),
    ],
)
def test_a_phrase_the_log_checks_look_for_is_still_printed(emitter: str, phrase: str) -> None:
    printing_lines = [
        line for line in (REPO_ROOT / emitter).read_text(encoding="utf-8").splitlines()
        if "echo" in line and phrase in line
    ]

    assert printing_lines, f"{emitter} no longer echoes {phrase!r}"


def _workflow(path: str = _WORKFLOW_PATH) -> dict:
    return yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))


_REPO_DIR_FILE_REFERENCE = re.compile(r"\$REPO_DIR/([\w./-]+\.(?:sh|py|psv|json))")


def _files_install_sh_names() -> set[str]:
    code_lines = (
        line for line in (REPO_ROOT / "install.sh").read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    named = {path for line in code_lines for path in _REPO_DIR_FILE_REFERENCE.findall(line)}
    assert named, "install.sh names no file as $REPO_DIR/<path> -- did the reference form change?"
    return named


def _files_the_fresh_install_run_reads() -> set[str]:
    plugin_manifests = {
        manifest.relative_to(REPO_ROOT).as_posix()
        for manifest in REPO_ROOT.glob("plugins/*/.claude-plugin/plugin.json")
    }
    assert plugin_manifests, "no plugin manifest found"
    return _files_install_sh_names() | plugin_manifests | {
        "README.md",
        "install.sh",
        ".claude-plugin/marketplace.json",
        "claude/.claude/settings.json",
        "claude/.claude/hooks/_config.sh",
        "claude/.claude/hooks/_lib.sh",
        "claude/.claude/hooks/config-keys.psv",
        "claude/.claude/hooks/require-code-review.sh",
        "claude/.claude/hooks/shell-syntax-tree.py",
        "claude/.local/bin/cleanup-merged-branches",
        "scripts/_ci-fresh-install-lib.sh",
        "scripts/ci-fresh-install.sh",
        _WORKFLOW_PATH,
    }


def test_a_change_to_any_file_the_run_reads_starts_the_workflow() -> None:
    # YAML 1.1 loads the unquoted `on` key as the boolean True.
    path_filters = _workflow()[True]["pull_request"]["paths"]
    files_read = _files_the_fresh_install_run_reads()

    assert [path for path in files_read if not Path(REPO_ROOT / path).is_file()] == []
    unfiltered = sorted(
        path for path in files_read
        if not any(PurePosixPath(path).full_match(path_filter) for path_filter in path_filters)
    )
    assert unfiltered == []


def test_a_change_to_the_wsl_workflow_or_a_script_it_runs_starts_it() -> None:
    path_filters = _workflow(_WSL_WORKFLOW_PATH)[True]["pull_request"]["paths"]

    assert set(path_filters) == {_WSL_WORKFLOW_PATH, "scripts/_ci-fresh-install-lib.sh", "scripts/ci-fresh-install.sh"}


def test_both_workflows_pin_the_same_claude_code_version() -> None:
    pinned = _workflow(_WSL_WORKFLOW_PATH)["jobs"]["wsl"]["env"]["CLAUDE_VERSION"]

    assert re.fullmatch(r"\d+\.\d+\.\d+", pinned)
    assert f"'{pinned}'" in _workflow()["jobs"]["container"]["env"]["CLAUDE_VERSION"]


def test_a_step_using_wsl_makes_one_call_on_its_last_line() -> None:
    """The Windows runner's default shell takes a step's exit code from its last native command only."""
    steps = _workflow(_WSL_WORKFLOW_PATH)["jobs"]["wsl"]["steps"]
    wsl_runs = [step["run"].strip() for step in steps if "wsl " in step.get("run", "")]

    assert wsl_runs
    assert [run for run in wsl_runs if run.count("wsl ") != 1 or "wsl " not in run.splitlines()[-1]] == []


@pytest.mark.parametrize("workflow_path", [_WORKFLOW_PATH, _WSL_WORKFLOW_PATH])
def test_no_job_or_step_can_be_skipped_or_have_its_failure_ignored(workflow_path: str) -> None:
    jobs = _workflow(workflow_path)["jobs"]

    nodes = [node for job in jobs.values() for node in (job, *job["steps"])]
    assert nodes
    assert [node for node in nodes if {"if", "continue-on-error"} & node.keys()] == []


_CONTAINER_STEP_NAME = "Start the container"

# Spelled out in full because one more mount or flag widens what the container can reach.
_EXPECTED_CONTAINER_RUN_BODY = """\
docker run --detach --init --name fresh-install \\
  --volume "$RUNNER_TEMP/repo.bundle:/ci/repo.bundle:ro" \\
  --volume "$GITHUB_WORKSPACE/scripts:/ci/scripts:ro" \\
  --volume "$GITHUB_WORKSPACE/README.md:/ci/README.md:ro" \\
  ubuntu:24.04 sleep infinity
"""

_PERMISSIONS_VIOLATION = "top-level permissions are not exactly contents: read"
_JOB_PERMISSIONS_VIOLATION = "a job sets its own permissions"
_TRIGGERS_VIOLATION = "the triggers differ from the expected ones"
_TOKEN_VIOLATION = "the workflow references a secret or the token"
_CHECKOUT_VIOLATION = "a checkout does not set persist-credentials: false"
_CONTAINER_STEP_VIOLATION = "the container start step's run body differs from the expected literal"
_EXEC_ENV_VIOLATION = "a docker exec passes environment variables into the container"


def _docker_exec_passes_env(run_body: str) -> bool:
    for line in run_body.replace("\\\n", " ").splitlines():
        if "docker exec" not in line:
            continue
        words = shlex.split(line)
        options = words[words.index("exec") + 1:]
        # Words after the container name belong to the command run inside it.
        if "fresh-install" in options:
            options = options[:options.index("fresh-install")]
        if any(option.startswith("--env") or re.match(r"-[a-z]*e", option) for option in options):
            return True
    return False


def _steps(workflow: dict) -> list[dict]:
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def _access_violations(workflow: dict, workflow_text: str, triggers: set[str]) -> list[str]:
    """The checks on what a run may be started by and what credentials it holds, which apply to both workflows."""
    checkouts = [step for step in _steps(workflow) if step.get("uses", "").startswith("actions/checkout@")]
    checks = {
        _PERMISSIONS_VIOLATION: workflow.get("permissions") != {"contents": "read"},
        _JOB_PERMISSIONS_VIOLATION: any("permissions" in job for job in workflow["jobs"].values()),
        _TRIGGERS_VIOLATION: set(workflow[True]) != triggers,
        _TOKEN_VIOLATION: "secrets." in workflow_text or "github.token" in workflow_text,
        _CHECKOUT_VIOLATION: not checkouts
        or any(step.get("with", {}).get("persist-credentials") is not False for step in checkouts),
    }
    return [violation for violation, is_violated in checks.items() if is_violated]


def _containment_violations(workflow: dict, workflow_text: str) -> list[str]:
    steps = _steps(workflow)
    container_runs = [step.get("run") for step in steps if step.get("name") == _CONTAINER_STEP_NAME]
    checks = {
        _CONTAINER_STEP_VIOLATION: container_runs != [_EXPECTED_CONTAINER_RUN_BODY],
        _EXEC_ENV_VIOLATION: any(_docker_exec_passes_env(step.get("run", "")) for step in steps),
    }
    return _access_violations(workflow, workflow_text, {"pull_request", "schedule", "workflow_dispatch"}) + [
        violation for violation, is_violated in checks.items() if is_violated
    ]


def test_the_real_workflow_keeps_the_install_contained() -> None:
    workflow_text = (REPO_ROOT / _WORKFLOW_PATH).read_text(encoding="utf-8")

    assert _containment_violations(_workflow(), workflow_text) == []


def test_the_real_wsl_workflow_holds_read_access_only() -> None:
    workflow_text = (REPO_ROOT / _WSL_WORKFLOW_PATH).read_text(encoding="utf-8")

    assert _access_violations(_workflow(_WSL_WORKFLOW_PATH), workflow_text, {"pull_request", "workflow_dispatch"}) == []


def _widen_the_permissions(workflow: dict) -> None:
    workflow["permissions"]["contents"] = "write"


def _set_permissions_on_the_job(workflow: dict) -> None:
    workflow["jobs"]["container"]["permissions"] = {"contents": "write"}


def _add_a_trigger(workflow: dict) -> None:
    workflow[True]["pull_request_target"] = None


def _pass_a_secret_to_the_job(workflow: dict) -> None:
    workflow["jobs"]["container"]["env"]["API_KEY"] = "${{ secrets.API_KEY }}"


def _pass_the_token_to_the_job(workflow: dict) -> None:
    workflow["jobs"]["container"]["env"]["GH_TOKEN"] = "${{ github.token }}"


def _persist_the_checkout_credentials(workflow: dict) -> None:
    del workflow["jobs"]["container"]["steps"][0]["with"]["persist-credentials"]


def _mount_the_whole_checkout(workflow: dict) -> None:
    step = ci_step_with_name(workflow["jobs"]["container"], _CONTAINER_STEP_NAME)
    step["run"] = step["run"].replace("$GITHUB_WORKSPACE/scripts:", "$GITHUB_WORKSPACE:")


def _exec_with_a_short_env_flag(workflow: dict) -> None:
    step = ci_step_with_name(workflow["jobs"]["container"], "Create the install user")
    step["run"] = step["run"].replace("docker exec", "docker exec -e RUNNER_TEMP")


def _exec_with_a_long_env_flag(workflow: dict) -> None:
    step = ci_step_with_name(workflow["jobs"]["container"], "Install and check")
    step["run"] = step["run"].replace("docker exec", "docker exec --env=CI=1")


@pytest.mark.parametrize(
    ("mutate", "violation"),
    [
        pytest.param(_widen_the_permissions, _PERMISSIONS_VIOLATION, id="wider-permissions"),
        pytest.param(_set_permissions_on_the_job, _JOB_PERMISSIONS_VIOLATION, id="job-permissions"),
        pytest.param(_add_a_trigger, _TRIGGERS_VIOLATION, id="added-trigger"),
        pytest.param(_pass_a_secret_to_the_job, _TOKEN_VIOLATION, id="secret-reference"),
        pytest.param(_pass_the_token_to_the_job, _TOKEN_VIOLATION, id="token-reference"),
        pytest.param(_persist_the_checkout_credentials, _CHECKOUT_VIOLATION, id="persisted-credentials"),
        pytest.param(_mount_the_whole_checkout, _CONTAINER_STEP_VIOLATION, id="wider-mount"),
        pytest.param(_exec_with_a_short_env_flag, _EXEC_ENV_VIOLATION, id="exec-short-env-flag"),
        pytest.param(_exec_with_a_long_env_flag, _EXEC_ENV_VIOLATION, id="exec-long-env-flag"),
    ],
)
def test_the_containment_check_rejects_a_widened_workflow(
    mutate: Callable[[dict], None], violation: str
) -> None:
    workflow = _workflow()
    mutate(workflow)

    assert _containment_violations(workflow, yaml.safe_dump(workflow)) == [violation]
