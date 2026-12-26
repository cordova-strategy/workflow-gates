"""Test helpers for the gh calls pr-cost, workstream-cost and pr-link make: a double for the GraphQL PR lookup, and
the failure shapes, printed lines, limits and distinctive values their tests share."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time

import pytest

# Values no message may print: an assertion over output can only tell a leak from a coincidence if they are unusual.
_DISTINCTIVE_HOST = "zzhost.example.com"
_DISTINCTIVE_REPO = "zzowner/zzrepo"
_DISTINCTIVE_BRANCH = "zzbranch-name"
_DISTINCTIVE_GH_ERROR = "zzgh-said-this"
_HOST_AND_REPO = {"host": _DISTINCTIVE_HOST, "repo": _DISTINCTIVE_REPO}

_AUTH_FAILURE_STDERR = "not logged into any GitHub hosts\n"
# Verified against gh 2.97.0's own stderr for an ambient GH_HOST that doesn't match any configured git remote.
_HOST_MISMATCH_FAILURE_STDERR = (
    "none of the git remotes configured for this repository correspond to the"
    " GH_HOST environment variable. Try adding a matching remote or unsetting"
    " the variable\n"
)
_RATE_LIMIT_FAILURE_STDERR = "API rate limit exceeded (HTTP 403)\n"

_NETWORK_KIND_TEXT = "network or unrecognized"
_NETWORK_KIND = f"({_NETWORK_KIND_TEXT})"
_AUTH_KIND_TEXT = "auth"
_AUTH_KIND = f"({_AUTH_KIND_TEXT})"
_RATE_LIMIT_KIND_TEXT = "rate_limit"
_RATE_LIMIT_KIND = f"({_RATE_LIMIT_KIND_TEXT})"
_HOST_MISMATCH_KIND_TEXT = "host_mismatch"
_HOST_MISMATCH_KIND = f"({_HOST_MISMATCH_KIND_TEXT})"
_FAILED_AND_STOPPED = "failed -- the run stopped"
_GH_LOGIN_ADVICE = "gh auth login"

_LOOKUP_NAMES_PER_REQUEST = 20
_ONE_TRY_TIMEOUT_S = 30

_COLOR_FORCING_ENVIRONMENT = {"GH_FORCE_TTY": "100", "CLICOLOR_FORCE": "1"}

# Stands in for the process environment, so a failed whole-environment comparison cannot print a real variable.
# The paths under HOME do not exist, so a config lookup cannot reach a real account.
_SYNTHETIC_ENVIRONMENT = {
    "PATH": "/usr/bin",
    "GH_TOKEN": "kept",
    "HOME": "/nonexistent-home",
    "CLAUDE_CONFIG_DIR": "/nonexistent-home/.claude",
    "TRANSCRIPT_CONFIG_DIRS_FILE": "/nonexistent-home/transcript-config-dirs",
}

# (gh's stderr, or None for a hung call; the kind the run's line must carry)
_TRANSIENT_GH_FAILURES = [
    pytest.param(None, _NETWORK_KIND, id="timeout"),
    pytest.param(f"{_DISTINCTIVE_GH_ERROR}: connection reset by peer\n", _NETWORK_KIND, id="network"),
    pytest.param(f"{_DISTINCTIVE_GH_ERROR}: {_RATE_LIMIT_FAILURE_STDERR}", _RATE_LIMIT_KIND, id="rate-limit"),
]
_SIGN_IN_AND_HOST_GH_FAILURES = [
    pytest.param(f"{_DISTINCTIVE_GH_ERROR}: {_AUTH_FAILURE_STDERR}", _AUTH_KIND, id="sign-in"),
    pytest.param(f"{_DISTINCTIVE_GH_ERROR}: {_HOST_MISMATCH_FAILURE_STDERR}", _HOST_MISMATCH_KIND, id="gh-host-mismatch"),
]

_GRAPHQL_ARGV_PREFIX = ["gh", "api", "graphql"]
_AUTH_STATUS_ARGV_PREFIX = ["gh", "auth", "status"]
_QUERY_RE = re.compile(
    r"query\((?P<declarations>[^)]*)\) \{ repository\(owner: \$owner, name: \$name\) \{ (?P<selections>.*) \} \}"
)
_DECLARATION_RE = re.compile(r"\$(\w+): (String!|String|Int!)")
_BY_BRANCH_RE = re.compile(
    r"(?P<alias>\w+): pullRequests\(headRefName: \$(?P<branch>\w+), states: \[(?P<states>[A-Z, ]+)\],"
    r" first: (?P<first>\d+)(?:, after: \$(?P<cursor>\w+))?\) \{ nodes \{ (?P<fields>[A-Za-z ]+) \}"
    r" pageInfo \{ hasNextPage endCursor \} \}"
)
_BY_NUMBER_RE = re.compile(r"pullRequest\(number: \$(?P<number>\w+)\) \{ (?P<fields>[A-Za-z ]+) \}")
_PR_FIELDS = frozenset(
    {"number", "headRefName", "additions", "deletions", "changedFiles", "mergedAt", "isCrossRepository"}
)
_PR_STATES = frozenset({"OPEN", "CLOSED", "MERGED"})
_MAX_PAGE_SIZE = 100  # GitHub's documented ceiling for `first`


def _pr_not_found_message(number: int) -> str:
    """GitHub's error text for a pull request number it does not know."""
    return f"Could not resolve to a PullRequest with the number of {number}."


