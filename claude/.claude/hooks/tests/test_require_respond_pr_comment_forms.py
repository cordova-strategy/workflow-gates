"""Tests for require-respond-pr.sh's comment command forms."""
from __future__ import annotations

import os
import subprocess

import pytest
from helpers import (
    HOOKS_DIR,
    IDEOGRAPHIC_SPACE_PROBE_CHARACTER,
    REDACTION_OPTIN_MARKER_RELATIVE_PATH,
    SCRIPTS_DIR,
    bash_input,
    build_isolated_hook,
    build_path_without,
    installed_locale_where,
    run_hook,
    run_hook_reason,
    symlink_hooks_lib_chain,
    write_arming_marker,
)

from .conftest import ATTRIBUTION_PREFIX, ATTRIBUTION_TRAILER, RESPOND_PR_HOOK
from .test_bash_floor import HOOKS_DOC_GATE_DEADLOCK_RECOVERY
from .test_deny_private_project_refs import DENY_PRIVATE_PROJECT_REFS_HOOK as REDACTION_HOOK
from .test_origin_url_lib import ORIGIN_URL_LIB


def _write_comment_body(directory, content=None, name="body.md"):
    body_file = directory / name
    body_file.parent.mkdir(parents=True, exist_ok=True)
    if content is None:
        content = f"{ATTRIBUTION_PREFIX} a comment\n\n{ATTRIBUTION_TRAILER}\n"
    body_file.write_text(content)
    return body_file


@pytest.fixture
def comment_body(tmp_path):
    return _write_comment_body(tmp_path)


def _released_command(body_path, repo="github.com/foo/bar"):
    return f"gh issue comment 5 -R {repo} --body-file {body_path}"


def _add_remote(repo, url, name="origin"):
    subprocess.run(["git", "remote", "add", name, url], cwd=repo, check=True)


def _locale_that_counts_ideographic_space_as_blank():
    """The exposure that spelling the release pattern's separators as space and tab, not `[[:blank:]]`, removes."""
    return installed_locale_where(
        '[[ "$1" =~ ^[[:blank:]]$ ]]', IDEOGRAPHIC_SPACE_PROBE_CHARACTER,
        absent_message="no installed locale makes [[:blank:]] match U+3000",
        absent_on_macos=True,
    )


def _build_hook_without_origin_url_library(directory):
    isolated_hook = build_isolated_hook(directory, RESPOND_PR_HOOK)
    (isolated_hook.parent / ORIGIN_URL_LIB.name).unlink()
    return isolated_hook


