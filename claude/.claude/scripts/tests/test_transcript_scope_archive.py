"""scope.py's archive seam: the live-then-archived merge in the three iterators, attribution and the per-root scan count."""
import argparse
import errno
import os
from collections import Counter
from pathlib import Path

import pytest
from transcript_analysis import archived_sessions, corpus, scope

from ._branch_records_helpers import build_archive_env
from ._transcript_archive_helpers import (
    ARCHIVE_HOME_AT_IMPORT,
    DOC_POINTER,
    SECOND_MTIME_NS,
    SECOND_STAMP,
    ErrnoInjector,
    beside_name,
    build_archive_home,
    classified_archive,
    link_projects_to,
    make_config_dir,
    refusal_line,
    spy_on_parsed_reads,
    this_repo_scope_label,
    write_archive_file,
    write_live_session,
    write_session_whose_plain_file_is_a_link,
    zero_match_refusal_head,
)
from .conftest import _asst

_SLUG = "-home-user-archivedrepo"
_MODEL = "claude-sonnet-4-6"


def _marked(marker: str) -> list[dict]:
    return [_asst(_MODEL, branch=marker)]


def _markers(records: list[dict]) -> set[str]:
    return {record["gitBranch"] for record in records}


def _zero_match_refusal_prefix() -> str:
    return f"{zero_match_refusal_head('test')} (checked 1 live worktree slug(s)"


def _archived_merge(archive, *, include_subagents=False, yielded=None, scan_gaps=None, slug_selected=lambda slug: True):
    return list(scope._iter_archived_root_sessions(
        archive, slug_selected, include_subagents, set() if yielded is None else yielded, scan_gaps,
    ))


class TestArchiveHome:
    def test_the_archive_home_is_the_home_environment_variable(self, tmp_path, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path))

        assert ARCHIVE_HOME_AT_IMPORT() == str(tmp_path)

    def test_a_reader_run_finds_the_archive_under_the_home_the_environment_names(self, tmp_path, monkeypatch):
        config_dir = make_config_dir(tmp_path)
        home = Path(build_archive_env(tmp_path, config_dir=config_dir)["HOME"])
        archived = write_archive_file(home, config_dir, f"{_SLUG}/archived-only.jsonl", _marked("archived"))
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setattr(scope, "_archive_home", ARCHIVE_HOME_AT_IMPORT)

        sessions = list(scope.iter_root_sessions(config_dir / "projects", "*", False))

        assert [path for path, _records in sessions] == [archived]


class TestArchivedMerge:
    @pytest.mark.parametrize("include_subagents", [False, True])
    def test_the_newest_generations_are_yielded_at_the_plain_path_and_every_later_read_opens_them(
        self, tmp_path, monkeypatch, include_subagents,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        plain = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _marked("plain-main"))
        write_archive_file(
            home, config_dir, f"{_SLUG}/{beside_name('s.jsonl', SECOND_STAMP)}", _marked("beside-main"), SECOND_MTIME_NS,
        )
        plain_subagent = write_archive_file(home, config_dir, f"{_SLUG}/s/subagents/agent-a.jsonl", _marked("plain-sub"))
        beside_subagent = write_archive_file(
            home, config_dir, f"{_SLUG}/s/subagents/{beside_name('agent-a.jsonl', SECOND_STAMP)}", _marked("beside-sub"),
            SECOND_MTIME_NS,
        )

        ((yielded_path, records),) = _archived_merge(classified_archive(config_dir, home), include_subagents=include_subagents)

        assert yielded_path == plain
        assert _markers(records) == ({"beside-main", "beside-sub"} if include_subagents else {"beside-main"})
        assert corpus.generation_path(plain_subagent) == beside_subagent
        groups = corpus._read_session_file_partitioned(plain, True)
        assert [_markers(group) for group in groups] == [{"beside-main"}, {"beside-sub"}]

    @pytest.mark.parametrize("newest_generation", ["fails-to-open", "holds-no-record"])
    def test_a_newest_generation_that_reads_no_record_is_not_yielded_and_only_a_failed_open_is_a_gap(
        self, tmp_path, monkeypatch, newest_generation,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _marked("plain-main"))
        beside = write_archive_file(
            home, config_dir, f"{_SLUG}/{beside_name('s.jsonl', SECOND_STAMP)}",
            _marked("beside-main") if newest_generation == "fails-to-open" else "", SECOND_MTIME_NS,
        )
        if newest_generation == "fails-to-open":
            ErrnoInjector(monkeypatch).fail("open", beside, errno.EIO)
        scan_gaps: Counter[str] = Counter()

        sessions = _archived_merge(classified_archive(config_dir, home), scan_gaps=scan_gaps)

        assert sessions == []
        assert scan_gaps == (Counter({"session-file": 1}) if newest_generation == "fails-to-open" else Counter())

    def test_an_archived_session_whose_id_was_yielded_under_another_slug_is_still_yielded(self, tmp_path, monkeypatch):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        archived = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _marked("archived"))

        sessions = _archived_merge(classified_archive(config_dir, home), yielded={("-another-slug", "s")})

        assert [path for path, _records in sessions] == [archived]


