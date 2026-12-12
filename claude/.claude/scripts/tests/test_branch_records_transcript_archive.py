"""Direct tests for the transcript copy in _branch-records-lib.sh, sourced standalone in `bash -c`.

Each case calls `_branch_records_archive_transcripts` or `_branch_records_is_byte_prefix` directly.
The wiring through `branch_records_archive_worktree` and `branch_records_status` is in test_branch_records_transcript_wiring.py.
Every call runs through `run_lib_checked`, which also asserts the post-conditions every call must leave.
"""
from __future__ import annotations

import os
import shlex
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import assert_cap_engaged, installed_locale_where, scaled_shim_sleep, write_scaled_timeout_shim

from . import _branch_records_helpers as records_helpers
from ._branch_records_helpers import (
    FIND_FAILS_AFTER_LISTING_BODY,
    STAGING_DIRECTORY_PREFIX,
    STAMP_DATE_FORMAT,
    STRICT_SHELL_OPTIONS,
    TRANSCRIPT_MTIME_SECONDS,
    TRANSCRIPT_STAMP,
    CallReport,
    archived_files,
    build_archive_env,
    date_shim_body,
    env_with_shims,
    ordered_find_listing_body,
    plant_archive_directory,
    plant_archive_file,
    project_slug,
    requires_non_root,
    run_lib_checked,
    seed_transcripts,
)

# The fixtures live once in the helper module. An import would trip F811 on every test parameter that names one.
reason = records_helpers.reason
status_shell_options = records_helpers.status_shell_options
process_isolation = records_helpers.process_isolation

# A worktree path holding a dot, a space and an underscore, which the slug rule writes as `-`.
# It also holds an uppercase letter and a digit, which the rule keeps.
_WORKTREE_PATH = "/Ab.c d_e/w7"
_SLUG = "-Ab-c-d-e-w7"
_MTIME_NS = TRANSCRIPT_MTIME_SECONDS * 1_000_000_000
# Characters a glob, a `patsub_replacement` replacement or a backslash escape would act on, kept in both directories' paths.
_AWKWARD_DIRECTORY_NAME = "dir*[&\\x"
_ORIGINAL_BYTES = b'{"turn":1}\n{"turn":2}\n'
_SESSION_FILE = "session-one.jsonl"
_BEFORE_BYTES = b'{"turn":1}\n'


@dataclass(frozen=True)
class Layout:
    env: dict[str, str]
    config_dir: Path
    account_dir: Path
    source: Path
    destination: Path


def _make_layout(tmp_path: Path, files: dict[str, bytes] | None = None) -> Layout:
    config_dir = tmp_path / f"config_{_AWKWARD_DIRECTORY_NAME}"
    env = build_archive_env(tmp_path, config_dir=config_dir)
    account_dir = tmp_path / f"account_{_AWKWARD_DIRECTORY_NAME}"
    account_dir.mkdir(mode=0o700)
    source = config_dir / "projects" / _SLUG if files is None else seed_transcripts(config_dir, _WORKTREE_PATH, files)
    destination = account_dir / "projects" / _SLUG
    return Layout(env=env, config_dir=config_dir, account_dir=account_dir, source=source, destination=destination)


def _step_arguments(layout: Layout, worktree: str = _WORKTREE_PATH) -> str:
    return " ".join(shlex.quote(argument) for argument in (worktree, str(layout.config_dir), str(layout.account_dir)))


def _run_step(
    tmp_path: Path,
    layout: Layout,
    shell_options: str = STRICT_SHELL_OPTIONS,
    *,
    env: dict[str, str] | None = None,
    replaced: frozenset[Path] = frozenset(),
) -> CallReport:
    run = run_lib_checked(
        tmp_path, layout.env if env is None else env, f"call_archive_transcripts {_step_arguments(layout)}", shell_options,
        account_dir=layout.account_dir, source_dir=layout.config_dir / "projects", replaced=replaced,
    )
    return run.only


def _failing_shim(tool: str) -> str:
    """A call that lets the tool's stderr through then fails the empty-stderr post-condition."""
    return f'echo "{tool}: shim failure" >&2\nexit 1'


def _shims_noting_reads_of(entry: Path, marker: Path) -> dict[str, str]:
    """A copy that wrongly reads `entry` fails on `marker`, and a read of a FIFO `entry` leaves no blocked grandchild behind.
    The `timeout 5` bound only has to be short against the subprocess timeout of `run_lib`.
    """
    body = (
        f'case "$*" in *{shlex.quote(str(entry))}*)\n'
        f'  : > {shlex.quote(str(marker))}\n'
        '  if command -v timeout >/dev/null 2>&1; then exec timeout 5 "$REAL" "$@"; fi;;\n'
        'esac\nexec "$REAL" "$@"'
    )
    return {"cp": body, "cmp": body, "head": body}


