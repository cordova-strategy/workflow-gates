"""Tests for review_ledger's archived copies: the copy-name rule, stem grouping, the one-stem history and LedgerArchive.

Every row built here carries its own content-derived `id`, as the writer's rows do, because two rows built from
`_ledger_row`'s defaults are equal dicts. The exceptions are the id-less skip cases.
"""
import hashlib
import json
import os
from pathlib import Path

import _branch_records
import pytest
from transcript_analysis import review_ledger

from . import _branch_records_helpers as records_helpers
from ._branch_records_helpers import (
    LEDGER_DIRNAME,
    SECOND_MTIME,
    SECOND_MTIME_STAMP,
    TRANSCRIPT_MTIME_SECONDS,
    TRANSCRIPT_STAMP,
    build_archive_env,
    ledger_copy_name,
    ledger_copy_path,
    requires_non_root,
    run_archive_ledger,
)
from ._ledger_reader_helpers import (
    HOSTILE_LINES,
    LINES_OVER_DECODER_LIMITS,
    append_finding,
    init_repo_with_seeded_session,
)
from .conftest import _ledger_row

# The autouse fixture applies only where the test module binds it, and an import would trip F401.
process_isolation = records_helpers.process_isolation

# Bound at import, so the unset-HOME test reaches the real HOME-reading function even if a fixture replaces `_archive_home`.
_ARCHIVE_HOME_AT_IMPORT = review_ledger._archive_home

_REPO_HASH = "a" * 64
_BRANCH_HASH = "b" * 64
_STEM = f"{_REPO_HASH}.sess-1"
_FIRST_STAMP = "20260301T100000Z"
_SECOND_STAMP = "20260302T100000Z"
_LIVE = None


def _row(finding: str, *, with_id: bool = True) -> dict:
    row_id = hashlib.sha256(finding.encode()).hexdigest()[:12] if with_id else None
    return _ledger_row(round=1, disposition="ADDRESS", finding=finding, id=row_id)


def _text(findings: list[str], *, with_ids: bool = True) -> str:
    return "".join(json.dumps(_row(finding, with_id=with_ids)) + "\n" for finding in findings)


def _write_stem(
    directory: Path, copies: list[tuple[str, list[str] | str]], live: list[str] | str | None, *, with_ids: bool = True,
) -> review_ledger.LedgerFile:
    """Writes a stem's copies and live file, a `str` member being raw text, and groups them as the readers do."""
    copy_directory = directory / "copies"
    live_directory = directory / "live"
    copy_directory.mkdir()
    live_directory.mkdir()

    def member_text(content: list[str] | str) -> str:
        return content if isinstance(content, str) else _text(content, with_ids=with_ids)

    copy_files = []
    for stamp, content in copies:
        copy_file = copy_directory / ledger_copy_name(_STEM, stamp)
        copy_file.write_text(member_text(content))
        copy_files.append(copy_file)
    live_files = []
    if live is not None:
        live_file = live_directory / f"{_STEM}.jsonl"
        live_file.write_text(member_text(live))
        live_files.append(live_file)
    (ledger_file,) = review_ledger.group_ledger_files(live_files, copy_files)
    return ledger_file


def _read(ledger_file: review_ledger.LedgerFile) -> review_ledger.LedgerHistory:
    return review_ledger.read_ledger_file(ledger_file, review_ledger._read_ledger_rows_from_file)


def _stamped_findings(history: review_ledger.LedgerHistory) -> list[tuple[str | None, str]]:
    return [(stamp, row["finding"]) for stamp, row in history.rows]


def _append_finding(repo: Path, home: Path, round_number: int) -> None:
    result = append_finding(repo, home, f"finding {round_number}", round_number)
    assert result.returncode == 0, result.stderr


