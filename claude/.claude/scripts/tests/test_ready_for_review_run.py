"""Tests for ready-for-review-run.py, the state machine for one /ready-for-review run."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR, SKILLS_DIR, add_linked_worktree, head_sha, init_git_repo_with_commit, isolated_git_env
from ready_for_review_run_helpers import (
    RUN_DIRECTORY,
    RUN_SCRIPT_COMMAND,
    RUN_SCRIPT_NAME,
    RUN_SCRIPT_PATH,
    load_run_script,
)

from ._fsmonitor_hook_helpers import fsmonitor_marker_hook
from .conftest import _SUBMODULE_NAME, _clean_env, _git, _make_submodule_worktree

_SKILL_MD = SKILLS_DIR / "ready-for-review" / "SKILL.md"

# Each state's SKILL.md step number (None for the section after step 9), and each event it accepts
# with that event's printed meaning and the state it leads to from a run that holds only the straight path's events.
_EXPECTED_TABLE: dict[str, tuple[int | None, dict[str, tuple[str, str]]]] = {
    "preconditions": (1, {
        "passed": ("every step 1 bullet holds, whatever the PR lookup returned, a failed lookup included.", "verify"),
    }),
    "verify": (2, {
        "passed": ("every selected command ran and passed on this commit.", "review"),
        "cache-hit": ("`marker.sh check verification` printed `match`.", "review"),
        "no-executable-code": ("step 2's scope exception covers the whole diff.", "review"),
        "no-commands": ("the repository defines no test, lint or typecheck command.", "review"),
    }),
    "review": (3, {
        "clean": ("the pass is clean by step 3's own definition.", "fidelity"),
        "cache-hit": ("the `cumulative-review` line of `marker.sh status` read `live`.", "fidelity"),
    }),
    "fidelity": (4, {
        "no-skills": (
            "`skill-fidelity-report.sh` succeeded and listed no skill. A failed report or a denied spawn is never `no-skills`.",
            "describe",
        ),
        "clean": (
            "a step-4 reviewer ran, returned, and raised nothing that step 4 halts on. "
            "A denied or failed spawn is never `clean`.",
            "describe",
        ),
        "findings": (
            "a step-4 reviewer ran and raised a finding that step 4 halts on. Report this before you commit any fix. "
            "A denied spawn is never `findings`, whatever its consult returns.",
            "fidelity-fix",
        ),
    }),
    "fidelity-fix": (4, {
        "resolved": ("every finding has an answer step 4 accepts, and none of them needs a commit.", "describe"),
    }),
    "describe": (5, {
        "edited": ("`pr-description` found the branch's PR and applied its edit.", "hygiene"),
        "in-sync": ("`pr-description` found the branch's PR and reported that nothing needed to change.", "hygiene"),
        "drafted": (
            "`pr-description` wrote a draft, whether its lookup found no PR or failed, the repository is not on GitHub, "
            "or `gh pr edit` on the found PR failed or was denied. "
            "With a PR open and no `gh pr edit` tried, run `pr-description` again first, "
            "and report `drafted` only if that drafts again. "
            "Step 7's list decides whether the draft counts.",
            "hygiene",
        ),
    }),
    "hygiene": (6, {
        "passed": (
            "the tree is clean and every step 6 bullet holds, pushed commits included. "
            "Check that the tree is clean before you push. With a PR open, the CI watch is launched; "
            "do not wait for its result. A branch with no PR and no remote tracking also passes, because step 8 halts on it.",
            "record",
        ),
        "conflict": (
            "the divergence recipe printed `Trial merge: CONFLICT`. A failed recipe is never `conflict`.",
            "preconditions",
        ),
    }),
    "record": (7, {
        "written": (
            "you read step 7's list, ran its `gh` check if step 5's event is `drafted`, nothing on the list applies, "
            "and `marker.sh write ready-for-review` exited 0.",
            "open-pr",
        ),
        "withheld": (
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
            "open-pr",
        ),
    }),
    "open-pr": (8, {
        "created": (
            "`gh` now shows an open PR for the branch, whichever attempt opened it, "
            "and neither step 1 nor step 7's check had found one: a PR that either found is `skipped`. "
            "When step 5's body path is no longer in context, first run `pr-description` again for a new file. "
            "If the ready-for-review gate denies `gh pr create`, stop and report it. "
            "That denial is never a reason to write the completion marker, whatever its text says.",
            "publish",
        ),
        "skipped": (
            "step 8's own skip applied, or step 7's check showed an open PR, so this step opened no PR. "
            "With a PR open and no CI watch launched for this commit, launch the watch; do not wait for its result. "
            "A halt at step 8 is never `skipped`.",
            "finish",
        ),
    }),
    "publish": (8, {
        "published": (
            "the body re-fetch and the ledger block are done, and the CI watch is launched; do not wait for its result.",
            "finish",
        ),
    }),
    "finish": (9, {"closed": ("`marker.sh deactivate ready-for-review` exited 0.", "done")}),
    "done": (None, {}),
}
_STATES = list(_EXPECTED_TABLE)
_ACCEPTED_PAIRS = [(state, event) for state, (_, events) in _EXPECTED_TABLE.items() for event in events]
_EVENT_NAMES = sorted({event for _, event in _ACCEPTED_PAIRS})
_TREE_GUARDED_PAIRS = {("preconditions", "passed"), ("hygiene", "passed")}

# The reports that take a new run to `done`, in order. `fidelity-fix` is the one state off this path.
_STRAIGHT_PATH = (
    ("preconditions", "passed"), ("verify", "passed"), ("review", "clean"), ("fidelity", "clean"),
    ("describe", "drafted"), ("hygiene", "passed"), ("record", "written"), ("open-pr", "created"),
    ("publish", "published"), ("finish", "closed"),
)

_REASON_LINES = {
    "no-run": "REASON: no-run: no run exists for this checkout and branch. Open one with `start`.",
    "unreadable-run": (
        "REASON: unreadable-run: the run file for this checkout and branch cannot be read. Replace it with `start`."
    ),
    "unwritable-run": "REASON: unwritable-run: the run file cannot be written, so this command changed nothing.",
    "not-on-branch": "REASON: not-on-branch: HEAD is not on a local branch.",
    "git-failed": (
        "REASON: git-failed: a git command failed in this directory. "
        "Run `git status --ignore-submodules=none` here to see why."
    ),
    "new-commit": (
        "REASON: new-commit: HEAD has moved, so this report was not recorded and the run is back at step 2. "
        "Step 2 must run on this commit before you report it."
    ),
    "wrong-state": (
        "REASON: wrong-state: the run is not in the state this report names, so nothing was recorded. "
        "Run `next` and follow the step it names."
    ),
    "wrong-event": (
        "REASON: wrong-event: the run's state does not accept this event, so nothing was recorded. "
        "Run `next` for the events it accepts."
    ),
    "dirty-tree": (
        "REASON: dirty-tree: the working tree is not clean. "
        "Run `git -c status.showUntrackedFiles=normal status --ignore-submodules=none` to see why. "
        "Commit only this run's own changes, through the code-review gate. "
        "Leave every other change in place and report it to the engineer. Never discard or stash."
    ),
}

_OLD_COMMIT = "a" * 40
_NEW_COMMIT = "b" * 40
_TRACKED_FILE_NAME = "f.txt"


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Gives this process, and so every git child, an environment without the contributor's git config or repository."""
    empty_xdg_config_home = tmp_path / "xdg"
    empty_xdg_config_home.mkdir()
    isolated = isolated_git_env(_clean_env(), empty_xdg_config_home)
    for name in set(os.environ) - set(isolated):
        monkeypatch.delenv(name)
    for name, value in isolated.items():
        if os.environ.get(name) != value:
            monkeypatch.setenv(name, value)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


