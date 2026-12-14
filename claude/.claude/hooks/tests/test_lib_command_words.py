"""Unit tests for _lib.sh's shell parse path.

They cover _lib_shell_parse, _lib_command_words and the extractors built on it (_lib_gh_body_source_paths and
_lib_git_commit_message_source_paths), and the helpers that word a failure (_lib_shell_parse_failure_clause,
_lib_shell_parse_deny_tail, _lib_command_words_deny_reason and _lib_shell_syntax_tree_path).

A case that runs real shfmt skips locally when shfmt is not installed and fails under GITHUB_ACTIONS.
The module's own word cases are in test_shell_syntax_tree_words.py.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import (
    REPO_ROOT,
    assert_cap_engaged,
    build_path_without,
    fake_bin_dir,
    fake_python3,
    heading_texts,
    installed_locale_where,
    normalize_heading,
    production_shfmt_argv,
    scaled_shim_sleep,
    skip_without_timeout_binary,
    write_prewarmed_stub,
    write_scaled_timeout_shim,
)

from ._lib_sh_helpers import _LIB_SH, _run_lib_call
from ._shell_parse_expectations import (
    CLEAN_COMMAND_TREE,
    CLEAN_COMMAND_TREE_WORDS,
    DRAIN_STDIN,
    FILE_WORKAROUND,
    INVALID_BASH_CLAUSE,
    LIB_AND_CONFIG_FILE_NAMES,
    MAX_PARSE_BYTES,
    MODULE_OR_AWK_FAULT_CLAUSE,
    NO_COMMAND_WORDS_CLAUSE,
    NO_PYTHON3_OR_AWK_CLAUSE,
    NO_SHFMT_CLAUSE,
    NO_WORDS_SENTENCE,
    NOT_LINKED_CLAUSE,
    OVERSIZE_CLAUSE,
    PARSE_STEP_FAILED_CLAUSE,
    PRINTED_EXPANSION_PLACEHOLDER,
    PROBE_MISMATCH_CLAUSE,
    STDERR_MARKER,
    TOOL_FAULT_SENTENCE,
    TREE_LARGER_THAN_A_PIPE_BUFFER,
    TREE_WITH_AN_UNKNOWN_TYPE,
    TREE_WITHOUT_A_COMMAND,
    UNRECOGNIZED_TREE_CLAUSE,
    VALID_BASH_SENTENCE,
    cap_kill_clause,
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
    unlisted_status_clause,
)
from ._shell_syntax_tree_runners import (
    FLAG_WORD,
    HIDDEN,
    MODULE_PATH,
    PATH_WORD,
    RENAMED_FLAG,
    SHOWN,
    UNGUARDED_DIVERGENCE_MEMBERS,
    call_expr,
    file_tree,
    holds_flag_and_path,
    position,
    stmt,
    tree_json,
    words_output,
)
from .test_bash_floor import HOOKS_DOC_GATE_DEADLOCK_RECOVERY

_NO_WORDS_STATUS = 4

_SINGLE_LINE_BODY_COMMAND = "gh pr create --body-file /x"
_MULTILINE_BODY_COMMAND = 'gh pr create --title "a\nb" --body-file /x'

_EXTRACTORS = ["_lib_gh_body_source_paths", "_lib_git_commit_message_source_paths"]

_CAP_KILL_STATUSES = (124, 137, 143)


def _run_lib_script_on_command(
    script: str,
    command: str | bytes,
    tmp_path: Path,
    env: dict | None = None,
    lib_path: Path = _LIB_SH,
) -> subprocess.CompletedProcess:
    """Run `script` after sourcing lib_path, with the command text in the shell variable `command`.

    The command travels through a file, not the `bash -c` string, because a single
    argv or environment string is capped at 128 KiB on Linux.
    """
    command_file = tmp_path / "command.txt"
    command_file.write_bytes(command if isinstance(command, bytes) else command.encode("utf-8"))
    harness = f'. {shlex.quote(str(lib_path))}; command="$(cat {shlex.quote(str(command_file))})"; {script}'
    return subprocess.run(
        ["bash", "-c", harness],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        env=dict(os.environ) if env is None else env,
    )


def _run_lib_helper_on_command(
    call_prefix: str,
    command: str | bytes,
    tmp_path: Path,
    env: dict | None = None,
    lib_path: Path = _LIB_SH,
) -> subprocess.CompletedProcess:
    """Run `call_prefix "<command>"` after sourcing lib_path."""
    return _run_lib_script_on_command(f'{call_prefix} "$command"', command, tmp_path, env=env, lib_path=lib_path)


def _env_with_path(path: str, **extra: str) -> dict:
    return {**os.environ, "PATH": path, **extra}


def _env_with_python3_stub(tmp_path: Path, stub_body: str) -> dict:
    """The environment with a `python3` shell stub first on PATH."""
    return _env_with_path(fake_python3(fake_bin_dir(tmp_path, "python3"), f"#!/bin/bash\n{stub_body}\n"))


def _printed_by(call: str, lib_path: Path = _LIB_SH) -> str:
    """What `call` prints after sourcing lib_path, for a call that takes no command text."""
    result = subprocess.run(
        ["bash", "-c", f". {shlex.quote(str(lib_path))}; {call}"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _deny_reason(status: int, lib_path: Path = _LIB_SH) -> str:
    return _printed_by(f"_lib_command_words_deny_reason 'git commit' '-F' {status}", lib_path)


def _failure_clause(status: int, lib_path: Path = _LIB_SH) -> str:
    return _printed_by(f"_lib_shell_parse_failure_clause {status}", lib_path)


def _deny_tail(status: int, workaround: str, lib_path: Path = _LIB_SH) -> str:
    return _printed_by(f"_lib_shell_parse_deny_tail {status} {workaround}", lib_path)


# --- _lib_command_words and the extractors, with real shfmt -------------

# Each command holds the path `/late` beside a quoting, comment or heredoc shape that a quote-blind reader misreads.
_PATH_BESIDE_A_MISREADABLE_SHAPE = {
    "inner-quotes-in-a-substitution": 'gh pr create --title "$(echo "it\'s")" --body-file /late',
    "ansi-c-escaped-apostrophe": "gh pr create -t $'it\\'s' --body-file /late",
    "inline-comment-with-an-unbalanced-quote": "gh pr create --body-file /late  # don't amend\n",
    "closing-quote-on-a-hash-line": 'gh pr create -t "Fix parser\n\n#123" --body-file /late\n',
    "quoted-heredoc-opener-mention": 'echo "see <<WORD in text"\ngh pr create --body-file /late\nWORD\n',
    "heredoc-opener-in-a-comment-line": "# create it via <<EOF\ngh pr create --body-file /late\nEOF",
    "arithmetic-shift": "echo $((1<<3))\ngh pr create --body-file /late\n3",
    "hash-line-inside-a-quoted-value": 'gh pr create --title "x\n# " --body-file /late --title "z\nfinal"',
    "apostrophes-in-two-comments": "tool-a  # don't amend\ngh pr create --body-file /late  # it's ready",
}


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command", _PATH_BESIDE_A_MISREADABLE_SHAPE.values(), ids=_PATH_BESIDE_A_MISREADABLE_SHAPE.keys()
)
def test_a_path_beside_a_misreadable_shape_reaches_the_extractor(command: str, tmp_path: Path) -> None:
    result = _run_lib_helper_on_command("_lib_gh_body_source_paths", command, tmp_path)

    assert result.returncode == 0, result.stderr
    assert "/late" in result.stdout.split("\n")


_COMMANDS_WITH_AN_EARLY_AND_A_LATE_PATH = {
    "bare-opener-then-apostrophe-in-body": (
        "git commit -F /early/msg -m x\ncat <<'EOF'\nit's\nEOF\ngit commit -F /late/msg"
    ),
    "escaped-double-quote-inside-double-quotes": r'git commit -F /early/msg -m "say \"hi\" now" -F /late/msg',
    "newline-inside-double-quotes": 'git commit -F /early/msg -m "line one\nline two" -F /late/msg',
}


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command", _COMMANDS_WITH_AN_EARLY_AND_A_LATE_PATH.values(), ids=_COMMANDS_WITH_AN_EARLY_AND_A_LATE_PATH.keys()
)
def test_commit_message_source_paths_prints_the_early_and_the_late_path_once_each(command: str, tmp_path: Path) -> None:
    result = _run_lib_helper_on_command("_lib_git_commit_message_source_paths", command, tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "/early/msg\n/late/msg\n"


@pytest.mark.usefixtures("real_shfmt")
def test_gh_body_source_paths_after_multiline_value_prints_late_file_path(tmp_path: Path) -> None:
    command = 'gh pr create --title "line one\nline two" --body-file /late/body.md -T=/late/template.md'
    result = _run_lib_helper_on_command("_lib_gh_body_source_paths", command, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split("\n") == ["/late/body.md", "/late/template.md", ""]


@pytest.mark.usefixtures("real_shfmt")
def test_a_flag_that_ends_a_command_takes_an_empty_path_not_the_next_commands_first_word(tmp_path: Path) -> None:
    result = _run_lib_helper_on_command(
        "_lib_git_commit_message_source_paths", "git commit -F\n/not/a/path --x", tmp_path
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "\n"


@pytest.mark.usefixtures("real_shfmt")
def test_an_unrelated_tools_flag_in_a_later_command_reaches_the_extractor(tmp_path: Path) -> None:
    """An accepted over-deny: the extractors read every command's words, so `ssh -T host` names a body source."""
    command = 'gh pr create --title "line one\nline two" --repo r && ssh -T host'

    result = _run_lib_helper_on_command("_lib_gh_body_source_paths", command, tmp_path)

    assert result.returncode == 0, result.stderr
    assert "host" in result.stdout.split("\n")


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    ("extractor", "source_flag"),
    [("_lib_gh_body_source_paths", "--body-file"), ("_lib_git_commit_message_source_paths", "-F")],
)
def test_backslash_newline_between_a_flag_and_its_path_leaves_the_path_to_the_extractor(
    extractor: str, source_flag: str, tmp_path: Path
) -> None:
    command = f"tool {source_flag} \\\n  /tmp/b.md --repo r"

    result = _run_lib_helper_on_command(extractor, command, tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "/tmp/b.md\n"


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "member", UNGUARDED_DIVERGENCE_MEMBERS, ids=[member.id for member in UNGUARDED_DIVERGENCE_MEMBERS]
)
def test_command_words_returns_each_cut_residual_members_stated_words(member, tmp_path: Path) -> None:
    """Closing a member flips its case here."""
    result = _run_lib_helper_on_command("_lib_command_words", member.command, tmp_path)

    assert result.returncode == 0, result.stderr
    if member.visible_word_groups is not None:
        # _lib_command_words' command substitution drops the last group's blank line.
        assert result.stdout == words_output(member.visible_word_groups).rstrip("\n") + "\n"
    # A blank line ends a command, so each block holds one command's words.
    commands = [block.split("\n") for block in result.stdout.rstrip("\n").split("\n\n")]
    words = result.stdout.split("\n")
    if member.outcome == HIDDEN:
        assert FLAG_WORD not in words
        assert PATH_WORD not in words
        if member.visible_head_words:
            assert any(set(member.visible_head_words) <= set(command_words) for command_words in commands), commands
    elif member.outcome == SHOWN:
        assert any(holds_flag_and_path(command_words) for command_words in commands), commands
    else:
        assert member.outcome == RENAMED_FLAG
        assert FLAG_WORD not in words
        assert any("-$F" in command_words and PATH_WORD in command_words for command_words in commands), commands


