"""Tests for install.sh's git floor check -- the hard-fail that enforces, at
install time, the git version `README.md` § "Requirements" documents.

Sections:

- the block over a version matrix, run under `set -e` with a stub `git` as the only command on PATH;
- the block's diagnostics: the git that won PATH, and what an unreadable `git --version` printed;
- the whole script, which must exit leaving an empty `$HOME` empty;
- the README bullet states the constant's value as the requirement;
- the CI pin: tests.yml's `pin-git` step names a build of the floor's git, the runner runs that build,
  and the step's `run:` body refreshes the apt index before it installs that build by name and holds it.

The block is extracted by its INSTALL_TEST_FIXTURE markers. A trailing sentinel line
shows whether the run got past the block.
"""
from __future__ import annotations

import functools
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest
from helpers import (
    BASH_PATH,
    CI_INSTALL_STOW_STEP_NAME,
    CI_PIN_GIT_STEP_ID,
    REPO_ROOT,
    STEP_LOGGING_STUB,
    ci_step_with_name,
    ci_test_slice_job,
    ci_test_slice_step,
    completed_process_output,
    pin_step_sudo_stub,
    run_step_script_with_stubs,
    step_stub_calls_to,
    write_prewarmed_stub,
    write_stub_shfmt,
)

from ._install_sh_blocks import PRESENCE_CHECK_TOOLS
from ._shell_parse_expectations import path_without_shfmt
from .conftest import _build_path_with_stub_dir_ahead_of_cap_free_mirror
from .test_bash_floor import README_REQUIREMENTS, exact_output_env, readme_requirements_bullet

# test_python_floor.py and test_check_hook_dependencies.py import this name from here.
_output_of = completed_process_output

_INSTALL_SH = REPO_ROOT / "install.sh"
_CONFIG_SH_REPO_PATH = Path("claude") / ".claude" / "hooks" / "_config.sh"
SHFMT_INSTALL_LIB_REPO_PATH = Path("claude") / ".claude" / "scripts" / "_shfmt-install-lib.sh"

_FIXTURE_START = "# INSTALL_TEST_FIXTURE: git-floor-check — start\n"
_FIXTURE_END = "# INSTALL_TEST_FIXTURE: git-floor-check — end"

_AFTER_BLOCK_SENTINEL = "reached the line after the block"

# EX_USAGE from sysexits.h: the exit status for a command invoked with the wrong arguments.
_STUB_USAGE_EXIT_STATUS = 64

# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 10

# The whole-script run writes its own `git` and `python3` stubs.
_TOOLS_THAT_JUST_EXIT_ZERO = tuple(tool for tool in PRESENCE_CHECK_TOOLS if tool not in ("git", "python3"))


def _extract_git_floor_check_block() -> str:
    """Same marker-delimited extraction strategy as the other
    test_install_sh_*.py files."""
    install_text = _INSTALL_SH.read_text()
    start = install_text.find(_FIXTURE_START)
    assert start != -1, f"{_FIXTURE_START!r} not found in {_INSTALL_SH}"
    end = install_text.find(_FIXTURE_END, start)
    assert end != -1, f"{_FIXTURE_END!r} not found after start marker in {_INSTALL_SH}"
    return install_text[start + len(_FIXTURE_START) : end]


def _git_minimum_version() -> str:
    match = re.search(r'^GIT_MINIMUM_VERSION="([0-9]+\.[0-9]+)"$', _extract_git_floor_check_block(), re.MULTILINE)
    assert match, f"{_INSTALL_SH} does not assign GIT_MINIMUM_VERSION a dotted two-field version in the git floor block"
    return match.group(1)


# Imported by test_python_floor.py and test_check_hook_dependencies.py.
def _write_executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _write_git_stub(bin_dir: Path, *, version_script: str) -> None:
    """A `git` that runs `version_script` for the argv `--version` and exits 64 silently for any other argv."""
    write_prewarmed_stub(
        bin_dir / "git",
        "#!/bin/sh\n"
        'if [ "$#" -eq 1 ] && [ "$1" = "--version" ]; then\n'
        f"{version_script}\n"
        "else\n"
        f"exit {_STUB_USAGE_EXIT_STATUS}\n"
        "fi\n",
    )