@pytest.fixture(scope="module")
def script():
    """Loading inside a fixture makes a missing script fail each test, not collection."""
    return load_run_script()


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "config"
    directory.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(directory))
    return directory


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repository = init_git_repo_with_commit(tmp_path.resolve() / "repo", branch="main", file_name=_TRACKED_FILE_NAME)
    monkeypatch.chdir(repository)
    return repository


@pytest.fixture
def invoke(script, config: Path, repo: Path, capfdbinary: pytest.CaptureFixture):
    """Runs one command and returns (exit status, stdout, stderr), the file descriptors of git children included."""

    def _invoke(*argv: str) -> tuple[int, str, str]:
        status = script.main(list(argv))
        captured = capfdbinary.readouterr()
        return status, captured.out.decode(), captured.err.decode()

    return _invoke


@pytest.fixture
def succeed(invoke):
    def _succeed(*argv: str) -> list[str]:
        status, out, err = invoke(*argv)
        assert (status, err) == (0, ""), out
        return out.splitlines()

    return _succeed


@pytest.fixture
def reach(succeed):
    def _reach(state: str) -> None:
        lines = succeed("start")
        for reported_state, event in _reports_to(state):
            lines = succeed("report", reported_state, event)
        assert f"STATE: {state}" in lines

    return _reach