_FAITHFUL_FILES = {
    "session-one.jsonl": b'{"turn":1}\n{"turn":2}\n',
    "session-one/subagents/agent-a.jsonl": b'{"sub":true}\n',
    "session-one/subagents/agent-a.meta.json": b'{"kind":"meta"}',
    "session-one/memory/nested-note.md": b"a nested memory note is copied\n",
    "tool-results": b"a regular file whose name matches a skipped directory\n",
    "with space.jsonl": b"space\n",
    "line\nbreak.jsonl": b"newline in the name\n",
    " leading-blank.jsonl": b"leading blank\n",
    "star*.jsonl": b"star\n",
    "[a].jsonl": b"bracket\n",
    "naïve-é.jsonl": b"non-ascii\n",
    "empty.jsonl": b"",
    "binary-bytes.jsonl": b"\x00\xff\r\n\x00\xfe",
}


def _day_of_month(path: Path, env: dict[str, str], *date_flags: str) -> str:
    return subprocess.run(
        ["date", *date_flags, "-r", str(path), "+%d"], env=env, capture_output=True, text=True, check=True
    ).stdout.strip()


class TestFaithfulCopy:
    def test_every_regular_file_lands_byte_equal_with_its_mtime_under_the_slug_directory(
        self, tmp_path, status_shell_options
    ):
        layout = _make_layout(tmp_path, _FAITHFUL_FILES)
        assert project_slug(_WORKTREE_PATH) == _SLUG

        report = _run_step(tmp_path, layout, status_shell_options)

        assert (report.rc, report.reason, report.transcripts) == (0, "", layout.destination)
        assert archived_files(layout.destination) == _FAITHFUL_FILES
        for relative_name, content in _FAITHFUL_FILES.items():
            archived = layout.destination / relative_name
            assert archived.stat().st_mtime_ns == _MTIME_NS, relative_name
            assert stat.S_IMODE(archived.stat().st_mode) == 0o600, relative_name
            assert (layout.source / relative_name).read_bytes() == content
        assert os.listdir(layout.account_dir) == ["projects"]

    def test_files_left_out_by_the_copy_rules_are_not_archived_and_nothing_is_written_elsewhere(
        self, tmp_path, status_shell_options
    ):
        layout = _make_layout(tmp_path, {
            "kept.jsonl": b"kept\n",
            "memory/own-note.md": b"the slug directory's own memory\n",
            "tool-results/top.txt": b"top-level tool result\n",
            "session-one/tool-results/deep.txt": b"nested tool result\n",
        })
        sibling_slug_files = {"sibling.jsonl": b"a slug that only starts the same\n"}
        seed_transcripts(layout.config_dir, f"{_WORKTREE_PATH}-sub", sibling_slug_files)
        seed_transcripts(layout.config_dir, "/unrelated/path", {"other.jsonl": b"other\n"})
        link_target_file = layout.config_dir / "target-file.txt"
        link_target_file.write_bytes(b"BYTES-ONLY-THE-FILE-LINK-TARGET-HOLDS")
        link_target_dir = layout.config_dir / "target-dir"
        link_target_dir.mkdir()
        (link_target_dir / "inside.txt").write_bytes(b"BYTES-ONLY-THE-DIRECTORY-LINK-TARGET-HOLDS")
        os.symlink(link_target_file, layout.source / "link-to-file")
        os.symlink(link_target_dir, layout.source / "link-to-directory")
        os.mkfifo(layout.source / "pipe")
        fifo_read_marker = tmp_path / "fifo-read"
        fifo_env = env_with_shims(
            layout.env, tmp_path / "shims", _shims_noting_reads_of(layout.source / "pipe", fifo_read_marker)
        )

        report = _run_step(tmp_path, layout, status_shell_options, env=fifo_env)

        assert (report.rc, report.reason) == (0, "")
        assert not fifo_read_marker.exists()
        assert archived_files(layout.destination) == {"kept.jsonl": b"kept\n"}
        assert os.listdir(layout.account_dir) == ["projects"]
        assert os.listdir(layout.account_dir / "projects") == [_SLUG]
        archive_text = b"".join(archived_files(layout.account_dir).values())
        assert b"BYTES-ONLY-THE" not in archive_text

    def test_a_regular_file_named_memory_at_the_slug_top_is_skipped_like_the_directory(self, tmp_path):
        layout = _make_layout(tmp_path, {"kept.jsonl": b"kept\n", "memory": b"a regular file where the directory would be\n"})

        report = _run_step(tmp_path, layout)

        assert (report.rc, report.reason) == (0, "")
        assert archived_files(layout.destination) == {"kept.jsonl": b"kept\n"}

    @requires_non_root
    def test_unreadable_memory_and_tool_results_directories_do_not_fail_the_copy(self, tmp_path):
        layout = _make_layout(tmp_path, {
            "kept.jsonl": b"kept\n", "memory/note.md": b"note\n", "session-one/tool-results/result.txt": b"result\n",
        })
        unreadable_directories = [layout.source / "memory", layout.source / "session-one" / "tool-results"]
        try:
            for directory in unreadable_directories:
                directory.chmod(0o000)

            report = _run_step(tmp_path, layout)
        finally:
            for directory in unreadable_directories:
                directory.chmod(0o755)

        assert (report.rc, report.reason) == (0, "")
        assert archived_files(layout.destination) == {"kept.jsonl": b"kept\n"}

    @requires_non_root
    def test_unsearchable_subdirectory_fails_the_copy_because_the_listing_is_incomplete(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {"kept.jsonl": b"kept\n", "session-one/unreadable/inside.jsonl": b"hidden\n"})
        unsearchable = layout.source / "session-one" / "unreadable"
        try:
            unsearchable.chmod(0o000)

            report = _run_step(tmp_path, layout)
        finally:
            unsearchable.chmod(0o755)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])