# --- Rejected and wordless commands, with real shfmt ----------------------


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "unterminated -F /x',
        "git commit -m it's -F /x",
        "git commit -F /x $(",
        "git commit -F /x `",
        "git commit -F /x <<EOF\nabc\n",
    ],
    ids=["unbalanced-quote", "lone-apostrophe", "unclosed-substitution", "unclosed-backtick", "unterminated-heredoc"],
)
def test_invalid_bash_returns_status_3_and_its_deny_reason_offers_the_file_workaround(
    command: str, tmp_path: Path
) -> None:
    script = (
        '_lib_command_words "$command"; status=$?; printf \'status=%s\\n\' "$status"; '
        "_lib_command_words_deny_reason 'git commit' '-F' \"$status\""
    )

    result = _run_lib_script_on_command(script, command, tmp_path)

    first_line, reason = result.stdout.split("\n", 1)
    assert first_line == "status=3", result.stderr
    assert INVALID_BASH_CLAUSE in reason
    assert f"{FILE_WORKAROUND} {VALID_BASH_SENTENCE}" in reason


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    ("closing_lines", "expected_status", "expected_stdout"),
    [
        ('EOF)"', 3, ""),
        ('EOF\n)"', 0, f"git\ncommit\n-m\n{PRINTED_EXPANSION_PLACEHOLDER}\n\ncat\n"),
    ],
    ids=["paren-directly-after-the-terminator", "paren-on-the-line-after-the-terminator"],
)
def test_a_substituted_heredoc_parses_only_with_the_paren_on_the_line_after_its_terminator(
    closing_lines: str, expected_status: int, expected_stdout: str, tmp_path: Path
) -> None:
    command = f"git commit -m \"$(cat <<'EOF'\nmessage line\n{closing_lines}"

    result = _run_lib_helper_on_command("_lib_command_words", command, tmp_path)

    assert (result.returncode, result.stdout) == (expected_status, expected_stdout), result.stderr


