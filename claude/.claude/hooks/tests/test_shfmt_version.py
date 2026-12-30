"""Tests for the shfmt version `_config.sh` requires, the CI shfmt pins, README.md's requirement and install.sh's check.

The pins are the CI steps that install the shfmt build the shell-syntax-tree tests run on.

Sections:

- the two workflows' pins: one script and one version, with a platform and digest each;
- tests.yml's pin literals: a dotted version and a SHA-256 digest;
- the pin equals the version `_config.sh` requires;
- README.md's shfmt bullet opens with that version;
- the digests install.sh downloads the release binary against;
- tests.yml's step place: it runs in both legs, after the stow step;
- no env in either workflow sets the install-dir seam;
- the scan for that seam, run over workflows built for the purpose;
- the runner's shfmt is the pin, which shows the step ran;
- the install script, executed against stub `curl` and `sudo`, a stub shfmt asset, the real `install` and `sha256sum`;
- the sudo stub's install root, which refuses a destination outside it;
- the version check in `_config.sh`, run by sourcing it, over the spellings of a shfmt version;
- install.sh's version-check block, run under a stub shfmt, and its place before the script's first change to `$HOME`.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import (
    BASH_PATH,
    CI_INSTALL_STOW_STEP_NAME,
    CI_PIN_SHFMT_STEP_ID,
    CI_SHFMT_PLATFORM_ENV,
    CI_SHFMT_SHA256_ENV,
    CI_SHFMT_VERSION_ENV,
    HOOKS_DIR,
    REPO_ROOT,
    STEP_LOGGING_STUB,
    StubShfmt,
    ci_job_step,
    ci_macos_gate_job,
    ci_macos_gate_workflow,
    ci_test_slice_job,
    ci_test_slice_step,
    ci_tests_workflow,
    pin_step_sudo_stub,
    run_step_script_with_stubs,
    step_stub_call_arguments,
    step_stub_calls_to,
    write_prewarmed_stub,
    write_stub_shfmt,
)
from helpers import completed_process_output as _output_of

from ._lib_sh_helpers import BASH_RUN_TIMEOUT_SECONDS, run_bash_after_sourcing
from ._shell_parse_expectations import (
    SHFMT_NEWER_VERSION,
    SHFMT_OLDER_VERSION,
    SHFMT_REQUIRED_VERSION,
    path_without_shfmt,
)
from ._shfmt_release_helpers import (
    assert_curl_fails_on_http_errors_follows_redirects_and_shows_its_error,
    assert_curl_is_bounded_and_https_only,
    assert_curl_retry_window_exceeds_one_attempts_cap,
    shfmt_release_url,
    write_stub_shfmt_asset,
)
from .test_bash_floor import _run_in_bash, readme_requirements_bullet
from .test_git_floor import (
    SHFMT_INSTALL_LIB_REPO_PATH,
    python_floor_fields,
    run_install_sh_in_tmp_repo,
    shfmt_required_version,
)
from .test_install_sh_claude_code_version_check import _extract_marked_block

_INSTALL_DIR_SEAM = "CI_SHFMT_INSTALL_DIR"
_INSTALL_SCRIPT = "scripts/ci-install-pinned-shfmt.sh"
_CONFIG_SH = HOOKS_DIR / "_config.sh"
# The install library's two pinned-digest variables.
_AMD64_DIGEST_VARIABLE = "_SHFMT_SHA256_LINUX_AMD64"
_ARM64_DIGEST_VARIABLE = "_SHFMT_SHA256_LINUX_ARM64"
# A required version and the linux arm64 release asset's digest for it.
_ARM64_VERSION_AND_DIGEST = ("3.14.0", "8029959a945b5c6f2bc92ce53fca5cf0384c811cc0884b25b196a093a005657a")

# Where the step installs shfmt on the runner, which is also where the step requires `command -v shfmt` to resolve.
_CI_SHFMT_INSTALL_PATH = "/usr/local/bin/shfmt"


def _pin_step() -> dict:
    return ci_test_slice_step(CI_PIN_SHFMT_STEP_ID)


def _pin_step_env() -> dict:
    return _pin_step().get("env", {})


def _macos_pin_step() -> dict:
    return ci_job_step(ci_macos_gate_job(), CI_PIN_SHFMT_STEP_ID)


def _release_digest(variable_name: str) -> str:
    """The digest install.sh's download library gives `variable_name` once sourced."""
    result = run_bash_after_sourcing(
        REPO_ROOT / SHFMT_INSTALL_LIB_REPO_PATH, f'printf "%s" "${variable_name}"', env={"PATH": "/usr/bin:/bin"}
    )
    assert result.returncode == 0 and result.stdout, _output_of(result)
    return result.stdout