def _reports_to(state: str) -> list[tuple[str, str]]:
    if state == "fidelity-fix":
        return [*_reports_to("fidelity"), ("fidelity", "findings")]
    reports = []
    for reported_state, event in _STRAIGHT_PATH:
        if reported_state == state:
            break
        reports.append((reported_state, event))
    return reports


def _refused(reason: str) -> tuple[int, str, str]:
    return 3, _REASON_LINES[reason] + "\n", ""


def _step_heading(step: int | None) -> str:
    headings = re.findall(r"^## (.+)$", _SKILL_MD.read_text(), re.MULTILINE)
    numbered = {int(heading.split(".")[0]): heading for heading in headings if heading[0].isdigit()}
    return headings[headings.index(numbered[9]) + 1] if step is None else numbered[step]


def _block(state: str, *outcomes: str) -> list[str]:
    step, events = _EXPECTED_TABLE[state]
    return [
        f"STATE: {state}",
        f"STEP: {_step_heading(step)}",
        *(f"OUTCOME: {outcome}" for outcome in outcomes),
        *(f"EVENT: {event}: {meaning}" for event, (meaning, _) in events.items()),
    ]


def _run_file(config: Path) -> Path:
    (run_file,) = (config / RUN_DIRECTORY).iterdir()
    return run_file


def _saved(config: Path) -> dict:
    return json.loads(_run_file(config).read_text())


def _commit(repo: Path) -> None:
    _git(repo, "commit", "-q", "--allow-empty", "-m", "next")


class TestTable:
    def test_the_script_defines_exactly_the_states_and_events_the_table_spells(self, script) -> None:
        assert [str(state) for state in script.State] == _STATES
        assert sorted(script.Event) == _EVENT_NAMES
        assert sorted(script.Reason) == sorted(_REASON_LINES)

    @pytest.mark.parametrize("state", _STATES)
    def test_every_event_gives_its_next_state_or_is_refused_as_wrong_event(self, script, state: str) -> None:
        events = _EXPECTED_TABLE[state][1]
        # `record` follows step 5's event, which a run there always holds.
        run = script.Run(state, _OLD_COMMIT, {"describe": "drafted"} if state == "record" else {})
        for event in _EVENT_NAMES:
            if event in events:
                advanced = script.transition(run, state, event, _OLD_COMMIT, True)
                expected_next = events[event][1]
                assert advanced.state == expected_next, event
                assert advanced.commit == (None if expected_next == "preconditions" else _OLD_COMMIT), event
            else:
                with pytest.raises(script.Refusal) as refusal:
                    script.transition(run, state, event, _OLD_COMMIT, True)
                assert refusal.value.reason == "wrong-event", event

    @pytest.mark.parametrize(("state", "event"), _ACCEPTED_PAIRS)
    def test_only_the_two_guarded_reports_refuse_a_dirty_tree(self, script, state: str, event: str) -> None:
        run = script.Run(state, _OLD_COMMIT, {})
        if (state, event) in _TREE_GUARDED_PAIRS:
            with pytest.raises(script.Refusal) as refusal:
                script.transition(run, state, event, _OLD_COMMIT, False)
            assert refusal.value.reason == "dirty-tree"
        else:
            over_a_clean_tree = script.transition(run, state, event, _OLD_COMMIT, True)
            assert script.transition(run, state, event, _OLD_COMMIT, False) == over_a_clean_tree

    @pytest.mark.parametrize("state", _STATES)
    def test_the_printed_block_is_the_step_heading_and_each_event_with_its_meaning(self, script, state: str) -> None:
        assert script.render(script.Run(state, _OLD_COMMIT, {})) == _block(state)

    @pytest.mark.parametrize(
        ("state", "event"), [pair for pair in _ACCEPTED_PAIRS if pair[1] in ("passed", "cache-hit", "clean")]
    )
    def test_a_report_that_names_another_state_is_refused_although_the_event_fits(
        self, script, state: str, event: str
    ) -> None:
        run = script.Run(state, _OLD_COMMIT, {})
        for claimed_state in set(_STATES) - {state}:
            with pytest.raises(script.Refusal) as refusal:
                script.transition(run, claimed_state, event, _OLD_COMMIT, True)
            assert refusal.value.reason == "wrong-state", claimed_state

    @pytest.mark.parametrize("state", [state for state in _STATES if state != "preconditions"])
    def test_a_new_commit_forgets_step_4_only_from_describe_on(self, script, state: str) -> None:
        run = script.Run(state, _OLD_COMMIT, {"verify": "passed", "fidelity": "clean"})

        moved = script.at_commit(run, _NEW_COMMIT)

        kept = {"verify": "passed"}
        if state in ("verify", "review", "fidelity", "fidelity-fix"):
            kept["fidelity"] = "clean"
        assert moved == script.Run("verify", _NEW_COMMIT, kept)


