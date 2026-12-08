"""Unit tests for _lib.sh's _lib_blob_length and the per-file unit handling of _lib_staged_length_gate.

Each test sources _lib.sh in `bash -c` with an inline `limit_for` and a recording `emit_deny`.
test_check_skill_length.py and test_check_claude_md_length.py cover the callers' own limits, patterns and messages end-to-end.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import init_git_repo, init_git_repo_with_commit, installed_locale_where, isolated_git_config_env

from ._lib_sh_helpers import (
    _LIB_SH,
    _commit_staged,
    _lines,
    _stage_file,
    isolated_git_config,  # noqa: F401  # autouse fixture: pytest applies it to this module through the import
)

# Code points that take two, three and four UTF-8 bytes, written as escapes so this source holds no raw non-ASCII.
TWO_BYTE_CHARACTER = "é"
THREE_BYTE_CHARACTER = "€"
FOUR_BYTE_CHARACTER = "\U0001F600"

LINE_LIMIT = 200
CHARACTER_LIMIT = 19000
CHARACTER_LIMIT_OUTPUT = f"{CHARACTER_LIMIT} characters"

# Every test file below is a Markdown path, so one pattern selects them all.
GATE_PATH_PATTERN = r"\.md$"
OVER_LIMIT_MESSAGE = "over its limit."
INTERNAL_ERROR_TEXT = "internal error"

# A UTF-8 locale any platform with one installed satisfies: bash counts a two-byte character as one.
UTF8_LOCALE_PROBE_CONDITION = '[ "${#1}" -eq 1 ]'

# Rows pair a blob's bytes with its length in UTF-8 code points.
CHARACTER_COUNT_CASES = [
    pytest.param(b"a", 1, id="one-byte character"),
    pytest.param(TWO_BYTE_CHARACTER.encode(), 1, id="two-byte character"),
    pytest.param(THREE_BYTE_CHARACTER.encode(), 1, id="three-byte character"),
    # UTF-16 counts this one as two, so the case pins the undercount against JavaScript's string length.
    pytest.param(FOUR_BYTE_CHARACTER.encode(), 1, id="four-byte character counts one, not two as UTF-16 does"),
    pytest.param(b"a\x00b\n", 4, id="NUL byte counts as one character"),
    # Pins the invalid-UTF-8 undercount: a decoder would likely show this byte as a replacement character.
    pytest.param(b"a\x80b", 2, id="stray continuation byte counts zero"),
    # U+00BF is the two bytes c2 bf: its trailing byte is the top of the deleted range and its lead byte is 0xC2.
    pytest.param(b"\xc2\xbf", 1, id="inverted question mark: top of the deleted range after a 0xC2 lead byte"),
    # 0x7f is the byte just below the deleted range, so it must count.
    pytest.param(b"\x7f", 1, id="DEL byte just below the deleted range counts one"),
    pytest.param(b"a\n\n\n", 4, id="trailing blank lines count"),
    pytest.param(b"", 0, id="empty blob"),
]

# Rows pair a blob's bytes with its line count.
LINE_COUNT_CASES = [
    pytest.param(b"a\n", 1, id="one terminated line"),
    pytest.param(b"a\n\n\n", 3, id="trailing blank lines count"),
    pytest.param(b"a\nb", 2, id="missing final newline still counts its last line"),
    pytest.param(b"", 0, id="empty blob"),
    pytest.param(b"a\x00b\n", 1, id="NUL byte leaves the line count unchanged"),
    pytest.param((TWO_BYTE_CHARACTER + "\n").encode() * 3, 3, id="multi-byte lines count by newline"),
]

# A 40-digit object name no repository holds, and an index path no staged file has.
ABSENT_OBJECT_NAMES = [
    pytest.param("0" * 40, id="object id absent from the repository"),
    pytest.param(":absent-file.md", id="path absent from the index"),
]


@pytest.fixture(scope="module")
def blob_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One scratch repository holding every counted blob, since a blob needs no commit or working tree."""
    isolated_env = {**os.environ, **isolated_git_config_env(tmp_path_factory.mktemp("blob-repo-home"))}
    return init_git_repo(tmp_path_factory.mktemp("blob-repo"), env=isolated_env)


