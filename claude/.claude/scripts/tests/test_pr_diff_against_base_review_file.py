"""Tests for the `REVIEW_FILE:` line of pr-diff-against-base.sh and the branch record behind it.

The verdicts of the library the script sources are in test_review_reuse_lib.py.
"""
from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from helpers import (
    CUMULATIVE_REVIEW_DIFF_DIR_NAME,
    CUMULATIVE_REVIEW_MARKER_DIR_NAME,
    CUMULATIVE_REVIEW_STATUS_LABEL,
    CUMULATIVE_REVIEW_SUBJECT_DIR_NAME,
    DIFF_FILE_LINE_PREFIX,
    REVIEW_FILE_LINE_PREFIX,
    REVIEW_SCOPE_LINE_PREFIX,
    SCRIPTS_DIR,
    head_sha,
    symlink_hooks_lib_chain,
)

from ._command_shim_helpers import (
    _git_shim_that_fails_on_subcommand,
    _make_gh_pr_view_shim,
    _shim_match_count,
)
from ._git_worktree_helpers import _make_repo_with_remote
from ._pr_diff_helpers import (
    _SCRIPT,
    _commit_files,
    _commit_on_main,
    _diff_file_announced_path,
    _env_with_shim_dir,
    _finish_conflicted_rebase,
    _git_output,
    _isolate_ambient_git_config,
    _land_on_main_and_rebase,
    _make_mv_shim,
    _numbered_lines,
    _repo_hash,
    _run_script,
    _squash_merge_parent,
    _stack_on_parent,
    _start_conflicted_sync,
)
from .conftest import _seed_session

_MARKER_SH = SCRIPTS_DIR / "marker.sh"
_SESSION_ID = "test-session-review-file"

_NO_RECORD = "this branch has no record of an earlier review pass"
_NO_CLEAN_MARKER = "no cumulative-review marker of this checkout holds the last pass's diff"
_MALFORMED_RECORD = "the branch's record is not three object ids"
_ATTRIBUTES_NOT_EMPTY = "the repository's info/attributes file is not empty"

_BRANCH_LINES = _numbered_lines({10: "branch line 10"})
_MAIN_LINES = _numbered_lines({10: "main line 10"})
_RESOLVED_LINES = _numbered_lines({10: "resolved line 10"})
# Line 8 and line 12 are context lines of the branch's hunk at line 10, so editing them changes the diff's marker value.
_BASE_EDIT_IN_CONTEXT = _numbered_lines({8: "main line 8"})


def _seed(session_id: str) -> None:
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    _seed_session(config_dir, session_id, config_dir=config_dir)


@pytest.fixture(autouse=True)
def _isolated_git_gh_and_session(tmp_path, monkeypatch):
    _isolate_ambient_git_config(monkeypatch, tmp_path)
    # The shim fails every gh call these tests make, so a test with no stack-base key gets the default branch as its base.
    _make_gh_pr_view_shim(tmp_path / "gh_shim")
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "gh_shim"), os.environ["PATH"]]))
    _seed(_SESSION_ID)


def _make_seeded_repo(tmp_path: Path) -> Path:
    repo, _bare = _make_repo_with_remote(tmp_path)
    _commit_files(repo, "seed", {"app.txt": _numbered_lines(), "other.txt": _numbered_lines()})
    _git_output(repo, "push", "-q", "origin", "main")
    return repo


def _make_branch_repo(tmp_path: Path) -> Path:
    repo = _make_seeded_repo(tmp_path)
    _git_output(repo, "checkout", "-q", "-b", "feat")
    _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES})
    return repo


def _pass(cwd: Path) -> subprocess.CompletedProcess:
    """One step 3 run of the script."""
    result = _run_script(cwd, dict(os.environ), record=True, diff_file=True)
    assert result.returncode == 0, result.stderr
    return result


def _write_clean_marker(repo: Path) -> None:
    written = subprocess.run(
        [str(_MARKER_SH), "write", "cumulative-review"], cwd=repo, capture_output=True, text=True, check=False,
    )
    assert written.returncode == 0, written.stderr


def _record_clean_review(repo: Path) -> str:
    _pass(repo)
    _write_clean_marker(repo)
    return head_sha(repo)


