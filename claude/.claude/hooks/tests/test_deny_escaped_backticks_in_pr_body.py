"""Tests for deny-escaped-backticks-in-pr-body.sh.

The hook blocks `gh pr create` and `gh pr edit` commands whose PR
body contains literal backslash-backtick sequences. It fails closed
on pseudo-file paths, unreadable body-source files, and a command the parse fails on.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess

import pytest
from helpers import (
    HEREDOC_BODY_WITH_GAP_APOSTROPHE,
    HOOKS_DIR,
    LARGE_MULTILINE_TAIL,
    assert_cap_engaged,
    bash_input,
    build_path_without,
    heredoc_substitution,
    run_hook,
    run_hook_reason,
)

from ._shell_parse_expectations import (
    CLEAN_COMMAND_TREE,
    FILE_WORKAROUND,
    GH_BODY_SOURCE_FLAGS,
    INVALID_BASH_CLAUSE,
    MAX_PARSE_BYTES,
    MODULE_OR_AWK_FAULT_CLAUSE,
    NO_COMMAND_WORDS_CLAUSE,
    NO_PYTHON3_OR_AWK_CLAUSE,
    NO_SHFMT_CLAUSE,
    NO_WORDS_SENTENCE,
    NOT_LINKED_CLAUSE,
    OVERSIZE_CLAUSE,
    PARSE_STEP_FAILED_CLAUSE,
    STDERR_MARKER,
    TOOL_FAULT_SENTENCE,
    TREE_LARGER_THAN_A_PIPE_BUFFER,
    TREE_WITH_AN_UNKNOWN_TYPE,
    TREE_WITHOUT_A_COMMAND,
    UNRECOGNIZED_TREE_CLAUSE,
    assert_unexpanded_path_reason,
    copy_lib_without_module,
    could_not_be_checked_lead,
    could_not_be_tokenized_lead,
    failing_parse_stage_setup,
    locale_that_counts_characters,
    no_command_words_lead,
    path_with_stub_shfmt,
    path_with_stub_shfmt_and_python3,
    path_without_python3_and_shfmt,
    path_without_shfmt,
    run_hook_reason_for_raw_payload,
    unlisted_status_clause,
)
from ._shell_syntax_tree_runners import MODULE_PATH
from .conftest import _real_timeout_is_gnu_coreutils, _write_conditional_sleep_shim

DENY_ESCAPED_BACKTICKS_HOOK = HOOKS_DIR / "deny-escaped-backticks-in-pr-body.sh"


class TestDenyEscapedBackticksInPrBody:
    def test_non_pr_command_is_allowed(self):
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input("git status")) == "allow"

    def test_gh_pr_view_is_allowed(self):
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input("gh pr view 5")) == "allow"

    def test_clean_body_is_allowed(self):
        cmd = "gh pr create --body 'clean body no escapes'"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "allow"

    def test_escaped_backtick_in_inline_body_is_denied(self):
        # The command string itself contains \` — this is the classic
        # heredoc-escape bug reproduced as an inline --body value.
        cmd = r"gh pr create --body 'body with \`escaped\` backticks'"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_escaped_backtick_in_gh_pr_edit_is_denied(self):
        cmd = r"gh pr edit 42 --body 'title \`code\` here'"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_escaped_backtick_in_body_file_is_denied(self, tmp_path):
        body_file = tmp_path / "body.md"
        body_file.write_text("## Summary\n\nUse `\\`grep\\`` to search.\n")
        cmd = f"gh pr create --body-file {body_file}"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_large_multiline_body_file_with_escaped_backtick_on_first_line_is_denied(self, tmp_path):
        """The escaped-backtick scan must see a match on the first line of a large
        multi-line body file."""
        body_file = tmp_path / "body.md"
        body_file.write_text("Use `\\`grep\\`` to search." + LARGE_MULTILINE_TAIL)
        cmd = f"gh pr create --body-file {body_file}"
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd))
        assert reason is not None
        assert "backslash-backtick" in reason

    def test_clean_body_file_is_allowed(self, tmp_path):
        body_file = tmp_path / "body.md"
        body_file.write_text("## Summary\n\nUse `grep` to search.\n")
        cmd = f"gh pr create --body-file {body_file}"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "allow"

    def test_body_file_pseudo_path_is_denied_fail_closed(self):
        cmd = "gh pr create --body-file /dev/stdin"
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd))
        assert reason is not None
        assert "pseudo-file path" in reason

    @pytest.mark.parametrize(
        "alias_path",
        ["//dev/fd/0", "/dev/./fd/0"],
        ids=["double-slash-dev-fd", "dot-segment-dev-fd"],
    )
    def test_body_file_alias_pseudo_file_spelling_denied(self, alias_path):
        """Alias spellings of /dev/fd/N slip past `_lib_is_pseudo_file_path`, so only the
        regular-file check denies them.
        A failure here once `_lib_is_pseudo_file_path` learns alias spellings means
        `_lib_is_pseudo_file_path`'s header in _lib.sh, this hook's Known-gaps pointer and the
        expected message must change together."""
        cmd = f"gh pr create --body-file {alias_path}"
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd))
        assert reason is not None
        assert "not a regular file" in reason

    def test_missing_body_file_is_denied_fail_closed(self):
        cmd = "gh pr create --body-file /nonexistent/path.md"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_body_file_device_file_is_denied_not_hung(self, tmp_path):
        """`--body-file /dev/zero` must deny without `cat` ever touching it:
        /dev/zero passes the `[ -r ]` readability check but is not a regular
        file, so the `[ -f ]` guard rejects it before the capped read. A `cat`
        shim records any invocation on the device and never reads it, so
        removing the guard fails the test (rather than hanging or being masked
        by the cat-kill deny)."""
        real_cat = shutil.which("cat")
        if not real_cat:
            pytest.skip("cat not found in PATH")
        stub_dir = tmp_path / "stub-bin-cat"
        stub_dir.mkdir()
        invocation_log = tmp_path / "cat-on-device.log"
        fake_cat = stub_dir / "cat"
        fake_cat.write_text(
            "#!/bin/bash\n"
            'if [ "$1" = /dev/zero ]; then\n'
            f"  echo invoked >> {shlex.quote(str(invocation_log))}\n"
            "  exit 0\n"
            "fi\n"
            f'exec {real_cat} "$@"\n'
        )
        fake_cat.chmod(0o755)
        env = {"PATH": f"{stub_dir}:{os.environ['PATH']}"}
        cmd = "gh pr create --body-file /dev/zero"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd), extra_env=env) == "deny"
        assert not invocation_log.exists(), "cat was invoked on the non-regular body source"

    def _clean_body_file_and_command(self, tmp_path):
        body_file = tmp_path / "body.md"
        body_file.write_text("clean body, no escapes\n")
        return body_file, f"gh pr create --body-file {body_file}"

    @pytest.mark.timing
    def test_body_file_cat_timeout_is_denied_fail_closed(self, tmp_path):
        """A `cat` of the body file killed by the 5s cap (exit 124) denies
        rather than allowing on unscanned content."""
        body_file, cmd = self._clean_body_file_and_command(tmp_path)

        real_cat = shutil.which("cat")
        if not real_cat:
            pytest.skip("cat not found in PATH")
        if not shutil.which("timeout") and not shutil.which("gtimeout"):
            pytest.skip("neither timeout(1) nor gtimeout(1) available — BSD/macOS without coreutils")

        stub_dir = tmp_path / "stub-bin-cat"
        stub_dir.mkdir()
        _write_conditional_sleep_shim(stub_dir, "cat", real_cat, f'[ "$1" = {shlex.quote(str(body_file))} ]')

        env = {"PATH": f"{stub_dir}:{os.environ['PATH']}"}
        with assert_cap_engaged(stub_dir, production_cap=5, command="cat"):
            reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd), extra_env=env)
        assert reason is not None and "killed (exit 124)" in reason, reason

    @pytest.mark.timing
    def test_body_file_cat_sigterm_immune_kill_is_denied(self, tmp_path):
        """A `cat` that ignores SIGTERM is SIGKILLed by the cap's `-k` grace
        (exit 137, not 124); that status denies too."""
        body_file, cmd = self._clean_body_file_and_command(tmp_path)

        real_cat = shutil.which("cat")
        if not real_cat:
            pytest.skip("cat not found in PATH")
        if not _real_timeout_is_gnu_coreutils():
            pytest.skip("scaled sub-second -k grace is truncated to 0 by a non-GNU timeout, so SIGKILL never fires")

        stub_dir = tmp_path / "stub-bin-cat"
        stub_dir.mkdir()
        _write_conditional_sleep_shim(
            stub_dir, "cat", real_cat, f'[ "$1" = {shlex.quote(str(body_file))} ]', sigterm_immune=True
        )

        env = {"PATH": f"{stub_dir}:{os.environ['PATH']}"}
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd), extra_env=env)
        assert reason is not None and "killed (exit 137)" in reason, reason
        # A parse-failure deny can carry this status too, but it prints no source path.
        assert str(body_file) in reason, reason

    def test_body_file_cat_nonzero_exit_is_denied(self, tmp_path):
        """A `cat` of the body file that exits 1 (a read error after the
        readability check) denies rather than allowing on empty content."""
        body_file, cmd = self._clean_body_file_and_command(tmp_path)
        real_cat = shutil.which("cat")
        if not real_cat:
            pytest.skip("cat not found in PATH")
        stub_dir = tmp_path / "stub-bin-cat"
        stub_dir.mkdir()
        _write_conditional_sleep_shim(
            stub_dir, "cat", real_cat, f'[ "$1" = {shlex.quote(str(body_file))} ]', exit_status=1
        )
        env = {"PATH": f"{stub_dir}:{os.environ['PATH']}"}
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd), extra_env=env)
        assert reason is not None and "(exit 1)" in reason, reason
        assert str(body_file) in reason, reason
        assert "killed" not in reason, reason

    def test_chained_command_with_escaped_backtick_is_denied(self):
        cmd = r"git status && gh pr edit 1 --body 'foo \`bar\`'"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_legitimate_shell_example_with_escaped_backtick_is_denied(self):
        # Even a \` inside a fenced shell code block is caught — the fix
        # is always to drop the backslash, not to carve out code blocks.
        cmd = r"gh pr create --body '## Notes\n```sh\nfoo \`bar\`\n```'"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_malformed_json_is_denied_fail_closed(self):
        result = subprocess.run(
            [str(DENY_ESCAPED_BACKTICKS_HOOK)],
            input=b"not json",
            capture_output=True,
            check=False,
        )
        payload = json.loads(result.stdout)
        assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"

    # ------------------------------------------------------------------ #
    # Quote-split and fail-closed status-2 regression                     #
    # ------------------------------------------------------------------ #

    def test_quoted_command_word_reaches_same_verdict_as_bare_form(self):
        """A quote-adjacent split (`"gh" pr create ...`) must reach the
        same deny verdict as the unquoted form — the gh-family matcher
        strips quote characters before word-walking, unlike a raw regex
        over unstripped $COMMAND."""
        cmd = "\"gh\" pr create --body 'body with \\`escaped\\` backticks'"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(cmd)) == "deny"

    def test_sed_absent_from_path_denies(self, tmp_path):
        """Status-2 propagation: the matcher could not determine whether
        this command invokes gh pr create/edit, and this gate's own
        documented fail-closed posture means an undetermined match denies
        rather than silently falling through to allow — even for a clean
        body with no backtick to trigger the content detector itself.
        Asserts the distinguishing reason text, not just the verdict, so
        this test cannot be satisfied by an ordinary backtick-match deny
        reaching "deny" for the wrong reason."""
        farm_dir = tmp_path / "path-without-sed"
        farm_dir.mkdir()
        restricted_path = build_path_without("sed", farm_dir)
        cmd = "gh pr create --body 'clean body no escapes'"
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input(cmd),
            extra_env={"PATH": restricted_path},
        )
        assert reason is not None
        assert "could not determine" in reason

    # ------------------------------------------------------------------ #
    # Parsing the command                                                 #
    # ------------------------------------------------------------------ #

    @pytest.mark.parametrize(
        "command_template",
        [
            "gh pr create --title {substitution} --body-file {body_file}",
            "git commit -m {substitution} && gh pr create --body-file {body_file}",
        ],
        ids=["flag-after-heredoc-value", "chained-after-heredoc-commit"],
    )
    def test_body_file_after_a_heredoc_value_is_scanned(self, tmp_path, command_template):
        """A body file named after a heredoc substitution is still read and scanned."""
        body_file = tmp_path / "body.md"
        body_file.write_text("## Summary\n\nUse `\\`grep\\`` to search.\n")
        command = command_template.format(
            substitution=heredoc_substitution(HEREDOC_BODY_WITH_GAP_APOSTROPHE),
            body_file=body_file,
        )
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command))
        assert reason is not None
        assert "literal backslash-backtick sequences" in reason

    def test_untokenizable_pr_command_denied(self, tmp_path):
        """shfmt rejects an unterminated quote, so the gate denies instead of skipping the
        --body-file that follows."""
        body_file = tmp_path / "body.md"
        body_file.write_text("clean body, no escapes\n")
        command = f'gh pr create --title "unterminated --body-file {body_file}'
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command))
        assert reason is not None
        assert could_not_be_tokenized_lead("gh pr") in reason

    def test_a_parse_that_finds_no_words_denies_pr_command(self, tmp_path):
        """A tree with no command is denied, not allowed as a command naming no body files."""
        body_file = tmp_path / "body.md"
        body_file.write_text("clean body, no escapes\n")
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=TREE_WITHOUT_A_COMMAND)
        command_text_marker = "distinctive-marker-text"
        command = f"gh pr create --title {command_text_marker} --body-file {body_file}"
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command), extra_env={"PATH": path})
        assert reason is not None
        assert no_command_words_lead("gh pr") in reason
        assert NO_COMMAND_WORDS_CLAUSE in reason
        assert NO_WORDS_SENTENCE in reason
        assert FILE_WORKAROUND not in reason
        assert TOOL_FAULT_SENTENCE not in reason
        assert command_text_marker not in reason
        assert str(body_file) not in reason

    @pytest.mark.parametrize(
        "command",
        ['gh pr view 12 --json title --jq ".title\n| ascii_downcase"', "ls"],
        ids=["gh-pr-view", "ls"],
    )
    def test_command_the_gate_does_not_parse_is_allowed_without_shfmt(self, tmp_path, command):
        """Scope guard: only gh pr create/edit reaches the parse."""
        decision = run_hook(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input(command),
            extra_env={"PATH": path_without_shfmt(tmp_path / "farm")},
        )
        assert decision == "allow"

    def test_shfmt_absent_denies_pr_command_with_the_stop_and_ask_wording(self, tmp_path):
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input("gh pr create --title Tidy --body 'clean body no escapes'"),
            extra_env={"PATH": path_without_shfmt(tmp_path / "farm")},
        )
        assert reason is not None
        assert could_not_be_checked_lead("gh pr") in reason
        assert NO_SHFMT_CLAUSE in reason
        assert TOOL_FAULT_SENTENCE in reason
        assert FILE_WORKAROUND not in reason

    @pytest.mark.parametrize(
        "command",
        [
            "gh pr create --title Tidy --body 'clean body no escapes'",
            'gh pr create --title Tidy --body "line one\nline two"',
        ],
        ids=["single-line", "multi-line"],
    )
    def test_python3_absent_denies_pr_command(self, tmp_path, command):
        farm_dir = tmp_path / "path-without-python3"
        farm_dir.mkdir()
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input(command),
            extra_env={"PATH": build_path_without("python3", farm_dir)},
        )
        assert reason is not None
        assert NO_PYTHON3_OR_AWK_CLAUSE in reason
        assert TOOL_FAULT_SENTENCE in reason
        assert FILE_WORKAROUND not in reason

    def test_a_machine_with_neither_python3_nor_shfmt_is_told_about_python3(self, tmp_path):
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input("gh pr create --title Tidy --body 'clean body no escapes'"),
            extra_env={"PATH": path_without_python3_and_shfmt(tmp_path / "farm")},
        )
        assert reason is not None
        assert NO_PYTHON3_OR_AWK_CLAUSE in reason
        assert NO_SHFMT_CLAUSE not in reason

    @pytest.mark.parametrize(
        ("shfmt_options", "clause"),
        [
            ({"tree": TREE_WITH_AN_UNKNOWN_TYPE}, UNRECOGNIZED_TREE_CLAUSE),
            ({"tree": CLEAN_COMMAND_TREE, "exit_status": 2}, PARSE_STEP_FAILED_CLAUSE),
        ],
        ids=["unrecognized-tree", "full-tree-then-nonzero-exit"],
    )
    def test_a_parse_step_failure_denies_with_its_cause(self, tmp_path, shfmt_options, clause):
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", **shfmt_options)
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input("gh pr create --title Tidy --body 'clean body no escapes'"),
            extra_env={"PATH": path},
        )
        assert reason is not None
        assert could_not_be_checked_lead("gh pr") in reason
        assert clause in reason
        assert TOOL_FAULT_SENTENCE in reason

    def test_a_parse_failure_reason_holds_neither_the_command_nor_shfmts_stderr(self, tmp_path):
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", stderr_line=STDERR_MARKER, exit_status=1)
        command_text_marker = "distinctive-marker-text"
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input(f"gh pr create --title {command_text_marker}"),
            extra_env={"PATH": path},
        )
        assert reason is not None
        assert INVALID_BASH_CLAUSE in reason
        assert command_text_marker not in reason
        assert STDERR_MARKER not in reason

    def test_a_python3_that_closes_the_pipe_early_denies_with_its_own_status(self, tmp_path):
        """The stub shfmt is still writing a tree larger than a pipe buffer when python3 exits, and python3's
        status still words the deny."""
        path = path_with_stub_shfmt_and_python3(tmp_path / "stubs", "exit 2", tree=TREE_LARGER_THAN_A_PIPE_BUFFER)
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input("gh pr create --title Tidy --body 'clean body no escapes'"),
            extra_env={"PATH": path},
        )
        assert reason is not None
        assert MODULE_OR_AWK_FAULT_CLAUSE in reason
        assert TOOL_FAULT_SENTENCE in reason

    def _hook_copy(self, tmp_path, *, module_source: str | None):
        """A copy of the gate and the files it sources, beside `module_source` as the projection module when given."""
        hooks_copy = tmp_path / "hooks-copy"
        copy_lib_without_module(hooks_copy)
        shutil.copy(DENY_ESCAPED_BACKTICKS_HOOK, hooks_copy / DENY_ESCAPED_BACKTICKS_HOOK.name)
        if module_source is not None:
            (hooks_copy / MODULE_PATH.name).write_text(module_source)
        return hooks_copy / DENY_ESCAPED_BACKTICKS_HOOK.name

    @pytest.mark.parametrize(
        ("failing_stage", "clause_of_the_stage_that_ran"),
        [("shfmt", INVALID_BASH_CLAUSE), ("python3", unlisted_status_clause(1)), ("module", unlisted_status_clause(1))],
        ids=["shfmt", "python3", "module"],
    )
    def test_a_gate_run_passes_on_no_stage_stderr(self, tmp_path, failing_stage, clause_of_the_stage_that_ran):
        path, module_source = failing_parse_stage_setup(failing_stage, tmp_path / "stubs")
        hook = DENY_ESCAPED_BACKTICKS_HOOK
        if module_source is not None:
            hook = self._hook_copy(tmp_path, module_source=module_source)

        result = subprocess.run(
            [str(hook)],
            input=json.dumps(bash_input("gh pr create --title Tidy --body clean")),
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": path},
            check=False,
        )

        hook_reply = json.loads(result.stdout)["hookSpecificOutput"]
        assert hook_reply["permissionDecision"] == "deny"
        assert clause_of_the_stage_that_ran in hook_reply["permissionDecisionReason"]
        assert STDERR_MARKER not in result.stdout
        assert STDERR_MARKER not in result.stderr

    @pytest.mark.parametrize(
        ("command_bytes", "expected_oversize"),
        [(MAX_PARSE_BYTES, False), (MAX_PARSE_BYTES + 1, True)],
        ids=["at-the-cap", "one-byte-over"],
    )
    def test_the_byte_cap_counts_the_payload_commands_bytes(self, request, tmp_path, command_bytes, expected_oversize):
        """The padding is two-byte characters, so a count of characters would put both commands under the cap."""
        if not expected_oversize:
            # The oversize deny comes ahead of shfmt, and pytest.param takes no usefixtures mark.
            request.getfixturevalue("real_shfmt")
        body_file = tmp_path / "body.md"
        body_file.write_text("clean body, no escapes\n")
        command_start = f"gh pr create --body-file {body_file} --title "
        padding_bytes = command_bytes - len(command_start.encode())
        command = command_start + "é" * (padding_bytes // 2) + "a" * (padding_bytes % 2)
        assert len(command.encode()) == command_bytes

        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input(command),
            extra_env={"LC_ALL": locale_that_counts_characters()},
        )

        if expected_oversize:
            assert reason is not None
            assert OVERSIZE_CLAUSE in reason
            assert FILE_WORKAROUND in reason
        else:
            assert reason is None

    def test_a_carriage_return_before_a_hash_denies_the_pr_command(self):
        """shfmt reads the carriage return as a blank, which would turn the flag and path into a comment."""
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK, bash_input("gh pr create --title x\r# --body-file /dirty.md")
        )
        assert reason is not None
        assert could_not_be_tokenized_lead("gh pr") in reason
        assert INVALID_BASH_CLAUSE in reason
        assert FILE_WORKAROUND in reason

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_raw_0xff_byte_in_a_body_file_path_reaches_the_parse_as_the_replacement_character(self):
        payload = json.dumps(bash_input("gh pr create -F /nonexistent/RAW/body.md")).encode().replace(b"RAW", b"\xff")

        reason = run_hook_reason_for_raw_payload(DENY_ESCAPED_BACKTICKS_HOOK, payload)

        premise = f"the premise is that jq writes U+FFFD in place of the raw byte; reason: {reason!r}"
        assert reason is not None, premise
        assert "references a body-source file at '/nonexistent/�/body.md'" in reason, premise
        assert INVALID_BASH_CLAUSE not in reason, premise

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_top_level_heredoc_body_file_dash_gets_the_pseudo_file_deny(self):
        """The parse passes a top-level heredoc, and the pseudo-file check still decides it."""
        command = "gh pr create --title t --body-file - <<'EOF'\nclean body\nEOF"
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command))
        assert reason is not None
        assert "pseudo-file path ('-')" in reason

    @pytest.mark.usefixtures("real_shfmt")
    def test_the_same_body_in_a_clean_file_is_allowed(self, tmp_path):
        body_file = tmp_path / "body.md"
        body_file.write_text("clean body\n")
        command = f"gh pr create --title t --body-file {body_file}"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command)) == "allow"

    @pytest.mark.usefixtures("real_shfmt")
    def test_an_attached_body_file_flag_is_not_read(self, tmp_path):
        """Pins this gate header's Known-gaps source-flag line: no path is read from an attached `-F`."""
        body_file = tmp_path / "body.md"
        body_file.write_text("Use \\`grep\\` to search.\n")
        spaced_reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK, bash_input(f"gh pr create --title t -F {body_file}")
        )
        assert spaced_reason is not None, "control: the gate reads the file after the spaced flag"
        assert "literal backslash-backtick sequences" in spaced_reason

        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(f"gh pr create --title t -F{body_file}")) == "allow"

    @pytest.mark.usefixtures("real_shfmt")
    @pytest.mark.parametrize(
        ("file_text", "expected_decision"),
        [("clean body, no escapes\n", "allow"), ("Use \\`grep\\` to search.\n", "deny")],
        ids=["clean-file", "escaped-backtick-in-file"],
    )
    def test_a_body_file_flag_on_a_continuation_line_is_read(self, tmp_path, file_text, expected_decision):
        body_file = tmp_path / "body.md"
        body_file.write_text(file_text)
        command = f"gh pr create --title t \\\n--body-file {body_file}"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command)) == expected_decision

    @pytest.mark.usefixtures("real_shfmt")
    @pytest.mark.parametrize(
        ("file_text", "expected_fragment"),
        [("clean body, no escapes\n", None), ("Use \\`grep\\` to search.\n", "literal backslash-backtick sequences")],
        ids=["clean-file", "escaped-backtick-in-file"],
    )
    def test_a_body_file_held_in_a_multiline_array_is_read(self, tmp_path, file_text, expected_fragment):
        body_file = tmp_path / "body.md"
        body_file.write_text(file_text)
        command = f'body_args=(\n  --body-file\n  {body_file}\n)\ngh pr create --title t "${{body_args[@]}}"'

        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command))

        if expected_fragment is None:
            assert reason is None
        else:
            assert reason is not None
            assert expected_fragment in reason

    @pytest.mark.usefixtures("real_shfmt")
    @pytest.mark.parametrize(
        "command",
        [
            'gh pr create --body-file "$BODY_FILE"',
            'gh pr create --body-file "/dev/fd/$fd"',
            'extra=(--body-file "$BODY_FILE"); gh pr create "${extra[@]}"',
        ],
        ids=["variable", "variable-in-pseudo-file-path", "compact-array"],
    )
    def test_a_body_file_path_held_in_a_variable_asks_for_a_literal_path(self, command):
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command))

        assert_unexpanded_path_reason(reason, "gh pr", GH_BODY_SOURCE_FLAGS)

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_compact_array_element_shaped_like_a_body_flag_is_read_as_a_path(self, tmp_path):
        """Pins a known over-deny: the array is passed to `grep`, and `needle` is still read as a body file."""
        command = 'grep_args=(-F needle); grep "${grep_args[@]}" notes.txt && gh pr create --body clean'

        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command), cwd=tmp_path)

        assert reason is not None
        assert "references a body-source file at 'needle'" in reason
        assert "Create the file before running the gh pr command" in reason

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_continuation_split_pr_command_skips_the_gate(self):
        """Pins a known gap: no line of the command holds `gh pr create`, so the gate exits before its parse."""
        unsplit_reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK, bash_input("gh pr create --body-file /dirty.md")
        )
        assert unsplit_reason is not None, "control: the gate is live for the unsplit command"
        assert "body-source file at '/dirty.md'" in unsplit_reason

        command = "gh \\\npr create --body-file /dirty.md"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command)) == "allow"

    @pytest.mark.usefixtures("real_shfmt")
    def test_a_nested_commands_flag_is_read_as_a_body_source(self, tmp_path):
        """Pins a known over-deny: the parse reads the words of a command inside a quoted substitution."""
        empty_directory = tmp_path / "empty"
        empty_directory.mkdir()
        reason = run_hook_reason(
            DENY_ESCAPED_BACKTICKS_HOOK,
            bash_input('gh pr create --body "$(grep -F foo notes.txt)"'),
            cwd=empty_directory,
        )
        assert reason is not None
        assert "references a body-source file at 'foo'" in reason

    def test_untokenizable_non_pr_command_allowed(self):
        """Scope guard: the parse runs only for a gh pr create/edit command, so an unbalanced
        quote in an unrelated command is not this gate's concern."""
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input('echo "unterminated')) == "allow"

    def test_heredoc_pr_body_with_quotes_and_apostrophes_allowed(self):
        """Over-deny guard: the dominant heredoc shape with a clean body parses, because the parse
        reads the body's apostrophe and quotes as heredoc text."""
        command = f"gh pr create --title Tidy --body {heredoc_substitution(HEREDOC_BODY_WITH_GAP_APOSTROPHE)}"
        assert run_hook(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command)) == "allow"

    @pytest.mark.parametrize(
        "heredoc_body",
        ["Plain body.", "It's a plain body."],
        ids=["without-apostrophe", "with-apostrophe"],
    )
    def test_create_then_pass_body_file_denied_with_and_without_apostrophe(self, tmp_path, heredoc_body):
        """A command that writes a new body file and passes it in the same call denies in both
        arms: the file does not exist yet at hook time, whatever the heredoc body holds."""
        body_file = tmp_path / "created-body.md"
        command = f"cat > {body_file} <<'EOF'\n{heredoc_body}\nEOF\ngh pr create --body-file {body_file}"
        reason = run_hook_reason(DENY_ESCAPED_BACKTICKS_HOOK, bash_input(command))
        assert reason is not None
        assert "references a body-source file at" in reason
        assert str(body_file) in reason

    @pytest.mark.parametrize(
        "command",
        [
            f"gh pr create --title Tidy --body {heredoc_substitution(HEREDOC_BODY_WITH_GAP_APOSTROPHE)}",
            "gh pr create --title Tidy --body 'clean body no escapes'",
        ],
        ids=["multi-line", "single-line"],
    )
    def test_module_not_linked_denies(self, tmp_path, command):
        """With the projection module missing from the hooks directory, every command the gate parses denies."""
        hook_copy = self._hook_copy(tmp_path, module_source=None)

        reason = run_hook_reason(hook_copy, bash_input(command))

        assert reason is not None
        assert NOT_LINKED_CLAUSE in reason
        assert TOOL_FAULT_SENTENCE in reason
        assert FILE_WORKAROUND not in reason
