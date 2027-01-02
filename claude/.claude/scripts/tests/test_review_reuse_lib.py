"""Tests for _review-reuse-lib.sh: whether a branch is the reviewed change re-applied to a moved base.

Each table row builds a repository whose `main` is the base and whose `feat` is the reviewed branch.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import SCRIPTS_DIR, init_git_repo

from ._command_shim_helpers import _git_shim_that_fails_on_subcommand, _shim_match_count
from ._pr_diff_helpers import (
    _commit_files,
    _commit_on_main,
    _env_with_shim_dir,
    _finish_conflicted_rebase,
    _git_output,
    _isolate_ambient_git_config,
    _land_on_main_and_rebase,
    _numbered_lines,
    _squash_merge_parent,
    _stack_on_parent,
    _start_conflicted_sync,
)

_LIB = SCRIPTS_DIR / "_review-reuse-lib.sh"
_DIFF_TREE_OPTIONS = ("-r", "-p")

_ADDED_WORK = (
    "the branch's files changed after the reviewed commit while the branch's merge-base with the current base stayed the same"
)
_DIFFERS = "the reviewed change re-applied to the current base differs from the branch"
_NOT_PLAIN_TEXT = "re-applying the reviewed change hit a conflict that is not plain text"
_SECOND_COMPARISON_HEADING = "Second comparison: from the same re-apply with every conflict resolved to the current base."

_BASE_LINES = _numbered_lines()
_BRANCH_LINES = _numbered_lines({10: "branch line 10"})
_MAIN_LINES = _numbered_lines({10: "main line 10"})
_RESOLVED_LINES = _numbered_lines({10: "resolved line 10"})


@dataclass(frozen=True)
class _Reviewed:
    commit: str
    base: str


@pytest.fixture(autouse=True)
def _isolated_git(tmp_path, monkeypatch):
    _isolate_ambient_git_config(monkeypatch, tmp_path)


def _make_repo(tmp_path: Path) -> Path:
    repo = init_git_repo(tmp_path / "repo", branch="main")
    _commit_files(repo, "base", {"app.txt": _BASE_LINES, "other.txt": _BASE_LINES})
    _git_output(repo, "checkout", "-q", "-b", "feat")
    return repo


def _review(repo: Path, base_ref: str = "main") -> _Reviewed:
    return _Reviewed(_git_output(repo, "rev-parse", "HEAD"), _git_output(repo, "merge-base", base_ref, "HEAD"))


def _seed_main(repo: Path, files: dict[str, str | bytes]) -> None:
    """Commit files to main before the branch has any commit of its own."""
    _commit_on_main(repo, files)
    _git_output(repo, "reset", "-q", "--hard", "main")


def _commit_branch_change(repo: Path) -> None:
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES})


def _reviewed_branch_change(repo: Path) -> _Reviewed:
    _commit_branch_change(repo)
    return _review(repo)


def _rebase_into_conflict_and_resolve(repo: Path, resolutions: dict[str, str | bytes]) -> None:
    _start_conflicted_sync(repo, "rebase", "main")
    _finish_conflicted_rebase(repo, resolutions)


# --- no review needed ---


def _clean_rebase(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _commit_on_main(repo, {"unrelated.txt": "unrelated\n"})
    _git_output(repo, "rebase", "-q", "main")
    return reviewed


def _clean_rebase_then_soft_squash(repo: Path) -> _Reviewed:
    _commit_branch_change(repo)
    _commit_files(repo, "second branch change", {"other.txt": _numbered_lines({2: "branch line 2"})})
    reviewed = _review(repo)
    _commit_on_main(repo, {"unrelated.txt": "unrelated\n"})
    _git_output(repo, "rebase", "-q", "main")
    _git_output(repo, "reset", "-q", "--soft", "main")
    _git_output(repo, "commit", "-q", "-m", "squash")
    return reviewed


def _clean_merge_inside_hunk_context(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    # Line 8 is one of the three context lines of the branch's hunk at line 10.
    _commit_on_main(repo, {"app.txt": _numbered_lines({8: "main line 8"})})
    _git_output(repo, "merge", "-q", "--no-edit", "main")
    return reviewed


def _rebase_after_squash_merged_parent(repo: Path) -> _Reviewed:
    _stack_on_parent(repo)
    _commit_files(repo, "edit the parent's line", {"parent.txt": "edited by the branch\n"})
    reviewed = _review(repo, base_ref="parent")
    _squash_merge_parent(repo)
    _git_output(repo, "rebase", "-q", "--onto", "main", "parent")
    return reviewed


# --- the difference ---


def _conflicted_rebase_with_hand_edits(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES})
    _rebase_into_conflict_and_resolve(repo, {
        "app.txt": _RESOLVED_LINES,
        "other.txt": _numbered_lines({2: "hand-edited line 2"}),
        "added.txt": "added in the resolution\n",
    })
    return reviewed


def _conflicted_merge(repo: Path, resolution: str, *, main_content: str = _MAIN_LINES) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _commit_on_main(repo, {"app.txt": main_content})
    _start_conflicted_sync(repo, "merge", "main")
    _commit_files(repo, "merge main", {"app.txt": resolution})
    return reviewed


def _conflicted_merge_resolved(repo: Path) -> _Reviewed:
    return _conflicted_merge(repo, _RESOLVED_LINES)


def _conflict_resolved_to_the_branch_side(repo: Path) -> _Reviewed:
    return _conflicted_merge(repo, _BRANCH_LINES)


def _conflict_in_a_file_marked_no_diff(repo: Path) -> _Reviewed:
    _seed_main(repo, {".gitattributes": "app.txt -diff\n"})
    return _conflicted_merge_resolved(repo)


def _resolution_keeps_a_block_the_base_deleted(repo: Path) -> _Reviewed:
    # The base keeps lines 1, 2 and 18 to 20, so most of the deleted block is further than 3 lines from a conflict marker.
    return _conflicted_merge(repo, _BRANCH_LINES, main_content="line 1\nline 2\nline 18\nline 19\nline 20\n")


def _retargeted_into_a_conflict_before_the_parent_landed(repo: Path) -> _Reviewed:
    parent_block = "".join(f"parent line {number}\n" for number in range(1, 13))
    _git_output(repo, "checkout", "-q", "-b", "parent", "main")
    _commit_files(repo, "parent", {"app.txt": _BASE_LINES + parent_block})
    _git_output(repo, "checkout", "-q", "-B", "feat", "parent")
    child_block = parent_block.replace("parent line 6\n", "child line 6\n")
    _commit_files(repo, "edit a line the parent added", {"app.txt": _BASE_LINES + child_block})
    return _review(repo, base_ref="parent")


# --- no conflict, different tree ---


def _hand_edit_in_a_clean_merge(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _commit_on_main(repo, {"unrelated.txt": "unrelated\n"})
    _git_output(repo, "merge", "-q", "--no-ff", "--no-commit", "main")
    _commit_files(repo, "merge main", {"other.txt": _numbered_lines({2: "hand-edited line 2"})})
    return reviewed


def _retargeted_before_the_parent_landed(repo: Path) -> _Reviewed:
    _stack_on_parent(repo)
    _commit_branch_change(repo)
    return _review(repo, base_ref="parent")


# --- added work ---


def _fix_dropped_by_a_rebase(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    fix = _commit_files(repo, "fix", {"fix.txt": "fix\n"})
    _land_on_main_and_rebase(repo, fix)
    return reviewed


def _fix_resolved_away_by_a_merge(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _commit_files(repo, "fix", {"other.txt": _numbered_lines({2: "fix line 2"})})
    _commit_on_main(repo, {"other.txt": _numbered_lines({2: "main line 2"})})
    _start_conflicted_sync(repo, "merge", "main")
    _commit_files(repo, "merge main", {"other.txt": _numbered_lines({2: "main line 2"})})
    return reviewed


def _amend_undone_by_a_rebase(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    (repo / "other.txt").write_text(_numbered_lines({2: "amended line 2"}))
    _git_output(repo, "commit", "-q", "-a", "--amend", "--no-edit")
    _commit_on_main(repo, {"other.txt": _numbered_lines({2: "main line 2"})})
    _rebase_into_conflict_and_resolve(repo, {"other.txt": _numbered_lines({2: "main line 2"})})
    return reviewed


def _fix_fast_forwarded_from_another_branch_then_dropped(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _git_output(repo, "checkout", "-q", "-b", "side")
    fix = _commit_files(repo, "fix", {"fix.txt": "fix\n"})
    _git_output(repo, "checkout", "-q", "feat")
    _git_output(repo, "merge", "-q", "--ff-only", "side")
    _land_on_main_and_rebase(repo, fix)
    return reviewed


def _amend_after_a_clean_rebase(repo: Path) -> _Reviewed:
    reviewed = _clean_rebase(repo)
    (repo / "other.txt").write_text(_numbered_lines({2: "amended line 2"}))
    _git_output(repo, "commit", "-q", "-a", "--amend", "--no-edit")
    return reviewed


def _fix_after_a_conflicted_rebase(repo: Path) -> _Reviewed:
    reviewed = _reviewed_branch_change(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES})
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _RESOLVED_LINES})
    _commit_files(repo, "fix", {"fix.txt": "fix\n"})
    return reviewed


# --- a conflict that is not plain text, each beside a text conflict in app.txt ---


def _file_kept_over_its_deletion(repo: Path, doomed: str) -> _Reviewed:
    _seed_main(repo, {doomed: _BASE_LINES})
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES, doomed: _BRANCH_LINES})
    reviewed = _review(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES}, remove=(doomed,))
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _RESOLVED_LINES, doomed: _RESOLVED_LINES})
    return reviewed


def _kept_file_sorting_before_the_text_conflict(repo: Path) -> _Reviewed:
    return _file_kept_over_its_deletion(repo, "a-doomed.txt")


def _kept_file_sorting_after_the_text_conflict(repo: Path) -> _Reviewed:
    return _file_kept_over_its_deletion(repo, "z-doomed.txt")


def _binary_resolved_to_the_branch_side(repo: Path) -> _Reviewed:
    _seed_main(repo, {"image.bin": b"\x00base"})
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES, "image.bin": b"\x00branch"})
    reviewed = _review(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES, "image.bin": b"\x00main"})
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _RESOLVED_LINES, "image.bin": b"\x00branch"})
    return reviewed


def _point_symlink(repo: Path, target: str) -> None:
    link = repo / "link"
    link.unlink(missing_ok=True)
    link.symlink_to(target)


def _symlink_conflict(repo: Path) -> _Reviewed:
    _git_output(repo, "checkout", "-q", "main")
    _point_symlink(repo, "app.txt")
    _commit_files(repo, "add a symlink", {})
    _git_output(repo, "checkout", "-q", "-B", "feat", "main")
    _point_symlink(repo, "other.txt")
    _commit_branch_change(repo)
    reviewed = _review(repo)
    _git_output(repo, "checkout", "-q", "main")
    _point_symlink(repo, "elsewhere.txt")
    _commit_files(repo, "move main", {"app.txt": _MAIN_LINES})
    _git_output(repo, "checkout", "-q", "feat")
    _start_conflicted_sync(repo, "rebase", "main")
    _point_symlink(repo, "other.txt")
    _finish_conflicted_rebase(repo, {"app.txt": _RESOLVED_LINES})
    return reviewed


def _added_on_both_sides_with_other_text_and_mode(repo: Path) -> _Reviewed:
    (repo / "tool.sh").write_text("branch\n")
    (repo / "tool.sh").chmod(0o755)
    _commit_branch_change(repo)
    reviewed = _review(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES, "tool.sh": "main\n"})
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _RESOLVED_LINES, "tool.sh": "resolved\n"})
    return reviewed


def _split_directory(repo: Path) -> _Reviewed:
    _seed_main(repo, {"dir/a.txt": _BASE_LINES, "dir/b.txt": _numbered_lines({1: "other content"})})
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES, "dir/c.txt": "added by the branch\n"})
    reviewed = _review(repo)
    _git_output(repo, "checkout", "-q", "main")
    (repo / "x").mkdir()
    (repo / "y").mkdir()
    _git_output(repo, "mv", "dir/a.txt", "x/a.txt")
    _git_output(repo, "mv", "dir/b.txt", "y/b.txt")
    _commit_files(repo, "split dir", {"app.txt": _MAIN_LINES})
    _git_output(repo, "checkout", "-q", "feat")
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _RESOLVED_LINES})
    return reviewed


# --- settings that would otherwise change the verdict ---


def _union_merged_rebase(repo: Path) -> _Reviewed:
    """Run after a union setting is in place, so git's own rebase merges the overlapping edits without a conflict."""
    reviewed = _reviewed_branch_change(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES})
    _git_output(repo, "rebase", "-q", "main")
    return reviewed


