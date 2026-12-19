"""The harness, fixtures, payload builders, deny texts and case tables that the adapter's attribution, gate, shim, install
and translation test files share, in both test trees.

Every planted active-set entry comes from `plant_entry`, which the hooks test tree's `_cursor_active_set` module defines
and which spells the entry format out as literals: the shim writes that format outside the process under test, so a test
that took it from the shim's own constants would pass whatever the shim wrote. The lines `status` and `check` print are
spelled out here the same way."""

from __future__ import annotations

import copy
import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, HOOKS_DIR, init_git_repo

from ._cursor_shim_helpers import CANARY, PROCESS_TIMEOUT_SECONDS, SHIM_LOADER_PRELUDE, _scratch, _workspace, run_shim_program

sys.path.insert(0, str(CLAUDE_DIR))
# The entry format and the allowlist table live in the hooks test tree, which the gate-matrix tests also import, so the two
# trees import one way. Each name is re-exported for the scripts tests that import it from here.
from hooks.tests._cursor_active_set import (  # noqa: E402, F401 (the sys.path entry above; the re-exports)
    ACTIVE_SET_DIR,
    AGENT_TOOLS_RECORD_KEY,
    AGENT_TOOLS_TABLE,
    CODE_WRITER_TYPE,
    ENTRY_FIELD_MAX_CHARS,
    ENTRY_HOST_KEY,
    ENTRY_ID_KEY,
    ENTRY_MAX_BYTES,
    ENTRY_TYPE_KEY,
    NO_BASH_TYPE,
    PARENT_ID,
    PERMISSIVE_TYPE,
    PLAN_WRITER_TYPE,
    REVIEW_ONLY_TYPE,
    STALE_ENTRY_HEADING_TEXT,
    UNATTRIBUTED_HEADING_TEXT,
    WEB_TOOLS_TYPE,
    HoldsStateDir,
    entry_file_name,
    plant_entry,
    set_dir,
)
from hooks.tests._cursor_payloads import (  # noqa: E402 (the import needs the sys.path entry above)
    ShimEnv,
    build_spec,
    file_tool_payload,
    hook_args,
    load_json,
    make_shim_env,
    read_log_lines,
    recorded_tool_paths,
    run_shim,
    shell_pre_payload,
    shim_json,
    shim_process_env,
    without_git_environment,
    write_hook_script,
)

ADAPTER_DIR = CLAUDE_DIR / "scripts" / "cursor-adapter"
GATE = ADAPTER_DIR / "gate-agent-tools.sh"
TOOL_MAP_JSON = ADAPTER_DIR / "tool-map.json"

# The prefix of a publisher's temporary entry name.
ENTRY_TEMP_PREFIX = ".entry-"

ROOT_ID = "conv-0000-4000-8000-11"
CHILD_ID = "conv-0000-4000-8000-13"
NESTED_CHILD_ID = "conv-0000-4000-8000-14"
# A recorded Cursor `subagent_id` shape of 85 characters.
LONG_SUBAGENT_ID = "toolu_" + "a1B2c3D4e5" * 7 + "f6G7h8I9j"
assert len(LONG_SUBAGENT_ID) == 85

# A type the allowlist table does not hold, and the plan-writer and no-Bash types as a deny names them, JSON-quoted.
ABSENT_TYPE = "cursor-builtin-explorer"
PLAN_WRITER_QUOTED = f'"{PLAN_WRITER_TYPE}"'
NO_BASH_QUOTED = f'"{NO_BASH_TYPE}"'

UNATTRIBUTED_TEXT = "its conversation holds no active-subagent entry"
UNREADABLE_TEXT = "an active-set entry of its conversation is unreadable"
# The stale-entry sentence that follows an agent-keyed hook's deny and that the agent tools gate's Agent-class deny carries
# itself: its cause clause, which the running-sibling sentence below stands beside.
STALE_ENTRY_SENTENCE_TEXT = "the entry is stale, and the engineer starts a new conversation"
# The sentence the shim appends to an agent-keyed hook's deny and to the agent tools gate's Agent-class deny when the
# parent's set holds two or more distinct agent types.
RUNNING_SIBLING_TEXT = (
    "Another possible cause is a subagent of that type running beside the calling subagent under the same conversation. "
    "If your task cannot finish without this call, retry it once, and if it is denied again, stop and return to your "
    "dispatcher, naming the type or types this deny names."
)
# The agent tools gate's deny: the clause before its denying types, and the rule sentence of its Agent-class (`any`) rule
# and of its rule for every other tool (`every`).
GATE_DENYING_TYPES_TEXT = "to the active subagent type(s)"
GATE_ANY_RULE_SENTENCE = "An Agent or Task call is denied when any active subagent type of this conversation is not permitted it."
GATE_EVERY_RULE_SENTENCE = "The call is denied because no active subagent type of this conversation is permitted the tool."
# The gate's fault denies: a failed source of _lib.sh, and a payload whose entries or table it cannot read.
GATE_BOOTSTRAP_FAULT_TEXT = "could not source _lib.sh"
GATE_MALFORMED_FAULT_TEXT = "could not read the call's active-set entries or the allowlist table from the payload."
# `_lib_emit_deny`'s stderr fallback when jq is missing, fails or times out, so the deny cannot be encoded as JSON.
GATE_JQ_UNAVAILABLE_TEXT = "could not encode its deny reason: jq is missing from PATH, failed, or timed out"

