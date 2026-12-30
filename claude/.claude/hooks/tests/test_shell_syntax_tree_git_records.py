"""Tests for parse-git-command.py — the pure string -> records tokenizer
that require-worktree-for-git-writes.sh shells out to.

Record grammar (see the script's module docstring for the full spec, and
note the field separator is the ASCII Unit Separator, not a tab — bash's
`read` collapses consecutive tabs since tab is an IFS-whitespace character
regardless of what IFS is set to):
    CD<FS><target><FS><preceding-op><FS><in-group>
    GIT<FS><subcmd><FS><c-path><FS><c-status><FS><preceding-op><FS><in-group>
    SENTINEL<FS><reason>

`build_records()` is a pure string -> list-of-strings function with no I/O,
so most cases here call it directly (imported via importlib, since the
module's filename is not a valid Python identifier) rather than paying a
subprocess-spawn cost per case. A handful of TestCliContract cases still
shell out to pin the actual stdin-read / one-record-per-line-stdout / exit-
code contract that only a real subprocess invocation can verify.

The `TestGitRecords*` classes call the `git-records` projection of shell-syntax-tree.py,
which prints the same record grammar, on real shfmt. A test that runs shfmt skips
locally when shfmt is not installed and fails under GITHUB_ACTIONS.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys

import pytest
from helpers import HOOKS_DIR

from ._lib_sh_helpers import _run_lib_call
from ._shell_syntax_tree_runners import (
    SMOKE_COMMANDS,
    git_records,
    project_git_records,
    run_module,
    run_shfmt,
    shfmt_exit_note,
)
from ._shell_syntax_tree_runners import printed_record as printed

PARSER_PATH = HOOKS_DIR / "parse-git-command.py"

_spec = importlib.util.spec_from_file_location("parse_git_command", PARSER_PATH)
_parse_git_command = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_parse_git_command)

build_records = _parse_git_command.build_records
FIELD_SEP = _parse_git_command.FIELD_SEP


def rec(*fields: str) -> str:
    """Join fields with the parser's real field separator, so a future
    delimiter change can't silently desync the test expectations from the
    module under test."""
    return FIELD_SEP.join(fields)


def parse(command: str) -> list[str]:
    return build_records(command)


class TestPlainInvocations:
    def test_plain_write(self):
        assert parse("git commit -m foo") == [rec("GIT", "commit", "", "NONE", "START", "0")]

    def test_plain_read(self):
        assert parse("git status") == [rec("GIT", "status", "", "NONE", "START", "0")]

    def test_no_git_word_no_records(self):
        assert parse("ls -la") == []

    def test_dotgithub_path_not_a_git_invocation(self):
        assert parse("ls .github/workflows/") == []

    def test_dotgitignore_not_a_git_invocation(self):
        assert parse("cat .gitignore") == []


class TestCdThreading:
    def test_literal_cd_then_write(self):
        assert parse("cd /tmp/wt && git commit -m foo") == [
            rec("CD", "/tmp/wt", "START", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_sequential_cd(self):
        assert parse("cd /a && cd /b && git commit -m x") == [
            rec("CD", "/a", "START", "0"),
            rec("CD", "/b", "&&", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_write_before_cd_preserves_order(self):
        """The write appears in the record stream before the cd that
        follows it — order-preserving, since a real shell would run the
        write before the cd takes effect."""
        assert parse("git commit -m x && cd /worktree") == [
            rec("GIT", "commit", "", "NONE", "START", "0"),
            rec("CD", "/worktree", "&&", "0"),
        ]

    def test_bare_cd_no_arg_is_unresolved(self):
        assert parse("cd; git commit -m x") == [
            rec("CD", "", "START", "0"),
            rec("GIT", "commit", "", "NONE", ";", "0"),
        ]

    def test_cd_dash_is_unresolved(self):
        assert parse("cd -; git commit -m x") == [
            rec("CD", "", "START", "0"),
            rec("GIT", "commit", "", "NONE", ";", "0"),
        ]

    def test_cd_dollar_var_target_is_unresolved(self):
        assert parse('cd "$REPO" && git commit -m foo') == [
            rec("CD", "", "START", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_cd_tilde_target_is_unresolved(self):
        assert parse("cd ~/repo && git commit") == [
            rec("CD", "", "START", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_cd_glob_target_is_unresolved(self):
        assert parse("cd /tmp/wt-* && git commit") == [
            rec("CD", "", "START", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]


class TestGroupsAndSubstitution:
    def test_subshell_cd_marked_in_group(self):
        """The cd itself is in-group; the write after the closing paren is
        NOT in-group (it runs in the parent shell, at whatever cwd the
        parent shell had — the subshell's cd never escaped it)."""
        assert parse("(cd /tmp/wt) && git commit -m foo") == [
            rec("CD", "/tmp/wt", "START", "1"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_command_substitution_write_in_group(self):
        assert parse("$(git reset --hard)") == [rec("GIT", "reset", "", "NONE", "START", "1")]

    def test_backtick_substitution_write_in_group(self):
        assert parse("`git push`") == [rec("GIT", "push", "", "NONE", "START", "1")]

    def test_unbalanced_parens_sentinel(self):
        assert parse("(cd /tmp && git commit -m foo") == [rec("SENTINEL", "unbalanced group in command")]

    def test_unterminated_backtick_sentinel(self):
        assert parse("`git push") == [rec("SENTINEL", "unbalanced group in command")]


class TestQuotingAndHeredocs:
    def test_quoted_git_word_is_not_an_invocation(self):
        assert parse('echo "git subcommands are neat"') == []

    def test_single_quoted_git_word_is_not_an_invocation(self):
        assert parse("echo 'git push'") == []

    def test_bare_word_git_inside_echo_is_still_an_invocation(self):
        """Unlike a quoted argument, an unquoted `git` word after `echo`
        is indistinguishable from a real invocation at the token level —
        matches the existing all-words detection semantics."""
        assert parse("echo git commit") == [rec("GIT", "commit", "", "NONE", "START", "0")]

    def test_heredoc_body_mentioning_git_stripped(self):
        command = "cat <<EOF\nthis mentions git commit but is prose\nEOF"
        assert parse(command) == []

    def test_heredoc_dash_variant_strips_leading_tabs(self):
        command = "cat <<-EOF\n\t\tgit commit in the body\nEOF"
        assert parse(command) == []

    def test_heredoc_body_containing_delimiter_word_terminates_correctly(self):
        command = "cat <<EOF\ngit commit\nEOF\ngit status"
        assert parse(command) == [rec("GIT", "status", "", "NONE", "START", "0")]

    def test_unterminated_heredoc_sentinel(self):
        command = "cat <<EOF\ngit push"
        assert parse(command) == [rec("SENTINEL", "unterminated heredoc")]

    def test_quoted_heredoc_lookalike_does_not_suppress_real_write(self):
        """A `<<` inside an already-open quoted string (odd quote count
        before the match) is not a real heredoc redirection — the real
        write later in the command must still be detected."""
        command = 'echo "see <<EOF for setup" && git push'
        assert parse(command) == [rec("GIT", "push", "", "NONE", "&&", "0")]

    def test_unbalanced_quote_sentinel(self):
        assert parse('git commit -m "oops') == [
            rec("SENTINEL", "could not tokenize command (unbalanced quotes)")
        ]


class TestGlobalFlags:
    def test_dash_C_literal_path(self):
        assert parse("git -C /tmp/wt commit -m foo") == [
            rec("GIT", "commit", "/tmp/wt", "LITERAL", "START", "0")
        ]

    def test_dash_C_var_target_unresolved(self):
        assert parse('git -C "$VAR" reset --hard') == [
            rec("GIT", "reset", "", "UNRESOLVED", "START", "0")
        ]

    def test_multiple_dash_C_unresolved(self):
        assert parse("git -C /a -C /b commit") == [
            rec("GIT", "commit", "", "UNRESOLVED", "START", "0")
        ]

    def test_subcommand_level_dash_C_not_global(self):
        """`commit -C HEAD` is commit's own reuse-message flag, not the
        global working-dir flag — the global-flag scan starts fresh at
        the git token and stops as soon as it reaches the subcommand, so
        this must not be captured as a C-path at all."""
        assert parse("git commit -C HEAD") == [rec("GIT", "commit", "", "NONE", "START", "0")]

    def test_dash_c_inline_config_consumes_value(self):
        assert parse("git -c user.email=t@example.invalid log") == [rec("GIT", "log", "", "NONE", "START", "0")]

    def test_dash_dash_git_dir_consumes_value(self):
        assert parse("git --git-dir /tmp/.git log") == [rec("GIT", "log", "", "NONE", "START", "0")]

    def test_attr_source_separate_word_consumes_value(self):
        """`--attr-source <tree-ish>` takes its value as the next word; the
        tree-ish must not be read as the subcommand."""
        assert parse("git --attr-source HEAD commit -m x") == [
            rec("GIT", "commit", "", "NONE", "START", "0")
        ]

    def test_attr_source_before_dash_C_still_recognizes_C_target(self):
        assert parse("git --attr-source HEAD -C /some/path commit") == [
            rec("GIT", "commit", "/some/path", "LITERAL", "START", "0")
        ]

    def test_attr_source_single_word_form_skipped(self):
        assert parse("git --attr-source=HEAD commit -m x") == [
            rec("GIT", "commit", "", "NONE", "START", "0")
        ]

    def test_no_pager_flag_stripped(self):
        assert parse("git --no-pager log") == [rec("GIT", "log", "", "NONE", "START", "0")]

    def test_dash_C_alone_no_subcommand_is_sentinel(self):
        assert parse("git -C /tmp") == [rec("SENTINEL", "could not determine the git subcommand")]

    def test_global_flag_with_no_value_is_sentinel(self):
        assert parse("git -C") == [rec("SENTINEL", "could not determine the git subcommand")]

    def test_subcommand_containing_delimiter_byte_is_sentinel(self):
        """A subcommand token with an embedded field-separator byte would
        otherwise forge extra fields when the bash consumer re-splits the
        emitted record — reject rather than emit a corruptible record."""
        poisoned = "status" + FIELD_SEP + "CD" + FIELD_SEP + "/some/path"
        assert parse(f"git {poisoned}") == [rec("SENTINEL", "could not determine the git subcommand")]

    def test_subcommand_containing_embedded_newline_is_sentinel(self):
        """A subcommand token with an embedded newline would otherwise
        split one record into multiple physical lines when printed,
        letting the extra line(s) be parsed as a fabricated record."""
        assert parse('git "status\nCD\t/some/real/worktree\t;\t0"') == [
            rec("SENTINEL", "could not determine the git subcommand")
        ]

    def test_value_flag_set_matches_lib_sh_global_value_flags(self):
        """The parser keeps its own copy of the list, so a flag added to only one copy misreads a value as the subcommand."""
        printed_flags = _run_lib_call(
            'printf "%s\\n" "${_LIB_GIT_GLOBAL_VALUE_FLAGS[@]}"', dict(os.environ)
        )
        assert printed_flags.returncode == 0, printed_flags.stderr
        assert printed_flags.stdout.split(), "_LIB_GIT_GLOBAL_VALUE_FLAGS empty or undefined in _lib.sh"
        assert set(printed_flags.stdout.split()) == _parse_git_command.GIT_FLAGS_WITH_ARG


class TestGitVersionLiteral:
    """Only the exact token pair `git --version` is synthesized to the `version` subcommand.

    Every other flags-only shape yields the SENTINEL record."""

    def test_literal_is_the_version_subcommand(self):
        assert parse("git --version") == [rec("GIT", "version", "", "NONE", "START", "0")]

    def test_literal_piped_keeps_its_own_record(self):
        assert parse("git --version | head -1") == [rec("GIT", "version", "", "NONE", "START", "0")]

    def test_literal_chained_before_a_write_keeps_the_write_record(self):
        assert parse("git --version && git commit -m foo") == [
            rec("GIT", "version", "", "NONE", "START", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_literal_after_an_operator_carries_the_operator(self):
        assert parse("git status && git --version") == [
            rec("GIT", "status", "", "NONE", "START", "0"),
            rec("GIT", "version", "", "NONE", "&&", "0"),
        ]

    def test_literal_inside_a_group_is_marked_in_group(self):
        assert parse("(git --version)") == [rec("GIT", "version", "", "NONE", "START", "1")]

    # Characterizes a known gap documented in require-worktree-for-git-writes.sh:
    # the opener line's tail is dropped, so the write after it is never judged.
    def test_heredoc_opener_tail_is_dropped_so_the_literal_stays_read_only(self):
        assert parse("git --version <<X; git commit -m foo\nX") == [rec("GIT", "version", "", "NONE", "START", "0")]

    # Tokenization drops the quotes and collapses repeated spacing.
    @pytest.mark.parametrize("command", ['git "--version"', "git  --version"], ids=["quoted-flag", "double-space"])
    def test_tokenization_drops_the_quote_and_collapses_the_spacing(self, command):
        assert parse(command) == [rec("GIT", "version", "", "NONE", "START", "0")]

    # shlex treats a tab or CR as a separator, which the shell helper's single-space regex does not.
    # Pins parser tokenization only.
    @pytest.mark.parametrize("command", ["git\t--version", "git\r--version"], ids=["tab-separator", "cr-separator"])
    def test_tab_or_cr_between_the_tokens_is_still_the_version_subcommand(self, command):
        assert parse(command) == [rec("GIT", "version", "", "NONE", "START", "0")]

    # A substitution before the literal supplies a command word the parser cannot
    # see, so the literal is judged on its own tokens, the same exposure as a read
    # after an opaque substitution. A substitution after it supplies only an
    # argument, and the segment stays `version`.
    @pytest.mark.parametrize(
        "command",
        ["`echo env` git --version", "$(echo rm) git --version", "git --version $(echo foo)"],
        ids=["backtick-before", "dollar-paren-before", "dollar-paren-after"],
    )
    def test_substitution_around_the_literal_keeps_the_bare_version_record(self, command):
        assert parse(command) == [rec("GIT", "version", "", "NONE", "START", "0")]

    # A write inside a substitution beside the literal keeps its own in-group record.
    @pytest.mark.parametrize(
        "command",
        ["git --version $(git commit -m x)", "git --version `git commit -m x`"],
        ids=["dollar-paren-write-after", "backtick-write-after"],
    )
    def test_write_inside_a_substitution_beside_the_literal_keeps_its_in_group_record(self, command):
        assert parse(command) == [
            rec("GIT", "version", "", "NONE", "START", "0"),
            rec("GIT", "commit", "", "NONE", "START", "1"),
        ]

    # The parser drops a bare `$` token, so a stray `$` leaves the literal intact.
    @pytest.mark.parametrize(
        "command",
        ["git --version $", "$ git --version", "git $ --version"],
        ids=["stray-dollar-after", "stray-dollar-before", "stray-dollar-between"],
    )
    def test_stray_dollar_token_leaves_the_bare_version_record(self, command):
        assert parse(command) == [rec("GIT", "version", "", "NONE", "START", "0")]

    # Pins the parser result for the newline gap documented in require-worktree-for-git-writes.sh:
    # a newline does not split segments, so the second `git` is read as the subcommand.
    # The require-worktree hook denies that segment in the main checkout.
    def test_literal_then_newline_then_a_write_is_not_classified_version(self):
        assert parse("git --version\ngit commit -m foo") == [rec("GIT", "git", "", "NONE", "START", "0")]

    def test_config_flag_with_value_then_short_flag_keeps_the_fetch_subcommand(self):
        assert parse("git -c core.sshCommand=ssh -v fetch") == [rec("GIT", "fetch", "", "NONE", "START", "0")]

    def test_version_flag_before_a_write_subcommand_keeps_the_write_subcommand(self):
        assert parse("git --version reset --hard") == [rec("GIT", "reset", "", "NONE", "START", "0")]

    @pytest.mark.parametrize(
        "command",
        [
            "git",
            "git -v",
            "git --help",
            "git -c k=v --version",
            "git -C /tmp --version",
            "/x/git --version",
            "env git --version",
            "GIT_DIR=x git --version",
            "git --version --help",
        ],
        ids=[
            "bare-git",
            "short-version",
            "help",
            "config-flag-then-version",
            "dash-C-then-version",
            "path-qualified-git",
            "env-wrapper",
            "env-assignment-prefix",
            "version-then-help",
        ],
    )
    def test_flags_only_shape_other_than_the_literal_stays_sentinel(self, command):
        assert parse(command) == [rec("SENTINEL", "could not determine the git subcommand")]

    @pytest.mark.parametrize(
        ("command", "subcmd"),
        [
            ("git --version extra", "extra"),
            ("git --version ''", ""),
            ("git '' --version", ""),
            # The redirect rows are accepted false positives: the redirect token is read as the subcommand.
            ("git --version 2>&1", "2"),
            ("git --version > out", ">"),
        ],
        ids=[
            "version-with-extra-word",
            "version-then-empty-quote",
            "empty-quote-before-version",
            "version-with-fd-redirect",
            "version-with-output-redirect",
        ],
    )
    def test_shape_other_than_the_exact_pair_keeps_its_own_subcommand_not_version(self, command, subcmd):
        """These rows characterize the current fail-closed scan.

        The invariant they protect is that these shapes are not classified `version`.
        A later change that reads `--version` plus operands as the version query may delete them deliberately.
        """
        assert parse(command) == [rec("GIT", subcmd, "", "NONE", "START", "0")]


class TestWrappersAndChains:
    def test_time_wrapper_still_detected(self):
        """No wrapper allowlist is needed — any token equal to `git`
        anywhere in the segment counts, matching the existing all-words
        detection semantics this hook already relies on."""
        assert parse("time git commit -m x") == [rec("GIT", "commit", "", "NONE", "START", "0")]

    def test_sudo_prefix_still_detected(self):
        assert parse("sudo git commit -m x") == [rec("GIT", "commit", "", "NONE", "START", "0")]

    def test_env_prefix_still_detected(self):
        assert parse("env FOO=1 git commit -m foo") == [rec("GIT", "commit", "", "NONE", "START", "0")]

    def test_or_chain_marks_git_preceding_op(self):
        assert parse("cd /bad || git commit -m x") == [
            rec("CD", "/bad", "START", "0"),
            rec("GIT", "commit", "", "NONE", "||", "0"),
        ]

    def test_pipe_into_git_read(self):
        assert parse("git log --oneline | grep foo") == [rec("GIT", "log", "", "NONE", "START", "0")]

    def test_pipe_then_write(self):
        assert parse("git status | head && git commit -m x") == [
            rec("GIT", "status", "", "NONE", "START", "0"),
            rec("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_background_write(self):
        assert parse("git push &") == [rec("GIT", "push", "", "NONE", "START", "0")]

    def test_write_preceded_by_ampersand_marks_op(self):
        """`cd <worktree> & git push` — the cd is backgrounded (forks a
        subshell) and never changes the parent shell's cwd, so the write's
        preceding_op must carry `&` for the bash hook to treat it as
        unresolvable, symmetric to the existing `||` handling."""
        assert parse("cd /worktree & git push") == [
            rec("CD", "/worktree", "START", "0"),
            rec("GIT", "push", "", "NONE", "&", "0"),
        ]


class TestWorktreeBootstrap:
    def test_worktree_add_is_a_recognized_subcommand(self):
        """`worktree` itself is not judged read/write here — this parser
        only extracts it; the allowlist check happens in the bash hook."""
        assert parse("git worktree add .claude/worktrees/x -b x") == [
            rec("GIT", "worktree", "", "NONE", "START", "0")
        ]


class TestEmptyAndWhitespace:
    def test_empty_command(self):
        assert parse("") == []

    def test_whitespace_only_command(self):
        assert parse("   ") == []


class TestCliContract:
    """Subprocess-based: pins the actual CLI wire contract (stdin read,
    one-record-per-line stdout, exit code) that a direct `build_records()`
    call can't verify. Kept deliberately small — see module docstring."""

    def _run_cli(self, command: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(PARSER_PATH)],
            input=command,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_reads_stdin_and_exits_zero(self):
        result = self._run_cli("git status")
        assert result.returncode == 0
        assert result.stdout == rec("GIT", "status", "", "NONE", "START", "0") + "\n"

    def test_multiple_records_one_per_line(self):
        result = self._run_cli("cd /tmp/wt && git commit -m foo")
        lines = result.stdout.split("\n")
        assert lines[0] == rec("CD", "/tmp/wt", "START", "0")
        assert lines[1] == rec("GIT", "commit", "", "NONE", "&&", "0")

    def test_no_records_produces_empty_stdout(self):
        result = self._run_cli("ls -la")
        assert result.returncode == 0
        assert result.stdout == ""


class TestGitRecordsRootPos:
    """A tree whose root `File` has no `Pos` is what shfmt writes for input holding no token and no comment."""

    @pytest.mark.parametrize("command", ["", "   ", "\\\n"], ids=["empty", "blank", "continuation-only"])
    def test_input_with_no_token_exits_5_with_nothing_on_stdout(self, command):
        projected = project_git_records(command)
        assert (projected.returncode, projected.stdout) == (5, b""), projected.stderr

    def test_a_comment_only_command_has_a_root_pos_and_no_records(self):
        assert git_records("# git push") == []


class TestGitRecordsArraysAndLists:
    def test_an_array_literal_is_an_in_group_segment(self):
        assert git_records("c=(git push)") == [printed("GIT", "push", "", "NONE", "START", "1")]

    def test_a_for_word_list_is_a_segment_at_the_loop_statements_in_group(self):
        assert git_records("for c in git push; do :; done") == [printed("GIT", "push", "", "NONE", "START", "0")]

    def test_a_cd_in_a_word_list_threads_nothing(self):
        assert git_records("for d in cd /x; do :; done") == []

    def test_a_list_loop_and_cd_records_come_out_in_order_after_an_or(self):
        assert git_records("cd /x || for c in git push; do cd ..; done") == [
            printed("CD", "/x", "START", "0"),
            printed("GIT", "push", "", "NONE", "||", "0"),
            printed("CD", "", "||", "1"),
            printed("CD", "..", "||", "1"),
        ]

    def test_a_substitution_in_a_word_list_comes_before_the_lists_segment(self):
        assert git_records("for c in git push $(git fetch); do :; done") == [
            printed("GIT", "fetch", "", "NONE", "START", "1"),
            printed("GIT", "push", "", "NONE", "START", "0"),
        ]

    def test_a_substitution_in_an_array_comes_before_the_arrays_segment(self):
        assert git_records("c=(git push $(git fetch))") == [
            printed("GIT", "fetch", "", "NONE", "START", "1"),
            printed("GIT", "push", "", "NONE", "START", "1"),
        ]

    def test_a_select_word_list_reads_like_a_for_list(self):
        assert git_records("select c in git push; do :; done") == [printed("GIT", "push", "", "NONE", "START", "0")]


class TestGitRecordsGitWords:
    @pytest.mark.parametrize(
        "command",
        [
            "$HOME/bin/git push",
            "\\git push",
            "g\\it push",
            'gi""t push',
            '"git" push',
            "'git' push",
            '"$HOME"/bin/git push',
            "$(brew --prefix)/bin/git push",
        ],
        ids=[
            "home-variable-path",
            "backslash-first",
            "backslash-inside",
            "quote-split",
            "double-quoted",
            "single-quoted",
            "quoted-variable-path",
            "substitution-path",
        ],
    )
    def test_each_spelling_yields_a_push_record(self, command):
        assert git_records(command) == [printed("GIT", "push", "", "NONE", "START", "0")]

    @pytest.mark.parametrize(
        "command", ["command git push", "env X=1 git push", "xargs git push"], ids=["command", "env", "xargs"]
    )
    def test_each_wrapper_keeps_a_push_record(self, command):
        assert git_records(command) == [printed("GIT", "push", "", "NONE", "START", "0")]


class TestGitRecordsPlaceholders:
    """No expansion placeholder puts a field separator or a newline inside a record."""

    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ('git -C "$X" push', [printed("GIT", "push", "", "UNRESOLVED", "START", "0")]),
            ('git -C /a"$X" push', [printed("GIT", "push", "", "UNRESOLVED", "START", "0")]),
            ('cd /a"$X" && git push', [printed("CD", "", "START", "0"), printed("GIT", "push", "", "NONE", "&&", "0")]),
            ('git "$X" push', [printed("GIT", "$(expansion)", "", "NONE", "START", "0")]),
            ("git $X", [printed("GIT", "$(expansion)", "", "NONE", "START", "0")]),
        ],
        ids=["dash-C-variable", "dash-C-suffixed-variable", "cd-suffixed-variable", "quoted-subcommand", "subcommand"],
    )
    def test_the_records_hold_the_placeholder_or_an_unresolved_value(self, command, expected):
        assert git_records(command) == expected

    def test_a_git_path_held_in_a_variable_is_an_accepted_miss(self):
        assert git_records("GIT=/usr/bin/git; $GIT commit -m x") == []


class TestGitRecordsDelimitersAndOperators:
    def test_a_newline_inside_a_subcommand_word_is_a_sentinel(self):
        assert git_records('git "status\nCD"') == [printed("SENTINEL", "could not determine the git subcommand")]

    def test_a_newline_inside_a_cd_target_leaves_the_target_unresolved(self):
        assert git_records('cd "/a\nb"') == [printed("CD", "", "START", "0")]

    def test_a_sentinel_is_the_only_record_when_others_precede_it(self):
        assert git_records("cd /wt && git commit; git -C /x") == [
            printed("SENTINEL", "could not determine the git subcommand")
        ]

    def test_statements_take_the_separator_before_them(self):
        assert git_records("git fetch; git push\ngit status & git add .") == [
            printed("GIT", "fetch", "", "NONE", "START", "0"),
            printed("GIT", "push", "", "NONE", ";", "0"),
            printed("GIT", "status", "", "NONE", ";", "0"),
            printed("GIT", "add", "", "NONE", "&", "0"),
        ]

    def test_a_pipe_that_joins_stderr_reads_as_a_pipe(self):
        assert git_records("cat x |& git push") == [printed("GIT", "push", "", "NONE", "|", "0")]

    @pytest.mark.parametrize(
        ("command", "commit_operator"),
        [
            ("true || { git push; git commit; }", ";"),
            ("true || if git push; then git commit; fi", "||"),
            ("true || for i in 1; do git push; git commit; done", ";"),
        ],
        ids=["braces", "if", "for"],
    )
    def test_the_first_statement_of_each_nested_list_carries_the_compounds_operator(self, command, commit_operator):
        """A later statement of the same list reads `;`, although it too runs only when the left side fails."""
        assert git_records(command) == [
            printed("GIT", "push", "", "NONE", "||", "0"),
            printed("GIT", "commit", "", "NONE", commit_operator, "0"),
        ]


def _with_reversed_keys(value):
    """A copy of a JSON value with the keys of every object in reverse order."""
    if isinstance(value, dict):
        return {key: _with_reversed_keys(child) for key, child in reversed(value.items())}
    if isinstance(value, list):
        return [_with_reversed_keys(child) for child in value]
    return value


class TestGitRecordsKeyOrder:
    @pytest.mark.parametrize(
        "command",
        [
            "cd /wt && git commit -m x",
            "if true; then cd /wt; git push; fi; git commit -m x",
            "for i in 1; do cd /wt; git push; done",
            "case x in x) cd /wt; git push;; esac",
            "x=$(cd /a) git push $(git fetch) > $(git commit) < <(git pull)",
        ],
        ids=["and-list", "if", "loop", "case", "assignment-argument-and-redirect-substitutions"],
    )
    def test_reversing_the_key_order_of_every_object_changes_no_record(self, command):
        parsed = run_shfmt(command)
        assert parsed.returncode == 0, shfmt_exit_note(parsed)
        tree = json.loads(parsed.stdout)
        reversed_tree = _with_reversed_keys(tree)
        assert list(reversed_tree) != list(tree), "vacuous case: the key order did not change"

        as_written = run_module(parsed.stdout, "git-records")
        as_reversed = run_module(json.dumps(reversed_tree).encode("utf-8"), "git-records")

        assert as_written.returncode == 0, as_written.stderr
        assert as_written.stdout != b""
        assert (as_reversed.returncode, as_reversed.stdout) == (0, as_written.stdout), as_reversed.stderr


def _push_after_a_top_level_cd(connector: str) -> list[str]:
    return [printed("CD", "/wt", "START", "0"), printed("GIT", "push", "", "NONE", connector, "0")]


def _unthreaded_cd(operator: str = "START", target: str = "/wt") -> str:
    return printed("CD", target, operator, "1")


class TestGitRecordsInGroup:
    @pytest.mark.parametrize(
        "command",
        [
            "{ git push; }",
            "time git push",
            "! git push",
            "git push | cat",
            "cat | git push",
            "if git push; then :; fi",
            "if true; then git push; fi",
            "while git push; do :; done",
            "until git push; do :; done",
            "while true; do git push; done",
            "for i in 1; do git push; done",
            "select i in 1; do git push; done",
            "case x in x) git push;; esac",
        ],
    )
    def test_a_git_command_in_a_parent_shell_construct_keeps_in_group_0(self, command):
        pushes = [record for record in git_records(command) if record.startswith(printed("GIT", "push", ""))]
        assert len(pushes) == 1
        assert pushes[0].endswith(printed("", "0"))

    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("cd /wt", [printed("CD", "/wt", "START", "0")]),
            ("cd /wt && git push", _push_after_a_top_level_cd("&&")),
            ("cd /wt || git push", _push_after_a_top_level_cd("||")),
            ("cd /wt; git push", _push_after_a_top_level_cd(";")),
            ("cd /wt\ngit push", _push_after_a_top_level_cd(";")),
        ],
        ids=["alone", "leftmost-of-and", "leftmost-of-or", "before-a-semicolon", "before-a-newline"],
    )
    def test_a_top_level_or_leftmost_cd_threads(self, command, expected):
        assert git_records(command) == expected

    def test_a_cd_that_is_a_later_and_operand_threads_to_the_end_of_its_list(self):
        assert git_records("[ -d /wt ] && cd /wt && git push; git commit -m x") == [
            printed("CD", "/wt", "&&", "0"),
            printed("GIT", "push", "", "NONE", "&&", "0"),
            printed("CD", "", ";", "1"),
            printed("GIT", "commit", "", "NONE", ";", "0"),
        ]

    def test_a_cd_that_is_a_later_and_operand_stops_threading_at_the_lists_next_or(self):
        # `true` sits between the `cd` and the `||`, and `&& true` leaves the `||` below the list's root.
        assert git_records("true && cd /wt && true || { echo x; git push; } && true") == [
            printed("CD", "/wt", "&&", "0"),
            printed("CD", "", "||", "1"),
            printed("GIT", "push", "", "NONE", ";", "0"),
        ]

    def test_an_or_inside_a_group_leaves_a_later_and_operand_cd_threaded(self):
        assert git_records("true && cd /wt && { false || git push; }") == [
            printed("CD", "/wt", "&&", "0"),
            printed("GIT", "push", "", "NONE", "||", "0"),
            printed("CD", "", ";", "1"),
        ]

    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("true || cd /wt", [_unthreaded_cd("||")]),
            ("cd /wt | cat", [_unthreaded_cd()]),
            ("cat | cd /wt", [_unthreaded_cd("|")]),
            ("cd /wt &", [_unthreaded_cd()]),
            ("{ cd /wt; } &", [_unthreaded_cd()]),
            ("{ cd /wt; }", [_unthreaded_cd()]),
            ("time cd /wt", [_unthreaded_cd()]),
            ("! cd /wt", [_unthreaded_cd()]),
            ("if cd /wt; then :; fi", [_unthreaded_cd()]),
            ("if true; then cd /wt; fi", [_unthreaded_cd()]),
            ("if false; then :; elif cd /wt; then :; fi", [_unthreaded_cd()]),
            ("if false; then :; else cd /wt; fi", [_unthreaded_cd()]),
            ("case $(cd /wt) in x) :;; esac", [_unthreaded_cd()]),
            ("case x in x) cd /wt;; esac", [_unthreaded_cd()]),
        ],
        ids=[
            "right-of-or",
            "left-of-a-pipe",
            "right-of-a-pipe",
            "backgrounded",
            "nested-in-backgrounded-braces",
            "braces",
            "time",
            "negated",
            "if-condition",
            "if-body",
            "elif-condition",
            "else-body",
            "case-subject",
            "case-item",
        ],
    )
    def test_a_cd_that_bash_may_not_run_in_the_parent_shell_is_in_group_1(self, command, expected):
        assert git_records(command) == expected

    @pytest.mark.parametrize(
        "command",
        [
            "while cd /wt; do :; done",
            "while :; do cd /wt; done",
            "until cd /wt; do :; done",
            "until false; do cd /wt; done",
            "for i in 1; do cd /wt; done",
            "select i in 1; do cd /wt; done",
            "for ((;;)); do cd /wt; done",
        ],
        ids=["while-condition", "while-body", "until-condition", "until-body", "for-body", "select-body", "c-style-body"],
    )
    def test_a_loop_holding_a_cd_marks_the_cwd_before_its_first_record(self, command):
        assert git_records(command) == [_unthreaded_cd(target=""), _unthreaded_cd()]

    def test_a_loop_whose_body_ends_with_a_cd_marks_the_cwd_before_its_first_git_record(self):
        assert git_records("for i in 1 2; do git commit -qm x; cd /wt; done") == [
            _unthreaded_cd(target=""),
            printed("GIT", "commit", "", "NONE", "START", "0"),
            _unthreaded_cd(";"),
        ]

    def test_a_nested_loops_cd_marks_the_cwd_before_each_enclosing_loops_records(self):
        assert git_records("while git fetch; do for i in 1; do cd /wt; done; done") == [
            _unthreaded_cd(target=""),
            printed("GIT", "fetch", "", "NONE", "START", "0"),
            _unthreaded_cd(target=""),
            _unthreaded_cd(),
        ]

    def test_a_loop_without_a_cd_adds_no_cwd_record(self):
        assert git_records("for i in 1; do git push; done") == [printed("GIT", "push", "", "NONE", "START", "0")]

    @pytest.mark.parametrize(
        ("command", "target"),
        [
            ("FOO=x cd /wt", "/wt"),
            ("builtin cd /wt", ""),
            ("command cd /wt", ""),
            ("pushd /wt", ""),
            ("popd", ""),
        ],
        ids=["assignment-prefix", "builtin", "command", "pushd", "popd"],
    )
    def test_a_wrapped_or_stack_directory_change_is_in_group_1(self, command, target):
        assert git_records(command) == [_unthreaded_cd(target=target)]


SMOKE_GIT_RECORDS = {
    "heredoc-body-substitution": [],
    "heredoc-commit-message": [printed("GIT", "commit", "", "NONE", "START", "0")],
    "and-chain": [
        printed("GIT", "add", "", "NONE", "START", "0"),
        printed("GIT", "commit", "", "NONE", "&&", "0"),
        printed("GIT", "push", "", "NONE", "&&", "0"),
    ],
    "for-loop": [],
    "double-bracket-guard": [],
}


class TestGitRecordsSmokeCommands:
    def test_every_smoke_command_states_its_records(self):
        assert set(SMOKE_GIT_RECORDS) == set(SMOKE_COMMANDS)

    @pytest.mark.parametrize("smoke_id", SMOKE_COMMANDS)
    def test_each_realistic_command_exits_0_with_the_gated_git_commands(self, smoke_id):
        command, _ = SMOKE_COMMANDS[smoke_id]
        assert git_records(command) == SMOKE_GIT_RECORDS[smoke_id]