@pytest.mark.usefixtures("real_shfmt")
def test_a_comment_only_command_gets_the_no_words_wording_and_no_workaround(tmp_path: Path) -> None:
    script = '_lib_command_words "$command"; _lib_command_words_deny_reason \'git commit\' \'-F\' "$?"'

    result = _run_lib_script_on_command(script, "# git commit -F /dirty.md\n", tmp_path)

    assert result.stdout == (
        f"{no_command_words_lead('git commit')}: {NO_COMMAND_WORDS_CLAUSE}. {NO_WORDS_SENTENCE}"
    ), result.stderr


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command", ["echo ${(f)x}", b"git commit -F /x/\xff/msg"], ids=["zsh-only-expansion-flag", "non-utf8-byte"]
)
def test_input_bash_cannot_parse_returns_status_3_with_empty_stdout(command: str | bytes, tmp_path: Path) -> None:
    result = _run_lib_helper_on_command("_lib_command_words", command, tmp_path)

    assert (result.returncode, result.stdout) == (3, ""), result.stderr


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command",
    ["# git commit -F /dirty.md\n", "# it's", "x=1", "export x=1", "''", "'' \"\"", "' '"],
    ids=["comment-only", "comment-with-an-apostrophe", "assignment", "declaration", "one-empty-word",
         "two-empty-words", "one-blank-word"],
)  # fmt: skip
def test_a_command_with_no_non_blank_word_returns_the_no_words_status(command: str, tmp_path: Path) -> None:
    result = _run_lib_helper_on_command("_lib_command_words", command, tmp_path)

    assert (result.returncode, result.stdout) == (_NO_WORDS_STATUS, ""), result.stderr


@pytest.mark.usefixtures("real_shfmt")
def test_an_empty_word_beside_a_non_blank_word_keeps_its_blank_line(tmp_path: Path) -> None:
    result = _run_lib_helper_on_command("_lib_command_words", "'' x", tmp_path)

    assert (result.returncode, result.stdout) == (0, "\nx\n"), result.stderr


@pytest.mark.parametrize("extractor", _EXTRACTORS)
@pytest.mark.parametrize(("shfmt_exit", "expected_status"), [(1, 3), (124, 124)], ids=["rejected", "cap-kill"])
def test_extractors_return_the_parse_status_unchanged(
    extractor: str, shfmt_exit: int, expected_status: int, tmp_path: Path
) -> None:
    path, _stub = path_with_stub_shfmt(tmp_path / "stubs", exit_status=shfmt_exit)

    result = _run_lib_helper_on_command(extractor, _MULTILINE_BODY_COMMAND, tmp_path, env=_env_with_path(path))

    assert (result.returncode, result.stdout) == (expected_status, ""), result.stderr


# --- The shfmt status matrix ----------------------------------------------


@pytest.mark.parametrize(
    ("shfmt_exit", "expected_status"),
    [(1, 3), (2, 8), (126, 8), (127, 8), (124, 124), (137, 137), (143, 143)],
)
def test_a_failing_shfmt_maps_to_its_parse_status(shfmt_exit: int, expected_status: int, tmp_path: Path) -> None:
    path, _stub = path_with_stub_shfmt(tmp_path / "stubs", exit_status=shfmt_exit)

    result = _run_lib_helper_on_command(
        "set -uo pipefail; _lib_command_words", "git status", tmp_path, env=_env_with_path(path)
    )

    assert (result.returncode, result.stdout) == (expected_status, ""), result.stderr


@pytest.mark.parametrize("shfmt_exit", [2, 126, 127])
def test_a_faulting_shfmt_is_worded_as_a_failed_parse_step_with_no_file_workaround(
    shfmt_exit: int, tmp_path: Path
) -> None:
    path, _stub = path_with_stub_shfmt(tmp_path / "stubs", exit_status=shfmt_exit)
    script = '_lib_command_words "$command"; _lib_command_words_deny_reason \'git commit\' \'-F\' "$?"'

    result = _run_lib_script_on_command(script, "git status", tmp_path, env=_env_with_path(path))

    assert PARSE_STEP_FAILED_CLAUSE in result.stdout, result.stderr
    assert result.stdout.startswith(could_not_be_checked_lead("git commit"))
    assert FILE_WORKAROUND not in result.stdout


@pytest.mark.parametrize(
    ("shfmt_exit", "expected_status"), [(1, 3), (2, 8), (126, 8), (124, 124), (137, 137), (139, 8)]
)
def test_a_shfmt_that_prints_a_full_tree_and_then_fails_never_returns_0(
    shfmt_exit: int, expected_status: int, tmp_path: Path
) -> None:
    """Real python3 projects the tree before the pipeline learns shfmt's status."""
    path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, exit_status=shfmt_exit)

    result = _run_lib_helper_on_command(
        "set -uo pipefail; _lib_command_words", "git status", tmp_path, env=_env_with_path(path)
    )

    assert (result.returncode, result.stdout) == (expected_status, ""), result.stderr


def test_a_shfmt_that_prints_a_full_tree_and_exits_0_prints_its_words_and_gets_the_production_argv(
    tmp_path: Path,
) -> None:
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

    result = _run_lib_helper_on_command("_lib_command_words", "git status", tmp_path, env=_env_with_path(path))

    assert (result.returncode, result.stdout) == (0, CLEAN_COMMAND_TREE_WORDS), result.stderr
    assert [["shfmt", *call.argv] for call in stub.calls()] == [production_shfmt_argv()]
    assert [call.stdin for call in stub.calls()] == [b"git status"]


def test_a_tree_with_an_unknown_type_returns_status_5(tmp_path: Path) -> None:
    path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=TREE_WITH_AN_UNKNOWN_TYPE)

    result = _run_lib_helper_on_command("_lib_command_words", "git status", tmp_path, env=_env_with_path(path))

    assert (result.returncode, result.stdout) == (5, ""), result.stderr


def test_a_tree_that_holds_no_command_returns_the_no_words_status(tmp_path: Path) -> None:
    path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=TREE_WITHOUT_A_COMMAND)

    result = _run_lib_helper_on_command("_lib_command_words", "git status", tmp_path, env=_env_with_path(path))

    assert (result.returncode, result.stdout) == (_NO_WORDS_STATUS, ""), result.stderr