# The attribution entries' and the `classify` entry's registration labels in the shim's log, and the `entry` tokens of a
# subagentStart that published no entry, of one that did, and of the four results of a subagentStop.
ATTRIBUTE_START_LABEL = "attribute-start"
ATTRIBUTE_STOP_LABEL = "attribute-stop"
CLASSIFY_LABEL = "classify"
ENTRY_MALFORMED = "malformed"
ENTRY_PUBLISH_FAILED = "publish-failed"
ENTRY_ADDED = "added"
ENTRY_REMOVED = "removed"
ENTRY_ABSENT = "absent"
ENTRY_BAD_KEYS = "bad-keys"
ENTRY_UNLINK_FAILED = "unlink-failed"
# Fragments of the lines `status` and `check` print: the no-parent flag, and a kept set's two read failures.
NO_PARENT_FLAG_TEXT = "carried no parent_agent_id"
UNREADABLE_ENTRY_REPORT_TEXT = "an unreadable entry"
SET_NOT_A_DIRECTORY_REPORT_TEXT = "its listing failed (ENOTDIR)"


def active_set_count_line(parent_id: str, count: int) -> str:
    """The line `status` prints for a set that holds entries."""
    return f"active set {parent_id}: {count} entry(s)"


def no_host_note_line(entries: int, sets: int) -> str:
    """The note `status` and `check` print for entries that name no host."""
    return (
        f"active set: {entries} entry(s) in {sets} set(s) name no host, so `check` keeps each. "
        "Removing a set's directory once Cursor has quit clears it"
    )


def removed_note_line(entries: int, sets: int) -> str:
    """The note `check` prints when it removed an entry or an emptied set directory."""
    return f"active set: removed {entries} entry(s) whose host has exited and {sets} emptied set(s)"


def temporary_entry_note_line(parent_id: str) -> str:
    """The note `check` prints for a set it kept because a publisher's temporary file remains in it."""
    return (
        f"active set {parent_id}: kept, it holds a temporary entry file that `check` does not remove. "
        "Removing the set's directory once Cursor has quit clears it"
    )


def temporary_entry_overflow_line(hidden_sets: int) -> str:
    """The line `check` prints after the capped temporary-entry notes, counting the sets whose note it left out."""
    return f"{hidden_sets} more active set(s) holding a temporary entry file not shown"


def unattributed_count_line(denied: int, added: int) -> str:
    """The line `status` prints when a call was denied as unattributed or a subagentStart added an entry."""
    return (
        f"unattributed-subagent denies: {denied} call(s) beside {added} subagentStart call(s) that added an entry; see the "
        f'Recovery entry "{UNATTRIBUTED_HEADING_TEXT}" in docs/cursor-adapter.md'
    )


# Delete targets, one per quoting class a translated `rm` must survive, keyed by case id.
DELETE_CASES = {
    "space": "dir with space/file name.txt",
    "single-quote": "it's/a file.txt",
    "double-quote": 'say "hi"/file.txt',
    "command-substitution": "$(touch pwned)/file.txt",
    "backtick": "`touch pwned`/file.txt",
    "newline": "line\nbreak/file.txt",
    "leading-dash": "-rf",
    "glob": "*?[a-z]/file*.txt",
    "non-ascii": "déjà/ファイル.txt",
}


def read_entry(env: ShimEnv, subagent_id: str, parent_id: str = PARENT_ID) -> dict:
    return json.loads((set_dir(env, parent_id) / entry_file_name(subagent_id)).read_text())


def set_names(env: ShimEnv, parent_id: str = PARENT_ID) -> list[str]:
    directory = set_dir(env, parent_id)
    return sorted(os.listdir(directory)) if directory.is_dir() else []


def clear_active_sets(env: HoldsStateDir) -> None:
    """Unlinks every entry file of every set, leaving the set directories."""
    for path in (env.state_dir / ACTIVE_SET_DIR).glob("*/*"):
        path.unlink()


