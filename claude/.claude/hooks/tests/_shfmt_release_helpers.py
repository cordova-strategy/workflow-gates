"""The stub release asset, release URL and `curl` contract that both shfmt download paths are tested against."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import NamedTuple

from helpers import StubShfmt, write_stub_shfmt


class StubShfmtAsset(NamedTuple):
    shfmt: StubShfmt
    text: str
    digest: str


def write_stub_shfmt_asset(tmp_path: Path, *, version: str) -> StubShfmtAsset:
    """A stub shfmt reporting `version`, for a stub `curl` to serve."""
    asset_dir = tmp_path / "asset"
    asset_dir.mkdir()
    shfmt = write_stub_shfmt(asset_dir / "shfmt", version_line=f"v{version}")
    text = shfmt.path.read_text()
    return StubShfmtAsset(shfmt, text, hashlib.sha256(text.encode()).hexdigest())


def shfmt_release_url(version: str, platform: str) -> str:
    return f"https://github.com/mvdan/sh/releases/download/v{version}/shfmt_v{version}_{platform}"


def assert_curl_is_bounded_and_https_only(curl_arguments: list[str]) -> None:
    for flag in ("--retry", "--retry-max-time", "--max-time"):
        assert flag in curl_arguments, curl_arguments
        assert curl_arguments[curl_arguments.index(flag) + 1].isdigit(), (flag, curl_arguments)
    for flag in ("--proto", "--proto-redir"):
        assert curl_arguments[curl_arguments.index(flag) + 1] == "=https", (flag, curl_arguments)


def assert_curl_retry_window_exceeds_one_attempts_cap(curl_arguments: list[str]) -> None:
    retry_window_seconds = int(curl_arguments[curl_arguments.index("--retry-max-time") + 1])
    attempt_cap_seconds = int(curl_arguments[curl_arguments.index("--max-time") + 1])
    assert retry_window_seconds > attempt_cap_seconds, curl_arguments


def assert_curl_fails_on_http_errors_follows_redirects_and_shows_its_error(curl_arguments: list[str]) -> None:
    for flag in ("--fail", "--location", "--silent", "--show-error"):
        assert flag in curl_arguments, (flag, curl_arguments)
