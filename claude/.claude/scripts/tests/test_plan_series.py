"""Tests for plan_series.py, which parses a plan's `Series:` list and names the next PR from GitHub."""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import plan_series
import pytest
from helpers import SKILLS_DIR, write_prewarmed_stub
from plan_series import parse_series

from ._gh_lookup_helpers import _COLOR_FORCING_ENVIRONMENT
from ._series_list_helpers import OLD_FORMAT_SERIES, series_item, series_list, series_text
from .conftest import _read_logged_calls, _shim_call_logging_command, _shimmed_env

_SCRIPT = Path(__file__).resolve().parents[1] / "plan_series.py"

_PR_URL = "https://github.com/example-owner/example.site_repo/pull/41"
_ACCOUNT = "example-owner"
_GH_STDERR_MARKER = "gh-shim-stderr-marker"
_USAGE_LINE = (
    "usage: plan_series.py <pr-url> <plan path>, where <pr-url> is https://github.com/<owner>/<repo>/pull/<number>"
)


def _pr_url(number: int) -> str:
    return f"https://github.com/example-owner/example.site_repo/pull/{number}"


def _next_open_line(branch: str, number: int) -> str:
    return (
        f"PLAN_SERIES_RESULT: next-open {branch} {_pr_url(number)} -- This is the next PR, and it is open. "
        "Recommend finishing or reviewing it, on its own branch. Nobody has checked any PR listed after it, except "
        "the merged PR."
    )


def _next_closed_line(branch: str, number: int) -> str:
    return (
        f"PLAN_SERIES_RESULT: next-closed {branch} {_pr_url(number)} -- This is the next PR, and it closed without "
        "merging. Recommend that the engineer decide whether to reopen, replace or drop it. Nobody has checked any PR "
        "listed after it, except the merged PR."
    )


def _next_not_opened_line(branch: str) -> str:
    return (
        f"PLAN_SERIES_RESULT: next-not-opened {branch} -- This is the next PR, and the merged PR's repository has none "
        "from this branch, not counting other accounts' branches. Recommend building it on a branch with exactly this "
        "name. Nobody has checked any PR listed after it, except the merged PR."
    )


_ALL_MERGED_LINE = (
    "PLAN_SERIES_RESULT: all-merged -- Every PR on the list has merged. Recommend none of them, and never say that "
    "the series is done."
)


def _unknown_line(branch: str) -> str:
    return (
        f"PLAN_SERIES_RESULT: unknown {branch} -- Every PR listed before this one has merged, and this one's status "
        "could not be read. Say so, and recommend no PR from the list. Nobody has checked any PR listed after it, "
        "except the merged PR."
    )


_UNCHECKED_LINE = (
    "PLAN_SERIES_RESULT: unchecked -- No PR on a list in the plan was looked up. Either no list in the fixed format "
    "could be read from the plan, or the merged PR's branch or its owner could not be read, or that branch is not on "
    "the list. Say so, and say that nobody has checked the status of the PRs that the plan lists."
)


def _view_call() -> list[str]:
    return ["pr", "view", _PR_URL, "--json", "headRefName,headRepositoryOwner"]


def _list_call(branch: str) -> list[str]:
    return [
        "pr", "list", "--repo", "github.com/example-owner/example.site_repo", f"--head={branch}", "--state", "all",
        "--limit", "100", "--json", "number,state,headRepositoryOwner",
    ]


def _view_reply(branch: str, login: str = _ACCOUNT) -> tuple[int, str]:
    return 0, json.dumps({"headRefName": branch, "headRepositoryOwner": {"login": login}})


def _pull_request(number: object, state: str, owner: dict | None = None) -> dict:
    """A `gh pr list` entry, from the merged PR's account unless `owner` says otherwise."""
    return {"number": number, "state": state, "headRepositoryOwner": owner or {"login": _ACCOUNT}}


def _list_reply(*pull_requests: dict) -> tuple[int, str]:
    return 0, json.dumps(list(pull_requests))