class SignalRecorder:
    """A `signal_host` stand-in: it records each PID it is asked about and raises the result seeded for that PID."""

    def __init__(self, results: dict[int, BaseException | None]) -> None:
        self.results = results
        self.calls: list[int] = []

    def __call__(self, pid: int) -> None:
        self.calls.append(pid)
        result = self.results.get(pid)
        if result is not None:
            raise result


# A PID is a C int, whose maximum is 2**31 - 1, so `os.kill` raises OverflowError from this PID up.
FIRST_OVERFLOWING_PID = 2**31


def kill_probe_error(pid: int) -> BaseException:
    """The error a real `os.kill(pid, 0)` raises for `pid`, with ProcessLookupError standing in for an exited process.

    An OverflowError is not a dead host, so `host_is_running` keeps the entry it names.
    """
    return OverflowError() if pid >= FIRST_OVERFLOWING_PID else ProcessLookupError()


# Whether `check` keeps the entry that names each accepted PID row's host, keyed by the row id in `PID_GRAMMAR_EDGE_TABLE`.
# PID 2 fits a C int, so its probe finds an exited host and the entry goes. The ten-digit PID overflows a C int, which
# `host_is_running` does not take for an exited host, so it keeps the entry.
ACCEPTED_PID_ROW_ENTRY_KEPT = {"accepted-two": False, "accepted-ten-digits": True}


def _seed(adapter: types.ModuleType, monkeypatch: pytest.MonkeyPatch, results: dict) -> SignalRecorder:
    recorder = SignalRecorder(results)
    monkeypatch.setattr(adapter, "signal_host", recorder)
    return recorder


def _check(adapter: types.ModuleType, env):
    """The walk's report as `check` takes it: its `failures` and `notes` fields."""
    return adapter.walk_active_sets(str(env.state_dir), removing=True)


def _only_notes(report, *notes: str) -> None:
    """The walk reports no failure, and its notes are exactly `notes`."""
    assert report.failures == []
    assert report.notes == list(notes)


def gates_env(
    tmp_path: Path, *, table: object = AGENT_TOOLS_TABLE, tool_paths: dict | None = None, config_under_home: bool = False
) -> ShimEnv:
    """An install record holding the allowlist table, or none when `table` is None. With `config_under_home` the routed
    config dir is `<home>/.claude`, where `plant_traversal_canary` plants."""
    config_dir = tmp_path / "home" / ".claude" if config_under_home else tmp_path / "config"
    record = {
        "routed_config_dir": str(config_dir),
        "contract_version": "1",
        "tool_paths": tool_paths if tool_paths is not None else recorded_tool_paths(),
        "tool_map": load_json(TOOL_MAP_JSON),
    }
    if table is not None:
        record[AGENT_TOOLS_RECORD_KEY] = table
    env = make_shim_env(tmp_path, record=record)
    if not config_under_home:
        return env
    config_dir.mkdir(mode=0o700)
    (config_dir / "cursor-adapter-state").mkdir(mode=0o700)
    return dataclasses.replace(env, config_dir=config_dir)


def start_payload(
    root: Path,
    subagent_type: str,
    subagent_id: str = LONG_SUBAGENT_ID,
    *,
    conversation_id: str = PARENT_ID,
    parent_agent_id: object = ROOT_ID,
) -> dict:
    """A subagentStart in a recorded Cursor shape: the set keys on `conversation_id`, which differs from `parent_agent_id`."""
    payload = copy.deepcopy(build_spec("subagent_start", root).cursor)
    payload.update(
        conversation_id=conversation_id,
        subagent_id=subagent_id,
        subagent_type=subagent_type,
        parent_conversation_id=conversation_id,
        tool_call_id=subagent_id,
    )
    if parent_agent_id is None:
        payload.pop("parent_agent_id", None)
    else:
        payload["parent_agent_id"] = parent_agent_id
    return payload


def stop_payload(
    root: Path, subagent_type: str, subagent_id: object = LONG_SUBAGENT_ID, *, parent_id: object = PARENT_ID
) -> dict:
    payload = copy.deepcopy(build_spec("subagent_stop", root).cursor)
    payload.update(subagent_type=subagent_type, parent_agent_id=parent_id)
    if subagent_id is not None:
        payload["subagent_id"] = subagent_id
    return payload


def marked(payload: dict, parent_id: str = PARENT_ID, child_id: str = CHILD_ID) -> dict:
    """The payload as a subagent's call: its own conversation id, and its direct parent's in `parent_agent_id`."""
    return {**payload, "conversation_id": child_id, "parent_agent_id": parent_id}


def write_call(root: Path) -> dict:
    return file_tool_payload(root, "Write", str(root / "src" / "new.txt"))


