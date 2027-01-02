"""Tests for the git lookups behind select-tests.py's changed set and repo file list.

compute_changed_paths and list_repo_files are tested against throwaway git repos (via
_init_repo/_commit/_make_repo_with_remote), since the real git plumbing can't be faked without losing
the thing under test.
"""
from __future__ import annotations

import subprocess

import pytest

from ._git_worktree_helpers import _commit, _init_repo, _make_repo_with_remote
from ._select_tests_helpers import _CHECKS, _FakeCompletedProcess, _mod, _run_with_outcome
from ._tree_helpers import _write_tree


class TestComputeChangedPathsGitSmoke:
    """Exercises the real git codepath against throwaway fixture repos
    (not a local-only stand-in for merge-base(HEAD, origin/main))."""

    def test_committed_diff_against_merge_base_is_included(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=local, check=True)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        (hooks_dir / "new-hook.sh").write_text("#!/usr/bin/env bash\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/new-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/new-hook.sh" in changed

    def test_modified_tracked_file_is_included(self, tmp_path):
        """An uncommitted modification to an already-tracked, already-pushed
        file must appear in the changed-set. This exercises `git diff
        --name-only HEAD`'s tracked-modification path, the sibling case to
        `test_working_tree_dirty_file_is_included`'s untracked-file path."""
        local, _bare = _make_repo_with_remote(tmp_path)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        tracked_file = hooks_dir / "existing-hook.sh"
        tracked_file.write_text("#!/usr/bin/env bash\necho original\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/existing-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)

        tracked_file.write_text("#!/usr/bin/env bash\necho modified\n")

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/existing-hook.sh" in changed

    def test_working_tree_dirty_file_is_included(self, tmp_path):
        """An uncommitted (here: untracked) file must show up in the
        computed changed-set even with no committed divergence from
        origin/main at all -- this is the half that makes the tool useful
        pre-commit."""
        local, _bare = _make_repo_with_remote(tmp_path)
        scripts_dir = local / "claude" / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "new-script.py").write_text("")

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/scripts/new-script.py" in changed

    def test_deleted_tracked_file_is_included(self, tmp_path):
        """A deleted-but-committed-then-deleted-again path must still show
        up in the computed changed-set. `git diff --name-only` reports
        deletions the same way it reports modifications."""
        local, _bare = _make_repo_with_remote(tmp_path)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        tracked_file = hooks_dir / "removed-hook.sh"
        tracked_file.write_text("#!/usr/bin/env bash\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/removed-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)

        tracked_file.unlink()

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/removed-hook.sh" in changed

    def test_gitignored_trash_path_excluded_from_changed_set(self, tmp_path):
        """Regression test for the `claude-skills/skills/.trash/` .gitignore
        line: an untracked file there must not resurface in the changed-set
        on every unrelated change.

        The fixture hand-copies the production .gitignore line, so an edit
        to the real line will not fail this test.

        git honors an uncommitted, untracked .gitignore already present in
        the working tree, so the fixture file is never staged or committed.
        """
        local, _bare = _make_repo_with_remote(tmp_path)
        (local / ".gitignore").write_text("claude-skills/skills/.trash/\n")
        trash_dir = local / "claude-skills" / "skills" / ".trash"
        trash_dir.mkdir(parents=True)
        (trash_dir / "deleted-skill.md").write_text("")

        changed = _mod.compute_changed_paths(local)

        assert "claude-skills/skills/.trash/deleted-skill.md" not in changed

    @pytest.mark.parametrize("committed", [True, False], ids=["committed", "staged"])
    def test_a_renamed_file_contributes_its_old_and_new_paths(self, tmp_path, committed):
        local, _bare = _make_repo_with_remote(tmp_path)
        _write_tree(local, {"old-name.sh": "#!/usr/bin/env bash\necho unchanged\n"})
        subprocess.run(["git", "add", "old-name.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add script"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)
        subprocess.run(["git", "mv", "old-name.sh", "new-name.sh"], cwd=local, check=True)
        if committed:
            subprocess.run(["git", "commit", "-q", "-m", "rename script"], cwd=local, check=True)

        assert _mod.compute_changed_paths(local) == ["new-name.sh", "old-name.sh"]

    def test_a_non_ascii_changed_path_matches_no_test_and_is_left_to_ci(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        subprocess.run(["git", "config", "core.quotePath", "true"], cwd=local, check=True)
        test_file = "claude/.claude/scripts/tests/test_marker.py"
        _write_tree(local, {test_file: ""})
        subprocess.run(["git", "add", test_file], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add test"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)
        _write_tree(local, {"claude/.claude/scripts/é/marker.sh": ""})

        changed = _mod.compute_changed_paths(local)
        result = _mod.select_pytest_targets(changed, repo_files=_mod.list_repo_files(local), repo_root=local)

        assert len(changed) == 1
        assert result.target_paths == _CHECKS
        assert result.left_to_ci == tuple(changed)

    def test_merge_base_lookup_failure_raises_for_caller_to_handle(self, tmp_path):
        """No origin remote configured at all (so origin/main can't
        resolve) plus a detached HEAD -- compute_changed_paths must raise
        rather than silently produce a bad selection or crash."""
        local = tmp_path / "detached-no-origin"
        _init_repo(local)
        _commit(local, "init")
        subprocess.run(["git", "checkout", "-q", "--detach", "HEAD"], cwd=local, check=True)

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(local)


class TestListRepoFiles:
    def test_lists_tracked_and_untracked_files_and_drops_ignored_and_deleted_ones(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        _write_tree(local, {".gitignore": "ignored.py\n", "tracked.py": "", "removed.py": ""})
        subprocess.run(["git", "add", ".gitignore", "tracked.py", "removed.py"], cwd=local, check=True)
        _write_tree(local, {"untracked.py": "", "ignored.py": ""})
        (local / "removed.py").unlink()

        listed = _mod.list_repo_files(local)

        assert {"tracked.py", "untracked.py"} <= set(listed)
        assert not {"ignored.py", "removed.py"} & set(listed)

    def test_git_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            return _FakeCompletedProcess(returncode=1)

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.list_repo_files(tmp_path, run=fake_run)


class TestRunGitFailureModes:
    @pytest.mark.parametrize(
        ("outcome", "cause"),
        [
            pytest.param(
                _FakeCompletedProcess(returncode=128, stderr="fatal: bad object HEAD\n"),
                "fatal: bad object HEAD", id="git-stderr",
            ),
            pytest.param(_FakeCompletedProcess(returncode=1), "git exited 1", id="empty-stderr"),
            pytest.param(OSError("git executable not found"), "git executable not found", id="oserror"),
            pytest.param(
                subprocess.TimeoutExpired(cmd="git", timeout=15.0), "git timed out after 15s", id="timeout",
            ),
        ],
    )
    def test_a_failed_call_raises_with_the_lookup_and_its_cause(self, tmp_path, outcome, cause):
        with pytest.raises(_mod.GitDiffUnavailable) as raised:
            _mod._run_git(["status"], failure="lookup failed", cwd=tmp_path, run=_run_with_outcome(outcome))

        assert str(raised.value) == f"lookup failed: {cause}"


class TestComputeChangedPathsFailureModes:
    """compute_changed_paths' GitDiffUnavailable branches for the dirty-diff
    and untracked-list calls, exercised via the run= DI seam —
    TestComputeChangedPathsGitSmoke's real-git fixtures cover only the
    merge-base-lookup failure, not these two."""

    def test_dirty_diff_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            if "merge-base" in cmd:
                return _FakeCompletedProcess(stdout="deadbeef\n")
            if "diff" in cmd and "HEAD" in cmd:
                return _FakeCompletedProcess(returncode=1, stderr="fatal: bad object HEAD\n")
            return _FakeCompletedProcess(stdout="")

        with pytest.raises(_mod.GitDiffUnavailable, match="git diff against HEAD failed: fatal: bad object HEAD"):
            _mod.compute_changed_paths(tmp_path, run=fake_run)

    def test_untracked_list_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            if "merge-base" in cmd:
                return _FakeCompletedProcess(stdout="deadbeef\n")
            if "ls-files" in cmd:
                return _FakeCompletedProcess(returncode=1)
            return _FakeCompletedProcess(stdout="")

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(tmp_path, run=fake_run)
