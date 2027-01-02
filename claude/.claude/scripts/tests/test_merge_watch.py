"""Tests for merge-watch.sh.

`_assert_ending` checks the `gh` shim's call count, so a `gh` call made outside `timeout` fails. test_lib_capped_for.py
covers what the cap itself does.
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
from helpers import MERGE_WATCH_INSTALLED_PATH, REPO_ROOT, write_prewarmed_stub

from ._command_shim_helpers import _read_logged_calls, _shim_call_logging_command, _shimmed_env

_SCRIPT = Path(__file__).parent.parent / "merge-watch.sh"

_PR_URL = "https://github.com/example-owner/example-repo/pull/41"
_GH_STDERR_MARKER = "gh-shim-stderr-marker"

# Values merge-watch.sh emits or parses outside its process, spelled out here or in helpers.py
# rather than read from the script so a drift in the script fails a test.
_SLEEP_CALL = ["60"]
_FAILED_LOOKUP_LIMIT = 60
_PR_URL_FORM = "https://github.com/<owner>/<repo>/pull/<number>"
_RESTART_COMMAND = f"{MERGE_WATCH_INSTALLED_PATH} {_PR_URL}"
_CLOSING_SENTENCE = (
    "This line is not the engineer's input: it answers no question and grants no authorization that the session waits "
    "for, so both stay pending."
)


def _merged_line(pr_url: str) -> str:
    return f"MERGE_WATCH_RESULT: merged {pr_url} -- Run /post-merge {pr_url} now. {_CLOSING_SENTENCE}"


def _unknown_line(*, lookup_exit: int) -> str:
    return (
        f"MERGE_WATCH_RESULT: unknown {_PR_URL} lookup_exit={lookup_exit} -- The PR's state is unknown, and this "
        "command has stopped looking. Tell the engineer that, with the lookup_exit status, and that "
        f"/post-merge {_PR_URL} looks once more in any kind of session. Tell them too that {_RESTART_COMMAND} run in "
        f"the background starts a new watch, but only in a cli session, and do neither unasked. {_CLOSING_SENTENCE}"
    )


_CLOSED_LINE = (
    f"MERGE_WATCH_RESULT: closed {_PR_URL} -- The PR closed without merging, and this command does not watch it if it "
    f"is reopened. Tell the engineer that, and that {_RESTART_COMMAND} run in the background starts a new watch, "
    f"but only in a cli session. Do not start it unasked, and recommend nothing. {_CLOSING_SENTENCE}"
)
_OPEN_LINE = (
    f"MERGE_WATCH_RESULT: open {_PR_URL} -- The PR has not merged. Tell the engineer that, and recommend nothing. "
    f"{_CLOSING_SENTENCE}"
)
_REFUSED_ARGUMENT_LINE = (
    "MERGE_WATCH_RESULT: refused-argument -- The argument is not a github.com PR URL, so this command looked nothing "
    f"up and watches nothing. Tell the engineer that, and that it takes the form {_PR_URL_FORM}. Never repeat the "
    f"argument. {_CLOSING_SENTENCE}"
)
_UNSUPPORTED_SESSION_LINE = (
    f"MERGE_WATCH_RESULT: unsupported-session {_PR_URL} -- No watch is running, because this kind of session is not "
    f"known to wake. Tell the engineer that, and that /post-merge {_PR_URL} gives the report after the merge. "
    f"{_CLOSING_SENTENCE}"
)


class _WatchRun(NamedTuple):
    result: subprocess.CompletedProcess[str]
    lookups: list[list[str]]
    sleeps: list[list[str]]
    gh_call_count: int


def _lookup_call(pr_url: str) -> list[str]:
    return ["10", "gh", "pr", "view", pr_url, "--json", "state", "--jq", ".state"]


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
    # The first shift drops the kill-after option.
    write_prewarmed_stub(
        shim_dir / "timeout",
        f'#!/usr/bin/env bash\nshift 2\n{_shim_call_logging_command(timeout_log)}shift\nexec "$@"\n',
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
    )


def _assert_ending(
    run: _WatchRun, line: str, *, exit_status: int, lookup_count: int, sleep_count: int, pr_url: str = _PR_URL
) -> None:
    assert run.result.stdout == f"{line}\n"
    assert run.result.stderr == ""
    assert run.result.returncode == exit_status, run.result
    assert run.lookups == [_lookup_call(pr_url)] * lookup_count
    assert run.gh_call_count == lookup_count
    assert run.sleeps == [_SLEEP_CALL] * sleep_count


def test_already_merged_pr_ends_the_watch_at_the_first_lookup(tmp_path: Path) -> None:
    run = _run_watch(tmp_path, [_PR_URL], replies=[(0, "MERGED")])

    _assert_ending(run, _merged_line(_PR_URL), exit_status=0, lookup_count=1, sleep_count=0)


def test_repository_name_with_dot_and_underscore_is_watched(tmp_path: Path) -> None:
    pr_url = "https://github.com/example-owner/example_repo.name/pull/41"

    run = _run_watch(tmp_path, [pr_url], replies=[(0, "MERGED")])

    _assert_ending(run, _merged_line(pr_url), exit_status=0, lookup_count=1, sleep_count=0, pr_url=pr_url)


def test_open_pr_is_looked_up_again_until_it_merges(tmp_path: Path) -> None:
    run = _run_watch(tmp_path, [_PR_URL], replies=[(0, "OPEN"), (0, "OPEN"), (0, "MERGED")])

    _assert_ending(run, _merged_line(_PR_URL), exit_status=0, lookup_count=3, sleep_count=2)


def test_closed_pr_ends_the_watch_without_sending_the_session_to_the_report(tmp_path: Path) -> None:
    run = _run_watch(tmp_path, [_PR_URL], replies=[(0, "CLOSED")])

    _assert_ending(run, _CLOSED_LINE, exit_status=0, lookup_count=1, sleep_count=0)


@pytest.mark.parametrize(
    ("arguments", "entrypoint"),
    [
        pytest.param([], "cli", id="no-argument"),
        pytest.param(["41"], "cli", id="bare-number"),
        pytest.param(["https://github.com/example-owner/example-repo/issues/41"], "cli", id="not-a-pr-url"),
        pytest.param([_PR_URL, "example-command"], "cli", id="second-argument"),
        pytest.param(["--once"], "cli", id="once-alone"),
        pytest.param([_PR_URL, "--once"], "cli", id="once-after-url"),
        pytest.param(["--once", "41"], "cli", id="once-with-refused-url"),
        pytest.param(["--once", _PR_URL, "example-command"], "cli", id="once-with-extra-argument"),
        pytest.param(["--example-flag", _PR_URL], "cli", id="unknown-flag"),
        pytest.param(["https://github.com/../example-repo/pull/41"], "cli", id="dot-dot-owner"),
        pytest.param(["https://github.com/example-owner/../pull/41"], "cli", id="dot-dot-repository"),
        pytest.param([f"{_PR_URL}; example-command"], "cli", id="text-after-on-same-line"),
        pytest.param([f"{_PR_URL}\nexample-command"], "cli", id="text-after-on-new-line"),
        pytest.param([f"{_PR_URL}\nexample-command"], None, id="text-after-on-new-line-entrypoint-unset"),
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

    _assert_ending(run, _REFUSED_ARGUMENT_LINE, exit_status=2, lookup_count=0, sleep_count=0)


def test_unknown_replies_in_a_row_end_the_watch(tmp_path: Path) -> None:
    replies = [(0, "gh-shim-unknown-state")] * _FAILED_LOOKUP_LIMIT

    run = _run_watch(tmp_path, [_PR_URL], replies=replies)

    _assert_ending(
        run,
        _unknown_line(lookup_exit=0),
        exit_status=1,
        lookup_count=_FAILED_LOOKUP_LIMIT,
        sleep_count=_FAILED_LOOKUP_LIMIT - 1,
    )


def test_failed_lookups_in_a_row_end_the_watch_with_the_last_exit_status(tmp_path: Path) -> None:
    # The failed calls reply MERGED, so a script that reads the reply before the exit status reports a merge.
    replies = [(1, "MERGED")] * (_FAILED_LOOKUP_LIMIT - 1) + [(4, "MERGED")]

    run = _run_watch(tmp_path, [_PR_URL], replies=replies)

    _assert_ending(
        run,
        _unknown_line(lookup_exit=4),
        exit_status=1,
        lookup_count=_FAILED_LOOKUP_LIMIT,
        sleep_count=_FAILED_LOOKUP_LIMIT - 1,
    )


def test_successful_lookup_resets_the_failure_count(tmp_path: Path) -> None:
    failures = [(1, "gh-shim-failure-reply")] * 35

    run = _run_watch(tmp_path, [_PR_URL], replies=[*failures, (0, "OPEN"), *failures, (0, "MERGED")])

    _assert_ending(run, _merged_line(_PR_URL), exit_status=0, lookup_count=72, sleep_count=71)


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

    _assert_ending(run, _UNSUPPORTED_SESSION_LINE, exit_status=0, lookup_count=0, sleep_count=0)


@pytest.mark.parametrize("entrypoint", [pytest.param("cli", id="cli"), pytest.param(None, id="entrypoint-unset")])
@pytest.mark.parametrize(
    ("reply", "line", "exit_status"),
    [
        pytest.param((0, "MERGED"), _merged_line(_PR_URL), 0, id="merged"),
        pytest.param((0, "CLOSED"), _CLOSED_LINE, 0, id="closed"),
        pytest.param((0, "OPEN"), _OPEN_LINE, 0, id="open"),
        pytest.param((4, "MERGED"), _unknown_line(lookup_exit=4), 1, id="failed-lookup"),
        pytest.param((0, "gh-shim-unknown-state"), _unknown_line(lookup_exit=0), 1, id="unknown-reply"),
    ],
)
def test_once_makes_one_lookup_and_prints_the_state(
    tmp_path: Path, reply: tuple[int, str], line: str, exit_status: int, entrypoint: str | None
) -> None:
    run = _run_watch(tmp_path, ["--once", _PR_URL], replies=[reply], entrypoint=entrypoint)

    _assert_ending(run, line, exit_status=exit_status, lookup_count=1, sleep_count=0)


def test_skill_the_merged_line_names_holds_the_one_lookup_command() -> None:
    named_skill = re.search(r" -- Run /([a-z-]+) ", _merged_line(_PR_URL))
    assert named_skill

    skill_md = REPO_ROOT / "claude-skills" / "skills" / named_skill[1] / "SKILL.md"

    assert f"`{MERGE_WATCH_INSTALLED_PATH} --once <pr-url>`" in skill_md.read_text()