def _run_git_floor_check(
    tmp_path: Path, *, version_script: str | None
) -> subprocess.CompletedProcess:
    """Run the block under `set -e` like install.sh, with the stub `git` as the only command on PATH.

    A `version_script` of None leaves PATH holding an empty directory, so no `git` resolves."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if version_script is not None:
        _write_git_stub(bin_dir, version_script=version_script)
    env = {"PATH": str(bin_dir), "HOME": str(tmp_path)}
    script = "set -e\n" + _extract_git_floor_check_block() + f"\necho '{_AFTER_BLOCK_SENTINEL}'\n"
    return subprocess.run(
        [BASH_PATH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )


class TestGitFloorCheckBlock:
    @pytest.mark.parametrize(
        "reported_version",
        [
            pytest.param("2.43.0", id="exactly-the-floor"),
            pytest.param("2.43.7", id="patch-above"),
            pytest.param("2.44.0", id="minor-above"),
            pytest.param("2.100.0", id="three-digit-minor-above-numerically-but-below-lexically"),
            pytest.param("3.0.0", id="higher-major"),
            pytest.param("2.50.1 (Apple Git-155)", id="vendor-suffix"),
        ],
    )
    def test_at_or_above_the_floor_is_silent_and_does_not_end_the_run(
        self, tmp_path: Path, reported_version: str
    ) -> None:
        result = _run_git_floor_check(tmp_path, version_script=f"echo 'git version {reported_version}'")

        assert result.returncode == 0, completed_process_output(result)
        assert result.stderr == "", completed_process_output(result)
        assert result.stdout == f"{_AFTER_BLOCK_SENTINEL}\n", completed_process_output(result)

    @pytest.mark.parametrize(
        "reported_version",
        [
            pytest.param("2.42.4", id="one-minor-below"),
            pytest.param("2.40.1", id="enough-for-the-code-but-below-the-floor"),
            pytest.param("2.39.5 (Apple Git-154)", id="vendor-suffix-below"),
            pytest.param("2.5.0", id="single-digit-minor-below-numerically-but-above-lexically"),
            pytest.param("1.99.0", id="lower-major"),
        ],
    )
    def test_below_the_floor_exits_1_naming_the_version_the_floor_and_the_readme(
        self, tmp_path: Path, reported_version: str
    ) -> None:
        result = _run_git_floor_check(tmp_path, version_script=f"echo 'git version {reported_version}'")

        assert result.returncode == 1, completed_process_output(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, completed_process_output(result)
        assert reported_version in result.stderr, completed_process_output(result)
        assert _git_minimum_version() in result.stderr, completed_process_output(result)
        assert README_REQUIREMENTS.text in result.stderr, completed_process_output(result)

    @pytest.mark.parametrize(
        "version_script",
        [
            pytest.param("exit 0", id="empty-output"),
            pytest.param("echo 'unreleased build'", id="no-version-in-output"),
            pytest.param("echo 'git version 2'", id="one-field-version"),
            pytest.param("exit 1", id="version-flag-fails"),
        ],
    )
    def test_an_unreadable_version_exits_1_naming_the_floor_and_the_readme(
        self, tmp_path: Path, version_script: str
    ) -> None:
        result = _run_git_floor_check(tmp_path, version_script=version_script)

        assert result.returncode == 1, completed_process_output(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, completed_process_output(result)
        assert _git_minimum_version() in result.stderr, completed_process_output(result)
        assert README_REQUIREMENTS.text in result.stderr, completed_process_output(result)


class TestGitFloorCheckDiagnostics:
    """What the failure message tells an operator whose install.sh run was refused."""

    @pytest.mark.parametrize(
        "version_script",
        [
            pytest.param("echo 'git version 2.42.0'", id="below-the-floor"),
            pytest.param("echo 'unreleased build'", id="unreadable"),
        ],
    )
    def test_both_failures_name_the_git_that_won_path(self, tmp_path: Path, version_script: str) -> None:
        result = _run_git_floor_check(tmp_path, version_script=version_script)

        assert result.returncode == 1, completed_process_output(result)
        assert f"git resolved on PATH: {tmp_path / 'bin' / 'git'}\n" in result.stderr, completed_process_output(result)

    def test_a_path_with_no_git_says_none_was_found(self, tmp_path: Path) -> None:
        result = _run_git_floor_check(tmp_path, version_script=None)

        assert result.returncode == 1, completed_process_output(result)
        assert "git resolved on PATH: none found\n" in result.stderr, completed_process_output(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, completed_process_output(result)

    def test_a_warning_line_before_a_valid_version_is_refused_and_quoted(self, tmp_path: Path) -> None:
        """A wrapper that prints a warning ahead of `git version 2.43.0` is refused, and the message shows the warning."""
        result = _run_git_floor_check(
            tmp_path, version_script="echo 'warning: shim fell back to a default'; echo 'git version 2.43.0'"
        )

        assert result.returncode == 1, completed_process_output(result)
        assert "warning: shim fell back to a default" in result.stderr, completed_process_output(result)
        assert "exited with status 0" in result.stderr, completed_process_output(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, completed_process_output(result)

    def test_a_valid_version_with_a_failing_exit_status_is_refused_and_names_the_status(self, tmp_path: Path) -> None:
        """`git version 2.43.0` followed by exit status 1 is refused, and the message names that status."""
        result = _run_git_floor_check(tmp_path, version_script="echo 'git version 2.43.0'; exit 1")

        assert result.returncode == 1, completed_process_output(result)
        assert "exited with status 1" in result.stderr, completed_process_output(result)
        assert 'printed "git version 2.43.0"' in result.stderr, completed_process_output(result)
        assert _AFTER_BLOCK_SENTINEL not in result.stdout, completed_process_output(result)

    def test_text_a_failing_git_wrote_to_stderr_reaches_stderr_unaltered(self, tmp_path: Path) -> None:
        """A version-manager shim that explains itself on stderr only is the case the passthrough exists for."""
        shim_explanation = "shim: no version of git is set for this directory"
        result = _run_git_floor_check(tmp_path, version_script=f"echo '{shim_explanation}' >&2; exit 1")

        assert result.returncode == 1, completed_process_output(result)
        assert f"{shim_explanation}\n" in result.stderr, completed_process_output(result)
        assert result.stderr.count(shim_explanation) == 1, completed_process_output(result)

    def test_silent_output_is_named_as_nothing(self, tmp_path: Path) -> None:
        result = _run_git_floor_check(tmp_path, version_script="exit 1")

        assert result.returncode == 1, completed_process_output(result)
        assert 'printed "<nothing>"' in result.stderr, completed_process_output(result)


@functools.cache
def python_floor_fields() -> tuple[str, str]:
    """The Python floor's major and minor as `_config.sh` holds them, read by sourcing it."""
    result = subprocess.run(
        [
            BASH_PATH,
            "-c",
            '. "$1" && printf "%s %s" "$_PYTHON_FLOOR_MAJOR" "$_PYTHON_FLOOR_MINOR"',
            "_",
            str(REPO_ROOT / _CONFIG_SH_REPO_PATH),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )
    fields = result.stdout.split(" ")
    assert result.returncode == 0 and len(fields) == 2 and all(field.isdigit() for field in fields), (
        f"_config.sh did not yield the Python floor's two numeric fields: {completed_process_output(result)}"
    )
    return fields[0], fields[1]


@functools.cache
def shfmt_required_version() -> str:
    """The shfmt version `_config.sh` requires, as X.Y.Z, read by sourcing it."""
    result = subprocess.run(
        [
            BASH_PATH,
            "-c",
            '. "$1" && printf "%s" "$_SHFMT_REQUIRED_VERSION"',
            "_",
            str(REPO_ROOT / _CONFIG_SH_REPO_PATH),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )
    assert result.returncode == 0 and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", result.stdout), (
        f"_config.sh did not yield the required shfmt version: {completed_process_output(result)}"
    )
    return result.stdout


def run_install_sh_in_tmp_repo(
    tmp_path: Path,
    *,
    python3_stub: str,
    git_version_script: str,
    shfmt_version_line: str | None = None,
    with_shfmt: bool = True,
    timeout_binary_on_path: bool = True,
) -> tuple[subprocess.CompletedProcess, Path]:
    """Run a tmp copy of install.sh with stub tools first on PATH; return the result and the empty HOME it ran under.

    `python3_stub` is the whole text of the `python3` executable.
    `git_version_script` is the body of the stub `git`'s `--version` branch.
    `shfmt_version_line` is what the stub `shfmt` prints for `--version`, and defaults to the required version.
    `with_shfmt` False leaves no `shfmt` on PATH, whose directories after the stubs mirror the real PATH without shfmt.
    `with_shfmt` False needs `timeout_binary_on_path` True, because the cap-free mirror does not omit a real `shfmt`.
    A stub `uname` reports Darwin, so install.sh downloads no shfmt on any host.
    `timeout_binary_on_path` True writes a `timeout` stub that exits 0, so a run reaches its floor blocks on a host
    with no `timeout` in `/usr/bin` or `/bin`. False writes no stub and puts a mirror of the real PATH with neither
    `timeout` nor `gtimeout` where `/usr/bin:/bin` would be.
    On a host with `timeout` in `/usr/bin` or `/bin`, removing the True-branch stub leaves callers passing, so only
    the False branch is pinned, by `test_a_host_with_neither_binary_ends_the_whole_script_before_it_changes_home`."""
    assert timeout_binary_on_path or with_shfmt, "no PATH built here is both without a timeout binary and without shfmt"
    tmp_repo = tmp_path / "repo"
    (tmp_repo / _CONFIG_SH_REPO_PATH.parent).mkdir(parents=True)
    (tmp_repo / "install.sh").write_text(_INSTALL_SH.read_text())
    (tmp_repo / _CONFIG_SH_REPO_PATH).write_text((REPO_ROOT / _CONFIG_SH_REPO_PATH).read_text())
    (tmp_repo / SHFMT_INSTALL_LIB_REPO_PATH.parent).mkdir(parents=True)
    (tmp_repo / SHFMT_INSTALL_LIB_REPO_PATH).write_text((REPO_ROOT / SHFMT_INSTALL_LIB_REPO_PATH).read_text())
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    for tool in _TOOLS_THAT_JUST_EXIT_ZERO:
        write_prewarmed_stub(stub_dir / tool, "#!/bin/sh\nexit 0\n")
    write_prewarmed_stub(stub_dir / "uname", "#!/bin/sh\necho Darwin\n")
    write_prewarmed_stub(stub_dir / "python3", python3_stub)
    _write_git_stub(stub_dir, version_script=git_version_script)
    if with_shfmt:
        write_stub_shfmt(
            stub_dir / "shfmt",
            version_line=shfmt_required_version() if shfmt_version_line is None else shfmt_version_line,
        )
    if timeout_binary_on_path:
        write_prewarmed_stub(stub_dir / "timeout", "#!/bin/sh\nexit 0\n")
        path = f"{stub_dir}:/usr/bin:/bin" if with_shfmt else f"{stub_dir}:{path_without_shfmt(tmp_path / 'farm')}"
    else:
        path = _build_path_with_stub_dir_ahead_of_cap_free_mirror(stub_dir, tmp_path / "farm")
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in exact_output_env().items() if k != "CLAUDE_CONFIG_DIR"}
    env["HOME"] = str(home)
    env["PATH"] = path

    result = subprocess.run(
        [BASH_PATH, str(tmp_repo / "install.sh")],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_repo,
        env=env,
        stdin=subprocess.DEVNULL,
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )
    return result, home


