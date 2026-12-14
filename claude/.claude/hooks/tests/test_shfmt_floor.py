"""Tests for the shfmt floor in `_config.sh` and tests.yml's shfmt pin.

The pin is the CI step that installs the shfmt build the shell-syntax-tree tests run on.

Sections:

- the pin's literals: a dotted version and a SHA-256 digest;
- the pin equals the floor `_config.sh` holds;
- the step's place: it runs in both legs, after the stow step;
- the runner's shfmt is the pin, which shows the step ran;
- the step's `run:` body, executed against stub `curl` and `sudo`, a stub shfmt asset, the real `install` and `sha256sum`;
- the floor functions in `_config.sh`, run by sourcing it, over the spellings of a shfmt version.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import (
    BASH_PATH,
    CI_INSTALL_STEP_NAME,
    HOOKS_DIR,
    PIN_STEP_LOGGING_STUB,
    StubShfmt,
    ci_test_slice_job,
    ci_test_slice_step,
    ci_tests_workflow,
    pin_step_calls_to,
    pin_step_sudo_stub,
    run_pin_step_script,
    write_stub_shfmt,
)
from helpers import completed_process_output as _output_of

from ._shell_parse_expectations import SHFMT_BELOW_FLOOR_VERSION, SHFMT_FLOOR_VERSION, path_without_shfmt
from .test_bash_floor import README_REQUIREMENTS, _run_in_bash
from .test_git_floor import python_floor_fields, run_install_sh_in_tmp_repo, shfmt_floor_version
from .test_install_sh_claude_code_version_check import _extract_marked_block

_PIN_STEP_ID = "pin-shfmt"
_INSTALL_DIR_SEAM = "CI_SHFMT_INSTALL_DIR"
_CONFIG_SH = HOOKS_DIR / "_config.sh"

# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 60

# Where the step installs shfmt on the runner, which is also where the step requires `command -v shfmt` to resolve.
_CI_SHFMT_INSTALL_PATH = "/usr/local/bin/shfmt"


def _pin_step() -> dict:
    return ci_test_slice_step(_PIN_STEP_ID)


def _pin_step_env() -> dict:
    return _pin_step().get("env", {})


class TestPinLiterals:
    def test_the_version_is_a_quoted_dotted_three_field_version(self) -> None:
        pinned_version = _pin_step_env().get("CI_SHFMT_VERSION")
        assert isinstance(pinned_version, str), f"CI_SHFMT_VERSION must be a quoted string, got {pinned_version!r}"
        assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", pinned_version), pinned_version

    def test_the_digest_is_a_quoted_lowercase_sha256_hex_literal(self) -> None:
        pinned_digest = _pin_step_env().get("CI_SHFMT_SHA256")
        assert isinstance(pinned_digest, str), f"CI_SHFMT_SHA256 must be a quoted string, got {pinned_digest!r}"
        assert re.fullmatch(r"[0-9a-f]{64}", pinned_digest), pinned_digest


class TestPinEqualsTheFloor:
    def test_the_pinned_version_is_the_floor_in_config_sh(self) -> None:
        """The pin is the floor build, so a floor change cannot leave CI testing another shfmt."""
        pinned_version = _pin_step_env()["CI_SHFMT_VERSION"]
        assert pinned_version == shfmt_floor_version(), (
            f"tests.yml's {_PIN_STEP_ID} step pins shfmt {pinned_version} but _config.sh's floor is {shfmt_floor_version()}."
            " A floor change moves the pin, its digest and the floor together."
        )

    def test_the_floor_in_config_sh_is_the_one_the_tests_spell(self) -> None:
        assert shfmt_floor_version() == SHFMT_FLOOR_VERSION, (
            f"_config.sh's floor is {shfmt_floor_version()} but SHFMT_FLOOR_VERSION in _shell_parse_expectations.py"
            f" is {SHFMT_FLOOR_VERSION}. A floor change moves both, with the pin and its digest."
        )


def _position_of_step(steps: list[dict], key: str, value: str) -> int:
    """The index of the first step whose `key` is `value`, failing with the missing step's name when none is."""
    for position, step in enumerate(steps):
        if step.get(key) == value:
            return position
    pytest.fail(f"tests.yml's test-slice job has no step with {key} {value!r} -- did the step move or get renamed?")


class TestPinStepPlacement:
    def test_the_step_runs_in_both_legs(self) -> None:
        condition = _pin_step()["if"]
        assert "steps.detect.outputs.changed == 'true'" in condition
        assert "matrix.slice" not in condition, f"the pin step must not name a leg: {condition!r}"

    def test_the_step_runs_after_the_stow_step(self) -> None:
        steps = ci_test_slice_job()["steps"]
        pin_position = _position_of_step(steps, "id", _PIN_STEP_ID)
        stow_position = _position_of_step(steps, "name", CI_INSTALL_STEP_NAME)
        assert stow_position < pin_position

    def test_the_step_precedes_every_pytest_step(self) -> None:
        steps = ci_test_slice_job()["steps"]
        pin_position = _position_of_step(steps, "id", _PIN_STEP_ID)
        pytest_positions = [i for i, step in enumerate(steps) if str(step.get("run", "")).startswith("pytest")]
        assert pytest_positions, "vacuous check: no step whose run starts with pytest was found"
        assert all(pin_position < position for position in pytest_positions), (pin_position, pytest_positions)

    def test_no_workflow_job_or_step_env_sets_the_install_dir_seam(self) -> None:
        workflow = ci_tests_workflow()
        assert any(
            "CI_SHFMT_VERSION" in block for block in _env_blocks_of(workflow)
        ), "vacuous check: the pin step's env was not scanned"
        assert not _env_blocks_setting_the_install_dir_seam(workflow)


def _env_blocks_of(workflow: dict) -> list[dict]:
    """The workflow's own `env:` block, then each job's and each step's."""
    env_blocks = [workflow.get("env") or {}]
    for job in workflow["jobs"].values():
        env_blocks.append(job.get("env") or {})
        env_blocks.extend(step.get("env") or {} for step in job.get("steps") or [])
    return env_blocks


