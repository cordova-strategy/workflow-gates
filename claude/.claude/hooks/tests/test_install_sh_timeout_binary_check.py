"""Tests for install.sh's timeout-binary check, which refuses a host with neither `timeout` nor `gtimeout`.

Sections:

- the block run alone after sourcing `_config.sh`, with an executable stub named `timeout` or `gtimeout` as the only
  cap binary on PATH;
- the whole script, which must exit before its first mutation of `$HOME`.

The block is extracted by its INSTALL_TEST_FIXTURE markers. A trailing sentinel line shows whether the run got past it.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from helpers import BASH_PATH, HOOKS_DIR, completed_process_output, write_prewarmed_stub

from .conftest import _build_path_with_stub_dir_ahead_of_cap_free_mirror
from .test_git_floor import _git_minimum_version, python_floor_fields, run_install_sh_in_tmp_repo
from .test_install_sh_claude_code_version_check import _extract_marked_block

_CONFIG_SH = HOOKS_DIR / "_config.sh"

_FIXTURE_START = "# INSTALL_TEST_FIXTURE: timeout-binary-check — start\n"
_FIXTURE_END = "# INSTALL_TEST_FIXTURE: timeout-binary-check — end"

_AFTER_BLOCK_SENTINEL = "reached the line after the block"

# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 10


def _run_timeout_binary_check_block(tmp_path: Path, *, binary_name: str) -> subprocess.CompletedProcess:
    """Run the block under `set -e` after sourcing `_config.sh`, with a stub `binary_name` as the only cap binary on PATH."""
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    path = _build_path_with_stub_dir_ahead_of_cap_free_mirror(stub_dir, tmp_path / "farm")
    write_prewarmed_stub(stub_dir / binary_name, "#!/bin/sh\nexit 0\n")
    script = (
        "set -e\n"
        '. "$1"\n'
        f"{_extract_marked_block(_FIXTURE_START, _FIXTURE_END)}\n"
        f"echo '{_AFTER_BLOCK_SENTINEL}'\n"
    )
    return subprocess.run(
        [BASH_PATH, "-c", script, "_", str(_CONFIG_SH)],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": path, "HOME": str(tmp_path)},
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )


class TestTimeoutBinaryCheckBlock:
    @pytest.mark.parametrize("binary_name", ["timeout", "gtimeout"])
    def test_either_binary_name_is_silent_and_does_not_end_the_run(self, tmp_path: Path, binary_name: str) -> None:
        """A Homebrew-coreutils host (`gtimeout` only) and a GNU host (`timeout` only) both pass."""
        result = _run_timeout_binary_check_block(tmp_path, binary_name=binary_name)

        assert result.returncode == 0, completed_process_output(result)
        assert result.stderr == "", completed_process_output(result)
        assert result.stdout == f"{_AFTER_BLOCK_SENTINEL}\n", completed_process_output(result)


class TestTimeoutBinaryCheckPrecedesEveryMutation:
    def test_a_host_with_neither_binary_ends_the_whole_script_before_it_changes_home(self, tmp_path: Path) -> None:
        """Runs a tmp copy of install.sh, so a block moved below the first `mkdir` leaves files under HOME."""
        python_floor_major, python_floor_minor = python_floor_fields()

        result, home = run_install_sh_in_tmp_repo(
            tmp_path,
            python3_stub=f"#!/bin/sh\necho '{python_floor_major} {python_floor_minor}'\n",
            git_version_script=f"echo 'git version {_git_minimum_version()}.0'",
            timeout_binary_on_path=False,
        )

        assert result.returncode == 1, completed_process_output(result)
        assert re.search(r"\btimeout\b", result.stderr), completed_process_output(result)
        assert "gtimeout" in result.stderr, completed_process_output(result)
        left_in_home = list(home.iterdir())
        assert left_in_home == [], (
            f"install.sh changed HOME before the timeout binary check ended it: {left_in_home!r} "
            f"{completed_process_output(result)}"
        )
