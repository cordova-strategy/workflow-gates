"""Shared by the shell-syntax-tree.py tests: the module, shfmt, real bash, hand-built trees, the smoke commands,
the unguarded divergences, the position matrix and the word-position table."""
from __future__ import annotations

import functools
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import HOOKS_DIR, production_shfmt_argv, require_shfmt

from .test_bash_floor import _CONFIG_SH, _floor_constants

MODULE_PATH = HOOKS_DIR / "shell-syntax-tree.py"

# No vendor value applies. The guard only ends a hung run.
SUBPROCESS_HANG_GUARD_SECONDS = 60


def load_module():
    """The module, imported by path because its filename is not a valid Python identifier."""
    spec = importlib.util.spec_from_file_location("shell_syntax_tree", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shell_syntax_tree = load_module()

# shell-syntax-tree.py prints these two, so they are spelled out here and not read from the module.
PRINTED_EXPANSION_PLACEHOLDER = "$(expansion)"
PRINTED_FIELD_SEPARATOR = "\x1f"


def printed_record(*fields: str) -> str:
    """One `git-records` line as the module prints it."""
    return PRINTED_FIELD_SEPARATOR.join(fields)


def position() -> dict:
    return {"Offset": 0, "Line": 1, "Col": 1}


def lit(value: str) -> dict:
    return {"Type": "Lit", "ValuePos": position(), "ValueEnd": position(), "Value": value}


def untyped_lit(value: str) -> dict:
    """A `Lit` held in a struct field of type `*Lit`, which shfmt writes without a `Type`."""
    return {key: field for key, field in lit(value).items() if key != "Type"}


def word(*parts: dict) -> dict:
    return {"Parts": list(parts)}


def call_expr(*words: str) -> dict:
    return {"Type": "CallExpr", "Args": [word(lit(value)) for value in words]}


def stmt(command: dict) -> dict:
    return {"Position": position(), "Cmd": command}


def file_tree(*stmts: dict) -> dict:
    return {"Type": "File", "Stmts": list(stmts)}


def tree_json(tree: dict) -> bytes:
    return json.dumps(tree).encode("utf-8")


def words_output(word_groups: tuple[tuple[str, ...], ...]) -> str:
    """The text the `words` projection writes for `word_groups`: each word on a line, and a blank line after each group."""
    return "".join("".join(f"{group_word}\n" for group_word in group) + "\n" for group in word_groups)


@functools.cache
def _cached_production_shfmt_argv() -> tuple[str, ...]:
    """Cached for the session because each `production_shfmt_argv()` call sources `_lib.sh` in a fresh bash."""
    return tuple(production_shfmt_argv())


@functools.cache
def real_shfmt_identity() -> str:
    """The shfmt on PATH by file name with the first line of its `--version`, for a failure message.

    The conformance tables follow the build `.github/workflows/tests.yml` pins, so a failure on another build names it here.
    The directory is left out because a failure message gets pasted into public text.
    A probe that cannot run is named in the result, not raised, so it never hides the failure it annotates.
    """
    shfmt_path = shutil.which("shfmt")
    if shfmt_path is None:
        return "no shfmt on PATH"
    try:
        version_lines = subprocess.run(
            [shfmt_path, "--version"], capture_output=True, text=True, check=False, timeout=SUBPROCESS_HANG_GUARD_SECONDS
        ).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired) as probe_error:
        return f"{Path(shfmt_path).name}: its --version probe failed with {type(probe_error).__name__}"
    first_version_line = next((line.strip() for line in version_lines if line.strip()), "prints no version")
    return f"{Path(shfmt_path).name}: {first_version_line}"


def shfmt_exit_note(parsed: subprocess.CompletedProcess) -> str:
    """The build and the exit status and stderr of a real-shfmt run, for the message of an exit-status assertion."""
    return f"{real_shfmt_identity()} exited {parsed.returncode}: {parsed.stderr!r}"


def run_shfmt(command: str | bytes, *, argv: list[str] | None = None, cwd: Path | None = None, env: dict | None = None):
    """Run shfmt, under `_LIB_SHFMT_ARGV` unless `argv` is given, with `command` on stdin.

    Skips the test when shfmt is not installed, and fails it under GITHUB_ACTIONS, as `require_shfmt` does.
    """
    require_shfmt()
    stdin_bytes = command if isinstance(command, bytes) else command.encode("utf-8")
    return subprocess.run(
        argv if argv is not None else list(_cached_production_shfmt_argv()),
        input=stdin_bytes,
        capture_output=True,
        cwd=cwd,
        env=env,
        check=False,
        timeout=SUBPROCESS_HANG_GUARD_SECONDS,
    )


class RealBash(NamedTuple):
    path: str
    version_line: str
    version: tuple[int, int]


@functools.cache
def _bash_on_path() -> RealBash:
    """The bash on PATH by absolute path, with the first line of its `--version` and its major and minor version."""
    bash_path = shutil.which("bash")
    assert bash_path, "no bash on PATH"
    version_output = subprocess.run(
        [bash_path, "--version"], capture_output=True, text=True, check=True, timeout=SUBPROCESS_HANG_GUARD_SECONDS
    )
    version_pair = subprocess.run(
        [bash_path, "-c", 'printf "%s %s" "${BASH_VERSINFO[0]}" "${BASH_VERSINFO[1]}"'],
        capture_output=True,
        text=True,
        check=True,
        timeout=SUBPROCESS_HANG_GUARD_SECONDS,
    ).stdout.split()
    return RealBash(bash_path, version_output.stdout.splitlines()[0], (int(version_pair[0]), int(version_pair[1])))