class TestMacosPinStep:
    def test_both_workflows_run_the_install_script(self) -> None:
        assert _pin_step()["run"] == f"bash {_INSTALL_SCRIPT}"
        assert _macos_pin_step()["run"] == f"bash {_INSTALL_SCRIPT}"

    def test_both_workflows_pin_the_same_version(self) -> None:
        assert _macos_pin_step()["env"][CI_SHFMT_VERSION_ENV] == _pin_step_env()[CI_SHFMT_VERSION_ENV]

    def test_each_workflow_names_its_own_release_platform(self) -> None:
        assert _pin_step_env()[CI_SHFMT_PLATFORM_ENV] == "linux_amd64"
        assert _macos_pin_step()["env"][CI_SHFMT_PLATFORM_ENV] == "darwin_arm64"

    def test_the_digest_is_a_quoted_lowercase_sha256_hex_literal_of_its_own(self) -> None:
        pinned_digest = _macos_pin_step()["env"].get(CI_SHFMT_SHA256_ENV)
        assert isinstance(pinned_digest, str), f"{CI_SHFMT_SHA256_ENV} must be a quoted string, got {pinned_digest!r}"
        assert re.fullmatch(r"[0-9a-f]{64}", pinned_digest), pinned_digest
        assert pinned_digest != _pin_step_env()[CI_SHFMT_SHA256_ENV]


class TestPinLiterals:
    def test_the_version_is_a_quoted_dotted_three_field_version(self) -> None:
        pinned_version = _pin_step_env().get(CI_SHFMT_VERSION_ENV)
        assert isinstance(pinned_version, str), f"{CI_SHFMT_VERSION_ENV} must be a quoted string, got {pinned_version!r}"
        assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", pinned_version), pinned_version

    def test_the_digest_is_a_quoted_lowercase_sha256_hex_literal(self) -> None:
        pinned_digest = _pin_step_env().get(CI_SHFMT_SHA256_ENV)
        assert isinstance(pinned_digest, str), f"{CI_SHFMT_SHA256_ENV} must be a quoted string, got {pinned_digest!r}"
        assert re.fullmatch(r"[0-9a-f]{64}", pinned_digest), pinned_digest


class TestPinEqualsTheRequiredVersion:
    def test_the_pinned_version_is_the_one_config_sh_requires(self) -> None:
        """The pin is the required build, so a version bump cannot leave CI testing another shfmt."""
        pinned_version = _pin_step_env()[CI_SHFMT_VERSION_ENV]
        assert pinned_version == shfmt_required_version(), (
            f"tests.yml's {CI_PIN_SHFMT_STEP_ID} step pins shfmt {pinned_version}"
            f" but _config.sh requires {shfmt_required_version()}."
            " A version bump moves the pin, its digest and the required version together."
        )

    def test_the_pinned_digest_is_the_one_install_sh_checks_its_linux_amd64_download_against(self) -> None:
        pinned_digest = _pin_step_env()[CI_SHFMT_SHA256_ENV]
        install_digest = _release_digest(_AMD64_DIGEST_VARIABLE)
        assert pinned_digest == install_digest, (
            f"tests.yml's {CI_PIN_SHFMT_STEP_ID} step pins {pinned_digest}"
            f" but {SHFMT_INSTALL_LIB_REPO_PATH} holds {install_digest}. A version bump moves both."
        )

    def test_the_arm64_digest_is_the_one_recorded_for_the_required_version(self) -> None:
        """No CI job downloads the arm64 asset, so a version bump fails here until the new digest is recorded."""
        assert (shfmt_required_version(), _release_digest(_ARM64_DIGEST_VARIABLE)) == _ARM64_VERSION_AND_DIGEST

    def test_the_version_config_sh_requires_is_the_one_the_tests_spell(self) -> None:
        assert shfmt_required_version() == SHFMT_REQUIRED_VERSION, (
            f"_config.sh requires {shfmt_required_version()} but SHFMT_REQUIRED_VERSION in _shell_parse_expectations.py"
            f" is {SHFMT_REQUIRED_VERSION}. A version bump moves both, with the pin and its digest."
        )


