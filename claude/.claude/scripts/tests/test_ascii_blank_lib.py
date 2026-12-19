"""Unit tests for _ascii-blank-lib.sh.

These tests source _ascii-blank-lib.sh standalone and pin strip_ascii_blanks over its input matrix.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from helpers import locale_that_counts_ideographic_space_as_space

from .conftest import _base_test_env

_LIB = Path(__file__).parent.parent / "_ascii-blank-lib.sh"

_IDEOGRAPHIC_SPACE = "\u3000"
_NO_BREAK_SPACE = "\u00a0"

# Each value is its own expected result, except the last, where only the ASCII blanks go.
_NON_ASCII_WHITESPACE_CASES = [
    pytest.param(_IDEOGRAPHIC_SPACE, _IDEOGRAPHIC_SPACE, id="ideographic-space-alone"),
    pytest.param(_NO_BREAK_SPACE, _NO_BREAK_SPACE, id="no-break-space-alone"),
    pytest.param(
        f"{_IDEOGRAPHIC_SPACE}body{_IDEOGRAPHIC_SPACE}",
        f"{_IDEOGRAPHIC_SPACE}body{_IDEOGRAPHIC_SPACE}",
        id="ideographic-space-at-both-ends",
    ),
    pytest.param(
        f"{_NO_BREAK_SPACE}body{_NO_BREAK_SPACE}",
        f"{_NO_BREAK_SPACE}body{_NO_BREAK_SPACE}",
        id="no-break-space-at-both-ends",
    ),
    pytest.param(
        f" {_IDEOGRAPHIC_SPACE} body {_NO_BREAK_SPACE} ",
        f"{_IDEOGRAPHIC_SPACE} body {_NO_BREAK_SPACE}",
        id="ascii-blanks-stripped-up-to-non-ascii-whitespace",
    ),
]


def _strip(value: str, *, locale: str = "C", cwd: Path | None = None) -> str:
    """Source the lib, strip `value` (passed as "$1", so it needs no shell quoting) and return the result.

    stdout is read as bytes: text mode would translate a CR in the result into a newline.
    """
    full_script = f'set -euo pipefail\n. "{_LIB}"\nstrip_ascii_blanks "$1"\nprintf "%s" "$STRIP_ASCII_BLANKS_RESULT"\n'
    result = subprocess.run(
        ["bash", "-c", full_script, "bash", value],
        capture_output=True,
        check=False,
        cwd=cwd,
        env={**_base_test_env(), "LC_ALL": locale},
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.decode("utf-8")


@pytest.fixture(scope="module")
def utf8_locale() -> str:
    return locale_that_counts_ideographic_space_as_space()


class TestStripAsciiBlanks:
    @pytest.mark.parametrize(
        "value",
        [
            pytest.param("", id="empty-string"),
            pytest.param(" ", id="space-alone"),
            pytest.param("\t", id="tab-alone"),
            pytest.param("\n", id="newline-alone"),
            pytest.param("\r", id="carriage-return-alone"),
            pytest.param("\v", id="vertical-tab-alone"),
            pytest.param("\f", id="form-feed-alone"),
            pytest.param(" \t\n\r\v\f", id="mixed-run-of-every-blank"),
            pytest.param("   \t\t\n\n\r\r\v\v\f\f   ", id="all-blank-longer-than-one-yields-empty"),
        ],
    )
    def test_blank_only_input_yields_empty(self, value):
        assert _strip(value) == ""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param("  body", "body", id="leading-spaces-only"),
            pytest.param("body  ", "body", id="trailing-spaces-only"),
            pytest.param("  body  ", "body", id="both-ends"),
            pytest.param("\t\n body", "body", id="leading-mixed-run"),
            pytest.param("body \r\v\f", "body", id="trailing-mixed-run"),
            pytest.param(" \t\n\r\v\f body \f\v\r\n\t ", "body", id="mixed-runs-at-both-ends"),
            pytest.param("\tbody", "body", id="leading-tab"),
            pytest.param("body\n", "body", id="trailing-newline"),
            pytest.param("\rbody", "body", id="leading-carriage-return"),
            pytest.param("body\v", "body", id="trailing-vertical-tab"),
            pytest.param("\fbody", "body", id="leading-form-feed"),
            pytest.param("body", "body", id="no-blanks-unchanged"),
        ],
    )
    def test_edge_blanks_are_stripped(self, value, expected):
        assert _strip(value) == expected

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param("b 2", id="inner-space"),
            pytest.param("b\t2", id="inner-tab"),
            pytest.param("b\n2", id="inner-newline"),
            pytest.param("b\r2", id="inner-carriage-return"),
            pytest.param("b\v2", id="inner-vertical-tab"),
            pytest.param("b\f2", id="inner-form-feed"),
        ],
    )
    def test_inner_blanks_are_preserved(self, value):
        assert _strip(value) == value

    def test_inner_blanks_survive_while_the_edges_are_stripped(self):
        assert _strip("  b \t 2\n") == "b \t 2"

    def test_embedded_newlines_in_the_body_are_preserved_exactly(self):
        assert _strip("\n\nline one\nline two\n\nline four\n\n") == "line one\nline two\n\nline four"

    # Hazard: an unquoted expansion of the body would glob it against the working directory.
    @pytest.mark.parametrize("value", ["*", "?", "[a]", "[ax]", "a*", "?*"])
    def test_glob_metacharacters_survive_unexpanded(self, value, tmp_path):
        # A file the value would match if the strip expanded it, run from a directory holding it.
        (tmp_path / "a").write_text("")
        (tmp_path / "x").write_text("")

        assert _strip(f"  {value}  ", cwd=tmp_path) == value

    # Hazard: printf "$1" reads a leading dash as an option, and bash echo consumes a leading -n, -e or -E.
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param("-x", "-x", id="dash-then-body"),
            pytest.param("  --cwd  ", "--cwd", id="padded-double-dash-flag"),
            pytest.param("-", "-", id="lone-dash"),
            pytest.param("-n", "-n", id="echo-option-n"),
            pytest.param("  -n  ", "-n", id="padded-echo-option-n"),
            pytest.param("-ne", "-ne", id="echo-option-cluster-ne"),
            pytest.param("  -ne  ", "-ne", id="padded-echo-option-cluster-ne"),
        ],
    )
    def test_leading_dash_survives(self, value, expected):
        assert _strip(value) == expected

    @pytest.mark.parametrize(("value", "expected"), _NON_ASCII_WHITESPACE_CASES)
    def test_non_ascii_whitespace_is_not_stripped_under_the_c_locale(self, value, expected):
        assert _strip(value, locale="C") == expected

    # The UTF-8 group fails on a revert of the explicit blank set to [[:space:]]; the C-locale group above is its control.
    @pytest.mark.parametrize(("value", "expected"), _NON_ASCII_WHITESPACE_CASES)
    def test_non_ascii_whitespace_is_not_stripped_under_a_utf8_locale(self, value, expected, utf8_locale):
        assert _strip(value, locale=utf8_locale) == expected