def _write_blob(repo: Path, content: bytes) -> str:
    result = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"], cwd=repo, input=content, capture_output=True, check=True
    )
    return result.stdout.decode().strip()


def _blob_length(repo: Path, object_name: str, unit: str, locale: str) -> int:
    result = subprocess.run(
        ["bash", "-c", f'. {shlex.quote(str(_LIB_SH))}; _lib_blob_length "$1" "$2" "$3"', "bash", str(repo), object_name, unit],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "LC_ALL": locale},
    )
    assert result.returncode == 0, result.stderr
    return int(result.stdout)


@pytest.fixture(params=["C", "ambient UTF-8"])
def caller_locale(request: pytest.FixtureRequest) -> str:
    """The LC_ALL value the counting call runs under: the C locale, then an installed UTF-8 locale.
    The character count pins LC_ALL=C on its `tr`. A dropped pin shows only under BSD `tr`, which counts bytes
    under a UTF-8 locale, while GNU `tr` gives the same count either way. A macOS run is the one that catches it."""
    if request.param == "C":
        return "C"
    return installed_locale_where(
        UTF8_LOCALE_PROBE_CONDITION, TWO_BYTE_CHARACTER,
        absent_message="no installed UTF-8 locale reads a two-byte character as one",
    )


class TestBlobLengthCharacters:
    @pytest.mark.parametrize(("content", "expected_characters"), CHARACTER_COUNT_CASES)
    def test_counts_utf8_code_points(
        self, blob_repo: Path, caller_locale: str, content: bytes, expected_characters: int
    ) -> None:
        blob_id = _write_blob(blob_repo, content)

        assert _blob_length(blob_repo, blob_id, "characters", caller_locale) == expected_characters

    @pytest.mark.parametrize("object_name", ABSENT_OBJECT_NAMES)
    def test_missing_object_counts_zero(self, blob_repo: Path, caller_locale: str, object_name: str) -> None:
        assert _blob_length(blob_repo, object_name, "characters", caller_locale) == 0


class TestBlobLengthLines:
    @pytest.mark.parametrize(("content", "expected_lines"), LINE_COUNT_CASES)
    def test_counts_lines(self, blob_repo: Path, content: bytes, expected_lines: int) -> None:
        blob_id = _write_blob(blob_repo, content)

        assert _blob_length(blob_repo, blob_id, "lines", "C") == expected_lines

    @pytest.mark.parametrize("object_name", ABSENT_OBJECT_NAMES)
    def test_missing_object_counts_zero(self, blob_repo: Path, object_name: str) -> None:
        assert _blob_length(blob_repo, object_name, "lines", "C") == 0


@dataclass(frozen=True)
class GateRun:
    denials: list[str]

    def deny_lines(self) -> list[str]:
        """Every line of every recorded deny reason, with the leading indent the gate adds removed."""
        return [line.strip() for denial in self.denials for line in denial.splitlines()]


def _limit_for_source(limit_outputs: dict[str, str]) -> str:
    """A `limit_for` that prints the given output verbatim for each listed path and nothing for any other."""
    arms = "".join(f"    {shlex.quote(path)}) printf '%s' {shlex.quote(output)} ;;\n" for path, output in limit_outputs.items())
    return f'limit_for() {{\n  case "$1" in\n{arms}  esac\n}}\n'