def _gh_shim_source(replies_dir: Path, calls_log: Path) -> str:
    """A `gh` that answers `pr list --head=<branch>` from the reply named for that branch, and any other call from the
    `view` reply. A reply's first line is the exit status and the rest is stdout. A call with no reply exits 99, and a
    call with a non-empty color-forcing variable exits 98."""
    color_forcing_is_off = " && ".join(f"-z ${{{name}:-}}" for name in _COLOR_FORCING_ENVIRONMENT)
    return (
        "#!/usr/bin/env bash\n"
        f"{_shim_call_logging_command(calls_log)}"
        f"printf '%s\\n' {_GH_STDERR_MARKER} >&2\n"
        f"[[ {color_forcing_is_off} ]] || exit 98\n"
        "reply_name=view\n"
        'for argument in "$@"; do\n'
        "  if [[ $argument == --head=* ]]; then reply_name=head-${argument#--head=}; fi\n"
        "done\n"
        f"reply_file={shlex.quote(str(replies_dir))}/${{reply_name//\\//%}}\n"
        "[[ -f $reply_file ]] || exit 99\n"
        '{ read -r exit_status; cat; } < "$reply_file"\n'
        'exit "$exit_status"\n'
    )


class _Run(NamedTuple):
    status: int
    stdout: str
    stderr: str
    gh_calls: list[list[str]]


def _run_script(
    tmp_path: Path,
    arguments: list[str],
    *,
    view: tuple[int, str] | None = None,
    heads: dict[str, tuple[int, str]] | None = None,
    gh_on_path: bool = True,
) -> _Run:
    replies_dir = tmp_path / "gh-replies"
    replies_dir.mkdir()
    named_replies = {f"head-{branch}".replace("/", "%"): reply for branch, reply in (heads or {}).items()}
    if view is not None:
        named_replies["view"] = view
    for name, (exit_status, stdout) in named_replies.items():
        (replies_dir / name).write_text(f"{exit_status}\n{stdout}")
    calls_log = tmp_path / "gh-calls.log"
    shim_source = _gh_shim_source(replies_dir, calls_log)
    env = _shimmed_env(tmp_path, shim_source)
    env.update(_COLOR_FORCING_ENVIRONMENT)
    # The script's cap on `gh` is real here, so the stub's slow first exec is paid before the run.
    write_prewarmed_stub(Path(env["PATH"].split(os.pathsep)[0]) / "gh", shim_source)
    if not gh_on_path:
        empty_dir = tmp_path / "empty-path"
        empty_dir.mkdir()
        env["PATH"] = str(empty_dir)

    completed = subprocess.run(
        [sys.executable, str(_SCRIPT), *arguments], env=env, cwd=tmp_path, capture_output=True, text=True, check=False,
        # A hang guard, so a lookup that never ends fails its test.
        timeout=60,
    )

    return _Run(completed.returncode, completed.stdout, completed.stderr, _read_logged_calls(calls_log))


def _plan_bytes(context: str) -> bytes:
    return f"# Title\n\n{context}\n## Approach\n\nDesign.\n".encode()


def _write_plan(tmp_path: Path, content: bytes) -> str:
    plan_path = tmp_path / "plan.md"
    plan_path.write_bytes(content)
    return str(plan_path)


def _assert_result(run: _Run, line: str, gh_calls: list[list[str]]) -> None:
    assert run.stdout == f"{line}\n"
    assert run.stderr == ""
    assert run.status == 0
    assert run.gh_calls == gh_calls


def _assert_series_result(
    tmp_path: Path,
    branches: list[str],
    line: str,
    *,
    view: tuple[int, str],
    heads: dict[str, tuple[int, str]],
    looked_up: list[str],
) -> None:
    plan_path = _write_plan(tmp_path, _plan_bytes(series_list(*branches)))

    run = _run_script(tmp_path, [_PR_URL, plan_path], view=view, heads=heads)

    _assert_result(run, line, [_view_call(), *(_list_call(branch) for branch in looked_up)])