def _env_blocks_setting_the_install_dir_seam(workflow: dict) -> list[dict]:
    return [block for block in _env_blocks_of(workflow) if _INSTALL_DIR_SEAM in block]


class TestInstallDirSeamScan:
    """The scan flags the seam at each level of `env:`, and passes a workflow that does not set it."""

    SEAM_VALUE = {_INSTALL_DIR_SEAM: "/elsewhere"}

    def test_a_workflow_with_no_seam_in_any_env_block_is_clean(self) -> None:
        workflow = {"env": {"A": "1"}, "jobs": {"job": {"env": {"B": "2"}, "steps": [{"env": {"C": "3"}}, {"run": "true"}]}}}

        assert _env_blocks_setting_the_install_dir_seam(workflow) == []

    def test_a_workflow_with_no_env_blocks_at_all_is_clean(self) -> None:
        assert _env_blocks_setting_the_install_dir_seam({"jobs": {"job": {"steps": [{"run": "true"}]}}}) == []

    @pytest.mark.parametrize("level", ["workflow", "job", "step"])
    def test_the_seam_set_at_any_level_is_flagged(self, level: str) -> None:
        workflow = {"jobs": {"job": {"steps": [{"run": "true"}]}}}
        if level == "workflow":
            workflow["env"] = self.SEAM_VALUE
        elif level == "job":
            workflow["jobs"]["job"]["env"] = self.SEAM_VALUE
        else:
            workflow["jobs"]["job"]["steps"][0]["env"] = self.SEAM_VALUE

        assert _env_blocks_setting_the_install_dir_seam(workflow) == [self.SEAM_VALUE]


@pytest.mark.skipif(
    not os.environ.get("GITHUB_ACTIONS"),
    reason="CI-only: compares the pinned build to the runner's installed shfmt",
)
def test_ci_shfmt_equals_the_pin() -> None:
    pinned_version = _pin_step_env()["CI_SHFMT_VERSION"]
    assert shutil.which("shfmt") == _CI_SHFMT_INSTALL_PATH, (
        f"CI resolves shfmt to {shutil.which('shfmt')!r}, not the {_CI_SHFMT_INSTALL_PATH} the {_PIN_STEP_ID} step installs"
    )
    running_shfmt = subprocess.run(
        ["shfmt", "--version"], capture_output=True, text=True, check=True, timeout=_BASH_RUN_TIMEOUT_SECONDS
    ).stdout.strip()
    assert running_shfmt.removeprefix("v") == pinned_version, (
        f"CI's `shfmt --version` printed {running_shfmt!r} but tests.yml's {_PIN_STEP_ID} step pins {pinned_version}."
        f" Either the step did not run before the tests, or the pin and the build it installs differ."
    )


# Differs from the workflow pin so a version hard-coded in the step body fails the tests.
_FIXTURE_VERSION = "9.99.0"
_OTHER_DIGEST = hashlib.sha256(b"other bytes").hexdigest()

# The `curl` stub writes STUB_CURL_BODY to the path after `--output`.
# It exits 22 after an error line of its own when STUB_CURL_FAILS is set.
_CURL_STUB = (
    PIN_STEP_LOGGING_STUB
    + """if [ -n "${STUB_CURL_FAILS:-}" ]; then
  echo "curl: (22) stub fetch failed" >&2
  exit 22
fi
output=""
while [ "$#" -gt 0 ]; do
  [ "$1" = "--output" ] && output="$2"
  shift
done
printf '%s' "$STUB_CURL_BODY" > "$output"
"""
)
# The `install` stub logs the SHA-256 of the file it was asked to install, at the call, on a line of its own.
# It then runs the real `install` on that file, or on STUB_INSTALL_ALTERNATE_SOURCE when that is set,
# so the installed bytes are checkable.
_INSTALL_STUB = (
    PIN_STEP_LOGGING_STUB
    + """read -r installed_digest _ < <(sha256sum "$3")
printf 'installed-digest <%s>\\n' "$installed_digest" >> "$STUB_LOG"
[ -z "${STUB_INSTALL_ALTERNATE_SOURCE:-}" ] || set -- "$1" "$2" "$STUB_INSTALL_ALTERNATE_SOURCE" "$4"
exec "$STUB_REAL_INSTALL" "$@"
"""
)

# A clause of the step's own message for each failure, held by that message and no other of the step's.
# The stubs' and sha256sum's lines do not contain them.
_FETCH_FAILURE_SENTENCE = "failed, so no digest was checked"
_DIGEST_FAILURE_SENTENCE = "so the binary was not installed"
_INSTALLED_DIGEST_FAILURE_SENTENCE = "The SHA-256 of the installed"
_RESOLVED_PATH_FAILURE_SENTENCE = "on PATH, not the installed"


def _require_sha256sum() -> str:
    """The real `sha256sum` the step's check runs. Skips locally without one, and fails under GITHUB_ACTIONS."""
    sha256sum_path = shutil.which("sha256sum")
    if sha256sum_path:
        return sha256sum_path
    if os.environ.get("GITHUB_ACTIONS"):
        pytest.fail("sha256sum missing in CI -- the pin step's check needs it")
    pytest.skip("sha256sum not installed; the pin step's check needs it")


class _PinStepRun(NamedTuple):
    result: subprocess.CompletedProcess
    call_log: list[str]
    asset_shfmt: StubShfmt  # The stub shfmt curl serves. Its installed copy logs to the same place.
    other_shfmt: StubShfmt | None
    asset_digest: str
    install_dir: Path