class TestCopyNameRule:
    @pytest.mark.parametrize(
        "copy_name",
        [
            pytest.param(f"{_REPO_HASH}.{_BRANCH_HASH}.{_FIRST_STAMP}.jsonl", id="branch-keyed"),
            pytest.param(f"{_REPO_HASH}.Sess_1-A.{_FIRST_STAMP}.jsonl", id="session-keyed"),
        ],
    )
    def test_a_name_the_writer_makes_joins_its_stem(self, tmp_path, copy_name):
        copy_file = tmp_path / copy_name

        grouped = review_ledger.group_ledger_files([], [copy_file])

        stem = copy_name.removesuffix(f".{_FIRST_STAMP}.jsonl")
        assert grouped == [review_ledger.LedgerFile(name=f"{stem}.jsonl", copies=[copy_file], live=None)]

    @pytest.mark.parametrize(
        "copy_name",
        [
            pytest.param(f"{_REPO_HASH}.sess-1.2026-03-01.jsonl", id="bad-stamp"),
            pytest.param(f"{_REPO_HASH}.{_FIRST_STAMP}.jsonl", id="stem-without-a-dot"),
            pytest.param(f"{_REPO_HASH}.a.b.{_FIRST_STAMP}.jsonl", id="stem-with-two-dots"),
            pytest.param(f"{'A' * 64}.sess-1.{_FIRST_STAMP}.jsonl", id="uppercase-hex"),
            pytest.param(f"{'a' * 63}.sess-1.{_FIRST_STAMP}.jsonl", id="63-digit-hash"),
            pytest.param(f"{_REPO_HASH}.sess\x1b1.{_FIRST_STAMP}.jsonl", id="session-holding-escape"),
            pytest.param(f"{_REPO_HASH}.sess\n1.{_FIRST_STAMP}.jsonl", id="session-holding-newline"),
            pytest.param(
                f"{_REPO_HASH}.sess\N{RIGHT-TO-LEFT OVERRIDE}1.{_FIRST_STAMP}.jsonl", id="session-holding-bidi-override",
            ),
            pytest.param(f"{_REPO_HASH}.sess 1.{_FIRST_STAMP}.jsonl", id="session-holding-space"),
            pytest.param(f"{_REPO_HASH}.sess-1.2026030\N{ARABIC-INDIC DIGIT ONE}T100000Z.jsonl", id="non-ascii-digit-in-stamp"),
            pytest.param(f"{_REPO_HASH}.sess-1.{_FIRST_STAMP}.jsonl\n", id="trailing-newline"),
        ],
    )
    def test_any_other_name_is_skipped_without_a_stem(self, tmp_path, copy_name):
        assert review_ledger.group_ledger_files([], [tmp_path / copy_name]) == []


class TestGroupLedgerFiles:
    def test_a_live_only_stem_has_no_copies(self, tmp_path):
        live_file = tmp_path / f"{_STEM}.jsonl"

        grouped = review_ledger.group_ledger_files([live_file], [])

        assert grouped == [review_ledger.LedgerFile(name=f"{_STEM}.jsonl", copies=[], live=live_file)]

    def test_a_copy_only_stem_has_no_live_file(self, tmp_path):
        copy_file = tmp_path / ledger_copy_name(_STEM, _FIRST_STAMP)

        grouped = review_ledger.group_ledger_files([], [copy_file])

        assert grouped == [review_ledger.LedgerFile(name=f"{_STEM}.jsonl", copies=[copy_file], live=None)]

    def test_a_stem_with_both_lists_its_copies_in_stamp_order(self, tmp_path):
        live_file = tmp_path / f"{_STEM}.jsonl"
        older_copy = tmp_path / ledger_copy_name(_STEM, _FIRST_STAMP)
        newer_copy = tmp_path / ledger_copy_name(_STEM, _SECOND_STAMP)

        grouped = review_ledger.group_ledger_files([live_file], [newer_copy, older_copy])

        assert grouped == [
            review_ledger.LedgerFile(name=f"{_STEM}.jsonl", copies=[older_copy, newer_copy], live=live_file)
        ]

    def test_stems_are_sorted_by_name_whatever_order_the_files_arrive_in(self, tmp_path):
        stem_a, stem_b, stem_c = (f"{_REPO_HASH}.sess-{letter}" for letter in "abc")
        live_b = tmp_path / f"{stem_b}.jsonl"
        live_a = tmp_path / f"{stem_a}.jsonl"
        copy_c = tmp_path / ledger_copy_name(stem_c, _FIRST_STAMP)
        copy_a = tmp_path / ledger_copy_name(stem_a, _FIRST_STAMP)

        grouped = review_ledger.group_ledger_files([live_b, live_a], [copy_c, copy_a])

        assert grouped == [
            review_ledger.LedgerFile(name=f"{stem_a}.jsonl", copies=[copy_a], live=live_a),
            review_ledger.LedgerFile(name=f"{stem_b}.jsonl", copies=[], live=live_b),
            review_ledger.LedgerFile(name=f"{stem_c}.jsonl", copies=[copy_c], live=None),
        ]

    def test_a_live_file_with_a_two_dot_name_stays_its_own_stem_beside_the_copy_of_its_prefix(self, tmp_path):
        two_dot_live_file = tmp_path / f"{_REPO_HASH}.a.b.jsonl"
        copy_file = tmp_path / ledger_copy_name(f"{_REPO_HASH}.a", _FIRST_STAMP)

        grouped = review_ledger.group_ledger_files([two_dot_live_file], [copy_file])

        assert grouped == [
            review_ledger.LedgerFile(name=f"{_REPO_HASH}.a.b.jsonl", copies=[], live=two_dot_live_file),
            review_ledger.LedgerFile(name=f"{_REPO_HASH}.a.jsonl", copies=[copy_file], live=None),
        ]