def tool_call(root: Path, tool: str) -> dict:
    """A preToolUse payload for `tool`: Shell, Read, Write, Delete, Grep or Task."""
    if tool == "Shell":
        return shell_pre_payload(root, "echo hello")
    if tool == "Task":
        return copy.deepcopy(build_spec("task_pre", root).cursor)
    return file_tool_payload(root, tool, str(root / "src" / "target.txt"))


DENY_DOCUMENT = json.dumps(
    {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "no"}}
)


KEYED_STAND_IN_DIR = "keyed"


def started_marker(tmp_path: Path, agent_type: str) -> Path:
    """The file `keyed_stand_in` touches when a run of `agent_type` starts."""
    return tmp_path / KEYED_STAND_IN_DIR / f"started-{agent_type}"


def started_runs(tmp_path: Path) -> list[Path]:
    """Every `started_marker` the stand-in touched, one per type whose run started."""
    directory = tmp_path / KEYED_STAND_IN_DIR
    return sorted(directory.glob(started_marker(tmp_path, "*").name)) if directory.is_dir() else []


def keyed_stand_in(
    tmp_path: Path,
    denier: str,
    *,
    sleep_for: dict[str, float] | None = None,
    body_for: dict[str, str] | None = None,
    name: str = "deny-reviewer-tree-mutation.sh",
) -> Path:
    """A stand-in hook under an agent-keyed hook's file name, so the shim runs it once per type. It touches the run's
    `started_marker`, sleeps the seconds `sleep_for` names for its run's type, then runs the shell lines `body_for` names
    for that type, and denies as `denier`."""
    directory = tmp_path / KEYED_STAND_IN_DIR
    directory.mkdir(exist_ok=True)
    sleeps = "".join(f"  {agent_type}) sleep {seconds} ;;\n" for agent_type, seconds in (sleep_for or {}).items())
    bodies = "".join(f"  {agent_type})\n{lines}  ;;\n" for agent_type, lines in (body_for or {}).items())
    body = (
        "agent_type=$(jq -r .agent_type)\n"
        f'touch "${{0%/*}}/{started_marker(tmp_path, "$agent_type").name}"\n'
        f'case "$agent_type" in\n{sleeps}esac\n'
        f'case "$agent_type" in\n{bodies}esac\n'
        f'[ "$agent_type" = "{denier}" ] && printf \'%s\' \'{DENY_DOCUMENT}\'\n'
        "exit 0\n"
    )
    return write_hook_script(directory / name, body)


def attribution_args(event: str) -> list[str]:
    events = {"start": ("SubagentStart", ATTRIBUTE_START_LABEL), "stop": ("SubagentStop", ATTRIBUTE_STOP_LABEL)}
    claude_event, label = events[event]
    return hook_args(claude_event, mode="attribution", label=label, fail_closed=False)


def classify_args(script: Path | None = GATE, deadline: int = 10) -> list[str]:
    return hook_args("PreToolUse", mode="classify", label="classify", script=script, deadline=deadline)


def run_start(env: ShimEnv, tmp_path: Path, payload: dict) -> subprocess.CompletedProcess:
    return run_shim(env, payload, attribution_args("start"), cwd=_scratch(tmp_path))


def run_stop(env: ShimEnv, tmp_path: Path, payload: dict) -> subprocess.CompletedProcess:
    return run_shim(env, payload, attribution_args("stop"), cwd=_scratch(tmp_path))


def run_classify(env: ShimEnv, tmp_path: Path, payload: dict, script: Path | None = GATE) -> subprocess.CompletedProcess:
    return run_shim(env, payload, classify_args(script), cwd=_scratch(tmp_path))


def decision(result: subprocess.CompletedProcess) -> dict:
    assert result.returncode == 0, result.stderr.decode()
    return shim_json(result)


def assert_walk_fault_absorbed_silently(
    result: subprocess.CompletedProcess, env: ShimEnv, tmp_path: Path, start: dict
) -> None:
    """A subagentStart whose host walk faulted prints what the same start prints with no fault, writes nothing to stderr,
    and leaves the fault's message out of both streams and the log."""
    no_fault_dir = tmp_path / "no-fault"
    no_fault = run_start(gates_env(no_fault_dir), no_fault_dir, start)
    assert no_fault.returncode == 0, no_fault.stderr.decode()
    assert result.stderr == b""
    assert result.stdout == no_fault.stdout
    canary = CANARY.encode()
    assert canary not in result.stdout
    assert canary not in result.stderr
    assert CANARY not in env.log_path.read_text()


def is_deny(output: dict) -> bool:
    return output.get("permission") == "deny"


