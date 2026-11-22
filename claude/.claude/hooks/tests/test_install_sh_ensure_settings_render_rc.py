"""Tests for the settings.json render check: install.sh's rc-line wiring
(ensure_settings_render) and ensure-settings-render.sh itself, which
repairs the resolved profile's settings.json on every new shell.

The shared _ensure_rc_block helper is exercised in
test_install_sh_local_bin_path.py. These tests cover only the rc line's
content and idempotency, plus ensure-settings-render.sh's repair behavior.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import (
    CI_ZSH_INSTALL_STEP,
    SCRIPTS_DIR,
    assert_cap_engaged,
    require_real_binary,
    run_with_open_stdin,
    scaled_shim_sleep,
    write_scaled_timeout_shim,
)

from ._lib_sh_helpers import _run_lib_call
from .conftest import TIMEOUT_SHIM_SLEEP_SECONDS, _real_timeout_is_gnu_coreutils

_INSTALL_SH = Path(__file__).resolve().parents[4] / "install.sh"
_ENSURE_SCRIPT = SCRIPTS_DIR / "ensure-settings-render.sh"
_BASH = shutil.which("bash") or "/bin/bash"

_RC_HELPERS_START = "# INSTALL_TEST_FIXTURE: rc-block-helpers — start\n"
_RC_HELPERS_END = "# INSTALL_TEST_FIXTURE: rc-block-helpers — end"

_FIXTURE_START = "# INSTALL_TEST_FIXTURE: settings-render-rc — start\n"
_FIXTURE_END = "# INSTALL_TEST_FIXTURE: settings-render-rc — end"


def _extract_block(start_marker: str, end_marker: str, required_substring: str) -> str:
    """Return the text between a start/end INSTALL_TEST_FIXTURE marker pair.

    Delimited by explicit marker comments rather than shell-syntax matching,
    same rationale as test_install_sh_local_bin_path.py's own extraction --
    a future reorder can't silently pick up the wrong text while the test
    keeps passing.
    """
    install_text = _INSTALL_SH.read_text()
    start = install_text.find(start_marker)
    assert start != -1, f"{start_marker!r} not found in {_INSTALL_SH}"
    end = install_text.find(end_marker, start)
    assert end != -1, f"{end_marker!r} not found after start marker in {_INSTALL_SH}"
    block = install_text[start + len(start_marker) : end]
    assert required_substring in block, (
        f"extracted block is missing {required_substring!r}; markers in "
        f"{_INSTALL_SH} are probably misplaced. Got: {block!r}"
    )
    return block


def _run_settings_render_rc_block(
    test_home: Path, path_prefix: Path | None = None
) -> subprocess.CompletedProcess:
    """Run ensure_settings_render with $HOME pointed at an isolated dir.

    Concatenates the rc-block-helpers block (which defines the shared
    _ensure_rc_block/_undo_rc_append/_file_has_active_reference helpers) with
    the settings-render-rc block (which defines ensure_settings_render) --
    the same pairing install.sh itself relies on at runtime, just extracted
    instead of stubbed.
    """
    rc_helpers_block = _extract_block(_RC_HELPERS_START, _RC_HELPERS_END, "_ensure_rc_block")
    render_rc_block = _extract_block(_FIXTURE_START, _FIXTURE_END, "ensure_settings_render")
    env = dict(os.environ)
    env["HOME"] = str(test_home)
    if path_prefix is not None:
        env["PATH"] = f"{path_prefix}{os.pathsep}{env['PATH']}"
    script = "set -e\n" + rc_helpers_block + "\n" + render_rc_block + "\nensure_settings_render\n"
    return subprocess.run(
        [_BASH, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=15,
    )


class TestInstallShSettingsRenderRc:
    def test_appends_render_invocation_to_bashrc_when_absent(self, tmp_path: Path) -> None:
        test_home = tmp_path / "home"
        test_home.mkdir()

        result = _run_settings_render_rc_block(test_home)

        assert result.returncode == 0, f"block must exit 0; stderr={result.stderr!r}"
        bashrc = (test_home / ".bashrc").read_text()
        assert "ensure-settings-render.sh" in bashrc
        assert "BEGIN claude-config: ensure settings.json render" in bashrc

    def test_zshrc_receives_the_same_block_as_bashrc(self, tmp_path: Path) -> None:
        """The executed zsh case skips when zsh is not installed, so this
        check keeps the .zshrc write asserted everywhere. install.sh writes an
        rc file only for a shell found on PATH, so a stub zsh stands in."""
        test_home = tmp_path / "home"
        test_home.mkdir()
        stub_bin = tmp_path / "stub-bin"
        stub_bin.mkdir()
        stub_zsh = stub_bin / "zsh"
        stub_zsh.write_text("#!/bin/sh\nexit 0\n")
        stub_zsh.chmod(0o755)

        result = _run_settings_render_rc_block(test_home, path_prefix=stub_bin)

        assert result.returncode == 0, f"block must exit 0; stderr={result.stderr!r}"
        zshrc = (test_home / ".zshrc").read_text()
        assert "BEGIN claude-config: ensure settings.json render" in zshrc
        assert zshrc == (test_home / ".bashrc").read_text()

    def test_second_run_is_a_byte_for_byte_no_op(self, tmp_path: Path) -> None:
        test_home = tmp_path / "home"
        test_home.mkdir()

        first = _run_settings_render_rc_block(test_home)
        assert first.returncode == 0, f"first run must exit 0; stderr={first.stderr!r}"
        after_first = (test_home / ".bashrc").read_text()

        second = _run_settings_render_rc_block(test_home)
        assert second.returncode == 0, f"second run must exit 0; stderr={second.stderr!r}"
        assert (test_home / ".bashrc").read_text() == after_first, (
            "a second run must not duplicate the render invocation"
        )

    def test_preserves_existing_rc_content(self, tmp_path: Path) -> None:
        test_home = tmp_path / "home"
        test_home.mkdir()
        bashrc = test_home / ".bashrc"
        bashrc.write_text("alias ll='ls -la'\n")

        result = _run_settings_render_rc_block(test_home)

        assert result.returncode == 0, f"block must exit 0; stderr={result.stderr!r}"
        content = bashrc.read_text()
        assert "alias ll='ls -la'" in content
        assert "ensure-settings-render.sh" in content

    def test_dangling_symlinked_bashrc_warns_and_skips(self, tmp_path: Path) -> None:
        """Pins that ensure_settings_render passes its own needle/description/
        hint-line arguments through _ensure_rc_block correctly, not just that
        _ensure_rc_block's safety net works in the abstract (already covered
        exhaustively for ensure_local_bin_on_path in
        test_install_sh_local_bin_path.py) -- a future edit that special-cases
        one caller's argument shape would otherwise go uncaught here."""
        test_home = tmp_path / "home"
        test_home.mkdir()
        (test_home / ".bashrc").symlink_to(tmp_path / "nonexistent-target")

        result = _run_settings_render_rc_block(test_home)

        assert result.returncode == 0, f"block must exit 0; stderr={result.stderr!r}"
        assert not (test_home / ".bashrc.local").exists(), (
            "a dangling symlink must not produce a companion write"
        )
        assert "ensure-settings-render.sh" in result.stderr
        assert "symlink" in result.stderr