class TestDroppedKeyLimitThroughCommandWords:
    """Pins the gates' dropped-key gap: a shfmt that stops writing a key a valid command can omit goes unseen.

    Each case flips when the gap closes.
    """

    def test_a_partial_drop_returns_the_commands_other_words_and_not_the_flag(self, tmp_path: Path) -> None:
        tree = file_tree(stmt(call_expr("git", "commit", "-F", "/dirty.md")))
        # The quoted flag with its `DblQuoted.Parts` key dropped.
        quoted_flag_without_parts = {"Type": "DblQuoted", "Left": position(), "Right": position()}
        tree["Stmts"][0]["Cmd"]["Args"][2] = {"Parts": [quoted_flag_without_parts]}
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=tree_json(tree).decode())

        result = _run_lib_helper_on_command(
            "_lib_command_words", 'git commit "-F" /dirty.md', tmp_path, env=_env_with_path(path)
        )

        assert (result.returncode, result.stdout) == (0, "git\ncommit\n\n/dirty.md\n"), result.stderr

    def test_a_whole_command_drop_returns_the_no_words_status(self, tmp_path: Path) -> None:
        tree = file_tree(stmt(call_expr("git", "commit", "-F", "/dirty.md")))
        del tree["Stmts"][0]["Cmd"]
        path, _stub = path_with_stub_shfmt(tmp_path / "stubs", tree=tree_json(tree).decode())

        result = _run_lib_helper_on_command(
            "_lib_command_words", "git commit -F /dirty.md", tmp_path, env=_env_with_path(path)
        )

        assert (result.returncode, result.stdout) == (_NO_WORDS_STATUS, ""), result.stderr


def test_the_parse_statuses_are_pairwise_distinct_and_clear_of_the_statuses_the_pipeline_passes_through() -> None:
    result = _run_lib_call(
        'for name in $(compgen -v); do case "$name" in'
        " _LIB_SHELL_PARSE_*_STATUS|_LIB_SHFMT_*_STATUS|_LIB_COMMAND_WORDS_*_STATUS)"
        ' printf "%s %s\\n" "$name" "${!name}";; esac; done',
        env=dict(os.environ),
    )
    statuses = {name: int(value) for name, value in (line.split() for line in result.stdout.splitlines())}

    assert {
        "_LIB_SHELL_PARSE_OVERSIZE_STATUS",
        "_LIB_SHELL_PARSE_NO_PYTHON3_STATUS",
        "_LIB_SHELL_PARSE_NO_SHFMT_STATUS",
        "_LIB_SHELL_PARSE_SHFMT_FAULT_STATUS",
        "_LIB_COMMAND_WORDS_NO_WORDS_STATUS",
    } <= statuses.keys()
    assert len(set(statuses.values())) == len(statuses), statuses
    # The module's own 2 and 5, shfmt's rejection mapped to 3, and the cap-kill statuses.
    assert not set(statuses.values()) & {2, 3, 5, *_CAP_KILL_STATUSES}, statuses


# --- Pipe statuses, under the gates' shell options ------------------------

_STRICT_COMMAND_WORDS = "set -uo pipefail; _lib_command_words"


def test_shfmts_nonzero_status_wins_over_python3s(tmp_path: Path) -> None:
    path = path_with_stub_shfmt_and_python3(tmp_path / "stubs", "exit 2", exit_status=1)

    result = _run_lib_helper_on_command(_STRICT_COMMAND_WORDS, "git status", tmp_path, env=_env_with_path(path))

    assert (result.returncode, result.stdout) == (3, ""), result.stderr


def test_a_python3_that_closes_the_pipe_early_keeps_its_own_status(tmp_path: Path) -> None:
    """The tree's size, not start order, keeps shfmt writing after python3 has exited."""
    path = path_with_stub_shfmt_and_python3(tmp_path / "stubs", "exit 2", tree=TREE_LARGER_THAN_A_PIPE_BUFFER)

    result = _run_lib_helper_on_command(_STRICT_COMMAND_WORDS, "git status", tmp_path, env=_env_with_path(path))

    assert (result.returncode, result.stdout) == (2, ""), result.stderr


@pytest.mark.usefixtures("real_shfmt")
def test_a_python3_that_closes_the_pipe_early_keeps_its_own_status_behind_real_shfmt(tmp_path: Path) -> None:
    """Real shfmt writing into the closed pipe does not hide python3's status."""
    result = _run_lib_helper_on_command(
        _STRICT_COMMAND_WORDS, "echo " + "a " * 3_000, tmp_path, env=_env_with_python3_stub(tmp_path, "exit 2")
    )

    assert (result.returncode, result.stdout) == (2, ""), result.stderr


def test_a_shfmt_killed_by_sigpipe_beside_a_successful_python3_returns_the_shfmt_fault_status(tmp_path: Path) -> None:
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    write_prewarmed_stub(
        stub_dir / "shfmt",
        f"#!/bin/bash\n{DRAIN_STDIN}\nprintf '%s' {shlex.quote(CLEAN_COMMAND_TREE)}\nkill -PIPE $$\n",
    )

    result = _run_lib_helper_on_command(
        _STRICT_COMMAND_WORDS, "git status", tmp_path,
        env=_env_with_path(f"{stub_dir}{os.pathsep}{os.environ['PATH']}"),
    )  # fmt: skip

    assert (result.returncode, result.stdout) == (8, ""), result.stderr


@pytest.mark.parametrize("python3_exit", [1, 126, 139])
def test_a_failing_python3_passes_its_status_through_to_the_default_clause_and_tool_fault_sentence(
    python3_exit: int, tmp_path: Path
) -> None:
    path = path_with_stub_shfmt_and_python3(
        tmp_path / "stubs", f"{DRAIN_STDIN}\nexit {python3_exit}", tree=CLEAN_COMMAND_TREE
    )
    script = (
        'set -uo pipefail; _lib_command_words "$command"; status=$?; printf \'status=%s\\n\' "$status"; '
        "_lib_command_words_deny_reason 'git commit' '-F' \"$status\""
    )

    result = _run_lib_script_on_command(script, "git status", tmp_path, env=_env_with_path(path))

    first_line, reason = result.stdout.split("\n", 1)
    assert first_line == f"status={python3_exit}", result.stderr
    assert unlisted_status_clause(python3_exit) in reason
    assert TOOL_FAULT_SENTENCE in reason


# --- The carriage-return check --------------------------------------------