class TestGitFloorCheckPrecedesEveryMutation:
    def test_a_below_floor_git_ends_the_whole_script_before_it_changes_home(self, tmp_path: Path) -> None:
        """Runs a tmp copy of install.sh, so a block moved below the first `mkdir` leaves files under HOME."""
        python_floor_major, python_floor_minor = python_floor_fields()

        result, home = run_install_sh_in_tmp_repo(
            tmp_path,
            python3_stub=f"#!/bin/sh\necho '{python_floor_major} {python_floor_minor}'\n",
            git_version_script="echo 'git version 2.42.0'",
        )

        assert result.returncode == 1, completed_process_output(result)
        assert _git_minimum_version() in result.stderr, completed_process_output(result)
        left_in_home = list(home.iterdir())
        assert left_in_home == [], (
            f"install.sh changed HOME before the git floor check ended it: {left_in_home!r} {completed_process_output(result)}"
        )


class TestMinimumVersionMatchesTheDocumentedRequirement:
    def test_readme_requirements_bullet_states_the_minimum_version_as_the_requirement(self) -> None:
        """The constant is the executable copy of the version `README.md` § "Requirements" states as the requirement."""
        minimum_version = _git_minimum_version()
        bullet = readme_requirements_bullet("- **`git` version:**")
        stated_requirement = re.match(r"- \*\*`git` version:\*\* git ([0-9]+\.[0-9]+) or newer", bullet)
        assert stated_requirement, f"README Requirements git bullet does not open with 'git X.Y or newer': {bullet!r}"
        assert stated_requirement.group(1) == minimum_version, (
            f"README Requirements states git {stated_requirement.group(1)} but install.sh enforces {minimum_version}"
        )


