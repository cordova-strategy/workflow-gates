"""Expected texts, a command, stubs, hook copies and a raw-payload hook runner for _lib.sh's shell parse path.

The constants are spelled out here and not read from _lib.sh, so a changed message fails the tests.
lib_text, probe_command and tree_real_shfmt_prints_for (through run_shfmt's production argv) read the sourced _lib.sh.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from helpers import (
    HOOKS_DIR,
    StubShfmt,
    build_path_without,
    installed_locale_where,
    write_prewarmed_stub,
    write_stub_shfmt,
)

from ._lib_sh_helpers import _LIB_SH, run_bash_after_sourcing
from ._shell_syntax_tree_runners import (
    MODULE_PATH,
    PRINTED_EXPANSION_PLACEHOLDER,
    call_expr,
    file_tree,
    position,
    run_shfmt,
    stmt,
    tree_json,
)
from .test_bash_floor import HOOKS_DOC_GATE_DEADLOCK_RECOVERY

INVALID_BASH_CLAUSE = (
    "shfmt rejected the command as invalid bash, or the command holds a carriage return,"
    " which shfmt reads differently from bash"
)
NO_COMMAND_WORDS_CLAUSE = (
    "the parse found no command words to check, as in a command of only comments or scalar assignments"
)
UNRECOGNIZED_TREE_CLAUSE = "shfmt printed a syntax tree that the projection module does not recognize"
NO_SHFMT_CLAUSE = "shfmt is not on PATH"
OVERSIZE_CLAUSE = "the command is over the 65536-byte parse cap"
PARSE_STEP_FAILED_CLAUSE = (
    "the parse step failed: shfmt exited with an error, or the parse rejected a command known to be valid bash"
)
PROBE_MISMATCH_CLAUSE = (
    "the parse of a fixed valid command printed other words than expected,"
    " so shfmt or the projection module differs from the build the hooks were written against,"
    " and the hooks keep running on this build and can miss a file a command passes by a flag, or a git write"
)
MODULE_OR_AWK_FAULT_CLAUSE = "the projection module or awk faulted (exit 2)"
NO_PYTHON3_OR_AWK_CLAUSE = "python3 or awk is not on PATH or not runnable"
NOT_LINKED_CLAUSE = "the projection module shell-syntax-tree.py is not linked into the hooks directory"

# The shfmt version the hooks require. Spelled out here, not read from _config.sh, so changing it there fails the tests.
# A version bump moves SHFMT_REQUIRED_VERSION, _config.sh's _SHFMT_REQUIRED_VERSION and tests.yml's pin together.
SHFMT_REQUIRED_VERSION = "3.14.0"
SHFMT_OLDER_VERSION = "3.13.9"
# SHFMT_NEWER_VERSION is far above any bump, so it stays newer than the required version.
SHFMT_NEWER_VERSION = "99.0.0"


def wrong_shfmt_version_clause(found_version: str) -> str:
    return (
        f"shfmt {found_version} is not the shfmt {SHFMT_REQUIRED_VERSION} these hooks require,"
        " so even on a command it parses they can miss a file passed by a flag"
    )


# The exit statuses a capped child ends with when its cap or a signal kills it. Spelled out here, not read from _lib.sh.
CAP_KILL_STATUSES = (124, 137, 143)


def cap_kill_clause(status: int) -> str:
    return f"shfmt or python3 was killed (exit {status}) by the parse cap or a signal"


def unlisted_status_clause(status: int) -> str:
    return (
        f"a tool in the parse or extraction step failed (exit {status}): python3, its cap wrapper, awk,"
        " or the temp file that awk's here-string can need"
    )


FILE_WORKAROUND = (
    "Write the content to a file in an earlier Bash call and pass it with the flag,"
    " or split the command into separate Bash calls."
)
_STOP_AND_ASK_WITH_THE_RECOVERY = (
    "stop and ask the user instead of working around this deny. For the recovery, see"
    f" {HOOKS_DOC_GATE_DEADLOCK_RECOVERY.text} in the claude-config repository."
)
TOOL_FAULT_SENTENCE = _STOP_AND_ASK_WITH_THE_RECOVERY.replace("stop", "Stop", 1)
VALID_BASH_SENTENCE = (
    f"If the command holds no carriage return and no rewrite gets it through, {_STOP_AND_ASK_WITH_THE_RECOVERY}"
)
NO_WORDS_SENTENCE = (
    "Keep the name of a gated command out of comments and scalar variable values."
    f" If the command does run a gated command, {_STOP_AND_ASK_WITH_THE_RECOVERY}"
)


def could_not_be_checked_lead(surface: str) -> str:
    return f"The {surface} command could not be checked"


def could_not_be_tokenized_lead(surface: str) -> str:
    return f"The {surface} command could not be tokenized"


def no_command_words_lead(surface: str) -> str:
    return f"The command text mentions {surface} and could not be checked"


# The flags each source-path extractor reads, as the deny reasons name them.
GH_BODY_SOURCE_FLAGS = "--body-file/--template/-F/-T"
GIT_COMMIT_MESSAGE_SOURCE_FLAGS = "-F/--file"

# A mutating `gh api` call whose `-F` value holds a variable and names no file.
API_REPLY_COMMAND_WITH_A_VARIABLE_FIELD = (
    'gh api repos/o/r/pulls/1/comments -X POST -f body=ok -F in_reply_to="$COMMENT_ID"'
)


def assert_unexpanded_path_reason(reason: str | None, surface: str, flags: str) -> None:
    """Assert `reason` is the shared deny for a source path that holds text the gates do not expand."""
    expected = (
        f"While checking the {surface} command, this gate read a value passed by {flags} in this Bash call as a path."
        " The value holds text this gate does not expand, such as a variable, a substitution or $'...' quoting,"
        " so no file can be located and scanned. If the flag belongs to another chained or substituted command,"
        " run that command in its own Bash call. Otherwise, if the command reads the value as a file, pass a literal"
        " path to a file whose final content an earlier Bash call wrote, because the gate reads the file before the"
        " command runs."
    )
    assert reason is not None and expected in reason, reason
    # The user never typed the placeholder, so the reason neither shows it nor asks for a file by that name.
    assert PRINTED_EXPANSION_PLACEHOLDER not in reason
    assert "Create the file" not in reason


TREE_WITHOUT_A_COMMAND = '{"Type":"File"}'
TREE_WITH_AN_UNKNOWN_TYPE = tree_json({**file_tree(stmt({"Type": "Mystery"})), "Pos": position()}).decode()
CLEAN_COMMAND_TREE = tree_json(file_tree(stmt(call_expr("git", "status")))).decode()
CLEAN_COMMAND_TREE_WORDS = "git\nstatus\n"
# Larger than a pipe buffer, so shfmt is still writing when the reader has gone.
TREE_LARGER_THAN_A_PIPE_BUFFER = '{"Type":"File","Name":"' + "x" * 100_000 + '"}'

# The reason in a `git-records` SENTINEL record.
NO_SUBCOMMAND = "could not determine the git subcommand"

MAX_PARSE_BYTES = 65_536
STDERR_MARKER = "DISTINCTIVE-MARKER-9f3a"
# Reads all of stdin first, so the shfmt in front of a stub never writes into a closed pipe.
DRAIN_STDIN = "IFS= read -r -d '' drained || true"
CRASHING_MODULE_SOURCE = (
    f'import sys\nsys.stderr.write("{STDERR_MARKER}\\n")\nraise RuntimeError("{STDERR_MARKER}")\n'
)

# _lib.sh and its config files, which a hand-built hooks directory holds beside any hook.
LIB_AND_CONFIG_FILE_NAMES = ("_lib.sh", "_config.sh", "config-keys.psv")


def copy_lib_without_module(destination: Path) -> Path:
    """Copy LIB_AND_CONFIG_FILE_NAMES into the new directory `destination`, with no projection module.

    Returns the copied _lib.sh.
    """
    destination.mkdir()
    for name in LIB_AND_CONFIG_FILE_NAMES:
        shutil.copy(HOOKS_DIR / name, destination / name)
    return destination / "_lib.sh"


def copy_lib_with_module(destination: Path) -> Path:
    """Copy LIB_AND_CONFIG_FILE_NAMES and shell-syntax-tree.py into the new directory `destination`.

    Returns the copied _lib.sh.
    """
    lib_copy = copy_lib_without_module(destination)
    shutil.copy(MODULE_PATH, destination / MODULE_PATH.name)
    return lib_copy


def copy_hook_beside_lib(destination: Path, hook: Path, *, module_source: str | None) -> Path:
    """Copy `hook` and the files it sources into the new directory `destination`.

    A `module_source` is written there as the projection module, and none leaves the module out.
    Returns the copied hook.
    """
    copy_lib_without_module(destination)
    shutil.copy(hook, destination / hook.name)
    if module_source is not None:
        (destination / MODULE_PATH.name).write_text(module_source)
    return destination / hook.name


def locale_that_counts_characters() -> str:
    return installed_locale_where(
        "[[ ${#1} -eq 1 ]]", "é",
        absent_message="no installed locale makes ${#1} count a two-byte character once",
    )  # fmt: skip


def path_with_stub_shfmt(stub_dir: Path, **stub_options) -> tuple[str, StubShfmt]:
    """A PATH whose first entry, `stub_dir`, holds a `write_stub_shfmt` stub, and that stub."""
    stub_dir.mkdir(exist_ok=True)
    stub = write_stub_shfmt(stub_dir / "shfmt", **stub_options)
    return f"{stub_dir}{os.pathsep}{os.environ['PATH']}", stub


def path_with_stub_shfmt_and_python3(stub_dir: Path, python3_body: str, **shfmt_options) -> str:
    """`path_with_stub_shfmt`'s PATH, with a `python3` shell stub that runs `python3_body` beside the stub shfmt."""
    path, _stub = path_with_stub_shfmt(stub_dir, **shfmt_options)
    write_prewarmed_stub(stub_dir / "python3", f"#!/bin/bash\n{python3_body}\n")
    return path