class TestNothingToCopy:
    @pytest.mark.parametrize("source_kind", ["no-source", "empty-source", "linked-slug-directory"])
    def test_returns_zero_without_a_destination_and_creates_no_projects_directory(self, tmp_path, source_kind):
        layout = _make_layout(tmp_path, {} if source_kind == "empty-source" else None)
        link_target = tmp_path / "linked-target"
        if source_kind == "linked-slug-directory":
            link_target.mkdir()
            (link_target / "elsewhere.jsonl").write_bytes(b"ELSEWHERE\n")
            layout.source.parent.mkdir(parents=True)
            os.symlink(link_target, layout.source)

        report = _run_step(tmp_path, layout)

        assert (report.rc, report.reason, report.transcripts) == (0, "", None)
        assert os.listdir(layout.account_dir) == []
        if source_kind == "linked-slug-directory":
            assert os.listdir(link_target) == ["elsewhere.jsonl"]


class TestEmptyWorktree:
    def test_an_empty_worktree_fails_the_step_and_copies_no_transcripts(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        seed_transcripts(layout.config_dir, "/unrelated/path", {"other.jsonl": b"other\n"})
        arguments = " ".join(shlex.quote(argument) for argument in ("", str(layout.config_dir), str(layout.account_dir)))

        run = run_lib_checked(
            tmp_path, layout.env, f"call_archive_transcripts {arguments}",
            account_dir=layout.account_dir, source_dir=layout.config_dir / "projects",
        )

        report = run.only
        assert (report.rc, report.reason, report.transcripts) == (1, reason["TRANSCRIPT_COPY_FAILED"], None)
        assert os.listdir(layout.account_dir) == []


_NON_ASCII_WORKTREE = "/café/w"
# Bash 5.2 writes `é` as one `-` per byte in the C locale and as one `-` in a UTF-8 locale.
_C_LOCALE_SLUG = "-caf---w"
_UTF8_LOCALE_SLUG = "-caf--w"


def _utf8_locale_writing_one_dash_for_a_non_ascii_character() -> str:
    return installed_locale_where(
        '[ "${1//[^A-Za-z0-9]/-}" = "-" ]', "\u00e9",
        absent_message="no installed locale makes bash write a non-ASCII character as one dash",
    )


def _run_non_ascii_step(tmp_path: Path, locale: str, seeded_slug: str) -> tuple[CallReport, Layout]:
    layout = _make_layout(tmp_path)
    seeded_source = seed_transcripts(layout.config_dir, seeded_slug, {_SESSION_FILE: _ORIGINAL_BYTES})
    run = run_lib_checked(
        tmp_path, {**layout.env, "LC_ALL": locale}, f"call_archive_transcripts {_step_arguments(layout, _NON_ASCII_WORKTREE)}",
        account_dir=layout.account_dir, source_dir=seeded_source,
    )
    return run.only, layout


class TestNonAsciiWorktreePath:
    def test_the_c_locale_writes_one_dash_per_byte_of_a_non_ascii_character(self, tmp_path):
        report, layout = _run_non_ascii_step(tmp_path, "C", _C_LOCALE_SLUG)

        destination = layout.account_dir / "projects" / _C_LOCALE_SLUG
        assert (report.rc, report.reason, report.transcripts) == (0, "", destination)
        assert archived_files(destination) == {_SESSION_FILE: _ORIGINAL_BYTES}

    def test_a_utf8_locale_writes_one_dash_for_a_non_ascii_character(self, tmp_path):
        report, layout = _run_non_ascii_step(
            tmp_path, _utf8_locale_writing_one_dash_for_a_non_ascii_character(), _UTF8_LOCALE_SLUG
        )

        destination = layout.account_dir / "projects" / _UTF8_LOCALE_SLUG
        assert (report.rc, report.reason, report.transcripts) == (0, "", destination)
        assert archived_files(destination) == {_SESSION_FILE: _ORIGINAL_BYTES}

    def test_the_c_locale_silently_misses_sessions_filed_under_the_utf8_slug(self, tmp_path):
        report, layout = _run_non_ascii_step(tmp_path, "C", _UTF8_LOCALE_SLUG)

        assert (report.rc, report.reason, report.transcripts) == (0, "", None)
        assert not (layout.account_dir / "projects" / _UTF8_LOCALE_SLUG).exists()


class TestRerun:
    def test_unchanged_source_returns_zero_and_writes_nothing_even_when_cp_and_mktemp_fail(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES, "session-one/agent.jsonl": b"agent\n"})
        assert _run_step(tmp_path, layout).rc == 0
        broken_env = env_with_shims(
            layout.env, tmp_path / "shims", {"cp": _failing_shim("cp"), "mktemp": _failing_shim("mktemp")}
        )

        report = _run_step(tmp_path, layout, env=broken_env)

        assert (report.rc, report.transcripts) == (0, layout.destination)
        assert archived_files(layout.destination) == {_SESSION_FILE: _ORIGINAL_BYTES, "session-one/agent.jsonl": b"agent\n"}

    @pytest.mark.parametrize("bytes_at_first_copy", [_BEFORE_BYTES, b""], ids=["non-empty-first", "zero-byte-first"])
    def test_grown_original_replaces_the_archive_copy(self, tmp_path, bytes_at_first_copy):
        layout = _make_layout(tmp_path, {_SESSION_FILE: bytes_at_first_copy})
        assert _run_step(tmp_path, layout).rc == 0
        archived = layout.destination / _SESSION_FILE
        seed_transcripts(layout.config_dir, _WORKTREE_PATH, {_SESSION_FILE: _ORIGINAL_BYTES})

        report = _run_step(tmp_path, layout, replaced=frozenset({archived}))

        assert (report.rc, report.reason) == (0, "")
        assert archived.read_bytes() == _ORIGINAL_BYTES
        assert archived.stat().st_mtime_ns == _MTIME_NS
        assert sorted(os.listdir(layout.destination)) == [_SESSION_FILE]