def _skip_case(case_id, copies, live, expected_rows, expected_skipped, *, with_ids=True):
    return pytest.param(copies, live, with_ids, expected_rows, expected_skipped, id=case_id)


_TORN_COPY = _text(["a"]) + '{"finding": "b'

_SKIP_CASES = [
    _skip_case(
        "copy-is-a-leading-run-of-the-live-file",
        [(_FIRST_STAMP, ["a", "b"])], ["a", "b", "c"],
        [(_LIVE, "a"), (_LIVE, "b"), (_LIVE, "c")], 1,
    ),
    _skip_case(
        "copy-shares-only-its-first-row-then-diverges",
        [(_FIRST_STAMP, ["a", "b"])], ["a", "c"],
        [(_FIRST_STAMP, "a"), (_FIRST_STAMP, "b"), (_LIVE, "a"), (_LIVE, "c")], 0,
    ),
    _skip_case(
        "copy-overlaps-the-live-file-in-its-middle",
        [(_FIRST_STAMP, ["b", "c"])], ["a", "b", "c", "d"],
        [(_FIRST_STAMP, "b"), (_FIRST_STAMP, "c"), (_LIVE, "a"), (_LIVE, "b"), (_LIVE, "c"), (_LIVE, "d")], 0,
    ),
    _skip_case(
        "copy-overlaps-the-live-file-at-its-end",
        [(_FIRST_STAMP, ["c", "d"])], ["a", "b", "c", "d"],
        [(_FIRST_STAMP, "c"), (_FIRST_STAMP, "d"), (_LIVE, "a"), (_LIVE, "b"), (_LIVE, "c"), (_LIVE, "d")], 0,
    ),
    _skip_case(
        "disjoint-segments-concatenate-in-stamp-order",
        [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, ["b"])], ["c"],
        [(_FIRST_STAMP, "a"), (_SECOND_STAMP, "b"), (_LIVE, "c")], 0,
    ),
    _skip_case(
        "copy-is-a-leading-run-of-the-next-copy-then-a-disjoint-live-file",
        [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, ["a", "b"])], ["c"],
        [(_SECOND_STAMP, "a"), (_SECOND_STAMP, "b"), (_LIVE, "c")], 1,
    ),
    _skip_case(
        "disjoint-first-copy-then-a-second-that-is-a-leading-run-of-the-live-file",
        [(_FIRST_STAMP, ["x"]), (_SECOND_STAMP, ["a"])], ["a", "b"],
        [(_FIRST_STAMP, "x"), (_LIVE, "a"), (_LIVE, "b")], 1,
    ),
    _skip_case(
        "older-longer-copy-and-newer-shorter-copy-beside-a-longer-live-file",
        [(_FIRST_STAMP, ["a", "b", "c"]), (_SECOND_STAMP, ["a", "b"])], ["a", "b", "c", "d"],
        [(_LIVE, "a"), (_LIVE, "b"), (_LIVE, "c"), (_LIVE, "d")], 2,
    ),
    _skip_case(
        "older-longer-copy-and-newer-shorter-copy-without-a-live-file-and-without-row-ids",
        [(_FIRST_STAMP, ["a", "b", "c"]), (_SECOND_STAMP, ["a", "b"])], None,
        [(_FIRST_STAMP, "a"), (_FIRST_STAMP, "b"), (_FIRST_STAMP, "c")], 1, with_ids=False,
    ),
    _skip_case(
        "two-disjoint-copies-without-a-live-file-and-without-row-ids-are-both-kept",
        [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, ["b"])], None,
        [(_FIRST_STAMP, "a"), (_SECOND_STAMP, "b")], 0, with_ids=False,
    ),
    _skip_case(
        "copy-diverging-from-the-live-file-without-row-ids-is-kept",
        [(_FIRST_STAMP, ["a", "b"])], ["a", "c"],
        [(_FIRST_STAMP, "a"), (_FIRST_STAMP, "b"), (_LIVE, "a"), (_LIVE, "c")], 0, with_ids=False,
    ),
    _skip_case(
        "live-file-that-is-a-leading-run-of-a-copy-is-kept",
        [(_FIRST_STAMP, ["a", "b"])], ["a"],
        [(_FIRST_STAMP, "a"), (_FIRST_STAMP, "b"), (_LIVE, "a")], 0,
    ),
    _skip_case(
        "empty-live-file-beside-a-copy-is-kept-and-adds-no-rows", [(_FIRST_STAMP, ["a"])], [],
        [(_FIRST_STAMP, "a")], 0,
    ),
    _skip_case(
        "two-copies-with-equal-rows-keep-the-later",
        [(_FIRST_STAMP, ["a", "b"]), (_SECOND_STAMP, ["a", "b"])], None,
        [(_SECOND_STAMP, "a"), (_SECOND_STAMP, "b")], 1,
    ),
    _skip_case(
        "copy-with-the-same-rows-as-the-live-file-is-skipped",
        [(_FIRST_STAMP, ["a", "b"])], ["a", "b"],
        [(_LIVE, "a"), (_LIVE, "b")], 1,
    ),
    _skip_case(
        "copy-with-the-same-rows-as-the-live-file-before-a-later-disjoint-copy",
        [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, ["b"])], ["a"],
        [(_SECOND_STAMP, "b"), (_LIVE, "a")], 1,
    ),
    _skip_case("empty-copy-before-the-live-file", [(_FIRST_STAMP, [])], ["a"], [(_LIVE, "a")], 1),
    _skip_case("empty-copy-alone-has-nothing-to-compare", [(_FIRST_STAMP, [])], None, [], 0),
    _skip_case(
        "empty-last-copy-after-a-non-empty-one", [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, [])], None,
        [(_FIRST_STAMP, "a")], 1,
    ),
    _skip_case(
        "copy-cut-mid-row-is-a-leading-run", [(_FIRST_STAMP, _TORN_COPY)], ["a", "b"],
        [(_LIVE, "a"), (_LIVE, "b")], 1,
    ),
    _skip_case(
        "copy-cut-at-a-row-boundary-is-a-leading-run", [(_FIRST_STAMP, ["a"])], ["a", "b"],
        [(_LIVE, "a"), (_LIVE, "b")], 1,
    ),
]