def real_bash_version_line() -> str:
    """The `bash --version` first line of the bash `run_real_bash` runs, for a failure message."""
    return _bash_on_path().version_line


def run_real_bash(
    script: str, *, env: dict | None = None, isolated: bool = False, check: bool = True
) -> subprocess.CompletedProcess:
    """Run `script` under the bash on PATH. Every real-bash call in the shell-syntax-tree tests goes through here.

    Fails the test, naming the bash, when that bash is below the floor `_config.sh` defines, so a hiding
    old bash shows as a floor failure and not as a comparison diff.
    With `isolated`, the script runs as `env -i PATH=<empty directory> bash --norc --noprofile -c`
    from that directory, so only builtins and functions the script defines can run. `env` must then be None.
    A `check` of False returns a nonzero exit instead of failing the test.
    """
    real_bash = _bash_on_path()
    floor = _floor_constants(_CONFIG_SH)
    if real_bash.version < floor:
        pytest.fail(
            f"{real_bash.version_line} is below the bash {floor[0]}.{floor[1]} floor"
            f" that {_CONFIG_SH.name} defines; put a bash at or above it first on PATH"
        )
    bash_argv = [real_bash.path, "--norc", "--noprofile", "-c", script]
    run_kwargs = {"capture_output": True, "check": False, "stdin": subprocess.DEVNULL, "timeout": SUBPROCESS_HANG_GUARD_SECONDS}
    if isolated:
        assert env is None, "an isolated run takes no env"
        with tempfile.TemporaryDirectory() as empty_directory:
            result = subprocess.run(
                ["/usr/bin/env", "-i", f"PATH={empty_directory}", *bash_argv], cwd=empty_directory, **run_kwargs
            )
    else:
        result = subprocess.run(bash_argv, env=env, **run_kwargs)
    if check:
        assert result.returncode == 0, f"{real_bash.version_line} exited {result.returncode}: {result.stderr!r}"
    return result


def run_module(tree_json: bytes, projection: str = "words", *, script_path: Path = MODULE_PATH, env: dict | None = None):
    """Run the module under `python3 -I -S`, the flags that isolate it from the caller's site and path settings."""
    return subprocess.run(
        [sys.executable, "-I", "-S", str(script_path), projection],
        input=tree_json,
        capture_output=True,
        env=env,
        check=False,
        timeout=SUBPROCESS_HANG_GUARD_SECONDS,
    )


def project_words(command: str | bytes, *, env: dict | None = None) -> subprocess.CompletedProcess:
    """`command` through real shfmt and then the `words` projection. Fails the test when shfmt rejects it."""
    parsed = run_shfmt(command, env=env)
    assert parsed.returncode == 0, f"{shfmt_exit_note(parsed)} on {command!r}"
    return run_module(parsed.stdout, env=env)


def project_git_records(command: str) -> subprocess.CompletedProcess:
    """`command` through real shfmt and then the `git-records` projection. Fails the test when shfmt rejects it."""
    parsed = run_shfmt(command)
    assert parsed.returncode == 0, f"{shfmt_exit_note(parsed)} on {command!r}"
    return run_module(parsed.stdout, "git-records")


def git_records(command: str) -> list[str]:
    """The `git-records` lines of `command`."""
    projected = project_git_records(command)
    assert projected.returncode == 0, (projected.returncode, projected.stderr)
    return projected.stdout.decode("utf-8").split("\n")[:-1]


# Each realistic command, and the gated commands whose words its projection must carry.
SMOKE_COMMANDS = {
    "heredoc-body-substitution": (
        "gh pr create --title t --body \"$(cat <<'EOF'\n## Summary\n- one `x`\n\nIt's done.\nEOF\n)\"",
        [["gh", "pr", "create", "--title", "t", "--body", PRINTED_EXPANSION_PLACEHOLDER]],
    ),
    "heredoc-commit-message": ("git commit -F - <<'EOF'\nsubject\n\nbody line\nEOF", [["git", "commit", "-F", "-"]]),
    "and-chain": (
        "git add -A && git commit -m 'msg' && git push origin HEAD",
        [["git", "add", "-A"], ["git", "commit", "-m", "msg"], ["git", "push", "origin", "HEAD"]],
    ),
    "for-loop": (
        "for f in a b c; do gh pr create --body-file \"$f\"; done",
        [["gh", "pr", "create", "--body-file", PRINTED_EXPANSION_PLACEHOLDER]],
    ),
    "double-bracket-guard": (
        "[[ -f notes.md ]] && gh pr create --body-file notes.md",
        [["gh", "pr", "create", "--body-file", "notes.md"]],
    ),
}


def simple_commands(command: str) -> list[list[str]]:
    """The words of each simple command in `command`, in the module's order, as bash sees them.

    A blank line ends a command, so an empty word is indistinguishable from the separator and is dropped.
    """
    projected = project_words(command)
    assert projected.returncode == 0, (projected.returncode, projected.stderr)
    commands: list[list[str]] = []
    current: list[str] = []
    for line in projected.stdout.decode("utf-8").split("\n")[:-1]:
        if line:
            current.append(line)
        else:
            commands.append(current)
            current = []
    assert not current, "the projection ended a command without its blank line"
    return commands