class TestDifferingArchiveCopy:
    @pytest.mark.parametrize(
        "archive_bytes", [b"bytes the original never held\n", _ORIGINAL_BYTES + b'{"turn":3}\n'],
        ids=["other-bytes", "longer-copy-holding-the-original-as-a-prefix"],
    )
    def test_original_goes_beside_the_archive_copy_at_its_utc_mtime_stamp_and_a_rerun_adds_nothing(
        self, tmp_path, archive_bytes
    ):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        archived = plant_archive_file(layout.destination / _SESSION_FILE, archive_bytes)
        beside = layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}"
        # A zone nine hours ahead of UTC, so a local-time stamp would read 2 March.
        zone_env = {**layout.env, "TZ": "<+09>-9"}
        original = layout.source / _SESSION_FILE
        assert _day_of_month(original, zone_env) != _day_of_month(original, zone_env, "-u"), (
            "the zone did not take effect, so a local-time stamp would pass this test"
        )

        first = _run_step(tmp_path, layout, env=zone_env)
        second = _run_step(tmp_path, layout, env=zone_env)

        assert (first.rc, first.reason, second.rc) == (0, "", 0)
        assert archived.read_bytes() == archive_bytes
        assert beside.read_bytes() == _ORIGINAL_BYTES
        assert sorted(os.listdir(layout.destination)) == [_SESSION_FILE, beside.name]

    def test_prefix_copy_already_beside_is_replaced_by_the_grown_original(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        plant_archive_file(layout.destination / _SESSION_FILE, b"bytes the original never held\n")
        beside = plant_archive_file(layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}", _BEFORE_BYTES)

        report = _run_step(tmp_path, layout, replaced=frozenset({beside}))

        assert (report.rc, report.reason) == (0, "")
        assert beside.read_bytes() == _ORIGINAL_BYTES

def _make_unplaceable_directory(archived: Path) -> None:
    archived.mkdir(mode=0o700)


def _make_unplaceable_fifo(archived: Path) -> None:
    os.mkfifo(archived, 0o600)


class TestUnplaceableName:
    def test_other_bytes_at_both_the_name_and_its_beside_name_fail_and_leave_every_archive_entry_alone(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES, "a-earlier-sibling.jsonl": b"earlier\n"})
        plant_archive_file(layout.destination / _SESSION_FILE, b"other bytes\n")
        beside = plant_archive_file(layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}", b"also other bytes\n")
        listing = [layout.source / "a-earlier-sibling.jsonl", layout.source / _SESSION_FILE]
        env = env_with_shims(layout.env, tmp_path / "shims", {"find": ordered_find_listing_body(listing)})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])
        assert (layout.destination / _SESSION_FILE).read_bytes() == b"other bytes\n"
        assert beside.read_bytes() == b"also other bytes\n"
        assert (layout.destination / "a-earlier-sibling.jsonl").read_bytes() == b"earlier\n"
        assert sorted(os.listdir(layout.destination)) == sorted([_SESSION_FILE, beside.name, "a-earlier-sibling.jsonl"])

    @pytest.mark.parametrize("make_entry", [_make_unplaceable_fifo, _make_unplaceable_directory], ids=["fifo", "directory"])
    def test_a_name_that_is_not_a_regular_file_fails_without_being_read(self, tmp_path, reason, make_entry):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        plant_archive_directory(layout.destination)
        unplaceable = layout.destination / _SESSION_FILE
        make_entry(unplaceable)
        read_marker = tmp_path / "entry-read"
        env = env_with_shims(layout.env, tmp_path / "shims", _shims_noting_reads_of(unplaceable, read_marker))

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])
        assert not read_marker.exists()

    def test_a_dangling_link_at_the_name_is_never_written_through(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        plant_archive_directory(layout.destination)
        link_target = tmp_path / "external" / "gone.jsonl"
        link_target.parent.mkdir()
        archived = layout.destination / _SESSION_FILE
        os.symlink(link_target, archived)

        report = _run_step(tmp_path, layout)

        # GNU `mv -n` refuses a dangling-link destination and BSD `mv -n` replaces the link, so each outcome is accepted.
        assert os.listdir(link_target.parent) == []
        assert os.listdir(layout.destination) == [_SESSION_FILE]
        if report.rc == 1:
            assert report.reason == reason["TRANSCRIPT_COPY_FAILED"]
            assert archived.is_symlink()
        else:
            assert report.rc == 0
            assert not archived.is_symlink()
            assert archived.read_bytes() == _ORIGINAL_BYTES

    @pytest.mark.parametrize(
        ("external_bytes", "link_survives", "beside_expected"),
        [
            (b"bytes the original never held\n", True, True),
            (_BEFORE_BYTES, False, False),
            (_ORIGINAL_BYTES, True, False),
        ],
        ids=["other-bytes-go-beside", "prefix-bytes-replace-the-link", "equal-bytes-read-as-archived"],
    )
    def test_a_link_to_an_external_file_is_never_written_through(
        self, tmp_path, external_bytes, link_survives, beside_expected
    ):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        plant_archive_directory(layout.destination)
        external = tmp_path / "external" / "target.jsonl"
        external.parent.mkdir()
        external.write_bytes(external_bytes)
        archived = layout.destination / _SESSION_FILE
        os.symlink(external, archived)

        report = _run_step(tmp_path, layout)

        beside = layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}"
        assert (report.rc, report.reason) == (0, "")
        assert external.read_bytes() == external_bytes
        assert archived.is_symlink() is link_survives
        assert beside.exists() is beside_expected
        if beside_expected:
            assert beside.read_bytes() == _ORIGINAL_BYTES
        if not link_survives:
            assert archived.read_bytes() == _ORIGINAL_BYTES

    def test_the_step_stops_at_its_first_failed_file_and_copies_no_later_file(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES, "later.jsonl": b"later\n"})
        plant_archive_file(layout.destination / _SESSION_FILE, b"other bytes\n")
        plant_archive_file(layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}", b"also other bytes\n")
        listing = [layout.source / _SESSION_FILE, layout.source / "later.jsonl"]
        env = env_with_shims(layout.env, tmp_path / "shims", {"find": ordered_find_listing_body(listing)})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])
        assert not (layout.destination / "later.jsonl").exists()