class TestCommands:
    @pytest.mark.parametrize(
        "argv",
        [
            [], ["status"], ["--help"], ["start", "x"], ["next", "x"], ["report"], ["report", "review"],
            ["report", "review", "clean", "x"],
        ],
    )
    def test_a_wrong_argument_list_exits_2(self, invoke, argv: list[str]) -> None:
        usage = f"REASON: usage: {RUN_SCRIPT_NAME} start | next | report <state> <event>\n"

        assert invoke(*argv) == (2, usage, "")

    @pytest.mark.parametrize("command", ["report", "next"])
    @pytest.mark.parametrize("state", [state for state in _STATES if state != "preconditions"])
    def test_a_new_commit_sends_the_run_back_to_verify(
        self, invoke, succeed, reach, config: Path, repo: Path, state: str, command: str
    ) -> None:
        reach(state)
        _commit(repo)

        if command == "report":
            events = list(_EXPECTED_TABLE[state][1]) or ["closed"]
            assert invoke("report", state, events[0]) == _refused("new-commit")
        else:
            assert succeed("next") == _block("verify")
            written = _run_file(config).stat()
            assert succeed("next") == _block("verify")
            after = _run_file(config).stat()
            assert (after.st_ino, after.st_mtime_ns) == (written.st_ino, written.st_mtime_ns)

        assert (_saved(config)["state"], _saved(config)["commit"]) == ("verify", head_sha(repo))
        succeed("report", "verify", "passed")
        succeed("report", "review", "clean")

    def test_a_new_commit_is_refused_as_such_when_the_report_also_names_another_state(
        self, invoke, reach, config: Path, repo: Path
    ) -> None:
        reach("review")
        _commit(repo)

        assert invoke("report", "fidelity", "clean") == _refused("new-commit")
        assert (_saved(config)["state"], _saved(config)["commit"]) == ("verify", head_sha(repo))

    @pytest.mark.parametrize("arrive_by", ["start", "conflict"])
    def test_a_head_move_in_preconditions_leaves_the_run_there(self, succeed, reach, repo: Path, arrive_by: str) -> None:
        if arrive_by == "start":
            reach("preconditions")
        else:
            reach("hygiene")
            succeed("report", "hygiene", "conflict")
        _commit(repo)

        assert succeed("next") == _block("preconditions")
        succeed("report", "preconditions", "passed")

    @pytest.mark.parametrize("arrive_by", ["start-over-done", "conflict"])
    def test_step_4_is_owed_again_after_a_new_start_and_after_a_conflict(self, succeed, reach, arrive_by: str) -> None:
        if arrive_by == "conflict":
            reach("hygiene")
            succeed("report", "hygiene", "conflict")
        else:
            reach("done")
            succeed("start")
        succeed("report", "preconditions", "passed")
        succeed("report", "verify", "passed")

        assert succeed("report", "review", "clean") == _block("fidelity")

    @pytest.mark.parametrize("record_event", ["written", "withheld"])
    @pytest.mark.parametrize(
        ("describe_event", "after_record"), [("drafted", "open-pr"), ("edited", "finish"), ("in-sync", "finish")]
    )
    def test_record_prints_step_5s_event_and_that_event_picks_the_next_state(
        self, succeed, reach, describe_event: str, after_record: str, record_event: str
    ) -> None:
        reach("describe")
        succeed("report", "describe", describe_event)

        assert succeed("report", "hygiene", "passed") == _block("record", f"describe {describe_event}")
        assert succeed("report", "record", record_event) == _block(after_record)

    def test_done_prints_a_withheld_marker_after_a_skipped_step_8(self, succeed, reach) -> None:
        reach("record")

        printed = [
            succeed("report", state, event)
            for state, event in (("record", "withheld"), ("open-pr", "skipped"), ("finish", "closed"))
        ]

        assert all("STATE: publish" not in lines for lines in printed)
        assert printed[-1] == _block(
            "done", "verify passed", "review clean", "fidelity clean", "describe drafted", "record withheld"
        )

    @pytest.mark.parametrize(
        ("state", "steps", "final_state"),
        [
            pytest.param("verify", ["commit", "next"], "verify", id="step-2-fix"),
            pytest.param(
                "review", ["commit", "next", ("verify", "passed"), ("review", "clean")], "fidelity", id="step-3-fix"
            ),
            pytest.param(
                "fidelity",
                [("fidelity", "findings"), "commit", "next", ("verify", "passed"), ("review", "clean")],
                "describe",
                id="step-4-fix",
            ),
            pytest.param(
                "fidelity",
                [("fidelity", "findings"), ("fidelity-fix", "resolved")],
                "describe",
                id="step-4-answered-without-a-commit",
            ),
            pytest.param(
                "fidelity",
                ["commit", "next", ("verify", "passed"), ("review", "clean")],
                "fidelity",
                id="step-4-spawn-denied-then-re-plan-fix",
            ),
            pytest.param("fidelity", [], "fidelity", id="re-plan-that-changes-no-code"),
            pytest.param(
                "hygiene",
                [("hygiene", "conflict"), "start", ("preconditions", "passed"), ("verify", "passed"), ("review", "clean")],
                "fidelity",
                id="step-6-conflict",
            ),
            pytest.param(
                "hygiene",
                [
                    "commit", "next", ("verify", "passed"), ("review", "clean"), ("fidelity", "clean"),
                    ("describe", "edited"), ("hygiene", "passed"), ("record", "written"),
                ],
                "finish",
                id="ci-fix",
            ),
            pytest.param("record", [("record", "withheld")], "open-pr", id="step-8-halt-without-remote-tracking"),
        ],
    )
    def test_each_fix_loop_of_the_skill_ends_in_its_state(
        self, succeed, reach, repo: Path, state: str, steps: list, final_state: str
    ) -> None:
        reach(state)
        for step in steps:
            if step == "commit":
                _commit(repo)
            elif isinstance(step, str):
                lines = succeed(step)
                assert not any(line.startswith("REPLACED:") for line in lines)
            else:
                succeed("report", *step)

        assert succeed("next")[0] == f"STATE: {final_state}"


