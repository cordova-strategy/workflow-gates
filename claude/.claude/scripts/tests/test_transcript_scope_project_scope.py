"""`scope._resolve_project_scope`'s scan-gap, transcript-archive and ancestor-directory decisions."""
import argparse
import os
from collections import Counter
from pathlib import Path

import pytest
from transcript_analysis import scope, session_scan

from ._ancestor_session_helpers import (
    FOREIGN_PATH,
    GRANDPARENT_SLUG,
    PARENT_SLUG,
    WORKTREE_PATH,
    WORKTREE_SLUG,
    _texts,
    _turn,
)
from ._branch_records_helpers import requires_non_root
from ._transcript_archive_helpers import (
    _ARCHIVE_ONLY_SLUG,
    _LIVE_SLUG,
    _MAIN_SLUG,
    _REMOVED_SLUG,
    DOC_POINTER,
    _marked,
    _markers,
    build_archive_home,
    make_config_dir,
    refusal_line,
    spy_on_parsed_reads,
    this_repo_scope_label,
    write_archive_file,
    write_live_session,
    zero_match_refusal_head,
)
from .conftest import _stub_worktree_paths, _write_session


def _zero_match_refusal_prefix() -> str:
    return f"{zero_match_refusal_head('test')} (checked 1 live worktree slug(s)"


class TestScanGapCounter:
    @requires_non_root
    def test_resolve_project_scope_single_root_glob_branch_counts_an_unreadable_transcript(self, tmp_path):
        config_dir = tmp_path / "acct-a"
        root = config_dir / "projects"
        write_live_session(config_dir, "-home-user-testrepo", "read", _marked("read"))
        write_live_session(config_dir, "-home-user-testrepo", "unread", _marked("unread")).chmod(0)
        args = argparse.Namespace(this_repo=False, projects="*")
        scan_gaps: Counter[str] = Counter()

        sessions, _label = scope._resolve_project_scope(args, "buckets", roots=[root], scan_gaps=scan_gaps)
        session_names = [jsonl.name for jsonl, _records in sessions]

        assert session_names == ["read.jsonl"]
        assert scan_gaps == Counter({session_scan._SCAN_GAP_SESSION_FILE: 1})

    def test_resolve_project_scope_single_root_scan_gap_counter_refuses_a_nested_projects_glob(
        self, tmp_path, capsys,
    ):
        root = tmp_path / "acct-a" / "projects"
        root.mkdir(parents=True)
        args = argparse.Namespace(this_repo=False, projects="nested/*")

        with pytest.raises(SystemExit) as exit_info:
            scope._resolve_project_scope(args, "buckets", roots=[root], scan_gaps=Counter())

        assert exit_info.value.code == 2
        assert "--projects" in capsys.readouterr().err


class TestScopeBranches:
    @pytest.mark.parametrize(
        ("worktree_slug", "archived_slug"),
        [(_ARCHIVE_ONLY_SLUG, _ARCHIVE_ONLY_SLUG), (_MAIN_SLUG, _REMOVED_SLUG)],
        ids=["live-worktree-slug", "removed-worktree-slug"],
    )
    def test_this_repo_under_a_config_dir_refuses_when_only_the_archive_holds_a_matching_slug(
        self, tmp_path, monkeypatch, capsys, worktree_slug, archived_slug,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, config_dir, f"{archived_slug}/only.jsonl", _marked("archive-only"))
        args = argparse.Namespace(
            this_repo=True, projects="*", config_dir=str(config_dir), _this_repo_slugs=[worktree_slug],
        )

        with pytest.raises(SystemExit) as exit_info:
            scope._resolve_project_scope(args, "test", roots=[config_dir / "projects"])

        assert exit_info.value.code == 1
        stderr = capsys.readouterr().err
        assert stderr.startswith(_zero_match_refusal_prefix())
        assert stderr.endswith(
            "Only project directories on disk were checked, not those of ancestor directories. "
            f"The refusal stands even when this account's transcript archive holds the slug; {DOC_POINTER}\n",
        )

    def test_this_repo_under_a_config_dir_reads_a_removed_worktree_whose_directory_is_live(
        self, tmp_path, monkeypatch,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(config_dir, _REMOVED_SLUG, "live-session", _marked("live"))
        write_archive_file(home, config_dir, f"{_REMOVED_SLUG}/archived-session.jsonl", _marked("archived"))
        args = argparse.Namespace(
            this_repo=True, projects=None, config_dir=str(config_dir), _this_repo_slugs=[_MAIN_SLUG],
        )

        session_iter, label = scope._resolve_project_scope(args, "test", roots=[config_dir / "projects"])

        assert {marker for _path, records in session_iter for marker in _markers(records)} == {"live", "archived"}
        assert label == this_repo_scope_label(live=0, unlisted=2)

    def test_this_repo_refuses_on_an_unmounted_archive_before_listing_or_reading_any_root(
        self, tmp_path, monkeypatch, capsys,
    ):
        config_dir = make_config_dir(tmp_path)
        build_archive_home(tmp_path, monkeypatch, "empty")
        write_live_session(config_dir, _LIVE_SLUG, "live", _marked("live"))
        projects_directory = config_dir / "projects"
        listed_directories: list[object] = []

        def recording_listing_under_projects(real_listing):
            def wrapper(directory, *args, **kwargs):
                if isinstance(directory, str | os.PathLike) and Path(os.fspath(directory)).is_relative_to(projects_directory):
                    listed_directories.append(directory)
                return real_listing(directory, *args, **kwargs)
            return wrapper

        monkeypatch.setattr(Path, "iterdir", recording_listing_under_projects(Path.iterdir))
        monkeypatch.setattr(os, "listdir", recording_listing_under_projects(os.listdir))
        monkeypatch.setattr(os, "scandir", recording_listing_under_projects(os.scandir))
        parsed_reads = spy_on_parsed_reads(monkeypatch)
        args = argparse.Namespace(this_repo=True, projects=None, _this_repo_slugs=[_LIVE_SLUG])

        with pytest.raises(SystemExit) as exit_info:
            scope._resolve_project_scope(args, "test", roots=[config_dir / "projects"])

        captured = capsys.readouterr()
        assert exit_info.value.code == 1
        assert captured.err == refusal_line("unmounted") + "\n"
        assert captured.out == ""
        assert listed_directories == []
        assert parsed_reads == []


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
