"""Tests for the shared time-limit binary lookup, `_lib_resolve_timeout_binary`.

`_config.sh` holds the definition. Each plugin `_lib.sh` carries a copy, because a plugin cannot source across the
plugin boundary, so these cases pin every copy to `_config.sh`'s and run each plugin's `_lib_jq` through it.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import BASH_PATH, HOOKS_DIR, REPO_ROOT, completed_process_output

from .conftest import (
    _build_path_with_stub_dir_ahead_of_cap_free_mirror,
    _build_path_without_cap_binaries,
    _write_recording_timeout_stub,
    requires_jq,
)
from .test_bash_floor import _PLUGIN_LIBS
from .test_lib_skill_management_plugin_lib import _declared_function_body

_CONFIG_SH = HOOKS_DIR / "_config.sh"
_RESOLVER_NAME = "_lib_resolve_timeout_binary"

# Bounds a hung local bash run; no vendor value applies.
_BASH_RUN_TIMEOUT_SECONDS = 10

_PLUGIN_LIB_PARAMS = [pytest.param(path, id=path.parent.parent.name) for path in _PLUGIN_LIBS]


def _run_lib_jq_emitting_one(plugin_lib: Path, path: str, home: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [BASH_PATH, "-c", '. "$1" && _lib_jq -n 1', "_", str(plugin_lib)],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": path, "HOME": str(home)},
        timeout=_BASH_RUN_TIMEOUT_SECONDS,
    )


@pytest.mark.parametrize("plugin_lib", _PLUGIN_LIB_PARAMS)
def test_plugin_resolver_copy_matches_the_config_sh_definition(plugin_lib: Path) -> None:
    """A copy that drifts from `_config.sh` would resolve a different set of binary names than the stowed hooks do."""
    assert _declared_function_body(plugin_lib, _RESOLVER_NAME) == _declared_function_body(_CONFIG_SH, _RESOLVER_NAME), (
        f"{plugin_lib.relative_to(REPO_ROOT)} diverges from {_CONFIG_SH.relative_to(REPO_ROOT)} in {_RESOLVER_NAME}"
    )


@requires_jq
@pytest.mark.parametrize("plugin_lib", _PLUGIN_LIB_PARAMS)
def test_plugin_lib_jq_runs_under_gtimeout_when_timeout_is_absent(plugin_lib: Path, tmp_path: Path) -> None:
    """A host with only Homebrew's `gtimeout` must still cap the plugin's jq call."""
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    path = _build_path_with_stub_dir_ahead_of_cap_free_mirror(stub_dir, tmp_path / "farm")
    read_gtimeout_calls = _write_recording_timeout_stub(stub_dir, "gtimeout")
    assert shutil.which("timeout", path=path) is None

    result = _run_lib_jq_emitting_one(plugin_lib, path, tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    assert result.stdout.strip() == "1", completed_process_output(result)
    assert read_gtimeout_calls() == [["5", "jq", "-n", "1"]]


@requires_jq
@pytest.mark.parametrize("plugin_lib", _PLUGIN_LIB_PARAMS)
def test_plugin_lib_jq_runs_bare_and_silent_when_neither_binary_is_on_path(plugin_lib: Path, tmp_path: Path) -> None:
    """A host with neither binary keeps today's behavior: jq runs uncapped, with no note on stderr."""
    farm_dir = tmp_path / "farm"
    farm_dir.mkdir()
    path_without_cap_binaries = _build_path_without_cap_binaries(farm_dir)

    result = _run_lib_jq_emitting_one(plugin_lib, path_without_cap_binaries, tmp_path)

    assert result.returncode == 0, completed_process_output(result)
    assert result.stdout.strip() == "1", completed_process_output(result)
    assert result.stderr == "", completed_process_output(result)
