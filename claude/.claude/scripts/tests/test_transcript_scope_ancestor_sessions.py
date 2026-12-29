"""scope.py's ancestor-directory arm of --this-repo: sessions filed above a worktree are read record by
record, filtered on each record's cwd, and counted by `_scan_root_transcripts` on the same rule."""
import argparse
import json
import os
from collections import Counter

import pytest
from transcript_analysis import branch_attribution, corpus, scope

from ._ancestor_session_helpers import (
    FOREIGN_PATH,
    FOREIGN_SLUG,
    GRANDPARENT_SLUG,
    NESTED_WORKTREE_PATH,
    PARENT_SLUG,
    SIBLING_PREFIX_PATH,
    SIBLING_PREFIX_SLUG,
    WORKTREE_PATH,
    WORKTREE_SLUG,
    WORKTREE_SUBDIRECTORY_PATH,
    ancestor_scope_for,
    assistant_turn_with_cwd,
)
from .conftest import _stub_worktree_paths, _write_session, _write_subagent_jsonl

# Lines on which json.loads raises something other than the JSONDecodeError the parser skips line by line.
_UNPARSEABLE_LINES = [
    pytest.param("[" * 1_000_000, id="nesting-past-the-recursion-limit"),
    pytest.param("9" * 5_000, id="integer-past-the-digit-limit"),
]


def _turn(cwd: str | None, *, text: str = "t", branch: str = "feat", minute: int | None = None) -> dict:
    return assistant_turn_with_cwd(cwd, branch=branch, minute=minute, content=[{"type": "text", "text": text}])


def _texts(records: list[dict]) -> list[str]:
    return [rec["message"]["content"][0]["text"] for rec in records]


def _read(projects, worktree_paths=(WORKTREE_PATH,), *, include_subagents=False, ancestor=True) -> dict:
    """Session records by transcript file name, as `_iter_scoped_sessions` yields them."""
    ancestor_scope = ancestor_scope_for(list(worktree_paths)) if ancestor else None
    slugs = [scope._path_to_project_slug(path) for path in worktree_paths]
    sessions = scope._iter_scoped_sessions(slugs, include_subagents, [projects], ancestor_scope=ancestor_scope)
    return {jsonl.name: records for jsonl, records in sessions}


class TestAncestorDirectoryIsReadPerRecord:
    def test_a_session_started_above_the_repo_is_read_when_its_records_have_this_repos_cwd(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_PATH, text="mine")])
        sessions = _read(tmp_path)
        assert _texts(sessions["s.jsonl"]) == ["mine"]

    def test_a_session_whose_every_record_is_another_repos_is_not_read(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(FOREIGN_PATH), _turn(FOREIGN_PATH)])
        assert _read(tmp_path) == {}

    def test_one_session_spanning_two_repos_keeps_only_this_repos_records(self, tmp_path):
        """The filter is per record: a file is neither kept nor dropped whole."""
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [
            _turn(FOREIGN_PATH, text="foreign-before"),
            _turn(WORKTREE_PATH, text="mine-1"),
            _turn(FOREIGN_PATH, text="foreign-between"),
            _turn(WORKTREE_PATH, text="mine-2"),
        ])
        sessions = _read(tmp_path)
        assert _texts(sessions["s.jsonl"]) == ["mine-1", "mine-2"]

    def test_a_record_in_a_subdirectory_of_the_worktree_is_kept(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_SUBDIRECTORY_PATH, text="deep")])
        assert _texts(_read(tmp_path)["s.jsonl"]) == ["deep"]

    def test_a_sibling_checkout_whose_name_starts_with_the_repos_name_is_dropped(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [
            _turn(SIBLING_PREFIX_PATH, text="fork"), _turn(WORKTREE_PATH, text="mine"),
        ])
        assert _texts(_read(tmp_path)["s.jsonl"]) == ["mine"]

    def test_a_record_without_a_cwd_is_dropped(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(None, text="no-cwd"), _turn(WORKTREE_PATH, text="mine")])
        assert _texts(_read(tmp_path)["s.jsonl"]) == ["mine"]

    def test_a_session_of_records_without_a_cwd_is_not_read(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(None)])
        assert _read(tmp_path) == {}

    def test_a_directory_further_up_the_path_is_read_the_same_way(self, tmp_path):
        _write_session(tmp_path / GRANDPARENT_SLUG / "s.jsonl", [_turn(FOREIGN_PATH), _turn(WORKTREE_PATH, text="mine")])
        assert _texts(_read(tmp_path)["s.jsonl"]) == ["mine"]