def _union_from_gitattributes(repo: Path) -> _Reviewed:
    _seed_main(repo, {".gitattributes": "app.txt merge=union\n"})
    return _union_merged_rebase(repo)


def _union_from_core_attributes_file(repo: Path) -> _Reviewed:
    attributes_file = repo.parent / "global-attributes"
    attributes_file.write_text("app.txt merge=union\n")
    _git_output(repo, "config", "core.attributesFile", str(attributes_file))
    return _union_merged_rebase(repo)


def _union_from_merge_default(repo: Path) -> _Reviewed:
    _git_output(repo, "config", "merge.default", "union")
    return _union_merged_rebase(repo)


def _driver_named_text(repo: Path) -> _Reviewed:
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES, "other.txt": _numbered_lines({2: "branch line 2"})})
    reviewed = _review(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES})
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _MAIN_LINES})
    # The driver keeps the base side, which is what the branch now holds.
    _git_output(repo, "config", "merge.text.driver", "true")
    return reviewed


def _renormalized_line_endings(repo: Path) -> _Reviewed:
    _seed_main(repo, {"app.txt": _BASE_LINES.replace("\n", "\r\n")})
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES.replace("\n", "\r\n")})
    reviewed = _review(repo)
    _commit_on_main(repo, {"app.txt": _BASE_LINES})
    _rebase_into_conflict_and_resolve(repo, {"app.txt": _BRANCH_LINES})
    _git_output(repo, "config", "merge.renormalize", "true")
    _git_output(repo, "config", "core.autocrlf", "input")
    return reviewed


