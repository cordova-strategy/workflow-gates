"""Tests for the --pass-kind flag of claude/.claude/scripts/review-ledger.sh."""
from __future__ import annotations

import re

import pytest

from ._review_ledger_helpers import (
    CURRENT_SCHEMA_VERSION,
    PASS_KIND_MISSING_MESSAGE,
    SID,
    _append_args,
    _clean_args,
    _code_review_skill_text,
    _decide_then_carry_as_another_session,
    _defer_args,
    _git,
    _ledger_path,
    _ledger_rows,
    _logged_id,
    _run,
    pass_kind_conflict_notice,
    pass_kind_unknown_message,
    words_listed_after_pass_one_of,
)
from .conftest import _seed_session


def _skill_pass_kind_words() -> list[str]:
    """The backticked words of Step 0.1's "Where `<kind>` is ..." sentence that name a pass kind.
    The pattern drops the skill names and the git command the sentence also backticks."""
    sentence = re.search(r"Where `<kind>` is ([^.]*)\.", _code_review_skill_text())
    tokens = re.findall(r"`([^`]+)`", sentence.group(1)) if sentence else []
    return [token for token in tokens if re.fullmatch(r"[a-z][a-z-]*", token)]


_PASS_KIND_WORDS = _skill_pass_kind_words()