def _run_pin_step(
    tmp_path: Path,
    *,
    env_overrides: dict[str, str] | None = None,
    another_shfmt_first_on_path: bool = False,
    install_dir_on_path: bool = True,
    default_install_dir: bool = False,
) -> _PinStepRun:
    """Run the `pin-shfmt` step's `run:` body under bash against stub commands, a stub shfmt asset and the real `install`.

    The stubs' directory stands in for /usr/local/bin and is on PATH, unless `install_dir_on_path` is False.
    With `another_shfmt_first_on_path`, a second stub shfmt precedes it on PATH.
    With `default_install_dir`, the step gets no install directory, so its destination is /usr/local/bin
    and the `sudo` stub refuses the install, which writes nothing outside `tmp_path`.
    """
    real_sha256sum = _require_sha256sum()
    real_mktemp = shutil.which("mktemp")
    real_install = shutil.which("install")
    assert real_mktemp, "no mktemp on PATH"
    assert real_install, "no install on PATH"
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    asset_dir = tmp_path / "asset"
    asset_dir.mkdir()
    asset_shfmt = write_stub_shfmt(asset_dir / "shfmt", version_line=f"v{_FIXTURE_VERSION}")
    asset_text = asset_shfmt.path.read_text()
    asset_digest = hashlib.sha256(asset_text.encode()).hexdigest()
    (stub_dir / "sha256sum").symlink_to(real_sha256sum)
    (stub_dir / "mktemp").symlink_to(real_mktemp)

    install_dir = stub_dir
    if not install_dir_on_path:
        install_dir = tmp_path / "off-path-install"
        install_dir.mkdir()
    path_entries = [str(stub_dir)]
    other_shfmt = None
    if another_shfmt_first_on_path:
        other_dir = tmp_path / "other-shfmt"
        other_dir.mkdir()
        other_shfmt = write_stub_shfmt(other_dir / "shfmt", version_line=f"v{_FIXTURE_VERSION}")
        path_entries.insert(0, str(other_dir))

    env = {
        "PATH": os.pathsep.join(path_entries),
        "TMPDIR": str(tmp_path),
        "STUB_CURL_BODY": asset_text,
        "STUB_REAL_INSTALL": real_install,
        "CI_SHFMT_VERSION": _FIXTURE_VERSION,
        "CI_SHFMT_SHA256": asset_digest,
    }
    if not default_install_dir:
        env[_INSTALL_DIR_SEAM] = str(install_dir)
    env.update(env_overrides or {})
    result, call_log = run_pin_step_script(
        tmp_path,
        _pin_step()["run"],
        stub_dir=stub_dir,
        stub_texts={
            "curl": _CURL_STUB,
            "sudo": pin_step_sudo_stub("install", install_root=tmp_path),
            "install": _INSTALL_STUB,
        },
        env=env,
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )
    return _PinStepRun(result, call_log, asset_shfmt, other_shfmt, asset_digest, install_dir)


def _arguments_of(call_line: str) -> list[str]:
    return re.findall(r"<([^>]*)>", call_line)


