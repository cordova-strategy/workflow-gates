"""Tests that _lib.sh and _config.sh resolve their own directory without forking an external command."""
from __future__ import annotations

from pathlib import Path

import pytest
from helpers import HOOKS_DIR

from .test_bash_floor import _run_in_bash

_SOURCE_AND_CHECK_SCRIPT = """
. "$1" || exit 10
declare -F _config_value >/dev/null || exit 11
[[ -r $_CONFIG_SCHEMA_FILE ]] || exit 12
"""


@pytest.mark.parametrize(
    ("operand", "run_in_hooks_dir"),
    [
        pytest.param("_lib.sh", True, id="lib-sh-by-bare-name"),
        pytest.param("_config.sh", True, id="config-sh-by-bare-name"),
        pytest.param(str(HOOKS_DIR / "_lib.sh"), False, id="lib-sh-by-absolute-path"),
    ],
)
def test_sourcing_a_library_finds_its_siblings_with_no_external_command_on_path(
    tmp_path: Path, operand: str, run_in_hooks_dir: bool
) -> None:
    """An empty PATH makes any unguarded external command that loading forks fail, which shows in the status or stderr.

    It also sends a bare operand to the working directory. A PATH entry that held the file, `.` or an empty
    element included, would give `BASH_SOURCE[0]` a slash and skip the slash-free arms under test.
    """
    empty_path_dir = tmp_path / "empty-path"
    empty_path_dir.mkdir()
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    env = {"HOME": str(home_dir), "PATH": str(empty_path_dir)}

    result = _run_in_bash(
        _SOURCE_AND_CHECK_SCRIPT, operand, env=env, cwd=HOOKS_DIR if run_in_hooks_dir else tmp_path
    )

    assert result.returncode == 0, repr(result)
    assert result.stderr == "", repr(result.stderr)
