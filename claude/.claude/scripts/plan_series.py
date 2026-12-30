#!/usr/bin/env python3
"""Reads a plan's `Series:` list and says from GitHub which PR of the series is next.

Usage: plan_series.py <pr-url> <plan path>

<pr-url> is the merged PR, as https://github.com/<owner>/<repo>/pull/<number>. /post-merge runs this
script, and plan-shape.py imports `parse_series`. This file defines the list's format and the states.

The format:

    Series:

    1. `<branch>`: <scope>
    2. `<branch>`: <scope>

- At most one line above the first line reading exactly `## Approach` starts with `Series:`, and it
  reads exactly that.
- The list runs to the next line that starts with `## `, or to the end of the file.
- Lines are split at line feeds only, and code fences are not modeled.
- Every non-blank line in the list is an item, and there is at least one.
- Items are numbered from 1 without a gap.
- A scope is not empty and stays on its item's line.
- A branch starts with an ASCII letter or digit and holds only ASCII letters, digits, `.`, `_`, `/`
  and `-`. No branch appears twice, because one PR's status would then stand for two.

Lookup: the merged PR's branch must be on the list. The listed branches are then looked up in order,
in the merged PR's repository, up to the first one that has not merged. A PR counts only when its
branch belongs to the merged PR's account, because anyone can open one from a fork under a branch
name that a public plan gives away. An open or merged PR counts before a closed one, and of those
left the highest number decides. A PR merged into any base branch, a stacked parent's included, has
merged.

States:
- next-open: the first PR that has not merged is open.
- next-closed: it closed without merging.
- next-not-opened: no PR that counts comes from its branch.
- all-merged: every PR on the list has merged.
- unknown: the lookup for a listed PR failed.
- unchecked: the plan cannot be read or has no list in the format, or the merged PR's branch or its
  owner cannot be read, or the branch is not on the list.

Output: `PLAN_SERIES_RESULT: <state>[ <branch>][ <pr-url>] -- <instruction>` on stdout, exit status 0.
Wrong arguments print a usage line on stderr and exit 2. Of what gh wrote, only a PR number reaches
stdout, and nothing reaches stderr.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

_SERIES_OPENING = "Series:"
APPROACH_HEADING = "## Approach"
_HEADING_PREFIX = "## "
_BLANK_CHARACTERS = " \t"
_ITEM_PATTERN = re.compile(r"(?P<number>[0-9]+)\. `(?P<branch>[A-Za-z0-9][A-Za-z0-9._/-]*)`: (?P<scope>.*)")

# Mirrors _lib.sh's _lib_parse_pr_identity: a name needs a letter or digit, which keeps `..` out.
_NAME_PATTERN = r"[A-Za-z0-9._-]*[A-Za-z0-9][A-Za-z0-9._-]*"
# The host is a literal because gh picks the token it sends by the host it calls.
_PR_URL_PATTERN = re.compile(rf"https://github\.com/(?P<owner>{_NAME_PATTERN})/(?P<repo>{_NAME_PATTERN})/pull/[0-9]+")

# GitHub terminates a GraphQL request that takes over 10 seconds, and merge-watch.sh caps a lookup at
# the same value. _review-pr-lib.sh cites the source at REVIEW_PR_STACK_LOOKUP_TIMEOUT_SECONDS.
_LOOKUP_TIMEOUT_SECONDS = 10
# A reply this long may be cut, so it may lack a PR that counts.
_PR_LIST_LIMIT = 100
_PR_STATES = ("OPEN", "CLOSED", "MERGED")
# transcript_analysis/gh_cli.py states why a gh child must not get these two.
_GH_COLOR_FORCING_ENV_VARS = ("GH_FORCE_TTY", "CLICOLOR_FORCE")

_LATER_PRS_SENTENCE = " Nobody has checked any PR listed after it, except the merged PR."
_INSTRUCTIONS = {
    "next-open": (
        "This is the next PR, and it is open. Recommend finishing or reviewing it, on its own branch."
        + _LATER_PRS_SENTENCE
    ),
    "next-closed": (
        "This is the next PR, and it closed without merging. Recommend that the engineer decide whether to reopen,"
        " replace or drop it." + _LATER_PRS_SENTENCE
    ),
    "next-not-opened": (
        "This is the next PR, and the merged PR's repository has none from this branch, not counting other accounts'"
        " branches. Recommend building it on a branch with exactly this name." + _LATER_PRS_SENTENCE
    ),
    "all-merged": "Every PR on the list has merged. Recommend none of them, and never say that the series is done.",
    "unknown": (
        "Every PR listed before this one has merged, and this one's status could not be read. Say so, and recommend"
        " no PR from the list." + _LATER_PRS_SENTENCE
    ),
    "unchecked": (
        "No PR on a list in the plan was looked up. Either no list in the fixed format could be read from the plan,"
        " or the merged PR's branch or its owner could not be read, or that branch is not on the list. Say so, and"
        " say that nobody has checked the status of the PRs that the plan lists."
    ),
}

_USAGE_SENTENCE = (
    "usage: plan_series.py <pr-url> <plan path>, where <pr-url> is https://github.com/<owner>/<repo>/pull/<number>"
)
_EXIT_DECIDED = 0
_EXIT_USAGE = 2


class SeriesList(NamedTuple):
    """A plan's `Series:` list.

    `series_line` is None when the plan records no list. A list that breaks the format has `bad_lines`
    and no `branches`.
    """

    series_line: int | None
    branches: tuple[str, ...]
    bad_lines: tuple[int, ...]


class _Result(NamedTuple):
    state: str
    branch: str | None = None
    pr_url: str | None = None


def parse_series(lines: list[str]) -> SeriesList:
    """Reads the list from a plan's lines, numbering them from 1."""
    approach_index = lines.index(APPROACH_HEADING) if APPROACH_HEADING in lines else len(lines)
    opening_lines = [
        number for number, line in enumerate(lines[:approach_index], start=1) if line.startswith(_SERIES_OPENING)
    ]
    if not opening_lines:
        return SeriesList(None, (), ())
    series_line = opening_lines[0]
    if len(opening_lines) > 1:
        return SeriesList(series_line, (), tuple(opening_lines))
    if lines[series_line - 1] != _SERIES_OPENING:
        return SeriesList(series_line, (), (series_line,))

    branches: list[str] = []
    bad_lines: list[int] = []
    item_count = 0
    for number, line in enumerate(lines[series_line:], start=series_line + 1):
        if line.startswith(_HEADING_PREFIX):
            break
        if not line.strip(_BLANK_CHARACTERS):
            continue
        item_count += 1
        item = _ITEM_PATTERN.fullmatch(line)
        if item is None:
            bad_lines.append(number)
            continue
        # A line that does not parse may be a wrapped scope or a mistyped item, so it hides the place of every later item.
        place_is_known = item_count == len(branches) + 1
        misnumbered = place_is_known and item["number"] != str(item_count)
        if misnumbered or not item["scope"].strip(_BLANK_CHARACTERS) or item["branch"] in branches:
            bad_lines.append(number)
        branches.append(item["branch"])
    if item_count == 0:
        bad_lines.append(series_line)
    if bad_lines:
        return SeriesList(series_line, (), tuple(bad_lines))
    return SeriesList(series_line, tuple(branches), ())