def _file_added_to_a_renamed_directory(repo: Path) -> _Reviewed:
    _seed_main(repo, {"dir/a.txt": _BASE_LINES, "dir/b.txt": _numbered_lines({1: "other content"})})
    _commit_files(repo, "branch change", {"dir/new.txt": "added by the branch\n"})
    reviewed = _review(repo)
    _git_output(repo, "checkout", "-q", "main")
    _git_output(repo, "mv", "dir", "moved")
    _commit_files(repo, "rename dir", {})
    _git_output(repo, "checkout", "-q", "feat")
    _git_output(repo, "config", "merge.directoryRenames", "true")
    _git_output(repo, "rebase", "-q", "main")
    assert (repo / "moved" / "new.txt").exists(), "control: git moved the added file without a conflict"
    return reviewed


def _file_renamed_differently_on_each_side(repo: Path) -> _Reviewed:
    _git_output(repo, "mv", "other.txt", "branch-name.txt")
    _commit_files(repo, "rename on the branch", {})
    reviewed = _review(repo)
    _git_output(repo, "checkout", "-q", "main")
    _git_output(repo, "mv", "other.txt", "main-name.txt")
    _commit_files(repo, "rename on main", {})
    _git_output(repo, "checkout", "-q", "feat")
    # Only git 2.50.0 or later can detect removal of the merge.renames pin, which older merge-ort ignores (unverified).
    _git_output(repo, "config", "merge.renames", "false")
    # The sync is built by hand, because a rebase hits a rename conflict where git ignores merge.renames.
    _git_output(repo, "checkout", "main", "--", "main-name.txt")
    both_names_tree = _git_output(repo, "write-tree")
    synced = _git_output(repo, "commit-tree", both_names_tree, "-p", "main", "-m", "synced with both names")
    _git_output(repo, "reset", "-q", "--hard", synced)
    return reviewed