class TestFailingCommands:
    @pytest.mark.parametrize(
        ("tool", "body"),
        [
            ("cp", _failing_shim("cp")),
            ("touch", _failing_shim("touch")),
            ("mktemp", _failing_shim("mktemp")),
            ("mktemp", "exit 0"),
            ("cmp", 'case "$*" in *"/copy") echo "cmp: shim failure" >&2; exit 2;; esac\nexec "$REAL" "$@"'),
        ],
        ids=["cp-fails", "touch-fails", "mktemp-fails", "mktemp-prints-nothing", "cmp-errors-while-verifying"],
    )
    def test_each_failing_command_gives_the_copy_failed_reason_and_leaves_no_final_file(self, tmp_path, reason, tool, body):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})

        report = _run_step(tmp_path, layout, env=env_with_shims(layout.env, tmp_path / "shims", {tool: body}))

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])
        assert not (layout.destination / _SESSION_FILE).exists()

    def test_touch_receives_the_original_right_after_dash_r_and_the_staged_copy_last(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        arguments_file = tmp_path / "touch-arguments"
        record_arguments = f'printf \'%s\\n\' "$@" > {shlex.quote(str(arguments_file))}\nexec "$REAL" "$@"'
        env = env_with_shims(layout.env, tmp_path / "shims", {"touch": record_arguments})

        report = _run_step(tmp_path, layout, env=env)

        recorded = arguments_file.read_text().splitlines()
        assert report.rc == 0
        assert recorded[:2] == ["-r", str(layout.source / _SESSION_FILE)]
        assert recorded[-1].endswith("/copy")
        assert Path(recorded[-1]).parent.name.startswith(STAGING_DIRECTORY_PREFIX)

    def test_a_cp_that_writes_other_bytes_gives_the_mismatch_reason(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        env = env_with_shims(layout.env, tmp_path / "shims", {"cp": '"$REAL" "$@" && printf x >> "$3"'})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_MISMATCH"])
        assert not (layout.destination / _SESSION_FILE).exists()

    @pytest.mark.parametrize(
        "prefix_length", [len(_BEFORE_BYTES), 0], ids=["copy-is-a-non-empty-prefix", "copy-is-empty"]
    )
    def test_a_cp_that_stops_short_of_the_original_gives_the_mismatch_reason(self, tmp_path, reason, prefix_length):
        # A session that grows while `cp` runs leaves a copy holding only the bytes read before the growth.
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        # dd, not `head -c`, because BSD head rejects a count of 0.
        stops_short = f'"$REAL" "$@" && dd if="$2" of="$3" bs=1 count={prefix_length} 2>/dev/null'
        env = env_with_shims(layout.env, tmp_path / "shims", {"cp": stops_short})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_MISMATCH"])
        assert not (layout.destination / _SESSION_FILE).exists()

    def test_a_mismatch_over_a_listing_larger_than_the_pipe_buffer_still_returns_and_cleans_up(self, tmp_path, reason):
        crowded_names = {f"{index:04d}-{'n' * 120}.jsonl": b"x" for index in range(900)}
        layout = _make_layout(tmp_path, crowded_names)
        env = env_with_shims(layout.env, tmp_path / "shims", {"cp": '"$REAL" "$@" && printf x >> "$3"'})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_MISMATCH"])

    def test_a_failing_date_fails_when_the_name_holds_other_bytes(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        plant_archive_file(layout.destination / _SESSION_FILE, b"other bytes\n")
        env = env_with_shims(layout.env, tmp_path / "shims", {"date": date_shim_body(failing_format=STAMP_DATE_FORMAT)})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])

    def test_a_find_that_fails_after_a_real_listing_fails_the_step(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        env = env_with_shims(layout.env, tmp_path / "shims", {"find": FIND_FAILS_AFTER_LISTING_BODY})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])

    def test_a_mkdir_failing_under_projects_gives_the_directory_reason(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        failing_mkdir = 'case "$*" in */projects/*) echo "mkdir: shim failure" >&2; exit 1;; esac\nexec "$REAL" "$@"'
        env = env_with_shims(layout.env, tmp_path / "shims", {"mkdir": failing_mkdir})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["DIRECTORY"])

    def test_a_mkdir_that_made_the_directory_before_failing_passes_the_recheck(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        mkdir_that_fails_after_making = '"$REAL" "$@"\ncase "$*" in */projects/*) echo "mkdir: shim failure" >&2; exit 1;; esac'
        env = env_with_shims(layout.env, tmp_path / "shims", {"mkdir": mkdir_that_fails_after_making})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (0, "")
        assert (layout.destination / _SESSION_FILE).read_bytes() == _ORIGINAL_BYTES


class TestCapKilledCalls:
    @pytest.mark.timing
    @pytest.mark.parametrize(
        ("tool", "stalled_arguments", "archive_prefix"),
        [("mkdir", "*/projects/*", False), ("mktemp", "*", False), ("mv", r"-n\ *", False), ("mv", r"-f\ *", True)],
        ids=["mkdir", "mktemp", "mv-into-an-absent-name", "mv-over-a-prefix-copy"],
    )
    def test_a_call_outliving_the_cap_gives_the_stalled_reason(
        self, tmp_path, reason, tool, stalled_arguments, archive_prefix
    ):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        if archive_prefix:
            plant_archive_file(layout.destination / _SESSION_FILE, _BEFORE_BYTES)
        shim_dir = tmp_path / "shims"
        shim_dir.mkdir()
        if not write_scaled_timeout_shim(shim_dir):
            pytest.skip("neither timeout(1) nor gtimeout(1) available — BSD/macOS without coreutils")
        stall = f'case "$*" in {stalled_arguments}) exec sleep {scaled_shim_sleep(10)};; esac\nexec "$REAL" "$@"'
        env = env_with_shims(layout.env, shim_dir, {tool: stall})

        with assert_cap_engaged(shim_dir, production_cap=5):
            report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["STALLED"])
        archived = layout.destination / _SESSION_FILE
        if archive_prefix:
            assert archived.read_bytes() == _BEFORE_BYTES
        else:
            assert not archived.exists()