class TestAncestorDirectorySubagentFiles:
    def test_a_subagent_file_keeps_only_records_whose_cwd_is_this_repos(self, tmp_path):
        proj = tmp_path / PARENT_SLUG
        _write_session(proj / "s.jsonl", [_turn(WORKTREE_PATH, text="main")])
        _write_subagent_jsonl(proj, "s", "agent-a", [
            {**_turn(WORKTREE_PATH, text="sub-mine"), "isSidechain": True},
            {**_turn(FOREIGN_PATH, text="sub-foreign"), "isSidechain": True},
        ])
        sessions = _read(tmp_path, include_subagents=True)
        assert _texts(sessions["s.jsonl"]) == ["main", "sub-mine"]

    def test_a_subagent_file_of_a_foreign_main_session_still_counts_for_its_own_in_repo_records(self, tmp_path):
        proj = tmp_path / PARENT_SLUG
        _write_session(proj / "s.jsonl", [_turn(FOREIGN_PATH, text="main-foreign")])
        _write_subagent_jsonl(proj, "s", "agent-a", [{**_turn(WORKTREE_PATH, text="sub-mine"), "isSidechain": True}])
        sessions = _read(tmp_path, include_subagents=True)
        assert _texts(sessions["s.jsonl"]) == ["sub-mine"]

    def test_a_subagent_record_without_a_cwd_is_dropped(self, tmp_path):
        proj = tmp_path / PARENT_SLUG
        _write_session(proj / "s.jsonl", [_turn(WORKTREE_PATH, text="main")])
        _write_subagent_jsonl(proj, "s", "agent-a", [{**_turn(None, text="sub-no-cwd"), "isSidechain": True}])
        assert _texts(_read(tmp_path, include_subagents=True)["s.jsonl"]) == ["main"]


def _filtered_head_branches(projects) -> dict[str, str | None]:
    """The branch of each in-repo HEAD turn, by its text, as a read filtered on cwd attributes it."""
    ancestor_scope = ancestor_scope_for([WORKTREE_PATH])
    sessions = scope._iter_scoped_sessions([WORKTREE_SLUG], False, [projects], ancestor_scope=ancestor_scope)
    branches: dict[str, str | None] = {}
    for jsonl, records in sessions:
        context = branch_attribution._session_branch_context(records, ancestor_scope, jsonl)
        branches.update({
            _texts([rec])[0]: branch_attribution._attributed_branch(rec, context)
            for rec in records if rec["gitBranch"] == "HEAD"
        })
    return branches