def _edited_renames_under_a_low_rename_limit(repo: Path) -> _Reviewed:
    # Two renamed-and-edited files are more rename candidates than a limit of 1 lets git compare.
    contents = {name: _BASE_LINES.replace("line ", f"{name} line ") for name in ("first", "second")}
    _seed_main(repo, {f"{name}.txt": text for name, text in contents.items()})
    _commit_files(repo, "branch change", {
        f"{name}.txt": text.replace(f"{name} line 10\n", "branch line 10\n") for name, text in contents.items()
    })
    reviewed = _review(repo)
    _git_output(repo, "checkout", "-q", "main")
    for name in contents:
        _git_output(repo, "mv", f"{name}.txt", f"moved-{name}.txt")
    _commit_files(repo, "rename and edit on main", {
        f"moved-{name}.txt": text.replace(f"{name} line 2\n", "main line 2\n") for name, text in contents.items()
    })
    _git_output(repo, "checkout", "-q", "feat")
    _git_output(repo, "rebase", "-q", "main")
    assert "branch line 10\n" in (repo / "moved-first.txt").read_text(), "control: git followed the rename"
    _git_output(repo, "config", "merge.renameLimit", "1")
    return reviewed


def _run_lib(repo: Path, function_name: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", 'set -euo pipefail; . "$1"; shift; "$@"', "bash", str(_LIB), function_name, *args],
        cwd=repo, env=env, capture_output=True, text=True, check=False,
    )


