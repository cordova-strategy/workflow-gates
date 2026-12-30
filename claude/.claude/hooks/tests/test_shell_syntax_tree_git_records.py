"""Tests for the `git-records` projection of shell-syntax-tree.py, which require-worktree-for-git-writes.sh reads.

The module docstring states the record grammar.
A case about classifying one command's words or encoding its record calls the module's functions on word lists.
Every other case runs real shfmt, and skips locally when shfmt is not installed and fails under GITHUB_ACTIONS.
"""
from __future__ import annotations

import json
import os

import pytest

from ._lib_sh_helpers import _LIB_SH, _run_lib_call, run_bash_after_sourcing
from ._shell_parse_expectations import NO_SUBCOMMAND
from ._shell_syntax_tree_runners import (
    SMOKE_COMMANDS,
    git_records,
    project_git_records,
    run_module,
    run_shfmt,
    shell_syntax_tree,
    shfmt_exit_note,
)
from ._shell_syntax_tree_runners import printed_record as printed


def records_for_words(words: list[str]) -> list[str]:
    """The records of one command's words, as the first command of a line and in no group."""
    records: list[str] = []
    shell_syntax_tree.emit_segment(words, "START", False, records)
    return records


def _lone_git(subcommand: str, c_path: str = "", c_status: str = "NONE") -> list[str]:
    return [printed("GIT", subcommand, c_path, c_status, "START", "0")]


_NO_SUBCOMMAND = [printed("SENTINEL", NO_SUBCOMMAND)]


class TestPlainInvocations:
    def test_plain_write(self):
        assert records_for_words(["git", "commit", "-m", "foo"]) == _lone_git("commit")

    def test_plain_read(self):
        assert records_for_words(["git", "status"]) == _lone_git("status")

    def test_no_git_word_no_records(self):
        assert records_for_words(["ls", "-la"]) == []

    def test_dotgithub_path_not_a_git_invocation(self):
        assert records_for_words(["ls", ".github/workflows/"]) == []

    def test_dotgitignore_not_a_git_invocation(self):
        assert records_for_words(["cat", ".gitignore"]) == []


