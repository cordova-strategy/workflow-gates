"""Tests for `_shfmt-install-lib.sh`, run through install.sh's version-check block with a stub `uname` and `curl`.

No case reaches the network: the stub `curl` serves a stub shfmt asset, or fails.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Literal, NamedTuple

import pytest
from helpers import completed_process_output as _output_of
from helpers import step_stub_call_arguments, write_stub_shfmt

from ._shell_parse_expectations import SHFMT_NEWER_VERSION, SHFMT_OLDER_VERSION, SHFMT_REQUIRED_VERSION
from ._shfmt_release_helpers import (
    assert_curl_fails_on_http_errors_follows_redirects_and_shows_its_error,
    assert_curl_is_bounded_and_https_only,
    assert_curl_retry_window_exceeds_one_attempts_cap,
    shfmt_release_url,
    write_stub_shfmt_asset,
)
from .test_shfmt_version import (
    _AFTER_BLOCK_SENTINEL,
    _AMD64_DIGEST_VARIABLE,
    _ARM64_DIGEST_VARIABLE,
    _OTHER_DIGEST,
    _require_sha256sum,
    _run_shfmt_version_check,
)

# Each Linux machine name with the release asset suffix and the library variable that pins its digest.
_LINUX_PLATFORMS = [
    pytest.param("x86_64", "amd64", _AMD64_DIGEST_VARIABLE, id="amd64"),
    pytest.param("aarch64", "arm64", _ARM64_DIGEST_VARIABLE, id="arm64"),
]

_SHFMT_ON_PATH_STATES = [
    pytest.param(None, id="missing"),
    pytest.param(SHFMT_OLDER_VERSION, id="older-first-on-path"),
    pytest.param(SHFMT_NEWER_VERSION, id="newer-first-on-path"),
]


class _Run(NamedTuple):
    result: subprocess.CompletedProcess
    curl_calls: list[str]
    installed_shfmt: Path
    asset_text: str


def _run_on(
    tmp_path: Path,
    *,
    version_line: str | None,
    system: str = "Linux",
    machine: str = "x86_64",
    digest_variable: str = _AMD64_DIGEST_VARIABLE,
    served_digest_is_pinned: bool = True,
    curl_fails: bool = False,
    exit_status: int = 0,
    required_override: str | None = None,
    install_dir_position: Literal["first", "last", "absent"] = "first",
) -> _Run:
    """Run the block where `curl` serves a stub shfmt at the required version, whose digest is pinned under `digest_variable`.

    The other platform's digest is pinned to other bytes, so reading the wrong one fails the check.
    `install_dir_position` is where `~/.local/bin` is on PATH: ahead of every other shfmt, behind them, or not on it.
    """
    asset = write_stub_shfmt_asset(tmp_path, version=required_override or SHFMT_REQUIRED_VERSION)
    digests = {_AMD64_DIGEST_VARIABLE: _OTHER_DIGEST, _ARM64_DIGEST_VARIABLE: _OTHER_DIGEST}
    if served_digest_is_pinned:
        digests[digest_variable] = asset.digest
    real_sha256sum = _require_sha256sum()
    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    (tools_dir / "sha256sum").symlink_to(real_sha256sum)
    install_dir = tmp_path / ".local" / "bin"
    curl_log = tmp_path / "curl.log"

    result = _run_shfmt_version_check(
        tmp_path,
        version_line=version_line,
        exit_status=exit_status,
        required_override=required_override,
        system=system,
        machine=machine,
        release_digests=digests,
        curl_log=curl_log,
        curl_body=None if curl_fails else asset.text,
        leading_path_dirs=(install_dir, tools_dir) if install_dir_position == "first" else (tools_dir,),
        trailing_path_dirs=(install_dir,) if install_dir_position == "last" else (),
    )
    curl_calls = curl_log.read_text().splitlines() if curl_log.exists() else []
    return _Run(result, curl_calls, install_dir / "shfmt", asset.text)


def _write_earlier_install(tmp_path: Path, *, version_line: str) -> Path:
    install_dir = tmp_path / ".local" / "bin"
    install_dir.mkdir(parents=True)
    write_stub_shfmt(install_dir / "shfmt", version_line=version_line)
    return install_dir


def _names_and_file_contents(directory: Path) -> dict[str, bytes | None]:
    return {entry.name: entry.read_bytes() if entry.is_file() else None for entry in directory.iterdir()}


class TestLinuxDownload:
    @pytest.mark.parametrize("version_line", _SHFMT_ON_PATH_STATES)
    @pytest.mark.parametrize(("machine", "release_arch", "digest_variable"), _LINUX_PLATFORMS)
    def test_a_missing_or_other_version_shfmt_is_replaced_by_the_release_binary_which_wins_on_path(
        self, tmp_path: Path, version_line: str | None, machine: str, release_arch: str, digest_variable: str
    ) -> None:
        run = _run_on(
            tmp_path, version_line=version_line, machine=machine, digest_variable=digest_variable, required_override="9.88.7"
        )

        assert run.result.returncode == 0, _output_of(run.result)
        assert len(run.curl_calls) == 1, run.curl_calls
        assert step_stub_call_arguments(run.curl_calls[0])[-1] == shfmt_release_url("9.88.7", f"linux_{release_arch}")
        assert run.installed_shfmt.read_text() == run.asset_text
        assert os.access(run.installed_shfmt, os.X_OK)
        assert f"Installed shfmt 9.88.7 to {run.installed_shfmt}" in run.result.stdout, _output_of(run.result)
        assert f"passed for shfmt 9.88.7 ({run.installed_shfmt})" in run.result.stdout, _output_of(run.result)
        assert [entry.name for entry in run.installed_shfmt.parent.iterdir()] == ["shfmt"]

    def test_an_older_shfmt_at_the_install_path_is_replaced_by_the_release_binary(self, tmp_path: Path) -> None:
        _write_earlier_install(tmp_path, version_line=SHFMT_OLDER_VERSION)

        run = _run_on(tmp_path, version_line=None)

        assert run.result.returncode == 0, _output_of(run.result)
        assert len(run.curl_calls) == 1, run.curl_calls
        assert run.installed_shfmt.read_text() == run.asset_text
        assert f"passed for shfmt {SHFMT_REQUIRED_VERSION} ({run.installed_shfmt})" in run.result.stdout, _output_of(
            run.result
        )

    def test_the_fetch_is_https_only_fails_on_http_errors_and_is_time_bounded(self, tmp_path: Path) -> None:
        run = _run_on(tmp_path, version_line=None)

        arguments = step_stub_call_arguments(run.curl_calls[0])
        assert_curl_is_bounded_and_https_only(arguments)
        assert_curl_retry_window_exceeds_one_attempts_cap(arguments)
        assert_curl_fails_on_http_errors_follows_redirects_and_shows_its_error(arguments)

    @pytest.mark.parametrize(
        ("failure", "reason"),
        [
            pytest.param({"curl_fails": True}, "The download of", id="failed-download"),
            pytest.param({"served_digest_is_pinned": False}, "is not the pinned", id="digest-mismatch"),
        ],
    )
    def test_a_failed_download_or_digest_mismatch_ends_the_run_and_leaves_the_install_dir_as_it_was(
        self, tmp_path: Path, failure: dict[str, bool], reason: str
    ) -> None:
        install_dir = _write_earlier_install(tmp_path, version_line=SHFMT_OLDER_VERSION)
        before = _names_and_file_contents(install_dir)

        run = _run_on(tmp_path, version_line=None, **failure)

        assert run.result.returncode == 1, _output_of(run.result)
        assert shfmt_release_url(SHFMT_REQUIRED_VERSION, "linux_amd64") in run.result.stdout, _output_of(run.result)
        assert reason in run.result.stderr, _output_of(run.result)
        assert "shfmt was not installed" in run.result.stderr, _output_of(run.result)
        assert "is installed" not in run.result.stderr, _output_of(run.result)
        assert _AFTER_BLOCK_SENTINEL not in run.result.stdout, _output_of(run.result)
        assert _names_and_file_contents(install_dir) == before


class TestInstalledShfmtNotFoundFirst:
    @pytest.mark.parametrize(
        ("version_line", "install_dir_position", "stub_shfmt_is_found"),
        [
            pytest.param(SHFMT_OLDER_VERSION, "last", True, id="older-ahead-of-the-install-dir"),
            pytest.param(SHFMT_OLDER_VERSION, "absent", True, id="older-with-the-install-dir-off-path"),
            pytest.param(None, "absent", False, id="missing-with-the-install-dir-off-path"),
        ],
    )
    def test_the_run_ends_saying_what_the_shell_finds_and_how_to_fix_path(
        self,
        tmp_path: Path,
        version_line: str | None,
        install_dir_position: Literal["last", "absent"],
        stub_shfmt_is_found: bool,
    ) -> None:
        run = _run_on(tmp_path, version_line=version_line, install_dir_position=install_dir_position)

        found = str(tmp_path / "bin" / "shfmt") if stub_shfmt_is_found else "no shfmt"
        assert run.result.returncode == 1, _output_of(run.result)
        assert f"{run.installed_shfmt} is installed, but this shell finds {found} instead." in run.result.stderr, (
            _output_of(run.result)
        )
        assert 'export PATH="$HOME/.local/bin:$PATH"' in run.result.stderr, _output_of(run.result)
        assert "open a new shell and re-run ./install.sh" in run.result.stderr, _output_of(run.result)
        assert _AFTER_BLOCK_SENTINEL not in run.result.stdout, _output_of(run.result)
        assert run.installed_shfmt.read_text() == run.asset_text

    def test_an_earlier_required_version_install_off_path_is_downloaded_again_and_still_ends_the_run(
        self, tmp_path: Path
    ) -> None:
        _write_earlier_install(tmp_path, version_line=SHFMT_REQUIRED_VERSION)

        run = _run_on(tmp_path, version_line=None, install_dir_position="absent")

        assert run.result.returncode == 1, _output_of(run.result)
        assert len(run.curl_calls) == 1, run.curl_calls
        assert "finds no shfmt instead" in run.result.stderr, _output_of(run.result)


class TestNoDownload:
    def test_a_shfmt_at_the_required_version_on_path_downloads_nothing(self, tmp_path: Path) -> None:
        run = _run_on(tmp_path, version_line=SHFMT_REQUIRED_VERSION)

        assert run.result.returncode == 0, _output_of(run.result)
        assert run.curl_calls == []
        assert not run.installed_shfmt.exists()

    def test_a_shfmt_that_cannot_run_still_ends_the_run_without_a_download(self, tmp_path: Path) -> None:
        run = _run_on(tmp_path, version_line=SHFMT_REQUIRED_VERSION, exit_status=1)

        assert run.result.returncode == 1, _output_of(run.result)
        assert "cannot run" in run.result.stderr, _output_of(run.result)
        assert run.curl_calls == []

    def test_an_unreadable_version_still_goes_on_with_a_notice_and_no_download(self, tmp_path: Path) -> None:
        run = _run_on(tmp_path, version_line="(devel)")

        assert run.result.returncode == 0, _output_of(run.result)
        assert "printed no version this check can read" in run.result.stderr, _output_of(run.result)
        assert run.curl_calls == []

    @pytest.mark.parametrize(
        ("system", "machine"),
        [
            pytest.param("Darwin", "x86_64", id="macos"),
            pytest.param("FreeBSD", "x86_64", id="other-system"),
            pytest.param("Linux", "armv7l", id="unpinned-linux-machine"),
        ],
    )
    @pytest.mark.parametrize("version_line", _SHFMT_ON_PATH_STATES)
    def test_another_platform_keeps_the_failure_and_downloads_nothing(
        self, tmp_path: Path, system: str, machine: str, version_line: str | None
    ) -> None:
        run = _run_on(tmp_path, version_line=version_line, system=system, machine=machine)

        assert run.result.returncode == 1, _output_of(run.result)
        assert "Install shfmt" in run.result.stderr, _output_of(run.result)
        assert run.curl_calls == []
        assert not run.installed_shfmt.exists()