def _compare(repo: Path, reviewed: _Reviewed, env: dict | None = None) -> tuple[str, str]:
    current_base = _git_output(repo, "merge-base", "main", "HEAD")
    current_commit = _git_output(repo, "rev-parse", "HEAD")
    result = _run_lib(
        repo, "_review_reuse_compare", reviewed.base, reviewed.commit, current_base, current_commit,
        *_DIFF_TREE_OPTIONS, env=env,
    )
    assert result.returncode == 0, result.stderr
    verdict, _, difference = result.stdout.partition("\n")
    return verdict, difference


def _verdict(repo: Path, reviewed: _Reviewed, env: dict | None = None) -> tuple[str, str]:
    added_work = _run_lib(
        repo, "_review_reuse_added_work", "feat", "refs/heads/main", reviewed.commit,
        _git_output(repo, "rev-parse", "HEAD"), env=env,
    )
    if added_work.returncode != 0:
        assert added_work.returncode == 1, added_work.stderr
        return added_work.stdout.rstrip("\n"), ""
    assert added_work.stdout == ""
    return _compare(repo, reviewed, env=env)


def _row(build: Callable[[Path], _Reviewed], expected: str, *difference_lines: str):
    return pytest.param(build, expected, difference_lines, id=build.__name__.lstrip("_"))


@pytest.mark.parametrize(
    ("build", "expected", "difference_lines"),
    [
        _row(_clean_rebase, "none"),
        _row(_clean_rebase_then_soft_squash, "none"),
        _row(_clean_merge_inside_hunk_context, "none"),
        _row(_rebase_after_squash_merged_parent, "none"),
        _row(
            _conflicted_rebase_with_hand_edits, "difference",
            "+resolved line 10", "+hand-edited line 2", "+added in the resolution",
        ),
        _row(_conflicted_merge_resolved, "difference", "-main line 10", "-branch line 10", "+resolved line 10"),
        _row(_conflict_resolved_to_the_branch_side, "difference", "-main line 10", " branch line 10", "+branch line 10"),
        _row(_conflict_in_a_file_marked_no_diff, "difference", "-main line 10", "+resolved line 10"),
        _row(_resolution_keeps_a_block_the_base_deleted, "difference", "+line 8", "+branch line 10", "+line 13"),
        _row(
            _retargeted_into_a_conflict_before_the_parent_landed, "difference",
            "+parent line 5", "+child line 6", "+parent line 9",
        ),
        _row(_hand_edit_in_a_clean_merge, _DIFFERS),
        _row(_retargeted_before_the_parent_landed, _DIFFERS),
        _row(_amend_after_a_clean_rebase, _ADDED_WORK),
        _row(_fix_after_a_conflicted_rebase, _ADDED_WORK),
        _row(_kept_file_sorting_before_the_text_conflict, _NOT_PLAIN_TEXT),
        _row(_kept_file_sorting_after_the_text_conflict, _NOT_PLAIN_TEXT),
        _row(_binary_resolved_to_the_branch_side, _NOT_PLAIN_TEXT),
        _row(_symlink_conflict, _NOT_PLAIN_TEXT),
        _row(_added_on_both_sides_with_other_text_and_mode, _NOT_PLAIN_TEXT),
        _row(_split_directory, _NOT_PLAIN_TEXT),
        # A union merge keeps both sides, so only the conflict markers are removed lines.
        _row(_union_from_gitattributes, "difference", "-=======", " main line 10", " branch line 10"),
        _row(_union_from_core_attributes_file, "difference", "-=======", " main line 10", " branch line 10"),
        _row(_union_from_merge_default, "difference", "-=======", " main line 10", " branch line 10"),
        _row(_driver_named_text, "difference", "-branch line 10"),
        _row(_renormalized_line_endings, "difference", "+branch line 10"),
        _row(_file_added_to_a_renamed_directory, _NOT_PLAIN_TEXT),
        _row(_file_renamed_differently_on_each_side, _NOT_PLAIN_TEXT),
        _row(_edited_renames_under_a_low_rename_limit, "none"),
    ],
)
def test_verdict_for_a_built_repository(tmp_path, build, expected, difference_lines):
    repo = _make_repo(tmp_path)
    reviewed = build(repo)

    verdict, difference = _verdict(repo, reviewed)

    assert verdict == expected
    if expected != "difference":
        assert difference == ""
    for line in difference_lines:
        assert line in difference.splitlines()