class TestReleasedIssueCommentForm:
    """The one comment write released without a marker."""

    @pytest.mark.parametrize(
        "template",
        [
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "gh issue comment 5 --repo github.com/foo/bar --body-file BODY",
            "gh issue comment 5 -R GitHub.com/Foo/BAR --body-file BODY",
            "  gh issue comment 5 -R github.com/foo/bar --body-file BODY  ",
            "gh\tissue\tcomment\t5\t-R\tgithub.com/foo/bar\t--body-file\tBODY",
            "direnv exec /opt/some-dir gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec ~/some/dir gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            # A newline around the command separates no tokens.
            "\ngh issue comment 5 -R github.com/foo/bar --body-file BODY\n",
        ],
    )
    def test_released_form_allowed(self, isolated_home, current_repo_foo_bar, comment_body, template):
        command = template.replace("BODY", str(comment_body))
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "allow"

    def test_dot_digit_hyphen_underscore_in_slug_and_directory_allowed(
        self, isolated_home, current_repo_no_origin, comment_body
    ):
        _add_remote(current_repo_no_origin, "https://github.com/owner-1/some_repo-2.js.git")
        command = (
            "direnv exec /opt/.some/dir gh issue comment 1234 -R github.com/owner-1/some_repo-2.js "
            f"--body-file {comment_body}"
        )
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_no_origin) == "allow"

    def test_body_path_with_mktemp_punctuation_allowed(self, isolated_home, current_repo_foo_bar, tmp_path):
        body = _write_comment_body(tmp_path / "a_b+c@d", name="comment-body.Xy12ab")
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(_released_command(body)), cwd=current_repo_foo_bar)
            == "allow"
        )

    @pytest.mark.parametrize(
        "template",
        [
            # -R is required and must name origin's host and repo.
            "gh issue comment 5 --body-file BODY",
            "gh issue comment 5 -R foo/bar --body-file BODY",
            "gh issue comment 5 -R ghe.example.com/foo/bar --body-file BODY",
            "gh issue comment 5 -R github.com/other/repo --body-file BODY",
            "gh issue comment 5 -R github.com/foo/bar-fork --body-file BODY",
            "gh issue comment 5 -R https://github.com/foo/bar --body-file BODY",
            "gh issue comment 5 --repo=github.com/foo/bar --body-file BODY",
            "gh issue comment 5 -Rgithub.com/foo/bar --body-file BODY",
            "gh issue comment 5 -R github.com/foo/bar -R github.com/other/repo --body-file BODY",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY -R github.com/other/repo",
            "gh -R github.com/foo/bar issue comment 5 --body-file BODY",
            # The target is a number only.
            "gh issue comment https://github.com/other/repo/issues/5 -R github.com/foo/bar --body-file BODY",
            "gh issue comment -R github.com/foo/bar --body-file BODY",
            # No other body source or edit mode.
            "gh issue comment 5 -R github.com/foo/bar --body hi",
            "gh issue comment 5 -R github.com/foo/bar -F BODY",
            "gh issue comment 5 -R github.com/foo/bar --body-file=BODY",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY --edit-last",
            "gh issue comment 5 -R github.com/foo/bar --delete-last",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY --web",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY --body hi",
            # Chaining, redirection, and newlines.
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY && gh issue comment 6 -R other/repo --body hi",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY; echo done",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY | cat",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY &",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY > /tmp/out",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY 2>&1",
            "echo hi && gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "gh issue comment 5 -R github.com/foo/bar\n--body-file BODY",
            "gh issue comment 5\n-R github.com/foo/bar --body-file BODY",
            "echo hi\ngh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY\ngh issue close 5",
            "gh issue comment 5 -R github.com/foo/bar \\\\\n--body-file BODY",
            # A line continuation is one command to the shell, but only a one-line command is released.
            "gh issue comment 5 \\\n  -R github.com/foo/bar \\\n  --body-file BODY",
            "gh issue comment 5 -R github.com/foo/bar --body-file \\\n  BODY",
            "gh \\\n  issue \\\n  comment 5 -R github.com/foo/bar --body-file BODY",
            # A carriage return is no separator, so it would stay on the path `gh` opens.
            "gh issue comment 5 -R github.com/foo/bar --body-file BODY\r",
            # No prefix other than `direnv exec <dir>`, and no expansion anywhere.
            "GH_REPO=other/repo gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "env gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec some/dir gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec $HOME gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            'direnv exec "/opt/some dir" gh issue comment 5 -R github.com/foo/bar --body-file BODY',
            "gh issue comment 5 -R github.com/foo/bar --body-file 'BODY'",
            "gh issue comment 5 -R github.com/foo/bar --body-file $(echo BODY)",
            "gh issue comment $NUMBER -R github.com/foo/bar --body-file BODY",
            "gh issue comment 5 -R $REPO --body-file BODY",
            # A `/` or `~/` directory admits no substitution, variable, or shell operator.
            "direnv exec /tmp/$(id) gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec ~/`id` gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec /tmp/$HOME gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec /tmp;id gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            "direnv exec ~/dir|id gh issue comment 5 -R github.com/foo/bar --body-file BODY",
            # Sibling comment and review verbs have no released form.
            "gh pr comment 5 -R github.com/foo/bar --body-file BODY",
            "gh pr review 5 -R github.com/foo/bar --body-file BODY",
            "gh discussion comment 5 -R github.com/foo/bar --body-file BODY",
        ],
    )
    def test_other_shapes_denied(self, isolated_home, current_repo_foo_bar, comment_body, template):
        command = template.replace("BODY", str(comment_body))
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "deny"

    def test_relative_body_path_denied(self, isolated_home, current_repo_foo_bar):
        _write_comment_body(current_repo_foo_bar)
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(_released_command("body.md")), cwd=current_repo_foo_bar)
            == "deny"
        )

    @pytest.mark.parametrize(
        "content",
        [
            pytest.param(f"a comment\n\n{ATTRIBUTION_TRAILER}\n", id="missing_prefix"),
            pytest.param(f"{ATTRIBUTION_PREFIX} a comment\n", id="missing_trailer"),
            pytest.param(f"{ATTRIBUTION_PREFIX}\n{ATTRIBUTION_TRAILER}\nmore text\n", id="trailer_not_last"),
            pytest.param(f"{ATTRIBUTION_PREFIX}\n<details>\n{ATTRIBUTION_TRAILER}\n", id="unclosed_details"),
            pytest.param("", id="empty"),
        ],
    )
    def test_unattributed_body_denied(self, isolated_home, current_repo_foo_bar, tmp_path, content):
        body = _write_comment_body(tmp_path, content)
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(_released_command(body)), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert "failed the attribution check" in reason

    def test_body_holding_a_credential_value_denied_without_echoing_it(
        self, isolated_home, current_repo_foo_bar, tmp_path
    ):
        token = "ghp_" + "a" * 36
        body = _write_comment_body(
            tmp_path, f"{ATTRIBUTION_PREFIX} the log shows {token}\n\n{ATTRIBUTION_TRAILER}\n"
        )
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(_released_command(body)), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert "matches a credential shape" in reason
        assert token not in reason

    def test_body_naming_a_token_prefix_without_a_value_allowed(
        self, isolated_home, current_repo_foo_bar, tmp_path
    ):
        body = _write_comment_body(
            tmp_path, f"{ATTRIBUTION_PREFIX} rotate the ghp_ token\n\n{ATTRIBUTION_TRAILER}\n"
        )
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(_released_command(body)), cwd=current_repo_foo_bar)
            == "allow"
        )

    def test_incomplete_credential_scan_denies(
        self, isolated_home, current_repo_foo_bar, comment_body, tmp_path
    ):
        farm_dir = tmp_path / "path-without-grep"
        farm_dir.mkdir()
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input(_released_command(comment_body)),
            cwd=current_repo_foo_bar,
            extra_env={"PATH": build_path_without("grep", farm_dir)},
        )
        assert reason is not None
        assert "credential scan did not complete (exit 127)" in reason

    def test_control_byte_the_flattening_drops_denied(
        self, isolated_home, current_repo_foo_bar, comment_body
    ):
        """The flattened command loses a 0x01 byte, so a path checked there is not the path gh reads."""
        command = _released_command(f"{comment_body}\x01")
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "deny"

    def test_ideographic_space_after_the_body_path_denied_where_the_locale_counts_it_blank(
        self, isolated_home, current_repo_foo_bar, comment_body
    ):
        locale_env = {"LC_ALL": _locale_that_counts_ideographic_space_as_blank()}
        command = _released_command(comment_body)

        def decision(candidate):
            return run_hook(RESPOND_PR_HOOK, bash_input(candidate), cwd=current_repo_foo_bar, extra_env=locale_env)

        assert decision(command + IDEOGRAPHIC_SPACE_PROBE_CHARACTER) == "deny"
        # Control: the deny above is not the locale refusing the released form itself.
        assert decision(command) == "allow"

    @pytest.mark.parametrize("name", ["does-not-exist.md", "a-directory"])
    def test_body_that_is_not_a_regular_file_denied(
        self, isolated_home, current_repo_foo_bar, tmp_path, name
    ):
        (tmp_path / "a-directory").mkdir()
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input(_released_command(tmp_path / name)),
            cwd=current_repo_foo_bar,
        )
        assert reason is not None
        assert "not a readable regular file" in reason

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file")
    def test_unreadable_body_denied(self, isolated_home, current_repo_foo_bar, comment_body):
        comment_body.chmod(0o000)
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input(_released_command(comment_body)),
            cwd=current_repo_foo_bar,
        )
        assert reason is not None
        assert "not a readable regular file" in reason

    @pytest.mark.parametrize("body_path", ["/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"])
    def test_pseudo_file_body_denied(self, isolated_home, current_repo_foo_bar, body_path):
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(_released_command(body_path)), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert "pseudo-file" in reason

    def test_unresolvable_origin_denied(self, isolated_home, current_repo_no_origin, comment_body):
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input(_released_command(comment_body)),
            cwd=current_repo_no_origin,
        )
        assert reason is not None
        assert "origin repo could not be resolved" in reason
        assert "Instead of running the command below" in reason
        assert "gh issue comment <number> -R <host>/<owner>/<repo> --body-file <absolute-path>" in reason

    @pytest.mark.parametrize(
        ("origin_url", "host"),
        [
            pytest.param("https://ghe.example.com/foo/bar.git", "ghe.example.com", id="https"),
            pytest.param("git@ghe.example.com:foo/bar.git", "ghe.example.com", id="scp_like"),
        ],
    )
    def test_enterprise_origin_releases_its_own_host_only(
        self, isolated_home, current_repo_no_origin, comment_body, origin_url, host
    ):
        _add_remote(current_repo_no_origin, origin_url)
        own_host_command = _released_command(comment_body, repo=f"{host}/foo/bar")
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(own_host_command), cwd=current_repo_no_origin)
            == "allow"
        )
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(_released_command(comment_body)), cwd=current_repo_no_origin
        )
        assert reason is not None
        assert f"-R names github.com/foo/bar, not this checkout's origin {host}/foo/bar" in reason

    @pytest.mark.parametrize(
        "origin_url",
        [
            pytest.param("https://ghe.example.com/group/placeholder-owner/placeholder-repo.git", id="nested_group"),
        ],
    )
    def test_origin_without_an_accepted_shape_is_unresolved_and_its_slug_not_printed(
        self, isolated_home, current_repo_no_origin, comment_body, origin_url
    ):
        _add_remote(current_repo_no_origin, origin_url)
        command = _released_command(comment_body, repo="github.com/placeholder-owner/placeholder-repo")
        reason = run_hook_reason(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_no_origin)
        assert reason is not None
        assert "origin repo could not be resolved" in reason
        assert "-R <host>/<owner>/<repo>" in reason
        assert "placeholder-owner" not in reason

    @pytest.mark.parametrize(
        "origin_url",
        [
            pytest.param("https://x-user:userinfo-placeholder@ghe.example.com/foo/bar.git", id="https"),
        ],
    )
    def test_userinfo_in_a_resolvable_origin_url_is_never_printed(
        self, isolated_home, current_repo_no_origin, origin_url
    ):
        _add_remote(current_repo_no_origin, origin_url)
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input("gh issue comment 5 --body hi"), cwd=current_repo_no_origin
        )
        assert reason is not None
        assert "-R ghe.example.com/foo/bar" in reason
        assert "userinfo-placeholder" not in reason

    def test_origin_url_with_userinfo_and_no_owner_segment_is_unresolved_and_never_printed(
        self, isolated_home, current_repo_no_origin, comment_body
    ):
        """A parse taking the last two segments would put the userinfo, which may be a token, in the owner."""
        userinfo = "userinfo-placeholder"
        _add_remote(current_repo_no_origin, f"https://{userinfo}@gist.github.com/abc123.git")
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input(_released_command(comment_body)),
            cwd=current_repo_no_origin,
        )
        assert reason is not None
        assert "origin repo could not be resolved" in reason
        assert "-R <host>/<owner>/<repo>" in reason
        assert userinfo not in reason

    def test_fork_clone_releases_only_the_origin_repo(
        self, isolated_home, current_repo_foo_bar, comment_body
    ):
        _add_remote(current_repo_foo_bar, "https://github.com/upstream-owner/bar.git", name="upstream")
        origin_command = _released_command(comment_body, repo="github.com/foo/bar")
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(origin_command), cwd=current_repo_foo_bar) == "allow"
        )
        upstream_command = _released_command(comment_body, repo="github.com/upstream-owner/bar")
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(upstream_command), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert "-R names github.com/upstream-owner/bar, not this checkout's origin github.com/foo/bar" in reason

    def test_origin_is_read_from_the_process_directory_not_the_payload_cwd(
        self, isolated_home, current_repo_foo_bar, current_repo_no_origin, comment_body
    ):
        _add_remote(current_repo_no_origin, "https://github.com/payload-owner/payload-repo.git")
        command = _released_command(comment_body, repo="github.com/payload-owner/payload-repo")
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input(command, cwd=str(current_repo_no_origin)),
            cwd=current_repo_foo_bar,
        )
        assert reason is not None
        assert (
            "-R names github.com/payload-owner/payload-repo, not this checkout's origin github.com/foo/bar"
            in reason
        )

    def test_origin_with_two_urls_releases_only_the_first(
        self, isolated_home, current_repo_foo_bar, comment_body
    ):
        """git fetches from the first URL, while `git config --get` answers with the last."""
        second_url = "https://ghe.example.com/second-owner/second-repo.git"
        subprocess.run(
            ["git", "remote", "set-url", "--add", "origin", second_url], cwd=current_repo_foo_bar, check=True
        )
        first_command = _released_command(comment_body, repo="github.com/foo/bar")
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(first_command), cwd=current_repo_foo_bar) == "allow"
        )
        second_command = _released_command(comment_body, repo="ghe.example.com/second-owner/second-repo")
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(second_command), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert (
            "-R names ghe.example.com/second-owner/second-repo, not this checkout's origin github.com/foo/bar"
            in reason
        )

    def test_instead_of_rewrite_releases_only_the_rewritten_host(
        self, isolated_home, current_repo_no_origin, comment_body
    ):
        _add_remote(current_repo_no_origin, "https://mirror.example.com/foo/bar.git")
        subprocess.run(
            ["git", "config", "url.https://ghe.example.com/.insteadOf", "https://mirror.example.com/"],
            cwd=current_repo_no_origin,
            check=True,
        )
        rewritten_command = _released_command(comment_body, repo="ghe.example.com/foo/bar")
        assert (
            run_hook(RESPOND_PR_HOOK, bash_input(rewritten_command), cwd=current_repo_no_origin)
            == "allow"
        )
        raw_command = _released_command(comment_body, repo="mirror.example.com/foo/bar")
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input(raw_command), cwd=current_repo_no_origin
        )
        assert reason is not None
        assert "-R names mirror.example.com/foo/bar, not this checkout's origin ghe.example.com/foo/bar" in reason

    @pytest.mark.parametrize("layout", ["linked_directories", "linked_files"])
    def test_attribution_check_resolves_in_an_installed_layout(
        self, isolated_home, current_repo_foo_bar, comment_body, tmp_path, layout
    ):
        """The checker is found beside the hooks directory whether install.sh
        linked the two directories or each file in them."""
        config_dir = tmp_path / "installed"
        config_dir.mkdir()
        if layout == "linked_directories":
            (config_dir / "hooks").symlink_to(HOOKS_DIR)
            (config_dir / "scripts").symlink_to(SCRIPTS_DIR)
        else:
            symlink_hooks_lib_chain(config_dir / "hooks")
            (config_dir / "hooks" / RESPOND_PR_HOOK.name).symlink_to(RESPOND_PR_HOOK)
            (config_dir / "scripts").mkdir()
            for script in SCRIPTS_DIR.glob("*.sh"):
                (config_dir / "scripts" / script.name).symlink_to(script)
        assert (
            run_hook(
                config_dir / "hooks" / RESPOND_PR_HOOK.name,
                bash_input(_released_command(comment_body)),
                cwd=current_repo_foo_bar,
            )
            == "allow"
        )

    def test_missing_attribution_checker_denies(
        self, isolated_home, current_repo_foo_bar, comment_body, tmp_path
    ):
        """An isolated hooks directory has no sibling scripts directory, so the
        check cannot run and the write stays denied."""
        isolated_hook = build_isolated_hook(
            tmp_path, RESPOND_PR_HOOK, schema_text=(HOOKS_DIR / "config-keys.psv").read_text()
        )
        reason = run_hook_reason(
            isolated_hook, bash_input(_released_command(comment_body)), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert "attribution check did not complete (exit 127)" in reason
        assert "scripts/review-pr-check-attribution.sh" in reason
        assert "retrying will not help" in reason

    def test_missing_origin_url_library_denies_the_released_form(
        self, isolated_home, current_repo_foo_bar, comment_body, tmp_path
    ):
        isolated_hook = _build_hook_without_origin_url_library(tmp_path)
        reason = run_hook_reason(
            isolated_hook, bash_input(_released_command(comment_body)), cwd=current_repo_foo_bar
        )
        assert reason is not None
        assert f"could not source {ORIGIN_URL_LIB.name}" in reason
        assert f"Path tried: {isolated_hook.parent}/{ORIGIN_URL_LIB.name}" in reason
        assert HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text in reason

    def test_missing_origin_url_library_leaves_a_cross_repo_read_allowed(
        self, isolated_home, current_repo_foo_bar, tmp_path
    ):
        """This read matches a gate arm but is no write, so it fails if the library loads before the gated-write branch."""
        isolated_hook = _build_hook_without_origin_url_library(tmp_path)
        command = "gh api repos/other/repo/issues/5/comments"
        assert run_hook(isolated_hook, bash_input(command), cwd=current_repo_foo_bar) == "allow"

    def test_write_deny_text_states_the_released_form_and_its_conditions(
        self, isolated_home, current_repo_foo_bar
    ):
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input("gh issue comment 5 --body hi"), cwd=current_repo_foo_bar
        )
        assert reason is not None
        for expected in (
            "on one line",
            "gh issue comment <number> -R github.com/foo/bar --body-file <absolute-path>",
            ATTRIBUTION_PREFIX,
            ATTRIBUTION_TRAILER,
            "mktemp",
            "post the comment first, then close without one",
            "run the /respond-pr skill",
            "hand the user the exact command",
            "Do not work around",
        ):
            assert expected in reason

    def test_edit_last_deny_says_to_ask_the_user(self, isolated_home, current_repo_foo_bar, comment_body):
        command = f"{_released_command(comment_body)} --edit-last"
        reason = run_hook_reason(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar)
        assert reason is not None
        assert "stop and ask the user" in reason

    @pytest.mark.parametrize("prefix", ["", "direnv exec ~/some-dir "])
    def test_form_printed_by_the_deny_passes_this_gate_and_the_redaction_gate(
        self, isolated_home, current_repo_foo_bar, tmp_path, prefix
    ):
        write_arming_marker(current_repo_foo_bar, REDACTION_OPTIN_MARKER_RELATIVE_PATH)
        reason = run_hook_reason(
            RESPOND_PR_HOOK, bash_input("gh issue comment 5 --body hi"), cwd=current_repo_foo_bar
        )
        assert reason is not None
        printed_forms = [
            line.strip() for line in reason.splitlines() if line.strip().startswith("gh issue comment ")
        ]
        assert len(printed_forms) == 1
        body = _write_comment_body(tmp_path)
        command = prefix + printed_forms[0].replace("<number>", "5").replace("<absolute-path>", str(body))

        for gate in (RESPOND_PR_HOOK, REDACTION_HOOK):
            assert run_hook(gate, bash_input(command), cwd=current_repo_foo_bar) == "allow", gate.name

        # Control: the redaction gate reads this command's body file.
        _write_comment_body(tmp_path, f"{ATTRIBUTION_PREFIX} WIDGET-123\n\n{ATTRIBUTION_TRAILER}\n")
        assert run_hook(REDACTION_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "deny"


class TestCloseReopenComment:
    """`gh issue|pr close|reopen` post a comment through a flag that has no file
    form, so the flag is a gated write."""

    @pytest.mark.parametrize(
        "command",
        [
            "gh issue close 5 --comment done",
            "gh issue close 5 --comment=done",
            'gh issue close 5 -c "done"',
            "gh issue close 5 -cdone",
            "gh issue close -c done 5",
            "gh issue close 5 -r completed -c done",
            "gh issue reopen 5 --comment again",
            "gh issue reopen 5 -c again",
            "gh pr close 5 --comment done",
            "gh pr close 5 -c done",
            "gh pr close 5 -dc done",
            "gh pr close 5 --delete-branch --comment done",
            "gh pr reopen 5 -c again",
            "gh issue -R foo/bar close 5 -c done",
            "gh -R foo/bar pr close 5 -c done",
            "gh pr --repo=other/repo reopen 5 --comment again",
            "gh pr close 5 -R other/repo -c done",
            "gh issue close 5 \\\n  --comment done",
        ],
    )
    def test_close_or_reopen_with_a_comment_denied(self, isolated_home, current_repo_foo_bar, command):
        reason = run_hook_reason(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar)
        assert reason is not None
        assert "post the comment first, then close without one" in reason

    @pytest.mark.parametrize(
        "command",
        [
            "gh issue close 5",
            "gh issue close 5 --reason completed",
            "gh issue close 5 -rcompleted",
            'gh issue close 5 -r "not planned"',
            "gh issue close 5 --duplicate-of 4",
            "gh issue reopen 5",
            "gh pr close 5",
            "gh pr close 5 -d",
            "gh pr close 5 --delete-branch",
            "gh pr reopen 5",
            "gh issue -R other/repo close 5",
            # The flag belongs to the next command, not to the close.
            "gh issue close 5 && grep -c done notes.txt",
            "gh issue close 5; grep -c done notes.txt",
            "gh issue close 5 | grep -c done",
            # `-c` inside a later token is not the flag.
            "gh pr close fix-cache",
            "gh pr reopen fix-cache",
            "gh pr close 5 -R owner/some-cli",
        ],
    )
    def test_close_or_reopen_without_a_comment_allowed(self, isolated_home, current_repo_foo_bar, command):
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "allow"


class TestDiscussionComment:
    """`gh discussion comment` posts, edits, and deletes comments, and has no
    released form."""

    @pytest.mark.parametrize(
        "command",
        [
            "gh discussion comment 5 --body hi",
            "gh discussion comment 5 -R foo/bar --body-file /tmp/body.md",
            "gh discussion comment 5 --edit --body hi",
            "gh discussion comment 5 --delete",
            "gh discussion comment",
            "gh discussion -R other/repo comment 5 --body hi",
            "gh -R other/repo discussion comment 5 --body hi",
        ],
    )
    def test_discussion_comment_denied(self, isolated_home, current_repo_foo_bar, command):
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "deny"

    @pytest.mark.parametrize(
        "command",
        [
            "gh discussion list",
            "gh discussion view 5 --comments",
            "gh discussion list --search comment",
        ],
    )
    def test_discussion_reads_allowed(self, isolated_home, current_repo_foo_bar, command):
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "allow"


class TestIssueCommentRead:
    def test_read_printed_by_the_deny_is_allowed(self, isolated_home, current_repo_foo_bar):
        reason = run_hook_reason(
            RESPOND_PR_HOOK,
            bash_input("gh api repos/foo/bar/issues/5/comments"),
            cwd=current_repo_foo_bar,
        )
        assert reason is not None
        printed_read = "gh issue view <number> --comments"
        assert printed_read in reason
        command = printed_read.replace("<number>", "5")
        assert run_hook(RESPOND_PR_HOOK, bash_input(command), cwd=current_repo_foo_bar) == "allow"