def _pin_step() -> dict:
    """The `pin-git` step of tests.yml's `test-slice` job, located by id."""
    return ci_test_slice_step(CI_PIN_GIT_STEP_ID)


def _pin_step_env() -> dict:
    return _pin_step().get("env", {})


def _upstream_version_of(package_version: str) -> str:
    """The upstream part of a Debian version: between the optional `epoch:` and the last `-revision`."""
    without_epoch = package_version.split(":", 1)[-1]
    return without_epoch.rpartition("-")[0] or without_epoch


class TestCiGitPinMatchesTheFloor:
    def test_ci_git_pin_matches_the_floor(self) -> None:
        """The pinned build's major.minor is the floor, so a floor change cannot leave CI testing another git."""
        pinned_package_version = _pin_step_env().get("CI_GIT_PACKAGE_VERSION")
        assert isinstance(pinned_package_version, str), (
            f"tests.yml's {CI_PIN_GIT_STEP_ID} step env CI_GIT_PACKAGE_VERSION must be a quoted string, "
            f"got {pinned_package_version!r}"
        )

        upstream_version = _upstream_version_of(pinned_package_version)
        pinned_major_minor = ".".join(upstream_version.split(".")[:2])
        assert pinned_major_minor == _git_minimum_version(), (
            f"tests.yml pins git {upstream_version} but install.sh's GIT_MINIMUM_VERSION is {_git_minimum_version()}"
        )

    def test_the_pin_step_runs_in_every_leg_the_install_step_runs_in(self) -> None:
        install_step = ci_step_with_name(ci_test_slice_job(), CI_INSTALL_STOW_STEP_NAME)
        assert _pin_step()["if"] == install_step["if"]


