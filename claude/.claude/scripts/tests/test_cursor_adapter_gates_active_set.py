"""The active set's publish and removal are idempotent under duplicated and racing events."""

from __future__ import annotations

import json
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest
from helpers import CLAUDE_DIR

from ._cursor_gates_helpers import (
    ACTIVE_SET_DIR,
    CODE_WRITER_TYPE,
    ENTRY_ABSENT,
    ENTRY_ADDED,
    ENTRY_BAD_KEYS,
    ENTRY_ID_KEY,
    ENTRY_PUBLISH_FAILED,
    ENTRY_REMOVED,
    ENTRY_TEMP_PREFIX,
    ENTRY_TYPE_KEY,
    ENTRY_UNLINK_FAILED,
    LONG_SUBAGENT_ID,
    PERMISSIVE_TYPE,
    PLAN_WRITER_TYPE,
    PROCESS_TIMEOUT_SECONDS,
    UNATTRIBUTED_TEXT,
    WEB_TOOLS_TYPE,
    attribution_args,
    classify_args,
    decision,
    entry_file_name,
    gates_env,
    is_deny,
    last_line,
    marked,
    plant_entry,
    read_entry,
    run_classify,
    run_start,
    run_stop,
    run_with_seams,
    set_dir,
    set_names,
    start_payload,
    stop_payload,
    write_call,
)
from ._cursor_shim_helpers import SHIM_LOADER_PRELUDE, _scratch, _workspace

sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_payloads import SHIM, SHIM_INTERPRETER_FLAGS, read_log_lines, shim_process_env  # noqa: E402 (the import needs the sys.path entry above)

RACING_STARTS = 8
# Each racing process waits this long between looks at the release file, and the test waits as long between looks at the
# ready files. A project choice: short beside a shim run, so the released runs overlap.
BARRIER_POLL_SECONDS = 0.001
# A program, run as `python3 -I -S -c`, that loads the shim, says it is ready, and runs the shim on its stdin only once the
# release file exists. The shim's deadline starts inside `run`, after the release.
BARRIER_PROGRAM = (
    r"""
import json, os, sys, time
config = json.loads(sys.argv[1])
shim = config["shim"]
"""
    + SHIM_LOADER_PRELUDE
    + r"""open(config["ready"], "w").close()
while not os.path.exists(config["release"]):
    time.sleep(config["poll"])
sys.exit(namespace["run"](config["argv"]))
"""
)


def _start_together(env, tmp_path: Path, payloads: list[tuple[dict, list[str]]]) -> list[subprocess.CompletedProcess]:
    """Holds every shim process at a start barrier until all have loaded the shim, then releases them together."""
    barrier = tmp_path / "barrier"
    barrier.mkdir()
    release = barrier / "release"
    ready_files = [barrier / f"ready-{index}" for index in range(len(payloads))]
    processes = []
    try:
        for index, (payload, args) in enumerate(payloads):
            stdin_file = barrier / f"stdin-{index}"
            stdin_file.write_text(json.dumps(payload))
            config = {"shim": str(SHIM), "argv": args, "ready": str(ready_files[index]), "release": str(release),
                      "poll": BARRIER_POLL_SECONDS}
            with stdin_file.open("rb") as stdin:
                processes.append(
                    subprocess.Popen(
                        [sys.executable, *SHIM_INTERPRETER_FLAGS, "-c", BARRIER_PROGRAM, json.dumps(config)],
                        stdin=stdin,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        cwd=_scratch(tmp_path),
                        env=shim_process_env(env),
                    )
                )
        give_up_at = time.monotonic() + PROCESS_TIMEOUT_SECONDS
        while not all(path.exists() for path in ready_files):
            assert time.monotonic() < give_up_at, "a racing shim process never reached the barrier"
            time.sleep(BARRIER_POLL_SECONDS)
        release.touch()
        outputs = [process.communicate(timeout=PROCESS_TIMEOUT_SECONDS) for process in processes]
    finally:
        # A barrier that never releases leaves its processes polling forever, so none outlives the test.
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.communicate()
    return [
        subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)
        for process, (stdout, stderr) in zip(processes, outputs, strict=True)
    ]


def _no_temporary_names(env) -> bool:
    return not [name for name in set_names(env) if name.startswith(ENTRY_TEMP_PREFIX)]


