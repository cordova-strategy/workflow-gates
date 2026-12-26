"""Tests for which config dirs the review-marks stores are read from, over synthetic stores."""
from __future__ import annotations

from pathlib import Path

import pytest
import review_marks_store as store
from review_marks_test_helpers import use_two_roots, write_case


def discovered_cases() -> list[tuple[Path, str]]:
    return [(ref.root, ref.label) for ref in store.list_cases(store.discover_roots(), store.CASES_DIR_NAME)]


def test_case_labels_stay_the_same_whichever_config_dir_is_active(tmp_path, monkeypatch):
    first_root, second_root = use_two_roots(monkeypatch, tmp_path)
    for root in (first_root, second_root):
        write_case(root, "repo-dir", "item-01")
    expected = [(first_root, "r1/p1/item-01"), (second_root, "r2/p1/item-01")]

    assert discovered_cases() == expected

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(second_root))
    assert discovered_cases() == expected


@pytest.mark.parametrize("roots_file", ["omits-the-active-dir", "absent"])
def test_the_active_config_dirs_cases_are_found_without_being_declared(tmp_path, monkeypatch, roots_file):
    use_two_roots(monkeypatch, tmp_path)
    active_root = tmp_path / "config-undeclared"
    write_case(active_root, "repo-dir", "item-01")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(active_root))
    if roots_file == "absent":
        monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(tmp_path / "no-such-roots-file"))

    assert discovered_cases() == [(active_root, "r1/p1/item-01")]