@pytest.mark.skipif(
    not os.environ.get("GITHUB_ACTIONS"),
    reason="CI-only: compares the pinned build to the runner's installed git",
)
def test_ci_git_equals_the_floor() -> None:
    pinned_package_version = _pin_step_env()["CI_GIT_PACKAGE_VERSION"]
    running_git = subprocess.run(
        ["git", "--version"], capture_output=True, text=True, check=True, timeout=_BASH_RUN_TIMEOUT_SECONDS
    ).stdout.strip()
    floor_change_sites = (
        'A floor change touches install.sh (GIT_MINIMUM_VERSION), README.md § "Requirements", '
        f"and the {CI_PIN_GIT_STEP_ID} step's env in .github/workflows/tests.yml."
    )

    assert running_git == f"git version {_upstream_version_of(pinned_package_version)}", (
        f"CI's `git --version` printed {running_git!r} but tests.yml pins {pinned_package_version}. {floor_change_sites}"
    )
    for package in ("git", "git-man"):
        installed_version = subprocess.run(
            ["dpkg-query", "-W", "-f=${Version}", package],
            capture_output=True,
            text=True,
            check=True,
            timeout=_BASH_RUN_TIMEOUT_SECONDS,
        ).stdout
        assert installed_version == pinned_package_version, (
            f"CI has {package} {installed_version!r} installed but tests.yml pins {pinned_package_version}. "
            f"{floor_change_sites}"
        )


# Differs from the workflow pin so a version hard-coded in the step body fails the tests.
_FIXTURE_PACKAGE_VERSION = "1:9.99.0-1fixture1"

# The `apt-cache` stub prints this on stdout, so a test can tell the step let the policy table reach its output.
_APT_POLICY_TABLE_MARKER = "stub apt-cache policy table"

# Stubs for the commands the pin step calls.
# The `apt-get` stub exits 100 on the subcommand named by STUB_APT_GET_FAILS_ON, after an error line of its own.
_APT_GET_STUB = (
    STEP_LOGGING_STUB
    + """if [ "$1" = "${STUB_APT_GET_FAILS_ON:-}" ]; then
  echo "E: stub apt-get $1 failed" >&2
  exit 100
fi
"""
)
_APT_CACHE_STUB = STEP_LOGGING_STUB + f"echo '{_APT_POLICY_TABLE_MARKER}'\n"
_SUDO_STUB = pin_step_sudo_stub("apt-get", "apt-mark")
_GIT_VERSION_STUB = """#!/bin/bash
echo 'git version 2.50.0'
"""

