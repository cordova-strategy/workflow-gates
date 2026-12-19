"""archived_sessions.py: one account's archive classified once, its sessions listed with their newest generation."""
import errno
import os
import shutil
from pathlib import Path

import pytest
from transcript_analysis import archived_sessions, scope

from ._branch_records_helpers import (
    SECOND_MTIME,
    account_directory,
    build_archive_env,
    run_lib,
    seed_transcripts,
)
from ._transcript_archive_helpers import (
    FIRST_MTIME_NS,
    FIRST_STAMP,
    SECOND_MTIME_NS,
    SECOND_STAMP,
    ErrnoInjector,
    archived_projects_directory,
    beside_name,
    build_archive_home,
    classified_archive,
    link_account_directory,
    make_config_dir,
    refusal_exit_code,
    refusal_line,
    replace_with_link,
    write_archive_file,
)

_SLUG = "-home-user-archivedrepo"
_LINKED_SLUG = "-home-user-linkedrepo"
_RECORD = [{"type": "user"}]

# Each entry the reader checks with `lstat`, by its path under `projects/`.
_LINKABLE_ENTRIES = {
    "slug-directory": _LINKED_SLUG,
    "session-directory": f"{_SLUG}/s",
    "subagents-directory": f"{_SLUG}/s/subagents",
    "subagent-file": f"{_SLUG}/s/subagents/agent-a.jsonl",
    "subagent-meta-file": f"{_SLUG}/s/subagents/agent-a.meta.json",
    "beside-copy-of-main-file": f"{_SLUG}/{beside_name('s.jsonl', SECOND_STAMP)}",
    "beside-copy-of-subagent-file": f"{_SLUG}/s/subagents/{beside_name('agent-a.jsonl', SECOND_STAMP)}",
}
_SEEDED_ENTRIES = [
    f"{_SLUG}/healthy.jsonl",
    f"{_SLUG}/s.jsonl",
    f"{_SLUG}/{beside_name('s.jsonl', SECOND_STAMP)}",
    f"{_SLUG}/s/subagents/agent-a.jsonl",
    f"{_SLUG}/s/subagents/{beside_name('agent-a.jsonl', SECOND_STAMP)}",
    f"{_SLUG}/s/subagents/agent-a.meta.json",
    f"{_LINKED_SLUG}/s.jsonl",
]


