"""Contract tests for helpers.require_real_binary: the path it returns and its skip-locally, fail-in-GitHub-Actions policy."""
from __future__ import annotations

# module object for monkeypatch.setattr: require_real_binary reads shutil.which through helpers at call time
import helpers
import pytest
from helpers import require_real_binary

_INSTALL_STEP = "Install example tool"


def test_require_real_binary_returns_the_resolved_path_when_the_binary_is_installed(monkeypatch) -> None:
    monkeypatch.setattr(helpers.shutil, "which", lambda name: f"/opt/bin/{name}")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    assert require_real_binary("exampletool", _INSTALL_STEP) == "/opt/bin/exampletool"


def test_require_real_binary_fails_naming_the_install_step_under_github_actions_when_absent(monkeypatch) -> None:
    monkeypatch.setattr(helpers.shutil, "which", lambda name: None)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    with pytest.raises(pytest.fail.Exception, match=r'exampletool missing in CI.*"Install example tool"'):
        require_real_binary("exampletool", _INSTALL_STEP)


def test_require_real_binary_skips_outside_github_actions_when_absent(monkeypatch) -> None:
    monkeypatch.setattr(helpers.shutil, "which", lambda name: None)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    with pytest.raises(pytest.skip.Exception, match="exampletool not installed"):
        require_real_binary("exampletool", _INSTALL_STEP)


def test_require_real_binary_skips_when_only_the_generic_ci_variable_is_set_and_binary_is_absent(monkeypatch) -> None:
    monkeypatch.setattr(helpers.shutil, "which", lambda name: None)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("CI", "true")

    with pytest.raises(pytest.skip.Exception):
        require_real_binary("exampletool", _INSTALL_STEP)