def _run_gate(
    repo: Path, tmp_path: Path, limit_for_source: str | None, *, extra_shell: str = ""
) -> GateRun:
    """Source _lib.sh, define `emit_deny` to append each reason NUL-terminated to a log, then run the gate over `repo`.
    `limit_for_source=None` leaves `limit_for` undefined. `extra_shell` runs after sourcing and before the gate."""
    deny_log = tmp_path / "denials.log"
    script = (
        f". {shlex.quote(str(_LIB_SH))}\n"
        "emit_deny() { printf '%s\\0' \"$1\" >> \"$DENY_LOG\"; }\n"
        f"{limit_for_source or ''}"
        f"{extra_shell}\n"
        f'_lib_staged_length_gate "$1" {shlex.quote(GATE_PATH_PATTERN)} {shlex.quote(OVER_LIMIT_MESSAGE)}\n'
    )
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(repo)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "DENY_LOG": str(deny_log)},
    )
    assert result.returncode == 0, result.stderr
    denials = deny_log.read_bytes().decode().split("\0")[:-1] if deny_log.exists() else []
    return GateRun(denials)


def _repo_with_committed_files(tmp_path: Path, committed: dict[str, bytes]) -> Path:
    repo = init_git_repo_with_commit(tmp_path / "repo")
    for relative_path, content in committed.items():
        _stage_file(repo, relative_path, content)
    if committed:
        _commit_staged(repo)
    return repo


def _character_lines(character_count: int) -> bytes:
    """`character_count` two-byte characters in lines of 100 characters (newline included), so the byte length
    is not the character length. A partial last line has no newline."""
    line_characters = 100
    whole_lines, remainder = divmod(character_count, line_characters)
    text = (TWO_BYTE_CHARACTER * (line_characters - 1) + "\n") * whole_lines + TWO_BYTE_CHARACTER * remainder
    return text.encode()


def _two_line_characters(character_count: int) -> bytes:
    """`character_count` two-byte characters on two lines, the first ending in a newline."""
    first_line_characters = character_count // 2
    text = (
        TWO_BYTE_CHARACTER * (first_line_characters - 1)
        + "\n"
        + TWO_BYTE_CHARACTER * (character_count - first_line_characters)
    )
    return text.encode()


class TestGateUnitSelection:
    def test_bare_limit_counts_lines(self, tmp_path: Path) -> None:
        repo = _repo_with_committed_files(tmp_path, {"a.md": _lines("a", LINE_LIMIT).encode()})
        _stage_file(repo, "a.md", _lines("a", LINE_LIMIT + 1).encode())

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": str(LINE_LIMIT)}))

        assert len(run.denials) == 1
        assert "a.md: 201 lines (was 200, limit 200)" in run.deny_lines()

    def test_bare_limit_allows_a_file_at_the_limit(self, tmp_path: Path) -> None:
        repo = _repo_with_committed_files(tmp_path, {})
        _stage_file(repo, "a.md", _lines("a", LINE_LIMIT).encode())

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": str(LINE_LIMIT)}))

        assert run.denials == []

    def test_characters_limit_allows_multi_byte_lines_at_exactly_the_limit(self, tmp_path: Path) -> None:
        repo = _repo_with_committed_files(tmp_path, {})
        content = _character_lines(CHARACTER_LIMIT)
        _stage_file(repo, "a.md", content)

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": CHARACTER_LIMIT_OUTPUT}))

        assert len(content) > CHARACTER_LIMIT, "premise: the byte length exceeds the limit, so only a character count allows"
        assert run.denials == []

    def test_characters_limit_denies_one_character_over_a_committed_copy_at_the_limit(self, tmp_path: Path) -> None:
        repo = _repo_with_committed_files(tmp_path, {"a.md": _character_lines(CHARACTER_LIMIT)})
        _stage_file(repo, "a.md", _character_lines(CHARACTER_LIMIT + 1))

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": CHARACTER_LIMIT_OUTPUT}))

        assert len(run.denials) == 1
        assert "a.md: 19001 characters (was 19000, limit 19000)" in run.deny_lines()

    def test_characters_limit_allows_reducing_an_over_limit_file_whose_committed_copy_is_multi_byte(
        self, tmp_path: Path
    ) -> None:
        """The committed copy is measured in characters too: counted in lines it would read 1 and flag the reduction as growth."""
        committed = (THREE_BYTE_CHARACTER * 19100 + "\n").encode()
        staged = (THREE_BYTE_CHARACTER * 19050 + "\n").encode()
        repo = _repo_with_committed_files(tmp_path, {"a.md": committed})
        _stage_file(repo, "a.md", staged)

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": CHARACTER_LIMIT_OUTPUT}))

        assert run.denials == []

    @pytest.mark.parametrize(
        ("lines_path", "characters_path"),
        [pytest.param("a.md", "b.md", id="lines file first"), pytest.param("b.md", "a.md", id="characters file first")],
    )
    def test_lines_file_and_characters_file_are_each_judged_in_their_own_unit(
        self, tmp_path: Path, lines_path: str, characters_path: str
    ) -> None:
        """The lines file's 201 lines are far under the character limit, and the characters file's two lines
        are far under the line limit, so a unit that carried over from the other file would allow both."""
        repo = _repo_with_committed_files(
            tmp_path,
            {lines_path: _lines("l", LINE_LIMIT).encode(), characters_path: _two_line_characters(CHARACTER_LIMIT)},
        )
        _stage_file(repo, lines_path, _lines("l", LINE_LIMIT + 1).encode())
        _stage_file(repo, characters_path, _two_line_characters(CHARACTER_LIMIT + 1))
        base_calls_log = tmp_path / "base-calls.log"
        count_base_calls = f"_lib_gate_diff_base() {{ echo called >> {shlex.quote(str(base_calls_log))}; return 1; }}"

        run = _run_gate(
            repo,
            tmp_path,
            _limit_for_source({lines_path: str(LINE_LIMIT), characters_path: CHARACTER_LIMIT_OUTPUT}),
            extra_shell=count_base_calls,
        )

        assert len(run.denials) == 1
        assert f"{lines_path}: 201 lines (was 200, limit 200)" in run.deny_lines()
        assert f"{characters_path}: 19001 characters (was 19000, limit 19000)" in run.deny_lines()
        assert base_calls_log.read_text().splitlines() == ["called"]