def _make_home_with_base(tmp_path: Path, base_content: dict) -> Path:
    """An isolated $HOME with a real render-settings.sh (symlinked, not
    reimplemented, so these tests exercise the actual script under review)
    and a tracked settings.base.json."""
    home = tmp_path / "home"
    scripts_dir = home / ".claude" / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
    (home / ".claude" / "settings.base.json").write_text(json.dumps(base_content))
    return home


# If ensure-settings-render.sh's render cap ever flakes a test that calls this
# helper, give that test the timing marker.
def _run_ensure_script(
    test_home: Path, extra_path_dir: Path | None = None
) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["HOME"] = str(test_home)
    env.pop("CLAUDE_CONFIG_DIR", None)
    if extra_path_dir is not None:
        env["PATH"] = f"{extra_path_dir}:{env['PATH']}"
    return subprocess.run(
        [str(_ENSURE_SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=15,
    )


class TestEnsureSettingsRenderScript:
    """Each broken settings.json state must end with a real, base-carrying
    settings.json, and an unrenderable base must warn and leave no partial
    file.
    """

    def test_dangling_symlink_is_replaced_by_a_real_rendered_file(self, tmp_path: Path) -> None:
        base_content = {"otherKey": "base-value"}
        home = _make_home_with_base(tmp_path, base_content)
        (home / ".claude" / "settings.json").symlink_to(tmp_path / "nonexistent-target")

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rendered = home / ".claude" / "settings.json"
        assert rendered.exists() and not rendered.is_symlink(), (
            "settings.json must end up a plain regenerated file, not a "
            f"symlink; stderr={result.stderr!r}"
        )
        assert json.loads(rendered.read_text()) == base_content

    def test_plain_missing_file_is_created(self, tmp_path: Path) -> None:
        base_content = {"otherKey": "base-value"}
        home = _make_home_with_base(tmp_path, base_content)
        # settings.json deliberately absent -- e.g. a fresh machine mid-install.

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rendered = home / ".claude" / "settings.json"
        assert rendered.exists() and not rendered.is_symlink()
        assert json.loads(rendered.read_text()) == base_content

    def test_symlink_resolving_to_session_written_stub_is_replaced(self, tmp_path: Path) -> None:
        """A write-through shape: a settings.json symlink that
        still resolves, but only to a stub a live session wrote through it
        (e.g. a /theme change), carrying none of base's own keys.
        """
        base_content = {"permissions": {"deny": ["x"]}}
        home = _make_home_with_base(tmp_path, base_content)
        stub_target = tmp_path / "stub-settings.json"
        stub_target.write_text(json.dumps({"theme": "dark"}))
        (home / ".claude" / "settings.json").symlink_to(stub_target)

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rendered = home / ".claude" / "settings.json"
        assert rendered.exists() and not rendered.is_symlink()
        merged = json.loads(rendered.read_text())
        assert merged["permissions"] == {"deny": ["x"]}
        assert merged["theme"] == "dark", (
            "an unclaimed top-level key from the stub must still carry "
            "forward under rule 3"
        )

    def test_unrenderable_base_warns_and_leaves_no_partial_file(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
        # No settings.base.json written -- render-settings.sh's own
        # missing-base check fails the render.

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"must always exit 0; stderr={result.stderr!r}"
        assert f"render of {home}/.claude/settings.json failed" in result.stderr
        assert not (home / ".claude" / "settings.json").exists()

    def test_failure_names_the_real_repo_path_when_manifest_present(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
        repo_dir = tmp_path / "check out" / "claude-config"
        (home / ".claude-config-source").write_text(f"{repo_dir}\n")
        # No settings.base.json written -- render-settings.sh's own
        # missing-base check fails the render.

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"must always exit 0; stderr={result.stderr!r}"
        assert shlex.split(result.stderr.rsplit("run: ", 1)[1]) == ["cd", str(repo_dir), "&&", "./install.sh"]

    def test_missing_render_script_is_silent(self, tmp_path: Path) -> None:
        """A mid-install state (render-settings.sh not yet stowed) must not
        warn -- install.sh itself is already responsible for that state."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)

        result = _run_ensure_script(home)

        assert result.returncode == 0
        assert result.stderr == ""
        assert result.stdout == ""

    def test_successful_render_over_a_real_settings_json_is_silent(self, tmp_path: Path) -> None:
        """A stale prior settings.json re-rendered to changed content, with an
        empty disclosure, must not warn -- only a render failure adds
        ensure-settings-render.sh's own hint."""
        base_content = {"otherKey": "base-value"}
        home = _make_home_with_base(tmp_path, base_content)
        (home / ".claude" / "settings.json").write_text(json.dumps({"otherKey": "stale"}))

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stderr == ""
        assert result.stdout == ""
        assert json.loads((home / ".claude" / "settings.json").read_text()) == base_content


class TestEnsureSettingsRenderOpenStdin:
    """The rc line runs the script in every new shell, so it must not read stdin."""

    def test_render_does_not_block_on_an_open_stdin_pipe(self, tmp_path: Path) -> None:
        home = _make_home_with_base(tmp_path, {"otherKey": "base-value"})
        env = {**os.environ, "HOME": str(home)}
        env.pop("CLAUDE_CONFIG_DIR", None)

        result = run_with_open_stdin([str(_ENSURE_SCRIPT)], env=env)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stdout == ""
        assert result.stderr == ""
        assert json.loads((home / ".claude" / "settings.json").read_text()) == {"otherKey": "base-value"}


class TestEnsureSettingsRenderTimeoutGuard:
    """A stalled render-settings.sh must not hang shell startup indefinitely."""

    def test_hung_render_is_bounded_by_timeout(self, tmp_path: Path) -> None:
        if not shutil.which("timeout") and not shutil.which("gtimeout"):
            pytest.skip("neither timeout(1) nor gtimeout(1) available")
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        write_scaled_timeout_shim(bin_dir)
        stub = scripts_dir / "render-settings.sh"
        stub.write_text(f"#!/bin/bash\nsleep {scaled_shim_sleep(TIMEOUT_SHIM_SLEEP_SECONDS)}\n")
        stub.chmod(0o755)
        (home / ".claude" / "settings.base.json").write_text(json.dumps({"otherKey": "v"}))

        with assert_cap_engaged(bin_dir, production_cap=5, command="render-settings.sh"):
            result = _run_ensure_script(home, extra_path_dir=bin_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "did not finish within its 5s cap" in result.stderr, (
            "a render killed by the timeout must exit with a cap-kill status, "
            "triggering the cap hint -- an uncapped render would instead "
            "succeed silently after sleeping the full duration"
        )

    # A plain `sleep` stub dies to the cap's SIGTERM whether or not `-k` is present, so it cannot pin `-k`.
    # A SIGTERM-immune stub ends only through the grace-expiry SIGKILL; without `-k` it outlives
    # _run_ensure_script's own subprocess timeout.
    def test_sigterm_immune_render_is_killed_through_the_grace(self, tmp_path: Path) -> None:
        if not _real_timeout_is_gnu_coreutils():
            pytest.skip("the scaled grace needs GNU timeout(1)")
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        write_scaled_timeout_shim(bin_dir)
        stub = scripts_dir / "render-settings.sh"
        stub.write_text("#!/bin/bash\ntrap '' TERM; exec sleep 30\n")
        stub.chmod(0o755)
        (home / ".claude" / "settings.base.json").write_text(json.dumps({"otherKey": "v"}))

        with assert_cap_engaged(bin_dir, production_cap=5, command="render-settings.sh"):
            result = _run_ensure_script(home, extra_path_dir=bin_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "did not finish within its 5s cap (exit 137)" in result.stderr


class TestEnsureSettingsRenderWithoutTimeoutBinary:
    """Neither timeout(1) nor gtimeout(1) on PATH: the render still runs, and
    a healthy shell start prints nothing, since a note repeated in every new
    shell would drown the render-failure hint on the same stderr channel."""

    # Everything ensure-settings-render.sh and render-settings.sh invoke by
    # name, minus timeout and gtimeout.
    _TOOLS = ("bash", "cat", "chmod", "jq", "mktemp", "mv", "rm")

    def _path_without_timeout(self, tmp_path: Path) -> str:
        bin_dir = tmp_path / "bin-no-timeout"
        bin_dir.mkdir()
        for tool in self._TOOLS:
            tool_path = shutil.which(tool)
            assert tool_path is not None, f"{tool} must be installed to run this test"
            (bin_dir / tool).symlink_to(tool_path)
        return str(bin_dir)

    def test_render_runs_uncapped_and_adds_no_stderr_line(self, tmp_path: Path) -> None:
        base_content = {"otherKey": "base-value"}
        home = _make_home_with_base(tmp_path, base_content)
        env = {**os.environ, "HOME": str(home), "PATH": self._path_without_timeout(tmp_path)}
        env.pop("CLAUDE_CONFIG_DIR", None)

        result = subprocess.run(
            [str(_ENSURE_SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=15,
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stderr == ""
        assert result.stdout == ""
        assert json.loads((home / ".claude" / "settings.json").read_text()) == base_content

    def test_failing_render_still_warns_and_exits_zero(self, tmp_path: Path) -> None:
        """The uncapped branch has its own `|| render_status=$?`; dropping it
        would leave the status 0 and lose the failure hint silently."""
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        stub = scripts_dir / "render-settings.sh"
        stub.write_text("#!/bin/bash\nexit 1\n")
        stub.chmod(0o755)
        env = {**os.environ, "HOME": str(home), "PATH": self._path_without_timeout(tmp_path)}
        env.pop("CLAUDE_CONFIG_DIR", None)

        result = subprocess.run(
            [str(_ENSURE_SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=15,
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert f"render of {home}/.claude/settings.json failed -- see the error above" in result.stderr
        assert "5s cap" not in result.stderr


class TestEnsureSettingsRenderWithGtimeoutOnly:
    """gtimeout(1) on PATH with no timeout(1), as under Homebrew coreutils on
    macOS: the render must still run capped, not take the uncapped branch."""

    def _run_with_gtimeout_shim(
        self, tmp_path: Path, real_timeout: str, shim_prelude: str, stub_body: str
    ) -> subprocess.CompletedProcess:
        """Run the script on a closed PATH whose only timeout binary is a
        `gtimeout` shim. The shim runs `shim_prelude`, then shrinks the 5s
        production cap and 2s grace to sub-second values for the real binary.
        The shim is named gtimeout, so a probe that ignores gtimeout never
        reaches it."""
        bin_dir = tmp_path / "bin-gtimeout-only"
        bin_dir.mkdir()
        for tool in (*TestEnsureSettingsRenderWithoutTimeoutBinary._TOOLS, "sleep"):
            tool_path = shutil.which(tool)
            assert tool_path is not None, f"{tool} must be installed to run this test"
            (bin_dir / tool).symlink_to(tool_path)
        gtimeout_shim = bin_dir / "gtimeout"
        gtimeout_shim.write_text(
            f'#!/bin/bash\n{shim_prelude}exec {shlex.quote(real_timeout)} -k 0.5 1 "${{@:4}}"\n'
        )
        gtimeout_shim.chmod(0o755)
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        stub = scripts_dir / "render-settings.sh"
        stub.write_text(f"#!/bin/bash\n{stub_body}\n")
        stub.chmod(0o755)
        env = {**os.environ, "HOME": str(home), "PATH": str(bin_dir)}
        env.pop("CLAUDE_CONFIG_DIR", None)
        return subprocess.run(
            [str(_ENSURE_SCRIPT)], capture_output=True, text=True, check=False, env=env, timeout=30
        )

    def test_hung_render_is_bounded_by_gtimeout(self, tmp_path: Path) -> None:
        real_timeout = shutil.which("timeout") or shutil.which("gtimeout")
        if real_timeout is None:
            pytest.skip("neither timeout(1) nor gtimeout(1) available")

        result = self._run_with_gtimeout_shim(
            tmp_path, real_timeout, "", f"sleep {TIMEOUT_SHIM_SLEEP_SECONDS}"
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "did not finish within its 5s cap (exit 124)" in result.stderr, (
            "a render killed through gtimeout must hit the cap hint -- an "
            "uncapped render would instead succeed silently after sleeping "
            "the full duration"
        )

    def test_gtimeout_receives_the_grace_and_kills_a_sigterm_immune_render(self, tmp_path: Path) -> None:
        """The shim exits 99 unless it is called with the production
        `-k 2 5`, so a dropped grace shows as a non-cap failure instead of
        depending on where the arguments land."""
        real_timeout = shutil.which("timeout") or shutil.which("gtimeout")
        if real_timeout is None:
            pytest.skip("neither timeout(1) nor gtimeout(1) available")
        if not _real_timeout_is_gnu_coreutils():
            pytest.skip("the sub-second grace needs GNU timeout(1)")

        result = self._run_with_gtimeout_shim(
            tmp_path, real_timeout, '[ "$1 $2 $3" = "-k 2 5" ] || exit 99\n', "trap '' TERM; exec sleep 30"
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "did not finish within its 5s cap (exit 137)" in result.stderr


class TestEnsureSettingsRenderProbeOrder:
    """The script caps the render with the first of timeout, gtimeout it finds,
    and runs it uncapped when neither exists. Each shim logs its own name and
    runs the render without enforcing a cap, so the log shows which binary the
    probe chose."""

    @pytest.mark.parametrize(
        ("shims_on_path", "expected_log"),
        [
            pytest.param(("timeout", "gtimeout"), ["timeout", "render"], id="timeout_wins_over_gtimeout"),
            pytest.param(("gtimeout",), ["gtimeout", "render"], id="gtimeout_when_timeout_absent"),
            pytest.param((), ["render"], id="uncapped_when_neither_present"),
        ],
    )
    def test_probe_picks_first_available_cap_binary(
        self, tmp_path: Path, shims_on_path: tuple[str, ...], expected_log: list[str]
    ) -> None:
        bin_dir = tmp_path / "bin-probe-order"
        bin_dir.mkdir()
        for tool in TestEnsureSettingsRenderWithoutTimeoutBinary._TOOLS:
            tool_path = shutil.which(tool)
            assert tool_path is not None, f"{tool} must be installed to run this test"
            (bin_dir / tool).symlink_to(tool_path)
        call_log = tmp_path / "calls.log"
        for shim_name in shims_on_path:
            shim = bin_dir / shim_name
            shim.write_text(f'#!/bin/bash\necho {shim_name} >> {shlex.quote(str(call_log))}\nexec "${{@:4}}"\n')
            shim.chmod(0o755)
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        stub = scripts_dir / "render-settings.sh"
        stub.write_text(f"#!/bin/bash\necho render >> {shlex.quote(str(call_log))}\n")
        stub.chmod(0o755)
        env = {**os.environ, "HOME": str(home), "PATH": str(bin_dir)}
        env.pop("CLAUDE_CONFIG_DIR", None)

        result = subprocess.run(
            [str(_ENSURE_SCRIPT)], capture_output=True, text=True, check=False, env=env, timeout=15
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert call_log.read_text().splitlines() == expected_log


class TestEnsureSettingsRenderRepeatRuns:
    """Every run renders; render-settings.sh itself skips the write when the
    result is unchanged, so ensure-settings-render.sh keeps no cache."""

    def _make_home_with_counting_stub(self, tmp_path: Path, base_content: dict) -> tuple[Path, Path]:
        """Home whose render-settings.sh wrapper counts invocations (one
        line per call to invocations.log) before delegating to the real
        script."""
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        invocations = home / "invocations.log"
        real_render = SCRIPTS_DIR / "render-settings.sh"
        stub = scripts_dir / "render-settings.sh"
        stub.write_text(
            f"#!/bin/bash\n"
            f'echo invoked >> "{invocations}"\n'
            f'exec "{real_render}" "$@"\n'
        )
        stub.chmod(0o755)
        (home / ".claude" / "settings.base.json").write_text(json.dumps(base_content))
        return home, invocations

    def test_unchanged_inputs_render_again_without_rewriting_settings_json(self, tmp_path: Path) -> None:
        home, invocations = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})
        rendered_path = home / ".claude" / "settings.json"

        first = _run_ensure_script(home)
        assert first.returncode == 0, f"stderr={first.stderr!r}"
        os.utime(rendered_path, ns=(1_000_000_000, 1_000_000_000))

        second = _run_ensure_script(home)

        assert second.returncode == 0, f"stderr={second.stderr!r}"
        assert second.stderr == ""
        assert second.stdout == ""
        assert invocations.read_text().count("invoked\n") == 2
        assert rendered_path.stat().st_mtime_ns == 1_000_000_000, (
            "an unchanged render must leave settings.json untouched"
        )

    def test_no_cache_file_is_written(self, tmp_path: Path) -> None:
        home, _ = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})

        _run_ensure_script(home)

        assert sorted(path.name for path in (home / ".claude").iterdir() if path.name.startswith(".")) == []

    def test_changed_base_file_is_rendered(self, tmp_path: Path) -> None:
        home, _ = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})

        _run_ensure_script(home)
        (home / ".claude" / "settings.base.json").write_text(json.dumps({"otherKey": "changed"}))
        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rendered = json.loads((home / ".claude" / "settings.json").read_text())
        assert rendered == {"otherKey": "changed"}

    def test_changed_overlay_file_is_rendered(self, tmp_path: Path) -> None:
        home, _ = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})
        overlay_file = home / ".claude" / "settings.overlay.json"
        overlay_file.write_text(json.dumps({"skillListingBudgetFraction": 0.2}))

        _run_ensure_script(home)
        overlay_file.write_text(json.dumps({"skillListingBudgetFraction": 0.4}))
        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rendered = json.loads((home / ".claude" / "settings.json").read_text())
        assert rendered["skillListingBudgetFraction"] == 0.4

    def test_corrupted_target_is_repaired(self, tmp_path: Path) -> None:
        home, _ = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})
        _run_ensure_script(home)
        rendered_path = home / ".claude" / "settings.json"
        rendered_path.write_text("{not valid json")

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert json.loads(rendered_path.read_text()) == {"otherKey": "v"}

    def test_zero_byte_target_is_repaired_without_a_failure_hint(self, tmp_path: Path) -> None:
        """A settings.json truncated to zero bytes is the corruption shape the
        repair most needs to handle."""
        home, _ = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})
        _run_ensure_script(home)
        rendered_path = home / ".claude" / "settings.json"
        rendered_path.write_text("")

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "render of" not in result.stderr
        assert json.loads(rendered_path.read_text()) == {"otherKey": "v"}

    def test_write_through_symlink_is_replaced_with_a_regular_file(self, tmp_path: Path) -> None:
        home, _ = self._make_home_with_counting_stub(tmp_path, {"otherKey": "v"})
        _run_ensure_script(home)
        stub_target = tmp_path / "stub-settings.json"
        stub_target.write_text(json.dumps({"theme": "dark"}))
        rendered_path = home / ".claude" / "settings.json"
        rendered_path.unlink()
        rendered_path.symlink_to(stub_target)

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert not rendered_path.is_symlink()
        assert "render of" not in result.stderr

    def test_failing_render_warns_on_every_run(self, tmp_path: Path) -> None:
        """A failed render must not suppress the next shell's warning."""
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
        # No settings.base.json, so every render fails.

        first = _run_ensure_script(home)
        second = _run_ensure_script(home)

        assert "render of" in first.stderr
        assert "render of" in second.stderr


class TestEnsureSettingsRenderProfileResolution:
    """The script follows an inherited CLAUDE_CONFIG_DIR and stays silent for
    a profile this repo never stowed into."""

    def _run_with_config_dir(self, home: Path, config_dir: Path | str) -> subprocess.CompletedProcess:
        env = {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(config_dir)}
        return subprocess.run(
            [str(_ENSURE_SCRIPT)], capture_output=True, text=True, check=False, env=env, timeout=15
        )

    def _make_home_with_render_script(self, tmp_path: Path) -> Path:
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
        return home

    def test_profile_with_a_base_file_is_rendered_in_place(self, tmp_path: Path) -> None:
        home = self._make_home_with_render_script(tmp_path)
        profile_dir = tmp_path / "profile"
        profile_dir.mkdir()
        (profile_dir / "settings.base.json").write_text(json.dumps({"otherKey": "profile-value"}))

        result = self._run_with_config_dir(home, profile_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert json.loads((profile_dir / "settings.json").read_text()) == {"otherKey": "profile-value"}
        assert not (home / ".claude" / "settings.json").exists()

    def test_profile_without_a_base_file_is_left_alone_and_silent(self, tmp_path: Path) -> None:
        home = self._make_home_with_render_script(tmp_path)
        profile_dir = tmp_path / "profile"
        profile_dir.mkdir()

        result = self._run_with_config_dir(home, profile_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stderr == ""
        assert result.stdout == ""
        assert not (profile_dir / "settings.json").exists()

    def test_default_profile_spelled_through_config_dir_still_reports_a_missing_base(
        self, tmp_path: Path
    ) -> None:
        home = self._make_home_with_render_script(tmp_path)

        result = self._run_with_config_dir(home, home / ".claude")

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert f"render of {home}/.claude/settings.json failed" in result.stderr

    def test_failed_profile_render_hint_names_the_profile_and_a_working_command(
        self, tmp_path: Path
    ) -> None:
        home = self._make_home_with_render_script(tmp_path)
        profile_dir = tmp_path / "profile"
        profile_dir.mkdir()
        (profile_dir / "settings.base.json").write_text("{not valid json")

        result = self._run_with_config_dir(home, profile_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert f"render of {profile_dir}/settings.json failed" in result.stderr
        assert f"CLAUDE_CONFIG_DIR={profile_dir} ~/.claude/scripts/render-settings.sh" in result.stderr
        assert "./install.sh" not in result.stderr

    def test_failed_profile_render_hint_quotes_a_profile_path_with_a_space(
        self, tmp_path: Path
    ) -> None:
        home = self._make_home_with_render_script(tmp_path)
        profile_dir = tmp_path / "my profile"
        profile_dir.mkdir()
        (profile_dir / "settings.base.json").write_text("{not valid json")

        result = self._run_with_config_dir(home, profile_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        suggested_command = result.stderr.rsplit("run: ", 1)[1]
        assert shlex.split(suggested_command) == [
            f"CLAUDE_CONFIG_DIR={profile_dir}",
            "~/.claude/scripts/render-settings.sh",
        ]

    @pytest.mark.parametrize("spelling", ["trailing-slash", "symlink-alias"])
    def test_default_profile_spelled_differently_still_reports_a_missing_base(
        self, tmp_path: Path, spelling: str
    ) -> None:
        """The profile gate compares files, not strings: a spelling of the
        default profile is the default profile, whose missing base is the
        dangling-symlink state the hint exists to report."""
        home = self._make_home_with_render_script(tmp_path)
        default_profile = home / ".claude"
        config_dir: Path | str
        if spelling == "trailing-slash":
            # A str, not a Path: pathlib drops the trailing slash.
            config_dir = f"{default_profile}/"
        else:
            config_dir = tmp_path / "alias-of-default"
            config_dir.symlink_to(default_profile)

        result = self._run_with_config_dir(home, config_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "settings.json failed" in result.stderr
        assert "re-run install.sh from your claude-config checkout" in result.stderr

    def test_default_profile_spelled_with_a_trailing_slash_is_rendered_in_place(
        self, tmp_path: Path
    ) -> None:
        home = self._make_home_with_render_script(tmp_path)
        (home / ".claude" / "settings.base.json").write_text(json.dumps({"otherKey": "base-value"}))

        result = self._run_with_config_dir(home, f"{home / '.claude'}/")

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert json.loads((home / ".claude" / "settings.json").read_text()) == {"otherKey": "base-value"}


class TestEnsureSettingsRenderFailureStatus:
    """The failure hint says what happened: a cap-kill status names the cap
    (the render printed nothing), any other status points at the render's own
    error."""

    def _make_home_with_stub_render(self, tmp_path: Path, exit_status: int) -> Path:
        home = tmp_path / "home"
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        stub = scripts_dir / "render-settings.sh"
        stub.write_text(f"#!/bin/bash\nexit {exit_status}\n")
        stub.chmod(0o755)
        return home

    @pytest.mark.parametrize("cap_kill_status", [124, 137, 143])
    def test_cap_kill_status_names_the_cap_and_does_not_point_at_an_absent_error(
        self, tmp_path: Path, cap_kill_status: int
    ) -> None:
        home = self._make_home_with_stub_render(tmp_path, cap_kill_status)

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert f"did not finish within its 5s cap (exit {cap_kill_status})" in result.stderr
        assert "see the error above" not in result.stderr

    @pytest.mark.parametrize("ordinary_failure_status", [1, 2, 125])
    def test_ordinary_failure_status_points_at_the_renders_own_error(
        self, tmp_path: Path, ordinary_failure_status: int
    ) -> None:
        home = self._make_home_with_stub_render(tmp_path, ordinary_failure_status)

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert f"render of {home}/.claude/settings.json failed -- see the error above" in result.stderr
        assert "5s cap" not in result.stderr

    # Boundary statuses around each member of the library's cap-kill set, plus ordinary failures.
    @pytest.mark.parametrize("status", [1, 2, 123, 124, 125, 136, 137, 138, 142, 143, 144, 255])
    def test_cap_hint_classification_matches_the_library(self, tmp_path: Path, status: int) -> None:
        """The script inlines the cap-kill status set instead of sourcing
        _lib.sh, so it can drift from _lib_status_consistent_with_cap_kill.
        Only the sampled statuses are compared, so a status added to the
        library fails here only if the sample reaches it."""
        library_result = _run_lib_call(
            f"_lib_status_consistent_with_cap_kill {status}; echo $?", env=dict(os.environ)
        )
        assert library_result.returncode == 0, repr(library_result)
        library_says_cap_kill = library_result.stdout == "0\n"
        home = self._make_home_with_stub_render(tmp_path, status)

        result = _run_ensure_script(home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert ("5s cap" in result.stderr) is library_says_cap_kill, (
            f"exit {status}: library cap-kill={library_says_cap_kill}, script stderr={result.stderr!r}"
        )

    # One per printf arm in ensure-settings-render.sh's failure hint.
    _HINT_ARMS = ("default-profile-without-manifest", "default-profile-with-manifest", "non-default-profile")

    def _run_failing_render(
        self, tmp_path: Path, arm: str, status: int, settings_state: str
    ) -> subprocess.CompletedProcess:
        """Run the script against a render stub that exits `status`, in the
        profile `arm` selects, with settings.json in `settings_state`:
        existing (a prior render carrying a deny rule), absent, or dangling."""
        home = self._make_home_with_stub_render(tmp_path, status)
        if arm == "non-default-profile":
            profile_dir = tmp_path / "profile"
            profile_dir.mkdir()
            (profile_dir / "settings.base.json").write_text("{}")
        else:
            profile_dir = home / ".claude"
        if arm == "default-profile-with-manifest":
            (home / ".claude-config-source").write_text(f"{tmp_path / 'checkout'}\n")
        settings_path = profile_dir / "settings.json"
        if settings_state == "existing":
            settings_path.write_text(json.dumps({"permissions": {"deny": ["Bash(sudo *)"]}}))
        elif settings_state == "dangling":
            settings_path.symlink_to(tmp_path / "nonexistent-target")
        env = {**os.environ, "HOME": str(home)}
        env.pop("CLAUDE_CONFIG_DIR", None)
        if arm == "non-default-profile":
            env["CLAUDE_CONFIG_DIR"] = str(profile_dir)
        return subprocess.run(
            [str(_ENSURE_SCRIPT)], capture_output=True, text=True, check=False, env=env, timeout=15
        )

    @staticmethod
    def _arm_recovery_command(tmp_path: Path, arm: str) -> str:
        """The recovery command only `arm`'s printf emits, so a case that
        asserts it has reached the arm its parameter names."""
        return {
            "default-profile-without-manifest": "re-run install.sh from your claude-config checkout.",
            "default-profile-with-manifest": f"cd {tmp_path / 'checkout'} && ./install.sh",
            "non-default-profile": f"CLAUDE_CONFIG_DIR={tmp_path / 'profile'} ~/.claude/scripts/render-settings.sh",
        }[arm]

    @pytest.mark.parametrize("status", [1, 124])
    @pytest.mark.parametrize("arm", _HINT_ARMS)
    def test_failure_hint_over_an_existing_settings_json_says_its_rules_are_kept_and_base_changes_wait(
        self, tmp_path: Path, arm: str, status: int
    ) -> None:
        result = self._run_failing_render(tmp_path, arm, status, "existing")

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "an existing settings.json keeps its previous deny rules and hooks" in result.stderr
        assert "base changes are not delivered until the render succeeds" in result.stderr
        assert "no deny rules or hooks are active" not in result.stderr
        assert self._arm_recovery_command(tmp_path, arm) in result.stderr

    @pytest.mark.parametrize("settings_state", ["absent", "dangling"])
    @pytest.mark.parametrize("arm", _HINT_ARMS)
    def test_failure_hint_with_no_usable_settings_json_says_no_deny_rules_or_hooks_are_active(
        self, tmp_path: Path, arm: str, settings_state: str
    ) -> None:
        """A missing or dangling settings.json holds no deny rules, so the
        hint must not reassure about previous ones (install.sh's notice uses
        the same -f condition)."""
        result = self._run_failing_render(tmp_path, arm, 1, settings_state)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert (
            "settings.json is missing or dangling, so no deny rules or hooks are active until the render succeeds"
            in result.stderr
        )
        assert "previous deny rules" not in result.stderr
        assert self._arm_recovery_command(tmp_path, arm) in result.stderr


def _rc_sourcing_env(home: Path, **overrides: str) -> dict[str, str]:
    """The inherited environment with HOME set to `home` and every variable that
    changes which startup file or sentinel a sourced rc block sees removed first."""
    env = {**os.environ, "HOME": str(home)}
    for inherited_name in ("ZDOTDIR", "BASH_ENV", "ENV", "CLAUDE_ENSURE_SETTINGS_RENDER_ACTIVE"):
        env.pop(inherited_name, None)
    return {**env, **overrides}


class TestRcBlockExecution:
    """The block install.sh writes into an rc file must work when a new shell
    sources it, not only contain the script's name."""

    def _make_stowed_home(self, tmp_path: Path) -> Path:
        """An isolated $HOME shaped like a stowed install: the two scripts
        the rc block reaches, symlinked in, plus a settings.base.json. No
        hooks/ directory, because ensure-settings-render.sh sources no
        library."""
        home = tmp_path / "home"
        claude_dir = home / ".claude"
        scripts_dir = claude_dir / "scripts"
        scripts_dir.mkdir(parents=True)
        for script_name in ("ensure-settings-render.sh", "render-settings.sh"):
            (scripts_dir / script_name).symlink_to(SCRIPTS_DIR / script_name)
        (claude_dir / "settings.base.json").write_text(json.dumps({"otherKey": "base-value"}))
        return home

    @pytest.mark.parametrize("shell_name", ["bash", "zsh"])
    def test_sourcing_the_written_rc_file_renders_settings_json(
        self, tmp_path: Path, shell_name: str
    ) -> None:
        """install.sh appends the identical block to both rc files, so each
        shell's startup file is sourced by its own shell.

        The stub-zsh test above proves that .zshrc receives the text, not
        that zsh runs it, so this case needs a real zsh."""
        shell_path = require_real_binary(shell_name, CI_ZSH_INSTALL_STEP)
        home = self._make_stowed_home(tmp_path)
        written = _run_settings_render_rc_block(home)
        assert written.returncode == 0, f"stderr={written.stderr!r}"
        env = _rc_sourcing_env(home)
        env.pop("CLAUDE_CONFIG_DIR", None)

        result = subprocess.run(
            [shell_path, "-c", f'. "$HOME/.{shell_name}rc"'],
            capture_output=True,
            text=True,
            check=False,
            env=env,
            timeout=30,
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert json.loads((home / ".claude" / "settings.json").read_text()) == {"otherKey": "base-value"}


class TestRcBlockReentryAndStatus:
    """The rc block's own text must neither re-enter through a child bash nor
    fail the rc file that carries it. These run the block, so a regression in
    its guard or its trailing status shows up as a changed count or status."""

    def _written_home(self, tmp_path: Path, shell_name: str) -> Path:
        require_real_binary(shell_name, CI_ZSH_INSTALL_STEP)
        home = tmp_path / "home"
        home.mkdir()
        written = _run_settings_render_rc_block(home)
        assert written.returncode == 0, f"stderr={written.stderr!r}"
        return home

    def _install_stub_script(self, home: Path, body: str) -> None:
        scripts_dir = home / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        stub = scripts_dir / "ensure-settings-render.sh"
        stub.write_text(f"#!/usr/bin/env bash\n{body}\n")
        stub.chmod(0o755)

    def _install_counting_stub(self, home: Path, *, exit_status: int = 0) -> Path:
        """A stand-in ensure-settings-render.sh that records each run, then exits `exit_status`."""
        counter = home / "stub-runs"
        self._install_stub_script(home, f"echo run >> {shlex.quote(str(counter))}\nexit {exit_status}")
        return counter

    def _source_rc_and_report_status(self, home: Path, shell_name: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(shutil.which(shell_name)), "-c", f'. "$HOME/.{shell_name}rc"; echo "status=$?"'],
            capture_output=True,
            text=True,
            check=False,
            env=_rc_sourcing_env(home),
            timeout=15,
        )

    @pytest.mark.parametrize("shell_name", ["bash", "zsh"])
    def test_absent_script_leaves_the_sourcing_shell_with_status_zero(
        self, tmp_path: Path, shell_name: str
    ) -> None:
        """A mid-install checkout has no script yet; an rc file that returned
        1 there would fail every `set -e` caller that sources it."""
        home = self._written_home(tmp_path, shell_name)

        result = self._source_rc_and_report_status(home, shell_name)

        assert result.stdout == "status=0\n", f"stderr={result.stderr!r}"
        assert result.stderr == ""

    @pytest.mark.parametrize("shell_name", ["bash", "zsh"])
    def test_failing_script_leaves_the_sourcing_shell_with_status_zero(
        self, tmp_path: Path, shell_name: str
    ) -> None:
        home = self._written_home(tmp_path, shell_name)
        counter = self._install_counting_stub(home, exit_status=3)

        result = self._source_rc_and_report_status(home, shell_name)

        assert counter.read_text() == "run\n", "the failing stub never ran"
        assert result.stdout == "status=0\n", f"stderr={result.stderr!r}"

    def test_sentinel_does_not_leak_into_the_sourcing_shell(self, tmp_path: Path) -> None:
        """The sentinel must live only in the script's environment, or every
        later bash started from this shell would skip the render."""
        home = self._written_home(tmp_path, "bash")
        counter = self._install_counting_stub(home)

        result = subprocess.run(
            [_BASH, "-c", '. "$HOME/.bashrc"; echo "${CLAUDE_ENSURE_SETTINGS_RENDER_ACTIVE-unset}"'],
            capture_output=True,
            text=True,
            check=False,
            env=_rc_sourcing_env(home),
            timeout=15,
        )

        assert result.stdout == "unset\n", f"stderr={result.stderr!r}"
        assert counter.read_text() == "run\n"

    def test_inherited_sentinel_skips_the_script(self, tmp_path: Path) -> None:
        home = self._written_home(tmp_path, "bash")
        counter = self._install_counting_stub(home)

        result = subprocess.run(
            [_BASH, "-c", '. "$HOME/.bashrc"'],
            capture_output=True,
            text=True,
            check=False,
            env=_rc_sourcing_env(home, CLAUDE_ENSURE_SETTINGS_RENDER_ACTIVE="1"),
            timeout=15,
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert not counter.exists()

    def test_bash_env_naming_the_rc_file_runs_the_script_once(self, tmp_path: Path) -> None:
        """The script is a bash child that sources BASH_ENV before its body, so
        with BASH_ENV naming an rc file that carries the block, only the
        block's own guard stops the re-entry. BASH_ENV names a wrapper that
        sources the rc file and caps the depth at 5, so an unguarded block
        fails the count assertions instead of looping until fork fails."""
        home = self._written_home(tmp_path, "bash")
        stub_run_counter = self._install_counting_stub(home)
        wrapper_entry_counter = home / "wrapper-entries"
        bash_env_wrapper = home / "bash-env-wrapper.sh"
        quoted_entry_counter = shlex.quote(str(wrapper_entry_counter))
        bash_env_wrapper.write_text(
            f"echo entry >> {quoted_entry_counter}\n"
            f'[ "$(wc -l < {quoted_entry_counter})" -gt 5 ] && exit 0\n'
            '. "$HOME/.bashrc"\n'
        )

        result = subprocess.run(
            [_BASH, "-c", ":"],
            capture_output=True,
            text=True,
            check=False,
            env=_rc_sourcing_env(home, BASH_ENV=str(bash_env_wrapper)),
            timeout=30,
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert stub_run_counter.read_text() == "run\n"
        assert wrapper_entry_counter.read_text() == "entry\nentry\n", (
            "one entry for the invoking shell and one for the script's own bash"
        )