class TestAncestorDirectoryDetachedHeadTurns:
    """A session's branches and their homes are read from all of its records, those the cwd filter drops included."""

    def test_a_second_branch_recorded_only_outside_the_repo_leaves_head_turns_on_no_branch(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [
            _turn(WORKTREE_PATH),
            _turn(FOREIGN_PATH, branch="other"),
            _turn(WORKTREE_PATH, text="head", branch="HEAD"),
        ])

        assert _filtered_head_branches(tmp_path) == {"head": "HEAD"}

    def test_a_filtered_read_and_a_whole_read_give_each_in_repo_head_turn_the_same_branch(self, tmp_path):
        directory = tmp_path / PARENT_SLUG
        _write_session(directory / "counted.jsonl", [
            _turn(WORKTREE_PATH), _turn(WORKTREE_PATH, text="counted", branch="HEAD"),
        ])
        _write_session(directory / "first-recorded-outside.jsonl", [
            _turn(FOREIGN_PATH), _turn(WORKTREE_PATH),
            _turn(WORKTREE_PATH, text="outside-home", branch="HEAD"),
            _turn(FOREIGN_PATH, text="foreign", branch="HEAD"),
        ])
        _write_session(directory / "second-branch-outside.jsonl", [
            _turn(WORKTREE_PATH), _turn(FOREIGN_PATH, branch="other"),
            _turn(WORKTREE_PATH, text="two-branches", branch="HEAD"),
        ])
        _write_session(directory / "between-two-records.jsonl", [
            _turn(WORKTREE_PATH, minute=1), _turn(FOREIGN_PATH, branch="other", minute=2),
            _turn(WORKTREE_PATH, text="between", branch="HEAD", minute=3), _turn(WORKTREE_PATH, minute=4),
        ])
        _write_session(directory / "two-branches-first-recorded-outside.jsonl", [
            _turn(FOREIGN_PATH, minute=1), _turn(FOREIGN_PATH, branch="other", minute=2),
            _turn(WORKTREE_PATH, minute=3), _turn(WORKTREE_PATH, text="between-foreign-home", branch="HEAD", minute=4),
            _turn(WORKTREE_PATH, minute=5),
        ])

        whole_read: dict[str, str | None] = {}
        for jsonl in sorted(directory.glob("*.jsonl")):
            records = corpus.read_session_file(jsonl, False)
            context = branch_attribution._session_branch_context(records)
            whole_read.update({
                _texts([rec])[0]: branch_attribution._attributed_branch(rec, context)
                for rec in records if rec["gitBranch"] == "HEAD" and rec["cwd"] == WORKTREE_PATH
            })

        assert _filtered_head_branches(tmp_path) == whole_read
        assert whole_read == {
            "counted": "feat", "outside-home": "HEAD", "two-branches": "HEAD", "between": "feat",
            "between-foreign-home": "HEAD",
        }

    def test_a_line_that_is_not_an_object_does_not_stop_the_read(self, tmp_path):
        transcript = tmp_path / PARENT_SLUG / "s.jsonl"
        _write_session(transcript, [_turn(WORKTREE_PATH)])
        with transcript.open("a") as lines:
            lines.write('["not", "an", "object"]\n')
            lines.write(json.dumps(_turn(WORKTREE_PATH, text="head", branch="HEAD")) + "\n")

        assert _filtered_head_branches(tmp_path) == {"head": "feat"}


class TestExactSlugDirectoriesAreUnchanged:
    def test_an_exact_slug_directory_is_read_whole_whatever_its_records_cwd(self, tmp_path):
        _write_session(tmp_path / WORKTREE_SLUG / "s.jsonl", [
            _turn(None, text="no-cwd"), _turn(FOREIGN_PATH, text="other-cwd"), _turn(WORKTREE_PATH, text="mine"),
        ])
        assert _texts(_read(tmp_path)["s.jsonl"]) == ["no-cwd", "other-cwd", "mine"]

    def test_a_directory_that_is_both_an_exact_slug_and_an_ancestor_slug_is_read_unfiltered(self, tmp_path):
        """The main worktree's directory is the ancestor of a worktree nested under it."""
        _write_session(tmp_path / WORKTREE_SLUG / "s.jsonl", [_turn(None, text="no-cwd"), _turn(FOREIGN_PATH, text="x")])
        sessions = _read(tmp_path, (WORKTREE_PATH, NESTED_WORKTREE_PATH))
        assert _texts(sessions["s.jsonl"]) == ["no-cwd", "x"]

    def test_an_exact_slug_directory_and_an_ancestor_directory_are_both_read(self, tmp_path):
        _write_session(tmp_path / WORKTREE_SLUG / "a.jsonl", [_turn(WORKTREE_PATH)])
        _write_session(tmp_path / PARENT_SLUG / "b.jsonl", [_turn(WORKTREE_PATH)])
        assert sorted(_read(tmp_path)) == ["a.jsonl", "b.jsonl"]

    def test_an_ancestor_name_that_resolves_to_an_exact_slug_directory_is_read_and_counted_once(self, tmp_path):
        _write_session(tmp_path / WORKTREE_SLUG / "a.jsonl", [_turn(WORKTREE_PATH)])
        (tmp_path / PARENT_SLUG).symlink_to(tmp_path / WORKTREE_SLUG)
        ancestor_scope = ancestor_scope_for([WORKTREE_PATH])
        sessions = scope._iter_scoped_sessions([WORKTREE_SLUG], False, [tmp_path], ancestor_scope=ancestor_scope)
        assert [jsonl.name for jsonl, _records in sessions] == ["a.jsonl"]
        counts = scope._scan_root_transcripts(tmp_path, "*", slugs=[WORKTREE_SLUG], ancestor_scope=ancestor_scope)
        assert counts == (1, 0)


