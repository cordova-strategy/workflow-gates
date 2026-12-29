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


@pytest.mark.parametrize(
    ("platform", "expected_outcome"),
    [
        pytest.param("darwin", pytest.skip.Exception, id="macos-skips"),
        pytest.param("linux", pytest.fail.Exception, id="linux-fails"),
    ],
)
def test_require_real_binary_declared_absent_on_macos_skips_under_github_actions_only_there(
    monkeypatch, platform: str, expected_outcome: type[BaseException]
) -> None:
    monkeypatch.setattr(helpers.shutil, "which", lambda name: None)
    monkeypatch.setattr(helpers.sys, "platform", platform)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    # A skip where a failure is expected would report this test as skipped, so both outcomes are caught.
    with pytest.raises((pytest.skip.Exception, pytest.fail.Exception)) as outcome:
        require_real_binary("exampletool", _INSTALL_STEP, absent_on_macos=True)

    assert outcome.type is expected_outcome


def test_require_real_binary_fails_under_github_actions_on_macos_when_not_declared_absent_there(monkeypatch) -> None:
    monkeypatch.setattr(helpers.shutil, "which", lambda name: None)
    monkeypatch.setattr(helpers.sys, "platform", "darwin")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    # A skip where a failure is expected would report this test as skipped, so both outcomes are caught.
    with pytest.raises((pytest.skip.Exception, pytest.fail.Exception)) as outcome:
        require_real_binary("exampletool", _INSTALL_STEP)

    assert outcome.type is pytest.fail.Exception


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