class TestReadLedgerFile:
    @pytest.mark.parametrize(("copies", "live", "with_ids", "expected_rows", "expected_skipped"), _SKIP_CASES)
    def test_skips_a_copy_that_another_opened_member_begins_with_and_keeps_the_rest_in_history_order(
        self, tmp_path, copies, live, with_ids, expected_rows, expected_skipped,
    ):
        ledger_file = _write_stem(tmp_path, copies, live, with_ids=with_ids)

        history = _read(ledger_file)

        assert _stamped_findings(history) == expected_rows
        assert history.leading_copies_skipped == expected_skipped
        assert history.unopened_members == []
        assert history.any_member_opened is True

    @staticmethod
    def _reader_that_fails_to_open(unread_member: Path):
        def read_member(member_path: Path):
            if member_path == unread_member:
                return [], False
            return review_ledger._read_ledger_rows_from_file(member_path)

        return read_member

    @staticmethod
    def _reader_that_returns_rows_but_reports_unopened(unread_member: Path):
        """Reads every member for real but reports `unread_member` as unopened while still returning its rows.

        `_read_ledger_rows_from_file` never pairs rows with `opened=False`. The pairing lets a comparison that wrongly
        included an unread member see its rows.
        """
        def read_member(member_path: Path):
            rows, opened = review_ledger._read_ledger_rows_from_file(member_path)
            return rows, opened and member_path != unread_member

        return read_member

    def test_a_member_the_reader_does_not_open_is_counted_unread_and_the_other_members_rows_are_kept(self, tmp_path):
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, ["x"])], ["b"])
        unread_copy = ledger_file.copies[1]

        history = review_ledger.read_ledger_file(ledger_file, self._reader_that_fails_to_open(unread_copy))

        assert _stamped_findings(history) == [(_FIRST_STAMP, "a"), (_LIVE, "b")]
        assert history.unopened_members == [unread_copy]
        assert history.leading_copies_skipped == 0
        assert history.any_member_opened is True

    def test_an_unread_member_is_left_out_of_the_comparison(self, tmp_path):
        """Were the unread copy compared as an empty member, it would equal the empty first copy and, being
        later, cause that copy to be skipped."""
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, []), (_SECOND_STAMP, ["x"])], None)
        unread_copy = ledger_file.copies[1]

        history = review_ledger.read_ledger_file(ledger_file, self._reader_that_fails_to_open(unread_copy))

        assert _stamped_findings(history) == []
        assert history.unopened_members == [unread_copy]
        assert history.leading_copies_skipped == 0
        assert history.any_member_opened is True

    def test_a_symlink_named_like_a_copy_is_counted_unread_and_never_passed_to_the_reader(self, tmp_path):
        target = tmp_path / "target.jsonl"
        target.write_text(_text(["a"]))
        link = tmp_path / ledger_copy_name(_STEM, _FIRST_STAMP)
        link.symlink_to(target)
        (ledger_file,) = review_ledger.group_ledger_files([], [link])
        read_paths: list[Path] = []

        def read_member(member_path: Path):
            read_paths.append(member_path)
            return [], True

        history = review_ledger.read_ledger_file(ledger_file, read_member)

        assert read_paths == []
        assert history.unopened_members == [link]
        assert history.rows == []
        assert history.leading_copies_skipped == 0
        assert history.any_member_opened is False

    def test_an_unread_live_file_is_left_out_of_the_comparison_so_a_copy_that_begins_it_is_kept(self, tmp_path):
        """Were the live file's rows compared despite its unread report, the copy would be skipped as a leading run
        of them. The reader hands those rows over with `opened=False`, which the real reader never does."""
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, ["a"])], ["a", "b"])

        history = review_ledger.read_ledger_file(
            ledger_file, self._reader_that_returns_rows_but_reports_unopened(ledger_file.live),
        )

        assert _stamped_findings(history) == [(_FIRST_STAMP, "a")]
        assert history.unopened_members == [ledger_file.live]
        assert history.leading_copies_skipped == 0
        assert history.any_member_opened is True

    def test_an_unread_live_file_is_not_compared_as_an_empty_member_so_an_empty_copy_is_kept(self, tmp_path):
        """Were the unread live file compared as empty, it would equal the empty copy and, being later, skip it."""
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, [])], ["a"])

        history = review_ledger.read_ledger_file(ledger_file, self._reader_that_fails_to_open(ledger_file.live))

        assert _stamped_findings(history) == []
        assert history.unopened_members == [ledger_file.live]
        assert history.leading_copies_skipped == 0
        assert history.any_member_opened is True

    def test_a_symlinked_live_file_is_still_passed_to_the_reader_which_owns_the_live_file_check(self, tmp_path):
        target = tmp_path / "target.jsonl"
        target.write_text(_text(["a"]))
        live_link = tmp_path / f"{_STEM}.jsonl"
        live_link.symlink_to(target)
        (ledger_file,) = review_ledger.group_ledger_files([live_link], [])
        read_paths: list[Path] = []

        def read_member(member_path: Path):
            read_paths.append(member_path)
            return [], False

        history = review_ledger.read_ledger_file(ledger_file, read_member)

        assert read_paths == [live_link]
        assert history.unopened_members == [live_link]
        assert history.any_member_opened is False

    @staticmethod
    def _row_nested_to(depth: int) -> dict:
        """A fresh row each call, so `==` between two of them descends the whole nesting instead of stopping on identity."""
        nested: dict = {}
        for _ in range(depth):
            nested = {"a": nested}
        return {**_row("a"), "nested": nested}

    @classmethod
    def _depth_past_the_comparison_limit(cls) -> int:
        for depth in (2**power for power in range(10, 20)):
            try:
                assert cls._row_nested_to(depth) == cls._row_nested_to(depth)
            except RecursionError:
                return depth
        raise AssertionError("two rows nested 2**19 deep still compared without a RecursionError")

    def test_two_copies_whose_rows_are_too_deep_to_compare_are_both_kept(self, tmp_path):
        """Equal rows would skip the first copy, but rows `==` cannot compare leave it kept instead of raising."""
        depth = self._depth_past_the_comparison_limit()
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, ["a"]), (_SECOND_STAMP, ["a"])], None)

        def read_deeply_nested_member(_member_path: Path):
            return [self._row_nested_to(depth)], True

        history = review_ledger.read_ledger_file(ledger_file, read_deeply_nested_member)

        assert [stamp for stamp, _row_kept in history.rows] == [_FIRST_STAMP, _SECOND_STAMP]
        assert history.leading_copies_skipped == 0
        assert history.unopened_members == []
        assert history.any_member_opened is True