class TestListingNeverOpened:
    def test_a_stale_background_pid_cannot_make_an_unopened_listing_read_as_empty(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        arguments = _step_arguments(layout)
        # With three descriptors allowed the listing's pipe cannot be made, so `$!` still names the job that exited before.
        # Stderr is parked on fd 5 first, because the shell reports the failed substitution there.
        body = "\n".join([
            "rc=0",
            ': >"$CALL_STDOUT_FILE"',
            "true &",
            "exited_job=$!",
            'while kill -0 "$exited_job" 2>/dev/null; do :; done',
            "BRANCH_RECORDS_REASON=''",
            "BRANCH_RECORDS_TRANSCRIPTS=''",
            "exec 5>&2 2>/dev/null",
            "open_file_limit=$(ulimit -S -n)",
            "ulimit -S -n 3",
            f"_branch_records_archive_transcripts {arguments} || rc=$?",
            'ulimit -S -n "$open_file_limit"',
            "exec 2>&5 5>&-",
            'report_call "$rc"',
        ])

        report = run_lib_checked(tmp_path, layout.env, body, account_dir=layout.account_dir, source_dir=layout.source).only

        assert (report.rc, report.reason, report.transcripts) == (1, reason["TRANSCRIPT_COPY_FAILED"], None)
        assert os.listdir(layout.account_dir) == []


class TestStagingDirectoryModes:
    def test_the_staging_directory_and_its_copy_have_no_group_or_other_mode_bit_while_the_copy_is_verified(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        listing_file = tmp_path / "staging-listing"
        # The cmp that verifies the copy is the only call whose last operand ends in /copy.
        record_modes = (
            'case "$*" in *"/copy")\n  for last_operand; do :; done\n'
            f'  ls -ld -- "${{last_operand%/*}}" "$last_operand" > {shlex.quote(str(listing_file))};;\nesac\nexec "$REAL" "$@"'
        )
        env = env_with_shims(layout.env, tmp_path / "shims", {"cmp": record_modes})

        report = _run_step(tmp_path, layout, env=env)

        assert report.rc == 0
        listed_modes = [line.split()[0] for line in listing_file.read_text().splitlines()]
        assert len(listed_modes) == 2
        for mode in listed_modes:
            assert mode[4:10] == "------", mode


class TestStagingDirectory:
    def test_a_seeded_staging_directory_and_a_foreign_one_printed_by_a_failing_mktemp_keep_their_copy(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        plant_archive_file(layout.account_dir / f"{STAGING_DIRECTORY_PREFIX}sibling" / "copy", b"a sibling run's copy\n")
        foreign = layout.account_dir / f"{STAGING_DIRECTORY_PREFIX}foreign"
        plant_archive_file(foreign / "copy", b"a directory this call never made\n")
        printing_foreign_then_failing = f"printf '%s\\n' {shlex.quote(str(foreign))}\n{_failing_shim('mktemp')}"
        env = env_with_shims(layout.env, tmp_path / "shims", {"mktemp": printing_foreign_then_failing})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])
        assert (foreign / "copy").read_bytes() == b"a directory this call never made\n"

    @pytest.mark.parametrize(
        ("cp_body", "expected_rc"),
        [(None, 0), ('"$REAL" "$@" && printf x >> "$3"', 1)],
        ids=["successful-copy", "cp-writes-other-bytes"],
    )
    def test_the_call_removes_only_its_own_staging_directory_beside_a_sibling_and_an_empty_one(
        self, tmp_path, cp_body, expected_rc
    ):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        sibling_bytes = b"a sibling run's copy\n"
        sibling_name = f"{STAGING_DIRECTORY_PREFIX}sibling"
        empty_name = f"{STAGING_DIRECTORY_PREFIX}empty"
        sibling_copy = plant_archive_file(layout.account_dir / sibling_name / "copy", sibling_bytes)
        empty_staging = plant_archive_directory(layout.account_dir / empty_name)
        env = layout.env if cp_body is None else env_with_shims(layout.env, tmp_path / "shims", {"cp": cp_body})

        report = _run_step(tmp_path, layout, env=env)

        assert report.rc == expected_rc
        assert sibling_copy.read_bytes() == sibling_bytes
        assert stat.S_IMODE(sibling_copy.stat().st_mode) == 0o600
        assert os.listdir(empty_staging) == []
        assert sorted(
            name for name in os.listdir(layout.account_dir) if name.startswith(STAGING_DIRECTORY_PREFIX)
        ) == [empty_name, sibling_name]

    def test_no_staging_directory_is_made_when_every_file_is_already_archived(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        assert _run_step(tmp_path, layout).rc == 0
        record_run = f"touch {shlex.quote(str(tmp_path / 'mktemp-ran'))}\nexec \"$REAL\" \"$@\""
        env = env_with_shims(layout.env, tmp_path / "shims", {"mktemp": record_run})

        report = _run_step(tmp_path, layout, env=env)

        assert report.rc == 0
        assert not (tmp_path / "mktemp-ran").exists()


def _mv_that_plants_once(planted_kind: str, planted_bytes: bytes, exit_status: int, marker: Path) -> str:
    if planted_kind == "directory":
        plant = 'mkdir -m 700 -- "$4"'
    else:
        plant = f'( umask 077; printf %s {shlex.quote(planted_bytes.decode())} > "$4" )'
    return (
        f'if [ ! -e {shlex.quote(str(marker))} ]; then\n  : > {shlex.quote(str(marker))}\n  {plant}\n'
        f'  echo "mv: shim refusal" >&2\n  exit {exit_status}\nfi\n'
        'exec "$REAL" "$@"'
    )


class TestMoveOutcomeIsJudgedOnDisk:
    @pytest.mark.parametrize("archived_prefix", [None, _BEFORE_BYTES], ids=["name-absent", "name-holds-a-prefix-copy"])
    def test_an_mv_that_exits_zero_without_moving_fails_the_step(self, tmp_path, reason, archived_prefix):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        if archived_prefix is not None:
            plant_archive_file(layout.destination / _SESSION_FILE, archived_prefix)
        env = env_with_shims(layout.env, tmp_path / "shims", {"mv": "exit 0"})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])
        if archived_prefix is None:
            assert not (layout.destination / _SESSION_FILE).exists()

    @pytest.mark.parametrize("exit_status", [0, 1])
    @pytest.mark.parametrize(
        ("planted_bytes", "expected_name_bytes", "expected_beside"),
        [
            (b"bytes the original never held\n", b"bytes the original never held\n", True),
            (_ORIGINAL_BYTES, _ORIGINAL_BYTES, False),
            (_BEFORE_BYTES, _ORIGINAL_BYTES, False),
        ],
        ids=["other-bytes-go-beside", "full-original-stays", "prefix-is-replaced"],
    )
    def test_a_name_planted_just_before_mv_runs_is_judged_by_what_it_holds(
        self, tmp_path, planted_bytes, expected_name_bytes, expected_beside, exit_status
    ):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        planted_shim = _mv_that_plants_once("file", planted_bytes, exit_status, tmp_path / "planted-once")
        env = env_with_shims(layout.env, tmp_path / "shims", {"mv": planted_shim})

        # The planted file is not in the pre-call capture, so only the call's own writes are held to the post-conditions.
        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (0, "")
        assert (layout.destination / _SESSION_FILE).read_bytes() == expected_name_bytes
        beside = layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}"
        assert beside.exists() is expected_beside
        if expected_beside:
            assert beside.read_bytes() == _ORIGINAL_BYTES

    def test_mv_leaves_other_bytes_that_appear_at_the_name_as_it_runs_and_the_original_lands_beside(self, tmp_path):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        planted_bytes = b"bytes the original never held\n"
        marker = tmp_path / "planted-once"
        # The shim plants once and then runs the real `mv`, so only its `-n` keeps the planted bytes.
        plant_then_real_mv = (
            f'if [ ! -e {shlex.quote(str(marker))} ]; then\n  : > {shlex.quote(str(marker))}\n'
            f'  ( umask 077; printf %s {shlex.quote(planted_bytes.decode())} > "${{@: -1}}" )\nfi\n'
            'exec "$REAL" "$@"'
        )
        env = env_with_shims(layout.env, tmp_path / "shims", {"mv": plant_then_real_mv})

        report = _run_step(tmp_path, layout, env=env)

        beside = layout.destination / f"{_SESSION_FILE}.{TRANSCRIPT_STAMP}"
        assert (report.rc, report.reason) == (0, "")
        assert (layout.destination / _SESSION_FILE).read_bytes() == planted_bytes
        assert beside.read_bytes() == _ORIGINAL_BYTES

    def test_a_directory_planted_just_before_mv_runs_fails_the_step(self, tmp_path, reason):
        layout = _make_layout(tmp_path, {_SESSION_FILE: _ORIGINAL_BYTES})
        planted_directory_shim = _mv_that_plants_once("directory", b"", 0, tmp_path / "planted-once")
        env = env_with_shims(layout.env, tmp_path / "shims", {"mv": planted_directory_shim})

        report = _run_step(tmp_path, layout, env=env)

        assert (report.rc, report.reason) == (1, reason["TRANSCRIPT_COPY_FAILED"])


