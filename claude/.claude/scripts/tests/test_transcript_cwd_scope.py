"""cwd_scope.py's ancestor-directory enumeration and per-record cwd containment predicate."""
from pathlib import Path

import pytest
from transcript_analysis import cwd_scope

from ._ancestor_session_helpers import (
    FOREIGN_PATH,
    SIBLING_PREFIX_PATH,
    WORKTREE_PATH,
    WORKTREE_SUBDIRECTORY_PATH,
)


class TestAncestorDirectories:
    def test_lists_every_proper_ancestor_up_to_the_filesystem_root(self):
        ancestors = cwd_scope.ancestor_directories(["/w/parent/repo"])
        assert ancestors == [Path("/w/parent"), Path("/w"), Path("/")]

    def test_a_worktree_nested_in_another_adds_the_outer_worktree_as_an_ancestor(self):
        ancestors = cwd_scope.ancestor_directories(["/w/parent/repo", "/w/parent/repo/.claude/worktrees/feat"])
        assert Path("/w/parent/repo/.claude/worktrees") in ancestors
        assert Path("/w/parent/repo") in ancestors

    def test_lists_each_ancestor_once_across_worktrees(self):
        ancestors = cwd_scope.ancestor_directories(["/w/parent/repo", "/w/parent/other"])
        assert ancestors.count(Path("/w/parent")) == 1

    def test_a_symlinked_worktree_path_adds_the_ancestors_of_its_real_target(self, tmp_path):
        real_parent = tmp_path / "real-parent"
        (real_parent / "repo").mkdir(parents=True)
        link_parent = tmp_path / "link-parent"
        link_parent.symlink_to(real_parent)
        ancestors = cwd_scope.ancestor_directories([str(link_parent / "repo")])
        assert link_parent in ancestors
        assert real_parent.resolve() in ancestors


class TestAncestorCwdScope:
    def test_names_each_ancestor_directory_by_the_given_slug_rule_and_filters_on_the_worktrees(self):
        ancestor_scope = cwd_scope.ancestor_cwd_scope(["/w/parent/repo"], str.upper)
        assert ancestor_scope.slugs == {"/W/PARENT", "/W", "/"}
        assert ancestor_scope.record_in_repo({"cwd": WORKTREE_PATH}) is True
        assert ancestor_scope.record_in_repo({"cwd": FOREIGN_PATH}) is False


class TestCwdWithinWorktrees:
    def test_a_record_at_the_worktree_root_is_inside(self):
        record_in_repo = cwd_scope.cwd_within_worktrees([WORKTREE_PATH])
        assert record_in_repo({"cwd": WORKTREE_PATH}) is True

    def test_a_record_in_a_subdirectory_of_the_worktree_is_inside(self):
        record_in_repo = cwd_scope.cwd_within_worktrees([WORKTREE_PATH])
        assert record_in_repo({"cwd": WORKTREE_SUBDIRECTORY_PATH}) is True

    def test_a_record_in_any_listed_worktree_is_inside(self):
        record_in_repo = cwd_scope.cwd_within_worktrees([WORKTREE_PATH, "/elsewhere/linked"])
        assert record_in_repo({"cwd": "/elsewhere/linked/src"}) is True

    @pytest.mark.parametrize("foreign_cwd", [FOREIGN_PATH, SIBLING_PREFIX_PATH, "/w/parent", "/"])
    def test_a_directory_that_is_not_at_or_under_a_worktree_is_outside(self, foreign_cwd):
        """The sibling `repo-fork` shares a string prefix with the worktree and must stay outside,
        which a `str.startswith` check would get wrong."""
        record_in_repo = cwd_scope.cwd_within_worktrees([WORKTREE_PATH])
        assert record_in_repo({"cwd": foreign_cwd}) is False

    @pytest.mark.parametrize(
        "record",
        [
            {},
            {"cwd": None},
            {"cwd": ""},
            {"cwd": 7},
            {"cwd": ["/w/parent/repo"]},
            {"cwd": "repo/src"},
            {"cwd": "/w/parent/repo/\x00"},
            ["/w/parent/repo"],
        ],
        ids=["absent", "null", "empty", "number", "list", "relative", "embedded-nul", "non-object"],
    )
    def test_a_record_without_a_usable_absolute_cwd_is_outside(self, record):
        record_in_repo = cwd_scope.cwd_within_worktrees([WORKTREE_PATH])
        assert record_in_repo(record) is False

    @pytest.mark.parametrize("relative_cwd", ["", ".", "src"])
    def test_a_relative_cwd_is_outside_even_when_the_process_runs_inside_the_worktree(
        self, tmp_path, monkeypatch, relative_cwd,
    ):
        """Resolved against the process cwd, each of these would land inside the worktree."""
        worktree = tmp_path / "repo"
        (worktree / "src").mkdir(parents=True)
        monkeypatch.chdir(worktree)
        record_in_repo = cwd_scope.cwd_within_worktrees([str(worktree)])
        assert record_in_repo({"cwd": relative_cwd}) is False

    def test_a_cwd_reached_through_a_symlink_to_the_worktree_is_inside(self, tmp_path):
        worktree = tmp_path / "repo"
        (worktree / "src").mkdir(parents=True)
        link = tmp_path / "link-to-repo"
        link.symlink_to(worktree)
        record_in_repo = cwd_scope.cwd_within_worktrees([str(worktree)])
        assert record_in_repo({"cwd": str(link / "src")}) is True

    def test_a_worktree_listed_through_a_symlink_contains_its_real_path(self, tmp_path):
        worktree = tmp_path / "repo"
        worktree.mkdir()
        link = tmp_path / "link-to-repo"
        link.symlink_to(worktree)
        record_in_repo = cwd_scope.cwd_within_worktrees([str(link)])
        assert record_in_repo({"cwd": str(worktree)}) is True

    def test_a_symlink_pointing_out_of_the_worktree_is_outside(self, tmp_path):
        worktree = tmp_path / "repo"
        worktree.mkdir()
        foreign = tmp_path / "other"
        foreign.mkdir()
        escape = worktree / "escape"
        escape.symlink_to(foreign)
        record_in_repo = cwd_scope.cwd_within_worktrees([str(worktree)])
        assert record_in_repo({"cwd": str(escape)}) is False