# `w` prints its arguments NUL-terminated and then a newline, so bash's output splits into commands at newlines and words at NULs.
# `cat` is stubbed so a `$(cat <<'EOF' ...)` argument runs nothing.
BASH_COMMAND_PRELUDE = "w() { printf '%s\\0' \"$@\"; printf '\\n'; }; cat() { :; }\n"


def module_commands_without(command: str, nested_command_names: frozenset[str]) -> list[list[str]]:
    """The module's commands for `command`, less those in `nested_command_names`: in a substitution or on a pipe's left."""
    return [words for words in simple_commands(command) if not (words and words[0] in nested_command_names)]


def bash_commands(bash_command: str) -> list[list[str]]:
    """The commands real bash prints when it runs `bash_command`, whose command names carry a `w` before them."""
    result = run_real_bash(BASH_COMMAND_PRELUDE + bash_command, isolated=True, check=False)
    return [[word.decode("utf-8") for word in line.split(b"\0")[:-1]] for line in result.stdout.split(b"\n")[:-1]]


def differences_from_real_bash(command: str, bash_command: str, nested_command_names: frozenset[str]) -> list[str]:
    """What differs between the module's words for `command` and what bash prints for `bash_command`.

    A difference is another number of commands, another number of words in a command, or two words that differ.
    A module word holding the placeholder matches any bash word in its place.
    """
    bash_side = bash_commands(bash_command)
    module_side = module_commands_without(command, nested_command_names)
    if len(module_side) != len(bash_side):
        return [
            f"{len(module_side)} commands from the module and {len(bash_side)} from bash:"
            f" module {module_side!r}, bash {bash_side!r}"
        ]
    differences = []
    for index, (module_words, bash_words) in enumerate(zip(module_side, bash_side, strict=True)):
        if len(module_words) != len(bash_words):
            differences.append(
                f"command {index} has {len(module_words)} words from the module and {len(bash_words)} from bash:"
                f" {module_words!r} against {bash_words!r}"
            )
            continue
        differences.extend(
            f"command {index}: module word {module_word!r} against bash word {bash_word!r}"
            for module_word, bash_word in zip(module_words, bash_words, strict=True)
            if module_word != bash_word and PRINTED_EXPANSION_PLACEHOLDER not in module_word
        )
    return differences


MEMBER = "member"
AGREEMENT = "agreement"
HIDDEN = "hidden"
SHOWN = "shown"
RENAMED_FLAG = "renamed-flag"
AGREES = "agrees-with-bash"

MEMBER_OUTCOMES = frozenset({HIDDEN, SHOWN, RENAMED_FLAG})

FLAG_WORD = "-F"
PATH_WORD = "/dirty.md"
FLAG_AND_PATH = f"git commit {FLAG_WORD} {PATH_WORD}"
FLAG_AND_PATH_CALL = f"w {FLAG_AND_PATH}"


def holds_flag_and_path(command_words: list[str]) -> bool:
    """True when one command's words hold both the flag word and the path word, as a flag and its value do."""
    return FLAG_WORD in command_words and PATH_WORD in command_words



_AGREEMENT_SEEN_ON = "agrees on bash 5.3.20, differs on bash 3.2.57"
_FLUSH_COMMENT_SEEN_ON = "bash 5.3.20 and 3.2.57"
_FLUSH_AGREEMENT_SEEN_ON = "agrees on bash 5.3.20"
FLUSH_COMMENT_HEAD_WORDS = ("git", "commit", "-m")


class UnguardedDivergenceFixture(NamedTuple):
    """One input of the unguarded divergences: a member, or an agreement case that marks where they stop.

    A member is a shape the module accepts unguarded: its tree shows a command other than the one bash runs.
    No check refuses it, so a test pins what the module projects for it.

    A member's `outcome` is one of three:
    - HIDDEN: FLAG_WORD and PATH_WORD are absent from the words.
    - SHOWN: both are present in one command.
    - RENAMED_FLAG: `-$F` and PATH_WORD are in one command, and FLAG_WORD is absent.

    An agreement case holds the same text for bash in `bash_command`
    and the names of the module's commands nested in a substitution in `nested_command_names`.
    `seen_on` names the bash builds a member's hidden or shown line was run on.
    `visible_head_words` are words of a HIDDEN member's visible part, which one command must still hold.
    `unflushed_twin` is a member's text without the hiding `#`, which projects FLAG_WORD and PATH_WORD in one command.
    `visible_word_groups` is every word group `words` writes for a member that holds an array literal.
    """

    id: str
    kind: str
    command: str
    outcome: str
    seen_on: str
    bash_command: str | None = None
    nested_command_names: frozenset[str] = frozenset()
    visible_head_words: tuple[str, ...] = ()
    unflushed_twin: str | None = None
    visible_word_groups: tuple[tuple[str, ...], ...] | None = None