def _marker_status(repo: Path) -> str:
    status = subprocess.run([str(_MARKER_SH), "status"], cwd=repo, capture_output=True, text=True, check=False)
    assert status.returncode == 0, status.stderr
    label = f"  {CUMULATIVE_REVIEW_STATUS_LABEL}"
    (line,) = [line for line in status.stdout.splitlines() if line.startswith(label)]
    return line.removeprefix(label).split()[0]


def _push_base_change(repo: Path, files: dict[str, str]) -> None:
    _commit_on_main(repo, files)
    _git_output(repo, "push", "-q", "origin", "main")


def _move_base_and_rebase(repo: Path, files: dict[str, str]) -> None:
    _push_base_change(repo, files)
    _git_output(repo, "rebase", "-q", "origin/main")


def _conflict_the_base_and_resolve(repo: Path) -> None:
    _push_base_change(repo, {"app.txt": _MAIN_LINES})
    _start_conflicted_sync(repo, "rebase", "origin/main")
    _finish_conflicted_rebase(repo, {"app.txt": _RESOLVED_LINES})


def _drop_commit_by_landing_it_on_the_base(repo: Path, commit: str) -> None:
    _land_on_main_and_rebase(repo, commit)
    _git_output(repo, "push", "-q", "origin", "main")


def _stderr_values(stderr: str, prefix: str) -> list[str]:
    return [line.removeprefix(f"{prefix} ") for line in stderr.splitlines() if line.startswith(f"{prefix} ")]


def _review_file(result: subprocess.CompletedProcess) -> str:
    (value,) = _stderr_values(result.stderr, REVIEW_FILE_LINE_PREFIX)
    return value


def _review_scope(result: subprocess.CompletedProcess) -> str:
    (value,) = _stderr_values(result.stderr, REVIEW_SCOPE_LINE_PREFIX)
    return value


def _assert_whole_diff(result: subprocess.CompletedProcess, reason: str | None = None) -> None:
    """The whole diff, for `reason` when the script printed it and any reason when the library did."""
    assert _review_file(result) == _diff_file_announced_path(result.stderr)
    if reason is None:
        assert _review_scope(result).startswith("the whole diff, because ")
    else:
        assert _review_scope(result) == f"the whole diff, because {reason}"


def _assert_none(result: subprocess.CompletedProcess, reviewed_commit: str) -> None:
    assert _review_file(result) == "none"
    assert _review_scope(result) == (
        f"none, the branch is the change reviewed at {reviewed_commit} re-applied to the current base"
    )


def _record_path(repo: Path, branch: str = "feat") -> Path:
    config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
    branch_hash = hashlib.sha256(branch.encode()).hexdigest()
    return config_dir / CUMULATIVE_REVIEW_SUBJECT_DIR_NAME / f"{_repo_hash(repo)}.{branch_hash}"


def _record_lines(repo: Path, branch: str = "feat") -> list[str]:
    return _record_path(repo, branch).read_text().splitlines()


def _env_with_failing_mv(tmp_path: Path, fail_when_path_contains: str) -> dict[str, str]:
    return _env_with_shim_dir(_make_mv_shim(tmp_path, fail_when_path_contains))