class TestActiveSetDoubleFire:
    def test_a_duplicated_start_leaves_one_entry(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        payload = start_payload(_workspace(tmp_path), PLAN_WRITER_TYPE)
        for _ in range(2):
            assert decision(run_start(env, tmp_path, payload)) == {}
            assert last_line(env)["entry"] == ENTRY_ADDED
        assert set_names(env) == [entry_file_name(LONG_SUBAGENT_ID)]

    def test_a_duplicated_stop_removes_once_and_then_finds_none(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE))
        run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE))
        assert last_line(env)["entry"] == ENTRY_REMOVED
        run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE))
        assert last_line(env)["entry"] == ENTRY_ABSENT
        assert set_names(env) == []

    def test_distinct_starts_racing_under_one_parent_each_publish_one_entry(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        ids = [f"racing-subagent-{index}" for index in range(RACING_STARTS)]
        starts = [(start_payload(root, PLAN_WRITER_TYPE, value), attribution_args("start")) for value in ids]
        results = _start_together(env, tmp_path, starts)
        assert all(result.returncode == 0 for result in results)
        assert set_names(env) == sorted(entry_file_name(value) for value in ids)
        assert [line["entry"] for line in read_log_lines(env)] == [ENTRY_ADDED] * RACING_STARTS

    def test_a_start_racing_a_siblings_stop_leaves_exactly_the_new_entry(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        run_start(env, tmp_path, start_payload(root, PERMISSIVE_TYPE, "sibling"))
        results = _start_together(
            env,
            tmp_path,
            [
                (start_payload(root, PLAN_WRITER_TYPE), attribution_args("start")),
                (stop_payload(root, PERMISSIVE_TYPE, "sibling"), attribution_args("stop")),
            ],
        )
        assert all(result.returncode == 0 for result in results)
        assert set_names(env) == [entry_file_name(LONG_SUBAGENT_ID)]

    @pytest.mark.parametrize("pair", ["two-starts", "start-and-its-own-stop"])
    def test_racing_events_for_one_subagent_leave_at_most_one_entry_and_no_temporary_name(
        self, tmp_path: Path, pair: str
    ) -> None:
        """A start-and-stop pair ends with or without the entry, depending on which event runs first."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        start = (start_payload(root, PLAN_WRITER_TYPE), attribution_args("start"))
        second = start if pair == "two-starts" else (stop_payload(root, PLAN_WRITER_TYPE), attribution_args("stop"))

        results = _start_together(env, tmp_path, [start, second])

        assert all(result.returncode == 0 for result in results)
        entry_names = [entry_file_name(LONG_SUBAGENT_ID)]
        assert set_names(env) in ([entry_names] if pair == "two-starts" else [[], entry_names])
        if pair == "two-starts":
            # A publish that failed on the second start with the entry already present would leave one entry too.
            assert [line["entry"] for line in read_log_lines(env)] == [ENTRY_ADDED, ENTRY_ADDED]

    def test_a_partial_temporary_file_is_never_read_as_an_entry(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, CODE_WRITER_TYPE, LONG_SUBAGENT_ID)
        torn_write = f'{{"{ENTRY_ID_KEY}": "x", "subag'.encode()
        plant_entry(env, PLAN_WRITER_TYPE, "x", name=ENTRY_TEMP_PREFIX + "0" * 32, raw=torn_write)
        assert decision(run_classify(env, tmp_path, marked(write_call(root)))) == {}

    def test_a_full_disk_at_the_flush_publishes_nothing_and_logs_its_cause(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        start = start_payload(root, PLAN_WRITER_TYPE)
        assert decision(run_with_seams(env, tmp_path, start, attribution_args("start"), {"flush": "ENOSPC"})) == {}
        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_PUBLISH_FAILED, "ENOSPC")
        assert set_names(env) == []
        output = decision(run_classify(env, tmp_path, marked(write_call(root))))
        assert is_deny(output)
        assert UNATTRIBUTED_TEXT in output["agent_message"]

    def test_a_start_its_stop_and_a_duplicated_start_leave_one_entry_with_private_modes(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE))
        assert stat.S_IMODE((env.state_dir / ACTIVE_SET_DIR).stat().st_mode) == 0o700
        assert stat.S_IMODE(set_dir(env).stat().st_mode) == 0o700
        assert stat.S_IMODE((set_dir(env) / entry_file_name(LONG_SUBAGENT_ID)).stat().st_mode) == 0o600
        run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE))
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE))
        assert set_names(env) == [entry_file_name(LONG_SUBAGENT_ID)]
        assert read_entry(env, LONG_SUBAGENT_ID)[ENTRY_TYPE_KEY] == PLAN_WRITER_TYPE

    def test_an_entry_removed_after_the_listing_is_absent_not_unreadable(self, tmp_path: Path) -> None:
        """The removed entry's type permits a Write and the kept entry's does not, so the deny shows the seam fired: a read
        that kept the removed entry would pass the Write through the union."""
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        removed = plant_entry(env, CODE_WRITER_TYPE, "removed-after-listing")
        plant_entry(env, WEB_TOOLS_TYPE, "kept")
        seam = {"read": {"errno": "ENOENT", "only": removed.name, "remove_first": True}}

        output = decision(run_with_seams(env, tmp_path, marked(write_call(root)), classify_args(), seam))

        assert is_deny(output), output
        assert f'"{WEB_TOOLS_TYPE}"' in output["agent_message"]
        assert f'"{CODE_WRITER_TYPE}"' not in output["agent_message"]

    def test_with_every_listed_entry_removed_the_call_takes_the_unattributed_verdict(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        plant_entry(env, PLAN_WRITER_TYPE, "removed-after-listing")
        seam = {"read": {"errno": "ENOENT", "remove_first": True}}
        output = decision(run_with_seams(env, tmp_path, marked(write_call(root)), classify_args(), seam))
        assert is_deny(output)
        assert UNATTRIBUTED_TEXT in output["agent_message"]

    def test_each_stop_outcome_is_logged_and_none_raises(self, tmp_path: Path) -> None:
        env = gates_env(tmp_path)
        root = _workspace(tmp_path)
        assert decision(run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE))) == {}
        assert last_line(env)["entry"] == ENTRY_ABSENT
        run_start(env, tmp_path, start_payload(root, PLAN_WRITER_TYPE))
        assert decision(run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE, None))) == {}
        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_BAD_KEYS, "subagent_id:absent")
        stop = stop_payload(root, PLAN_WRITER_TYPE)
        assert decision(run_with_seams(env, tmp_path, stop, attribution_args("stop"), {"unlink": "EISDIR"})) == {}
        line = last_line(env)
        assert (line["entry"], line["cause"]) == (ENTRY_UNLINK_FAILED, "EISDIR")
        assert decision(run_stop(env, tmp_path, stop_payload(root, PLAN_WRITER_TYPE))) == {}
        assert last_line(env)["entry"] == ENTRY_REMOVED
        assert set_dir(env).is_dir()
        assert _no_temporary_names(env)
