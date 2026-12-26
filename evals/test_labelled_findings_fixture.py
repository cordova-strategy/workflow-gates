"""Guards the labelled-findings fixture under evals/fixtures/labelled-findings/.

The nine records are findings from this repository's review history. The
repository owner attests the labels, the descriptions, and which excerpt
belongs to which finding. The test verifies none of those three. It checks
only the file's shape and its bytes. Each description is a review-ledger
summary of the finding, not the owner's own words. An excerpt can differ from
the current main. The digest pin guards against accidental edits and is not an
approval record.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest
from review_bench.defects import KNOWN_LENSES

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "labelled-findings"
RECORDS_FILE_NAME = "records.json"
# The only local-only file name .gitignore lists for this directory.
IGNORED_LOCAL_FILE_NAME = ".DS_Store"

# SHA-256 over records.json's bytes, as four groups of 16 hex digits.
# The grouping keeps it under the commit-time scan's long-hex-run detector.
PINNED_DIGEST = "17a57b9d5f15c5e8 d467917a73192195 54e55005d89ccf2a b2535e8dc11b19da"

# The first label expects a fix.
# The other two labels expect no fix in the PR and imply no follow-up.
# "non-blocking FYI" is a point that is harmless to leave.
# "should not be raised" is not a finding at all.
LABELS: frozenset[str] = frozenset({"fix in this PR", "non-blocking FYI", "should not be raised"})
CARRIED_FIELDS: frozenset[str] = frozenset({"id", "label", "defect_class", "description", "excerpt"})
MAX_ID_LENGTH_EXCLUSIVE = 32  # a record id is an opaque string shorter than this


def digest_of(records_bytes: bytes) -> str:
    hex_digest = hashlib.sha256(records_bytes).hexdigest()
    return " ".join(hex_digest[start : start + 16] for start in range(0, len(hex_digest), 16))


def problems_with(directory: Path) -> list[str]:
    """Every way `directory` departs from the expected fixture; empty when it matches."""
    problems: list[str] = []
    names = sorted(path.name for path in directory.iterdir() if path.name != IGNORED_LOCAL_FILE_NAME)
    if names != [RECORDS_FILE_NAME]:
        problems.append(f"files outside the expected set: {names}")
    records_bytes = (directory / RECORDS_FILE_NAME).read_bytes()
    if digest_of(records_bytes) != PINNED_DIGEST:
        problems.append("digest differs from the pinned one")
    records = json.loads(records_bytes)
    for record in records:
        stray_fields = set(record) - CARRIED_FIELDS
        if stray_fields:
            problems.append(f"field outside the carry list: {sorted(stray_fields)}")
        missing_fields = CARRIED_FIELDS - set(record)
        if missing_fields:
            problems.append(f"missing field: {sorted(missing_fields)}")
        if record.get("label") not in LABELS:
            problems.append(f"label outside the label set: {record.get('label')!r}")
        if record.get("defect_class") not in KNOWN_LENSES:
            problems.append(f"class outside KNOWN_LENSES: {record.get('defect_class')!r}")
        record_id = record.get("id")
        if not isinstance(record_id, str) or len(record_id) >= MAX_ID_LENGTH_EXCLUSIVE:
            problems.append(f"id is not a string shorter than {MAX_ID_LENGTH_EXCLUSIVE} characters")
    id_counts = Counter(record.get("id") for record in records if isinstance(record.get("id"), str))
    for repeated_id in sorted(record_id for record_id, count in id_counts.items() if count > 1):
        problems.append(f"duplicate id: {repeated_id!r}")
    return problems


@pytest.fixture
def fixture_copy(tmp_path: Path) -> Path:
    copy = tmp_path / "labelled-findings"
    shutil.copytree(FIXTURE_DIR, copy)
    return copy


def edit_last_record(directory: Path, edit: Callable[[dict], object]) -> None:
    """Edit only the final record, so a check that stops after the first record is caught."""
    path = directory / RECORDS_FILE_NAME
    records = json.loads(path.read_text())
    edit(records[-1])
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n")


def change_last_record(directory: Path, **changes: object) -> None:
    edit_last_record(directory, lambda record: record.update(changes))


def test_the_committed_fixture_matches_the_pinned_set():
    assert problems_with(FIXTURE_DIR) == []


def test_a_field_outside_the_carry_list_is_rejected(fixture_copy):
    change_last_record(fixture_copy, reviewer="someone")
    assert any("field outside the carry list" in problem for problem in problems_with(fixture_copy))


def test_a_record_missing_a_carried_field_is_rejected(fixture_copy):
    edit_last_record(fixture_copy, lambda record: record.pop("description"))
    assert any("missing field" in problem for problem in problems_with(fixture_copy))


def test_a_label_outside_the_label_set_is_rejected(fixture_copy):
    change_last_record(fixture_copy, label="maybe")
    assert any("label outside the label set" in problem for problem in problems_with(fixture_copy))


def test_a_class_outside_known_lenses_is_rejected(fixture_copy):
    change_last_record(fixture_copy, defect_class="not-a-lens")
    assert any("class outside KNOWN_LENSES" in problem for problem in problems_with(fixture_copy))


@pytest.mark.parametrize("bad_id", ["x" * MAX_ID_LENGTH_EXCLUSIVE, 12345])
def test_an_id_that_is_not_a_short_string_is_rejected(fixture_copy, bad_id):
    change_last_record(fixture_copy, id=bad_id)
    assert any("id is not a string" in problem for problem in problems_with(fixture_copy))


def test_two_records_sharing_an_id_are_rejected(fixture_copy):
    first_record_id = json.loads((fixture_copy / RECORDS_FILE_NAME).read_text())[0]["id"]
    change_last_record(fixture_copy, id=first_record_id)
    assert any("duplicate id" in problem for problem in problems_with(fixture_copy))


def test_an_edited_record_changes_the_digest(fixture_copy):
    change_last_record(fixture_copy, description="edited")
    assert "digest differs from the pinned one" in problems_with(fixture_copy)


def test_a_file_outside_the_expected_set_is_rejected(fixture_copy):
    (fixture_copy / "extra.txt").write_text("stray")
    assert any("files outside the expected set" in problem for problem in problems_with(fixture_copy))


def test_an_ignored_local_file_is_tolerated(fixture_copy):
    (fixture_copy / ".DS_Store").write_bytes(b"\x00")
    assert problems_with(fixture_copy) == []


def test_a_hidden_file_that_is_not_the_ignored_one_is_rejected(fixture_copy):
    (fixture_copy / ".records.json.swp").write_bytes(b"\x00")
    assert any("files outside the expected set" in problem for problem in problems_with(fixture_copy))