# Closing a member flips its case in every suite that reads this list.
# docs/design-decisions/tokenizing-gates-parse-with-shfmt.md § "Cut residual" records why the gates accept the members.
# An agreement case is no member: it is the floor-build check, which a bash that hides its flag-and-path call fails.
UNGUARDED_DIVERGENCE_FIXTURES = [
    UnguardedDivergenceFixture(
        "delimiter-mismatch-delimiter-quoted-in-a-non-last-part", MEMBER,
        f'cat <<E"O"F\n$({FLAG_AND_PATH})\nEOF\n', SHOWN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "delimiter-mismatch-double-quoted-delimiter-holding-a-backslash", MEMBER,
        f'cat <<"E\\$F"\nbody\nE$F\n{FLAG_AND_PATH}\nE\\$F\n', HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    # shfmt keeps the escape text of a `$'...'` or `$"..."` delimiter where bash decodes it, so the terminators differ.
    UnguardedDivergenceFixture(
        "delimiter-mismatch-ansi-c-delimiter-decoding-to-the-terminator", MEMBER,
        f"cat <<$'E\\x4fF'\nEOF\n{FLAG_AND_PATH}\nE\\x4fF\n", HIDDEN, "bash 5.3.20 and 3.2.57",
        visible_head_words=("cat",),
    ),
    UnguardedDivergenceFixture(
        "delimiter-mismatch-locale-delimiter-holding-a-backslash", MEMBER,
        f'cat <<$"E\\$F"\nbody\nE$F\n{FLAG_AND_PATH}\nE\\$F\n', HIDDEN, "bash 5.3.20 and 3.2.57",
        visible_head_words=("cat",),
    ),
    UnguardedDivergenceFixture(
        "heredoc-in-backtick-substitution-closing-on-the-opener-line", MEMBER,
        f"x=`: <<EOF`\n{FLAG_AND_PATH}\nEOF\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "heredoc-in-backtick-substitution-quoted-delimiter-that-is-a-command-line", MEMBER,
        f"x=`: <<'{FLAG_AND_PATH}'`\n{FLAG_AND_PATH}\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "heredoc-in-backtick-substitution-body-holding-a-bare-backtick", MEMBER,
        f"x=`cat <<'EOF'\n`\n{FLAG_AND_PATH}\nEOF\n`\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "extglob-pattern-holding-a-brace-substitution", MEMBER,
        f"shopt -s extglob\necho @(${{ {FLAG_AND_PATH}; }}|b)\n", HIDDEN, "bash 5.3.20, the only build with the form",
    ),
    UnguardedDivergenceFixture(
        "stdin-fed-to-an-interpreter-heredoc-to-a-shell", MEMBER,
        f"bash <<'EOF'\n{FLAG_AND_PATH}\nEOF\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "stdin-fed-to-an-interpreter-hand-off-across-statements", MEMBER,
        f"exec 3<<'EOF'\n{FLAG_AND_PATH}\nEOF\nbash <&3\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "stdin-fed-to-an-interpreter-that-is-not-a-shell", MEMBER,
        f"make -f - <<'EOF'\nall:\n\t{FLAG_AND_PATH}\nEOF\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-continuation-splitting-a-heredoc-terminator", MEMBER,
        f"cat <<EOF\nbody\nE\\\nOF\n{FLAG_AND_PATH}\nEOF\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-heredoc-body-whose-first-line-is-a-lone-backslash", MEMBER,
        f"cat <<EOF\n\\\nEOF\n{FLAG_AND_PATH}\nEOF\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-comment-ending-in-a-backslash-on-a-heredoc-opener-line", MEMBER,
        f"cat <<'EOF' # c \\\nX\nEOF\n{FLAG_AND_PATH}\nEOFX\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-quoted-heredoc-in-backticks-with-a-split-terminator", MEMBER,
        f"x=`cat <<'EOF'\nbody\nE\\\nOF\n{FLAG_AND_PATH}\nEOF\n`\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-single-quoted-words-split-inside-backticks", MEMBER,
        "x=`git commit '-\\\nF' '/dirty\\\n.md'`\n", HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-between-dollar-and-open-parenthesis", MEMBER,
        f'echo "$\\\n({FLAG_AND_PATH})"\n', HIDDEN, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-before-a-single-quoted-part-of-a-flag", MEMBER,
        "git commit -$\\\n'F' /dirty.md\n", RENAMED_FLAG, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-before-a-double-quoted-part-of-a-flag", MEMBER,
        'git commit -$\\\n"F" /dirty.md\n', RENAMED_FLAG, "bash 5.3.20 and 3.2.57",
    ),
    UnguardedDivergenceFixture(
        "backslash-newline-trailing-comment-ending-in-a-backslash", MEMBER,
        f"cd /x # c \\\n{FLAG_AND_PATH}\n", SHOWN, "bash 5.3.20 and 3.2.57",
        visible_head_words=("cd",),
    ),
    # A `#` flush against the end of a quote or expansion is a comment to shfmt and part of the word to bash,
    # so shfmt drops the rest of the line. The container's closer sits on a later line.
    UnguardedDivergenceFixture(
        "flush-comment-in-a-subshell", MEMBER,
        '( git commit -m "x"# -F /dirty.md\n)\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
    ),
    UnguardedDivergenceFixture(
        "flush-comment-in-a-quoted-command-substitution", MEMBER,
        'echo "$( git commit -m "x"# -F /dirty.md\n)"\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
    ),
    UnguardedDivergenceFixture(
        "flush-comment-in-a-process-substitution", MEMBER,
        'cat <( git commit -m "x"# -F /dirty.md\n)\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
    ),
    UnguardedDivergenceFixture(
        "flush-comment-in-backticks", MEMBER,
        'echo `git commit -m "x"# -F /dirty.md\n`\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
    ),
    UnguardedDivergenceFixture(
        "flush-comment-in-a-case-arm", MEMBER,
        'case x in x) git commit -m "x"# -F /dirty.md\n;; esac\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
    ),
    UnguardedDivergenceFixture(
        "flush-comment-after-an-expansion-in-a-subshell", MEMBER,
        "( git commit -m $x# -F /dirty.md\n)\n", HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
    ),
    UnguardedDivergenceFixture(
        "flush-comment-in-an-array-literal", MEMBER,
        f'x=( "a"# $({FLAG_AND_PATH})\n)\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        unflushed_twin=f'x=( "a" $({FLAG_AND_PATH})\n)\n',
        visible_word_groups=(("a",),),
    ),
    UnguardedDivergenceFixture(
        "flush-comment-in-a-declared-array-literal", MEMBER,
        f'declare -a x=( "a"# $({FLAG_AND_PATH})\n)\n', HIDDEN, _FLUSH_COMMENT_SEEN_ON,
        unflushed_twin=f'declare -a x=( "a" $({FLAG_AND_PATH})\n)\n',
        visible_word_groups=(("a",),),
    ),
    # The hidden words are plain elements, which bash keeps in the array and a later `"${x[@]}"` passes on.
    UnguardedDivergenceFixture(
        "flush-comment-hiding-plain-array-elements", MEMBER,
        f'x=( foo -m "x"# {FLAG_WORD} {PATH_WORD}\n)\ngit commit "${{x[@]}}"\n', HIDDEN, "bash 5.3.20",
        unflushed_twin=f'x=( foo -m "x" {FLAG_WORD} {PATH_WORD}\n)\ngit commit "${{x[@]}}"\n',
        visible_word_groups=(("foo", "-m", "x"), ("git", "commit", PRINTED_EXPANSION_PLACEHOLDER)),
    ),
    # A `#` right after an array literal's closing `)` hides the rest of the line at top level too.
    UnguardedDivergenceFixture(
        "flush-comment-after-array-literal-closer", MEMBER,
        f"x=(a)# ; {FLAG_AND_PATH}\n", HIDDEN, "bash 5.3.20",
        unflushed_twin=f"x=(a) ; {FLAG_AND_PATH}\n",
        visible_word_groups=(("a",),),
    ),
    # A `#` right after an extglob pattern's closing `)` hides the rest of the line in the same containers.
    # The extglob option is set on its own first line, since bash cannot parse the pattern in the same compound command.
    UnguardedDivergenceFixture(
        "flush-comment-after-extglob-closer", MEMBER,
        "shopt -s extglob\n( git commit -m @(a|b)# -F /dirty.md\n)\n", HIDDEN, "bash 5.3.20",
        visible_head_words=FLUSH_COMMENT_HEAD_WORDS,
        unflushed_twin="shopt -s extglob\n( git commit -m @(a|b) -F /dirty.md\n)\n",
    ),
    # The class's boundary for a quote or expansion before the `#`: it agrees with bash at top level and inside `{ }`.
    UnguardedDivergenceFixture(
        "agreement-flush-comment-at-top-level", AGREEMENT,
        'git commit -m "x"# -F /dirty.md\n', AGREES, _FLUSH_AGREEMENT_SEEN_ON,
        'w git commit -m "x"# -F /dirty.md\n',
    ),
    UnguardedDivergenceFixture(
        "agreement-flush-comment-in-braces", AGREEMENT,
        '{ git commit -m "x"# -F /dirty.md\n}\n', AGREES, _FLUSH_AGREEMENT_SEEN_ON,
        '{ w git commit -m "x"# -F /dirty.md\n}\n',
    ),
    UnguardedDivergenceFixture(
        "agreement-flush-comment-after-an-expansion-at-top-level", AGREEMENT,
        "git commit -m $x# -F /dirty.md\n", AGREES, _FLUSH_AGREEMENT_SEEN_ON,
        "w git commit -m $x# -F /dirty.md\n",
    ),
    UnguardedDivergenceFixture(
        "agreement-command-substitution-closer-in-an-unquoted-assignment", AGREEMENT,
        f"x=$(cat <<'EOF'\n1)\n{FLAG_AND_PATH_CALL}\nEOF\n)\necho done\n", AGREES, _AGREEMENT_SEEN_ON,
        f"x=$(cat <<'EOF'\n1)\n{FLAG_AND_PATH_CALL}\nEOF\n)\nw echo done\n", frozenset({"cat"}),
    ),
    UnguardedDivergenceFixture(
        "agreement-command-substitution-closer-in-an-export", AGREEMENT,
        f"export x=$(cat <<'EOF'\n1)\n{FLAG_AND_PATH_CALL}\nEOF\n)\necho done\n", AGREES, _AGREEMENT_SEEN_ON,
        f"export x=$(cat <<'EOF'\n1)\n{FLAG_AND_PATH_CALL}\nEOF\n)\nw echo done\n", frozenset({"cat"}),
    ),
    UnguardedDivergenceFixture(
        "agreement-process-substitution-closer", AGREEMENT,
        f"diff <(cat <<'EOF'\n1)\n{FLAG_AND_PATH_CALL}\nEOF\n) /dev/null\n", AGREES, _AGREEMENT_SEEN_ON,
        f"w diff <(cat <<'EOF'\n1)\n{FLAG_AND_PATH_CALL}\nEOF\n) /dev/null\n", frozenset({"cat"}),
    ),
    UnguardedDivergenceFixture(
        "agreement-parameter-default-closer", AGREEMENT,
        f"y=${{x:-$(cat <<'EOF'\n}}\n{FLAG_AND_PATH_CALL}\nEOF\n)}}\necho done\n", AGREES, _AGREEMENT_SEEN_ON,
        f"y=${{x:-$(cat <<'EOF'\n}}\n{FLAG_AND_PATH_CALL}\nEOF\n)}}\nw echo done\n", frozenset({"cat"}),
    ),
    UnguardedDivergenceFixture(
        "agreement-array-subscript-closer", AGREEMENT,
        f"a[$(cat <<'EOF'\n1]\n{FLAG_AND_PATH_CALL}\nEOF\n)]=1\necho done\n", AGREES, _AGREEMENT_SEEN_ON,
        f"a[$(cat <<'EOF'\n1]\n{FLAG_AND_PATH_CALL}\nEOF\n)]=1\nw echo done\n", frozenset({"cat"}),
    ),
    UnguardedDivergenceFixture(
        "agreement-one-line-opener-closing-the-substitution", AGREEMENT,
        f"x=$(: <<EOF)\n{FLAG_AND_PATH_CALL}\nEOF\necho done\n", AGREES, _AGREEMENT_SEEN_ON,
        f"x=$(: <<EOF)\n{FLAG_AND_PATH_CALL}\nEOF\nw echo done\n", frozenset({":"}),
    ),
]  # fmt: skip

UNGUARDED_DIVERGENCE_MEMBERS = [fixture for fixture in UNGUARDED_DIVERGENCE_FIXTURES if fixture.kind == MEMBER]
UNGUARDED_DIVERGENCE_AGREEMENT_CASES = [fixture for fixture in UNGUARDED_DIVERGENCE_FIXTURES if fixture.kind == AGREEMENT]


def iter_objects(tree) -> Iterator[dict]:
    """Every JSON object in `tree`, at any depth, whatever struct or field holds it."""
    stack = [tree]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            yield value
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)