@pytest.mark.usefixtures("default_int_str_digit_limit")
class TestReadLedgerFileWithALineOverTheDecoderLimits:
    @staticmethod
    def _copy_text_around(line: str) -> str:
        return _text(["a"]) + line + "\n" + _text(["b"])

    @staticmethod
    def _read_skipping_lines_over_decoder_limits(member_path: Path):
        return review_ledger._read_ledger_rows_from_file(member_path, skip_lines_over_decoder_limits=True)

    @pytest.mark.parametrize(("line", "decoder_exception"), LINES_OVER_DECODER_LIMITS)
    def test_the_default_reader_lets_the_decoders_error_out_of_the_read(self, tmp_path, line, decoder_exception):
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, self._copy_text_around(line))], ["c"])

        with pytest.raises(decoder_exception):
            _read(ledger_file)

    @pytest.mark.parametrize("line", HOSTILE_LINES)
    def test_the_skipping_reader_drops_the_line_and_keeps_the_copys_other_rows(self, tmp_path, line):
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, self._copy_text_around(line))], ["c"])

        history = review_ledger.read_ledger_file(ledger_file, self._read_skipping_lines_over_decoder_limits)

        assert _stamped_findings(history) == [(_FIRST_STAMP, "a"), (_FIRST_STAMP, "b"), (_LIVE, "c")]
        assert history.leading_copies_skipped == 0
        assert history.unopened_members == []

    @pytest.mark.parametrize("line", HOSTILE_LINES)
    def test_a_copy_whose_remaining_rows_begin_the_live_file_is_still_skipped(self, tmp_path, line):
        ledger_file = _write_stem(tmp_path, [(_FIRST_STAMP, self._copy_text_around(line))], ["a", "b", "c"])

        history = review_ledger.read_ledger_file(ledger_file, self._read_skipping_lines_over_decoder_limits)

        assert _stamped_findings(history) == [(_LIVE, "a"), (_LIVE, "b"), (_LIVE, "c")]
        assert history.leading_copies_skipped == 1


