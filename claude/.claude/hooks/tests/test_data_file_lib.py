"""Direct tests of _data-file-lib.sh's data_file_shape, the name classifier deny-data-file-reads.sh calls."""
from __future__ import annotations

import subprocess

import pytest
from helpers import HOOKS_DIR

DATA_FILE_LIB = HOOKS_DIR / "_data-file-lib.sh"

DATA_EXTENSIONS = [
    "csv", "tsv", "parquet", "avro", "xlsx", "ndjson", "jsonl",
    "dump", "bak", "sqlite", "db", "dta", "sav", "pkl",
]

# The phrase data_file_shape prints for a `*.jsonl.<suffix>` name. The deny reason of deny-data-file-reads.sh carries it too.
ARCHIVED_JSONL_COPY_PHRASE = "name (it matches '*.jsonl.<suffix>', the shape of an archived '.jsonl' copy)"


def _data_file_shape(file_name: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", 'set -euo pipefail; . "$1"; data_file_shape "$2"', "bash", str(DATA_FILE_LIB), file_name],
        capture_output=True,
        text=True,
        check=False,
    )


class TestDataFileShape:
    @pytest.mark.parametrize("ext", DATA_EXTENSIONS)
    def test_data_extension_prints_the_extension_phrase(self, ext):
        result = _data_file_shape(f"export.{ext}")

        assert result.returncode == 0, repr(result)
        assert result.stdout == f"'.{ext}' extension"

    @pytest.mark.parametrize("file_name", ["session.jsonl.20260101T000000Z", "schema.jsonl.md"])
    def test_archived_jsonl_copy_prints_the_pattern_phrase_not_the_suffix(self, file_name):
        """`schema.jsonl.md` is the documented, accepted over-match of `*.jsonl.<suffix>`: any suffix matches."""
        result = _data_file_shape(file_name)

        assert result.returncode == 0, repr(result)
        assert result.stdout == ARCHIVED_JSONL_COPY_PHRASE

    @pytest.mark.parametrize(
        "file_name",
        [
            "export.csv.1",
            "export.csv.gz",
            "export.CSV",
            "main.py",
            "README.md",
            "config.json",
            "notes.txt",
            "jsonl-format.md",
            "myjsonl.txt",
            "export.jsonlines",
        ],
    )
    def test_name_outside_both_rules_prints_nothing(self, file_name):
        result = _data_file_shape(file_name)

        assert result.returncode == 0, repr(result)
        assert result.stdout == ""

    def test_name_matching_both_rules_prints_the_extension_phrase(self):
        """`a.jsonl.csv` ends in a data extension and also matches `*.jsonl.<suffix>`; the extension rule comes first."""
        assert _data_file_shape("a.jsonl.csv").stdout == "'.csv' extension"

    def test_extension_rule_reads_only_the_last_dot_segment(self):
        """The extension rule uses only the last dot segment, so a `.csv` before a final `.jsonl` leaves the printed extension `.jsonl`."""
        assert _data_file_shape("a.csv.jsonl").stdout == "'.jsonl' extension"
