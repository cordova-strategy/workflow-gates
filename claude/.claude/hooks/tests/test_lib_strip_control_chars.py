"""Unit tests for _lib.sh's _lib_strip_control_chars."""
from __future__ import annotations

import os
import shlex

import pytest
from helpers import real_binary_shim_env

from ._lib_sh_helpers import (
    _run_lib_call,
)


class TestLibStripControlChars:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param("a\x01b\tc\nd\re\x1bf\x1fg", "abcdefg", id="c0"),
            pytest.param("a\x7fb", "ab", id="del"),
            pytest.param("a\u0080b\u009bc\u009fd", "abcd", id="c1"),
            pytest.param("/work/my repo~ (1)", "/work/my repo~ (1)", id="printable-ascii"),
            # U+00A0 is the first code point past C1. The other three have a UTF-8 byte in 0x80-0x9F.
            pytest.param("\u00a0\u0100\u011b\u20ac", "\u00a0\u0100\u011b\u20ac", id="multibyte"),
        ],
    )
    def test_removes_only_control_characters(self, value: str, expected: str) -> None:
        result = _run_lib_call(f"_lib_strip_control_chars {shlex.quote(value)}", env=dict(os.environ))

        assert result.returncode == 0, result.stderr
        assert result.stdout == expected

    def test_failing_jq_returns_non_zero_and_prints_nothing(self, tmp_path) -> None:
        env = {**os.environ, **real_binary_shim_env(tmp_path / "failing-jq", {"jq": "echo 'jq: error' >&2\nexit 1"})}

        result = _run_lib_call("_lib_strip_control_chars value", env=env)

        assert result.returncode != 0
        assert result.stdout == ""
        assert result.stderr == ""