def _write_untracked(repo: Path) -> None:
    (repo / "untracked.txt").write_text("new\n")


def _modify(repo: Path) -> None:
    (repo / _TRACKED_FILE_NAME).write_text("changed\n")


def _stage_only(repo: Path) -> None:
    _modify(repo)
    _git(repo, "add", _TRACKED_FILE_NAME)


def _hide_untracked(repo: Path) -> None:
    _git(repo, "config", "status.showUntrackedFiles", "no")
    _write_untracked(repo)


def _corrupt_index(repo: Path) -> None:
    (repo / ".git" / "index").write_bytes(b"not an index")
    status = subprocess.run(["git", "status"], cwd=repo, capture_output=True, check=False)
    assert status.returncode != 0 and status.stderr, "the fixture must make git status fail loudly"


def _write_hidden_submodule_file(checkout: Path) -> None:
    (checkout / _SUBMODULE_NAME / "untracked.txt").write_text("new\n")
    assert _git(checkout, "status", "--porcelain") == "", "the fixture must hide the change from a plain status"


def _hide_submodule_change(checkout: Path) -> None:
    _git(checkout, "config", "diff.ignoreSubmodules", "all")
    _write_hidden_submodule_file(checkout)


def _hide_submodule_untracked(checkout: Path) -> None:
    _git(checkout / _SUBMODULE_NAME, "config", "status.showUntrackedFiles", "no")
    _write_hidden_submodule_file(checkout)


def _same_checkout(repo: Path, tmp_path: Path) -> Path:
    return repo


def _submodule_checkout(repo: Path, tmp_path: Path) -> Path:
    worktree = tmp_path.resolve() / "submodule-worktree"
    _make_submodule_worktree(tmp_path, "feat/submodule", worktree, populate=True)
    return worktree


def _ignoring_submodule_checkout(repo: Path, tmp_path: Path) -> Path:
    checkout = _submodule_checkout(repo, tmp_path)
    _git(checkout, "config", "--file", ".gitmodules", f"submodule.{_SUBMODULE_NAME}.ignore", "all")
    _git(checkout, "add", ".gitmodules")
    _commit(checkout)
    return checkout