_BROKEN_SLUG = "-home-user-brokenrepo"
# scenario -> the gaps the iterators record.
_GAPS_BY_SCENARIO = {
    "archived-slug-listing-fails": Counter({"project-dir": 1}),
    "unreadable-session": Counter({"session-file": 1}),
    "plain-file-is-a-link": Counter({"session-file": 1}),
    "live-twin-of-an-unreadable-session": Counter(),
    "live-root-absent": Counter(),
    "live-listing-fails": Counter({"root": 1}),
}


class TestArchivedGaps:
    @pytest.mark.parametrize("iterator", ["scoped", "glob"])
    @pytest.mark.parametrize("scenario", list(_GAPS_BY_SCENARIO))
    def test_each_archive_failure_records_its_own_level_of_gap_and_the_healthy_session_is_always_yielded(
        self, tmp_path, monkeypatch, scenario, iterator,
    ):
        config_dir = make_config_dir(tmp_path, with_projects=scenario != "live-root-absent")
        home = build_archive_home(tmp_path, monkeypatch)
        healthy = write_archive_file(home, config_dir, f"{_SLUG}/healthy.jsonl", _marked("healthy"))
        injector = ErrnoInjector(monkeypatch)
        slug_dir = healthy.parent
        if scenario == "archived-slug-listing-fails":
            broken = write_archive_file(home, config_dir, f"{_BROKEN_SLUG}/s.jsonl", _marked("broken"))
            injector.fail("listdir", broken.parent, errno.EIO)
        if scenario in ("unreadable-session", "live-twin-of-an-unreadable-session"):
            session_id = "twin" if scenario == "live-twin-of-an-unreadable-session" else "unreadable"
            write_archive_file(home, config_dir, f"{_SLUG}/{session_id}.jsonl", _marked("archived"))
            subagent = write_archive_file(home, config_dir, f"{_SLUG}/{session_id}/subagents/agent-a.jsonl", _marked("sub"))
            injector.fail("lstat", subagent, errno.EIO)
            assert archived_sessions.archived_sessions_in(slug_dir)[session_id] is archived_sessions.GAP
        if scenario == "plain-file-is-a-link":
            write_session_whose_plain_file_is_a_link(home, config_dir, _SLUG, "linked.jsonl")
            session_after_the_link = write_archive_file(home, config_dir, f"{_SLUG}/zlater.jsonl", _marked("after-the-link"))
        if scenario == "live-twin-of-an-unreadable-session":
            write_live_session(config_dir, _SLUG, "twin", _marked("live"))
        if scenario == "live-listing-fails":
            injector.fail("iterdir", config_dir / "projects", errno.EIO)
        roots = [config_dir / "projects"]

        def run(scan_gaps):
            if iterator == "scoped":
                return list(scope._iter_scoped_sessions([_SLUG, _BROKEN_SLUG], False, roots, scan_gaps=scan_gaps))
            return list(scope._iter_glob_scoped_sessions(roots, "*", False, scan_gaps=scan_gaps))

        scan_gaps: Counter[str] = Counter()
        sessions = run(scan_gaps)
        sessions_without_a_counter = run(None)

        assert scan_gaps == _GAPS_BY_SCENARIO[scenario]
        assert healthy in [path for path, _records in sessions]
        assert healthy in [path for path, _records in sessions_without_a_counter]
        if scenario == "plain-file-is-a-link":
            assert "linked" not in {path.stem for path, _records in sessions}
            assert session_after_the_link in [path for path, _records in sessions]
            assert session_after_the_link in [path for path, _records in sessions_without_a_counter]
        if scenario == "live-twin-of-an-unreadable-session":
            (twin_records,) = [records for path, records in sessions if path.stem == "twin"]
            assert _markers(twin_records) == {"live"}


