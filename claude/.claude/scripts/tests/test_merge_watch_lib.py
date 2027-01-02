"""Direct tests for _merge-watch-lib.sh.

The builders here give replies the shape GitHub sends for the feedback request.
"""
from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from helpers import ATTRIBUTION_PREFIX, write_prewarmed_stub

from ._gh_lookup_helpers import _COLOR_FORCING_ENVIRONMENT
from .conftest import _base_test_env

_SCRIPTS_DIR = Path(__file__).parent.parent
_SHARED_LIB = _SCRIPTS_DIR.parent / "hooks" / "_lib.sh"
_LIB = _SCRIPTS_DIR / "_merge-watch-lib.sh"

_EARLY = "2027-01-01T10:00:00Z"
_MIDDLE = "2027-01-01T11:00:00Z"
_LATE = "2027-01-01T12:00:00Z"

_OWN_REPLY = f"{ATTRIBUTION_PREFIX} example reply"


def _review(
    submitted_at: str | None, *, viewer_did_author: bool, body: str = "", inline_body: str | None = None
) -> dict:
    inline_comments = [] if inline_body is None else [{"body": inline_body}]
    return {
        "viewerDidAuthor": viewer_did_author,
        "body": body,
        "submittedAt": submitted_at,
        "comments": {"nodes": inline_comments},
    }


def _comment(created_at: str, *, viewer_did_author: bool = False, body: str = "example comment") -> dict:
    return {"viewerDidAuthor": viewer_did_author, "body": body, "createdAt": created_at}


def _feedback_reply(
    *, viewer_did_author: bool = True, reviews: Sequence[dict] = (), comments: Sequence[dict] = ()
) -> str:
    """The reply to the feedback request, on one line because test_merge_watch.py's `gh` shim reads a reply per line."""
    pull_request = {
        "viewerDidAuthor": viewer_did_author,
        "reviews": {"nodes": list(reviews)},
        "comments": {"nodes": list(comments)},
    }
    return json.dumps({"data": {"repository": {"pullRequest": pull_request}}})


def _run_with_lib(command: str, *arguments: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    script = f'set -euo pipefail\n. "{_SHARED_LIB}"\n. "{_LIB}"\n{command}\n'
    return subprocess.run(["bash", "-c", script, "bash", *arguments], env=env, capture_output=True, text=True, check=False)


def _read_reply(reply: str, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return _run_with_lib('merge_watch_newest_feedback "$1"', reply, env=_base_test_env() if env is None else env)


def _assert_answer(result: subprocess.CompletedProcess[str], answer: str) -> None:
    assert (result.returncode, result.stdout, result.stderr) == (0, f"{answer}\n", "")


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=False, body="example review")]),
            id="review-body",
        ),
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=False, inline_body="example inline")]),
            id="inline-only-review",
        ),
        pytest.param(_feedback_reply(comments=[_comment(_EARLY)]), id="issue-comment"),
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=True, inline_body="example inline")]),
            id="session-account-inline-only-review-without-prefix",
        ),
        pytest.param(
            _feedback_reply(comments=[_comment(_EARLY, viewer_did_author=True)]),
            id="session-account-issue-comment-without-prefix",
        ),
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=True, body=_OWN_REPLY)]),
            id="session-account-review-body-with-prefix",
        ),
        pytest.param(
            _feedback_reply(comments=[_comment(_EARLY, viewer_did_author=True, body=f"> {_OWN_REPLY}")]),
            id="session-account-issue-comment-quoting-the-prefix",
        ),
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=True, inline_body=f"> {_OWN_REPLY}")]),
            id="session-account-inline-comment-quoting-the-prefix",
        ),
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=False, inline_body=_OWN_REPLY)]),
            id="other-account-inline-only-review-with-prefix",
        ),
        pytest.param(
            _feedback_reply(comments=[_comment(_EARLY, body=_OWN_REPLY)]),
            id="other-account-issue-comment-with-prefix",
        ),
    ],
)
def test_feedback_that_counts_gives_its_time(reply: str) -> None:
    _assert_answer(_read_reply(reply), _EARLY)


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(_feedback_reply(), id="no-reviews-or-comments"),
        pytest.param(
            _feedback_reply(reviews=[_review(_EARLY, viewer_did_author=True, inline_body=_OWN_REPLY)]),
            id="session-inline-reply",
        ),
        pytest.param(
            _feedback_reply(comments=[_comment(_EARLY, viewer_did_author=True, body=_OWN_REPLY)]),
            id="session-issue-reply",
        ),
        pytest.param(_feedback_reply(reviews=[_review(_EARLY, viewer_did_author=False)]), id="approval-with-no-text"),
        pytest.param(
            _feedback_reply(reviews=[_review(None, viewer_did_author=True, body="example draft")]), id="unsent-review"
        ),
        pytest.param(
            _feedback_reply(
                viewer_did_author=False,
                reviews=[_review(_EARLY, viewer_did_author=False, body="example review")],
                comments=[_comment(_MIDDLE)],
            ),
            id="pr-the-account-did-not-open",
        ),
    ],
)
def test_reply_with_nothing_that_counts_gives_none(reply: str) -> None:
    _assert_answer(_read_reply(reply), "none")