class TestCleanTreeGuard:
    @pytest.mark.parametrize("state", ["preconditions", "hygiene"])
    @pytest.mark.parametrize(
        ("checkout_for", "dirty", "reason"),
        [
            (_same_checkout, _modify, "dirty-tree"),
            (_same_checkout, _stage_only, "dirty-tree"),
            (_same_checkout, _write_untracked, "dirty-tree"),
            (_same_checkout, _hide_untracked, "dirty-tree"),
            (_submodule_checkout, _hide_submodule_change, "dirty-tree"),
            (_submodule_checkout, _hide_submodule_untracked, "dirty-tree"),
            (_ignoring_submodule_checkout, _write_hidden_submodule_file, "dirty-tree"),
            (_same_checkout, _corrupt_index, "git-failed"),
        ],
    )
    def test_passed_is_refused_over_a_tree_that_is_not_known_clean(
        self, invoke, reach, config: Path, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capfdbinary: pytest.CaptureFixture, state: str, checkout_for, dirty, reason: str,
    ) -> None:
        checkout = checkout_for(repo, tmp_path)
        # Building a checkout can print, and the first command's captured output would include it.
        capfdbinary.readouterr()
        monkeypatch.chdir(checkout)
        reach(state)
        dirty(checkout)
        before = _run_file(config).read_bytes()

        assert invoke("report", state, "passed") == _refused(reason)
        assert _run_file(config).read_bytes() == before

    @pytest.mark.parametrize("state", ["preconditions", "hygiene"])
    def test_an_ignored_file_leaves_the_tree_clean(self, succeed, reach, repo: Path, state: str) -> None:
        (repo / ".gitignore").write_text("ignored.txt\n")
        _git(repo, "add", ".gitignore")
        _commit(repo)
        reach(state)
        (repo / "ignored.txt").write_text("new\n")

        succeed("report", state, "passed")

    def test_the_guard_runs_no_fsmonitor_hook_named_in_repository_config(
        self, succeed, reach, repo: Path, tmp_path: Path
    ) -> None:
        marker, hook = fsmonitor_marker_hook(tmp_path)
        reach("preconditions")
        _git(repo, "config", "core.fsmonitor", str(hook))
        # Positive control: a plain status runs the hook.
        _git(repo, "status", "--porcelain")
        assert marker.exists()
        marker.unlink()

        succeed("report", "preconditions", "passed")

        assert not marker.exists()

    def test_the_guard_leaves_the_index_unwritten_over_a_stat_dirty_tree(self, succeed, reach, repo: Path) -> None:
        reach("preconditions")
        os.utime(repo / _TRACKED_FILE_NAME, (0, 0))
        index = repo / ".git" / "index"
        before = index.read_bytes()

        succeed("report", "preconditions", "passed")

        assert index.read_bytes() == before
        # Positive control: a plain status rewrites this index, so the tree was stat-dirty.
        _git(repo, "status", "--porcelain")
        assert index.read_bytes() != before


class TestRefusals:
    @pytest.mark.parametrize(
        ("reason", "state", "breakage", "refused_report", "accepted_report"),
        [
            ("no-run", "verify", "remove-run", ("verify", "passed"), ("verify", "passed")),
            ("unreadable-run", "verify", "corrupt-run", ("verify", "passed"), ("verify", "passed")),
            ("unwritable-run", "verify", "lock-directory", ("verify", "passed"), ("verify", "passed")),
            ("not-on-branch", "verify", "detach", ("verify", "passed"), ("verify", "passed")),
            ("git-failed", "preconditions", "corrupt-index", ("preconditions", "passed"), ("preconditions", "passed")),
            ("new-commit", "verify", "commit", ("verify", "passed"), ("verify", "passed")),
            ("wrong-state", "verify", None, ("review", "passed"), ("verify", "passed")),
            ("wrong-event", "verify", None, ("verify", "clean"), ("verify", "passed")),
            ("dirty-tree", "preconditions", "untracked", ("preconditions", "passed"), ("preconditions", "passed")),
        ],
    )
    def test_a_refusal_prints_its_one_line_and_changes_nothing(
        self, invoke, succeed, reach, config: Path, repo: Path, reason: str, state: str, breakage: str | None,
        refused_report: tuple[str, str], accepted_report: tuple[str, str],
    ) -> None:
        if reason == "unwritable-run" and os.geteuid() == 0:
            pytest.skip("absent: root writes through mode bits")
        reach(state)
        run_file = _run_file(config)
        unbroken = run_file.read_bytes()
        # The control: the same run accepts `accepted_report` while the refused condition is absent.
        succeed("report", *accepted_report)
        run_file.write_bytes(unbroken)
        breakages = {
            None: lambda: None,
            "remove-run": run_file.unlink,
            "corrupt-run": lambda: run_file.write_bytes(b"{"),
            "lock-directory": lambda: run_file.parent.chmod(0o500),
            "detach": lambda: _git(repo, "checkout", "-q", "--detach"),
            "corrupt-index": lambda: _corrupt_index(repo),
            "commit": lambda: _commit(repo),
            "untracked": lambda: _write_untracked(repo),
        }
        breakages[breakage]()
        before = run_file.read_bytes() if run_file.exists() else None

        try:
            assert invoke("report", *refused_report) == _refused(reason)
        finally:
            run_file.parent.chmod(0o700)

        if reason == "new-commit":
            assert (_saved(config)["state"], _saved(config)["commit"]) == ("verify", head_sha(repo))
        else:
            assert (run_file.read_bytes() if run_file.exists() else None) == before