class TestLedgerArchive:
    @staticmethod
    def _place_copy(env: dict[str, str], stamp: str, findings: list[str]) -> Path:
        copy_file = ledger_copy_path(env, _STEM, stamp)
        copy_file.parent.mkdir(parents=True, exist_ok=True)
        copy_file.write_text(_text(findings))
        return copy_file

    def test_resolves_a_root_once_and_counts_a_stem_read_twice_once(self, tmp_path, monkeypatch):
        env = build_archive_env(tmp_path)
        config_dir_root = Path(env["CLAUDE_CONFIG_DIR"])
        self._place_copy(env, _FIRST_STAMP, ["a"])
        real_archive_subtree = _branch_records.archive_subtree
        lookups: list[str] = []

        def counting_archive_subtree(config_dir, name, home):
            lookups.append(name)
            return real_archive_subtree(config_dir, name, home)

        monkeypatch.setattr(_branch_records, "archive_subtree", counting_archive_subtree)
        archive = review_ledger.LedgerArchive(home=env["HOME"])

        copy_files = archive.copy_files(config_dir_root)
        assert archive.copy_files(config_dir_root) == copy_files
        (ledger_file,) = review_ledger.group_ledger_files([], copy_files)
        history = _read(ledger_file)
        archive.record_read(config_dir_root, ledger_file, history)
        archive.record_read(config_dir_root, ledger_file, history)

        assert lookups == [LEDGER_DIRNAME]
        assert archive.state(config_dir_root) is _branch_records.SubtreeState.PRESENT
        assert archive.root_states() == {config_dir_root: _branch_records.SubtreeState.PRESENT}
        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=1, copies_unread=0, stems_only_in_archive=1,
        )

    def test_a_symlinked_copy_in_a_real_read_counts_as_unread_and_the_other_copy_as_read(self, tmp_path):
        target = tmp_path / "target.jsonl"
        target.write_text(_text(["a"]))
        symlinked_copy = tmp_path / ledger_copy_name(_STEM, _FIRST_STAMP)
        symlinked_copy.symlink_to(target)
        regular_copy = tmp_path / ledger_copy_name(_STEM, _SECOND_STAMP)
        regular_copy.write_text(_text(["b"]))
        (ledger_file,) = review_ledger.group_ledger_files([], [symlinked_copy, regular_copy])
        archive = review_ledger.LedgerArchive(home=tmp_path)

        archive.record_read(tmp_path, ledger_file, _read(ledger_file))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=1, copies_unread=1, stems_only_in_archive=1,
        )

    def test_an_unmarked_root_lists_no_copy_so_the_grouped_stem_has_no_copy_and_no_row(self, tmp_path):
        env = build_archive_env(tmp_path, create_sentinel=False)
        config_dir_root = Path(env["CLAUDE_CONFIG_DIR"])
        self._place_copy(env, _FIRST_STAMP, ["a"])
        archive = review_ledger.LedgerArchive(home=env["HOME"])

        copy_files = archive.copy_files(config_dir_root)
        grouped = review_ledger.group_ledger_files([], copy_files)

        assert archive.state(config_dir_root) is _branch_records.SubtreeState.UNMARKED
        assert copy_files == []
        assert grouped == []

    @requires_non_root
    def test_an_unlistable_copy_directory_turns_the_root_unreadable(self, tmp_path):
        env = build_archive_env(tmp_path)
        config_dir_root = Path(env["CLAUDE_CONFIG_DIR"])
        copy_directory = self._place_copy(env, _FIRST_STAMP, ["a"]).parent
        archive = review_ledger.LedgerArchive(home=env["HOME"])

        copy_directory.chmod(0)
        try:
            copy_files = archive.copy_files(config_dir_root)
        finally:
            copy_directory.chmod(0o700)

        assert copy_files == []
        assert archive.state(config_dir_root) is _branch_records.SubtreeState.UNREADABLE

    def test_an_unset_home_reads_as_empty_and_leaves_the_root_unresolvable(self, tmp_path, monkeypatch):
        monkeypatch.delenv("HOME", raising=False)
        monkeypatch.setattr(review_ledger, "_archive_home", _ARCHIVE_HOME_AT_IMPORT)

        archive = review_ledger.LedgerArchive()

        assert _ARCHIVE_HOME_AT_IMPORT() == ""
        assert archive.state(tmp_path) is _branch_records.SubtreeState.UNRESOLVABLE
        assert archive.copy_files(tmp_path) == []

    def test_one_real_ledger_file_archived_twice_as_it_grows_reads_as_one_history_without_repeats(self, tmp_path):
        session_id = "real-writer-session"
        append_home = tmp_path / "append_home"
        append_home.mkdir()
        repo = init_repo_with_seeded_session(tmp_path, append_home, session_id)
        env = build_archive_env(tmp_path)
        config_dir_root = Path(env["CLAUDE_CONFIG_DIR"])

        _append_finding(repo, append_home, 1)
        (live_file,) = (append_home / ".claude" / LEDGER_DIRNAME).glob("*.jsonl")
        os.utime(live_file, (TRANSCRIPT_MTIME_SECONDS, TRANSCRIPT_MTIME_SECONDS))
        first_archive = run_archive_ledger(tmp_path, env, str(live_file), in_ready_account=True)
        _append_finding(repo, append_home, 2)
        os.utime(live_file, (SECOND_MTIME, SECOND_MTIME))
        second_archive = run_archive_ledger(tmp_path, env, str(live_file), in_ready_account=True)
        assert (first_archive.rc, second_archive.rc) == (0, 0), (first_archive.reason, second_archive.reason)

        archive = review_ledger.LedgerArchive(home=env["HOME"])
        (ledger_file,) = review_ledger.group_ledger_files([], archive.copy_files(config_dir_root))
        history = _read(ledger_file)

        stem = live_file.name.removesuffix(".jsonl")
        assert review_ledger.LEDGER_STEM_PATTERN.fullmatch(stem)
        assert ledger_file.name == live_file.name
        assert [copy_file.name for copy_file in ledger_file.copies] == [
            ledger_copy_name(stem, TRANSCRIPT_STAMP), ledger_copy_name(stem, SECOND_MTIME_STAMP),
        ]
        assert [(stamp, row["round"]) for stamp, row in history.rows] == [
            (SECOND_MTIME_STAMP, 1), (SECOND_MTIME_STAMP, 2),
        ]
        assert history.leading_copies_skipped == 1

    def test_a_real_feature_branch_append_writes_a_branch_keyed_stem_the_stem_pattern_matches(self, tmp_path):
        session_id = "real-writer-session"
        append_home = tmp_path / "append_home"
        append_home.mkdir()

        repo = init_repo_with_seeded_session(tmp_path, append_home, session_id, on_feature_branch=True)

        result = append_finding(repo, append_home, "finding 1", 1)
        assert result.returncode == 0, result.stderr

        (live_file,) = (append_home / ".claude" / LEDGER_DIRNAME).glob("*.jsonl")
        stem = live_file.name.removesuffix(".jsonl")
        assert review_ledger.LEDGER_STEM_PATTERN.fullmatch(stem)
        assert stem.partition(".")[2] != session_id, "a feature branch keys the file by branch, not by session"