_LIVE_SLUG = "-home-user-liverepo-slug"
_ARCHIVE_ONLY_SLUG = "-home-user-archiveonly-slug"
_UNMATCHED_SLUG = "-home-user-unmatched"
_MAIN_SLUG = scope._path_to_project_slug("/srv/checkouts/repo")
_REMOVED_SLUG = scope._path_to_project_slug("/srv/checkouts/repo/.claude/worktrees/gone")
# Outside the main checkout's worktrees directory, so only the listed slugs admit it.
_LIVE_WORKTREE_SLUG = scope._path_to_project_slug("/srv/checkouts/repo-feature")


class TestScopeBranches:
    @pytest.mark.parametrize("branch", ["this-repo", "single-root", "multi-root"])
    def test_every_branch_merges_live_then_archived_by_slug_and_id_and_reads_only_scanned_selected_archives(
        self, tmp_path, monkeypatch, branch,
    ):
        config_dir = make_config_dir(tmp_path)
        other_config_dir = make_config_dir(tmp_path, "other_live_config")
        unscanned_config_dir = make_config_dir(tmp_path, "unscanned_config")
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(config_dir, _LIVE_SLUG, "both", _marked("live-both"))
        write_live_session(config_dir, _LIVE_SLUG, "empty-live", [])
        write_archive_file(home, config_dir, f"{_LIVE_SLUG}/both.jsonl", _marked("archived-both"))
        empty_live_copy = write_archive_file(home, config_dir, f"{_LIVE_SLUG}/empty-live.jsonl", _marked("archived-empty-live"))
        archive_only = write_archive_file(home, config_dir, f"{_ARCHIVE_ONLY_SLUG}/only.jsonl", _marked("archive-only"))
        write_archive_file(home, config_dir, f"{_UNMATCHED_SLUG}/unmatched.jsonl", _marked("unmatched"))
        write_archive_file(home, unscanned_config_dir, f"{_LIVE_SLUG}/unscanned.jsonl", _marked("unscanned"))
        roots = [config_dir / "projects"] + ([other_config_dir / "projects"] if branch == "multi-root" else [])
        if branch == "this-repo":
            args = argparse.Namespace(this_repo=True, projects="*", _this_repo_slugs=[_LIVE_SLUG, _ARCHIVE_ONLY_SLUG])
        else:
            args = argparse.Namespace(this_repo=False, projects="*-slug")

        session_iter, _label = scope._resolve_project_scope(args, "test", roots=roots)
        sessions = list(session_iter)

        assert [(path, _markers(records)) for path, records in sessions] == [
            (config_dir / "projects" / _LIVE_SLUG / "both.jsonl", {"live-both"}),
            (archive_only, {"archive-only"}),
            (empty_live_copy, {"archived-empty-live"}),
        ]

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

    def test_this_repo_reads_and_counts_a_removed_worktree_that_only_the_archive_holds(
        self, tmp_path, monkeypatch,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        live = write_live_session(config_dir, _MAIN_SLUG, "live-session", _marked("live"))
        archived = write_archive_file(home, config_dir, f"{_REMOVED_SLUG}/gone-session.jsonl", _marked("gone"))
        args = argparse.Namespace(this_repo=True, projects=None, _this_repo_slugs=[_MAIN_SLUG])

        session_iter, label = scope._resolve_project_scope(args, "test", roots=[config_dir / "projects"])

        assert [(path, _markers(records)) for path, records in session_iter] == [
            (live, {"live"}), (archived, {"gone"}),
        ]
        assert label == this_repo_scope_label(live=1, unlisted=1)

    def test_this_repo_counts_a_slug_held_both_live_and_archived_as_two_project_dirs(
        self, tmp_path, monkeypatch,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(config_dir, _REMOVED_SLUG, "live-session", _marked("live"))
        write_archive_file(home, config_dir, f"{_REMOVED_SLUG}/archived-session.jsonl", _marked("archived"))
        args = argparse.Namespace(this_repo=True, projects=None, _this_repo_slugs=[_MAIN_SLUG])

        session_iter, label = scope._resolve_project_scope(args, "test", roots=[config_dir / "projects"])

        assert {marker for _path, records in session_iter for marker in _markers(records)} == {"live", "archived"}
        assert label == this_repo_scope_label(live=0, unlisted=2)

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

    @pytest.mark.parametrize(
        ("live_directory_on_disk", "expected_live"), [(False, 1), (True, 2)], ids=["archive-only", "also-on-disk"],
    )
    def test_this_repo_counts_an_archived_live_worktree_slug_as_live_with_or_without_a_live_directory(
        self, tmp_path, monkeypatch, live_directory_on_disk, expected_live,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, config_dir, f"{_LIVE_WORKTREE_SLUG}/archived-session.jsonl", _marked("archived"))
        if live_directory_on_disk:
            write_live_session(config_dir, _LIVE_WORKTREE_SLUG, "live-session", _marked("live"))
        args = argparse.Namespace(
            this_repo=True, projects=None, _this_repo_slugs=[_MAIN_SLUG, _LIVE_WORKTREE_SLUG],
        )

        _session_iter, label = scope._resolve_project_scope(args, "test", roots=[config_dir / "projects"])

        assert label == this_repo_scope_label(live=expected_live, unlisted=0)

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

    @pytest.mark.parametrize("archive_root_state", ["marked", "linked"])
    def test_two_accounts_read_their_own_archives_and_attribute_each_path_to_its_own_root(
        self, tmp_path, monkeypatch, archive_root_state,
    ):
        account_a = make_config_dir(tmp_path, "account_a")
        account_b = make_config_dir(tmp_path, "account_b")
        home = build_archive_home(tmp_path, monkeypatch, archive_root_state)
        write_live_session(account_a, _SLUG, "x", _marked("live-x-in-a"))
        write_archive_file(home, account_a, f"{_SLUG}/y.jsonl", _marked("y-in-a"))
        write_archive_file(home, account_b, f"{_SLUG}/x.jsonl", _marked("x-in-b"))
        write_archive_file(home, account_b, f"{_SLUG}/y.jsonl", _marked("y-in-b"))
        roots = [account_a / "projects", account_b / "projects"]

        sessions = list(scope._iter_glob_scoped_sessions(roots, "*", False))

        assert [(path.stem, _markers(records)) for path, records in sessions] == [
            ("x", {"live-x-in-a"}), ("y", {"y-in-a"}), ("x", {"x-in-b"}), ("y", {"y-in-b"}),
        ]
        resolved_roots = [root.resolve() for root in roots]
        assert [scope._root_index_for_path(path, resolved_roots) for path, _records in sessions] == [0, 0, 1, 1]

    @pytest.mark.parametrize("iterator", ["glob", "scoped"])
    def test_two_config_dirs_sharing_one_projects_directory_read_each_session_once_under_one_ordinal(
        self, tmp_path, monkeypatch, iterator,
    ):
        first_config_dir = make_config_dir(tmp_path, "first_config")
        second_config_dir = tmp_path / "second_config"
        link_projects_to(second_config_dir, first_config_dir)
        home = build_archive_home(tmp_path, monkeypatch)
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(first_config_dir))
        write_live_session(first_config_dir, _SLUG, "l", _marked("live-l"))
        for owner, config_dir in (("first", first_config_dir), ("second", second_config_dir)):
            write_archive_file(home, config_dir, f"{_SLUG}/l.jsonl", _marked(f"{owner}-l"))
            write_archive_file(home, config_dir, f"{_SLUG}/b.jsonl", _marked(f"{owner}-b"))
        write_archive_file(home, second_config_dir, f"{_SLUG}/s.jsonl", _marked("second-s"))
        roots = scope._resolve_cost_roots(
            argparse.Namespace(extra_config_dirs=[str(second_config_dir)], no_redact=False), "cost",
        )
        assert len(roots) == 2

        if iterator == "glob":
            sessions = list(scope._iter_glob_scoped_sessions(roots, "*", False))
        else:
            sessions = list(scope._iter_scoped_sessions([_SLUG], False, roots))

        assert sorted((path.stem, tuple(_markers(records))) for path, records in sessions) == [
            ("b", ("first-b",)), ("l", ("live-l",)), ("s", ("second-s",)),
        ]
        resolved_roots = [root.resolve() for root in roots]
        ordinals = scope._redaction_ordinals(roots)
        assert {ordinals[resolved_roots[scope._root_index_for_path(path, resolved_roots)]] for path, _ in sessions} == {1}


class TestScanRootTranscriptsCountsArchive:
    def _root(self, tmp_path):
        config_dir = make_config_dir(tmp_path)
        return config_dir, config_dir / "projects"

    def test_an_archived_only_session_counts_once_and_the_archived_copy_of_an_opened_live_file_does_not(
        self, tmp_path, monkeypatch,
    ):
        config_dir, root = self._root(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(config_dir, _SLUG, "live-empty", [])
        write_archive_file(home, config_dir, f"{_SLUG}/live-empty.jsonl", _marked("archived-copy"))
        write_archive_file(home, config_dir, f"{_SLUG}/only.jsonl", _marked("only"))

        assert scope._scan_root_transcripts(root, "*") == (2, 0)

    @pytest.mark.parametrize(
        ("scenario", "expected"),
        [
            ("archived-newest-beside-copy-fails-to-open", (1, 1)),
            ("live-file-fails-to-open-beside-a-readable-archived-copy", (2, 1)),
            ("live-file-beside-an-archived-copy-mapped-to-gap", (1, 0)),
            ("archived-only-session-mapped-to-gap", (1, 1)),
        ],
    )
    def test_an_unreadable_session_counts_as_skipped_where_a_live_file_that_fails_to_open_does(
        self, tmp_path, monkeypatch, scenario, expected,
    ):
        config_dir, root = self._root(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        injector = ErrnoInjector(monkeypatch)
        archived = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _marked("archived"))
        if scenario == "archived-newest-beside-copy-fails-to-open":
            beside = write_archive_file(
                home, config_dir, f"{_SLUG}/{beside_name('s.jsonl', SECOND_STAMP)}", _marked("beside"), SECOND_MTIME_NS,
            )
            injector.fail("open", beside, errno.EIO)
        if scenario.startswith("live-file"):
            live = write_live_session(config_dir, _SLUG, "s", _marked("live"))
        if scenario == "live-file-fails-to-open-beside-a-readable-archived-copy":
            injector.fail("open", live, errno.EIO)
        if scenario.endswith("mapped-to-gap"):
            subagent = write_archive_file(home, config_dir, f"{_SLUG}/s/subagents/agent-a.jsonl", _marked("sub"))
            injector.fail("lstat", subagent, errno.EIO)
            assert archived_sessions.archived_sessions_in(archived.parent)["s"] is archived_sessions.GAP

        assert scope._scan_root_transcripts(root, "*") == expected

    @pytest.mark.parametrize("selection", ["slugs", "glob"])
    def test_a_selection_counts_one_id_live_under_one_slug_and_archived_under_another_and_nothing_unselected(
        self, tmp_path, monkeypatch, selection,
    ):
        config_dir, root = self._root(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(config_dir, "-slug-a", "id1", _marked("live"))
        write_archive_file(home, config_dir, "-slug-b/id1.jsonl", _marked("archived"))
        write_archive_file(home, config_dir, "-slug-c/id2.jsonl", _marked("unselected"))

        if selection == "slugs":
            counts = scope._scan_root_transcripts(root, "*", slugs=["-slug-a", "-slug-b"])
        else:
            counts = scope._scan_root_transcripts(root, "-slug-[ab]")

        assert counts == (2, 0)

    def test_a_slug_selection_counts_a_removed_worktree_that_only_the_archive_holds(self, tmp_path, monkeypatch):
        config_dir, root = self._root(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_live_session(config_dir, _MAIN_SLUG, "live-session", _marked("live"))
        write_archive_file(home, config_dir, f"{_REMOVED_SLUG}/gone-session.jsonl", _marked("gone"))

        assert scope._scan_root_transcripts(root, "*", slugs=[_MAIN_SLUG]) == (2, 0)