@pytest.mark.usefixtures("default_int_str_digit_limit")
class TestAncestorDirectoryUnparseableLine:
    """A directory above the repo holds other repos' sessions, so one of theirs must not abort this repo's run."""

    @staticmethod
    def _write_session_ending_in(jsonl, line: str) -> None:
        _write_session(jsonl, [_turn(WORKTREE_PATH)])
        with jsonl.open("a") as transcript:
            transcript.write(line + "\n")

    @pytest.mark.parametrize("line", _UNPARSEABLE_LINES)
    def test_an_ancestor_session_holding_it_is_skipped_and_the_others_are_read_and_counted(self, tmp_path, line):
        self._write_session_ending_in(tmp_path / PARENT_SLUG / "bad.jsonl", line)
        _write_session(tmp_path / PARENT_SLUG / "good.jsonl", [_turn(WORKTREE_PATH)])
        assert list(_read(tmp_path)) == ["good.jsonl"]
        counts = scope._scan_root_transcripts(
            tmp_path, "*", slugs=[WORKTREE_SLUG], ancestor_scope=ancestor_scope_for([WORKTREE_PATH]),
        )
        assert counts == (1, 0)

    @pytest.mark.parametrize("line", _UNPARSEABLE_LINES)
    def test_an_exact_slug_session_holding_it_still_raises(self, tmp_path, line):
        self._write_session_ending_in(tmp_path / WORKTREE_SLUG / "bad.jsonl", line)
        with pytest.raises((ValueError, RecursionError)):
            _read(tmp_path)


@pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
class TestAncestorDirectoryPermissionErrors:
    def test_an_ancestor_entry_that_cannot_be_stat_ed_is_skipped(self, tmp_path):
        projects = tmp_path / "projects"
        _write_session(projects / WORKTREE_SLUG / "a.jsonl", [_turn(WORKTREE_PATH)])
        unsearchable = tmp_path / "unsearchable"
        (unsearchable / "target").mkdir(parents=True)
        (projects / PARENT_SLUG).symlink_to(unsearchable / "target")
        unsearchable.chmod(0o000)
        try:
            names = list(_read(projects))
            counts = scope._scan_root_transcripts(
                projects, "*", slugs=[WORKTREE_SLUG], ancestor_scope=ancestor_scope_for([WORKTREE_PATH]),
            )
        finally:
            unsearchable.chmod(0o755)
        assert names == ["a.jsonl"]
        assert counts == (1, 0)

    def test_an_unreadable_ancestor_transcript_is_not_read_and_counts_in_neither_number(self, tmp_path):
        """It cannot be attributed to this repo, so it is not scanned for this repo and cannot be its unreadable file."""
        proj = tmp_path / PARENT_SLUG
        _write_session(proj / "readable.jsonl", [_turn(WORKTREE_PATH)])
        _write_session(proj / "locked.jsonl", [_turn(WORKTREE_PATH)])
        (proj / "locked.jsonl").chmod(0o000)
        try:
            names = list(_read(tmp_path))
            counts = scope._scan_root_transcripts(
                tmp_path, "*", slugs=[WORKTREE_SLUG], ancestor_scope=ancestor_scope_for([WORKTREE_PATH]),
            )
        finally:
            (proj / "locked.jsonl").chmod(0o644)
        assert names == ["readable.jsonl"]
        assert counts == (1, 0)