_CARRIAGE_RETURN_POSITIVES_AND_TWINS = {
    "before-a-hash": ("git commit -m x\r# -F /dirty.md", "git commit -m x # -F /dirty.md"),
    "crlf-line-ending": ("git status\r\ngit commit -m x", "git status\ngit commit -m x"),
    "inside-single-quotes": ("git commit -m 'a\rb'", "git commit -m 'a b'"),
    "inside-a-heredoc-body": ("cat <<'EOF'\na\rb\nEOF", "cat <<'EOF'\na b\nEOF"),
}


@pytest.mark.parametrize(
    ("positive", "_twin"),
    _CARRIAGE_RETURN_POSITIVES_AND_TWINS.values(),
    ids=_CARRIAGE_RETURN_POSITIVES_AND_TWINS.keys(),
)
def test_a_carriage_return_returns_status_3_before_shfmt_runs(positive: str, _twin: str, tmp_path: Path) -> None:
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)
    script = (
        '_lib_command_words "$command"; status=$?; printf \'status=%s\\n\' "$status"; '
        "_lib_command_words_deny_reason 'git commit' '-F' \"$status\""
    )

    result = _run_lib_script_on_command(script, positive, tmp_path, env=_env_with_path(path))

    first_line, reason = result.stdout.split("\n", 1)
    assert first_line == "status=3", result.stderr
    assert stub.calls() == []
    assert INVALID_BASH_CLAUSE in reason
    assert FILE_WORKAROUND in reason


@pytest.mark.parametrize(
    ("_positive", "twin"),
    _CARRIAGE_RETURN_POSITIVES_AND_TWINS.values(),
    ids=_CARRIAGE_RETURN_POSITIVES_AND_TWINS.keys(),
)
def test_the_same_command_without_the_carriage_return_reaches_shfmt(_positive: str, twin: str, tmp_path: Path) -> None:
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

    result = _run_lib_helper_on_command("_lib_command_words", twin, tmp_path, env=_env_with_path(path))

    assert result.returncode == 0, result.stderr
    assert [call.stdin for call in stub.calls()] == [twin.encode()]


def test_a_backslash_followed_by_the_letter_r_is_not_a_carriage_return(tmp_path: Path) -> None:
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

    result = _run_lib_helper_on_command("_lib_command_words", r"tr -d '\r'", tmp_path, env=_env_with_path(path))

    assert result.returncode == 0, result.stderr
    assert len(stub.calls()) == 1


# --- The checks that run before the parse, in order -------------------------

def test_an_over_cap_command_holding_a_carriage_return_returns_the_oversize_status(tmp_path: Path) -> None:
    result = _run_lib_helper_on_command("_lib_command_words", "x\r" + "a" * MAX_PARSE_BYTES, tmp_path)

    assert (result.returncode, result.stdout) == (7, ""), result.stderr


def test_a_carriage_return_is_reported_before_a_missing_tool(tmp_path: Path) -> None:
    env = _env_with_path(path_without_python3_and_shfmt(tmp_path / "farm"))

    result = _run_lib_helper_on_command("_lib_command_words", "git commit\r", tmp_path, env=env)

    assert (result.returncode, result.stdout) == (3, ""), result.stderr


def test_a_carriage_return_after_a_non_utf8_byte_is_still_matched_as_a_byte(tmp_path: Path) -> None:
    """Guards against the carriage-return check losing `local LC_ALL=C`.

    Only a locale whose unpinned pattern match misses the carriage return after a 0xFF byte shows that mutation,
    so the case skips where none is installed, CI included.
    """
    locale_name = installed_locale_where(
        "[[ $1 != *$'\\r'* ]]", "a\udcff\rb",
        absent_message="no installed locale makes an unpinned pattern miss a carriage return after a 0xFF byte",
        every_locale=True, skip_under_ci=True,
    )  # fmt: skip
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

    result = _run_lib_helper_on_command(
        "_lib_command_words", b"a\xff\rb", tmp_path, env=_env_with_path(path, LC_ALL=locale_name)
    )

    assert (result.returncode, result.stdout) == (3, ""), result.stderr
    assert stub.calls() == []


def test_a_machine_with_neither_python3_nor_shfmt_is_told_about_python3(tmp_path: Path) -> None:
    env = _env_with_path(path_without_python3_and_shfmt(tmp_path / "farm"))

    result = _run_lib_script_on_command('_lib_shell_parse "$command" words', "git status", tmp_path, env=env)

    assert (result.returncode, result.stdout) == (127, ""), result.stderr


# --- The byte cap -----------------------------------------------------------