def _listed_branches(plan_path: str) -> tuple[str, ...]:
    try:
        text = Path(plan_path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ()
    return parse_series(text.split("\n")).branches


def _gh_json(*arguments: str) -> object:
    env = {name: value for name, value in os.environ.items() if name not in _GH_COLOR_FORCING_ENV_VARS}
    completed = subprocess.run(
        ["gh", *arguments],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=_LOOKUP_TIMEOUT_SECONDS,
    )
    return json.loads(completed.stdout)


def _account_login(pull_request: dict) -> str | None:
    """The account that owns the PR's branch, or None, as after a fork was deleted."""
    owner = pull_request.get("headRepositoryOwner")
    login = owner.get("login") if isinstance(owner, dict) else None
    return login if isinstance(login, str) and login else None


def _merged_head(pr_url: str) -> tuple[str, str]:
    """The merged PR's branch and the account that owns it."""
    reply = _gh_json("pr", "view", pr_url, "--json", "headRefName,headRepositoryOwner")
    branch = reply["headRefName"]
    account = _account_login(reply)
    if not isinstance(branch, str) or account is None:
        raise ValueError("the reply lacks a branch or an account")
    return branch, account


def _deciding_pull_request(repository: str, branch: str, account: str) -> tuple[str, int] | None:
    """The state and number of the PR that decides for a branch, or None when no PR from it counts."""
    # --head matches the exact branch name and returns PRs from forks too.
    reply = _gh_json(
        "pr", "list", "--repo", f"github.com/{repository}", f"--head={branch}", "--state", "all",
        "--limit", str(_PR_LIST_LIMIT), "--json", "number,state,headRepositoryOwner",
    )
    if not isinstance(reply, list) or len(reply) >= _PR_LIST_LIMIT:
        raise ValueError("the reply is not a whole list of PRs")
    counting = []
    for pull_request in reply:
        number, state = pull_request["number"], pull_request["state"]
        # `type`, because a JSON boolean is an int to isinstance.
        if type(number) is not int or state not in _PR_STATES:
            raise ValueError("the reply holds a PR without a usable number and state")
        if _account_login(pull_request) == account:
            counting.append((state != "CLOSED", number, state))
    if not counting:
        return None
    _, number, state = max(counting)
    return state, number


def _find_next(repository: str, pr_url: str, plan_path: str) -> _Result:
    branches = _listed_branches(plan_path)
    if not branches:
        return _Result("unchecked")
    # Both handlers are broad because any failure to call gh or read its reply must end in a result line.
    try:
        merged_branch, account = _merged_head(pr_url)
    except Exception:
        return _Result("unchecked")
    if merged_branch not in branches:
        return _Result("unchecked")
    for branch in branches:
        try:
            deciding = _deciding_pull_request(repository, branch, account)
        except Exception:
            return _Result("unknown", branch)
        if deciding is None:
            return _Result("next-not-opened", branch)
        state, number = deciding
        if state != "MERGED":
            next_state = "next-open" if state == "OPEN" else "next-closed"
            return _Result(next_state, branch, f"https://github.com/{repository}/pull/{number}")
    return _Result("all-merged")


def _result_line(result: _Result) -> str:
    fields = " ".join(field for field in result if field is not None)
    return f"PLAN_SERIES_RESULT: {fields} -- {_INSTRUCTIONS[result.state]}"


def main(argv: list[str]) -> int:
    url_match = _PR_URL_PATTERN.fullmatch(argv[0]) if len(argv) == 2 else None
    if url_match is None:
        print(_USAGE_SENTENCE, file=sys.stderr)
        return _EXIT_USAGE
    pr_url, plan_path = argv
    repository = f"{url_match['owner']}/{url_match['repo']}"
    print(_result_line(_find_next(repository, pr_url, plan_path)))
    return _EXIT_DECIDED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