class TestNothingToReview:
    def test_a_moved_base_gives_none_however_often_it_moves(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        reviewed = _record_clean_review(repo)
        marker = Path(os.environ["CLAUDE_CONFIG_DIR"]) / CUMULATIVE_REVIEW_MARKER_DIR_NAME / f"{_repo_hash(repo)}.{_SESSION_ID}"
        record = [marker.read_text().rstrip("\n"), reviewed, _git_output(repo, "merge-base", "origin/main", "HEAD")]
        assert _record_lines(repo) == record

        _move_base_and_rebase(repo, {"app.txt": _BASE_EDIT_IN_CONTEXT})
        assert _marker_status(repo) == "historical", "control: the marker alone no longer covers the branch"
        first = _pass(repo)

        _assert_none(first, reviewed)
        assert first.stderr.splitlines()[-2].startswith(REVIEW_SCOPE_LINE_PREFIX)
        assert first.stderr.splitlines()[-1] == f"{REVIEW_FILE_LINE_PREFIX} none"
        assert _record_lines(repo) == record, "the earlier review's record stays"

        _move_base_and_rebase(repo, {"app.txt": _numbered_lines({8: "main line 8", 12: "main line 12"})})
        _assert_none(_pass(repo), reviewed)

    def test_a_second_session_gets_none_after_the_first_deactivates(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        reviewed = _record_clean_review(repo)
        deactivated = subprocess.run(
            [str(_MARKER_SH), "deactivate", "ready-for-review"], cwd=repo, capture_output=True, text=True, check=False,
        )
        assert deactivated.returncode == 0, deactivated.stderr
        _seed("test-session-second")
        _move_base_and_rebase(repo, {"app.txt": _BASE_EDIT_IN_CONTEXT})

        _assert_none(_pass(repo), reviewed)

    def test_a_squash_merged_stack_parent_whose_line_the_branch_edits_gives_none(self, tmp_path):
        """The record's merge-base is the parent's tip, which the branch's own merge-base with main is not."""
        repo = _make_seeded_repo(tmp_path)
        _stack_on_parent(repo)
        _git_output(repo, "push", "-q", "origin", "parent")
        _commit_files(repo, "edit the parent's line", {"parent.txt": "edited by the branch\n"})
        _git_output(repo, "config", "branch.feat.gh-merge-base", "parent")
        reviewed = _record_clean_review(repo)

        _squash_merge_parent(repo)
        _git_output(repo, "push", "-q", "origin", "main")
        _git_output(repo, "rebase", "-q", "--onto", "origin/main", "parent")
        _git_output(repo, "config", "--unset", "branch.feat.gh-merge-base")

        _assert_none(_pass(repo), reviewed)

    def test_a_rebase_onto_a_moved_stack_parent_gives_none(self, tmp_path):
        """Added work is judged against the stack parent, not the default branch."""
        repo = _make_seeded_repo(tmp_path)
        _stack_on_parent(repo)
        _git_output(repo, "push", "-q", "origin", "parent")
        _commit_files(repo, "branch change", {"app.txt": _BRANCH_LINES})
        _git_output(repo, "config", "branch.feat.gh-merge-base", "parent")
        reviewed = _record_clean_review(repo)

        _git_output(repo, "checkout", "-q", "parent")
        _commit_files(repo, "move the parent", {"app.txt": _BASE_EDIT_IN_CONTEXT})
        _git_output(repo, "push", "-q", "origin", "parent")
        _git_output(repo, "checkout", "-q", "feat")
        _git_output(repo, "rebase", "-q", "origin/parent")

        _assert_none(_pass(repo), reviewed)


class TestDifferenceFile:
    def test_a_conflicted_rebase_reviews_only_the_resolution(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GIT_DEFAULT_HASH", "sha256")
        repo = _make_branch_repo(tmp_path)
        _commit_files(repo, "unrelated change", {"other.txt": _numbered_lines({18: "unrelated PR line"})})
        reviewed = _record_clean_review(repo)
        assert len(reviewed) == 64, "control: the repository uses SHA-256 ids"
        _git_output(repo, "config", "diff.external", "false")
        _conflict_the_base_and_resolve(repo)
        subdirectory = repo / "subdirectory"
        subdirectory.mkdir()

        result = _pass(subdirectory)

        whole_diff_path = Path(_diff_file_announced_path(result.stderr))
        difference_path = Path(_review_file(result))
        assert difference_path == whole_diff_path.with_name(f"{whole_diff_path.name}.difference")
        # The file holds source text, so only its owner may read it.
        assert stat.S_IMODE(difference_path.stat().st_mode) == 0o600
        assert "unrelated PR line" in whole_diff_path.read_text()
        difference = difference_path.read_text()
        assert difference.startswith(
            "How this branch differs from the change the last clean review pass covered, "
            "re-applied to the current base.\n"
        )
        for line in ("-main line 10", "-branch line 10"):
            assert line in difference.splitlines()
        assert difference.splitlines().count("+resolved line 10") == 2, "each comparison shows the resolution"
        assert "unrelated PR line" not in difference
        assert _review_scope(result) == (
            f"only the difference from the change reviewed at {reviewed} re-applied to the current base"
        )

        _write_clean_marker(repo)
        assert _marker_status(repo) == "live"
        resolution_reviewed = head_sha(repo)
        _move_base_and_rebase(repo, {"app.txt": _numbered_lines({8: "main line 8", 10: "main line 10"})})
        _assert_none(_pass(repo), resolution_reviewed)


class TestWholeDiff:
    def test_a_branch_with_no_record(self, tmp_path):
        _assert_whole_diff(_pass(_make_branch_repo(tmp_path)), _NO_RECORD)

    def test_a_detached_head(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _git_output(repo, "checkout", "-q", "--detach")

        _assert_whole_diff(_pass(repo), "HEAD is detached")

    def test_a_value_only_another_checkouts_marker_holds(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _pass(repo)
        other_checkout = tmp_path / "other-checkout"
        _git_output(repo, "worktree", "add", "-q", "-b", "same-change", str(other_checkout), "feat")
        _record_clean_review(other_checkout)

        _assert_whole_diff(_pass(repo), _NO_CLEAN_MARKER)

    def test_a_comparison_git_cannot_make_replaces_the_record(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _move_base_and_rebase(repo, {"app.txt": _BASE_EDIT_IN_CONTEXT})
        shim_dir = _git_shim_that_fails_on_subcommand(tmp_path, "*merge-tree *", exit_status=128)

        result = _run_script(repo, _env_with_shim_dir(shim_dir), record=True, diff_file=True)

        assert result.returncode == 0, result.stderr
        assert _shim_match_count(shim_dir) == 1
        _assert_whole_diff(result)
        assert _record_lines(repo)[1] == head_sha(repo)

    def test_a_latest_pass_that_never_ended_clean(self, tmp_path):
        """The older clean review's marker remains."""
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        fix = _commit_files(repo, "fix", {"fix.txt": "fix\n"})
        _pass(repo)
        _drop_commit_by_landing_it_on_the_base(repo, fix)

        _assert_whole_diff(_pass(repo), _NO_CLEAN_MARKER)

    def test_a_latest_pass_whose_marker_the_session_overwrote_on_another_branch(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _seed("test-session-later")
        fix = _commit_files(repo, "fix", {"fix.txt": "fix\n"})
        _record_clean_review(repo)
        _git_output(repo, "checkout", "-q", "-b", "unrelated-branch", "main")
        _commit_files(repo, "unrelated", {"unrelated.txt": "unrelated\n"})
        _record_clean_review(repo)
        _git_output(repo, "checkout", "-q", "feat")
        _drop_commit_by_landing_it_on_the_base(repo, fix)

        _assert_whole_diff(_pass(repo), _NO_CLEAN_MARKER)

    @pytest.mark.parametrize("bad_line", [0, 1], ids=["value", "commit-id"])
    def test_a_record_line_that_is_not_hex(self, tmp_path, bad_line):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        lines = _record_lines(repo)
        lines[bad_line] = "a[$(false)]"
        _record_path(repo).write_text("".join(f"{line}\n" for line in lines))

        _assert_whole_diff(_pass(repo), _MALFORMED_RECORD)

    def test_a_non_empty_info_attributes_seen_from_a_subdirectory(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _move_base_and_rebase(repo, {"app.txt": _BASE_EDIT_IN_CONTEXT})
        (repo / ".git" / "info" / "attributes").write_text("app.txt merge=union\n")
        subdirectory = repo / "subdirectory"
        subdirectory.mkdir()

        _assert_whole_diff(_pass(subdirectory), _ATTRIBUTES_NOT_EMPTY)

    def test_a_non_empty_info_attributes_seen_from_a_linked_worktree(self, tmp_path):
        repo = _make_seeded_repo(tmp_path)
        worktree = tmp_path / "linked"
        _git_output(repo, "worktree", "add", "-q", "-b", "feat", str(worktree), "main")
        _commit_files(worktree, "branch change", {"app.txt": _BRANCH_LINES})
        _record_clean_review(worktree)
        _commit_files(repo, "move main", {"app.txt": _BASE_EDIT_IN_CONTEXT})
        _git_output(repo, "push", "-q", "origin", "main")
        _git_output(worktree, "rebase", "-q", "origin/main")
        (repo / ".git" / "info" / "attributes").write_text("app.txt merge=union\n")

        _assert_whole_diff(_pass(worktree), _ATTRIBUTES_NOT_EMPTY)

    def test_a_merged_commit_that_is_only_on_the_local_base_branch(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        reviewed = _record_clean_review(repo)
        _git_output(repo, "checkout", "-q", "main")
        _commit_files(repo, "not pushed", {"local-only.txt": "local only\n"})
        _git_output(repo, "checkout", "-q", "feat")
        _git_output(repo, "merge", "-q", "--no-edit", "main")
        reviewed_record = _record_path(repo).read_bytes()

        _assert_whole_diff(_pass(repo))

        # That pass replaced the record, so put the reviewed one back to ask about the same branch again.
        _record_path(repo).write_bytes(reviewed_record)
        _git_output(repo, "push", "-q", "origin", "main")
        _assert_none(_pass(repo), reviewed)

    def test_a_merged_local_base_commit_that_a_later_rebase_dropped(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _git_output(repo, "checkout", "-q", "main")
        _commit_files(repo, "not pushed", {"local-only.txt": "local only\n"})
        _git_output(repo, "checkout", "-q", "feat")
        _git_output(repo, "merge", "-q", "--no-edit", "main")
        _git_output(repo, "checkout", "-q", "-b", "moved-main", "origin/main")
        _commit_files(repo, "move main", {"app.txt": _BASE_EDIT_IN_CONTEXT})
        _git_output(repo, "push", "-q", "origin", "moved-main:main")
        _git_output(repo, "checkout", "-q", "feat")
        _git_output(repo, "rebase", "-q", "--onto", "origin/main", "main")

        _assert_whole_diff(_pass(repo))

    def test_a_fix_committed_before_a_conflicted_rebase(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _commit_files(repo, "fix", {"fix.txt": "fix\n"})
        _conflict_the_base_and_resolve(repo)

        _assert_whole_diff(_pass(repo))

    def test_a_difference_file_that_cannot_be_written(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _conflict_the_base_and_resolve(repo)

        result = _run_script(repo, _env_with_failing_mv(tmp_path, ".difference"), record=True, diff_file=True)

        assert result.returncode == 0, result.stderr
        _assert_whole_diff(result, "the difference file could not be written")
        diff_dir = Path(_diff_file_announced_path(result.stderr)).parent
        assert [path.name for path in diff_dir.iterdir() if path.name.startswith(".")] == []

    def test_a_library_that_is_not_installed(self, tmp_path):
        """A per-file stow layout links the script and not the library until ./install.sh runs again."""
        repo = _make_branch_repo(tmp_path)
        install = tmp_path / "install"
        (install / "scripts").mkdir(parents=True)
        (install / "hooks").mkdir()
        (install / "scripts" / _SCRIPT.name).symlink_to(_SCRIPT.resolve())
        symlink_hooks_lib_chain(install / "hooks")

        result = subprocess.run(
            [str(install / "scripts" / _SCRIPT.name), "--record", "--diff-file"],
            cwd=repo, capture_output=True, text=True, check=False,
        )

        assert result.returncode == 0, result.stderr
        _assert_whole_diff(result, "_review-reuse-lib.sh could not be sourced (claude-config's ./install.sh links it)")


class TestBranchRecord:
    def test_the_record_names_the_diffed_commit_when_a_commit_lands_during_the_run(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        diffed_commit = head_sha(repo)
        shim_dir = tmp_path / "committing_git"
        shim_dir.mkdir()
        committed_flag = shlex.quote(str(shim_dir / "committed"))
        real_git = shlex.quote(shutil.which("git"))
        (shim_dir / "git").write_text(
            "#!/usr/bin/env bash\n"
            f'if [[ " $* " == *" diff-tree "* && ! -e {committed_flag} ]]; then\n'
            f"  : > {committed_flag}\n"
            "  echo 'during the run' > during-run.txt\n"
            f"  {real_git} add during-run.txt\n"
            f'  {real_git} commit -q -m "during the run"\n'
            "fi\n"
            f'exec {real_git} "$@"\n'
        )
        (shim_dir / "git").chmod(0o755)

        result = _run_script(repo, _env_with_shim_dir(shim_dir), record=True, diff_file=True)

        assert result.returncode == 0, result.stderr
        assert head_sha(repo) != diffed_commit, "control: the shim committed during the run"
        assert "during-run.txt" in _git_output(repo, "ls-tree", "--name-only", "HEAD").splitlines()
        assert "during-run.txt" not in result.stdout
        assert _record_lines(repo)[1] == diffed_commit

    def test_record_alone_replaces_the_record(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        fix = _commit_files(repo, "fix", {"fix.txt": "fix\n"})

        result = _run_script(repo, dict(os.environ), record=True)

        assert result.returncode == 0, result.stderr
        assert _record_lines(repo)[1] == fix

    def test_a_value_another_review_already_marked_removes_the_record(self, tmp_path):
        """The marker may come from a review of another commit, which a record here would vouch for."""
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        twin_lines = _numbered_lines({10: "twin line 10"})
        _seed("test-session-twin")
        _git_output(repo, "checkout", "-q", "-b", "twin", "main")
        _commit_files(repo, "twin change", {"app.txt": twin_lines})
        _record_clean_review(repo)
        _git_output(repo, "checkout", "-q", "feat")
        _commit_files(repo, "take the twin's change", {"app.txt": twin_lines})

        _pass(repo)

        assert not _record_path(repo).exists()
        _move_base_and_rebase(repo, {"app.txt": _BASE_EDIT_IN_CONTEXT})
        _assert_whole_diff(_pass(repo), _NO_RECORD)

    def test_a_failed_write_of_the_new_record_leaves_no_older_one(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _commit_files(repo, "fix", {"fix.txt": "fix\n"})
        branch_hash = hashlib.sha256(b"feat").hexdigest()

        result = _run_script(repo, _env_with_failing_mv(tmp_path, branch_hash), record=True, diff_file=True)

        assert result.returncode == 0, result.stderr
        assert _review_file(result) == _diff_file_announced_path(result.stderr)
        assert "could not write the branch record" in result.stderr
        assert not _record_path(repo).exists()
        assert [path.name for path in _record_path(repo).parent.iterdir() if path.name.startswith(".")] == []
        _assert_whole_diff(_pass(repo), _NO_RECORD)


class TestNoReviewFileLine:
    def test_an_empty_diff(self, tmp_path):
        repo = _make_seeded_repo(tmp_path)

        result = _pass(repo)

        assert _stderr_values(result.stderr, REVIEW_FILE_LINE_PREFIX) == []
        assert not _record_path(repo, "main").exists()

    def test_an_empty_diff_leaves_the_branch_record_unchanged(self, tmp_path):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        record = _record_path(repo).read_bytes()
        _git_output(repo, "revert", "--no-edit", "HEAD")

        result = _pass(repo)

        assert result.stdout == "\n", "control: the diff is empty"
        assert _stderr_values(result.stderr, REVIEW_FILE_LINE_PREFIX) == []
        assert _record_path(repo).read_bytes() == record

    def test_a_diff_file_that_was_not_written(self, tmp_path):
        repo = _make_branch_repo(tmp_path)

        result = _run_script(
            repo, _env_with_failing_mv(tmp_path, CUMULATIVE_REVIEW_DIFF_DIR_NAME), record=True, diff_file=True,
        )

        assert result.returncode == 0, result.stderr
        assert _stderr_values(result.stderr, DIFF_FILE_LINE_PREFIX) == []
        assert _stderr_values(result.stderr, REVIEW_FILE_LINE_PREFIX) == []

    @pytest.mark.parametrize("flags", [{"record": True}, {"diff_file": True}], ids=["record", "diff-file"])
    def test_either_flag_alone(self, tmp_path, flags):
        repo = _make_branch_repo(tmp_path)
        _record_clean_review(repo)
        _move_base_and_rebase(repo, {"app.txt": _BASE_EDIT_IN_CONTEXT})

        result = _run_script(repo, dict(os.environ), **flags)

        assert result.returncode == 0, result.stderr
        assert _stderr_values(result.stderr, REVIEW_FILE_LINE_PREFIX) == []
        assert _stderr_values(result.stderr, REVIEW_SCOPE_LINE_PREFIX) == []
