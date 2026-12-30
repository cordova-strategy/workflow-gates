"""Tests for _preflight_common.py's stdout write and child-process helpers."""
from __future__ import annotations

import os
import sys

import _preflight_common as common
import pytest


class TestEmit:
    def test_writes_every_line_newline_terminated_as_utf8(
        self, capsysbinary: pytest.CaptureFixture[bytes]
    ) -> None:
        sys.stdout.reconfigure(encoding="latin-1")
        common._emit(["OFFER: ask", "FACT: café"])

        assert capsysbinary.readouterr().out == b"OFFER: ask\nFACT: caf\xc3\xa9\n"

    def test_writes_nothing_when_a_later_line_cannot_be_encoded(
        self, capsysbinary: pytest.CaptureFixture[bytes]
    ) -> None:
        with pytest.raises(UnicodeEncodeError):
            common._emit(["OFFER: ask", "FACT: \ud800"])

        assert capsysbinary.readouterr().out == b""


class TestOutputValue:
    def test_drops_exactly_one_trailing_newline(self) -> None:
        assert common._output_value("origin\n\n") == "origin\n"
        assert common._output_value("origin\n") == "origin"


def _child_that_writes(payload: bytes) -> list[str]:
    return [sys.executable, "-c", "import sys; sys.stdout.buffer.write(" + repr(payload) + ")"]


class TestRun:
    def test_child_output_keeps_a_lone_cr_and_a_crlf_untranslated(self) -> None:
        completed = common._run(_child_that_writes(b"a\rb\r\nc\n"), dict(os.environ))

        assert completed.stdout == "a\rb\r\nc\n"

    def test_child_output_that_is_not_utf8_decodes_with_replacement_characters(self) -> None:
        completed = common._run(_child_that_writes(b"a\xffb"), dict(os.environ))

        assert completed.stdout == "a\ufffdb"