@pytest.mark.parametrize(
    "build",
    [
        _fix_dropped_by_a_rebase,
        _fix_resolved_away_by_a_merge,
        _amend_undone_by_a_rebase,
        _fix_fast_forwarded_from_another_branch_then_dropped,
    ],
    ids=lambda build: build.__name__.lstrip("_"),
)
def test_added_work_that_a_sync_undid_is_found_where_the_comparison_alone_sees_nothing(tmp_path, build):
    repo = _make_repo(tmp_path)
    reviewed = build(repo)

    assert _compare(repo, reviewed) == ("none", ""), "control: the comparison alone would skip the review"
    assert _verdict(repo, reviewed) == (_ADDED_WORK, "")


def test_the_second_comparison_leaves_out_a_reviewed_line_that_applied_cleanly(tmp_path):
    repo = _make_repo(tmp_path)
    _commit_files(repo, "branch change", {"app.txt": _numbered_lines({2: "branch line 2", 10: "branch line 10"})})
    reviewed = _review(repo)
    _commit_on_main(repo, {"app.txt": _MAIN_LINES})
    _start_conflicted_sync(repo, "merge", "main")
    _commit_files(repo, "merge main", {"app.txt": _numbered_lines({2: "branch line 2", 10: "resolved line 10"})})

    verdict, difference = _compare(repo, reviewed)

    assert verdict == "difference"
    _, second_comparison = difference.split(f"{_SECOND_COMPARISON_HEADING}\n")
    assert "+resolved line 10" in second_comparison.splitlines()
    assert "branch line" not in second_comparison


def test_a_configured_conflict_style_does_not_change_the_difference(tmp_path):
    repo = _make_repo(tmp_path)
    reviewed = _conflicted_merge_resolved(repo)
    without_setting = _compare(repo, reviewed)
    assert without_setting[0] == "difference", "control: the re-apply hits a conflict"
    _git_output(repo, "config", "merge.conflictStyle", "diff3")

    assert _compare(repo, reviewed) == without_setting


def test_a_missing_commit_given_to_the_comparison_reads_as_unchecked(tmp_path):
    repo = _make_repo(tmp_path)
    reviewed = _clean_rebase(repo)

    verdict, difference = _compare(repo, _Reviewed(commit="1" * 40, base=reviewed.base))

    assert (verdict, difference) == ("git could not check: git merge-tree failed", "")


@pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
def test_an_unwritable_object_directory_reads_as_unchecked(tmp_path):
    repo = _make_repo(tmp_path)
    reviewed = _conflicted_merge_resolved(repo)
    object_directories = [path for path in [repo / ".git" / "objects", *(repo / ".git" / "objects").rglob("*")] if path.is_dir()]
    for directory in object_directories:
        directory.chmod(0o555)
    try:
        verdict, difference = _compare(repo, reviewed)
    finally:
        for directory in object_directories:
            directory.chmod(0o755)

    assert (verdict, difference) == ("git could not check: git merge-tree failed", "")


