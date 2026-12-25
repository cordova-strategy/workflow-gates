"""cwd_scope.py's ancestor-directory enumeration and per-record cwd tests."""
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


class TestConventionalWorktreeMainCheckout:
    @pytest.mark.parametrize(
        "path,expected",
        [
            pytest.param("/w/widgets/.claude/worktrees/feat-b/src", "/w/widgets", id="below_the_worktree_root"),
            pytest.param("/w/widgets/.claude/worktrees/feat-b", "/w/widgets", id="the_worktree_root"),
            pytest.param(
                "/w/widgets/.claude/worktrees/b/.claude/worktrees/c", "/w/widgets/.claude/worktrees/b", id="last_segment_wins"
            ),
            pytest.param("/w/widgets/.claude/worktrees", None, id="the_worktrees_folder_itself"),
            pytest.param("/w/widgets/src", None, id="no_segment"),
            pytest.param("/.claude/worktrees/x", "/", id="directly_under_the_filesystem_root"),
            pytest.param("w/.claude/worktrees/x", None, id="relative_path"),
        ],
    )
    def test_returns_the_main_checkout_for_the_last_worktrees_segment(self, path, expected):
        assert cwd_scope._conventional_worktree_main_checkout(path) == expected


class TestHeadTurnRanInBranchCheckout:
    @pytest.mark.parametrize(
        "turn_cwd,branch_home,expected",
        [
            pytest.param("/w/widgets", "/w/widgets/.claude/worktrees/feat", True, id="main_checkout_of_its_worktree"),
            pytest.param("/w/widgets/src", "/w/widgets", True, id="below_a_main_checkout_home"),
            pytest.param(
                "/w/widgets/.claude/worktrees/feat", "/w/widgets/.claude/worktrees/feat/src", True,
                id="above_a_home_in_its_own_worktree",
            ),
            pytest.param(
                "/w/widgets/.claude/worktrees/review", "/w/widgets/.claude/worktrees/feat", False, id="another_worktree",
            ),
            pytest.param("/w", "/w/widgets/.claude/worktrees/feat", False, id="above_the_main_checkout"),
            pytest.param("/w/widgets-fork", "/w/widgets", False, id="sibling_sharing_a_name_prefix"),
            pytest.param(None, "/w/widgets", False, id="no_usable_cwd"),
        ],
    )
    def test_reads_the_two_paths_segment_by_segment(self, turn_cwd, branch_home, expected):
        assert cwd_scope.head_turn_ran_in_branch_checkout(turn_cwd, "feat", branch_home) is expected


class TestHeadTurnInTheFolderNamedForTheBranch:
    """A branch first recorded in the main checkout has one worktree of its own, `.claude/worktrees/<branch>` there."""

    @pytest.mark.parametrize("branch_home", ["/w/widgets", "/w/widgets/src"], ids=["home-at-root", "home-below-root"])
    @pytest.mark.parametrize("subfolder", ["", "/src"], ids=["the-folder", "below-the-folder"])
    @pytest.mark.parametrize("branch", ["feat", "feature/a"])
    def test_a_turn_at_or_under_the_folder_counts(self, branch, subfolder, branch_home):
        turn_cwd = f"/w/widgets/.claude/worktrees/{branch}{subfolder}"

        assert cwd_scope.head_turn_ran_in_branch_checkout(turn_cwd, branch, branch_home) is True

    @pytest.mark.parametrize(
        "folder",
        [
            pytest.param("feature", id="only-the-first-segment"),
            pytest.param("a", id="only-the-last-segment"),
            pytest.param("feature/b", id="another-last-segment"),
            pytest.param("feature/a-2", id="a-longer-last-segment"),
            pytest.param("other/feature/a", id="the-name-one-level-down"),
            pytest.param("other/.claude/worktrees/feature/a", id="in-a-worktree-of-another-worktree"),
        ],
    )
    def test_a_turn_in_a_folder_not_named_for_the_branch_does_not_count(self, folder):
        turn_cwd = f"/w/widgets/.claude/worktrees/{folder}"

        assert cwd_scope.head_turn_ran_in_branch_checkout(turn_cwd, "feature/a", "/w/widgets") is False

    @pytest.mark.parametrize(
        "branch_home",
        [
            pytest.param("/w/other", id="another-repository"),
            pytest.param("/w/linked", id="linked-worktree-outside-the-main-checkout"),
            pytest.param("/w/widgets/.claude/worktrees/first", id="another-worktree-of-the-same-checkout"),
        ],
    )
    def test_a_branch_first_recorded_outside_the_main_checkout_gets_no_folder(self, branch_home):
        turn_cwd = "/w/widgets/.claude/worktrees/feat"

        assert cwd_scope.head_turn_ran_in_branch_checkout(turn_cwd, "feat", branch_home) is False

    @pytest.mark.parametrize(
        ("turn_cwd", "branch_home"),
        [
            pytest.param(
                "/w/widgets/.claude/worktrees/feat/.worktrees/other", "/w/widgets", id="below-the-branchs-folder",
            ),
            pytest.param(
                "/w/widgets/.claude/worktrees/feature/b", "/w/widgets/.claude/worktrees/feature",
                id="below-the-directory-first-recorded",
            ),
            pytest.param(
                "/w/widgets/.claude/worktrees/outer", "/w/widgets/.claude/worktrees/outer/inner",
                id="the-worktree-holding-the-directory-first-recorded",
            ),
        ],
    )
    def test_a_turn_in_another_worktree_nested_with_a_counted_directory_counts(self, turn_cwd, branch_home):
        """A path does not show where a worktree begins."""
        assert cwd_scope.head_turn_ran_in_branch_checkout(turn_cwd, "feat", branch_home) is True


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