class TestArchiveCopyCounts:
    """Hand-built values, so no file is read."""

    _ARCHIVE_DIRECTORY = Path("/archive")
    _FIRST_COPY = _ARCHIVE_DIRECTORY / ledger_copy_name(_STEM, _FIRST_STAMP)
    _SECOND_COPY = _ARCHIVE_DIRECTORY / ledger_copy_name(_STEM, _SECOND_STAMP)
    _LIVE_FILE = Path("/live") / f"{_STEM}.jsonl"

    @staticmethod
    def _history(unopened_members: list[Path]) -> review_ledger.LedgerHistory:
        return review_ledger.LedgerHistory(
            rows=[], any_member_opened=True, unopened_members=unopened_members, leading_copies_skipped=0,
        )

    @staticmethod
    def _archive(tmp_path) -> review_ledger.LedgerArchive:
        return review_ledger.LedgerArchive(home=tmp_path)

    def test_a_stem_nothing_has_read_counts_nothing(self, tmp_path):
        assert self._archive(tmp_path).copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=0, copies_unread=0, stems_only_in_archive=0,
        )

    def test_an_unread_copy_counts_as_unread_and_not_as_read(self, tmp_path):
        archive = self._archive(tmp_path)
        ledger_file = review_ledger.LedgerFile(
            name=f"{_STEM}.jsonl", copies=[self._FIRST_COPY, self._SECOND_COPY], live=self._LIVE_FILE,
        )

        archive.record_read(Path("/root"), ledger_file, self._history([self._SECOND_COPY]))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=1, copies_unread=1, stems_only_in_archive=0,
        )

    def test_an_unopened_live_file_counts_as_neither_a_read_nor_an_unread_copy(self, tmp_path):
        archive = self._archive(tmp_path)
        ledger_file = review_ledger.LedgerFile(
            name=f"{_STEM}.jsonl", copies=[self._FIRST_COPY], live=self._LIVE_FILE,
        )

        archive.record_read(Path("/root"), ledger_file, self._history([self._LIVE_FILE]))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=1, copies_unread=0, stems_only_in_archive=0,
        )

    def test_a_stem_with_a_live_file_is_not_only_in_the_archive_but_a_copy_only_stem_is(self, tmp_path):
        archive = self._archive(tmp_path)
        with_live_file = review_ledger.LedgerFile(
            name=f"{_STEM}.jsonl", copies=[self._FIRST_COPY], live=self._LIVE_FILE,
        )
        copy_only = review_ledger.LedgerFile(
            name=f"{_REPO_HASH}.sess-2.jsonl",
            copies=[self._ARCHIVE_DIRECTORY / ledger_copy_name(f"{_REPO_HASH}.sess-2", _FIRST_STAMP)],
            live=None,
        )

        archive.record_read(Path("/root"), with_live_file, self._history([]))
        archive.record_read(Path("/root"), copy_only, self._history([]))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=2, copies_unread=0, stems_only_in_archive=1,
        )

    def test_a_copy_only_stem_whose_copy_was_not_opened_still_counts_as_only_in_the_archive(self, tmp_path):
        archive = self._archive(tmp_path)
        copy_only = review_ledger.LedgerFile(name=f"{_STEM}.jsonl", copies=[self._FIRST_COPY], live=None)

        archive.record_read(Path("/root"), copy_only, self._history([self._FIRST_COPY]))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=0, copies_unread=1, stems_only_in_archive=1,
        )

    def test_the_same_stem_name_under_two_roots_counts_twice(self, tmp_path):
        archive = self._archive(tmp_path)
        copy_only = review_ledger.LedgerFile(name=f"{_STEM}.jsonl", copies=[self._FIRST_COPY], live=None)

        archive.record_read(Path("/first-root"), copy_only, self._history([]))
        archive.record_read(Path("/second-root"), copy_only, self._history([]))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=2, copies_unread=0, stems_only_in_archive=2,
        )

    def test_a_later_read_of_the_same_stem_under_the_same_root_replaces_the_earlier_one(self, tmp_path):
        archive = self._archive(tmp_path)
        ledger_file = review_ledger.LedgerFile(name=f"{_STEM}.jsonl", copies=[self._FIRST_COPY], live=None)

        archive.record_read(Path("/root"), ledger_file, self._history([self._FIRST_COPY]))
        archive.record_read(Path("/root"), ledger_file, self._history([]))

        assert archive.copy_counts() == review_ledger.ArchiveCopyCounts(
            copies_read=1, copies_unread=0, stems_only_in_archive=1,
        )