class TestCdThreading:
    def test_literal_cd_then_write(self):
        assert git_records("cd /tmp/wt && git commit -m foo") == [
            printed("CD", "/tmp/wt", "START", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_sequential_cd(self):
        assert git_records("cd /a && cd /b && git commit -m x") == [
            printed("CD", "/a", "START", "0"),
            printed("CD", "/b", "&&", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
            printed("CD", "", ";", "1"),
        ]

    def test_write_before_cd_preserves_order(self):
        """The write appears in the record stream before the cd that
        follows it — order-preserving, since a real shell would run the
        write before the cd takes effect."""
        assert git_records("git commit -m x && cd /worktree") == [
            printed("GIT", "commit", "", "NONE", "START", "0"),
            printed("CD", "/worktree", "&&", "0"),
            printed("CD", "", ";", "1"),
        ]

    def test_bare_cd_no_arg_is_unresolved(self):
        assert git_records("cd; git commit -m x") == [
            printed("CD", "", "START", "0"),
            printed("GIT", "commit", "", "NONE", ";", "0"),
        ]

    def test_cd_dash_is_unresolved(self):
        assert git_records("cd -; git commit -m x") == [
            printed("CD", "", "START", "0"),
            printed("GIT", "commit", "", "NONE", ";", "0"),
        ]

    def test_cd_dollar_var_target_is_unresolved(self):
        assert git_records('cd "$REPO" && git commit -m foo') == [
            printed("CD", "", "START", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_cd_tilde_target_is_unresolved(self):
        assert git_records("cd ~/repo && git commit") == [
            printed("CD", "", "START", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_cd_glob_target_is_unresolved(self):
        assert git_records("cd /tmp/wt-* && git commit") == [
            printed("CD", "", "START", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]


class TestGroupsAndSubstitution:
    def test_subshell_cd_marked_in_group(self):
        """The cd itself is in-group; the write after the closing paren is
        NOT in-group (it runs in the parent shell, at whatever cwd the
        parent shell had — the subshell's cd never escaped it)."""
        assert git_records("(cd /tmp/wt) && git commit -m foo") == [
            printed("CD", "/tmp/wt", "START", "1"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_command_substitution_write_in_group(self):
        assert git_records("$(git reset --hard)") == [printed("GIT", "reset", "", "NONE", "START", "1")]

    def test_backtick_substitution_write_in_group(self):
        assert git_records("`git push`") == [printed("GIT", "push", "", "NONE", "START", "1")]


class TestCommandsBashCannotParse:
    """shfmt exits 1 on each, which the gate reports as parse status 3."""

    @pytest.mark.parametrize(
        "command",
        ["(cd /tmp && git commit -m foo", "`git push", "cat <<EOF\ngit push", 'git commit -m "oops'],
        ids=["unbalanced-parenthesis", "unterminated-backtick", "unterminated-heredoc", "unbalanced-quote"],
    )
    def test_shfmt_exits_1(self, command):
        parsed = run_shfmt(command)
        assert parsed.returncode == 1, shfmt_exit_note(parsed)


class TestQuotingAndHeredocs:
    def test_quoted_git_word_is_not_an_invocation(self):
        assert git_records('echo "git subcommands are neat"') == []

    def test_single_quoted_git_word_is_not_an_invocation(self):
        assert git_records("echo 'git push'") == []

    def test_bare_word_git_inside_echo_is_still_an_invocation(self):
        """Unlike a quoted argument, an unquoted `git` word after `echo`
        is indistinguishable from a real invocation among the words —
        matches the existing all-words detection semantics."""
        assert git_records("echo git commit") == [printed("GIT", "commit", "", "NONE", "START", "0")]

    def test_heredoc_body_mentioning_git_makes_no_record(self):
        command = "cat <<EOF\nthis mentions git commit but is prose\nEOF"
        assert git_records(command) == []

    def test_heredoc_dash_variant_strips_leading_tabs(self):
        command = "cat <<-EOF\n\t\tgit commit in the body\nEOF"
        assert git_records(command) == []

    def test_heredoc_body_containing_delimiter_word_terminates_correctly(self):
        command = "cat <<EOF\ngit commit\nEOF\ngit status"
        assert git_records(command) == [printed("GIT", "status", "", "NONE", ";", "0")]

    def test_quoted_heredoc_lookalike_does_not_suppress_real_write(self):
        """A `<<` inside a quoted string is not a heredoc redirection, so the write after it must still be detected."""
        command = 'echo "see <<EOF for setup" && git push'
        assert git_records(command) == [printed("GIT", "push", "", "NONE", "&&", "0")]


class TestGlobalFlags:
    def test_dash_C_literal_path(self):
        assert records_for_words(["git", "-C", "/tmp/wt", "commit", "-m", "foo"]) == _lone_git(
            "commit", "/tmp/wt", "LITERAL"
        )

    def test_dash_C_var_target_unresolved(self):
        words = ["git", "-C", "$VAR", "reset", "--hard"]
        assert records_for_words(words) == _lone_git("reset", c_status="UNRESOLVED")

    def test_multiple_dash_C_unresolved(self):
        words = ["git", "-C", "/a", "-C", "/b", "commit"]
        assert records_for_words(words) == _lone_git("commit", c_status="UNRESOLVED")

    def test_subcommand_level_dash_C_not_global(self):
        """`commit -C HEAD` is commit's own reuse-message flag, not the
        global working-dir flag — the global-flag scan starts fresh at
        the git token and stops as soon as it reaches the subcommand, so
        this must not be captured as a C-path at all."""
        assert records_for_words(["git", "commit", "-C", "HEAD"]) == _lone_git("commit")

    def test_dash_c_inline_config_consumes_value(self):
        assert records_for_words(["git", "-c", "user.email=t@example.invalid", "log"]) == _lone_git("log")

    def test_dash_dash_git_dir_consumes_value(self):
        assert records_for_words(["git", "--git-dir", "/tmp/.git", "log"]) == _lone_git("log")

    def test_attr_source_separate_word_consumes_value(self):
        """`--attr-source <tree-ish>` takes its value as the next word; the
        tree-ish must not be read as the subcommand."""
        assert records_for_words(["git", "--attr-source", "HEAD", "commit", "-m", "x"]) == _lone_git("commit")

    def test_attr_source_before_dash_C_still_recognizes_C_target(self):
        words = ["git", "--attr-source", "HEAD", "-C", "/some/path", "commit"]
        assert records_for_words(words) == _lone_git("commit", "/some/path", "LITERAL")

    def test_attr_source_single_word_form_skipped(self):
        assert records_for_words(["git", "--attr-source=HEAD", "commit", "-m", "x"]) == _lone_git("commit")

    def test_no_pager_flag_stripped(self):
        assert records_for_words(["git", "--no-pager", "log"]) == _lone_git("log")

    def test_dash_C_alone_no_subcommand_is_sentinel(self):
        assert records_for_words(["git", "-C", "/tmp"]) == _NO_SUBCOMMAND

    def test_global_flag_with_no_value_is_sentinel(self):
        assert records_for_words(["git", "-C"]) == _NO_SUBCOMMAND

    def test_subcommand_containing_delimiter_byte_is_sentinel(self):
        """A subcommand token with an embedded field-separator byte would
        otherwise forge extra fields when the bash consumer re-splits the
        emitted record — reject rather than emit a corruptible record."""
        poisoned = printed("status", "CD", "/some/path")
        assert records_for_words(["git", poisoned]) == _NO_SUBCOMMAND

    def test_subcommand_containing_embedded_newline_is_sentinel(self):
        """A subcommand token with an embedded newline would otherwise
        split one record into multiple physical lines when printed,
        letting the extra line(s) be parsed as a fabricated record."""
        assert records_for_words(["git", "status\nCD\t/some/real/worktree\t;\t0"]) == _NO_SUBCOMMAND

    def test_value_flag_set_matches_lib_sh_global_value_flags(self):
        """The module keeps its own copy of the list, so a flag added to only one copy misreads a value as the subcommand."""
        printed_flags = _run_lib_call(
            'printf "%s\\n" "${_LIB_GIT_GLOBAL_VALUE_FLAGS[@]}"', dict(os.environ)
        )
        assert printed_flags.returncode == 0, printed_flags.stderr
        assert printed_flags.stdout.split(), "_LIB_GIT_GLOBAL_VALUE_FLAGS empty or undefined in _lib.sh"
        assert set(printed_flags.stdout.split()) == shell_syntax_tree.GIT_FLAGS_WITH_ARG


class TestGitVersionLiteral:
    """Only the exact word pair `git --version` is synthesized to the `version` subcommand.

    Every other flags-only shape yields the SENTINEL record."""

    def test_literal_is_the_version_subcommand(self):
        assert git_records("git --version") == [printed("GIT", "version", "", "NONE", "START", "0")]

    def test_literal_piped_keeps_its_own_record(self):
        assert git_records("git --version | head -1") == [printed("GIT", "version", "", "NONE", "START", "0")]

    def test_literal_chained_before_a_write_keeps_the_write_record(self):
        assert git_records("git --version && git commit -m foo") == [
            printed("GIT", "version", "", "NONE", "START", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_literal_after_an_operator_carries_the_operator(self):
        assert git_records("git status && git --version") == [
            printed("GIT", "status", "", "NONE", "START", "0"),
            printed("GIT", "version", "", "NONE", "&&", "0"),
        ]

    def test_literal_inside_a_group_is_marked_in_group(self):
        assert git_records("(git --version)") == [printed("GIT", "version", "", "NONE", "START", "1")]

    def test_a_write_after_a_heredoc_opener_on_the_same_line_keeps_its_record(self):
        assert git_records("git --version <<X; git commit -m foo\nX") == [
            printed("GIT", "version", "", "NONE", "START", "0"),
            printed("GIT", "commit", "", "NONE", ";", "0"),
        ]

    # An assignment prefix and a redirect are not words, so the pair stays exact beside them.
    @pytest.mark.parametrize(
        "command",
        [
            'git "--version"',
            "git  --version",
            "git\t--version",
            "GIT_DIR=x git --version",
            "git --version 2>&1",
            "git --version > out",
        ],
        ids=["quoted-flag", "double-space", "tab-separator", "assignment-prefix", "fd-redirect", "output-redirect"],
    )
    def test_spelling_that_leaves_the_exact_pair_is_the_version_subcommand(self, command):
        assert git_records(command) == [printed("GIT", "version", "", "NONE", "START", "0")]

    def test_a_carriage_return_between_the_words_fails_the_parse_with_status_3(self):
        parsed = run_bash_after_sourcing(
            _LIB_SH, '_lib_shell_parse "$1" git-records', "git\r--version", env=dict(os.environ)
        )
        assert (parsed.returncode, parsed.stdout) == (3, ""), parsed.stderr

    # A substitution or a stray `$` is a word, so the command is no longer exactly the pair.
    @pytest.mark.parametrize(
        ("command", "records"),
        [
            ("`echo env` git --version", _NO_SUBCOMMAND),
            ("$(echo rm) git --version", _NO_SUBCOMMAND),
            ("$ git --version", _NO_SUBCOMMAND),
            ("git --version $(echo foo)", _lone_git("$(expansion)")),
            ("git --version $", _lone_git("$")),
            ("git $ --version", _lone_git("$")),
        ],
        ids=[
            "backtick-before",
            "dollar-paren-before",
            "stray-dollar-before",
            "dollar-paren-after",
            "stray-dollar-after",
            "stray-dollar-between",
        ],
    )
    def test_an_extra_word_beside_the_pair_is_not_classified_version(self, command, records):
        assert git_records(command) == records

    # A write inside a substitution beside the pair keeps its own in-group record, ahead of the outer command's.
    @pytest.mark.parametrize(
        "command",
        ["git --version $(git commit -m x)", "git --version `git commit -m x`"],
        ids=["dollar-paren-write-after", "backtick-write-after"],
    )
    def test_write_inside_a_substitution_beside_the_literal_keeps_its_in_group_record(self, command):
        assert git_records(command) == [
            printed("GIT", "commit", "", "NONE", "START", "1"),
            printed("GIT", "$(expansion)", "", "NONE", "START", "0"),
        ]

    def test_literal_then_newline_then_a_write_keeps_both_records(self):
        assert git_records("git --version\ngit commit -m foo") == [
            printed("GIT", "version", "", "NONE", "START", "0"),
            printed("GIT", "commit", "", "NONE", ";", "0"),
        ]

    def test_config_flag_with_value_then_short_flag_keeps_the_fetch_subcommand(self):
        assert records_for_words(["git", "-c", "core.sshCommand=ssh", "-v", "fetch"]) == _lone_git("fetch")

    def test_version_flag_before_a_write_subcommand_keeps_the_write_subcommand(self):
        assert records_for_words(["git", "--version", "reset", "--hard"]) == _lone_git("reset")

    @pytest.mark.parametrize(
        "words",
        [
            ["git"],
            ["git", "-v"],
            ["git", "--help"],
            ["git", "-c", "k=v", "--version"],
            ["git", "-C", "/tmp", "--version"],
            ["/x/git", "--version"],
            ["env", "git", "--version"],
            ["git", "--version", "--help"],
        ],
        ids=[
            "bare-git",
            "short-version",
            "help",
            "config-flag-then-version",
            "dash-C-then-version",
            "path-qualified-git",
            "env-wrapper",
            "version-then-help",
        ],
    )
    def test_flags_only_shape_other_than_the_literal_stays_sentinel(self, words):
        assert records_for_words(words) == _NO_SUBCOMMAND

    @pytest.mark.parametrize(
        ("command", "subcmd"),
        [("git --version extra", "extra"), ("git --version ''", ""), ("git '' --version", "")],
        ids=["version-with-extra-word", "version-then-empty-quote", "empty-quote-before-version"],
    )
    def test_shape_other_than_the_exact_pair_keeps_its_own_subcommand_not_version(self, command, subcmd):
        """These rows characterize the current fail-closed scan.

        The invariant they protect is that these shapes are not classified `version`.
        A later change that reads `--version` plus operands as the version query may delete them deliberately.
        """
        assert git_records(command) == _lone_git(subcmd)


class TestWrappersAndChains:
    def test_time_wrapper_still_detected(self):
        """No wrapper allowlist is needed — any word equal to `git`
        anywhere in the command counts, matching the existing all-words
        detection semantics this hook already relies on."""
        assert git_records("time git commit -m x") == [printed("GIT", "commit", "", "NONE", "START", "0")]

    def test_sudo_prefix_still_detected(self):
        assert records_for_words(["sudo", "git", "commit", "-m", "x"]) == _lone_git("commit")

    def test_env_prefix_still_detected(self):
        assert records_for_words(["env", "FOO=1", "git", "commit", "-m", "foo"]) == _lone_git("commit")

    def test_or_chain_marks_git_preceding_op(self):
        assert git_records("cd /bad || git commit -m x") == [
            printed("CD", "/bad", "START", "0"),
            printed("GIT", "commit", "", "NONE", "||", "0"),
        ]

    def test_pipe_into_git_read(self):
        assert git_records("git log --oneline | grep foo") == [printed("GIT", "log", "", "NONE", "START", "0")]

    def test_pipe_then_write(self):
        assert git_records("git status | head && git commit -m x") == [
            printed("GIT", "status", "", "NONE", "START", "0"),
            printed("GIT", "commit", "", "NONE", "&&", "0"),
        ]

    def test_background_write(self):
        assert git_records("git push &") == [printed("GIT", "push", "", "NONE", "START", "0")]

    def test_write_preceded_by_ampersand_marks_op(self):
        """`cd <worktree> & git push` — the cd is backgrounded (forks a
        subshell) and never changes the parent shell's cwd, so the write's
        preceding_op must carry `&` for the bash hook to treat it as
        unresolvable, symmetric to the existing `||` handling."""
        assert git_records("cd /worktree & git push") == [
            printed("CD", "/worktree", "START", "1"),
            printed("GIT", "push", "", "NONE", "&", "0"),
        ]


class TestWorktreeBootstrap:
    def test_worktree_add_is_a_recognized_subcommand(self):
        """`worktree` itself is not judged read/write here — the projection
        only extracts it; the allowlist check happens in the bash hook."""
        assert records_for_words(["git", "worktree", "add", ".claude/worktrees/x", "-b", "x"]) == _lone_git("worktree")


class TestCliContract:
    """The bytes the module writes: each record ends with a newline, and no record means no byte."""

    def test_reads_stdin_and_exits_zero(self):
        projected = project_git_records("git status")
        assert projected.returncode == 0, projected.stderr
        assert projected.stdout == (printed("GIT", "status", "", "NONE", "START", "0") + "\n").encode()

    def test_multiple_records_one_per_line(self):
        projected = project_git_records("cd /tmp/wt && git commit -m foo")
        lines = projected.stdout.decode().split("\n")
        assert lines == [printed("CD", "/tmp/wt", "START", "0"), printed("GIT", "commit", "", "NONE", "&&", "0"), ""]

    def test_no_records_produces_empty_stdout(self):
        projected = project_git_records("ls -la")
        assert (projected.returncode, projected.stdout) == (0, b""), projected.stderr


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
        assert git_records('git "status\nCD"') == _NO_SUBCOMMAND

    def test_a_newline_inside_a_cd_target_leaves_the_target_unresolved(self):
        assert git_records('cd "/a\nb"') == [printed("CD", "", "START", "0")]

    def test_a_sentinel_is_the_only_record_when_others_precede_it(self):
        assert git_records("cd /wt && git commit; git -C /x") == _NO_SUBCOMMAND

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


def _commit_after_cd(target: str, cd_op: str, commit_op: str) -> list[str]:
    return [printed("CD", target, cd_op, "0"), printed("GIT", "commit", "", "NONE", commit_op, "0")]


class TestGitRecordsStatementSeparation:
    """Commands whose verdict turns on how the tree separates statements, words, redirects and comments."""

    @pytest.mark.parametrize(
        ("command", "records"),
        [
            ("cd /main && \\\ngit commit -m x", _commit_after_cd("/main", "START", "&&")),
            ("git -C \\\n/wt \\\ncommit -m x", _lone_git("commit", "/wt", "LITERAL")),
            ("git status # x; git push", _lone_git("status")),
            ("declare -A m=([vcs]=git [forge]=gh)", [printed("GIT", "gh", "", "NONE", "START", "1")]),
            (
                "true && cd /wt && true || { echo x; git commit -m x; } && true",
                [
                    printed("CD", "/wt", "&&", "0"),
                    printed("CD", "", "||", "1"),
                    printed("GIT", "commit", "", "NONE", ";", "0"),
                ],
            ),
            ("cd /wt extra || {\n echo x\n git commit -m x\n}", _commit_after_cd("/wt", "START", ";")),
            ("cd /wt >/nonexistent/x || {\n echo x\n git commit -m x\n}", _commit_after_cd("/wt", "START", ";")),
            ("# note\ncd /wt && git commit -m x", _commit_after_cd("/wt", "START", "&&")),
            ("# note\ncd /main && git commit -m x", _commit_after_cd("/main", "START", "&&")),
            ("echo x\ncd /wt && git commit -m x", _commit_after_cd("/wt", ";", "&&")),
            ("echo x\ncd /main && git commit -m x", _commit_after_cd("/main", ";", "&&")),
            ("cd /wt || true\ngit commit -m x", _commit_after_cd("/wt", "START", ";")),
            ("cd /wt || {\n echo\n git commit -m x\n}", _commit_after_cd("/wt", "START", ";")),
            (">/dev/null cd /wt && git commit -m x", _commit_after_cd("/wt", "START", "&&")),
            (">/dev/null cd /main && git commit -m x", _commit_after_cd("/main", "START", "&&")),
            (
                "true && cd /wt || true && git commit -m x",
                [
                    printed("CD", "/wt", "&&", "0"),
                    printed("CD", "", "||", "1"),
                    printed("GIT", "commit", "", "NONE", "&&", "0"),
                ],
            ),
            (
                "git status\ngit commit -m x",
                [printed("GIT", "status", "", "NONE", "START", "0"), printed("GIT", "commit", "", "NONE", ";", "0")],
            ),
            ("cat <<EOF > /dev/null; git commit -m x\nbody\nEOF", [printed("GIT", "commit", "", "NONE", ";", "0")]),
        ],
        ids=[
            "continuation-after-and",
            "continuations-inside-dash-C",
            "inline-comment",
            "keyed-array-naming-git",
            "or-after-a-later-and-operand-cd",
            "cd-with-an-extra-word",
            "cd-with-a-failing-redirect",
            "comment-line-before-cd-worktree",
            "comment-line-before-cd-main",
            "line-before-cd-worktree",
            "line-before-cd-main",
            "newline-after-an-or",
            "block-right-of-an-or",
            "leading-redirect-cd-worktree",
            "leading-redirect-cd-main",
            "or-between-and-operands",
            "newline-after-a-read",
            "write-after-a-heredoc-opener",
        ],
    )
    def test_each_command_yields_its_records(self, command, records):
        assert git_records(command) == records

    @pytest.mark.parametrize(
        "command",
        ["git status; cat <<EOF\nrun foo \\\n$ARGS\nEOF", "git status; echo @(\\\n)"],
        ids=["heredoc-continuation-before-an-expansion", "continuation-only-extglob"],
    )
    def test_an_empty_literal_exits_5_with_nothing_on_stdout(self, command):
        projected = project_git_records(command)
        assert (projected.returncode, projected.stdout) == (5, b""), projected.stderr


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