def failing_parse_stage_setup(failing_stage: str, stub_dir: Path) -> tuple[str, str | None]:
    """The PATH and module source that make `failing_stage` fail after writing STDERR_MARKER to stderr.

    A module source of None means the real module.
    Any other source goes in a hooks copy as the projection module.
    """
    if failing_stage == "shfmt":
        path, _stub = path_with_stub_shfmt(stub_dir, stderr_line=STDERR_MARKER, exit_status=1)
        return path, None
    if failing_stage == "python3":
        python3_body = f"{DRAIN_STDIN}\necho {STDERR_MARKER} >&2\nexit 1"
        return path_with_stub_shfmt_and_python3(stub_dir, python3_body, tree=CLEAN_COMMAND_TREE), None
    assert failing_stage == "module", failing_stage
    path, _stub = path_with_stub_shfmt(stub_dir, tree=CLEAN_COMMAND_TREE)
    return path, CRASHING_MODULE_SOURCE


def run_hook_reason_for_raw_payload(hook: Path, payload: bytes) -> str | None:
    """Like `run_hook_reason`, but writes `payload` to the hook's stdin as raw bytes, for a byte `json.dumps` cannot carry."""
    result = subprocess.run([str(hook)], input=payload, capture_output=True, check=False)
    if not result.stdout.strip():
        return None
    reply = json.loads(result.stdout)
    return reply["hookSpecificOutput"].get("permissionDecisionReason")