@pytest.mark.parametrize(
    ("reply", "newest"),
    [
        pytest.param(
            _feedback_reply(
                comments=[
                    _comment(_MIDDLE),
                    _comment(_EARLY),
                    _comment(_LATE, viewer_did_author=True, body=_OWN_REPLY),
                ]
            ),
            _MIDDLE,
            id="not-last-in-its-list-and-older-than-a-session-reply",
        ),
        pytest.param(
            _feedback_reply(
                reviews=[_review(_LATE, viewer_did_author=False, body="example review")],
                comments=[_comment(_MIDDLE)],
            ),
            _LATE,
            id="newer-is-the-review",
        ),
        pytest.param(
            _feedback_reply(
                reviews=[_review(_MIDDLE, viewer_did_author=False, body="example review")],
                comments=[_comment(_LATE)],
            ),
            _LATE,
            id="newer-is-the-issue-comment",
        ),
        pytest.param(
            _feedback_reply(
                reviews=[
                    _review(_EARLY, viewer_did_author=True, inline_body=_OWN_REPLY),
                    _review(_MIDDLE, viewer_did_author=False, body="example review"),
                    _review(_LATE, viewer_did_author=True, inline_body=_OWN_REPLY),
                ]
            ),
            _MIDDLE,
            id="among-session-reply-reviews",
        ),
    ],
)
def test_newest_feedback_that_counts_decides(reply: str, newest: str) -> None:
    _assert_answer(_read_reply(reply), newest)


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param("example reply that is not JSON", id="not-json"),
        pytest.param("", id="empty"),
        pytest.param(json.dumps({"data": {"repository": {"pullRequest": None}}}), id="without-the-pr"),
        pytest.param(_feedback_reply(comments=[_comment("2027-01-01T10:00:00+00:00")]), id="time-in-another-form"),
        pytest.param(_feedback_reply(comments=[_comment(f"example {_EARLY}")]), id="text-before-the-time"),
        pytest.param(_feedback_reply(comments=[_comment(f"{_EARLY} example")]), id="text-after-the-time"),
        pytest.param(_feedback_reply(comments=[_comment(f"{_EARLY}\nexample")]), id="line-after-the-time"),
    ],
)
def test_reply_that_cannot_be_read_fails_and_prints_nothing(reply: str) -> None:
    result = _read_reply(reply)

    assert (result.returncode, result.stdout, result.stderr) == (1, "", "")


def test_time_with_a_non_ascii_digit_fails_in_a_utf8_locale() -> None:
    env = {**_base_test_env(), "LC_ALL": "en_US.UTF-8"}

    ascii_result = _read_reply(_feedback_reply(comments=[_comment(_EARLY)]), env=env)
    non_ascii_result = _read_reply(_feedback_reply(comments=[_comment("2027-01-01T10:00:0٤Z")]), env=env)

    # stderr is not compared, because bash warns there on a runner without this locale.
    assert (ascii_result.returncode, ascii_result.stdout) == (0, f"{_EARLY}\n")
    assert (non_ascii_result.returncode, non_ascii_result.stdout) == (1, "")


def test_feedback_request_runs_gh_without_the_color_forcing_variables(tmp_path: Path) -> None:
    states = " ".join(f"${{{name}-unset}}" for name in _COLOR_FORCING_ENVIRONMENT)
    write_prewarmed_stub(tmp_path / "gh", f'#!/usr/bin/env bash\necho "{states}"\n')
    env = _base_test_env()
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    env.update(dict.fromkeys(_COLOR_FORCING_ENVIRONMENT, "1"))

    result = _run_with_lib("merge_watch_request_feedback 10 example-owner/example-repo 41", env=env)

    _assert_answer(result, "unset unset")