class TestParser:
    @pytest.mark.parametrize(
        ("text", "branches"),
        [
            (series_list("first-change", "second-change", "third-change"), ("first-change", "second-change", "third-change")),
            (series_list("TICKET-1/first-change"), ("TICKET-1/first-change",)),
            (series_list("release.2_fix"), ("release.2_fix",)),
            (series_text(series_item(1, "first-change", "one\u2028scope")), ("first-change",)),
            (
                series_text(series_item(1, "first-change"), "", series_item(2, "second-change")),
                ("first-change", "second-change"),
            ),
        ],
        ids=["several-items", "ticket-prefix", "dot-and-underscore", "scope-with-u2028", "blank-line-between-items"],
    )
    def test_reads_the_branches_of_a_list_in_the_format(self, text: str, branches: tuple[str, ...]) -> None:
        series = parse_series(text.split("\n"))

        assert (series.branches, series.bad_lines) == (branches, ())

    def test_a_series_line_only_below_the_approach_heading_is_no_list(self) -> None:
        lines = ["## Context", "", "## Approach", "", *series_list("first-change").split("\n")]

        series = parse_series(lines)

        assert (series.series_line, series.branches, series.bad_lines) == (None, (), ())

    @pytest.mark.parametrize(
        ("text", "bad_lines"),
        [
            (OLD_FORMAT_SERIES, (1,)),
            (series_text(), (1,)),
            (series_list("first-change") + series_list("second-change"), (1, 4)),
            ("Series: \n\n" + series_item(1, "first-change") + "\n", (1,)),
        ],
        ids=["old-format-prose", "no-items", "second-series-line", "trailing-space"],
    )
    def test_refuses_the_list(self, text: str, bad_lines: tuple[int, ...]) -> None:
        series = parse_series(text.split("\n"))

        assert (series.branches, series.bad_lines) == ((), bad_lines)

    # The first item is on line 3.
    @pytest.mark.parametrize(
        ("item_lines", "bad_lines"),
        [
            ([series_item(2, "first-change")], (3,)),
            ([series_item(1, "first-change"), series_item(1, "second-change")], (4,)),
            ([series_item(1, "first-change"), series_item(3, "second-change")], (4,)),
            ([series_item(1, "first-change"), series_item(2, "first-change")], (4,)),
            ([series_item(1, "-first-change")], (3,)),
            ([series_item(1, "first-ch\u00e4nge")], (3,)),
            (["1. `first-change`:"], (3,)),
            (["1. `first-change`:   "], (3,)),
            ([series_item(1, "first-change"), "   and more of its scope", series_item(2, "second-change")], (4,)),
            ([series_item(1, "first-change"), "", "A sentence about the series."], (5,)),
        ],
        ids=[
            "first-number-not-one",
            "repeated-number",
            "gap",
            "repeated-branch",
            "leading-hyphen",
            "non-ascii-letter",
            "scope-missing",
            "scope-only-spaces",
            "scope-on-a-second-line",
            "prose-after-a-blank-line",
        ],
    )
    def test_refuses_an_item(self, item_lines: list[str], bad_lines: tuple[int, ...]) -> None:
        series = parse_series(series_text(*item_lines).split("\n"))

        assert (series.branches, series.bad_lines) == ((), bad_lines)


