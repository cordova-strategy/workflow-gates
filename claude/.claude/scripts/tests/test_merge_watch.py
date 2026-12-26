"""Tests for merge-watch.sh.

`gh`, `timeout` and `sleep` are bash shims on PATH, so no case reaches GitHub or waits. The `gh` shim answers lookup N
with line N of a reply list and writes marker text to stderr on every call. The `timeout` shim logs its arguments and
runs the command with no cap. `_assert_ending` also checks the `gh` shim's call count, so a `gh` call made outside
`timeout` fails. test_lib_capped_for.py covers what the cap itself does.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import textwrap
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import MERGE_WATCH_INSTALLED_PATH, MERGE_WATCH_PR_URL_FORM, REPO_ROOT, write_prewarmed_stub

from .conftest import _read_logged_calls, _shim_call_logging_command, _shimmed_env

_SCRIPT = Path(__file__).parent.parent / "merge-watch.sh"

_PR_URL = "https://github.com/example-owner/example-repo/pull/41"
_GH_STDERR_MARKER = "gh-shim-stderr-marker"

# Values merge-watch.sh emits or parses outside its process, spelled out here or in helpers.py
# rather than read from the script so a drift in the script fails a test.
_SLEEP_CALL = ["60"]
_FAILED_LOOKUP_LIMIT = 60
_RESTART_COMMAND = f"{MERGE_WATCH_INSTALLED_PATH} {_PR_URL}"


class _WatchRun(NamedTuple):
    result: subprocess.CompletedProcess[str]
    lookups: list[list[str]]
    sleeps: list[list[str]]
    gh_call_count: int
    gh_output_texts: list[str]


def _lookup_call(pr_url: str) -> list[str]:
    return ["-k", "2", "10", "gh", "pr", "view", pr_url, "--json", "state", "--jq", ".state"]


def _gh_shim_source(replies_file: Path, cursor_file: Path) -> str:
    """A `gh` that answers its Nth call with the Nth `<exit status> <stdout>` line of replies_file, and exits 99 once the
    lines run out."""
    cursor = shlex.quote(str(cursor_file))
    return textwrap.dedent(f"""\
        #!/usr/bin/env bash
        printf '%s\\n' {_GH_STDERR_MARKER} >&2
        call_index=0
        if [[ -f {cursor} ]]; then read -r call_index < {cursor}; fi
        echo "$((call_index + 1))" > {cursor}
        line_index=0
        while IFS=' ' read -r exit_status reply; do
          if (( line_index == call_index )); then
            printf '%s\\n' "$reply"
            exit "$exit_status"
          fi
          line_index=$((line_index + 1))
        done < {shlex.quote(str(replies_file))}
        exit 99
    """)


def _run_watch(
    tmp_path: Path,
    arguments: Sequence[str],
    *,
    replies: Sequence[tuple[int, str]] = (),
    entrypoint: str | None = "cli",
) -> _WatchRun:
    replies_file = tmp_path / "gh-replies.txt"
    replies_file.write_text("".join(f"{exit_status} {reply}\n" for exit_status, reply in replies))
    cursor_file = tmp_path / "gh-cursor"
    env = _shimmed_env(tmp_path, _gh_shim_source(replies_file, cursor_file))
    shim_dir = Path(env["PATH"].split(os.pathsep)[0])
    timeout_log = tmp_path / "timeout-calls.log"
    sleep_log = tmp_path / "sleep-calls.log"
    # `shift 3` drops `-k 2 <seconds>`, leaving the command the cap would have run.
    write_prewarmed_stub(
        shim_dir / "timeout", f'#!/usr/bin/env bash\n{_shim_call_logging_command(timeout_log)}shift 3\nexec "$@"\n'
    )
    write_prewarmed_stub(shim_dir / "sleep", f"#!/usr/bin/env bash\n{_shim_call_logging_command(sleep_log)}")
    env.pop("CLAUDE_CODE_ENTRYPOINT", None)
    if entrypoint is not None:
        env["CLAUDE_CODE_ENTRYPOINT"] = entrypoint

    result = subprocess.run(
        [str(_SCRIPT), *arguments], env=env, cwd=tmp_path, capture_output=True, text=True, check=False,
        # A hang guard, so a watch that never ends fails its test.
        timeout=60,
    )

    return _WatchRun(
        result=result,
        lookups=_read_logged_calls(timeout_log),
        sleeps=_read_logged_calls(sleep_log),
        gh_call_count=int(cursor_file.read_text()) if cursor_file.exists() else 0,
        gh_output_texts=[_GH_STDERR_MARKER, *(reply for _, reply in replies)],
    )


def _assert_ending(
    run: _WatchRun, *, exit_status: int, lookup_count: int, sleep_count: int, pr_url: str = _PR_URL
) -> str:
    """Assert what every ending shares and return its one stdout line."""
    assert run.result.returncode == exit_status, run.result
    lines = run.result.stdout.splitlines()
    assert len(lines) == 1, run.result.stdout
    assert "not the engineer's input" in lines[0]
    assert "answers no question" in lines[0]
    assert "grants no authorization" in lines[0]
    assert "so both stay pending" in lines[0]
    assert run.lookups == [_lookup_call(pr_url)] * lookup_count
    assert run.gh_call_count == lookup_count
    assert run.sleeps == [_SLEEP_CALL] * sleep_count
    for gh_output_text in run.gh_output_texts:
        assert gh_output_text not in run.result.stdout
        assert gh_output_text not in run.result.stderr
    return lines[0]


def test_already_merged_pr_ends_at_once_and_names_a_skill_this_repo_has(tmp_path: Path) -> None:
    run = _run_watch(tmp_path, [_PR_URL], replies=[(0, "MERGED")])

    line = _assert_ending(run, exit_status=0, lookup_count=1, sleep_count=0)
    named_skill = re.search(rf"Run /([a-z-]+) {re.escape(_PR_URL)} ", line)
    assert named_skill, line
    assert (REPO_ROOT / "claude-skills" / "skills" / named_skill[1] / "SKILL.md").is_file()


def test_repository_name_with_dot_and_underscore_is_watched(tmp_path: Path) -> None:
    pr_url = "https://github.com/example-owner/example_repo.name/pull/41"

    run = _run_watch(tmp_path, [pr_url], replies=[(0, "MERGED")])

    line = _assert_ending(run, exit_status=0, lookup_count=1, sleep_count=0, pr_url=pr_url)
    assert f"/post-merge {pr_url}" in line


def test_open_pr_is_looked_up_again_until_it_merges(tmp_path: Path) -> None:
    run = _run_watch(tmp_path, [_PR_URL], replies=[(0, "OPEN"), (0, "OPEN"), (0, "MERGED")])

    line = _assert_ending(run, exit_status=0, lookup_count=3, sleep_count=2)
    assert f"/post-merge {_PR_URL}" in line


def test_closed_pr_offers_a_restart_and_does_not_send_the_session_to_the_report(tmp_path: Path) -> None:
    run = _run_watch(tmp_path, [_PR_URL], replies=[(0, "CLOSED")])

    line = _assert_ending(run, exit_status=0, lookup_count=1, sleep_count=0)
    assert "closed without merging" in line
    assert "/post-merge" not in line
    assert _RESTART_COMMAND in line
    assert "nothing watches it if it is reopened" in line
    assert "Recommend nothing" in line


@pytest.mark.parametrize(
    ("arguments", "entrypoint"),
    [
        pytest.param([], "cli", id="no-argument"),
        pytest.param(["41"], "cli", id="bare-number"),
        pytest.param(["https://github.com/example-owner/example-repo/issues/41"], "cli", id="not-a-pr-url"),
        pytest.param(["https://github.com/../example-repo/pull/41"], "cli", id="dot-dot-owner"),
        pytest.param(["https://github.com/example-owner/../pull/41"], "cli", id="dot-dot-repository"),
        pytest.param([f"{_PR_URL}; example-command"], "cli", id="text-after-on-same-line"),
        pytest.param([f"{_PR_URL}\nexample-command"], "cli", id="text-after-on-new-line"),
        pytest.param([f"{_PR_URL}\nexample-command"], None, id="text-after-on-new-line-entrypoint-unset"),
        pytest.param([_PR_URL, "example-command"], "cli", id="second-argument"),
        pytest.param([f"example-command {_PR_URL}"], "cli", id="text-before"),
        pytest.param([f"example-command\n{_PR_URL}"], "cli", id="line-before"),
        pytest.param([f"https://example.test/{_PR_URL}"], "cli", id="other-host-url-before"),
        pytest.param(
            [f"https://github.example.test/example-owner/example-repo/pull/7?next={_PR_URL}"],
            "cli",
            id="other-host-pr-url-before",
        ),
        pytest.param(
            ["https://github.example.test/example-owner/example-repo/pull/41"], "cli", id="enterprise-style-host"
        ),
        pytest.param(["https://example.ghe.com/example-owner/example-repo/pull/41"], "cli", id="ghe-com-host"),
        pytest.param(
            ["https://github.com.example.test/example-owner/example-repo/pull/41"], "cli", id="suffixed-host"
        ),
        pytest.param(
            ["https://github.com@example.test/example-owner/example-repo/pull/41"], "cli", id="userinfo-host"
        ),
        pytest.param(["https://github-com/example-owner/example-repo/pull/41"], "cli", id="dash-for-dot-host"),
    ],
)
def test_argument_that_is_not_a_github_com_pr_url_is_refused_with_no_lookup(
    tmp_path: Path, arguments: list[str], entrypoint: str | None
) -> None:
    run = _run_watch(tmp_path, arguments, entrypoint=entrypoint)

    line = _assert_ending(run, exit_status=2, lookup_count=0, sleep_count=0)
    assert "no watch is running" in line
    assert MERGE_WATCH_PR_URL_FORM in line
    for argument in arguments:
        for argument_line in argument.splitlines():
            assert argument_line not in line
            assert argument_line not in run.result.stderr


def test_unknown_replies_in_a_row_end_the_watch(tmp_path: Path) -> None:
    replies = [(0, "gh-shim-unknown-state")] * _FAILED_LOOKUP_LIMIT

    run = _run_watch(tmp_path, [_PR_URL], replies=replies)

    line = _assert_ending(
        run, exit_status=1, lookup_count=_FAILED_LOOKUP_LIMIT, sleep_count=_FAILED_LOOKUP_LIMIT - 1
    )
    assert "state is unknown" in line
    assert "status 0" in line


def test_failed_lookups_in_a_row_end_the_watch_with_the_last_exit_status(tmp_path: Path) -> None:
    # The failed calls reply MERGED, so a script that reads the reply before the exit status reports a merge.
    replies = [(1, "MERGED")] * (_FAILED_LOOKUP_LIMIT - 1) + [(4, "MERGED")]

    run = _run_watch(tmp_path, [_PR_URL], replies=replies)

    line = _assert_ending(
        run, exit_status=1, lookup_count=_FAILED_LOOKUP_LIMIT, sleep_count=_FAILED_LOOKUP_LIMIT - 1
    )
    assert "state is unknown" in line
    assert "status 4" in line
    assert _RESTART_COMMAND in line
    assert "do not restart it unasked" in line


def test_successful_lookup_resets_the_failure_count(tmp_path: Path) -> None:
    failures = [(1, "gh-shim-failure-reply")] * 35

    run = _run_watch(tmp_path, [_PR_URL], replies=[*failures, (0, "OPEN"), *failures, (0, "MERGED")])

    line = _assert_ending(run, exit_status=0, lookup_count=72, sleep_count=71)
    assert f"/post-merge {_PR_URL}" in line


@pytest.mark.parametrize(
    "entrypoint",
    [
        pytest.param("sdk-cli", id="sdk-cli"),
        pytest.param("example-entrypoint", id="invented-value"),
        pytest.param(None, id="unset"),
    ],
)
def test_session_that_is_not_cli_is_not_watched(tmp_path: Path, entrypoint: str | None) -> None:
    run = _run_watch(tmp_path, [_PR_URL], entrypoint=entrypoint)

    line = _assert_ending(run, exit_status=0, lookup_count=0, sleep_count=0)
    assert "no watch is running" in line
    assert f"/post-merge {_PR_URL}" in line