def test_a_branch_with_no_reflog_reads_as_unchecked(tmp_path):
    repo = _make_repo(tmp_path)
    reviewed = _clean_rebase(repo)
    (repo / ".git" / "logs" / "refs" / "heads" / "feat").unlink()

    assert _verdict(repo, reviewed) == (
        "git could not check: the newest reflog entry of the branch is not the current commit", "",
    )


def test_a_reflog_that_dropped_the_reviewed_commit_gives_its_own_reason(tmp_path):
    repo = _make_repo(tmp_path)
    reviewed = _clean_rebase(repo)
    _git_output(repo, "reflog", "delete", "refs/heads/feat@{1}")

    assert _verdict(repo, reviewed) == ("the branch's reflog does not hold the reviewed commit", "")


@pytest.mark.parametrize(
    ("args_glob", "exit_status", "build", "expected"),
    [
        pytest.param("rev-list -g *", 128, _clean_rebase, "git could not check: the reflog listing failed", id="reflog-listing"),
        pytest.param(
            "merge-base *", 128, _clean_rebase,
            "git could not check: a reflog entry has no merge-base with the base", id="entry-merge-base",
        ),
        pytest.param(
            "rev-parse *^{tree}", 128, _clean_rebase,
            "git could not check: the current commit's tree lookup failed", id="tree-lookup",
        ),
        pytest.param(
            "*diff-tree *", 128, _conflicted_merge_resolved,
            "git could not check: git diff-tree failed", id="diff-tree",
        ),
        pytest.param(
            "*merge-tree *", 1, _clean_rebase,
            "git could not check: git merge-tree failed", id="merge-tree-exits-1-and-prints-nothing",
        ),
        pytest.param(
            "*merge-tree *-X ours *", 128, _conflicted_merge_resolved,
            "git could not check: git merge-tree -X ours gave no clean tree", id="base-side-merge-tree",
        ),
        pytest.param(
            "*merge-tree *-X ours *", 0, _conflicted_merge_resolved,
            "git could not check: git merge-tree -X ours gave no clean tree", id="base-side-merge-tree-prints-nothing",
        ),
    ],
)
def test_a_failed_git_call_reads_as_unchecked(tmp_path, args_glob, exit_status, build, expected):
    repo = _make_repo(tmp_path)
    reviewed = build(repo)
    shim_dir = _git_shim_that_fails_on_subcommand(tmp_path, args_glob, exit_status=exit_status)
    # Only the library runs under the shim, so the test's own git calls around it run normally.
    env = _env_with_shim_dir(shim_dir)

    assert _verdict(repo, reviewed, env=env) == (expected, "")
    assert _shim_match_count(shim_dir) == 1


def test_a_failed_second_diff_tree_reads_as_unchecked(tmp_path):
    repo = _make_repo(tmp_path)
    reviewed = _conflicted_merge_resolved(repo)
    shim_dir = _git_shim_that_fails_on_subcommand(tmp_path, "*diff-tree *", exit_status=128, fail_only_match_number=2)

    assert _verdict(repo, reviewed, env=_env_with_shim_dir(shim_dir)) == ("git could not check: git diff-tree failed", "")
    assert _shim_match_count(shim_dir) == 2


def test_the_merge_and_diff_calls_ignore_system_attributes(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path)
    reviewed = _conflicted_merge_resolved(repo)
    monkeypatch.delenv("GIT_ATTR_NOSYSTEM")
    shim_dir = tmp_path / "logging_git"
    shim_dir.mkdir()
    calls_log = shim_dir / "calls.log"
    (shim_dir / "git").write_text(
        "#!/usr/bin/env bash\n"
        'for argument in "$@"; do\n'
        "  case $argument in\n"
        f'    merge-tree | diff-tree) echo "$argument ${{GIT_ATTR_NOSYSTEM-unset}}" >> {shlex.quote(str(calls_log))} ;;\n'
        "  esac\n"
        "done\n"
        f'exec {shlex.quote(str(shutil.which("git")))} "$@"\n'
    )
    (shim_dir / "git").chmod(0o755)

    verdict, _difference = _compare(repo, reviewed, env=_env_with_shim_dir(shim_dir))

    assert verdict == "difference"
    assert calls_log.read_text().splitlines() == ["merge-tree 1", "merge-tree 1", "diff-tree 1", "diff-tree 1"]