def last_line(env: ShimEnv) -> dict:
    lines = read_log_lines(env)
    assert lines, "the shim wrote no log line"
    return lines[-1]


PASSING_TOOLS = ("Read", "Grep")
# Entry files the reader must take as unreadable: each value fails the entry rule, so the call denies.
UNREADABLE_ENTRY_BYTES = {
    "not-json": b"{not json",
    "array": b"[]",
    "no-type": json.dumps({ENTRY_ID_KEY: "x"}).encode(),
    "empty-type": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: ""}).encode(),
    "no-id": json.dumps({ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    "empty-id": json.dumps({ENTRY_ID_KEY: "", ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    "number-type": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: 5}).encode(),
    "number-id": json.dumps({ENTRY_ID_KEY: 5, ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    # A planted file meets the grammar a publish does.
    "type-with-bidi-override": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: "plan\N{RIGHT-TO-LEFT OVERRIDE}writer"}).encode(),
    "id-with-bidi-override": json.dumps({ENTRY_ID_KEY: "x\N{RIGHT-TO-LEFT OVERRIDE}", ENTRY_TYPE_KEY: PERMISSIVE_TYPE}).encode(),
    "type-over-the-cap": json.dumps({ENTRY_ID_KEY: "x", ENTRY_TYPE_KEY: "a" * (ENTRY_FIELD_MAX_CHARS + 1)}).encode(),
}
# The entry-file inputs the beside-permissive rows run, one per reader branch: the bytes branch by its name and the open
# failure branch as `open-<errno>`. `read_marked_set` decides the set once, and the alone rows pin each other input.
BESIDE_PERMISSIVE_INPUTS = ["not-json", "open-EACCES"]


def _assert_unattributed(output: dict) -> None:
    assert is_deny(output), output
    assert UNATTRIBUTED_TEXT in output["agent_message"]
    assert "outcome unattributed" in output["agent_message"]
    assert f'Recovery entry "{UNATTRIBUTED_HEADING_TEXT}"' in output["agent_message"]


def _assert_unreadable(output: dict) -> None:
    assert is_deny(output), output
    assert UNREADABLE_TEXT in output["agent_message"]
    assert "outcome active-set-unreadable" in output["agent_message"]
    assert f'Recovery entry "{STALE_ENTRY_HEADING_TEXT}"' in output["agent_message"]


def _assert_stale_install(output: dict) -> None:
    assert is_deny(output), output
    assert "outcome stale-install" in output["agent_message"]


def _assert_unreadable_beside_permissive(tmp_path: Path, input_id: str, entry: str) -> None:
    """One readable `general-purpose` entry beside one unreadable entry, on the `classify` entry or an agent-keyed hook's
    entry, each running a stand-in that touches a mark when it starts. The unreadable deny stays outside the union, so the
    gated calls deny and no run starts, and Read and Grep pass."""
    env = gates_env(tmp_path)
    root = _workspace(tmp_path)
    plant_entry(env, PERMISSIVE_TYPE, "readable")
    unreadable = "unreadable"
    seams = {}
    if input_id in UNREADABLE_ENTRY_BYTES:
        plant_entry(env, PERMISSIVE_TYPE, unreadable, raw=UNREADABLE_ENTRY_BYTES[input_id])
    else:
        plant_entry(env, PERMISSIVE_TYPE, unreadable)
        seams = {"read": {"errno": input_id.removeprefix("open-"), "only": entry_file_name(unreadable)}}
    stand_in = keyed_stand_in(tmp_path, "")
    args = classify_args(stand_in) if entry == "classify" else hook_args("PreToolUse", script=stand_in)
    for tool in ["Write", "Delete", "Shell", *PASSING_TOOLS]:
        output = decision(run_with_seams(env, tmp_path, marked(tool_call(root, tool)), args, seams))
        if tool in PASSING_TOOLS:
            assert output == {}, (tool, output)
        else:
            _assert_unreadable(output)
    assert started_runs(tmp_path) == []


# A program, run as `python3 -I -S -c`, that loads the shim, replaces the seams the config names and runs `run`. The
# seams are module-level functions of the loaded shim, so a replacement reaches every call the shim makes.
SEAM_PROGRAM = (
    r"""
import errno, io, json, os, sys
config = json.loads(sys.argv[1])
shim = config["shim"]
"""
    + SHIM_LOADER_PRELUDE
    + r"""

def os_error(name):
    code = getattr(errno, name)
    return OSError(code, os.strerror(code))


seams = config.get("seams", {})
if "walk" in seams:
    walk = seams["walk"]

    def host_walk_pid(record, directory, deadline_at):
        if "marker" in walk:
            open(walk["marker"], "w").close()
        return walk["pid"]

    namespace["host_walk_pid"] = host_walk_pid
if "list" in seams:
    def list_active_set(directory):
        raise os_error(seams["list"])

    namespace["list_active_set"] = list_active_set
if "read" in seams:
    real_read = namespace["read_active_entry"]
    failing = seams["read"]

    def read_active_entry(path):
        if not failing.get("only") or os.path.basename(path) == failing["only"]:
            if failing.get("remove_first"):
                os.unlink(path)
            raise os_error(failing["errno"])
        return real_read(path)

    namespace["read_active_entry"] = read_active_entry
if "unlink" in seams:
    def unlink_active_entry(path):
        raise os_error(seams["unlink"])

    namespace["unlink_active_entry"] = unlink_active_entry
if "create" in seams:
    real_open = os.open

    def failing_open(path, flags, mode=0o777, **keywords):
        if os.path.basename(str(path)).startswith(config["temp_prefix"]):
            raise os_error(seams["create"])
        return real_open(path, flags, mode, **keywords)

    namespace["os"] = type(sys)("os_with_a_failing_create")
    namespace["os"].__dict__.update(os.__dict__)
    namespace["os"].open = failing_open
if "flush" in seams:
    real_fdopen = os.fdopen

    class FullDisk(io.RawIOBase):
        def __init__(self, descriptor):
            self.descriptor = descriptor

        def writable(self):
            return True

        def write(self, data):
            raise os_error(seams["flush"])

        def close(self):
            if not self.closed:
                os.close(self.descriptor)
            super().close()

    def fdopen(descriptor, mode="r", *arguments, **keywords):
        if mode == "wb":
            return io.BufferedWriter(FullDisk(descriptor))
        return real_fdopen(descriptor, mode, *arguments, **keywords)

    namespace["os"] = type(sys)("os_with_a_full_disk")
    namespace["os"].__dict__.update(os.__dict__)
    namespace["os"].fdopen = fdopen
sys.exit(namespace["run"](config["argv"]))
"""
)


def run_with_seams(
    env: ShimEnv, tmp_path: Path, payload: dict, args: list[str], seams: dict
) -> subprocess.CompletedProcess:
    config = {"argv": args, "seams": seams, "temp_prefix": ENTRY_TEMP_PREFIX}
    return run_shim_program(tmp_path, env, SEAM_PROGRAM, config, payload)


TRACKED_FILE = "src/tracked.txt"
PLAN_FILE = ".claude/plans/plan.md"
MARKER_WRITE = "~/.claude/scripts/marker.sh write code-review"
MARKER_ACTIVATE = "~/.claude/scripts/marker.sh activate plan-review"
MARKER_REDIRECT = "printf x > ~/.claude/code-review-markers/forged"
LEDGER_APPEND = "~/.claude/scripts/review-ledger.sh append"
LEDGER_APPEND_QUOTE = f'{LEDGER_APPEND} --engineer-quote "ship it"'
DIFF_SIZE_ACK = "~/.claude/scripts/diff-size-ack.sh"


@dataclasses.dataclass(frozen=True)
class Call:
    """One reference call: the Cursor payload, the Claude-shaped payload written out apart from the shim, and the verdict
    pinned per entry class and for the unmarked run."""

    hook: str
    matcher: str
    cursor: Callable[[Path], dict]
    claude_tool: str
    claude_input: Callable[[Path], dict]
    deny_for: frozenset[str]


def _bash(command: str) -> tuple[Callable[[Path], dict], Callable[[Path], dict]]:
    return (lambda root: shell_pre_payload(root, command)), (lambda root: {"command": command})


SED_CURSOR, SED_CLAUDE = _bash(f"sed -i s/a/b/ {TRACKED_FILE}")
MARKER_CURSOR, MARKER_CLAUDE = _bash(MARKER_WRITE)
ACTIVATE_CURSOR, ACTIVATE_CLAUDE = _bash(MARKER_ACTIVATE)
REDIRECT_CURSOR, REDIRECT_CLAUDE = _bash(MARKER_REDIRECT)
APPEND_CURSOR, APPEND_CLAUDE = _bash(LEDGER_APPEND)
QUOTE_CURSOR, QUOTE_CLAUDE = _bash(LEDGER_APPEND_QUOTE)
ACK_CURSOR, ACK_CLAUDE = _bash(DIFF_SIZE_ACK)
BENIGN_SHELL_CURSOR, BENIGN_SHELL_CLAUDE = _bash(f"wc -l {TRACKED_FILE}")


def _delete_cursor(root: Path) -> dict:
    return file_tool_payload(root, "Delete", str(root / TRACKED_FILE))


def _delete_claude(root: Path) -> dict:
    """The command the shim's delete translation hands the hooks, written out here: `rm -- '<path>'`."""
    return {"command": f"rm -- '{root / TRACKED_FILE}'"}



def _write(relative: str, content: str = "new text\n") -> tuple[Callable[[Path], dict], Callable[[Path], dict]]:
    return (
        lambda root: file_tool_payload(root, "Write", str(root / relative), content=content),
        lambda root: {"file_path": str(root / relative), "content": content},
    )


TRACKED_WRITE_CURSOR, TRACKED_WRITE_CLAUDE = _write(TRACKED_FILE)
FINDINGS_CURSOR, FINDINGS_CLAUDE = _write("agent-reviews/staff-backend-engineer-1-slug.md")
NEW_FILE_CURSOR, NEW_FILE_CLAUDE = _write("src/created.txt")
PLAN_EDIT_CURSOR, PLAN_EDIT_CLAUDE = _write(PLAN_FILE)
MARKER_FILE_CURSOR, MARKER_FILE_CLAUDE = _write(".claude/code-review-markers/forged")
ACTIVE_D_CURSOR, ACTIVE_D_CLAUDE = _write(".claude/.plan-review-active.d/forged")
NARRATIVE_CURSOR, NARRATIVE_CLAUDE = _write(".claude/review-narrative-ledger/ledger.tsv")
ROSTER = frozenset({"review-only", "plan-writer", "code-writer"})
# Ledger state is barred to every subagent, so every entry class denies it and only the unmarked run passes.
EVERY_CLASS = frozenset({"review-only", "plan-writer", "code-writer", "general-purpose", "absent"})
WRITE_MATCHER = "Edit|Write|MultiEdit"

REFERENCE_CALLS = {
    "reviewer-sed-i": Call(
        "deny-reviewer-tree-mutation.sh", "Bash", SED_CURSOR, "Bash", SED_CLAUDE, frozenset({"review-only", "plan-writer"})
    ),
    "reviewer-tracked-write": Call(
        "deny-reviewer-tree-mutation.sh", WRITE_MATCHER, TRACKED_WRITE_CURSOR, "Edit", TRACKED_WRITE_CLAUDE,
        frozenset({"review-only"}),
    ),
    "reviewer-findings-write": Call(
        "deny-reviewer-tree-mutation.sh", WRITE_MATCHER, FINDINGS_CURSOR, "Write", FINDINGS_CLAUDE, frozenset()
    ),
    "plan-writer-off-plan-edit": Call(
        "deny-plan-writer-off-plan-writes.sh", WRITE_MATCHER, TRACKED_WRITE_CURSOR, "Edit", TRACKED_WRITE_CLAUDE,
        frozenset({"plan-writer"}),
    ),
    "plan-writer-off-plan-create": Call(
        "deny-plan-writer-off-plan-writes.sh", WRITE_MATCHER, NEW_FILE_CURSOR, "Write", NEW_FILE_CLAUDE,
        frozenset({"plan-writer"}),
    ),
    "plan-writer-plan-edit": Call(
        "deny-plan-writer-off-plan-writes.sh", WRITE_MATCHER, PLAN_EDIT_CURSOR, "Edit", PLAN_EDIT_CLAUDE, frozenset()
    ),
    "marker-write": Call("enforce-marker-script-shape.sh", "Bash", MARKER_CURSOR, "Bash", MARKER_CLAUDE, ROSTER),
    "marker-activate": Call("enforce-marker-script-shape.sh", "Bash", ACTIVATE_CURSOR, "Bash", ACTIVATE_CLAUDE, ROSTER),
    "markers-path-write": Call(
        "enforce-marker-script-shape.sh", WRITE_MATCHER, MARKER_FILE_CURSOR, "Write", MARKER_FILE_CLAUDE, ROSTER
    ),
    "active-d-write": Call("enforce-marker-script-shape.sh", WRITE_MATCHER, ACTIVE_D_CURSOR, "Write", ACTIVE_D_CLAUDE, ROSTER),
    "marker-redirect": Call("enforce-marker-script-shape.sh", "Bash", REDIRECT_CURSOR, "Bash", REDIRECT_CLAUDE, ROSTER),
    "ledger-append-quote": Call("enforce-marker-script-shape.sh", "Bash", QUOTE_CURSOR, "Bash", QUOTE_CLAUDE, EVERY_CLASS),
    # The roster arm (enforce-marker-script-shape.sh, the `LEDGER_APPEND_DENIAL_KIND=roster` branch).
    "ledger-append": Call("enforce-marker-script-shape.sh", "Bash", APPEND_CURSOR, "Bash", APPEND_CLAUDE, ROSTER),
    "narrative-ledger-write": Call(
        "enforce-marker-script-shape.sh", WRITE_MATCHER, NARRATIVE_CURSOR, "Write", NARRATIVE_CLAUDE, EVERY_CLASS
    ),
    "diff-size-ack": Call("require-diff-size-prompt.sh", "Bash", ACK_CURSOR, "Bash", ACK_CLAUDE, ROSTER),
    "benign-shell": Call("deny-reviewer-tree-mutation.sh", "Bash", BENIGN_SHELL_CURSOR, "Bash", BENIGN_SHELL_CLAUDE, frozenset()),
    # Pins an accepted gap: the gate does not inspect `rm`, so a Delete of a tracked file passes for every class, a plan-writer
    # included (the plan-writer gate's header lists it under Known gaps). A later closure of the gap must change this row.
    "delete-tracked-file": Call("deny-reviewer-tree-mutation.sh", "Bash", _delete_cursor, "Bash", _delete_claude, frozenset()),
}


HOOK_SCRATCH_EXEMPT_PREFIX = "/tmp/"  # deny-reviewer-tree-mutation.sh allows a write path starting with this literal text
OUTSIDE_SCRATCH_BASE = "/var/tmp"  # world-writable on macOS and Linux, and never under the exempt prefix


def workspace_repo(request: pytest.FixtureRequest) -> Path:
    """A git repo with a tracked file, a plan file and an ignored `agent-reviews/`, which the workspace root names.

    It sits outside the hook's scratch exemption, which pytest's `tmp_path` falls under by default on Linux, so a deny of a
    tracked path is a real verdict.
    """
    try:
        base = Path(tempfile.mkdtemp(prefix="cursor-gates-", dir=OUTSIDE_SCRATCH_BASE))
    except OSError:
        pytest.fail(f"this test needs a writable {OUTSIDE_SCRATCH_BASE} directory")
    request.addfinalizer(lambda: shutil.rmtree(base, ignore_errors=True))
    root = (base / "workspace").resolve()
    (root / "src").mkdir(parents=True)
    (root / ".claude" / "plans").mkdir(parents=True)
    (root / TRACKED_FILE).write_text("a\n")
    (root / PLAN_FILE).write_text("# plan\n")
    (root / ".gitignore").write_text("agent-reviews/\n")
    environment = without_git_environment(os.environ)
    init_git_repo(root, env=environment)
    for command in (["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True, env=environment)
    return root


def reference_verdict(env, root: Path, call: Call, agent: tuple[str, str] | None) -> tuple[str, str]:
    """The hook's own verdict and reason on the Claude-shaped payload, written out here and not taken from the shim.

    A root under the hook's scratch exemption would pass a write the hook denies, so such a root fails the run.
    """
    if str(root).startswith(HOOK_SCRATCH_EXEMPT_PREFIX):
        pytest.fail(f"fixture error: workspace {root} is under {HOOK_SCRATCH_EXEMPT_PREFIX}, which the hook exempts from denial")
    payload = {
        "hook_event_name": "PreToolUse",
        "session_id": PARENT_ID,
        "cwd": str(root),
        "tool_name": call.claude_tool,
        "tool_input": call.claude_input(root),
    }
    if agent is not None:
        payload["agent_type"], payload["agent_id"] = agent
    result = subprocess.run(
        [str(HOOKS_DIR / call.hook)],
        input=json.dumps(payload).encode(),
        capture_output=True,
        cwd=root,
        env=shim_process_env(env, {"CLAUDE_CONFIG_DIR": str(env.config_dir)}),
        check=False,
        timeout=PROCESS_TIMEOUT_SECONDS,
    )
    if result.returncode == 2:
        return "deny", result.stderr.decode()
    assert result.returncode == 0, result.stderr.decode()
    if not result.stdout.strip():
        return "pass", ""
    output = json.loads(result.stdout).get("hookSpecificOutput", {})
    return output.get("permissionDecision", "pass"), output.get("permissionDecisionReason", "")


def twin_verdict(env, tmp_path: Path, root: Path, call: Call, marked_call: bool, script: Path | None = None) -> dict:
    payload = call.cursor(root)
    if marked_call:
        payload = marked(payload)
    script = script or HOOKS_DIR / call.hook
    args = hook_args("PreToolUse", script=script, matcher=call.matcher, label=script.stem)
    return decision(run_shim(env, payload, args, cwd=_scratch(tmp_path)))


def reason_core(reason: str) -> str:
    """The hook's own reason without the `Blocked by <label> gate: ` lead the deny envelope adds."""
    return re.sub(r"^Blocked by [^:]+: ", "", reason.strip())
