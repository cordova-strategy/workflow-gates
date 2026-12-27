"""What `scope._resolve_project_scope` caches, passes on or refuses under --this-repo."""
import argparse
import os
from collections import Counter

import pytest
from helpers import stub_git_worktree_listing, worktree_porcelain
from transcript_analysis import scope, session_scan

from ._worktree_admission_helpers import (
    _WORKTREES_INFIX,
    _branches_read,
    _this_repo_args,
    _write_session_dirs,
)
from .conftest import _asst, _write_subagent_jsonl


class TestThisRepoAdmitsUnlistedWorktreeDirs:
    def test_one_args_reused_across_per_root_calls_reads_each_roots_unlisted_dir(self, tmp_path):
        root_a = tmp_path / "acct-a"
        root_b = tmp_path / "acct-b"
        _write_session_dirs(root_a, "-repo-main")
        _write_session_dirs(root_b, "-repo-main--claude-worktrees-gone")
        args = _this_repo_args(["-repo-main"])

        sessions_a, label_a = scope._resolve_project_scope(args, "pr-cost", roots=[root_a])
        sessions_b, label_b = scope._resolve_project_scope(args, "pr-cost", roots=[root_b])

        assert _branches_read(sessions_a) == ["-repo-main"]
        assert label_a == "this repo (1 project dirs: 1 live, 0 unlisted)"
        assert _branches_read(sessions_b) == ["-repo-main--claude-worktrees-gone"]
        assert label_b == "this repo (1 project dirs: 0 live, 1 unlisted)"

    def test_unseeded_args_reused_across_per_root_calls_cache_only_the_live_slugs(self, tmp_path, monkeypatch):
        root_a = tmp_path / "acct-a"
        root_b = tmp_path / "acct-b"
        _write_session_dirs(root_a, "-home-user-unrelated")
        _write_session_dirs(root_b, "-repo-main--claude-worktrees-gone")
        stub_git_worktree_listing(
            monkeypatch,
            worktree_porcelain("/repo/main", "/repo/main/.claude/worktrees/live"),
            "/repo/main",
            "/repo/main",
        )
        args = argparse.Namespace(this_repo=True, projects="*")

        scope._resolve_project_scope(args, "pr-cost", roots=[root_a])
        slugs_after_first_call = list(args._this_repo_slugs)
        sessions_b, label_b = scope._resolve_project_scope(args, "pr-cost", roots=[root_b])

        assert slugs_after_first_call == ["-repo-main", "-repo-main--claude-worktrees-live"]
        assert _branches_read(sessions_b) == ["-repo-main--claude-worktrees-gone"]
        assert label_b == "this repo (1 project dirs: 0 live, 1 unlisted)"

    @pytest.mark.parametrize(
        ("porcelain", "cwd", "toplevel", "dirs_on_root", "expected_read", "expected_label"),
        [
            pytest.param(
                worktree_porcelain("/repo/main", "/repo/main/.claude/worktrees/live"),
                "/repo/main/.claude/worktrees/live",
                "/repo/main/.claude/worktrees/live",
                [
                    "-repo-main", "-repo-main--claude-worktrees-live", "-repo-main--claude-worktrees-gone",
                    "-home-user-unrelated",
                ],
                ["-repo-main", "-repo-main--claude-worktrees-gone", "-repo-main--claude-worktrees-live"],
                "this repo (3 project dirs: 2 live, 1 unlisted)",
                id="linked-cwd",
            ),
            pytest.param(
                # Hand-written: worktree_porcelain prints HEAD and branch lines, which a bare entry does not carry.
                "worktree /srv/app.git\nbare\n\nworktree /srv/wt/live\nHEAD 0000\nbranch refs/heads/x\n",
                "/srv/wt/live",
                "/srv/wt/live",
                ["-srv-app-git--claude-worktrees-gone", "-srv-wt-live--claude-worktrees-x"],
                ["-srv-app-git--claude-worktrees-gone"],
                "this repo (1 project dirs: 0 live, 1 unlisted)",
                id="bare-first",
            ),
            pytest.param(
                worktree_porcelain("/repo/main", "/elsewhere/wt"),
                "/elsewhere/wt",
                "/elsewhere/wt",
                ["-elsewhere-wt--claude-worktrees-gone", "-repo-main--claude-worktrees-gone"],
                ["-repo-main--claude-worktrees-gone"],
                "this repo (1 project dirs: 0 live, 1 unlisted)",
                id="main-slug-sorts-after-linked-slug",
            ),
        ],
    )
    def test_unseeded_scope_takes_the_prefix_from_the_first_listed_worktree(
        self, tmp_path, monkeypatch, porcelain, cwd, toplevel, dirs_on_root, expected_read, expected_label,
    ):
        root = tmp_path / "projects"
        _write_session_dirs(root, *dirs_on_root)
        stub_git_worktree_listing(monkeypatch, porcelain, cwd, toplevel)
        args = argparse.Namespace(this_repo=True, projects="*")

        sessions, label = scope._resolve_project_scope(args, "buckets", roots=[root])

        assert _branches_read(sessions) == expected_read
        assert label == expected_label