class ChildPosition(NamedTuple):
    """One place a command can sit: a template with a `{command}` site, and the node types it exercises as holders.

    `git_in_group` and `cd_in_group` are the in-group `git-records` gives a git write and a `cd` in that place.
    """

    construct: str
    template: str
    holder_types: frozenset
    git_in_group: bool
    cd_in_group: bool


def _row(
    construct: str, template: str, *holder_types: str, git_in_group: bool = False, cd_in_group: bool = True
) -> ChildPosition:
    return ChildPosition(construct, template, frozenset(holder_types), git_in_group, cd_in_group)


# Each row puts a command into one child position of a construct. A row's holder types are the node
# types the command sits under, on the path from the tree's root to it.
CHILD_POSITION_MATRIX = [
    _row("top-level statement", "{command}", "File", "CallExpr", cd_in_group=False),
    _row("left of &&", "{command} && true", "BinaryCmd", cd_in_group=False),
    _row("right of &&", "true && {command}", "BinaryCmd", cd_in_group=False),
    _row("left of ||", "{command} || true", "BinaryCmd", cd_in_group=False),
    _row("right of ||", "true || {command}", "BinaryCmd"),
    _row("left of a pipe", "{command} | cat", "BinaryCmd"),
    _row("right of a pipe", "cat | {command}", "BinaryCmd"),
    _row("right of |&", "cat |& {command}", "BinaryCmd"),
    _row("after a semicolon", "true; {command}", "File", cd_in_group=False),
    _row("backgrounded statement", "{command} &", "File"),
    _row("negated statement", "! {command}", "File"),
    _row("subshell", "( {command} )", "Subshell", git_in_group=True),
    _row("brace group", "{ {command}; }", "Block"),
    _row("time", "time {command}", "TimeClause"),
    _row("coprocess", "coproc {command}", "CoprocClause", git_in_group=True),
    _row("named coprocess", "coproc N { {command}; }", "CoprocClause", "Block", git_in_group=True),
    _row("function body", "f() { {command}; }", "FuncDecl", "Block", git_in_group=True),
    _row("function body subshell", "f() ( {command} )", "FuncDecl", "Subshell", git_in_group=True),
    _row("if condition", "if {command}; then true; fi", "IfClause"),
    _row("if body", "if true; then {command}; fi", "IfClause"),
    _row("elif condition", "if true; then true; elif {command}; then true; fi", "IfClause"),
    _row("else body", "if true; then true; else {command}; fi", "IfClause"),
    _row("while condition", "while {command}; do true; done", "WhileClause"),
    _row("while body", "while true; do {command}; done", "WhileClause"),
    _row("until condition", "until {command}; do true; done", "WhileClause"),
    _row("for body", "for i in 1; do {command}; done", "ForClause"),
    _row("for word list", "for i in $({command}); do true; done", "ForClause", "WordIter", "CmdSubst", git_in_group=True),
    _row("select body", "select i in 1; do {command}; done", "ForClause"),
    _row(
        "c-style for condition", "for ((i=0; i<$({command}); i++)); do true; done",
        "CStyleLoop", "CmdSubst", "BinaryArithm", git_in_group=True,
    ),
    _row("case subject", "case $({command}) in a) true;; esac", "CaseClause", "CmdSubst", git_in_group=True),
    _row("case pattern", "case x in $({command})) true;; esac", "CaseClause", "CmdSubst", git_in_group=True),
    _row("case body", "case x in a) {command};; esac", "CaseClause"),
    _row(
        "double-bracket operand", "[[ $({command}) == x ]]",
        "TestClause", "BinaryTest", "Word", "CmdSubst", git_in_group=True,
    ),
    _row(
        "double-bracket unary operand", "[[ -n $({command}) ]]",
        "TestClause", "UnaryTest", "Word", "CmdSubst", git_in_group=True,
    ),
    _row(
        "double-bracket parenthesized operand", "[[ ( -n $({command}) ) ]]",
        "TestClause", "ParenTest", "UnaryTest", "Word", "CmdSubst", git_in_group=True,
    ),
    _row(
        "arithmetic command", "(( $({command}) + 1 ))",
        "ArithmCmd", "BinaryArithm", "Word", "CmdSubst", git_in_group=True,
    ),
    _row(
        "arithmetic unary operand", "(( -$({command}) ))",
        "ArithmCmd", "UnaryArithm", "Word", "CmdSubst", git_in_group=True,
    ),
    _row(
        "arithmetic parenthesized operand", "(( ($({command})) ))",
        "ArithmCmd", "ParenArithm", "Word", "CmdSubst", git_in_group=True,
    ),
    _row("let", "let x=$({command})", "LetClause", "Word", "CmdSubst", git_in_group=True),
    _row("arithmetic expansion", "echo $(( $({command}) ))", "ArithmExp", "Word", "CmdSubst", git_in_group=True),
    _row("bracket arithmetic expansion", "echo $[ $({command}) ]", "ArithmExp", "Word", "CmdSubst", git_in_group=True),
    _row("command substitution", "echo $({command})", "CmdSubst", git_in_group=True),
    _row("backticks", "echo `{command}`", "CmdSubst", git_in_group=True),
    _row("double-quoted substitution", 'echo "$({command})"', "DblQuoted", "CmdSubst", git_in_group=True),
    _row("input process substitution", "cat <({command})", "ProcSubst", git_in_group=True),
    _row("output process substitution", "tee >({command})", "ProcSubst", git_in_group=True),
    _row("assignment value", "x=$({command})", "CallExpr", "CmdSubst", git_in_group=True),
    _row("assignment prefix of a command", "X=$({command}) true", "CallExpr", "CmdSubst", git_in_group=True),
    _row("array element", "x=($({command}))", "CallExpr", "CmdSubst", git_in_group=True),
    _row("indexed array element", "x=([1]=$({command}))", "CallExpr", "CmdSubst", git_in_group=True),
    _row("declaration argument", "declare x=$({command})", "DeclClause", "CmdSubst", git_in_group=True),
    _row("redirect target", "true > $({command})", "CallExpr", "CmdSubst", git_in_group=True),
    _row(
        "unquoted heredoc body substitution", "cat <<EOF\n$({command})\nEOF\n", "CallExpr", "CmdSubst", git_in_group=True
    ),
    _row("unquoted heredoc body backticks", "cat <<EOF\n`{command}`\nEOF\n", "CallExpr", "CmdSubst", git_in_group=True),
    _row("command argument", "echo $({command})", "CallExpr", "CmdSubst", git_in_group=True),
    _row("parameter default", "echo ${x:-$({command})}", "ParamExp", "CmdSubst", git_in_group=True),
    _row("parameter replacement", "echo ${x/$({command})/y}", "ParamExp", "CmdSubst", git_in_group=True),
    _row("parameter slice offset", "echo ${x:$({command}):1}", "ParamExp", "CmdSubst", "Word", git_in_group=True),
    _row("parameter index", "echo ${a[$({command})]}", "ParamExp", "CmdSubst", "Word", git_in_group=True),
]  # fmt: skip