def _lookup_stopped_line(command_name: str) -> str:
    return f"{command_name}: gh api graphql {_FAILED_AND_STOPPED}"


def _lookup_failure_line_start(command_name: str, kind: str, *, pr_number: int | None = None) -> str:
    target = "" if pr_number is None else f" for PR #{pr_number}"
    return f"{command_name}: pr lookup{target} failed {kind}"


def _auth_preflight_failed_line(command_name: str, before: str) -> str:
    return (
        f"{command_name}: gh auth status failed -- check the network connection or run `{_GH_LOGIN_ADVICE}`"
        f" before {before}"
    )


def _auth_preflight_unanswered_line(command_name: str) -> str:
    return f"{command_name}: gh auth status timed out or could not start -- the run stopped"


def _raise_on_gh_auth_status(monkeypatch, error: Exception) -> None:
    """Call after the gh double is installed, because this wraps it."""
    installed_run = subprocess.run

    def run_or_raise(cmd, *args, **kwargs):
        if cmd[:3] == _AUTH_STATUS_ARGV_PREFIX:
            raise error
        return installed_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run_or_raise)


@pytest.fixture
def recorded_sleeps(monkeypatch) -> list[float]:
    """Replaces time.sleep so no test waits out a backoff, and returns the list of requested durations."""
    sleep_calls: list[float] = []
    monkeypatch.setattr(time, "sleep", sleep_calls.append)
    return sleep_calls


def _force_gh_color_in_synthetic_environment(monkeypatch) -> dict[str, str]:
    """Returns what a gh child should get."""
    monkeypatch.setattr(os, "environ", {**_SYNTHETIC_ENVIRONMENT, **_COLOR_FORCING_ENVIRONMENT})
    return dict(_SYNTHETIC_ENVIRONMENT)


def _assert_nothing_distinctive_printed(printed: str) -> None:
    for value in (_DISTINCTIVE_HOST, *_DISTINCTIVE_REPO.split("/"), _DISTINCTIVE_BRANCH, _DISTINCTIVE_GH_ERROR):
        assert value not in printed, value


def _failed_gh_call(cmd: list[str], stderr: str | None, kwargs: dict) -> subprocess.CompletedProcess:
    if stderr is None:
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
    return subprocess.CompletedProcess(cmd, 1, "", stderr)


def _lookup_calls(call_log: list[list[str]]) -> list[list[str]]:
    return [cmd for cmd in call_log if cmd[:3] == _GRAPHQL_ARGV_PREFIX]


def _lookup_arguments(cmd: list[str]) -> tuple[str | None, dict[str, str], dict[str, int]]:
    if cmd[:3] != _GRAPHQL_ARGV_PREFIX or len(cmd[3:]) % 2:
        raise AssertionError(f"unreadable gh api graphql argv: {cmd}")
    host = None
    strings: dict[str, str] = {}
    typed: dict[str, int] = {}
    for flag, value in zip(cmd[3::2], cmd[4::2], strict=True):
        if flag == "--hostname":
            host = value
            continue
        name, separator, text = value.partition("=")
        if flag not in ("-f", "-F") or not separator or name in strings or name in typed:
            raise AssertionError(f"unreadable gh api graphql argument {flag!r} {value!r}")
        if flag == "-f":
            strings[name] = text
        else:
            typed[name] = int(text)
    return host, strings, typed


def _lookup_targets(call_log: list[list[str]]) -> list[tuple[str | None, str, str]]:
    arguments = [_lookup_arguments(cmd) for cmd in _lookup_calls(call_log)]
    return [(host, strings["owner"], strings["name"]) for host, strings, _typed in arguments]


def _branches_asked(call_log: list[list[str]]) -> list[str]:
    return [
        value
        for cmd in _lookup_calls(call_log)
        for name, value in _lookup_arguments(cmd)[1].items()
        if re.fullmatch(r"b\d+", name)
    ]


def _requested_fields(text: str) -> list[str]:
    fields = text.split()
    if not set(fields) <= _PR_FIELDS:
        raise AssertionError(f"unknown pull request field in {text!r}")
    return fields