class TestGateBadLimitOutput:
    @pytest.mark.parametrize(
        "bad_output",
        [
            pytest.param("", id="empty"),
            pytest.param("19,000 characters", id="thousands separator"),
            pytest.param("19000 characters extra", id="extra token"),
            pytest.param("19000 Characters", id="other letter case"),
            pytest.param("500 lines", id="explicit lines"),
        ],
    )
    def test_denies_once_with_an_internal_error_over_two_staged_files(self, tmp_path: Path, bad_output: str) -> None:
        repo = _repo_with_committed_files(tmp_path, {})
        _stage_file(repo, "a.md", b"a\n")
        _stage_file(repo, "b.md", b"b\n")

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": bad_output, "b.md": bad_output}))

        assert len(run.denials) == 1
        assert INTERNAL_ERROR_TEXT in run.denials[0]
        assert "limit_for returned an unrecognized limit for a.md." in run.denials[0]

    def test_denies_once_without_an_over_limit_line_when_a_later_file_has_a_bad_limit(self, tmp_path: Path) -> None:
        """The first file is validly over its limit, so a gate that kept measuring would add an over-limit deny."""
        repo = _repo_with_committed_files(tmp_path, {})
        _stage_file(repo, "a.md", _lines("a", LINE_LIMIT + 1).encode())
        _stage_file(repo, "b.md", b"b\n")

        run = _run_gate(repo, tmp_path, _limit_for_source({"a.md": str(LINE_LIMIT), "b.md": "19,000 characters"}))

        assert len(run.denials) == 1
        assert INTERNAL_ERROR_TEXT in run.denials[0]
        assert "limit_for returned an unrecognized limit for b.md." in run.denials[0]
        assert OVER_LIMIT_MESSAGE not in run.denials[0]

    def test_denies_with_the_existing_text_when_limit_for_is_undefined(self, tmp_path: Path) -> None:
        repo = _repo_with_committed_files(tmp_path, {})

        run = _run_gate(repo, tmp_path, None)

        assert len(run.denials) == 1
        assert "internal error — limit_for is not defined." in run.denials[0]