COMMAND_HOLDING_TYPES = frozenset().union(*(row.holder_types for row in CHILD_POSITION_MATRIX))

# Cells two constructs deep, which the real-bash `cd` check runs beside the matrix rows.
DEPTH_TWO_CD_NESTINGS = {
    "an && list inside braces": "{ true && {command}; }",
    "a cd in an if condition inside a function body": "f() { if {command}; then true; fi; }; f",
    "a cd list inside a subshell inside braces": "{ ( {command} && true ); }",
}


class WordPosition(NamedTuple):
    """One command with words in or beside a word group, and every word group `words` writes for it."""

    id: str
    command: str
    word_groups: tuple[tuple[str, ...], ...]


def _position_row(row_id: str, command: str, *word_groups: tuple[str, ...]) -> WordPosition:
    return WordPosition(row_id, command, word_groups)


_EXPANSION = PRINTED_EXPANSION_PLACEHOLDER
_BODY_FILE_GROUP = ("--body-file", "/y")
# The words of `gh pr create "${a[@]}"`, which passes an array or a loop variable on.
_PR_CREATE_WITH_ONE_EXPANSION = ("gh", "pr", "create", _EXPANSION)
_PASSES_THE_ARRAY_ON = 'gh pr create "${a[@]}"'

# Each row's command runs `gh pr create`.
# A row whose id starts `run-time-argument-` pins a gap: no word group holds a literal flag word together with its path.
# Closing the gap for such a row changes its words.
WORD_POSITION_TABLE = [
    _position_row(
        "array-spaced", f"a=( --body-file /y ); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-multi-line", f"a=(\n  --body-file\n  /y\n)\n{_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-append-spaced", f"a+=( --body-file /y ); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-append-multi-line", f"a+=(\n  --body-file\n  /y\n)\n{_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-flag-against-the-paren", f"a=(--body-file /y); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-append-flag-against-the-paren", f"a+=(--body-file /y); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "declare-array-spaced", f"declare -a a=( --body-file /y ); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "declare-array-multi-line", f"declare -a a=(\n  --body-file\n  /y\n)\n{_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "local-array-spaced", f"local -a a=( --body-file /y ); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "local-array-multi-line", f"local -a a=(\n  --body-file\n  /y\n)\n{_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "for-list", 'for w in --body-file /y; do gh pr create "$w"; done',
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "select-list", 'select w in --body-file /y; do gh pr create "$w"; done',
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-ending-in-the-flag-before-a-later-command", f"a=( --title --body-file ); {_PASSES_THE_ARRAY_ON}",
        ("--title", "--body-file"), _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "for-list-ending-in-the-flag-before-a-later-command",
        'for w in --title --body-file; do gh pr create "$w"; done',
        ("--title", "--body-file"), _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "array-mixing-valued-and-valueless-elements",
        f"a=([0]=--body-file [1]= [2]=/y); {_PASSES_THE_ARRAY_ON}",
        _BODY_FILE_GROUP, _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row("all-valueless-array", f"a=([0]= [1]=); {_PASSES_THE_ARRAY_ON}", _PR_CREATE_WITH_ONE_EXPANSION),
    _position_row("empty-array", f"a=(); {_PASSES_THE_ARRAY_ON}", _PR_CREATE_WITH_ONE_EXPANSION),
    _position_row("bare-for", 'for w; do gh pr create "$w"; done', _PR_CREATE_WITH_ONE_EXPANSION),
    _position_row(
        "quoted-prose-element", f'a=( "fix the -F flag" ); {_PASSES_THE_ARRAY_ON}',
        ("fix the -F flag",), _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-array-ending-in-the-flag-with-the-path-typed-after",
        'a=( --body-file ); gh pr create "${a[@]}" /y',
        ("--body-file",), ("gh", "pr", "create", _EXPANSION, "/y"),
    ),
    _position_row(
        "run-time-argument-array-ending-in-the-flag-with-the-path-appended",
        f"a=( --body-file ); a+=( /y ); {_PASSES_THE_ARRAY_ON}",
        ("--body-file",), ("/y",), _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-xargs-fed-from-a-file", "xargs gh pr create --body-file < paths.txt",
        ("xargs", "gh", "pr", "create", "--body-file"),
    ),
    _position_row(
        "run-time-argument-xargs-fed-from-a-here-string", 'xargs gh pr create <<< "--body-file /y"',
        ("xargs", "gh", "pr", "create"),
    ),
    _position_row(
        "run-time-argument-xargs-fed-from-a-heredoc", "xargs gh pr create <<'EOF'\n--body-file /y\nEOF\n",
        ("xargs", "gh", "pr", "create"),
    ),
    _position_row(
        "run-time-argument-read-fed-from-a-heredoc",
        f"read -r -a a <<'EOF'\n--body-file /y\nEOF\n{_PASSES_THE_ARRAY_ON}",
        ("read", "-r", "-a", "a"), _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-mapfile-fed-from-a-heredoc",
        f"mapfile -t a <<'EOF'\n--body-file\n/y\nEOF\n{_PASSES_THE_ARRAY_ON}",
        ("mapfile", "-t", "a"), _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-unquoted-cat-of-a-heredoc", "gh pr create $(cat <<'EOF'\n--body-file /y\nEOF\n)",
        _PR_CREATE_WITH_ONE_EXPANSION, ("cat",),
    ),
    _position_row(
        "run-time-argument-flag-in-a-fallback-expansion", "gh pr create ${x:- --body-file /y }",
        _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-flag-in-an-alternate-expansion", 'gh pr create ${BODY:+--body-file "$BODY"}',
        _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-unquoted-scalar-variable", 'opts="--body-file /y"; gh pr create $opts',
        _PR_CREATE_WITH_ONE_EXPANSION,
    ),
    _position_row(
        "run-time-argument-quoted-prose-in-a-plain-assignment",
        'msg="fix the -F flag"; gh pr create --title "$msg"',
        ("gh", "pr", "create", "--title", _EXPANSION),
    ),
    _position_row(
        "run-time-argument-quoted-prose-in-a-declaration",
        'declare msg="fix the -F flag"; gh pr create --title "$msg"',
        ("gh", "pr", "create", "--title", _EXPANSION),
    ),
]  # fmt: skip