class TestByteIsPrefix:
    @staticmethod
    def _answer(
        tmp_path: Path,
        shell_options: str,
        short: bytes,
        long: bytes,
        *,
        tools: dict[str, str] | None = None,
    ) -> int:
        short_path, long_path = tmp_path / "short", tmp_path / "long"
        short_path.write_bytes(short)
        long_path.write_bytes(long)
        env = env_with_shims(build_archive_env(tmp_path), tmp_path / "shims", tools or {})
        body = (
            f'rc=0; _branch_records_is_byte_prefix {shlex.quote(str(short_path))} {shlex.quote(str(long_path))} '
            '>"$CALL_STDOUT_FILE" || rc=$?\nreport_call "$rc"'
        )
        return run_lib_checked(tmp_path, env, body, shell_options).only.rc

    @pytest.mark.parametrize(
        ("short", "long", "expected_rc"),
        [
            (b"abc", b"abc", 0),
            (b"ab", b"abcd", 0),
            (b"", b"abcd", 0),
            (b"abcd", b"ab", 1),
            (b"abd", b"abcd", 1),
            (b"a\x00", b"ab", 1),
            (b"a\x00b", b"ab\x00", 1),
            (b"\x00\xff\r\n", b"\x00\xff\r\nz", 0),
        ],
        ids=[
            "equal",
            "proper-prefix",
            "empty-short",
            "short-longer-than-long",
            "last-byte-differs",
            "nul-byte-differs",
            "nul-position-differs",
            "nul-high-byte-and-crlf-prefix",
        ],
    )
    def test_answers_by_the_bytes(self, tmp_path, status_shell_options, short, long, expected_rc):
        assert self._answer(tmp_path, status_shell_options, short, long) == expected_rc

    def test_an_empty_short_answers_yes_even_when_head_fails(self, tmp_path, status_shell_options):
        assert self._answer(tmp_path, status_shell_options, b"", b"abcd", tools={"head": _failing_shim("head")}) == 0

    def test_a_failing_head_answers_no_even_when_it_printed_the_right_bytes(self, tmp_path, status_shell_options):
        failing_after_output = '"$REAL" "$@"; echo "head: shim failure" >&2; exit 1'

        assert self._answer(tmp_path, status_shell_options, b"ab", b"abcd", tools={"head": failing_after_output}) == 1