class TestPinStepRunBody:
    """The fetch, the digest checks and the install decide what CI runs on, so the `run:` body executes here against stubs."""

    def test_a_matching_digest_installs_the_downloaded_bytes_after_the_check_and_prints_the_version(
        self, tmp_path: Path
    ) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        assert [line.split(" ", 1)[0] for line in run.call_log] == ["curl", "sudo", "installed-digest"], run.call_log
        install_calls = pin_step_calls_to(run.call_log, "install")
        assert len(install_calls) == 1, run.call_log
        install_arguments = _arguments_of(install_calls[0])
        assert install_arguments[:2] == ["-m", "0755"], install_calls
        assert install_arguments[3] == str(run.install_dir / "shfmt")
        assert _arguments_of(run.call_log[2]) == [run.asset_digest]
        assert [call.argv for call in run.asset_shfmt.calls()] == [["--version"]]
        assert f"shfmt resolved on PATH: {run.install_dir / 'shfmt'}" in run.result.stdout, _output_of(run.result)

    def test_the_fetch_carries_the_bounding_and_https_only_flags(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        curl_arguments = _arguments_of(pin_step_calls_to(run.call_log, "curl")[0])
        for flag in ("--retry", "--retry-max-time", "--max-time"):
            assert flag in curl_arguments, curl_arguments
            assert curl_arguments[curl_arguments.index(flag) + 1].isdigit(), (flag, curl_arguments)
        for flag in ("--proto", "--proto-redir"):
            assert curl_arguments[curl_arguments.index(flag) + 1] == "=https", (flag, curl_arguments)

    def test_the_retry_window_exceeds_one_attempts_cap_so_a_timed_out_attempt_can_retry(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        curl_arguments = _arguments_of(pin_step_calls_to(run.call_log, "curl")[0])
        retry_window_seconds = int(curl_arguments[curl_arguments.index("--retry-max-time") + 1])
        attempt_cap_seconds = int(curl_arguments[curl_arguments.index("--max-time") + 1])
        assert retry_window_seconds > attempt_cap_seconds, curl_arguments

    def test_the_fetch_fails_on_http_errors_follows_redirects_and_shows_its_error(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        curl_arguments = _arguments_of(pin_step_calls_to(run.call_log, "curl")[0])
        for flag in ("--fail", "--location", "--silent", "--show-error"):
            assert flag in curl_arguments, (flag, curl_arguments)

    def test_another_shfmt_earlier_on_path_exits_1_naming_the_resolved_path_after_the_install(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, another_shfmt_first_on_path=True)

        assert run.result.returncode == 1, _output_of(run.result)
        assert _RESOLVED_PATH_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert str(tmp_path / "other-shfmt" / "shfmt") in run.result.stderr, _output_of(run.result)
        assert len(pin_step_calls_to(run.call_log, "install")) == 1, run.call_log
        assert run.asset_shfmt.calls() == []
        assert run.other_shfmt is not None
        assert run.other_shfmt.calls() == []

    def test_an_install_dir_off_path_exits_1_reporting_that_no_shfmt_was_found(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, install_dir_on_path=False)

        assert run.result.returncode == 1, _output_of(run.result)
        assert _RESOLVED_PATH_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert "shfmt resolves to 'none found'" in run.result.stderr, _output_of(run.result)
        assert len(pin_step_calls_to(run.call_log, "install")) == 1, run.call_log
        assert run.asset_shfmt.calls() == []

    def test_the_default_install_dir_is_usr_local_bin(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, default_install_dir=True)

        install_calls = pin_step_calls_to(run.call_log, "install")
        assert len(install_calls) == 1, (run.call_log, _output_of(run.result))
        assert _arguments_of(install_calls[0])[3] == _CI_SHFMT_INSTALL_PATH

    def test_the_fetch_url_holds_the_version_from_the_env_and_not_the_workflow_pin(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        fetched_urls = [
            argument for argument in _arguments_of(pin_step_calls_to(run.call_log, "curl")[0]) if "://" in argument
        ]
        assert fetched_urls == [
            f"https://github.com/mvdan/sh/releases/download/v{_FIXTURE_VERSION}/shfmt_v{_FIXTURE_VERSION}_linux_amd64"
        ]
        assert _pin_step_env()["CI_SHFMT_VERSION"] not in fetched_urls[0]

    def test_a_digest_mismatch_exits_non_zero_names_the_check_and_makes_no_install_call(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, env_overrides={"CI_SHFMT_SHA256": _OTHER_DIGEST})

        assert run.result.returncode != 0, _output_of(run.result)
        assert _DIGEST_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert pin_step_calls_to(run.call_log, "curl"), run.call_log
        assert pin_step_calls_to(run.call_log, "install") == [], run.call_log
        assert run.asset_shfmt.calls() == []

    def test_installed_bytes_that_differ_from_the_checked_bytes_exit_1_naming_the_installed_file(
        self, tmp_path: Path
    ) -> None:
        # A logging stub shfmt with other bytes, so a run of the installed file would show in its log.
        alternate_dir = tmp_path / "alternate"
        alternate_dir.mkdir()
        alternate_shfmt = write_stub_shfmt(alternate_dir / "shfmt", version_line="v0.0.1")

        run = _run_pin_step(tmp_path, env_overrides={"STUB_INSTALL_ALTERNATE_SOURCE": str(alternate_shfmt.path)})

        assert run.result.returncode == 1, _output_of(run.result)
        assert _INSTALLED_DIGEST_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert str(run.install_dir / "shfmt") in run.result.stderr, _output_of(run.result)
        assert _DIGEST_FAILURE_SENTENCE not in run.result.stderr, _output_of(run.result)
        assert len(pin_step_calls_to(run.call_log, "install")) == 1, run.call_log
        assert alternate_shfmt.calls() == []

    def test_a_failed_fetch_exits_1_names_the_fetch_and_makes_no_install_call(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, env_overrides={"STUB_CURL_FAILS": "1"})

        assert run.result.returncode == 1, _output_of(run.result)
        assert _FETCH_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert "re-run the job first" in run.result.stderr, _output_of(run.result)
        assert _DIGEST_FAILURE_SENTENCE not in run.result.stderr, _output_of(run.result)
        assert "curl: (22) stub fetch failed" in run.result.stderr, _output_of(run.result)
        assert pin_step_calls_to(run.call_log, "install") == [], run.call_log
        assert run.asset_shfmt.calls() == []

    @pytest.mark.parametrize("missing_key", ["CI_SHFMT_VERSION", "CI_SHFMT_SHA256"])
    def test_a_missing_key_exits_non_zero_naming_the_key_before_any_call(self, tmp_path: Path, missing_key: str) -> None:
        run = _run_pin_step(tmp_path, env_overrides={missing_key: ""})

        assert run.result.returncode != 0, _output_of(run.result)
        assert missing_key in run.result.stderr, _output_of(run.result)
        assert run.call_log == [], run.call_log


class TestSudoStubInstallRoot:
    """The run-body tests run the real `install`, so the `sudo` stub is what keeps a step that ignores the seam inside tmp_path.

    The test's `outside` directory stands in for /usr/local/bin and is itself under tmp_path.
    """

    def _sudo_install(self, tmp_path: Path, destination: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        real_install = shutil.which("install")
        assert real_install, "no install on PATH"
        stub_dir = tmp_path / "stubs"
        stub_dir.mkdir()
        (tmp_path / "allowed").mkdir()
        (tmp_path / "outside").mkdir()
        source_file = tmp_path / "source"
        source_file.write_text("payload")
        return run_pin_step_script(
            tmp_path,
            f"sudo install -m 0755 {shlex.quote(str(source_file))} {shlex.quote(destination)}\n",
            stub_dir=stub_dir,
            stub_texts={
                "sudo": pin_step_sudo_stub("install", install_root=tmp_path / "allowed"),
                "install": f'#!/bin/bash\nexec {shlex.quote(real_install)} "$@"\n',
            },
            env={"PATH": str(stub_dir)},
            timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
        )

    def test_a_destination_under_the_root_is_installed(self, tmp_path: Path) -> None:
        installed_file = tmp_path / "allowed" / "shfmt"

        result, _ = self._sudo_install(tmp_path, str(installed_file))

        assert result.returncode == 0, _output_of(result)
        assert installed_file.read_text() == "payload"

    @pytest.mark.parametrize(
        "destination_parts",
        [("outside", "shfmt"), ("allowed", "..", "outside", "shfmt")],
        ids=["outside-the-root", "dot-dot-out-of-the-root"],
    )
    def test_a_destination_outside_the_root_is_refused_and_nothing_is_written(
        self, tmp_path: Path, destination_parts: tuple[str, ...]
    ) -> None:
        result, call_log = self._sudo_install(tmp_path, str(tmp_path.joinpath(*destination_parts)))

        assert result.returncode == 2, _output_of(result)
        assert "refusing to install" in result.stderr, _output_of(result)
        assert not (tmp_path / "outside" / "shfmt").exists()
        assert len(pin_step_calls_to(call_log, "install")) == 1, call_log


def _run_floor_script(
    tmp_path: Path, script: str, *, path_dir: Path, args: tuple[str, ...] = (), whole_path: str | None = None
) -> subprocess.CompletedProcess:
    """Run `script` in bash with `_config.sh` sourced, and `path_dir` then the system directories as PATH.

    A `whole_path` is the PATH instead, for a run that must resolve no shfmt.
    """
    return subprocess.run(
        [BASH_PATH, "-c", f'. "$1"\nshift\n{script}', "_", str(_CONFIG_SH), *args],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": f"{path_dir}:/usr/bin:/bin" if whole_path is None else whole_path, "HOME": str(tmp_path)},
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )


def _floor_status_of(tmp_path: Path, **stub_options) -> tuple[int, str]:
    """`_shfmt_floor_status`'s return status and stdout, with a stub shfmt first on PATH."""
    stub_dir = tmp_path / "stub"
    stub_dir.mkdir()
    write_stub_shfmt(stub_dir / "shfmt", **stub_options)
    result = _run_floor_script(
        tmp_path, 'out=$(_shfmt_floor_status); status=$?; printf "%s\\n%s" "$status" "$out"', path_dir=stub_dir
    )
    assert result.returncode == 0, _output_of(result)
    status_text, _, printed = result.stdout.partition("\n")
    return int(status_text), printed


# These spellings and results follow a 3.14.0 floor, so a floor change updates them with the pin.
class TestShfmtFloorStatus:
    @pytest.mark.parametrize(
        ("version_line", "expected_status", "expected_version"),
        [
            pytest.param("3.14.0", 0, "3.14.0", id="exactly-the-floor"),
            pytest.param("v3.14.1", 0, "3.14.1", id="leading-v-patch-above"),
            # Go derives a pseudo-version from the previous tag by incrementing its patch.
            pytest.param("v3.14.1-0.20260102030405-0123456789ab", 0, "3.14.1", id="pseudo-version-after-the-floor"),
            pytest.param("v3.13.10-0.20260102030405-0123456789ab", 1, "3.13.10", id="pseudo-version-after-a-lower-tag"),
            pytest.param("3.14.0-rc.1", 0, "3.14.0", id="prerelease-of-the-floor-reads-as-meeting-it"),
            pytest.param("3.100.0", 0, "3.100.0", id="three-digit-minor-above-numerically-but-below-lexically"),
            pytest.param("4.0.0", 0, "4.0.0", id="higher-major"),
            pytest.param("3.13.9", 1, "3.13.9", id="one-minor-below"),
            pytest.param("3.9.99", 1, "3.9.99", id="single-digit-minor-below-numerically-but-above-lexically"),
            pytest.param("2.99.99", 1, "2.99.99", id="lower-major"),
            pytest.param("3.014.0", 0, "3.014.0", id="leading-zero-is-not-octal"),
            pytest.param("3.14.0.5", 0, "3.14.0", id="fourth-field-ignored"),
        ],
    )
    def test_a_readable_version_returns_its_comparison_and_prints_the_validated_fields(
        self, tmp_path: Path, version_line: str, expected_status: int, expected_version: str
    ) -> None:
        assert _floor_status_of(tmp_path, version_line=version_line) == (expected_status, expected_version)

    @pytest.mark.parametrize(
        "version_line",
        [
            pytest.param("", id="empty-line"),
            pytest.param("(devel)", id="no-digits"),
            pytest.param("3.14", id="two-fields"),
            pytest.param("1234567890.1.2", id="ten-digit-major"),
            pytest.param("3.14.1234567890", id="ten-digit-patch"),
        ],
    )
    def test_an_unreadable_version_returns_2_and_prints_nothing(self, tmp_path: Path, version_line: str) -> None:
        assert _floor_status_of(tmp_path, version_line=version_line) == (2, "")

    def test_a_version_printed_with_a_failing_exit_status_returns_2_and_prints_nothing(self, tmp_path: Path) -> None:
        assert _floor_status_of(tmp_path, version_line="3.14.0", exit_status=1) == (2, "")

    def test_a_missing_shfmt_returns_2_and_prints_nothing(self, tmp_path: Path) -> None:
        result = _run_floor_script(
            tmp_path,
            'out=$(_shfmt_floor_status); status=$?; printf "%s\\n%s" "$status" "$out"',
            path_dir=tmp_path,
            whole_path=path_without_shfmt(tmp_path / "farm"),
        )

        assert (result.returncode, result.stdout) == (0, "2\n"), _output_of(result)

    def test_the_runner_prefix_runs_shfmt(self, tmp_path: Path) -> None:
        stub_dir = tmp_path / "stub"
        stub_dir.mkdir()
        stub = write_stub_shfmt(stub_dir / "shfmt", version_line="3.14.0")
        runner_log = tmp_path / "runner.log"

        result = _run_floor_script(
            tmp_path,
            'runner() { printf "ran\\n" >> "$1"; shift; "$@"; }\n'
            'out=$(_shfmt_floor_status runner "$1"); printf "%s %s" "$?" "$out"',
            path_dir=stub_dir,
            args=(str(runner_log),),
        )

        assert (result.returncode, result.stdout) == (0, "0 3.14.0"), _output_of(result)
        assert runner_log.read_text() == "ran\n"
        assert [call.argv for call in stub.calls()] == [["--version"]]

    @pytest.mark.usefixtures("real_shfmt")
    def test_the_installed_shfmts_version_line_is_read_as_its_version(self, tmp_path: Path) -> None:
        """The stub spellings above are guesses at what a build prints, so this reads the real one.

        Under GITHUB_ACTIONS the build is the pin, so a spelling the function cannot read fails here and not only in install.sh.
        """
        real_shfmt_path = shutil.which("shfmt")
        assert real_shfmt_path
        version_line = subprocess.run(
            [real_shfmt_path, "--version"], capture_output=True, text=True, check=True, timeout=_BASH_RUN_TIMEOUT_SECONDS
        ).stdout.strip()
        if not version_line:
            if os.environ.get("GITHUB_ACTIONS"):
                pytest.fail("the CI shfmt printed a blank `--version` line, so no floor check can read its version")
            pytest.skip("this shfmt prints a blank `--version` line, which is the unreadable case the stubs cover")

        result = _run_floor_script(
            tmp_path,
            'out=$(_shfmt_floor_status); status=$?; printf "%s\\n%s" "$status" "$out"',
            path_dir=Path(real_shfmt_path).parent,
        )

        status_text, _, printed = result.stdout.partition("\n")
        assert (result.returncode, status_text) in {(0, "0"), (0, "1")}, f"{version_line!r}: {_output_of(result)}"
        assert printed in version_line, (printed, version_line)
        if os.environ.get("GITHUB_ACTIONS"):
            assert (status_text, printed) == ("0", _pin_step_env()["CI_SHFMT_VERSION"]), (version_line, printed)


class TestShfmtVersionMeetsFloor:
    @pytest.mark.parametrize(
        ("fields", "expected_status"),
        [
            pytest.param(("3", "14", "0"), 0, id="exactly-the-floor"),
            pytest.param(("3", "14", "1"), 0, id="patch-above"),
            pytest.param(("3", "15", "0"), 0, id="minor-above-with-a-lower-patch"),
            pytest.param(("4", "0", "0"), 0, id="major-above-with-lower-minor-and-patch"),
            pytest.param(("3", "100", "0"), 0, id="three-digit-minor"),
            pytest.param(("3", "14", "09"), 0, id="leading-zero-is-not-octal"),
            pytest.param(("3", "13", "99"), 1, id="minor-below-with-a-higher-patch"),
            pytest.param(("2", "99", "99"), 1, id="major-below-with-higher-minor-and-patch"),
            pytest.param(("3", "14", ""), 2, id="empty-field"),
            pytest.param(("", "14", "0"), 2, id="empty-first-field"),
            pytest.param(("x", "14", "0"), 2, id="non-digit-first-field"),
            pytest.param(("1234567890", "14", "0"), 2, id="ten-digit-first-field"),
            pytest.param(("3", "1234567890", "0"), 2, id="ten-digit-second-field"),
            pytest.param(("3", "x", "0"), 2, id="non-digit-field"),
            pytest.param(("3", "14", "-1"), 2, id="signed-field"),
            pytest.param(("3", "14", "1234567890"), 2, id="ten-digit-field"),
            pytest.param(("123456789", "0", "0"), 0, id="nine-digit-field-is-valid"),
        ],
    )
    def test_each_field_is_checked_then_compared_in_base_10(
        self, tmp_path: Path, fields: tuple[str, str, str], expected_status: int
    ) -> None:
        result = _run_floor_script(
            tmp_path,
            '_shfmt_version_meets_floor "$1" "$2" "$3"; printf "%s" "$?"',
            path_dir=tmp_path,
            args=fields,
        )

        assert (result.returncode, result.stdout) == (0, str(expected_status)), _output_of(result)


_FLOOR_CONSTANT_NAMES = ("_SHFMT_FLOOR_MAJOR", "_SHFMT_FLOOR_MINOR", "_SHFMT_FLOOR_PATCH")


class TestConstants:
    @pytest.mark.parametrize("constant_name", _FLOOR_CONSTANT_NAMES)
    def test_an_inherited_floor_value_does_not_move_the_floor(self, constant_name: str) -> None:
        """The constants are assigned unconditionally, so an exported 99 is ignored."""
        script = (
            '. "$1" >/dev/null 2>&1; '
            'printf "%s %s %s" "$_SHFMT_FLOOR_MAJOR" "$_SHFMT_FLOOR_MINOR" "$_SHFMT_FLOOR_PATCH"'
        )
        without_export = _run_in_bash(script, str(_CONFIG_SH), timeout=_BASH_RUN_TIMEOUT_SECONDS)
        with_export = _run_in_bash(f"export {constant_name}=99\n" + script, str(_CONFIG_SH), timeout=_BASH_RUN_TIMEOUT_SECONDS)

        assert all(field.isdigit() for field in without_export.stdout.split(" ")), _output_of(without_export)
        assert with_export.stdout == without_export.stdout, _output_of(with_export)

    def test_sourcing_twice_succeeds_and_leaves_every_constant_writable(self) -> None:
        result = _run_in_bash(
            '. "$1" && . "$1" && declare -p ' + " ".join(_FLOOR_CONSTANT_NAMES),
            str(_CONFIG_SH),
            timeout=_BASH_RUN_TIMEOUT_SECONDS,
        )

        assert result.returncode == 0, _output_of(result)
        declarations = result.stdout.splitlines()
        assert len(declarations) == len(_FLOOR_CONSTANT_NAMES), _output_of(result)
        for declaration in declarations:
            attributes = declaration.split(" ")[1]
            assert "r" not in attributes, f"constant is readonly, so a second source fails: {declaration!r}"


_FIXTURE_START = "# INSTALL_TEST_FIXTURE: shfmt-floor-check — start\n"
_FIXTURE_END = "# INSTALL_TEST_FIXTURE: shfmt-floor-check — end"
_AFTER_BLOCK_SENTINEL = "reached the line after the block"

# The causes of a failed shared check that a shfmt newer than the floor can raise: statuses 5, 8 and 9.
_SHFMT_PARSE_CAUSES = (
    "a syntax tree the projection module does not recognize",
    "the parse step failing",
    "the parse of a fixed valid command printing other words than expected",
)


def _floor_assignments(version: str) -> str:
    """The three lines of `_config.sh` that set the floor to X.Y.Z, in the form the fixture floor replaces."""
    major, minor, patch = version.split(".")
    return f"_SHFMT_FLOOR_MAJOR={major}\n_SHFMT_FLOOR_MINOR={minor}\n_SHFMT_FLOOR_PATCH={patch}\n"


def _run_shfmt_floor_check(
    tmp_path: Path, *, version_line: str | None, exit_status: int = 0, floor_override: str | None = None
) -> subprocess.CompletedProcess:
    """Run the block under `set -e` like install.sh, with `_config.sh` sourced and a stub `shfmt` first on PATH.

    A `version_line` of None leaves no `shfmt` on PATH, which is then a mirror of the real one without shfmt.
    A `floor_override` of X.Y.Z sources a copy of `_config.sh` whose floor is that version."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if version_line is None:
        path = path_without_shfmt(tmp_path / "farm")
    else:
        write_stub_shfmt(bin_dir / "shfmt", version_line=version_line, exit_status=exit_status)
        path = f"{bin_dir}:/usr/bin:/bin"
    config_text = _CONFIG_SH.read_text()
    if floor_override is not None:
        # Moves with the floor: the replaced text is _config.sh's three floor assignments, spelled from SHFMT_FLOOR_VERSION.
        assert _floor_assignments(SHFMT_FLOOR_VERSION) in config_text, (
            "_config.sh no longer assigns the floor in the form, or to the version, this fixture edits"
        )
        config_text = config_text.replace(_floor_assignments(SHFMT_FLOOR_VERSION), _floor_assignments(floor_override))
    config_copy = tmp_path / "_config.sh"
    config_copy.write_text(config_text)
    block = _extract_marked_block(_FIXTURE_START, _FIXTURE_END)
    script = f'set -e\n. "{config_copy}"\n{block}\necho \'{_AFTER_BLOCK_SENTINEL}\'\n'
    return subprocess.run(
        [BASH_PATH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": path, "HOME": str(tmp_path)},
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )


class TestInstallShfmtFloorCheckBlock:
    @pytest.mark.parametrize(
        "reported_version",
        [
            pytest.param("3.14.0", id="exactly-the-floor"),
            pytest.param("v3.14.1", id="leading-v-patch-above"),
            pytest.param("3.100.0", id="three-digit-minor-above-numerically-but-below-lexically"),
            pytest.param("v4.0.0", id="higher-major"),
        ],
    )
    def test_at_or_above_the_floor_prints_one_line_naming_the_shfmt_and_the_restart_and_goes_on(
        self, tmp_path: Path, reported_version: str
    ) -> None:
        result = _run_shfmt_floor_check(tmp_path, version_line=reported_version)

        assert result.returncode == 0, _output_of(result)
        assert result.stderr == "", _output_of(result)
        assert result.stdout.splitlines() == [
            f"shfmt floor check passed for shfmt {reported_version.removeprefix('v')} ({tmp_path / 'bin' / 'shfmt'});"
            " restart Claude Code so its hooks resolve the same shfmt.",
            _AFTER_BLOCK_SENTINEL,
        ], _output_of(result)

    @pytest.mark.parametrize(
        "reported_version",
        [
            pytest.param("3.13.9", id="one-minor-below"),
            pytest.param("v3.9.99", id="single-digit-minor-below-numerically-but-above-lexically"),
            pytest.param("2.99.99", id="lower-major"),
        ],
    )
    def test_below_the_floor_exits_1_naming_the_version_the_floor_the_resolved_path_the_restart_and_the_readme(
        self, tmp_path: Path, reported_version: str
    ) -> None:
        result = _run_shfmt_floor_check(tmp_path, version_line=reported_version)

        assert result.returncode == 1, _output_of(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, _output_of(result)
        assert f"reported shfmt {reported_version.removeprefix('v')}," in result.stderr, _output_of(result)
        assert shfmt_floor_version() in result.stderr, _output_of(result)
        assert f"shfmt resolved on PATH: {tmp_path / 'bin' / 'shfmt'}\n" in result.stderr, _output_of(result)
        assert "restart Claude Code so its hooks resolve the same shfmt" in result.stderr, _output_of(result)
        assert README_REQUIREMENTS.text in result.stderr, _output_of(result)

    def test_a_missing_shfmt_exits_1_saying_none_was_found_with_the_restart_and_the_readme(self, tmp_path: Path) -> None:
        result = _run_shfmt_floor_check(tmp_path, version_line=None)

        assert result.returncode == 1, _output_of(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, _output_of(result)
        assert "shfmt is not on PATH" in result.stderr, _output_of(result)
        assert "shfmt resolved on PATH: none found\n" in result.stderr, _output_of(result)
        assert "restart Claude Code so its hooks resolve the same shfmt" in result.stderr, _output_of(result)
        assert README_REQUIREMENTS.text in result.stderr, _output_of(result)
        assert "can be older than the floor" in result.stderr, _output_of(result)

    def test_a_shfmt_whose_version_flag_exits_nonzero_fails_the_install_naming_the_resolved_path(
        self, tmp_path: Path
    ) -> None:
        """A binary that cannot run is not a binary that prints no version, so it fails like the other branches."""
        result = _run_shfmt_floor_check(tmp_path, version_line=SHFMT_FLOOR_VERSION, exit_status=1)

        assert result.returncode == 1, _output_of(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, _output_of(result)
        assert "exited with an error, so the shfmt on PATH cannot run" in result.stderr, _output_of(result)
        assert f"shfmt resolved on PATH: {tmp_path / 'bin' / 'shfmt'}\n" in result.stderr, _output_of(result)
        assert "restart Claude Code so its hooks resolve the same shfmt" in result.stderr, _output_of(result)
        assert README_REQUIREMENTS.text in result.stderr, _output_of(result)
        assert "printed no version this check can read" not in result.stderr, _output_of(result)

    @pytest.mark.parametrize(
        "missing_or_below",
        [pytest.param(None, id="missing"), pytest.param(SHFMT_BELOW_FLOOR_VERSION, id="below-the-floor")],
    )
    def test_each_failure_names_all_three_routes_at_the_floor_version_and_no_other_version(
        self, tmp_path: Path, missing_or_below: str | None
    ) -> None:
        """The fixture floor differs from the real one, so a version written into install.sh, or a dropped route, fails here."""
        fixture_floor = "9.88.7"

        result = _run_shfmt_floor_check(tmp_path, version_line=missing_or_below, floor_override=fixture_floor)

        assert result.returncode == 1, _output_of(result)
        assert "brew install shfmt" in result.stderr, _output_of(result)
        assert f"gh release verify v{fixture_floor} -R mvdan/sh" in result.stderr, _output_of(result)
        assert f"go install mvdan.cc/sh/v3/cmd/shfmt@v{fixture_floor}" in result.stderr, _output_of(result)
        assert "never `@latest`" in result.stderr, _output_of(result)
        assert shfmt_floor_version() not in result.stderr, _output_of(result)

    def test_an_older_shfmt_gets_routes_that_put_the_new_binary_ahead_of_it(self, tmp_path: Path) -> None:
        """A route that leaves the new binary misnamed, not executable or behind the old one ends in the same failure."""
        result = _run_shfmt_floor_check(tmp_path, version_line=SHFMT_BELOW_FLOOR_VERSION)

        assert result.returncode == 1, _output_of(result)
        assert "save it as `shfmt`, make it executable, and put its directory ahead of the shfmt on the" in result.stderr
        assert "put that directory ahead of the shfmt on the" in result.stderr, _output_of(result)
        assert "`shfmt resolved on PATH:` line" in result.stderr, _output_of(result)
        assert "download the asset for this machine's OS and architecture" in result.stderr, _output_of(result)

    def test_a_missing_shfmt_gets_routes_that_put_the_new_binary_on_the_path_claude_code_starts_with(
        self, tmp_path: Path
    ) -> None:
        """No shfmt resolves, so there is no older one to go ahead of, and the directory must reach PATH."""
        result = _run_shfmt_floor_check(tmp_path, version_line=None)

        assert result.returncode == 1, _output_of(result)
        assert "make it executable, and put its directory on the PATH Claude Code starts with." in result.stderr
        assert "put that directory on the PATH Claude Code starts with." in result.stderr, _output_of(result)
        assert "ahead of" not in result.stderr, _output_of(result)

    def test_the_go_install_route_names_the_go_env_gobin_directory_and_otherwise_the_gopath_bin(self, tmp_path: Path) -> None:
        result = _run_shfmt_floor_check(tmp_path, version_line=SHFMT_BELOW_FLOOR_VERSION)

        assert (
            "writes to the directory `go env GOBIN` prints, or to `$(go env GOPATH)/bin` when that prints nothing"
            in result.stderr
        ), _output_of(result)

    def test_the_homebrew_route_says_it_installs_the_current_shfmt_and_names_the_floor_binary_as_the_fix(
        self, tmp_path: Path
    ) -> None:
        result = _run_shfmt_floor_check(tmp_path, version_line=SHFMT_BELOW_FLOOR_VERSION)

        assert "installs Homebrew's current shfmt" in result.stderr, _output_of(result)
        for cause in _SHFMT_PARSE_CAUSES:
            assert cause in result.stderr, (cause, _output_of(result))
        assert f"use the v{shfmt_floor_version()} release binary instead" in result.stderr, _output_of(result)

    @pytest.mark.parametrize(
        "version_line",
        [pytest.param("", id="empty-line"), pytest.param("(devel)", id="no-version-in-output")],
    )
    def test_a_version_that_cannot_be_read_prints_the_notice_with_its_next_step_and_goes_on(
        self, tmp_path: Path, version_line: str
    ) -> None:
        result = _run_shfmt_floor_check(tmp_path, version_line=version_line)

        assert result.returncode == 0, _output_of(result)
        assert f"shfmt resolved on PATH: {tmp_path / 'bin' / 'shfmt'}\n" in result.stderr, _output_of(result)
        assert "printed no version this check can read" in result.stderr, _output_of(result)
        assert "Run `shfmt --version` yourself. If it errors or shows a version below" in result.stderr, _output_of(result)
        assert "Otherwise restart Claude Code so its hooks resolve the same shfmt." in result.stderr, _output_of(result)
        assert "brew install shfmt" in result.stderr, _output_of(result)
        assert "`git commit` and the gated `gh` commands" in result.stderr, _output_of(result)
        for cause in _SHFMT_PARSE_CAUSES:
            assert cause in result.stderr, (cause, _output_of(result))
        assert "Bash commands" not in result.stderr, _output_of(result)
        assert result.stdout == f"{_AFTER_BLOCK_SENTINEL}\n", _output_of(result)


class TestShfmtFloorCheckPrecedesEveryMutation:
    def test_a_below_floor_shfmt_ends_the_whole_script_before_it_changes_home(self, tmp_path: Path) -> None:
        """Runs a tmp copy of install.sh, so a block moved below the first `mkdir` leaves files under HOME."""
        python_floor_major, python_floor_minor = python_floor_fields()

        result, home = run_install_sh_in_tmp_repo(
            tmp_path,
            python3_stub=f"#!/bin/sh\necho '{python_floor_major} {python_floor_minor}'\n",
            git_version_script="echo 'git version 2.50.0'",
            shfmt_version_line="3.13.9",
        )

        assert result.returncode == 1, _output_of(result)
        assert "reported shfmt 3.13.9," in result.stderr, _output_of(result)
        left_in_home = list(home.iterdir())
        assert left_in_home == [], (
            f"install.sh changed HOME before the shfmt floor check ended it: {left_in_home!r} {_output_of(result)}"
        )

    def test_a_missing_shfmt_ends_the_whole_script_before_it_changes_home(self, tmp_path: Path) -> None:
        python_floor_major, python_floor_minor = python_floor_fields()

        result, home = run_install_sh_in_tmp_repo(
            tmp_path,
            python3_stub=f"#!/bin/sh\necho '{python_floor_major} {python_floor_minor}'\n",
            git_version_script="echo 'git version 2.50.0'",
            with_shfmt=False,
        )

        assert result.returncode == 1, _output_of(result)
        assert "shfmt resolved on PATH: none found" in result.stderr, _output_of(result)
        assert list(home.iterdir()) == [], _output_of(result)