class TestThisRepoRootsAndSubagents:
    @pytest.mark.parametrize("include_subagents", [True, False])
    def test_include_subagents_reaches_live_and_unlisted_directories(self, tmp_path, include_subagents):
        root = tmp_path / "projects"
        names = ("-repo-main", "-repo-main--claude-worktrees-gone")
        _write_session_dirs(root, *names)
        for name in names:
            _write_subagent_jsonl(root / name, "s", "agent", [_asst("claude-haiku-4-5", sidechain=True)])

        sessions, _label = scope._resolve_project_scope(
            _this_repo_args(["-repo-main"]), "pr-cost", include_subagents=include_subagents, roots=[root],
        )

        dir_names_with_subagent_records = {
            jsonl.parent.name for jsonl, records in sessions if any(record["isSidechain"] for record in records)
        }
        assert dir_names_with_subagent_records == (set(names) if include_subagents else set())

    def test_a_missing_root_yields_nothing_without_raising(self, tmp_path):
        sessions, label = scope._resolve_project_scope(
            _this_repo_args(["-repo-main"]), "pr-cost", roots=[tmp_path / "absent"],
        )

        assert list(sessions) == []
        assert label == "this repo (0 project dirs: 0 live, 0 unlisted)"

    @pytest.fixture
    def readable_and_sealed_roots(self, tmp_path):
        readable_root = tmp_path / "acct-a"
        _write_session_dirs(readable_root, "-repo-main", "-repo-main--claude-worktrees-gone")
        sealed_root = tmp_path / "acct-b"
        sealed_root.mkdir()
        os.chmod(sealed_root, 0o000)
        try:
            yield readable_root, sealed_root
        finally:
            os.chmod(sealed_root, 0o755)  # restore before tmp_path teardown

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_an_unreadable_root_is_skipped_without_crash_or_path_leak(self, readable_and_sealed_roots, capsys):
        readable_root, sealed_root = readable_and_sealed_roots

        sessions, label = scope._resolve_project_scope(
            _this_repo_args(["-repo-main"]), "pr-cost", roots=[readable_root, sealed_root],
        )

        assert _branches_read(sessions) == ["-repo-main", "-repo-main--claude-worktrees-gone"]
        assert label == "this repo (2 project dirs: 1 live, 1 unlisted)"
        err = capsys.readouterr().err
        assert "cannot scan" in err
        assert "skipping" in err
        assert str(sealed_root) not in err

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_an_unreadable_root_records_one_root_level_gap(self, readable_and_sealed_roots):
        readable_root, sealed_root = readable_and_sealed_roots
        scan_gaps: Counter[str] = Counter()

        sessions, _label = scope._resolve_project_scope(
            _this_repo_args(["-repo-main"]), "pr-cost", roots=[readable_root, sealed_root], scan_gaps=scan_gaps,
        )
        list(sessions)

        assert scan_gaps == Counter({session_scan._SCAN_GAP_ROOT: 1})


class TestThisRepoProjectDirCounts:
    def test_config_dir_with_only_near_miss_dirs_exits_1_naming_counts_only(self, tmp_path, capsys):
        slugs = ["-repo-main", "-elsewhere-wt"]
        root = tmp_path / "projects"
        _write_session_dirs(root, "-repo-main-fork", "-repo-main--claude-worktrees-", "-elsewhere-wt--claude-worktrees-x")
        args = _this_repo_args(slugs, config_dir=str(tmp_path))

        with pytest.raises(SystemExit) as exc_info:
            scope._resolve_project_scope(args, "buckets", roots=[root])

        stderr = capsys.readouterr().err
        assert exc_info.value.code == 1
        assert "--this-repo matched zero project directories" in stderr
        assert f"{len(slugs)} live worktree slug(s)" in stderr
        for identifying_text in (*slugs, _WORKTREES_INFIX, str(tmp_path)):
            assert identifying_text not in stderr

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_config_dir_with_an_unlistable_root_exits_1_saying_it_cannot_list_the_root(self, tmp_path, capsys):
        root = tmp_path / "projects"
        _write_session_dirs(root, "-repo-main--claude-worktrees-gone")
        args = _this_repo_args(["-repo-main"], config_dir=str(tmp_path))
        os.chmod(root, 0o311)  # searchable and writable, but not listable
        try:
            with pytest.raises(SystemExit) as exc_info:
                scope._resolve_project_scope(args, "buckets", roots=[root])
        finally:
            os.chmod(root, 0o755)

        stderr = capsys.readouterr().err
        assert exc_info.value.code == 1
        assert "cannot list" in stderr
        assert "matched zero project directories" not in stderr
        for identifying_text in ("-repo-main", _WORKTREES_INFIX, str(tmp_path)):
            assert identifying_text not in stderr

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_an_unlistable_root_is_recorded_once_across_the_count_and_the_read(self, tmp_path):
        root = tmp_path / "projects"
        _write_session_dirs(root, "-repo-main--claude-worktrees-gone")
        scan_gaps: Counter[str] = Counter()
        os.chmod(root, 0o311)  # searchable and writable, but not listable
        try:
            sessions, _label = scope._resolve_project_scope(
                _this_repo_args(["-repo-main"]), "buckets", roots=[root], scan_gaps=scan_gaps,
            )
            assert list(sessions) == []
        finally:
            os.chmod(root, 0o755)

        assert scan_gaps == Counter({session_scan._SCAN_GAP_ROOT: 1})

    def test_config_dir_with_only_an_unlisted_dir_reads_it(self, tmp_path):
        root = tmp_path / "projects"
        _write_session_dirs(root, "-repo-main--claude-worktrees-gone")
        args = _this_repo_args(["-repo-main"], config_dir=str(tmp_path))

        sessions, label = scope._resolve_project_scope(args, "buckets", roots=[root])

        assert _branches_read(sessions) == ["-repo-main--claude-worktrees-gone"]
        assert label == "this repo (1 project dirs: 0 live, 1 unlisted)"