class TestStates:
    def test_next_open_is_the_first_unmerged_pr_wherever_the_merged_pr_sits(self, tmp_path: Path) -> None:
        _assert_series_result(
            tmp_path,
            ["first-change", "second-change", "third-change", "merged-change"],
            _next_open_line("third-change", 3),
            view=_view_reply("merged-change"),
            heads={
                "first-change": _list_reply(_pull_request(1, "MERGED")),
                "second-change": _list_reply(_pull_request(2, "MERGED")),
                "third-change": _list_reply(_pull_request(3, "OPEN")),
                "merged-change": _list_reply(_pull_request(41, "MERGED")),
            },
            looked_up=["first-change", "second-change", "third-change"],
        )

    def test_next_closed(self, tmp_path: Path) -> None:
        _assert_series_result(
            tmp_path,
            ["merged-change", "closed-change"],
            _next_closed_line("closed-change", 7),
            view=_view_reply("merged-change"),
            heads={
                "merged-change": _list_reply(_pull_request(41, "MERGED")),
                "closed-change": _list_reply(_pull_request(7, "CLOSED")),
            },
            looked_up=["merged-change", "closed-change"],
        )

    def test_next_not_opened(self, tmp_path: Path) -> None:
        _assert_series_result(
            tmp_path,
            ["TICKET-1/merged-change", "TICKET-1/unopened-change"],
            _next_not_opened_line("TICKET-1/unopened-change"),
            view=_view_reply("TICKET-1/merged-change"),
            heads={
                "TICKET-1/merged-change": _list_reply(_pull_request(41, "MERGED")),
                "TICKET-1/unopened-change": _list_reply(),
            },
            looked_up=["TICKET-1/merged-change", "TICKET-1/unopened-change"],
        )

    def test_all_merged(self, tmp_path: Path) -> None:
        _assert_series_result(
            tmp_path,
            ["first-change", "merged-change"],
            _ALL_MERGED_LINE,
            view=_view_reply("merged-change"),
            heads={
                "first-change": _list_reply(_pull_request(1, "MERGED")),
                "merged-change": _list_reply(_pull_request(41, "MERGED")),
            },
            looked_up=["first-change", "merged-change"],
        )

    def test_unknown(self, tmp_path: Path) -> None:
        _assert_series_result(
            tmp_path,
            ["merged-change", "failing-change"],
            _unknown_line("failing-change"),
            view=_view_reply("merged-change"),
            heads={"merged-change": _list_reply(_pull_request(41, "MERGED")), "failing-change": (1, "")},
            looked_up=["merged-change", "failing-change"],
        )

    def test_unchecked_when_the_merged_branch_is_not_listed(self, tmp_path: Path) -> None:
        _assert_series_result(
            tmp_path,
            ["first-change"],
            _UNCHECKED_LINE,
            view=_view_reply("unrelated-change"),
            heads={},
            looked_up=[],
        )


def test_gh_gets_this_processs_environment_without_only_the_color_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path = _write_plan(tmp_path, _plan_bytes(series_list("merged-change")))
    child_environments: list[dict[str, str]] = []

    def recording_run(argv: list[str], *, env: dict[str, str], **options) -> subprocess.CompletedProcess:
        child_environments.append(env)
        return subprocess.CompletedProcess(argv, 0, stdout=_view_reply("unlisted-change")[1].encode(), stderr=b"")

    monkeypatch.setattr(os, "environ", {"PATH": "/usr/bin", "GH_TOKEN": "kept", **_COLOR_FORCING_ENVIRONMENT})
    monkeypatch.setattr(plan_series.subprocess, "run", recording_run)

    plan_series.main([_PR_URL, plan_path])

    assert child_environments == [{"PATH": "/usr/bin", "GH_TOKEN": "kept"}]


@pytest.mark.parametrize("deciding_first", [True, False], ids=["deciding-first", "deciding-last"])
@pytest.mark.parametrize(
    ("deciding", "other", "line", "looked_past_target"),
    [
        ((7, "OPEN"), (3, "MERGED"), _next_open_line("target-change", 7), False),
        ((7, "MERGED"), (3, "OPEN"), _next_not_opened_line("following-change"), True),
        ((3, "MERGED"), (7, "CLOSED"), _next_not_opened_line("following-change"), True),
        ((3, "OPEN"), (7, "CLOSED"), _next_open_line("target-change", 3), False),
    ],
    ids=["older-merged-newer-open", "older-open-newer-merged", "older-merged-newer-closed", "older-open-newer-closed"],
)
def test_which_pr_from_a_branch_counts(
    tmp_path: Path,
    deciding_first: bool,
    deciding: tuple[int, str],
    other: tuple[int, str],
    line: str,
    looked_past_target: bool,
) -> None:
    pull_requests = [_pull_request(*deciding), _pull_request(*other)]
    if not deciding_first:
        pull_requests.reverse()

    _assert_series_result(
        tmp_path,
        ["merged-change", "target-change", "following-change"],
        line,
        view=_view_reply("merged-change"),
        heads={
            "merged-change": _list_reply(_pull_request(41, "MERGED")),
            "target-change": _list_reply(*pull_requests),
            "following-change": _list_reply(),
        },
        looked_up=["merged-change", "target-change", *(["following-change"] if looked_past_target else [])],
    )