def _node(pr: dict, fields: list[str], withheld_fields: frozenset[str]) -> dict:
    node = {}
    for field in fields:
        if field in withheld_fields:
            continue
        if field == "mergedAt" and pr.get("state", "MERGED") != "MERGED":
            node[field] = None
        elif field == "isCrossRepository":
            node[field] = pr.get(field, False)
        elif field in pr:
            node[field] = pr[field]
    return node


def _answer_gh_lookup(
    cmd: list[str], prs: list[dict], *, withheld_fields: frozenset[str] = frozenset(),
) -> subprocess.CompletedProcess:
    """Answer one `gh api graphql` PR lookup from `prs` as GitHub would. A PR with no "state" key is MERGED, and
    `withheld_fields` drops those fields from every PR returned. Raises AssertionError on a query, field or argument
    it cannot read, on a `first` above GitHub's ceiling, on a declared variable the query never uses, and on an
    integer variable passed with -f, which GitHub refuses as a string."""
    _host, strings, typed = _lookup_arguments(cmd)
    variables = {name: value for name, value in strings.items() if name != "query"}
    query = _QUERY_RE.fullmatch(strings.get("query", ""))
    if query is None:
        raise AssertionError(f"unreadable query: {strings.get('query')!r}")
    declarations = dict(_DECLARATION_RE.findall(query["declarations"]))
    if ", ".join(f"${name}: {kind}" for name, kind in declarations.items()) != query["declarations"]:
        raise AssertionError(f"unreadable variable declarations: {query['declarations']!r}")
    if sorted(declarations) != sorted([*variables, *typed]):
        raise AssertionError(f"declared variables {sorted(declarations)} differ from those passed in {cmd}")
    for name, kind in declarations.items():
        if (kind == "Int!") != (name in typed):
            raise AssertionError(f"variable {name!r}, declared {kind}, was passed with the wrong flag")
    if not variables.get("owner") or not variables.get("name"):
        raise AssertionError(f"the lookup names no repository: {cmd}")

    used_variables = {"owner", "name", *re.findall(r"\$(\w+)", query["selections"])}
    if set(declarations) - used_variables:
        raise AssertionError(f"GitHub refuses a declared variable no selection uses: {query[0]!r}")

    by_number = _BY_NUMBER_RE.fullmatch(query["selections"])
    if by_number is not None:
        return _answer_by_number(cmd, prs, typed[by_number["number"]], _requested_fields(by_number["fields"]),
                                 withheld_fields)
    selections = list(_BY_BRANCH_RE.finditer(query["selections"]))
    if not selections or " ".join(selection[0] for selection in selections) != query["selections"]:
        raise AssertionError(f"unreadable selection: {query['selections']!r}")
    repository = {}
    for selection in selections:
        first = int(selection["first"])
        states = selection["states"].split(", ")
        if not 1 <= first <= _MAX_PAGE_SIZE or not set(states) <= _PR_STATES:
            raise AssertionError(f"GitHub would refuse this page size or state list: {selection[0]!r}")
        fields = _requested_fields(selection["fields"])
        branch = variables[selection["branch"]]
        matching = [pr for pr in prs if pr.get("headRefName") == branch and pr.get("state", "MERGED") in states]
        start = 0
        if selection["cursor"]:
            cursor_branch, _, offset = variables[selection["cursor"]].rpartition("@")
            if cursor_branch != branch:
                raise AssertionError(f"a cursor of one branch's pull requests was sent for another: {selection[0]!r}")
            start = int(offset)
        page = matching[start:start + first]
        repository[selection["alias"]] = {
            "nodes": [_node(pr, fields, withheld_fields) for pr in page],
            "pageInfo": {
                "hasNextPage": start + first < len(matching),
                "endCursor": f"{branch}@{start + len(page)}" if page else None,
            },
        }
    return subprocess.CompletedProcess(cmd, 0, json.dumps({"data": {"repository": repository}}), "")


def _answer_by_number(
    cmd: list[str], prs: list[dict], number: int, fields: list[str], withheld_fields: frozenset[str],
) -> subprocess.CompletedProcess:
    pr = next((pr for pr in prs if pr.get("number") == number), None)
    if pr is not None:
        reply = {"data": {"repository": {"pullRequest": _node(pr, fields, withheld_fields)}}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(reply), "")
    message = _pr_not_found_message(number)
    reply = {
        "data": {"repository": {"pullRequest": None}},
        "errors": [{"type": "NOT_FOUND", "path": ["repository", "pullRequest"], "message": message}],
    }
    return subprocess.CompletedProcess(cmd, 1, json.dumps(reply), f"gh: {message}\n")