class TestClassification:
    @pytest.mark.parametrize(
        ("scenario", "root_state", "expected_outcome"),
        [
            ("present", "marked", "present"),
            ("unresolvable-home", "marked", "unresolvable"),
            ("absent-account", "marked", "none"),
            ("missing-config-dir", "marked", "none"),
            ("config-dir-replaced-by-a-file", "marked", "none"),
            ("config-dir-beneath-a-file", "marked", "none"),
            ("missing-config-dir-with-relative-home", "marked", "none"),
            ("linked-account-directory", "marked", "unreadable"),
            ("nothing-at-the-root", "absent", "none"),
            ("regular-file-above-the-root", "beneath-a-file", "none"),
            ("dangling-link-at-the-root", "dangling-link", "unmounted"),
            ("empty-directory-at-the-root", "empty", "unmounted"),
        ],
    )
    def test_each_archive_state_gives_its_outcome(
        self, tmp_path, monkeypatch, scenario, root_state, expected_outcome,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch, root_state)
        if scenario in ("present", "linked-account-directory"):
            write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        if scenario == "linked-account-directory":
            link_account_directory(home, config_dir, tmp_path / "elsewhere")
        if scenario in ("missing-config-dir", "missing-config-dir-with-relative-home"):
            shutil.rmtree(config_dir)
        if scenario in ("config-dir-replaced-by-a-file", "config-dir-beneath-a-file"):
            shutil.rmtree(config_dir)
            config_dir.write_text("")
        if scenario == "config-dir-beneath-a-file":
            config_dir = config_dir / "account"
        has_relative_home = scenario in ("unresolvable-home", "missing-config-dir-with-relative-home")

        archive = classified_archive(config_dir, "relative-home" if has_relative_home else home)

        assert archive.outcome == expected_outcome

    @pytest.mark.parametrize(
        ("operation", "failing_path"),
        [
            ("stat", "config-dir"),
            ("listdir", "projects-directory"),
            ("lstat", "slug-entry"),
        ],
    )
    def test_an_io_failure_while_classifying_gives_unreadable(self, tmp_path, monkeypatch, operation, failing_path):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        projects_dir = archived_projects_directory(home, config_dir)
        failing = {
            "config-dir": (config_dir, errno.EACCES),
            "projects-directory": (projects_dir, errno.EIO),
            "slug-entry": (projects_dir / _SLUG, errno.EIO),
        }[failing_path]
        ErrnoInjector(monkeypatch).fail(operation, *failing)

        archive = classified_archive(config_dir, home)

        assert archive.outcome == "unreadable"

    def test_a_root_spelled_relative_is_classified_by_its_absolute_config_dir(self, tmp_path, monkeypatch):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        monkeypatch.chdir(tmp_path)

        (archive,) = archived_sessions.classify_root_archives([Path(config_dir.name) / "projects"], str(home))

        projects_dir = archived_projects_directory(home, config_dir)
        assert archive.outcome == "present"
        assert archive.config_dir == config_dir
        assert archive.projects_dir == projects_dir
        assert archive.slug_dirs == {_SLUG: projects_dir / _SLUG}

    def test_classifying_never_exits_and_resolving_exits_with_the_refusal_of_the_refusing_root(
        self, tmp_path, monkeypatch, capsys,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch, "empty")
        roots = [config_dir / "projects"]

        classified = archived_sessions.classify_root_archives(roots, str(home))
        with pytest.raises(SystemExit) as exit_info:
            archived_sessions.resolve_root_archives(roots, str(home))

        assert [archive.outcome for archive in classified] == ["unmounted"]
        assert exit_info.value.code == 1
        assert capsys.readouterr().err == refusal_line("unmounted") + "\n"

    def test_a_regular_file_above_the_root_is_no_archive_and_resolving_does_not_exit(
        self, tmp_path, monkeypatch, capsys,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch, "beneath-a-file")

        archives = archived_sessions.resolve_root_archives([config_dir / "projects"], str(home))

        assert [archive.outcome for archive in archives] == ["none"]
        assert capsys.readouterr().err == ""

    @pytest.mark.parametrize("outcome", ["unresolvable", "unmounted", "unreadable"])
    def test_each_refusal_prints_only_its_line_on_stderr_and_exits_with_its_code(
        self, tmp_path, monkeypatch, capsys, outcome,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch, "empty" if outcome == "unmounted" else "marked")
        if outcome == "unreadable":
            write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
            link_account_directory(home, config_dir, tmp_path / "elsewhere")
        roots = [config_dir / "projects"]

        with pytest.raises(SystemExit) as exit_info:
            archived_sessions.resolve_root_archives(roots, "relative-home" if outcome == "unresolvable" else str(home))

        captured = capsys.readouterr()
        assert exit_info.value.code == refusal_exit_code(outcome)
        assert captured.out == ""
        assert captured.err == refusal_line(outcome) + "\n"

    def test_scanned_archive_for_holds_a_path_under_a_scanned_archive_and_not_a_live_path(self, tmp_path, monkeypatch):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        archived = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        classified_archive(config_dir, home)

        archive = archived_sessions.scanned_archive_for(archived)

        assert archive is not None
        assert archive.config_dir == config_dir
        assert archived_sessions.scanned_archive_for(config_dir / "projects" / _SLUG / "s.jsonl") is None

    def test_scanned_archive_for_holds_a_path_under_a_linked_archive_root_spelled_or_resolved(self, tmp_path, monkeypatch):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch, "linked")
        spelled = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        classified_archive(config_dir, home)

        spelled_archive = archived_sessions.scanned_archive_for(spelled)
        resolved_archive = archived_sessions.scanned_archive_for(spelled.resolve())

        assert spelled.resolve() != spelled
        assert spelled_archive is not None
        assert spelled_archive.config_dir == config_dir
        assert resolved_archive is spelled_archive
        assert archived_sessions.scanned_archive_for(tmp_path / "outside" / "s.jsonl") is None

    def test_scanned_archive_for_holds_no_path_under_the_archive_of_an_account_that_is_not_scanned(
        self, tmp_path, monkeypatch,
    ):
        config_dir = make_config_dir(tmp_path)
        unscanned_config_dir = make_config_dir(tmp_path, "unscanned_config")
        home = build_archive_home(tmp_path, monkeypatch)
        write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        unscanned_archived = write_archive_file(home, unscanned_config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        classified_archive(config_dir, home)

        assert archived_sessions.scanned_archive_for(unscanned_archived) is None


class TestArchivedSessionsIn:
    @pytest.mark.parametrize(
        ("plain_mtime_ns", "beside_mtimes_ns", "expected"),
        [
            (FIRST_MTIME_NS, {FIRST_STAMP: SECOND_MTIME_NS}, FIRST_STAMP),
            (SECOND_MTIME_NS, {FIRST_STAMP: FIRST_MTIME_NS}, None),
            (SECOND_MTIME_NS, {FIRST_STAMP: SECOND_MTIME_NS, SECOND_STAMP: SECOND_MTIME_NS}, SECOND_STAMP),
        ],
        ids=["newer-beside", "newer-plain", "tie-picks-the-greatest-stamp-beside"],
    )
    def test_the_newest_generation_wins_and_a_tie_goes_to_the_beside_copy_with_the_greatest_stamp(
        self, tmp_path, monkeypatch, plain_mtime_ns, beside_mtimes_ns, expected,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        plain = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD, plain_mtime_ns)
        for stamp, mtime_ns in beside_mtimes_ns.items():
            write_archive_file(home, config_dir, f"{_SLUG}/{beside_name('s.jsonl', stamp)}", _RECORD, mtime_ns)

        sessions = archived_sessions.archived_sessions_in(plain.parent)

        expected_path = plain if expected is None else plain.parent / beside_name("s.jsonl", expected)
        assert sessions["s"].plain_path == plain
        assert sessions["s"].main_generation == expected_path

    @pytest.mark.parametrize(
        "decoy_name",
        [
            f"s.jsonl.{SECOND_STAMP}.bak",
            "s.jsonl.2024030T003000Z",
            "s.jsonl.２０２４０３０２T003000Z",
        ],
        ids=["suffix-after-a-valid-stamp", "stamp-one-digit-short", "non-ascii-digits-in-the-stamp"],
    )
    def test_a_file_beside_the_session_that_is_not_a_stamped_copy_is_never_a_generation_even_when_newest(
        self, tmp_path, monkeypatch, decoy_name,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        plain = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD, FIRST_MTIME_NS)
        decoy = write_archive_file(home, config_dir, f"{_SLUG}/{decoy_name}", _RECORD, SECOND_MTIME_NS)

        session = archived_sessions.archived_sessions_in(plain.parent)["s"]

        assert session.main_generation == plain
        assert decoy not in session.generations.values()

    def test_a_session_whose_plain_file_is_a_link_is_skipped_whatever_its_beside_copies_hold(self, tmp_path, monkeypatch):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        beside = write_archive_file(home, config_dir, f"{_SLUG}/{beside_name('s.jsonl', SECOND_STAMP)}", _RECORD)
        write_archive_file(home, config_dir, f"{_SLUG}/kept.jsonl", _RECORD)
        target = tmp_path / "link-target.jsonl"
        target.write_text("{}\n")
        (beside.parent / "s.jsonl").symlink_to(target)

        sessions = archived_sessions.archived_sessions_in(beside.parent)

        assert sorted(sessions) == ["kept"]

    @pytest.mark.parametrize("linked_entry", list(_LINKABLE_ENTRIES))
    def test_an_entry_replaced_by_a_link_out_of_the_archive_leaves_its_session_out_of_the_listing_and_the_yield(
        self, tmp_path, monkeypatch, linked_entry,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        for relative_path in _SEEDED_ENTRIES:
            write_archive_file(home, config_dir, relative_path, _RECORD)
        linked_path = _LINKABLE_ENTRIES[linked_entry]
        outside = tmp_path / "outside_the_archive"
        replace_with_link(archived_projects_directory(home, config_dir) / linked_path, outside / linked_path)
        archive = classified_archive(config_dir, home)

        listed = {
            (slug, session_id)
            for slug, slug_dir in archive.slug_dirs.items()
            for session_id in archived_sessions.archived_sessions_in(slug_dir)
        }
        yielded = {
            (path.parent.name, path.stem)
            for path, _records in scope._iter_archived_root_sessions(archive, lambda slug: True, True, set(), None)
        }

        linked_session = (linked_path.split("/")[0], "s")
        assert linked_session not in listed
        assert linked_session not in yielded
        assert (_SLUG, "healthy") in listed
        assert (_SLUG, "healthy") in yielded

    @pytest.mark.parametrize(
        "failing_entry",
        [
            "subagent-file-lstat",
            "subagents-directory-listing",
            "subagents-directory-lstat",
            "session-directory-lstat",
            "slug-listing",
        ],
    )
    def test_a_failing_entry_maps_its_session_to_gap_and_leaves_a_later_session_listed_and_a_failing_slug_listing_to_none(
        self, tmp_path, monkeypatch, failing_entry,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        main = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        later_main = write_archive_file(home, config_dir, f"{_SLUG}/t.jsonl", _RECORD)
        subagent = write_archive_file(home, config_dir, f"{_SLUG}/s/subagents/agent-a.jsonl", _RECORD)
        operation, failing_path = {
            "subagent-file-lstat": ("lstat", subagent),
            "subagents-directory-listing": ("listdir", subagent.parent),
            "subagents-directory-lstat": ("lstat", subagent.parent),
            "session-directory-lstat": ("lstat", subagent.parent.parent),
            "slug-listing": ("listdir", main.parent),
        }[failing_entry]
        ErrnoInjector(monkeypatch).fail(operation, failing_path, errno.EIO)

        sessions = archived_sessions.archived_sessions_in(main.parent)

        if failing_entry == "slug-listing":
            assert sessions is None
        else:
            assert sessions["s"] is archived_sessions.GAP
            assert isinstance(sessions["t"], archived_sessions.ArchivedSession)
            assert sessions["t"].main_generation == later_main

    def test_a_session_directory_without_a_subagents_directory_is_listed_with_only_its_main_file(
        self, tmp_path, monkeypatch,
    ):
        config_dir = make_config_dir(tmp_path)
        home = build_archive_home(tmp_path, monkeypatch)
        main = write_archive_file(home, config_dir, f"{_SLUG}/s.jsonl", _RECORD)
        (main.parent / "s").mkdir()

        sessions = archived_sessions.archived_sessions_in(main.parent)

        assert sessions is not None
        assert list(sessions) == ["s"]
        assert isinstance(sessions["s"], archived_sessions.ArchivedSession)
        assert sessions["s"].generations == {main: main}

    def test_the_real_writers_copies_give_the_plain_main_file_and_the_beside_subagent_generation(self, tmp_path):
        """The writer renames a longer copy of a grown file over its plain name and puts a rewritten file beside it."""
        config_dir = tmp_path / "writer_config"
        env = build_archive_env(tmp_path, config_dir=config_dir)
        account_dir = account_directory(env)
        account_dir.mkdir(parents=True, mode=0o700)
        worktree = "/srv/checkouts/writerrepo"
        files = {
            "s.jsonl": b'{"turn":1}\n',
            "s/subagents/agent-a.jsonl": b'{"sub":1}\n',
            "s/subagents/agent-a.meta.json": b'{"kind":"meta"}',
        }
        source = seed_transcripts(config_dir, worktree, files)
        step = f"call_archive_transcripts {worktree} {config_dir} {account_dir}"
        assert run_lib(tmp_path, env, step).only.rc == 0

        grown_files = {"s.jsonl": b'{"turn":1}\n{"turn":2}\n', "s/subagents/agent-a.jsonl": b'{"sub":2}\n'}
        seed_transcripts(config_dir, worktree, grown_files)
        for name in ("s.jsonl", "s/subagents/agent-a.jsonl"):
            os.utime(source / name, (SECOND_MTIME, SECOND_MTIME))
        assert run_lib(tmp_path, env, step).only.rc == 0
        shutil.rmtree(source)

        slug_dir = account_dir / "projects" / source.name
        sessions = archived_sessions.archived_sessions_in(slug_dir)

        session = sessions["s"]
        assert session != archived_sessions.GAP
        assert session.main_generation == slug_dir / "s.jsonl"
        subagent_plain = slug_dir / "s" / "subagents" / "agent-a.jsonl"
        assert session.generations[subagent_plain] == subagent_plain.with_name(beside_name("agent-a.jsonl", SECOND_STAMP))