class TestOnlyExactAncestorNamesAreRead:
    @pytest.mark.parametrize("directory_name", [SIBLING_PREFIX_SLUG, FOREIGN_SLUG, PARENT_SLUG + "-unrelated"])
    def test_a_directory_that_is_not_an_ancestor_of_a_worktree_is_not_read(self, tmp_path, directory_name):
        """A name that starts with an ancestor's slug is not that ancestor's directory, even when its
        records carry this repo's cwd."""
        _write_session(tmp_path / directory_name / "s.jsonl", [_turn(WORKTREE_PATH)])
        assert _read(tmp_path) == {}

    def test_the_ancestor_arm_is_off_without_an_ancestor_scope(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_PATH)])
        assert _read(tmp_path, ancestor=False) == {}


class TestAncestorFilteredNames:
    # A directory above the deeper worktree that is no listed worktree, yet starts with the main worktree's slug and
    # the worktrees infix, so the --this-repo admission rule reads it whole.
    _UNLISTED_PARENT_SLUG = "-w-parent-repo--claude-worktrees-a"
    _DEEP_WORKTREE_PATH = "/w/parent/repo/.claude/worktrees/a/.claude/worktrees/b"

    def test_a_name_the_admission_rule_admits_is_left_out_with_the_exact_slugs(self):
        worktree_paths = [WORKTREE_PATH, self._DEEP_WORKTREE_PATH]
        ancestor_scope = ancestor_scope_for(worktree_paths)
        slugs = [scope._path_to_project_slug(path) for path in worktree_paths]

        names = scope._ancestor_filtered_names(ancestor_scope, slugs)

        assert {self._UNLISTED_PARENT_SLUG, WORKTREE_SLUG, PARENT_SLUG} <= ancestor_scope.slugs
        assert self._UNLISTED_PARENT_SLUG not in names
        assert WORKTREE_SLUG not in names
        assert PARENT_SLUG in names

    def test_no_ancestor_scope_leaves_no_name_to_filter(self):
        assert scope._ancestor_filtered_names(None, [WORKTREE_SLUG]) == frozenset()


class TestResolveProjectScopeAncestorOptIn:
    @staticmethod
    def _args() -> argparse.Namespace:
        return argparse.Namespace(this_repo=True, projects="*")

    def test_the_arm_is_off_by_default(self, tmp_path, monkeypatch):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_PATH)])
        _stub_worktree_paths(monkeypatch, [WORKTREE_PATH])
        sessions, _label = scope._resolve_project_scope(self._args(), "cost", roots=[tmp_path])
        assert list(sessions) == []

    def test_opting_in_lists_the_worktrees_once_and_reads_the_ancestor_directory(self, tmp_path, monkeypatch):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(FOREIGN_PATH), _turn(WORKTREE_PATH, text="mine")])
        listings = _stub_worktree_paths(monkeypatch, [WORKTREE_PATH])
        args = self._args()
        sessions, _label = scope._resolve_project_scope(args, "cost", roots=[tmp_path], include_ancestor_sessions=True)
        assert [_texts(records) for _jsonl, records in sessions] == [["mine"]]
        assert listings == ["cost"]
        assert args._this_repo_slugs == [WORKTREE_SLUG]
        assert args._this_repo_ancestor_scope.slugs >= {PARENT_SLUG, GRANDPARENT_SLUG}

    def test_pre_seeded_slugs_leave_the_arm_off_and_list_no_worktrees(self, tmp_path, monkeypatch):
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_PATH)])
        listings = _stub_worktree_paths(monkeypatch, [WORKTREE_PATH])
        args = self._args()
        args._this_repo_slugs = [WORKTREE_SLUG]
        sessions, _label = scope._resolve_project_scope(args, "cost", roots=[tmp_path], include_ancestor_sessions=True)
        assert list(sessions) == []
        assert listings == []

    def test_opting_in_reads_removed_worktree_directories_and_the_ancestor_directory_together(
        self, tmp_path, monkeypatch,
    ):
        removed_slug = "-w-parent-repo--claude-worktrees-gone"
        _write_session(tmp_path / removed_slug / "r.jsonl", [_turn(None, text="removed")])
        _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_PATH, text="mine")])
        _stub_worktree_paths(monkeypatch, [WORKTREE_PATH])
        sessions, _label = scope._resolve_project_scope(
            self._args(), "cost", roots=[tmp_path], include_ancestor_sessions=True,
        )
        assert sorted(jsonl.name for jsonl, _records in sessions) == ["r.jsonl", "s.jsonl"]