class TestReviewLedgerPassKind:
    """One subprocess case per branch of the --pass-kind check. The value matrix lives in
    scripts/tests/test_review_ledger_lib_pass_kind.py."""

    def test_an_append_without_pass_kind_exits_2_prints_the_missing_reason_and_writes_no_row(
        self, isolated_home, git_repo
    ):
        _seed_session(isolated_home, SID)

        result = _run(_append_args(pass_kind=None), cwd=git_repo, home=isolated_home)

        assert result.returncode == 2
        assert PASS_KIND_MISSING_MESSAGE in result.stderr
        assert not _ledger_path(isolated_home, git_repo).exists()

    def test_a_clean_append_without_pass_kind_exits_2_prints_the_missing_reason_and_writes_no_row(
        self, isolated_home, git_repo
    ):
        _seed_session(isolated_home, SID)

        result = _run(_clean_args(pass_kind=None), cwd=git_repo, home=isolated_home)

        assert result.returncode == 2
        assert PASS_KIND_MISSING_MESSAGE in result.stderr
        assert not _ledger_path(isolated_home, git_repo).exists()

    def test_a_value_outside_the_four_exits_2_prints_the_unknown_reason_and_writes_no_row(
        self, isolated_home, git_repo
    ):
        _seed_session(isolated_home, SID)

        result = _run(_append_args(pass_kind="cumulative-pass"), cwd=git_repo, home=isolated_home)

        assert result.returncode == 2
        assert pass_kind_unknown_message("cumulative-pass") in result.stderr
        assert not _ledger_path(isolated_home, git_repo).exists()

    def test_a_clean_row_with_cumulative_lands_with_that_pass_kind_at_the_current_schema(
        self, isolated_home, git_repo
    ):
        _seed_session(isolated_home, SID)

        result = _run(_clean_args(pass_kind="cumulative"), cwd=git_repo, home=isolated_home)

        assert result.returncode == 0, result.stderr
        (row,) = _ledger_rows(_ledger_path(isolated_home, git_repo))
        assert (row["pass_kind"], row["schema_version"]) == ("cumulative", CURRENT_SCHEMA_VERSION)

    def test_skill_md_names_exactly_four_pass_kinds(self):
        assert len(_PASS_KIND_WORDS) == 4

    @pytest.mark.parametrize("pass_kind", _PASS_KIND_WORDS)
    def test_each_skill_md_pass_kind_is_accepted(self, isolated_home, git_repo, pass_kind):
        _seed_session(isolated_home, SID)

        result = _run(_append_args(pass_kind=pass_kind), cwd=git_repo, home=isolated_home)

        assert result.returncode == 0, result.stderr
        (row,) = _ledger_rows(_ledger_path(isolated_home, git_repo))
        assert row["pass_kind"] == pass_kind

    def test_the_pass_kinds_the_script_lists_are_exactly_the_skill_md_pass_kinds(self, isolated_home, git_repo):
        """Both directions: a fifth word in the script, or a stale old one, fails here."""
        _seed_session(isolated_home, SID)

        result = _run(_append_args(pass_kind="not-a-pass-kind"), cwd=git_repo, home=isolated_home)

        assert words_listed_after_pass_one_of(result.stderr) == set(_PASS_KIND_WORDS)

    def test_the_usage_synopsis_lists_the_same_pass_kinds_the_script_accepts(self, isolated_home, git_repo):
        usage = " ".join(_run(["--help"], cwd=git_repo, home=isolated_home).stderr.split())

        synopsis = re.search(r"--pass-kind ([a-z-]+(?:\|[a-z-]+)+)", usage)

        assert synopsis is not None
        assert set(synopsis.group(1).split("|")) == set(_PASS_KIND_WORDS)

    @pytest.mark.parametrize("successor", ["relog", "carry"])
    def test_a_relog_or_carry_row_stores_its_own_pass_kind_not_the_decisions(self, isolated_home, git_repo, successor):
        """A staged round's decision re-met by a cumulative round must count under cumulative."""
        if successor == "carry":
            result, _decision_id = _decide_then_carry_as_another_session(
                isolated_home, git_repo, _defer_args(pass_kind="staged"), {"pass_kind": "cumulative"},
            )
        else:
            _git(git_repo, "checkout", "-q", "-b", "feature")
            _seed_session(isolated_home, SID)
            assert _run(_defer_args(pass_kind="staged"), cwd=git_repo, home=isolated_home).returncode == 0
            result = _run(
                _append_args(
                    ref=_logged_id(isolated_home, git_repo), round="2", reviewers=(), relog=True,
                    pass_kind="cumulative",
                ),
                cwd=git_repo, home=isolated_home,
            )

        assert result.returncode == 0, result.stderr
        decision, successor_row = _ledger_rows(_ledger_path(isolated_home, git_repo))
        assert (decision["pass_kind"], successor_row["pass_kind"]) == ("staged", "cumulative")

    def test_a_second_kind_in_one_round_lands_and_prints_a_notice_naming_the_first_kind(self, isolated_home, git_repo):
        _seed_session(isolated_home, SID)
        first = _run(
            _append_args(
                finding="first finding", round="1", disposition="ADDRESS", pass_kind="staged"
            ),
            cwd=git_repo,
            home=isolated_home,
        )

        second = _run(
            _append_args(finding="second finding", round="1", disposition="ADDRESS", pass_kind="cumulative"),
            cwd=git_repo,
            home=isolated_home,
        )

        assert (first.returncode, second.returncode) == (0, 0)
        assert pass_kind_conflict_notice("1", "staged") not in first.stderr
        assert pass_kind_conflict_notice("1", "staged") in second.stderr
        rows = _ledger_rows(_ledger_path(isolated_home, git_repo))
        assert [row["pass_kind"] for row in rows] == ["staged", "cumulative"]

    def test_a_second_row_of_the_same_kind_in_one_round_prints_no_notice(self, isolated_home, git_repo):
        _seed_session(isolated_home, SID)
        first = _run(
            _append_args(
                finding="first finding", round="1", disposition="ADDRESS", pass_kind="staged"
            ),
            cwd=git_repo,
            home=isolated_home,
        )
        assert first.returncode == 0, first.stderr

        second = _run(
            _append_args(
                finding="second finding", round="1", disposition="ADDRESS", pass_kind="staged"
            ),
            cwd=git_repo,
            home=isolated_home,
        )

        assert second.returncode == 0, second.stderr
        assert pass_kind_conflict_notice("1", "staged") not in second.stderr
