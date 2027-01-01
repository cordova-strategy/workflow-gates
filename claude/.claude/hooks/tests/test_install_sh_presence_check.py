"""Tests for install.sh's presence-check block, which ends the run when a required tool is not on PATH.

The block is extracted by its INSTALL_TEST_FIXTURE markers and run under `set -e`, as install.sh runs it.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from helpers import BASH_PATH, write_prewarmed_stub

from ._install_sh_blocks import PRESENCE_CHECK_TOOLS, _extract_presence_check_block

# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 10


class TestPresenceCheckReportsAnAbsentTool:
    @pytest.mark.parametrize("absent_tool", ["claude", "python3"])
    def test_an_absent_tool_is_reported_by_name_and_exits_1(self, tmp_path: Path, absent_tool: str) -> None:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        for tool in (name for name in PRESENCE_CHECK_TOOLS if name != absent_tool):
            write_prewarmed_stub(bin_dir / tool, "#!/bin/sh\nexit 0\n")
        script = "set -e\n" + _extract_presence_check_block()

        result = subprocess.run(
            [BASH_PATH, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            env={"PATH": str(bin_dir), "HOME": str(tmp_path)},
            timeout=_BASH_RUN_TIMEOUT_SECONDS,
        )

        assert result.returncode == 1, f"stdout={result.stdout!r} stderr={result.stderr!r}"
        assert result.stdout.splitlines()[:1] == [f"Missing dependencies: {absent_tool}"], f"stdout={result.stdout!r}"