class TestScanRootTranscriptsAncestorArm:
    def test_counts_exact_directory_files_and_ancestor_files_with_a_record_in_this_repo(self, tmp_path):
        _write_session(tmp_path / WORKTREE_SLUG / "exact.jsonl", [_turn(None)])
        _write_session(tmp_path / PARENT_SLUG / "mine.jsonl", [_turn(WORKTREE_PATH)])
        _write_session(tmp_path / PARENT_SLUG / "foreign.jsonl", [_turn(FOREIGN_PATH)])
        _write_session(tmp_path / PARENT_SLUG / "mixed.jsonl", [_turn(FOREIGN_PATH), _turn(WORKTREE_PATH)])
        _write_session(tmp_path / PARENT_SLUG / "no-cwd.jsonl", [_turn(None)])
        ancestor_scope = ancestor_scope_for([WORKTREE_PATH])
        scanned, skipped = scope._scan_root_transcripts(
            tmp_path, "*", slugs=[WORKTREE_SLUG], ancestor_scope=ancestor_scope,
        )
        assert (scanned, skipped) == (3, 0)

    def test_counts_a_file_whose_only_in_repo_record_is_in_a_subagent_file(self, tmp_path):
        proj = tmp_path / PARENT_SLUG
        _write_session(proj / "s.jsonl", [_turn(FOREIGN_PATH)])
        _write_subagent_jsonl(proj, "s", "agent-a", [{**_turn(WORKTREE_PATH), "isSidechain": True}])
        scanned, _skipped = scope._scan_root_transcripts(
            tmp_path, "*", slugs=[WORKTREE_SLUG], ancestor_scope=ancestor_scope_for([WORKTREE_PATH]),
        )
        assert scanned == 1

    def test_without_an_ancestor_scope_the_ancestor_directory_is_not_counted(self, tmp_path):
        _write_session(tmp_path / PARENT_SLUG / "mine.jsonl", [_turn(WORKTREE_PATH)])
        assert scope._scan_root_transcripts(tmp_path, "*", slugs=[WORKTREE_SLUG]) == (0, 0)


def test_iterating_with_a_scan_gap_counter_reports_no_gap_for_readable_ancestor_files(tmp_path):
    _write_session(tmp_path / PARENT_SLUG / "s.jsonl", [_turn(WORKTREE_PATH)])
    gaps: Counter[str] = Counter()
    ancestor_scope = ancestor_scope_for([WORKTREE_PATH])
    sessions = list(scope._iter_scoped_sessions(
        [WORKTREE_SLUG], False, [tmp_path], scan_gaps=gaps, ancestor_scope=ancestor_scope,
    ))
    assert (len(sessions), sum(gaps.values())) == (1, 0)