class TestReadmeBulletOpensWithTheRequiredVersion:
    def test_the_shfmt_bullet_in_requirements_states_the_version_config_sh_holds(self) -> None:
        """A version elsewhere in the bullet cannot satisfy this, because the match anchors on the bullet's opening."""
        bullet = readme_requirements_bullet("- **`shfmt` version:**")
        stated_version = re.match(r"- \*\*`shfmt` version:\*\* shfmt ([0-9]+\.[0-9]+\.[0-9]+) exactly", bullet)
        assert stated_version, f"README Requirements shfmt bullet does not open with 'shfmt X.Y.Z exactly': {bullet!r}"
        assert stated_version.group(1) == shfmt_required_version(), (
            f"README Requirements states shfmt {stated_version.group(1)}"
            f" but _config.sh requires {shfmt_required_version()}."
            " A version bump moves the bullet with the pin and its digest."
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
        pin_position = _position_of_step(steps, "id", CI_PIN_SHFMT_STEP_ID)
        stow_position = _position_of_step(steps, "name", CI_INSTALL_STOW_STEP_NAME)
        assert stow_position < pin_position

    def test_the_step_precedes_every_pytest_step(self) -> None:
        steps = ci_test_slice_job()["steps"]
        pin_position = _position_of_step(steps, "id", CI_PIN_SHFMT_STEP_ID)
        pytest_positions = [i for i, step in enumerate(steps) if str(step.get("run", "")).startswith("pytest")]
        assert pytest_positions, "vacuous check: no step whose run starts with pytest was found"
        assert all(pin_position < position for position in pytest_positions), (pin_position, pytest_positions)

    @pytest.mark.parametrize("load_workflow", [ci_tests_workflow, ci_macos_gate_workflow])
    def test_no_workflow_job_or_step_env_sets_the_install_dir_seam(self, load_workflow: Callable[[], dict]) -> None:
        workflow = load_workflow()
        assert any(
            CI_SHFMT_VERSION_ENV in block for block in _env_blocks_of(workflow)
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
    pinned_version = _pin_step_env()[CI_SHFMT_VERSION_ENV]
    assert shutil.which("shfmt") == _CI_SHFMT_INSTALL_PATH, (
        f"CI resolves shfmt to {shutil.which('shfmt')!r}, "
        f"not the {_CI_SHFMT_INSTALL_PATH} the {CI_PIN_SHFMT_STEP_ID} step installs"
    )
    running_shfmt = subprocess.run(
        ["shfmt", "--version"], capture_output=True, text=True, check=True, timeout=BASH_RUN_TIMEOUT_SECONDS
    ).stdout.strip()
    assert running_shfmt.removeprefix("v") == pinned_version, (
        f"CI's `shfmt --version` printed {running_shfmt!r} but tests.yml's {CI_PIN_SHFMT_STEP_ID} step pins {pinned_version}."
        f" Either the step did not run before the tests, or the pin and the build it installs differ."
    )


# Differs from the workflow pin so a version hard-coded in the install script fails the tests.
_FIXTURE_VERSION = "9.99.0"
_FIXTURE_PLATFORM = "fixtureos_fixturearch"
_OTHER_DIGEST = hashlib.sha256(b"other bytes").hexdigest()

# The `curl` stub writes STUB_CURL_BODY to the path after `--output`.
# It exits 22 after an error line of its own when STUB_CURL_FAILS is set.
_CURL_STUB = (
    STEP_LOGGING_STUB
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
    STEP_LOGGING_STUB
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
    """The real `sha256sum` a download's digest check runs. Skips locally without one, and fails under GITHUB_ACTIONS."""
    sha256sum_path = shutil.which("sha256sum")
    if sha256sum_path:
        return sha256sum_path
    if os.environ.get("GITHUB_ACTIONS"):
        pytest.fail("sha256sum missing in CI -- the SHA-256 check needs it")
    pytest.skip("sha256sum not installed; the SHA-256 check needs it")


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
    """Run the install script under bash against stub commands, a stub shfmt asset and the real `install`.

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
    asset = write_stub_shfmt_asset(tmp_path, version=_FIXTURE_VERSION)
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
        "STUB_CURL_BODY": asset.text,
        "STUB_REAL_INSTALL": real_install,
        CI_SHFMT_VERSION_ENV: _FIXTURE_VERSION,
        CI_SHFMT_PLATFORM_ENV: _FIXTURE_PLATFORM,
        CI_SHFMT_SHA256_ENV: asset.digest,
    }
    if not default_install_dir:
        env[_INSTALL_DIR_SEAM] = str(install_dir)
    env.update(env_overrides or {})
    result, call_log = run_step_script_with_stubs(
        tmp_path,
        (REPO_ROOT / _INSTALL_SCRIPT).read_text(),
        stub_dir=stub_dir,
        stub_texts={
            "curl": _CURL_STUB,
            "sudo": pin_step_sudo_stub("install", install_root=tmp_path),
            "install": _INSTALL_STUB,
        },
        env=env,
        timeout_seconds=BASH_RUN_TIMEOUT_SECONDS,
    )
    return _PinStepRun(result, call_log, asset.shfmt, other_shfmt, asset.digest, install_dir)


class TestInstallScript:
    """The fetch, the digest checks and the install decide what CI runs on, so the install script executes here against stubs."""

    def test_a_matching_digest_installs_the_downloaded_bytes_after_the_check_and_prints_the_version(
        self, tmp_path: Path
    ) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        assert [line.split(" ", 1)[0] for line in run.call_log] == ["curl", "sudo", "installed-digest"], run.call_log
        install_calls = step_stub_calls_to(run.call_log, "install")
        assert len(install_calls) == 1, run.call_log
        install_arguments = step_stub_call_arguments(install_calls[0])
        assert install_arguments[:2] == ["-m", "0755"], install_calls
        assert install_arguments[3] == str(run.install_dir / "shfmt")
        assert step_stub_call_arguments(run.call_log[2]) == [run.asset_digest]
        assert [call.argv for call in run.asset_shfmt.calls()] == [["--version"]]
        assert f"shfmt resolved on PATH: {run.install_dir / 'shfmt'}" in run.result.stdout, _output_of(run.result)

    def test_the_fetch_carries_the_bounding_and_https_only_flags(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        assert_curl_is_bounded_and_https_only(step_stub_call_arguments(step_stub_calls_to(run.call_log, "curl")[0]))

    def test_the_retry_window_exceeds_one_attempts_cap_so_a_timed_out_attempt_can_retry(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        assert_curl_retry_window_exceeds_one_attempts_cap(
            step_stub_call_arguments(step_stub_calls_to(run.call_log, "curl")[0])
        )

    def test_the_fetch_fails_on_http_errors_follows_redirects_and_shows_its_error(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        assert_curl_fails_on_http_errors_follows_redirects_and_shows_its_error(
            step_stub_call_arguments(step_stub_calls_to(run.call_log, "curl")[0])
        )

    def test_another_shfmt_earlier_on_path_exits_1_naming_the_resolved_path_after_the_install(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, another_shfmt_first_on_path=True)

        assert run.result.returncode == 1, _output_of(run.result)
        assert _RESOLVED_PATH_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert str(tmp_path / "other-shfmt" / "shfmt") in run.result.stderr, _output_of(run.result)
        assert len(step_stub_calls_to(run.call_log, "install")) == 1, run.call_log
        assert run.asset_shfmt.calls() == []
        assert run.other_shfmt is not None
        assert run.other_shfmt.calls() == []

    def test_an_install_dir_off_path_exits_1_reporting_that_no_shfmt_was_found(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, install_dir_on_path=False)

        assert run.result.returncode == 1, _output_of(run.result)
        assert _RESOLVED_PATH_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert "shfmt resolves to 'none found'" in run.result.stderr, _output_of(run.result)
        assert len(step_stub_calls_to(run.call_log, "install")) == 1, run.call_log
        assert run.asset_shfmt.calls() == []

    def test_the_default_install_dir_is_usr_local_bin(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, default_install_dir=True)

        install_calls = step_stub_calls_to(run.call_log, "install")
        assert len(install_calls) == 1, (run.call_log, _output_of(run.result))
        assert step_stub_call_arguments(install_calls[0])[3] == _CI_SHFMT_INSTALL_PATH

    def test_the_fetch_url_holds_the_version_from_the_env_and_not_the_workflow_pin(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path)

        assert run.result.returncode == 0, _output_of(run.result)
        fetched_urls = [
            argument for argument in step_stub_call_arguments(step_stub_calls_to(run.call_log, "curl")[0]) if "://" in argument
        ]
        assert fetched_urls == [shfmt_release_url(_FIXTURE_VERSION, _FIXTURE_PLATFORM)]
        assert _pin_step_env()[CI_SHFMT_VERSION_ENV] not in fetched_urls[0]

    def test_a_digest_mismatch_exits_non_zero_names_the_check_and_makes_no_install_call(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, env_overrides={CI_SHFMT_SHA256_ENV: _OTHER_DIGEST})

        assert run.result.returncode != 0, _output_of(run.result)
        assert _DIGEST_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert step_stub_calls_to(run.call_log, "curl"), run.call_log
        assert step_stub_calls_to(run.call_log, "install") == [], run.call_log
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
        assert len(step_stub_calls_to(run.call_log, "install")) == 1, run.call_log
        assert alternate_shfmt.calls() == []

    def test_a_failed_fetch_exits_1_names_the_fetch_and_makes_no_install_call(self, tmp_path: Path) -> None:
        run = _run_pin_step(tmp_path, env_overrides={"STUB_CURL_FAILS": "1"})

        assert run.result.returncode == 1, _output_of(run.result)
        assert _FETCH_FAILURE_SENTENCE in run.result.stderr, _output_of(run.result)
        assert "re-run the job first" in run.result.stderr, _output_of(run.result)
        assert _DIGEST_FAILURE_SENTENCE not in run.result.stderr, _output_of(run.result)
        assert "curl: (22) stub fetch failed" in run.result.stderr, _output_of(run.result)
        assert step_stub_calls_to(run.call_log, "install") == [], run.call_log
        assert run.asset_shfmt.calls() == []

    @pytest.mark.parametrize("missing_key", [CI_SHFMT_VERSION_ENV, CI_SHFMT_PLATFORM_ENV, CI_SHFMT_SHA256_ENV])
    def test_a_missing_key_exits_non_zero_naming_the_key_before_any_call(self, tmp_path: Path, missing_key: str) -> None:
        run = _run_pin_step(tmp_path, env_overrides={missing_key: ""})

        assert run.result.returncode != 0, _output_of(run.result)
        assert missing_key in run.result.stderr, _output_of(run.result)
        assert run.call_log == [], run.call_log


class TestSudoStubInstallRoot:
    """The install-script tests run the real `install`, so the `sudo` stub keeps a script that ignores the seam inside tmp_path.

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
        return run_step_script_with_stubs(
            tmp_path,
            f"sudo install -m 0755 {shlex.quote(str(source_file))} {shlex.quote(destination)}\n",
            stub_dir=stub_dir,
            stub_texts={
                "sudo": pin_step_sudo_stub("install", install_root=tmp_path / "allowed"),
                "install": f'#!/bin/bash\nexec {shlex.quote(real_install)} "$@"\n',
            },
            env={"PATH": str(stub_dir)},
            timeout_seconds=BASH_RUN_TIMEOUT_SECONDS,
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
        assert len(step_stub_calls_to(call_log, "install")) == 1, call_log


def _run_config_script(
    tmp_path: Path, script: str, *, path_dir: Path, args: tuple[str, ...] = (), whole_path: str | None = None
) -> subprocess.CompletedProcess:
    """Run `script` in bash with `_config.sh` sourced, and `path_dir` then the system directories as PATH.

    A `whole_path` is the PATH instead, for a run that must resolve no shfmt.
    """
    return run_bash_after_sourcing(
        _CONFIG_SH,
        script,
        *args,
        env={"PATH": f"{path_dir}:/usr/bin:/bin" if whole_path is None else whole_path, "HOME": str(tmp_path)},
    )


def _version_status_of(tmp_path: Path, **stub_options) -> tuple[int, str]:
    """`_shfmt_version_status`'s return status and stdout, with a stub shfmt first on PATH."""
    stub_dir = tmp_path / "stub"
    stub_dir.mkdir()
    write_stub_shfmt(stub_dir / "shfmt", **stub_options)
    result = _run_config_script(
        tmp_path, 'out=$(_shfmt_version_status); status=$?; printf "%s\\n%s" "$status" "$out"', path_dir=stub_dir
    )
    assert result.returncode == 0, _output_of(result)
    status_text, _, printed = result.stdout.partition("\n")
    return int(status_text), printed


# Every hard-coded version row in this file follows a required 3.14.0, so a version bump updates each one with the pin.
class TestShfmtVersionStatus:
    @pytest.mark.parametrize(
        ("version_line", "expected_status", "expected_version"),
        [
            pytest.param("3.14.0", 0, "3.14.0", id="exactly-the-required-version"),
            pytest.param("v3.14.0", 0, "3.14.0", id="leading-v"),
            pytest.param("v3.14.1", 1, "3.14.1", id="patch-above"),
            # Go derives a pseudo-version from the previous tag by incrementing its patch.
            pytest.param("v3.14.1-0.20260102030405-0123456789ab", 1, "3.14.1", id="pseudo-version-after-the-required"),
            pytest.param("3.14.0-rc.1", 0, "3.14.0", id="prerelease-of-the-required-version-reads-as-it"),
            pytest.param("3.15.0", 1, "3.15.0", id="minor-above"),
            pytest.param("4.14.0", 1, "4.14.0", id="higher-major"),
            pytest.param("3.13.9", 1, "3.13.9", id="one-minor-below"),
            pytest.param("2.14.0", 1, "2.14.0", id="lower-major"),
            pytest.param("13.14.0", 1, "13.14.0", id="required-version-as-a-substring"),
            pytest.param("3.14.0.5", 0, "3.14.0", id="fourth-field-ignored"),
        ],
    )
    def test_a_readable_version_returns_its_verdict_and_prints_the_validated_fields(
        self, tmp_path: Path, version_line: str, expected_status: int, expected_version: str
    ) -> None:
        assert _version_status_of(tmp_path, version_line=version_line) == (expected_status, expected_version)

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
        assert _version_status_of(tmp_path, version_line=version_line) == (2, "")

    def test_a_version_printed_with_a_failing_exit_status_returns_2_and_prints_nothing(self, tmp_path: Path) -> None:
        assert _version_status_of(tmp_path, version_line="3.14.0", exit_status=1) == (2, "")

    def test_a_missing_shfmt_returns_2_and_prints_nothing(self, tmp_path: Path) -> None:
        result = _run_config_script(
            tmp_path,
            'out=$(_shfmt_version_status); status=$?; printf "%s\\n%s" "$status" "$out"',
            path_dir=tmp_path,
            whole_path=path_without_shfmt(tmp_path / "farm"),
        )

        assert (result.returncode, result.stdout) == (0, "2\n"), _output_of(result)

    def test_the_runner_prefix_runs_shfmt(self, tmp_path: Path) -> None:
        stub_dir = tmp_path / "stub"
        stub_dir.mkdir()
        stub = write_stub_shfmt(stub_dir / "shfmt", version_line="3.14.0")
        runner_log = tmp_path / "runner.log"

        result = _run_config_script(
            tmp_path,
            'runner() { printf "ran\\n" >> "$1"; shift; "$@"; }\n'
            'out=$(_shfmt_version_status runner "$1"); printf "%s %s" "$?" "$out"',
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
            [real_shfmt_path, "--version"], capture_output=True, text=True, check=True, timeout=BASH_RUN_TIMEOUT_SECONDS
        ).stdout.strip()
        if not version_line:
            if os.environ.get("GITHUB_ACTIONS"):
                pytest.fail("the CI shfmt printed a blank `--version` line, so no version check can read its version")
            pytest.skip("this shfmt prints a blank `--version` line, which is the unreadable case the stubs cover")

        result = _run_config_script(
            tmp_path,
            'out=$(_shfmt_version_status); status=$?; printf "%s\\n%s" "$status" "$out"',
            path_dir=Path(real_shfmt_path).parent,
        )

        status_text, _, printed = result.stdout.partition("\n")
        assert (result.returncode, status_text) in {(0, "0"), (0, "1")}, f"{version_line!r}: {_output_of(result)}"
        assert printed in version_line, (printed, version_line)
        if os.environ.get("GITHUB_ACTIONS"):
            assert (status_text, printed) == ("0", _pin_step_env()[CI_SHFMT_VERSION_ENV]), (version_line, printed)


_VERSION_CONSTANT_NAME = "_SHFMT_REQUIRED_VERSION"


class TestConstants:
    def test_an_inherited_value_does_not_move_the_required_version(self) -> None:
        """The constant is assigned unconditionally, so an exported 99 is ignored."""
        script = f'. "$1" >/dev/null 2>&1; printf "%s" "${_VERSION_CONSTANT_NAME}"'
        without_export = _run_in_bash(script, str(_CONFIG_SH), timeout=BASH_RUN_TIMEOUT_SECONDS)
        with_export = _run_in_bash(
            f"export {_VERSION_CONSTANT_NAME}=99\n" + script, str(_CONFIG_SH), timeout=BASH_RUN_TIMEOUT_SECONDS
        )

        assert without_export.stdout == SHFMT_REQUIRED_VERSION, _output_of(without_export)
        assert with_export.stdout == without_export.stdout, _output_of(with_export)

    def test_sourcing_twice_succeeds_and_leaves_the_constant_writable(self) -> None:
        result = _run_in_bash(
            f'. "$1" && . "$1" && declare -p {_VERSION_CONSTANT_NAME}',
            str(_CONFIG_SH),
            timeout=BASH_RUN_TIMEOUT_SECONDS,
        )

        assert result.returncode == 0, _output_of(result)
        declarations = result.stdout.splitlines()
        assert len(declarations) == 1, _output_of(result)
        attributes = declarations[0].split(" ")[1]
        assert "r" not in attributes, f"constant is readonly, so a second source fails: {declarations[0]!r}"


_FIXTURE_START = "# INSTALL_TEST_FIXTURE: shfmt-version-check — start\n"
_FIXTURE_END = "# INSTALL_TEST_FIXTURE: shfmt-version-check — end"
_AFTER_BLOCK_SENTINEL = "reached the line after the block"


def _version_assignment(version: str) -> str:
    """The line of `_config.sh` that sets the required version, in the form the fixture version replaces."""
    return f"{_VERSION_CONSTANT_NAME}={version}\n"


def _run_shfmt_version_check(
    tmp_path: Path,
    *,
    version_line: str | None,
    exit_status: int = 0,
    required_override: str | None = None,
    system: str = "Darwin",
    machine: str = "arm64",
    release_digests: dict[str, str] | None = None,
    curl_log: str | Path = os.devnull,
    curl_body: str | None = None,
    leading_path_dirs: tuple[Path, ...] = (),
    trailing_path_dirs: tuple[Path, ...] = (),
) -> subprocess.CompletedProcess:
    """Run the block under `set -e` like install.sh, with `_config.sh` sourced and a stub `shfmt` first on PATH.

    A `version_line` of None leaves no `shfmt` on PATH, which is then a mirror of the real one without shfmt.
    A `required_override` of X.Y.Z sources a copy of `_config.sh` that requires that version.
    `system` and `machine` are what the stub `uname` reports, and the default is a platform the block never downloads for.
    The stub `curl` logs to `curl_log` and serves `curl_body`, or fails when that is None.
    `release_digests` replaces the install library's pinned digests, keyed by variable name.
    `leading_path_dirs` go ahead of the stubs' directory on PATH, and `trailing_path_dirs` after everything else."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_prewarmed_stub(bin_dir / "uname", f'#!/bin/sh\ncase "$1" in -s) echo {system} ;; -m) echo {machine} ;; esac\n')
    write_prewarmed_stub(bin_dir / "curl", _CURL_STUB)
    if version_line is None:
        path = f"{bin_dir}:{path_without_shfmt(tmp_path / 'farm')}"
    else:
        write_stub_shfmt(bin_dir / "shfmt", version_line=version_line, exit_status=exit_status)
        path = f"{bin_dir}:/usr/bin:/bin"
    path = os.pathsep.join([*map(str, leading_path_dirs), path, *map(str, trailing_path_dirs)])
    repo_dir = tmp_path / "repo"
    library_copy = repo_dir / SHFMT_INSTALL_LIB_REPO_PATH
    library_copy.parent.mkdir(parents=True)
    overrides = "".join(f"{name}={digest}\n" for name, digest in (release_digests or {}).items())
    library_copy.write_text((REPO_ROOT / SHFMT_INSTALL_LIB_REPO_PATH).read_text() + overrides)
    config_text = _CONFIG_SH.read_text()
    if required_override is not None:
        assert _version_assignment(SHFMT_REQUIRED_VERSION) in config_text, (
            "_config.sh no longer assigns the required version in the form, or to the version, this fixture edits"
        )
        config_text = config_text.replace(
            _version_assignment(SHFMT_REQUIRED_VERSION), _version_assignment(required_override)
        )
    config_copy = tmp_path / "_config.sh"
    config_copy.write_text(config_text)
    block = _extract_marked_block(_FIXTURE_START, _FIXTURE_END)
    script = f'set -e\nREPO_DIR="{repo_dir}"\n. "{config_copy}"\n{block}\necho \'{_AFTER_BLOCK_SENTINEL}\'\n'
    return subprocess.run(
        [BASH_PATH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": path, "HOME": str(tmp_path), "STUB_LOG": str(curl_log)}
        | ({"STUB_CURL_FAILS": "1"} if curl_body is None else {"STUB_CURL_BODY": curl_body}),
        timeout=BASH_RUN_TIMEOUT_SECONDS,
    )


class TestInstallShfmtVersionCheckBlock:
    def test_the_required_version_goes_on_with_an_empty_stderr(self, tmp_path: Path) -> None:
        result = _run_shfmt_version_check(tmp_path, version_line=SHFMT_REQUIRED_VERSION)

        assert result.returncode == 0, _output_of(result)
        assert result.stderr == "", _output_of(result)
        assert result.stdout.splitlines()[-1] == _AFTER_BLOCK_SENTINEL, _output_of(result)

    @pytest.mark.parametrize(
        "reported_version",
        [
            pytest.param("3.14.1", id="patch-above"),
        ],
    )
    def test_another_version_exits_1_naming_it_and_the_resolved_path(
        self, tmp_path: Path, reported_version: str
    ) -> None:
        result = _run_shfmt_version_check(tmp_path, version_line=reported_version)

        assert result.returncode == 1, _output_of(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, _output_of(result)
        assert (
            f"reported shfmt {reported_version}, which is not the shfmt {SHFMT_REQUIRED_VERSION} this repo requires."
            in result.stderr
        ), _output_of(result)
        assert f"shfmt resolved on PATH: {tmp_path / 'bin' / 'shfmt'}\n" in result.stderr, _output_of(result)

    def test_a_missing_shfmt_exits_1_saying_none_was_found(self, tmp_path: Path) -> None:
        result = _run_shfmt_version_check(tmp_path, version_line=None)

        assert result.returncode == 1, _output_of(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, _output_of(result)
        assert "shfmt resolved on PATH: none found\n" in result.stderr, _output_of(result)

    def test_a_shfmt_whose_version_flag_exits_nonzero_fails_the_install_naming_the_resolved_path(
        self, tmp_path: Path
    ) -> None:
        """A binary that cannot run is not a binary that prints no version, so it fails like the other branches."""
        result = _run_shfmt_version_check(tmp_path, version_line=SHFMT_REQUIRED_VERSION, exit_status=1)

        assert result.returncode == 1, _output_of(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, _output_of(result)
        assert f"shfmt resolved on PATH: {tmp_path / 'bin' / 'shfmt'}\n" in result.stderr, _output_of(result)

    @pytest.mark.parametrize(
        "missing_or_other",
        [
            pytest.param(None, id="missing"),
            pytest.param(SHFMT_OLDER_VERSION, id="older"),
        ],
    )
    def test_each_failure_names_both_routes_at_the_required_version_and_no_other_version(
        self, tmp_path: Path, missing_or_other: str | None
    ) -> None:
        """The fixture version differs from the real one, so a version written into install.sh, or a dropped route, fails here."""
        fixture_version = "9.88.7"

        result = _run_shfmt_version_check(tmp_path, version_line=missing_or_other, required_override=fixture_version)

        assert result.returncode == 1, _output_of(result)
        assert "brew" not in result.stderr, _output_of(result)
        assert f"gh release verify v{fixture_version} -R mvdan/sh" in result.stderr, _output_of(result)
        assert f"go install mvdan.cc/sh/v3/cmd/shfmt@v{fixture_version}" in result.stderr, _output_of(result)
        assert "never `@latest`" in result.stderr, _output_of(result)
        assert shfmt_required_version() not in result.stderr, _output_of(result)

    @pytest.mark.parametrize(
        ("version_line", "another_shfmt_resolves"),
        [pytest.param(SHFMT_NEWER_VERSION, True, id="another-shfmt"), pytest.param(None, False, id="none-found")],
    )
    def test_the_placement_goes_ahead_of_the_resolved_shfmt_only_when_one_resolves(
        self, tmp_path: Path, version_line: str | None, another_shfmt_resolves: bool
    ) -> None:
        """A wrong binary found first ends in the same failure, and with none resolved there is nothing to go ahead of."""
        result = _run_shfmt_version_check(tmp_path, version_line=version_line)

        assert result.returncode == 1, _output_of(result)
        assert ("ahead of" in result.stderr) is another_shfmt_resolves, _output_of(result)

    def test_a_version_that_cannot_be_read_prints_a_notice_on_stderr_and_goes_on(self, tmp_path: Path) -> None:
        result = _run_shfmt_version_check(tmp_path, version_line="")

        assert result.returncode == 0, _output_of(result)
        assert f"shfmt resolved on PATH: {tmp_path / 'bin' / 'shfmt'}\n" in result.stderr, _output_of(result)
        assert result.stdout == f"{_AFTER_BLOCK_SENTINEL}\n", _output_of(result)


class TestShfmtVersionCheckPrecedesEveryMutation:
    def test_a_wrong_version_shfmt_ends_the_whole_script_before_it_changes_home(self, tmp_path: Path) -> None:
        """Runs a tmp copy of install.sh, so a block moved below the first `mkdir` leaves files under HOME."""
        python_floor_major, python_floor_minor = python_floor_fields()

        result, home = run_install_sh_in_tmp_repo(
            tmp_path,
            python3_stub=f"#!/bin/sh\necho '{python_floor_major} {python_floor_minor}'\n",
            git_version_script="echo 'git version 2.50.0'",
            shfmt_version_line=SHFMT_NEWER_VERSION,
        )

        assert result.returncode == 1, _output_of(result)
        assert "shfmt resolved on PATH:" in result.stderr, _output_of(result)
        left_in_home = list(home.iterdir())
        assert left_in_home == [], (
            f"install.sh changed HOME before the shfmt version check ended it: {left_in_home!r} {_output_of(result)}"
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
