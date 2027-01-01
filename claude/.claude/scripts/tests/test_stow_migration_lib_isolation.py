from __future__ import annotations

from pathlib import Path

import pytest
from shadow_module import plant_shadow_module

from . import test_stow_migration_lib


def test_stow_migration_regex_escape_does_not_import_the_working_directorys_re_module(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import_record = plant_shadow_module(tmp_path, "re")
    monkeypatch.chdir(tmp_path)

    escape_cases = test_stow_migration_lib.TestRegexEscapeAdversarial()
    escape_cases.test_metacharacter_in_name_does_not_regex_match_a_decoy_sibling("a+b", "aaab")

    assert not import_record.exists()
