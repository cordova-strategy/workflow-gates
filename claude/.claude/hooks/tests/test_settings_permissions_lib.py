"""Direct tests of _settings-permissions-lib.sh's settings_permissions_verdict, the matcher of the Cursor adapter's
gate-settings-permissions.sh. Each case calls the function with only the records it names."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from helpers import HOOKS_DIR

SETTINGS_PERMISSIONS_LIB = HOOKS_DIR / "_settings-permissions-lib.sh"
LIB_SH = HOOKS_DIR / "_lib.sh"

# Stand-in command words that no shipped entry holds.
WORD1 = "frobnicate"
WORD2 = "widget"
ASK_COMMAND = "tune dial"

# Sets `-u` as the gate does and no `pipefail`, so a function that relies on its caller's `pipefail` goes red.
CALL_SCRIPT = 'set -u; . "$1"; . "$2"; settings_permissions_verdict "$3" "$4"'
# After the call, the raw entry used unescaped as a `[[ == ]]` pattern with `extglob` on, matched against the near miss.
RAW_PATTERN_MARKER = "raw-pattern-matches-near-miss"
RAW_PATTERN_SCRIPT = CALL_SCRIPT + f"; shopt -s extglob; if [[ \"$6\" == $5 ]]; then printf '{RAW_PATTERN_MARKER}'; fi"


def deny(pattern: str) -> str:
    return f"D{pattern}"


def ask(pattern: str) -> str:
    return f"A{pattern}"


def records(*items: str) -> str:
    return "\n".join(items)


def call(
    script: str, command: str, record_list: str, *extra: str, env: dict | None = None, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", script, "bash", str(LIB_SH), str(SETTINGS_PERMISSIONS_LIB), command, record_list, *extra],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        cwd=cwd,
    )


def verdict(command: str, record_list: str, **keywords) -> str:
    result = call(CALL_SCRIPT, command, record_list, **keywords)
    assert (result.returncode, result.stderr) == (0, ""), repr(result)
    return result.stdout.strip()


GLOB_AND_BARE = records(deny(f"{WORD1} *"), deny(WORD2))

DENIED_COMMANDS = {
    "glob-with-argument": f"{WORD1} x",
    "glob-before-substitution": f"{WORD1} $(x)",
    "glob-before-backtick": f"{WORD1} `x`",
    # The matcher also tries the fragment plus one space, so a bare command word is denied under a `<command> *` entry.
    "glob-bare-alone": WORD1,
    "glob-bare-before-semicolon": f"{WORD1} ; ls",
    "bare-alone": WORD2,
    "bare-before-semicolon": f"{WORD2} ; ls",
    "bare-before-and": f"{WORD2} && ls",
    "bare-before-pipe": f"{WORD2} | ls",
    "after-and": f"ls && {WORD1} x",
    "after-or": f"ls || {WORD1} x",
    "after-semicolon": f"ls; {WORD1} x",
    "after-pipe": f"ls | {WORD1} x",
    "after-backtick": f"ls `{WORD1} x`",
    "after-newline": f"ls\n{WORD1} x",
    "inside-substitution": f"echo $({WORD1} x)",
    "quoted-command-word": f'"{WORD1}" x',
    "inside-quoted-text": f'echo "a; {WORD1} b"',
    "later-heredoc-line": f"cat <<EOF\n{WORD1} notes\nEOF",
    "leading-parenthesis": f"({WORD1} x)",
    # The strip keeps a backslash that ends a line, so the glob entry's `*` has to match it.
    "trailing-backslash-before-newline": f"{WORD1} \\\nx",
}

# Accepted gaps from the gate header's Known gaps, as (records, command).
ACCEPTED_GAPS = {
    "tab-between-words": (records(deny(f"{WORD1} now *")), f"{WORD1}\tnow x"),
    "two-spaces-between-words": (records(deny(f"{WORD1} now *")), f"{WORD1}  now x"),
    "lone-ampersand": (records(deny(f"{WORD1} *")), f"ls & {WORD1} x"),
    "pipe-ampersand": (records(deny(f"{WORD1} *")), f"ls |& {WORD1} x"),
    "process-substitution": (records(deny(f"{WORD1} *")), f"cat <({WORD1} x) y"),
    "ask-command-with-trailing-ampersand": (records(ask(ASK_COMMAND)), f"{ASK_COMMAND} &"),
    "ask-command-with-text-after-substitution": (records(ask(ASK_COMMAND)), f": $({ASK_COMMAND}) x"),
    "if-keyword": (records(deny(f"{WORD1} *")), f"if {WORD1} x"),
    "while-keyword": (records(deny(f"{WORD1} *")), f"while {WORD1} x"),
    "negation": (records(deny(f"{WORD1} *")), f"! {WORD1} x"),
    "leading-assignment": (records(deny(f"{WORD1} *")), f"VAR=1 {WORD1} x"),
    "wrapper": (records(deny(f"{WORD1} *")), f"env {WORD1} x"),
    "path-qualified-command-word": (records(deny(f"{WORD1} *")), f"/usr/bin/{WORD1} x"),
    "bash-c": (records(deny(f"{WORD1} *")), f'bash -c "{WORD1} x"'),
    "sh-c": (records(deny(f"{WORD1} *")), f'sh -c "{WORD1} x"'),
    "eval": (records(deny(f"{WORD1} *")), f"eval {WORD1} x"),
    "xargs": (records(deny(f"{WORD1} *")), f"xargs {WORD1} x"),
    "backslash-newline-inside-fixed-words": (records(deny(f"{WORD1} now *")), f"{WORD1}\\\n now x"),
    "ask-command-with-trailing-redirect": (records(ask(ASK_COMMAND)), f"{ASK_COMMAND} 2>&1"),
    "quote-in-pattern": (records(deny(f'{WORD1} "x"')), f'{WORD1} "x"'),
    "backslash-in-pattern": (records(deny(f"{WORD1} \\x")), f"{WORD1} \\x"),
    "semicolon-in-pattern": (records(deny(f"{WORD1} a;b")), f"{WORD1} a;b"),
    "edge-parentheses-in-pattern": (records(deny(f"({WORD1} x)")), f"({WORD1} x)"),
    "nested-parentheses": (records(deny(f"{WORD1} *")), f"(({WORD1} x))"),
    "legacy-colon-star-entry": (records(deny(f"{WORD1}:*")), f"{WORD1} x"),
    "pattern-ending-in-two-spaces": (records(deny(f"{WORD1}  ")), f"{WORD1}  "),
}

# Each class of pattern syntax in `[[ == ]]`, as (entry pattern, command the unescaped pattern would match). No entry holds a
# `|` or ends in `)`, which the splitter would cut or trim. The `*(` form keeps its `*` as the entry's own wildcard.
ESCAPE_CASES = {
    "question-mark": ("gizmo ?", "gizmo x"),
    "bracket-class": ("gizmo [x]", "gizmo x"),
    "backslash": ("gizmo \\x", "gizmo x"),
    "extglob-question": ("gizmo ?(x)y", "gizmo y"),
    "extglob-star": ("gizmo *(x)y", "gizmo y"),
    "extglob-plus": ("gizmo +(x)y", "gizmo xy"),
    "extglob-at": ("gizmo @(x)y", "gizmo xy"),
    "extglob-bang": ("gizmo !(x)y", "gizmo zy"),
}


class TestDenyMatching:
    @pytest.mark.parametrize("command", DENIED_COMMANDS.values(), ids=DENIED_COMMANDS.keys())
    def test_a_fragment_that_matches_a_deny_record_denies(self, command: str) -> None:
        assert verdict(command, GLOB_AND_BARE) == "deny"

    @pytest.mark.parametrize(
        "command",
        [f"{WORD2} x", f"{WORD2}ry", f"{WORD1}s x", f"{WORD1.capitalize()} x", f"echo {WORD1} x", "", "   "],
        ids=[
            "bare-entry-with-argument",
            "prefix-sibling",
            "glob-prefix-sibling",
            "case-variant",
            "echo-word",
            "empty",
            "whitespace",
        ],
    )
    def test_a_command_that_matches_no_deny_record_allows(self, command: str) -> None:
        assert verdict(command, GLOB_AND_BARE) == ""

    @pytest.mark.parametrize("gap", ACCEPTED_GAPS, ids=ACCEPTED_GAPS.keys())
    def test_each_accepted_gap_passes(self, gap: str) -> None:
        record_list, command = ACCEPTED_GAPS[gap]
        assert verdict(command, record_list) == ""

    def test_an_entry_ending_in_one_space_denies_its_bare_command(self) -> None:
        assert verdict(WORD1, records(deny(f"{WORD1} "))) == "deny"


class TestAskMatching:
    @pytest.mark.parametrize(
        "command",
        [
            ASK_COMMAND,
            f"ls && {ASK_COMMAND}",
            f"echo $({ASK_COMMAND})",
            # The counting shape: the splitter cuts at the pipe and trims the leading parenthesis.
            f"({ASK_COMMAND} | wc -l) 2>/dev/null",
        ],
        ids=["exact", "after-and", "inside-substitution", "counting-shape"],
    )
    def test_a_fragment_that_matches_an_ask_record_asks(self, command: str) -> None:
        assert verdict(command, records(ask(ASK_COMMAND))) == "ask"

    @pytest.mark.parametrize("command", [f"{ASK_COMMAND} now", f"{ASK_COMMAND}s"], ids=["added-argument", "prefix-sibling"])
    def test_a_command_that_matches_no_ask_record_allows(self, command: str) -> None:
        assert verdict(command, records(ask(ASK_COMMAND))) == ""


class TestDenyOverAsk:
    @pytest.mark.parametrize(
        ("command", "record_list"),
        [
            (f"{WORD1} x", records(deny(f"{WORD1} *"), ask(f"{WORD1} x"))),
            (f"{ASK_COMMAND} && {WORD1} x", records(deny(f"{WORD1} *"), ask(ASK_COMMAND))),
            (f"{WORD1} x && {ASK_COMMAND}", records(deny(f"{WORD1} *"), ask(ASK_COMMAND))),
        ],
        ids=["one-fragment-on-both-lists", "ask-fragment-first", "ask-fragment-last"],
    )
    def test_a_deny_match_wins_wherever_the_ask_match_sits(self, command: str, record_list: str) -> None:
        assert verdict(command, record_list) == "deny"


class TestPatternEscape:
    @pytest.mark.parametrize("case", ESCAPE_CASES, ids=ESCAPE_CASES.keys())
    def test_an_entry_with_pattern_syntax_matches_only_its_own_text(self, case: str) -> None:
        entry, near_miss = ESCAPE_CASES[case]

        result = call(RAW_PATTERN_SCRIPT, near_miss, records(deny(entry)), entry, near_miss)

        # The function prints no verdict, so the near miss is allowed. The marker shows that the unescaped entry matches it, so
        # removing the escape turns this red.
        assert (result.returncode, result.stdout, result.stderr) == (0, RAW_PATTERN_MARKER, "")

    @pytest.mark.parametrize("case", [name for name in ESCAPE_CASES if name != "backslash"])
    def test_an_entry_with_pattern_syntax_denies_its_own_literal_text(self, case: str) -> None:
        # The strip removes a backslash from the command, so the backslash case has no literal text to run.
        entry, _ = ESCAPE_CASES[case]
        assert verdict(entry, records(deny(entry))) == "deny"


class TestGlobbing:
    @pytest.mark.parametrize("directory", ["holding-files", "empty"])
    @pytest.mark.parametrize(
        ("command", "expected"),
        [(f"{WORD1} x", "deny"), (f"{WORD2}*", "")],
        ids=["glob-entry-denies", "bare-entry-with-star-allows"],
    )
    def test_the_call_never_expands_a_record_or_a_fragment_as_a_glob(
        self, tmp_path: Path, directory: str, command: str, expected: str
    ) -> None:
        # With globbing on, the record `D{WORD1} *` would become the file `D{WORD1} q`, and the fragment `{WORD2}*` the file
        # `{WORD2}`. The empty directory is each case's control.
        working_directory = tmp_path / directory
        working_directory.mkdir()
        if directory == "holding-files":
            (working_directory / f"D{WORD1} q").write_text("")
            (working_directory / WORD2).write_text("")

        assert verdict(command, GLOB_AND_BARE, cwd=working_directory) == expected


class TestSplitFault:
    def test_a_failed_first_split_stage_returns_non_zero_and_the_same_call_denies_with_the_stage_working(
        self, sed_split_stage_shim
    ) -> None:
        # The shim fails the first stage of `_lib_split_fragments`, which the second stage hides unless the function sets
        # `pipefail` itself. The control, the shim at a count no call reaches, shows the same call denies.
        command, record_list = f"{WORD1} x", records(deny(f"{WORD1} *"))

        failing = call(CALL_SCRIPT, command, record_list, env={**os.environ, **sed_split_stage_shim(0)})
        control = call(CALL_SCRIPT, command, record_list, env={**os.environ, **sed_split_stage_shim(100)})

        assert failing.returncode != 0
        assert (control.returncode, control.stdout.strip(), control.stderr) == (0, "deny", "")