# The step's own sentence for a failed install; the apt-get stub's error line does not contain it.
_INSTALL_FAILURE_SENTENCE = "apt could not install git and git-man"


def _run_pin_step(
    tmp_path: Path, *, env_overrides: dict[str, str] | None = None
) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run the `pin-git` step's `run:` body under bash against stub commands; return the result and the stubs' call log."""
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    return run_step_script_with_stubs(
        tmp_path,
        _pin_step()["run"],
        stub_dir=stub_dir,
        stub_texts={
            "sudo": _SUDO_STUB,
            "apt-get": _APT_GET_STUB,
            "apt-mark": STEP_LOGGING_STUB,
            "apt-cache": _APT_CACHE_STUB,
            "git": _GIT_VERSION_STUB,
        },
        env={"PATH": str(stub_dir), "CI_GIT_PACKAGE_VERSION": _FIXTURE_PACKAGE_VERSION, **(env_overrides or {})},
        timeout_seconds=_BASH_RUN_TIMEOUT_SECONDS,
    )


class TestPinStepRunBody:
    """The step's apt calls and their order decide what CI runs on, so the `run:` body executes here against stubs."""

    def test_the_step_refreshes_the_index_shows_the_policy_then_installs_and_holds_both_packages_under_sudo(
        self, tmp_path: Path
    ) -> None:
        result, call_log = _run_pin_step(tmp_path)

        assert result.returncode == 0, completed_process_output(result)
        assert _APT_POLICY_TABLE_MARKER in result.stdout, completed_process_output(result)
        assert call_log == [
            "sudo apt-get <update> <--error-on=any>",
            "apt-cache <policy> <git> <git-man>",
            "sudo apt-get <install> <-y> <--no-remove> <--allow-downgrades> "
            f"<git={_FIXTURE_PACKAGE_VERSION}> <git-man={_FIXTURE_PACKAGE_VERSION}>",
            "sudo apt-mark <hold> <git> <git-man>",
        ]

    def test_a_missing_package_version_exits_non_zero_naming_the_key(self, tmp_path: Path) -> None:
        result, call_log = _run_pin_step(tmp_path, env_overrides={"CI_GIT_PACKAGE_VERSION": ""})

        assert result.returncode != 0, completed_process_output(result)
        assert "CI_GIT_PACKAGE_VERSION" in result.stderr, completed_process_output(result)
        assert call_log == [], call_log

    def test_a_failing_index_refresh_exits_non_zero_and_makes_no_install_call(self, tmp_path: Path) -> None:
        result, call_log = _run_pin_step(tmp_path, env_overrides={"STUB_APT_GET_FAILS_ON": "update"})

        assert result.returncode != 0, completed_process_output(result)
        assert "E: stub apt-get update failed" in result.stdout + result.stderr, completed_process_output(result)
        assert "sudo apt-get <update> <--error-on=any>" in call_log, call_log
        assert not [line for line in step_stub_calls_to(call_log, "apt-get") if " <install> " in line], call_log
        assert step_stub_calls_to(call_log, "apt-mark") == [], call_log

    def test_a_failing_install_exits_1_explains_the_failure_and_does_not_hold(self, tmp_path: Path) -> None:
        result, call_log = _run_pin_step(tmp_path, env_overrides={"STUB_APT_GET_FAILS_ON": "install"})

        assert result.returncode == 1, completed_process_output(result)
        assert _INSTALL_FAILURE_SENTENCE in result.stderr, completed_process_output(result)
        assert _FIXTURE_PACKAGE_VERSION in result.stderr, completed_process_output(result)
        assert _APT_POLICY_TABLE_MARKER in result.stdout, completed_process_output(result)
        assert "E: stub apt-get install failed" in result.stdout + result.stderr, completed_process_output(result)
        assert [
            line for line in step_stub_calls_to(call_log, "apt-get") if line.startswith("sudo apt-get <install> ")
        ], call_log
        assert step_stub_calls_to(call_log, "apt-mark") == [], call_log