@pytest.mark.parametrize(
    "foreign_owner",
    [{"login": "another-account"}, None, {"login": ""}],
    ids=["another-account", "null-owner", "empty-login"],
)
@pytest.mark.parametrize(
    ("own_pull_requests", "line"),
    [
        ([_pull_request(3, "OPEN")], _next_open_line("target-change", 3)),
        ([], _next_not_opened_line("target-change")),
    ],
    ids=["beside-the-own-pr", "alone"],
)
def test_a_pr_without_the_merged_prs_account_never_decides(
    tmp_path: Path, own_pull_requests: list[dict], line: str, foreign_owner: dict | None
) -> None:
    foreign = {"number": 99, "state": "MERGED", "headRepositoryOwner": foreign_owner}

    _assert_series_result(
        tmp_path,
        ["merged-change", "target-change"],
        line,
        view=_view_reply("merged-change"),
        heads={
            "merged-change": _list_reply(_pull_request(41, "MERGED")),
            "target-change": _list_reply(*own_pull_requests, foreign),
        },
        looked_up=["merged-change", "target-change"],
    )


def test_a_series_that_ships_from_a_fork_is_followed(tmp_path: Path) -> None:
    fork = {"login": "fork-account"}

    _assert_series_result(
        tmp_path,
        ["merged-change", "open-change"],
        _next_open_line("open-change", 7),
        view=_view_reply("merged-change", login="fork-account"),
        heads={
            "merged-change": _list_reply(_pull_request(41, "MERGED", fork)),
            "open-change": _list_reply(_pull_request(7, "OPEN", fork)),
        },
        looked_up=["merged-change", "open-change"],
    )


@pytest.mark.parametrize(
    "failing_reply",
    [
        (1, _list_reply(_pull_request(7, "MERGED"))[1]),
        (0, "not JSON"),
        (0, "{}"),
        _list_reply(_pull_request("7", "OPEN")),
        _list_reply(_pull_request(7, "DRAFT")),
        _list_reply(*(_pull_request(number, "OPEN", {"login": "another-account"}) for number in range(100))),
    ],
    ids=["failed-call", "not-json", "wrong-shape", "number-as-string", "unknown-state", "full-page"],
)
def test_a_listed_lookup_that_fails_is_unknown_and_ends_the_lookups(
    tmp_path: Path, failing_reply: tuple[int, str]
) -> None:
    _assert_series_result(
        tmp_path,
        ["merged-change", "failing-change", "later-change"],
        _unknown_line("failing-change"),
        view=_view_reply("merged-change"),
        heads={
            "merged-change": _list_reply(_pull_request(41, "MERGED")),
            "failing-change": failing_reply,
            "later-change": _list_reply(),
        },
        looked_up=["merged-change", "failing-change"],
    )


@pytest.mark.parametrize(
    "plan_content",
    [
        None,
        b"\xff" + _plan_bytes(series_list("merged-change")),
        _plan_bytes(""),
        _plan_bytes(OLD_FORMAT_SERIES),
    ],
    ids=["missing-file", "not-utf8", "no-series-line", "old-free-prose-list"],
)
def test_a_plan_without_a_readable_list_is_unchecked_with_no_lookup(tmp_path: Path, plan_content: bytes | None) -> None:
    plan_path = str(tmp_path / "missing.md") if plan_content is None else _write_plan(tmp_path, plan_content)

    run = _run_script(tmp_path, [_PR_URL, plan_path], view=_view_reply("merged-change"))

    _assert_result(run, _UNCHECKED_LINE, [])


@pytest.mark.parametrize(
    ("branch", "view"),
    [
        ("x", _view_reply("TICKET-1/x")),
        ("merged-change", (1, _view_reply("merged-change")[1])),
        ("merged-change", (0, "not JSON")),
        ("merged-change", _view_reply("merged-change", login="")),
    ],
    ids=["prefix-missing-from-the-list", "failed-call", "not-json", "empty-login"],
)
def test_a_merged_pr_that_is_not_matched_to_the_list_is_unchecked(
    tmp_path: Path, branch: str, view: tuple[int, str]
) -> None:
    _assert_series_result(tmp_path, [branch], _UNCHECKED_LINE, view=view, heads={}, looked_up=[])


def test_no_gh_on_path_is_unchecked(tmp_path: Path) -> None:
    plan_path = _write_plan(tmp_path, _plan_bytes(series_list("merged-change")))

    run = _run_script(tmp_path, [_PR_URL, plan_path], gh_on_path=False)

    _assert_result(run, _UNCHECKED_LINE, [])


