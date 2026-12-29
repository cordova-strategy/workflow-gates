"""Direct tests of _origin-url-lib.sh's origin_url_host_owner_repo, the URL parser require-respond-pr.sh calls."""
from __future__ import annotations

import subprocess

import pytest
from helpers import HOOKS_DIR

from .conftest import _run_sourced_library_function

ORIGIN_URL_LIB = HOOKS_DIR / "_origin-url-lib.sh"


def _parse_origin_url(url: str) -> subprocess.CompletedProcess:
    return _run_sourced_library_function(ORIGIN_URL_LIB, "origin_url_host_owner_repo", url)


class TestOriginUrlHostOwnerRepo:
    @pytest.mark.parametrize(
        ("url", "host_owner_repo"),
        [
            pytest.param("https://ghe.example.com/foo/bar.git", "ghe.example.com/foo/bar", id="https"),
            pytest.param("https://ghe.example.com/foo/bar", "ghe.example.com/foo/bar", id="https_no_git_suffix"),
            pytest.param("http://ghe-2.example.com/foo/bar.git", "ghe-2.example.com/foo/bar", id="http_hyphenated_numbered_host"),
            pytest.param("git@ghe.example.com:foo/bar.git", "ghe.example.com/foo/bar", id="scp_like"),
            pytest.param(
                "svc-user@tenant.ghe.example.com:foo/bar.git", "tenant.ghe.example.com/foo/bar", id="scp_like_other_user"
            ),
            pytest.param("ssh://git@ghe.example.com:2222/foo/bar.git", "ghe.example.com/foo/bar", id="ssh_with_port"),
            pytest.param(
                "https://x-user:userinfo-placeholder@ghe.example.com/foo/bar.git",
                "ghe.example.com/foo/bar",
                id="https_userinfo",
            ),
            pytest.param(
                "ssh://userinfo-placeholder@ghe.example.com:2222/foo/bar.git",
                "ghe.example.com/foo/bar",
                id="ssh_userinfo",
            ),
            pytest.param(
                "https://github.com/owner-1/some_repo-2.js.git",
                "github.com/owner-1/some_repo-2.js",
                id="punctuated_slug",
            ),
        ],
    )
    def test_accepted_url_prints_host_owner_repo(self, url, host_owner_repo):
        result = _parse_origin_url(url)

        assert result.returncode == 0, repr(result)
        assert result.stdout == host_owner_repo
        assert result.stderr == ""

    @pytest.mark.parametrize(
        "url",
        [
            pytest.param("/srv/placeholder-owner/placeholder-repo.git", id="local_path"),
            pytest.param("file:///srv/placeholder-owner/placeholder-repo.git", id="file_url"),
            pytest.param("https://ghe.example.com/group/placeholder-owner/placeholder-repo.git", id="nested_group"),
            pytest.param("git://ghe.example.com/placeholder-owner/placeholder-repo.git", id="disallowed_scheme"),
            pytest.param("git@ghe.example.com:group/placeholder-owner/placeholder-repo.git", id="scp_like_extra_segment"),
            pytest.param("https://userinfo-placeholder@gist.github.com/abc123.git", id="userinfo_and_no_owner_segment"),
            # The hook prints the parsed value inside a ready-to-run command.
            pytest.param("https://ghe;id.example.com/foo/bar", id="shell_operator_in_host"),
            pytest.param("https://ghe.example.com/foo/bar$(id)", id="substitution_in_slug"),
            # The hook passes the empty string when `git remote get-url` fails.
            pytest.param("", id="empty"),
            pytest.param("https://ghe.example.com#@other.example.com/foo/bar", id="fragment_before_at_sign"),
            pytest.param("https://ghe.example.com?@other.example.com/foo/bar", id="query_before_at_sign"),
            pytest.param("helper::https://ghe.example.com/foo/bar", id="text_before_url_form"),
            pytest.param("helper::git@ghe.example.com:foo/bar", id="text_before_scp_like_form"),
            pytest.param("https://a.example.com/x@b.example.com/o/r", id="at_sign_after_slash_in_url"),
            pytest.param("/srv/x@b.example.com:o/r", id="at_sign_after_slash_in_scp_like"),
        ],
    )
    def test_refused_url_prints_nothing_and_returns_1(self, url):
        result = _parse_origin_url(url)

        assert result.returncode == 1, repr(result)
        assert result.stdout == ""
        # A library that fails to load also exits 1, and only stderr tells the two apart.
        assert result.stderr == ""