def path_without_python3_and_shfmt(farm_dir: Path) -> str:
    """A mirror of PATH, built in `farm_dir`, that holds neither tool."""
    farm_dir.mkdir()
    path = build_path_without("python3", farm_dir)
    (farm_dir / "shfmt").unlink(missing_ok=True)
    return path


def path_without_shfmt(farm_dir: Path) -> str:
    """A mirror of PATH, built in `farm_dir`, that holds no shfmt."""
    farm_dir.mkdir()
    return build_path_without("shfmt", farm_dir)


def path_without_python3(farm_dir: Path) -> str:
    """A mirror of PATH, built in `farm_dir`, that holds no python3."""
    farm_dir.mkdir()
    return build_path_without("python3", farm_dir)


def lib_text(tmp_path: Path, variable_name: str) -> str:
    """The value _lib.sh gives `variable_name` once sourced, under the real PATH and `tmp_path` as HOME."""
    result = run_bash_after_sourcing(
        _LIB_SH,
        f'printf "%s" "${variable_name}"',
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
    )
    assert result.returncode == 0 and result.stdout, f"reading {variable_name} from _lib.sh gave {result.stderr!r}"
    return result.stdout


def probe_command(tmp_path: Path) -> str:
    return lib_text(tmp_path, "_LIB_SHELL_PARSE_PROBE_COMMAND")


def tree_real_shfmt_prints_for(command: str) -> str:
    """Skips the calling test when shfmt is absent, and fails it under GITHUB_ACTIONS, as `run_shfmt` does."""
    parsed = run_shfmt(command)
    assert parsed.returncode == 0, parsed.stderr
    return parsed.stdout.decode()
