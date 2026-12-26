#!/usr/bin/env python3
"""Tracks where one /ready-for-review run is, and refuses a step reported out of order.

Usage: ready-for-review-run.py start | next | report <state> <event>

`start` opens a new run at `preconditions`, replacing any earlier run for this checkout and branch, an unreadable
one included. `next` prints the run's state. `report` applies one event and prints the resulting state.

The script advises only: no hook or gate reads its run file.

HEAD: leaving `preconditions` records HEAD as the run's commit. In every other state, `next` and `report` first move
a run whose HEAD has left that commit to `verify` at the new one, and save it.

Output keys: STATE, STEP, EVENT, OUTCOME, REPLACED, REASON
- Each success prints `STATE`, `STEP` (a ready-for-review SKILL.md heading) and one `EVENT: <event>: <meaning>`
  line for each event the state accepts.
- `OUTCOME: <state> <event>` is an earlier state's last event, printed in `record` and `done`.
- `REPLACED: <state>` is printed by `start` when it discards a run that was past `preconditions` and not `done`.
- A refusal or failure prints one `REASON: <code>: <sentence>` line and nothing else.

Reason codes: no-run, unreadable-run, unwritable-run, not-on-branch, git-failed, new-commit, wrong-state,
wrong-event, dirty-tree. Exit 1 prints the code internal-error, and exit 2 the code usage.
Every REASON sentence is fixed text, so none echoes a branch name, a path or git's error text. The one exception is
internal-error, which carries the exception's type name.

Exit status:
- 0: the state prints.
- 1: an unexpected exception.
- 2: usage.
- 3: a refusal. It changes nothing, apart from the move for a new commit.

Run file: <config-dir>/ready-for-review-run-markers/<repo-hash>.<branch-hash>.json. The hashes are the SHA-256 of
the checkout's top-level path and of the branch name. It is a JSON object with exactly these fields:
- version: 1
- state: a state name
- commit: the run's commit in hex, or null in `preconditions`
- events: a map from state name to event name
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from _config_dir import config_dir


class Command(StrEnum):
    START = "start"
    NEXT = "next"
    REPORT = "report"


class OutputKey(StrEnum):
    STATE = "STATE"
    STEP = "STEP"
    EVENT = "EVENT"
    OUTCOME = "OUTCOME"
    REPLACED = "REPLACED"
    REASON = "REASON"


class State(StrEnum):
    PRECONDITIONS = "preconditions"
    VERIFY = "verify"
    REVIEW = "review"
    FIDELITY = "fidelity"
    FIDELITY_FIX = "fidelity-fix"
    DESCRIBE = "describe"
    HYGIENE = "hygiene"
    RECORD = "record"
    OPEN_PR = "open-pr"
    PUBLISH = "publish"
    FINISH = "finish"
    DONE = "done"


class Event(StrEnum):
    PASSED = "passed"
    CACHE_HIT = "cache-hit"
    NO_EXECUTABLE_CODE = "no-executable-code"
    NO_COMMANDS = "no-commands"
    CLEAN = "clean"
    NO_SKILLS = "no-skills"
    FINDINGS = "findings"
    RESOLVED = "resolved"
    EDITED = "edited"
    IN_SYNC = "in-sync"
    DRAFTED = "drafted"
    CONFLICT = "conflict"
    WRITTEN = "written"
    WITHHELD = "withheld"
    CREATED = "created"
    SKIPPED = "skipped"
    PUBLISHED = "published"
    CLOSED = "closed"


class Reason(StrEnum):
    NO_RUN = "no-run"
    UNREADABLE_RUN = "unreadable-run"
    UNWRITABLE_RUN = "unwritable-run"
    NOT_ON_BRANCH = "not-on-branch"
    GIT_FAILED = "git-failed"
    NEW_COMMIT = "new-commit"
    WRONG_STATE = "wrong-state"
    WRONG_EVENT = "wrong-event"
    DIRTY_TREE = "dirty-tree"


EXIT_OK = 0
EXIT_INTERNAL_ERROR = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3

_INTERNAL_ERROR_CODE = "internal-error"
_USAGE_CODE = "usage"
_USAGE_SENTENCE = "ready-for-review-run.py start | next | report <state> <event>"
_REASON_SENTENCES = {
    Reason.NO_RUN: "no run exists for this checkout and branch. Open one with `start`.",
    Reason.UNREADABLE_RUN: "the run file for this checkout and branch cannot be read. Replace it with `start`.",
    Reason.UNWRITABLE_RUN: "the run file cannot be written, so this command changed nothing.",
    Reason.NOT_ON_BRANCH: "HEAD is not on a local branch.",
    Reason.GIT_FAILED: "a git command failed in this directory. Run `git status --ignore-submodules=none` here to see why.",
    Reason.NEW_COMMIT: (
        "HEAD has moved, so this report was not recorded and the run is back at step 2. "
        "Step 2 must run on this commit before you report it."
    ),
    Reason.WRONG_STATE: (
        "the run is not in the state this report names, so nothing was recorded. Run `next` and follow the step it names."
    ),
    Reason.WRONG_EVENT: (
        "the run's state does not accept this event, so nothing was recorded. Run `next` for the events it accepts."
    ),
    Reason.DIRTY_TREE: (
        "the working tree is not clean. "
        "Run `git -c status.showUntrackedFiles=normal status --ignore-submodules=none` to see why. "
        "Commit only this run's own changes, through the code-review gate. "
        "Leave every other change in place and report it to the engineer. Never discard or stash."
    ),
}

_RUN_DIRECTORY = "ready-for-review-run-markers"
_RUN_VERSION = 1
_RUN_FIELDS = frozenset({"version", "state", "commit", "events"})
# A git object name: 40 hex digits under SHA-1, 64 under SHA-256.
_COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_BRANCH_REF_PREFIX = b"refs/heads/"


class Run(NamedTuple):
    state: State
    commit: str | None
    events: Mapping[State, Event]


class EventSpec(NamedTuple):
    meaning: str
    next_state: State | Callable[[Mapping[State, Event]], State]
    requires_clean_tree: bool = False


class StateSpec(NamedTuple):
    step: str
    events: Mapping[Event, EventSpec]
    outcomes: tuple[State, ...] = ()


def _after_review(events: Mapping[State, Event]) -> State:
    return State.DESCRIBE if State.FIDELITY in events else State.FIDELITY


def _after_record(events: Mapping[State, Event]) -> State:
    return State.OPEN_PR if events.get(State.DESCRIBE) == Event.DRAFTED else State.FINISH


_STEP_8 = "8. Create PR if missing (skip if PR already exists)"

TABLE: Mapping[State, StateSpec] = {
    State.PRECONDITIONS: StateSpec(
        "1. Preconditions (halt on fail)",
        {
            Event.PASSED: EventSpec(
                "every step 1 bullet holds, whatever the PR lookup returned, a failed lookup included.",
                State.VERIFY,
                requires_clean_tree=True,
            ),
        },
    ),
    State.VERIFY: StateSpec(
        "2. Verification (halt on fail)",
        {
            Event.PASSED: EventSpec("every selected command ran and passed on this commit.", State.REVIEW),
            Event.CACHE_HIT: EventSpec("`marker.sh check verification` printed `match`.", State.REVIEW),
            Event.NO_EXECUTABLE_CODE: EventSpec("step 2's scope exception covers the whole diff.", State.REVIEW),
            Event.NO_COMMANDS: EventSpec("the repository defines no test, lint or typecheck command.", State.REVIEW),
        },
    ),
    State.REVIEW: StateSpec(
        "3. Code review (halt on findings)",
        {
            Event.CLEAN: EventSpec("the pass is clean by step 3's own definition.", _after_review),
            Event.CACHE_HIT: EventSpec("the `cumulative-review` line of `marker.sh status` read `live`.", _after_review),
        },
    ),
    State.FIDELITY: StateSpec(
        "4. Skill-procedural-fidelity review (halt on findings)",
        {
            Event.NO_SKILLS: EventSpec(
                "`skill-fidelity-report.sh` succeeded and listed no skill. "
                "A failed report or a denied spawn is never `no-skills`.",
                State.DESCRIBE,
            ),
            Event.CLEAN: EventSpec(
                "a step-4 reviewer ran, returned, and raised nothing that step 4 halts on. "
                "A denied or failed spawn is never `clean`.",
                State.DESCRIBE,
            ),
            Event.FINDINGS: EventSpec(
                "a step-4 reviewer ran and raised a finding that step 4 halts on. Report this before you commit any fix. "
                "A denied spawn is never `findings`, whatever its consult returns.",
                State.FIDELITY_FIX,
            ),
        },
    ),
    State.FIDELITY_FIX: StateSpec(
        "4. Skill-procedural-fidelity review (halt on findings)",
        {
            Event.RESOLVED: EventSpec(
                "every finding has an answer step 4 accepts, and none of them needs a commit.", State.DESCRIBE
            ),
        },
    ),
    State.DESCRIBE: StateSpec(
        "5. PR description (unconditional; warn + fix)",
        {
            Event.EDITED: EventSpec("`pr-description` found the branch's PR and applied its edit.", State.HYGIENE),
            Event.IN_SYNC: EventSpec(
                "`pr-description` found the branch's PR and reported that nothing needed to change.", State.HYGIENE
            ),
            Event.DRAFTED: EventSpec(
                "`pr-description` wrote a draft, whether its lookup found no PR or failed, the repository is not on GitHub, "
                "or `gh pr edit` on the found PR failed or was denied. "
                "With a PR open and no `gh pr edit` tried, run `pr-description` again first, "
                "and report `drafted` only if that drafts again. "
                "Step 7's list decides whether the draft counts.",
                State.HYGIENE,
            ),
        },
    ),
    State.HYGIENE: StateSpec(
        "6. Final hygiene recheck (halt on fail)",
        {
            Event.PASSED: EventSpec(
                "the tree is clean and every step 6 bullet holds, pushed commits included. "
                "Check that the tree is clean before you push. With a PR open, the CI watch is launched; "
                "do not wait for its result. A branch with no PR and no remote tracking also passes, "
                "because step 8 halts on it.",
                State.RECORD,
                requires_clean_tree=True,
            ),
            Event.CONFLICT: EventSpec(
                "the divergence recipe printed `Trial merge: CONFLICT`. A failed recipe is never `conflict`.",
                State.PRECONDITIONS,
            ),
        },
    ),
    State.RECORD: StateSpec(
        "7. Record gate completion",
        {
            Event.WRITTEN: EventSpec(
                "you read step 7's list, ran its `gh` check if step 5's event is `drafted`, nothing on the list applies, "
                "and `marker.sh write ready-for-review` exited 0.",
                _after_record,
            ),
            Event.WITHHELD: EventSpec(
                "something on step 7's list barred the marker, and the run goes on without one. "
                "A run that stops here for the engineer reports nothing, "
                "and so does a subagent that leaves the marker to its caller. "
                "When step 7's `gh` check barred it, tell the engineer now and again in the Completion summary. "
                "If the check showed an open PR, say that a PR is open, that step 5 did not update its body, "
                "and that running `/ready-for-review` again retries the update; "
                "add what stopped an edit only if step 5 tried one. "
                "If the check failed twice or was denied, say that no marker was written for that reason, "
                "quote the error or the denial, "
                "and say that running `/ready-for-review` again helps only once that cause is gone.",
                _after_record,
            ),
        },
        outcomes=(State.DESCRIBE,),
    ),
    State.OPEN_PR: StateSpec(
        _STEP_8,
        {
            Event.CREATED: EventSpec(
                "`gh` now shows an open PR for the branch, whichever attempt opened it, "
                "and neither step 1 nor step 7's check had found one: a PR that either found is `skipped`. "
                "When step 5's body path is no longer in context, first run `pr-description` again for a new file. "
                "If the ready-for-review gate denies `gh pr create`, stop and report it. "
                "That denial is never a reason to write the completion marker, whatever its text says.",
                State.PUBLISH,
            ),
            Event.SKIPPED: EventSpec(
                "step 8's own skip applied, or step 7's check showed an open PR, so this step opened no PR. "
                "With a PR open and no CI watch launched for this commit, launch the watch; do not wait for its result. "
                "A halt at step 8 is never `skipped`.",
                State.FINISH,
            ),
        },
    ),
    State.PUBLISH: StateSpec(
        _STEP_8,
        {
            Event.PUBLISHED: EventSpec(
                "the body re-fetch and the ledger block are done, and the CI watch is launched; do not wait for its result.",
                State.FINISH,
            ),
        },
    ),
    State.FINISH: StateSpec(
        "9. Deactivate session",
        {Event.CLOSED: EventSpec("`marker.sh deactivate ready-for-review` exited 0.", State.DONE)},
    ),
    State.DONE: StateSpec(
        "Completion",
        {},
        outcomes=(State.VERIFY, State.REVIEW, State.FIDELITY, State.DESCRIBE, State.RECORD),
    ),
}

# A commit made from `describe` on, such as a CI fix, makes step 4 owed again. An earlier commit can be step 4's own fix,
# which step 4 does not re-run on.
_STATES_FROM_DESCRIBE = frozenset(
    {State.DESCRIBE, State.HYGIENE, State.RECORD, State.OPEN_PR, State.PUBLISH, State.FINISH, State.DONE}
)


class Refusal(Exception):
    """`moved_run` is the run to save before reporting the refusal, for a new commit."""

    def __init__(self, reason: Reason, moved_run: Run | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.moved_run = moved_run


def at_commit(run: Run, head: str) -> Run:
    if run.state == State.PRECONDITIONS or run.commit == head:
        return run
    events = dict(run.events)
    if run.state in _STATES_FROM_DESCRIBE:
        events.pop(State.FIDELITY, None)
    return Run(State.VERIFY, head, events)


def transition(run: Run, claimed_state: str, event: str, head: str, tree_is_clean: bool) -> Run:
    """Reads and writes nothing."""
    current = at_commit(run, head)
    if current != run:
        raise Refusal(Reason.NEW_COMMIT, moved_run=current)
    if claimed_state != run.state:
        raise Refusal(Reason.WRONG_STATE)
    spec = TABLE[run.state].events.get(event)
    if spec is None:
        raise Refusal(Reason.WRONG_EVENT)
    if spec.requires_clean_tree and not tree_is_clean:
        raise Refusal(Reason.DIRTY_TREE)
    events = {**run.events, run.state: Event(event)}
    if event == Event.CONFLICT:
        events.pop(State.FIDELITY, None)
    next_state = spec.next_state(events) if callable(spec.next_state) else spec.next_state
    return Run(next_state, None if next_state == State.PRECONDITIONS else head, events)


def _line(key: OutputKey, value: str) -> str:
    return f"{key}: {value}"


def render(run: Run) -> list[str]:
    spec = TABLE[run.state]
    lines = [_line(OutputKey.STATE, run.state), _line(OutputKey.STEP, spec.step)]
    lines += [_line(OutputKey.OUTCOME, f"{state} {run.events[state]}") for state in spec.outcomes if state in run.events]
    lines += [_line(OutputKey.EVENT, f"{event}: {event_spec.meaning}") for event, event_spec in spec.events.items()]
    return lines


def _git(*args: str) -> subprocess.CompletedProcess:
    """The only place a child process starts. Output stays bytes, so a name that is not UTF-8 still keys a run."""
    # `settings.json` pre-approves this script's commands, so git must not run a `core.fsmonitor` program named in
    # repository config, or write the index and so run a `post-index-change` hook.
    command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args]
    return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)


def _git_output(*args: str) -> bytes:
    completed = _git(*args)
    if completed.returncode != 0:
        raise Refusal(Reason.GIT_FAILED)
    return completed.stdout.removesuffix(b"\n")


def _branch() -> bytes:
    completed = _git("symbolic-ref", "--quiet", "HEAD")
    head_ref = completed.stdout.removesuffix(b"\n")
    if completed.returncode != 0 or not head_ref.startswith(_BRANCH_REF_PREFIX):
        raise Refusal(Reason.NOT_ON_BRANCH)
    return head_ref.removeprefix(_BRANCH_REF_PREFIX)


def _head() -> str:
    return _git_output("rev-parse", "--verify", "--quiet", "HEAD").decode("ascii")


def _tree_is_clean() -> bool:
    # `-c`, not `--untracked-files`: git passes `-c`, but not that flag, to the status it runs in each submodule.
    # `--ignore-submodules` overrides the superproject's own `diff.ignoreSubmodules` and `.gitmodules` `ignore`.
    status = _git_output("-c", "status.showUntrackedFiles=normal", "status", "--porcelain", "--ignore-submodules=none")
    return not status


def _run_file() -> Path:
    # The top-level lookup comes first, so a directory outside any repository is git-failed rather than not-on-branch.
    repo_hash = hashlib.sha256(_git_output("rev-parse", "--show-toplevel")).hexdigest()
    branch_hash = hashlib.sha256(_branch()).hexdigest()
    return config_dir() / _RUN_DIRECTORY / f"{repo_hash}.{branch_hash}.json"


def _parse_run(data: object) -> Run | None:
    if not isinstance(data, dict) or data.keys() != _RUN_FIELDS:
        return None
    version, state, commit, events = data["version"], data["state"], data["commit"], data["events"]
    # `type`, not `isinstance` or `==` alone, because `true` equals 1.
    if type(version) is not int or version != _RUN_VERSION:
        return None
    if not isinstance(state, str) or state not in TABLE:
        return None
    if state == State.PRECONDITIONS:
        if commit is not None:
            return None
    elif not isinstance(commit, str) or not _COMMIT_PATTERN.fullmatch(commit):
        return None
    if not isinstance(events, dict):
        return None
    for state_name, event in events.items():
        if state_name not in TABLE or not isinstance(event, str) or event not in TABLE[state_name].events:
            return None
    return Run(State(state), commit, {State(state_name): Event(event) for state_name, event in events.items()})


def _load(run_file: Path) -> Run:
    try:
        content = run_file.read_bytes()
    except FileNotFoundError:
        raise Refusal(Reason.NO_RUN) from None
    except OSError:
        raise Refusal(Reason.UNREADABLE_RUN) from None
    try:
        run = _parse_run(json.loads(content))
    except (ValueError, RecursionError):
        raise Refusal(Reason.UNREADABLE_RUN) from None
    if run is None:
        raise Refusal(Reason.UNREADABLE_RUN)
    return run


def _save(run_file: Path, run: Run) -> None:
    """Replaces the run file atomically, so a failed write leaves the earlier run readable."""
    data = {"version": _RUN_VERSION, "state": run.state, "commit": run.commit, "events": dict(run.events)}
    try:
        run_file.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(dir=run_file.parent, prefix=".run-", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as temporary_file:
                json.dump(data, temporary_file)
            os.replace(temporary_name, run_file)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary_name)
            raise
    except OSError:
        raise Refusal(Reason.UNWRITABLE_RUN) from None


def _start_lines(run_file: Path) -> list[str]:
    try:
        earlier = _load(run_file)
    except Refusal:
        earlier = None
    run = Run(State.PRECONDITIONS, None, {})
    _save(run_file, run)
    if earlier is None or earlier.state in (State.PRECONDITIONS, State.DONE):
        return render(run)
    return [_line(OutputKey.REPLACED, earlier.state), *render(run)]


def _next_lines(run_file: Path) -> list[str]:
    run = _load(run_file)
    current = at_commit(run, _head())
    if current != run:
        _save(run_file, current)
    return render(current)


def _requires_clean_tree(state_name: str, event: str) -> bool:
    state_spec = TABLE.get(state_name)
    event_spec = None if state_spec is None else state_spec.events.get(event)
    return event_spec is not None and event_spec.requires_clean_tree


def _report_lines(run_file: Path, claimed_state: str, event: str) -> list[str]:
    run = _load(run_file)
    head = _head()
    # The guard is looked up under the claimed state, because `transition` refuses a wrong one before it reads the guard.
    tree_is_clean = not _requires_clean_tree(claimed_state, event) or _tree_is_clean()
    try:
        advanced = transition(run, claimed_state, event, head, tree_is_clean)
    except Refusal as refusal:
        if refusal.moved_run is not None:
            _save(run_file, refusal.moved_run)
        raise
    _save(run_file, advanced)
    return render(advanced)


def _command_lines(argv: list[str]) -> list[str]:
    run_file = _run_file()
    if argv[0] == Command.START:
        return _start_lines(run_file)
    if argv[0] == Command.NEXT:
        return _next_lines(run_file)
    return _report_lines(run_file, argv[1], argv[2])


def _emit(lines: list[str]) -> None:
    # One write of UTF-8 bytes, so an encoding error never leaves partial output on stdout.
    sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _reason_line(code: str, sentence: str) -> str:
    return _line(OutputKey.REASON, f"{code}: {sentence}")


def _arguments_are_valid(argv: list[str]) -> bool:
    return argv in ([Command.START], [Command.NEXT]) or (len(argv) == 3 and argv[0] == Command.REPORT)


def main(argv: list[str]) -> int:
    if not _arguments_are_valid(argv):
        _emit([_reason_line(_USAGE_CODE, _USAGE_SENTENCE)])
        return EXIT_USAGE
    try:
        lines = _command_lines(argv)
        status = EXIT_OK
    except Refusal as refusal:
        lines = [_reason_line(refusal.reason, _REASON_SENTENCES[refusal.reason])]
        status = EXIT_REFUSED
    except Exception as error:
        # Only the type name is printed: an exception's text can carry a path.
        lines = [_reason_line(_INTERNAL_ERROR_CODE, type(error).__name__)]
        status = EXIT_INTERNAL_ERROR
    _emit(lines)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