def test_a_command_of_exactly_the_cap_in_bytes_reaches_shfmt(tmp_path: Path) -> None:
    command = "é" * (MAX_PARSE_BYTES // 2)
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

    result = _run_lib_helper_on_command(
        "_lib_command_words", command, tmp_path, env=_env_with_path(path, LC_ALL=locale_that_counts_characters())
    )

    assert result.returncode == 0, result.stderr
    assert [call.stdin for call in stub.calls()] == [command.encode()]


def test_a_command_over_the_cap_in_bytes_but_not_in_characters_is_denied_before_shfmt_runs(tmp_path: Path) -> None:
    command = "é" * (MAX_PARSE_BYTES // 2 + 1)
    path, stub = path_with_stub_shfmt(tmp_path / "stubs", tree=CLEAN_COMMAND_TREE)

    result = _run_lib_helper_on_command(
        "_lib_command_words", command, tmp_path, env=_env_with_path(path, LC_ALL=locale_that_counts_characters())
    )

    assert (result.returncode, result.stdout) == (7, ""), result.stderr
    assert stub.calls() == []


def test_the_byte_cap_is_checked_before_a_missing_shfmt(tmp_path: Path) -> None:
    env = _env_with_path(path_without_shfmt(tmp_path / "farm"))

    result = _run_lib_helper_on_command("_lib_command_words", "a" * (MAX_PARSE_BYTES + 1), tmp_path, env=env)

    assert (result.returncode, result.stdout) == (7, ""), result.stderr


# --- Missing tools ------------------------------------------------------------


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command", [_SINGLE_LINE_BODY_COMMAND, _MULTILINE_BODY_COMMAND], ids=["single-line", "multi-line"]
)
@pytest.mark.parametrize(
    ("missing_binary", "expected_status"),
    [("xargs", 0), ("python3", 127), ("awk", 127), ("shfmt", 6)],
)
def test_gh_body_source_paths_status_when_a_tool_is_missing(
    missing_binary: str, expected_status: int, command: str, tmp_path: Path
) -> None:
    farm_dir = tmp_path / f"path-without-{missing_binary}"
    farm_dir.mkdir()
    env = _env_with_path(build_path_without(missing_binary, farm_dir))

    result = _run_lib_helper_on_command("_lib_gh_body_source_paths", command, tmp_path, env=env)

    assert result.returncode == expected_status, result.stderr
    assert result.stdout == ("/x\n" if expected_status == 0 else "")


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize(
    "command", ["git commit -F /x", 'git commit -m "a\nb" -F /x'], ids=["single-line", "multi-line"]
)
def test_git_commit_message_source_paths_fails_when_awk_is_missing(command: str, tmp_path: Path) -> None:
    """A missing awk must read as a failure, not as a command with no message-source files."""
    farm_dir = tmp_path / "path-without-awk"
    farm_dir.mkdir()
    env = _env_with_path(build_path_without("awk", farm_dir))

    result = _run_lib_helper_on_command("_lib_git_commit_message_source_paths", command, tmp_path, env=env)

    assert (result.returncode, result.stdout) == (127, ""), result.stderr


# --- Interpreter isolation ----------------------------------------------------


@pytest.mark.usefixtures("real_shfmt")
def test_the_module_runs_under_isolated_python_flags_and_gets_the_projection(tmp_path: Path) -> None:
    """-I and -S keep PYTHONPATH, user-site modules, and site-packages startup code out of the gate."""
    argv_record = tmp_path / "python3-argv.txt"
    real_python3 = shutil.which("python3")
    assert real_python3, "python3 not found in PATH"
    env = _env_with_python3_stub(
        tmp_path,
        f"printf '%s\\n' \"$@\" > {shlex.quote(str(argv_record))}\nexec {shlex.quote(real_python3)} \"$@\"",
    )

    result = _run_lib_helper_on_command("_lib_command_words", "git status", tmp_path, env=env)

    assert result.returncode == 0, result.stderr
    recorded_argv = argv_record.read_text().rstrip("\n").split("\n")
    assert recorded_argv[:2] == ["-I", "-S"]
    assert recorded_argv[-1] == "words"


@pytest.mark.usefixtures("real_shfmt")
def test_command_words_ignores_a_planted_json_on_pythonpath(tmp_path: Path) -> None:
    planted_dir = tmp_path / "planted-modules"
    planted_dir.mkdir()
    (planted_dir / "json.py").write_text('raise RuntimeError("planted json.py imported")\n')
    env = {**os.environ, "PYTHONPATH": str(planted_dir)}

    result = _run_lib_helper_on_command("_lib_command_words", "git status", tmp_path, env=env)

    assert (result.returncode, result.stdout) == (0, CLEAN_COMMAND_TREE_WORDS), result.stderr


@pytest.mark.usefixtures("real_shfmt")
def test_command_words_ignores_a_planted_json_beside_the_module(tmp_path: Path) -> None:
    lib_copy = _copy_lib_with_module(tmp_path / "hooks-copy")
    (lib_copy.parent / "json.py").write_text('raise RuntimeError("planted json.py imported")\n')

    result = _run_lib_helper_on_command("_lib_command_words", "git status", tmp_path, lib_path=lib_copy)

    assert (result.returncode, result.stdout) == (0, CLEAN_COMMAND_TREE_WORDS), result.stderr


# --- The module's path --------------------------------------------------------


def _copy_lib_with_module(destination: Path) -> Path:
    """Copy _lib.sh, the files it sources, and shell-syntax-tree.py into destination."""
    lib_copy = copy_lib_without_module(destination)
    shutil.copy(MODULE_PATH, destination / MODULE_PATH.name)
    return lib_copy


def _linked_hooks_dir(tmp_path: Path, *, absolute_targets: bool, target_has_module: bool) -> tuple[Path, Path]:
    """Build a stow-style directory whose _lib.sh, _config.sh, and config-keys.psv are links with no module link.

    Returns (link directory, real directory the links point into).
    """
    real_dir = tmp_path / "real-hooks"
    if target_has_module:
        _copy_lib_with_module(real_dir)
    else:
        copy_lib_without_module(real_dir)
    link_dir = tmp_path / "linked-hooks"
    link_dir.mkdir()
    for name in LIB_AND_CONFIG_FILE_NAMES:
        target = real_dir / name if absolute_targets else Path("..") / real_dir.name / name
        (link_dir / name).symlink_to(target)
    return link_dir, real_dir


def _module_path_printed_by(lib_path: Path) -> str:
    result = subprocess.run(
        ["bash", "-c", f". {shlex.quote(str(lib_path))}; _lib_shell_syntax_tree_path"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip()


@pytest.mark.parametrize(
    "command", ["git commit -F /x", 'git commit -m "a\nb" -F /x'], ids=["single-line", "multi-line"]
)
@pytest.mark.usefixtures("real_shfmt")
def test_command_words_with_an_unlinked_module_returns_the_module_fault_status(command: str, tmp_path: Path) -> None:
    lib_copy = copy_lib_without_module(tmp_path / "hooks-copy")

    result = _run_lib_helper_on_command("_lib_command_words", command, tmp_path, lib_path=lib_copy)

    assert (result.returncode, result.stdout) == (2, ""), result.stderr


@pytest.mark.usefixtures("real_shfmt")
@pytest.mark.parametrize("absolute_targets", [False, True], ids=["relative-link-target", "absolute-link-target"])
def test_module_path_readlink_fallback_finds_the_module_beside_the_link_target(
    absolute_targets: bool, tmp_path: Path
) -> None:
    """With _lib.sh a stow-style symlink and no module link beside it, the link target's directory supplies it."""
    link_dir, real_dir = _linked_hooks_dir(tmp_path, absolute_targets=absolute_targets, target_has_module=True)
    assert not (link_dir / MODULE_PATH.name).exists(), "precondition: no module link beside the link"

    result = _run_lib_helper_on_command(
        "_lib_command_words", 'git commit -m "a\nb" -F /x', tmp_path, lib_path=link_dir / "_lib.sh"
    )
    printed_path = _module_path_printed_by(link_dir / "_lib.sh")

    assert result.returncode == 0, result.stderr
    assert "/x" in result.stdout.split("\n")
    assert printed_path != str(link_dir / MODULE_PATH.name)
    assert Path(printed_path).resolve() == (real_dir / MODULE_PATH.name).resolve()


def test_module_path_is_the_unreadable_sibling_when_the_link_target_lacks_the_module(tmp_path: Path) -> None:
    link_dir, _real_dir = _linked_hooks_dir(tmp_path, absolute_targets=True, target_has_module=False)

    printed_path = _module_path_printed_by(link_dir / "_lib.sh")

    assert printed_path == str(link_dir / MODULE_PATH.name)
    assert not Path(printed_path).exists()


def test_module_path_for_the_in_tree_lib_resolves_to_the_module_in_the_hooks_directory() -> None:
    result = _run_lib_call("_lib_shell_syntax_tree_path", env=dict(os.environ))
    assert Path(result.stdout.strip()).resolve() == MODULE_PATH.resolve()


# --- Clauses, tails and deny reasons -------------------------------------------

_CLAUSES_BY_STATUS = {
    2: MODULE_OR_AWK_FAULT_CLAUSE,
    3: INVALID_BASH_CLAUSE,
    _NO_WORDS_STATUS: NO_COMMAND_WORDS_CLAUSE,
    5: UNRECOGNIZED_TREE_CLAUSE,
    6: NO_SHFMT_CLAUSE,
    7: OVERSIZE_CLAUSE,
    8: PARSE_STEP_FAILED_CLAUSE,
    9: PROBE_MISMATCH_CLAUSE,
    127: NO_PYTHON3_OR_AWK_CLAUSE,
    **{status: cap_kill_clause(status) for status in _CAP_KILL_STATUSES},
    **{status: unlisted_status_clause(status) for status in (1, 126, 139)},
}


@pytest.mark.parametrize("status", sorted(_CLAUSES_BY_STATUS))
def test_failure_clause_wording_by_status(status: int) -> None:
    assert _failure_clause(status) == _CLAUSES_BY_STATUS[status]


@pytest.mark.parametrize("status", sorted(_CLAUSES_BY_STATUS))
@pytest.mark.parametrize("module_linked", [True, False], ids=["linked", "unlinked"])
def test_no_clause_instructs_names_a_gate_or_cites_a_document(status: int, module_linked: bool, tmp_path: Path) -> None:
    lib_path = _LIB_SH if module_linked else copy_lib_without_module(tmp_path / "hooks-copy")

    clause = _failure_clause(status, lib_path)

    assert clause
    assert TOOL_FAULT_SENTENCE not in clause
    for forbidden in ("gate", "§", "docs/", "stop and ask", "install.sh"):
        assert forbidden not in clause.lower()


@pytest.mark.parametrize("status", [2, 127, 139], ids=["module-fault", "not-found", "unlisted"])
def test_the_clauses_that_cover_the_extraction_step_name_awk(status: int) -> None:
    assert "awk" in _failure_clause(status)


@pytest.mark.parametrize("status", [2, 3, 7, 124], ids=["module-fault", "rejected", "oversize", "cap-kill"])
def test_failure_clause_names_the_unlinked_module_whatever_the_status(status: int, tmp_path: Path) -> None:
    lib_copy = copy_lib_without_module(tmp_path / "hooks-copy")

    assert _failure_clause(status, lib_copy) == NOT_LINKED_CLAUSE


_TOOL_FAULT_STATUSES = (*_CAP_KILL_STATUSES, 2, 5, 6, 8, 9, 127, 1, 126, 139)

# Each row is a status and the tail it takes with and without the file workaround.
_TAILS_BY_STATUS = {
    3: (f"{FILE_WORKAROUND} {VALID_BASH_SENTENCE}", VALID_BASH_SENTENCE),
    7: (FILE_WORKAROUND, ""),
    _NO_WORDS_STATUS: (NO_WORDS_SENTENCE, NO_WORDS_SENTENCE),
    **{status: (TOOL_FAULT_SENTENCE, TOOL_FAULT_SENTENCE) for status in _TOOL_FAULT_STATUSES},
}


@pytest.mark.parametrize("status", sorted(_TAILS_BY_STATUS))
def test_deny_tail_by_status_under_both_workaround_values(status: int) -> None:
    with_workaround, without_workaround = _TAILS_BY_STATUS[status]

    assert _deny_tail(status, "with-file-workaround") == with_workaround
    assert _deny_tail(status, "without-file-workaround") == without_workaround


@pytest.mark.parametrize("workaround", ["with-file-workaround", "without-file-workaround"])
@pytest.mark.parametrize("status", sorted(_TAILS_BY_STATUS))
def test_an_unlinked_module_takes_the_tool_fault_sentence_alone_whatever_the_status(
    status: int, workaround: str, tmp_path: Path
) -> None:
    lib_copy = copy_lib_without_module(tmp_path / "hooks-copy")

    assert _deny_tail(status, workaround, lib_copy) == TOOL_FAULT_SENTENCE


@pytest.mark.parametrize("status", [8, 3, _NO_WORDS_STATUS], ids=["tool-fault", "valid-bash", "no-words"])
def test_each_tail_sentence_that_cites_the_recovery_cites_a_heading_that_exists(status: int) -> None:
    citation = HOOKS_DOC_GATE_DEADLOCK_RECOVERY
    assert citation.text in _deny_tail(status, "without-file-workaround")
    assert normalize_heading(citation.heading) in heading_texts((REPO_ROOT / citation.document).read_text())


def _reason_naming_the_file_flag(lead: str, clause: str) -> str:
    return f"{lead}, so any file passed by -F cannot be located and scanned: {clause}."


@pytest.mark.parametrize("status", sorted(_CLAUSES_BY_STATUS))
def test_deny_reason_composes_the_lead_the_clause_and_the_tail(status: int) -> None:
    if status == _NO_WORDS_STATUS:
        # This lead names no file, because the parse found no command.
        expected = f"{no_command_words_lead('git commit')}: {_CLAUSES_BY_STATUS[status]}."
    else:
        lead = could_not_be_tokenized_lead if status == 3 else could_not_be_checked_lead
        expected = _reason_naming_the_file_flag(lead("git commit"), _CLAUSES_BY_STATUS[status])
    expected_tail = _deny_tail(status, "with-file-workaround")

    reason = _deny_reason(status)

    assert reason == (f"{expected} {expected_tail}" if expected_tail else expected)


@pytest.mark.parametrize("status", [3, _NO_WORDS_STATUS, 7])
def test_deny_reason_with_an_unlinked_module_takes_the_plain_lead_and_the_tool_fault_sentence(
    status: int, tmp_path: Path
) -> None:
    lib_copy = copy_lib_without_module(tmp_path / "hooks-copy")

    reason = _deny_reason(status, lib_path=lib_copy)

    expected = _reason_naming_the_file_flag(could_not_be_checked_lead("git commit"), NOT_LINKED_CLAUSE)
    assert reason == f"{expected} {TOOL_FAULT_SENTENCE}"


def test_deny_reason_called_with_missing_arguments_still_produces_a_reason_under_nounset() -> None:
    result = _run_lib_call("set -u; _lib_command_words_deny_reason", env=dict(os.environ))
    assert result.returncode == 0, result.stderr
    assert result.stdout


def _run_unscannable_unexpanded_path_check(
    source_path: str, *, cwd: Path, redefinitions: str = ""
) -> subprocess.CompletedProcess:
    harness = f'set -u; . {shlex.quote(str(_LIB_SH))}; {redefinitions} _lib_is_unscannable_unexpanded_path "$1"'
    return subprocess.run(
        ["bash", "-c", harness, "bash", source_path], cwd=cwd, capture_output=True, text=True, check=False
    )


def _write_readable_file(path: Path) -> None:
    path.write_text("clean\n")


def _write_mode_000_file(path: Path) -> None:
    _write_readable_file(path)
    path.chmod(0o000)


@pytest.mark.parametrize(
    ("source_path", "create_at_source_path", "expected_status"),
    [
        (PRINTED_EXPANSION_PLACEHOLDER, None, 0),
        (f"/dev/fd/{PRINTED_EXPANSION_PLACEHOLDER}", None, 0),
        (PRINTED_EXPANSION_PLACEHOLDER, _write_readable_file, 1),
        (PRINTED_EXPANSION_PLACEHOLDER, Path.mkdir, 0),
        pytest.param(
            PRINTED_EXPANSION_PLACEHOLDER,
            _write_mode_000_file,
            0,
            marks=pytest.mark.skipif(os.geteuid() == 0, reason="root reads a mode-000 file"),
        ),
        ("missing.md", None, 1),
        ("/dev/stdin", None, 1),
        ("", None, 1),
    ],
    ids=[
        "missing",
        "pseudo-file",
        "readable-file-of-that-name",
        "directory-of-that-name",
        "unreadable-file-of-that-name",
        "no-placeholder",
        "literal-pseudo-file",
        "empty",
    ],
)
def test_only_a_placeholder_path_a_gate_cannot_scan_is_an_unscannable_unexpanded_path(
    source_path: str, create_at_source_path: Callable[[Path], None] | None, expected_status: int, tmp_path: Path
) -> None:
    """A readable file whose name holds the placeholder is not matched, so a gate goes on to scan it."""
    if create_at_source_path is not None:
        create_at_source_path(tmp_path / source_path)

    result = _run_unscannable_unexpanded_path_check(source_path, cwd=tmp_path)

    assert result.returncode == expected_status, result.stderr


def test_a_placeholder_path_the_pseudo_file_check_accepts_is_unscannable_even_when_readable(tmp_path: Path) -> None:
    """The pseudo-file check is replaced, so the case needs no platform path that is both pseudo-file and readable."""
    (tmp_path / PRINTED_EXPANSION_PLACEHOLDER).write_text("clean\n")

    result = _run_unscannable_unexpanded_path_check(
        PRINTED_EXPANSION_PLACEHOLDER, cwd=tmp_path, redefinitions="_lib_is_pseudo_file_path() { return 0; };"
    )

    assert result.returncode == 0, result.stderr


# --- Nothing a stage writes to stderr gets out ----------------------------------


@pytest.mark.parametrize(
    ("failing_stage", "status_of_the_stage_that_ran"), [("shfmt", 3), ("python3", 1), ("module", 1)]
)
def test_command_words_passes_on_no_stage_stderr(
    failing_stage: str, status_of_the_stage_that_ran: int, tmp_path: Path
) -> None:
    path, module_source = failing_parse_stage_setup(failing_stage, tmp_path / "stubs")
    lib_path = _LIB_SH
    if module_source is not None:
        lib_path = copy_lib_without_module(tmp_path / "hooks-copy")
        (lib_path.parent / MODULE_PATH.name).write_text(module_source)

    result = _run_lib_helper_on_command(
        "_lib_command_words", "git status", tmp_path, env=_env_with_path(path), lib_path=lib_path
    )

    assert result.returncode == status_of_the_stage_that_ran, result.stderr
    assert STDERR_MARKER not in result.stdout
    assert STDERR_MARKER not in result.stderr


# --- The parse cap ----------------------------------------------------------------


_DEFAULT_AND_CALLER_CAPS = pytest.mark.parametrize(
    ("call_prefix", "production_cap"),
    [("_lib_command_words", 5), ("_lib_parse_with_a_2s_cap", 2)],
    ids=["default-cap", "caller-cap"],
)


def _run_capped_parse_call(call_prefix: str, tmp_path: Path, path: str) -> subprocess.CompletedProcess[str]:
    """Run one of _DEFAULT_AND_CALLER_CAPS' calls on a clean command, with `path` as PATH."""
    script = (
        '_lib_parse_with_a_2s_cap() { _lib_shell_parse "$1" words 2; }; '
        f'{call_prefix} "$command"'
    )
    return _run_lib_script_on_command(script, "git status", tmp_path, env=_env_with_path(path))


@pytest.mark.timing
@_DEFAULT_AND_CALLER_CAPS
def test_a_hung_shfmt_is_capped_and_returns_the_killed_status(
    call_prefix: str, production_cap: int, tmp_path: Path
) -> None:
    skip_without_timeout_binary()
    path, _stub = path_with_stub_shfmt(
        tmp_path / "stubs", tree=CLEAN_COMMAND_TREE, hang_parse_seconds=scaled_shim_sleep(10)
    )
    stub_dir = tmp_path / "stubs"
    write_scaled_timeout_shim(stub_dir)

    with assert_cap_engaged(stub_dir, production_cap=production_cap, command="shfmt"):
        result = _run_capped_parse_call(call_prefix, tmp_path, path)

    assert result.returncode in _CAP_KILL_STATUSES, result.stderr
    assert result.stdout == ""


@pytest.mark.timing
@_DEFAULT_AND_CALLER_CAPS
def test_a_hung_python3_is_capped_and_returns_the_killed_status(
    call_prefix: str, production_cap: int, tmp_path: Path
) -> None:
    """A python3 that outlasts the cap yields the cap-kill status instead of hanging the hook.

    The stub sleeps past the cap and only then execs the real python3, which would print the words;
    a working cap kills the stub first, so an uncapped call fails this on the status and the empty stdout.
    """
    skip_without_timeout_binary()
    real_python3 = shutil.which("python3")
    assert real_python3, "python3 not found in PATH"
    stub_dir = tmp_path / "stubs"
    path = path_with_stub_shfmt_and_python3(
        stub_dir,
        f'sleep {scaled_shim_sleep(10)}\nexec {shlex.quote(real_python3)} "$@"',
        tree=CLEAN_COMMAND_TREE,
    )
    write_scaled_timeout_shim(stub_dir)

    with assert_cap_engaged(stub_dir, production_cap=production_cap, command="python3"):
        result = _run_capped_parse_call(call_prefix, tmp_path, path)

    assert result.returncode in _CAP_KILL_STATUSES, result.stderr
    assert result.stdout == ""