@pytest.mark.parametrize(
    "build_arguments",
    [
        lambda plan: [_PR_URL],
        lambda plan: [_PR_URL, plan, "extra"],
        lambda plan: ["https://github.com/example-owner/example-repo/issues/41", plan],
        lambda plan: ["https://github.example.com/example-owner/example-repo/pull/41", plan],
        lambda plan: ["https://github.com/example-owner/example-repo/pull/\u0664\u0661", plan],
        lambda plan: [_PR_URL + "/files", plan],
        lambda plan: [_PR_URL + "\n", plan],
        lambda plan: ["https://github.com/example-owner/../pull/41", plan],
    ],
    ids=[
        "missing-argument",
        "extra-argument",
        "not-a-pr-url",
        "another-host",
        "non-ascii-digits",
        "text-after-the-url",
        "trailing-newline",
        "repository-named-dot-dot",
    ],
)
def test_wrong_arguments_exit_2_with_one_usage_line_and_no_lookup(tmp_path: Path, build_arguments) -> None:
    plan_path = _write_plan(tmp_path, _plan_bytes(series_list("merged-change")))

    run = _run_script(tmp_path, build_arguments(plan_path), view=_view_reply("merged-change"))

    assert run.status == 2
    assert run.stdout == ""
    assert run.stderr == f"{_USAGE_LINE}\n"
    assert run.gh_calls == []


@pytest.mark.parametrize(
    ("replies_before_the_timeout", "line"),
    [
        ([], _UNCHECKED_LINE),
        ([_view_reply("merged-change")[1]], _unknown_line("first-change")),
    ],
    ids=["merged-pr-lookup", "listed-pr-lookup"],
)
def test_a_lookup_that_runs_into_the_cap_is_a_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    replies_before_the_timeout: list[str],
    line: str,
) -> None:
    plan_path = _write_plan(tmp_path, _plan_bytes(series_list("first-change", "merged-change")))
    pending_replies = list(replies_before_the_timeout)
    caps: list[float] = []

    def timing_out_run(argv: list[str], *, timeout: float, **options) -> subprocess.CompletedProcess:
        caps.append(timeout)
        if pending_replies:
            return subprocess.CompletedProcess(argv, 0, stdout=pending_replies.pop(0).encode(), stderr=b"")
        raise subprocess.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(plan_series.subprocess, "run", timing_out_run)

    status = plan_series.main([_PR_URL, plan_path])

    assert status == 0
    assert capsys.readouterr().out == f"{line}\n"
    assert caps == [10] * (len(replies_before_the_timeout) + 1)


def test_the_plan_it_template_filled_in_parses_to_its_branch() -> None:
    skill_text = (SKILLS_DIR / "plan-it" / "SKILL.md").read_text()
    templates = re.findall(r"^```text\n(.*?)^```$", skill_text, flags=re.MULTILINE | re.DOTALL)
    assert len(templates) == 1, "plan-it/SKILL.md no longer holds exactly one `text` block"

    filled = templates[0].replace("<branch>", "filled-branch").replace("<scope>", "one change")

    assert parse_series(filled.split("\n")).branches == ("filled-branch",)


def test_post_merge_gives_the_command() -> None:
    skill_text = (SKILLS_DIR / "post-merge" / "SKILL.md").read_text()

    assert "python3 ~/.claude/scripts/plan_series.py <pr-url> '<plan path>'" in skill_text


@pytest.mark.parametrize("word", ["PLAN_SERIES_RESULT", "next-", "next-open", "unchecked"])
def test_post_merge_branch_words_open_a_printed_line_or_state(word: str) -> None:
    skill_text = (SKILLS_DIR / "post-merge" / "SKILL.md").read_text()
    lines = [
        _next_open_line("x", 1),
        _next_closed_line("x", 1),
        _next_not_opened_line("x"),
        _ALL_MERGED_LINE,
        _unknown_line("x"),
        _UNCHECKED_LINE,
    ]
    states = [line.split()[1] for line in lines]

    assert f"`{word}`" in skill_text
    assert any(printed.startswith(word) for printed in [*lines, *states])