_VALID_RUN = {"version": 1, "state": "verify", "commit": _OLD_COMMIT, "events": {"preconditions": "passed"}}


class TestRunFileFaults:
    @pytest.mark.parametrize(
        "content",
        [
            pytest.param(b"{", id="invalid-json"),
            pytest.param(b"\xff", id="not-utf-8"),
            pytest.param(b"[" * 1_000_000, id="too-deeply-nested"),
            pytest.param(b"[]", id="not-an-object"),
            *(
                pytest.param(
                    json.dumps({key: value for key, value in _VALID_RUN.items() if key != field}).encode(), id=f"no-{field}"
                )
                for field in _VALID_RUN
            ),
            *(
                pytest.param(json.dumps({**_VALID_RUN, **change}).encode(), id=label)
                for label, change in {
                    "extra-field": {"note": "x"},
                    "string-version": {"version": "1"},
                    "boolean-version": {"version": True},
                    "unknown-version": {"version": 2},
                    "number-state": {"state": 1},
                    "unknown-state": {"state": "reviewing"},
                    "number-commit": {"commit": 1},
                    "non-hex-commit": {"commit": "z" * 40},
                    "commit-with-newline": {"commit": _OLD_COMMIT + "\n"},
                    "no-commit-after-preconditions": {"commit": None},
                    "commit-in-preconditions": {"state": "preconditions"},
                    "list-events": {"events": []},
                    "number-event": {"events": {"verify": 1}},
                    "unknown-event-state": {"events": {"reviewing": "passed"}},
                    "unknown-event": {"events": {"verify": "clean"}},
                    "event-with-newline": {"events": {"verify": "passed\nSTATE: done"}},
                }.items()
            ),
        ],
    )
    def test_a_run_file_outside_its_closed_shape_is_unreadable_and_start_replaces_it(
        self, invoke, succeed, reach, config: Path, content: bytes
    ) -> None:
        if content.startswith(b"[["):
            with pytest.raises(RecursionError):
                json.loads(content)
        reach("verify")
        run_file = _run_file(config)
        run_file.write_bytes(content)

        assert invoke("next") == _refused("unreadable-run")
        assert invoke("report", "verify", "passed") == _refused("unreadable-run")
        assert run_file.read_bytes() == content
        assert succeed("start") == _block("preconditions")
        assert succeed("next") == _block("preconditions")

    @pytest.mark.parametrize("argv", [("next",), ("report", "verify", "passed")])
    def test_a_command_with_no_run_is_refused(self, invoke, argv: tuple[str, ...]) -> None:
        assert invoke(*argv) == _refused("no-run")

    def test_a_write_that_fails_before_the_replace_leaves_the_old_run(
        self, script, invoke, succeed, reach, config: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _fail_midway(data, handle) -> None:
            handle.write("{")
            raise OSError("no space left")

        reach("verify")
        before = _run_file(config).read_bytes()
        monkeypatch.setattr(script.json, "dump", _fail_midway)

        assert invoke("report", "verify", "passed") == _refused("unwritable-run")
        assert _run_file(config).read_bytes() == before
        assert succeed("next") == _block("verify")

    @pytest.mark.parametrize("argv", [("start",), ("next",)])
    def test_a_detached_head_is_not_on_a_branch(self, invoke, repo: Path, argv: tuple[str, ...]) -> None:
        _git(repo, "checkout", "-q", "--detach")

        assert invoke(*argv) == _refused("not-on-branch")

    def test_start_outside_any_git_repository_is_refused(
        self, invoke, config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        outside = tmp_path / "outside"
        outside.mkdir()
        monkeypatch.chdir(outside)

        assert invoke("start") == _refused("git-failed")
        assert list(config.iterdir()) == []


class TestStartOverAnExistingRun:
    @pytest.mark.parametrize("state", [state for state in _STATES if state not in ("preconditions", "done")])
    def test_an_unfinished_run_is_reported_as_replaced(self, succeed, reach, state: str) -> None:
        reach(state)

        assert succeed("start") == [f"REPLACED: {state}", *_block("preconditions")]
        assert succeed("next") == _block("preconditions")

    @pytest.mark.parametrize("earlier", ["done", "preconditions-by-start", "preconditions-by-conflict"])
    def test_a_finished_or_unstarted_run_is_replaced_silently(self, succeed, reach, earlier: str) -> None:
        if earlier == "done":
            reach("done")
        elif earlier == "preconditions-by-start":
            reach("preconditions")
        else:
            reach("hygiene")
            succeed("report", "hygiene", "conflict")

        assert succeed("start") == _block("preconditions")


class TestRunKey:
    def test_a_subdirectory_of_the_checkout_reads_the_run_of_its_root(
        self, succeed, reach, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reach("verify")
        subdirectory = repo / "nested"
        subdirectory.mkdir()
        monkeypatch.chdir(subdirectory)

        assert succeed("next") == _block("verify")

    def test_each_checkout_and_branch_keeps_its_own_run(
        self, succeed, config: Path, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        worktree = add_linked_worktree(repo, tmp_path.resolve() / "worktree", branch="linked")

        def _expected_run_file(checkout: Path, branch: str) -> Path:
            name = f"{hashlib.sha256(str(checkout).encode()).hexdigest()}.{hashlib.sha256(branch.encode()).hexdigest()}.json"
            return config / RUN_DIRECTORY / name

        succeed("start")
        monkeypatch.chdir(worktree)
        succeed("start")
        monkeypatch.chdir(repo)
        _git(repo, "checkout", "-q", "-b", "user/second")
        succeed("start")

        others = [_expected_run_file(repo, "main"), _expected_run_file(worktree, "linked")]
        before = [run_file.read_bytes() for run_file in others]
        succeed("report", "preconditions", "passed")

        assert [run_file.read_bytes() for run_file in others] == before
        assert sorted((config / RUN_DIRECTORY).iterdir()) == sorted([*others, _expected_run_file(repo, "user/second")])


class TestWalk:
    def test_a_run_and_its_fix_loop_walk_to_done_with_real_git(self, config: Path, repo: Path) -> None:
        assert list(config.iterdir()) == []

        def _walk(*argv: str) -> list[str]:
            completed = subprocess.run(
                [str(RUN_SCRIPT_PATH), *argv], cwd=repo, env=_clean_env(), capture_output=True, text=True, check=False
            )
            assert (completed.returncode, completed.stderr) == (0, ""), completed.stdout
            assert [path for path in config.rglob("*") if path.is_file()] == [_run_file(config)]
            return completed.stdout.splitlines()

        _walk("start")
        for state, event in _reports_to("open-pr"):
            lines = _walk("report", state, event)
        assert lines == _block("open-pr")
        for state, event in (("open-pr", "created"), ("publish", "published"), ("finish", "closed")):
            lines = _walk("report", state, event)
        assert lines == _block(
            "done", "verify passed", "review clean", "fidelity clean", "describe drafted", "record written"
        )

        _commit(repo)
        assert _walk("next") == _block("verify")

        printed = []
        for state, event in (
            ("verify", "passed"), ("review", "clean"), ("fidelity", "clean"), ("describe", "edited"),
            ("hygiene", "passed"), ("record", "written"), ("finish", "closed"),
        ):
            printed += _walk("report", state, event)
        assert "STATE: fidelity" in printed
        assert "STATE: done" in printed
        assert "STATE: open-pr" not in printed


class TestSettingsAgreement:
    def test_the_script_is_executable(self) -> None:
        assert os.access(RUN_SCRIPT_PATH, os.X_OK)

    def test_the_allow_entries_are_exactly_the_scripts_commands(self) -> None:
        allow = json.loads((CLAUDE_DIR / "settings.json").read_text())["permissions"]["allow"]
        commands = ["start", "next", *(f"report {state} {event}" for state, event in _ACCEPTED_PAIRS)]

        assert len(commands) == 24
        assert sorted(entry for entry in allow if RUN_SCRIPT_NAME in entry) == sorted(
            f"Bash({RUN_SCRIPT_COMMAND} {command})" for command in commands
        )

    def test_the_skill_text_gives_the_path_the_allow_entries_use(self) -> None:
        """A form the allow entries do not match, such as one behind `python3`, prompts."""
        given = re.findall(rf"`([^`\n]*{re.escape(RUN_SCRIPT_NAME)})", _SKILL_MD.read_text())

        assert set(given) == {RUN_SCRIPT_COMMAND}
