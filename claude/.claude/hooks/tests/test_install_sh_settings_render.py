"""Tests for install.sh's stow + render-settings.sh invocation sequence: pins
CLAUDE_CONFIG_DIR resolved to $HOME/.claude regardless of the invoking shell's
own value, that a dangling-symlink settings.json is safely replaced rather
than written through, and that a render failure aborts install.sh with a
diagnostic after the recovery tooling it must not skip.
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
    CI_INSTALL_STOW_STEP_NAME,
    SCRIPTS_DIR,
    SETTINGS_BASE_JSON,
    assert_cap_engaged,
    build_path_without,
    dangling_settings_symlink_warning,
    require_real_binary,
    scaled_shim_sleep,
    session_start_render_hooks,
    symlink_hooks_lib_chain,
    write_prewarmed_stub,
    write_scaled_timeout_shim,
)

from ._install_sh_blocks import (
    CONTINUITY_HARDENING_START,
    INSTALL_SH,
    RC_HELPERS_START,
    REPO_RELOCATION_MANIFEST_START,
    SKILLS_BLOCKED_EXIT_END,
    STOW_ADOPT_IGNORE_END,
    STOW_ADOPT_IGNORE_START,
    extract_install_sh_block,
    extract_install_sh_span,
    git_init_and_stage_without_commit,
    run_extracted_install_blocks,
    write_stow_packages_stub,
)
from .conftest import TIMEOUT_SHIM_SLEEP_SECONDS

# The old tracked settings file, kept so a link an earlier install made still resolves.
KEPT_SETTINGS_JSON = SETTINGS_BASE_JSON.with_name("settings.json")

_RENDER_START = "# INSTALL_TEST_FIXTURE: render-settings-invoke — start\n"
_RENDER_END = "# INSTALL_TEST_FIXTURE: render-settings-invoke — end"


def _render_block() -> str:
    return extract_install_sh_block(_RENDER_START, _RENDER_END, "render-settings.sh")


_DANGLING_REPLACEMENT_START = "# INSTALL_TEST_FIXTURE: dangling-settings-replacement — start\n"
_DANGLING_REPLACEMENT_END = "# INSTALL_TEST_FIXTURE: dangling-settings-replacement — end"


def _dangling_replacement_block() -> str:
    return extract_install_sh_block(_DANGLING_REPLACEMENT_START, _DANGLING_REPLACEMENT_END, "settings.base.json")


def _make_package(pkg_root: Path, base_content: dict) -> None:
    """install.sh sources hooks/_lib.sh from $REPO_DIR, so the package needs
    the hooks/_lib.sh chain."""
    scripts_dir = pkg_root / "claude" / ".claude" / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "_stow_migration_lib.sh").symlink_to(SCRIPTS_DIR / "_stow_migration_lib.sh")
    (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
    symlink_hooks_lib_chain(pkg_root / "claude" / ".claude" / "hooks")
    write_stow_packages_stub(scripts_dir, ["claude"])
    (pkg_root / "claude" / ".claude" / "settings.base.json").write_text(json.dumps(base_content))

    git_init_and_stage_without_commit(
        pkg_root,
        ["claude/.claude/scripts", "claude/.claude/hooks", "claude/.claude/settings.base.json"],
    )


def _make_render_repo(repo_dir: Path) -> Path:
    """settings.base.json is not here: the render reads it from
    $HOME/.claude, where stow places it (see _make_home)."""
    claude_dir = repo_dir / "claude" / ".claude"
    scripts_dir = claude_dir / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "render-settings.sh").symlink_to(SCRIPTS_DIR / "render-settings.sh")
    (scripts_dir / "relocate-claude-config.sh").write_text("#!/bin/bash\nexit 0\n")
    symlink_hooks_lib_chain(claude_dir / "hooks")
    return repo_dir


def _make_home(home: Path, base_content: dict | None = None) -> Path:
    """An isolated $HOME/.claude, holding settings.base.json as stow would
    link it when base_content is given."""
    (home / ".claude").mkdir(parents=True)
    if base_content is not None:
        (home / ".claude" / "settings.base.json").write_text(json.dumps(base_content))
    return home


def _make_tree_folded_home(home: Path, claude_dir_target: Path) -> Path:
    """A $HOME whose .claude is one relative symlink, the form stow writes when it tree-folds."""
    home.mkdir()
    (home / ".claude").symlink_to(os.path.relpath(claude_dir_target, home))
    return home


def _run_blocks(script_body: str, home: Path, repo_dir: Path, extra_env: dict | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOME": str(home), "REPO_DIR": str(repo_dir)}
    env.pop("CLAUDE_CONFIG_DIR", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", "-c", "set -e\n" + script_body, "run_blocks"],
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=30,
    )


def _run_stow_and_render(pkg_root: Path, home: Path) -> subprocess.CompletedProcess:
    """Runs the real extracted stow-adopt-ignore and render-settings-invoke
    blocks back to back (the stow block, then the render block), against an
    isolated $HOME. A decoy CLAUDE_CONFIG_DIR is set in the subprocess env to
    prove the render invocation pins its own value rather than inheriting
    the shell's."""
    return run_extracted_install_blocks(
        extract_install_sh_block(STOW_ADOPT_IGNORE_START, STOW_ADOPT_IGNORE_END, 'stow -v "${stow_ignore_args[@]}"')
        + _render_block(),
        pkg_root,
        home,
        extra_env={"CLAUDE_CONFIG_DIR": str(home / "decoy-config-dir")},
    )


class TestDanglingSymlinkedSettingsUpgrade:
    @pytest.fixture(autouse=True)
    def _real_stow(self) -> None:
        require_real_binary("stow", CI_INSTALL_STOW_STEP_NAME, absent_on_macos=True)

    def test_dangling_symlink_is_replaced_by_a_fresh_render(
        self, tmp_path: Path
    ) -> None:
        """`$HOME/.claude/settings.json` is a symlink into a
        `claude/.claude/settings.json` path that does not exist. The stow +
        render sequence must leave settings.json as a plain, regenerated file
        matching a fresh render of settings.base.json, and must not write
        anything through the dangling symlink's target."""
        pkg_root = tmp_path / "pkg"
        pkg_root.mkdir()
        base_content = {"otherKey": "base-value"}
        _make_package(pkg_root, base_content)

        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        old_target = pkg_root / "claude" / ".claude" / "settings.json"
        (home / ".claude" / "settings.json").symlink_to(old_target)

        result = _run_stow_and_render(pkg_root, home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rendered = home / ".claude" / "settings.json"
        assert (
            result.stderr.count(dangling_settings_symlink_warning(rendered)) == 1
        ), f"stderr={result.stderr!r}"
        assert rendered.exists() and not rendered.is_symlink(), (
            "settings.json must end up a plain regenerated file, not a "
            f"symlink; stow+render output: {result.stderr!r}"
        )
        assert json.loads(rendered.read_text()) == base_content
        assert not old_target.exists(), (
            "nothing must be written through the stale symlink's original "
            f"target; found content at {old_target}"
        )


class TestTreeFoldedSettingsCopySurvivesStow:
    """The copy is a regular file inside the package stow then stows, so stow
    must neither refuse over it nor replace it."""

    @pytest.fixture(autouse=True)
    def _real_stow(self) -> None:
        require_real_binary("stow", CI_INSTALL_STOW_STEP_NAME, absent_on_macos=True)

    def test_copy_in_a_tree_folded_claude_dir_survives_stow_and_render(self, tmp_path: Path) -> None:
        pkg_root = tmp_path / "pkg"
        pkg_root.mkdir()
        base_content = {"otherKey": "base-value"}
        _make_package(pkg_root, base_content)
        package_dir = pkg_root / "claude" / ".claude"
        home = _make_tree_folded_home(tmp_path / "home", package_dir)
        settings_json = package_dir / "settings.json"

        stowed = run_extracted_install_blocks(
            _dangling_replacement_block()
            + extract_install_sh_block(STOW_ADOPT_IGNORE_START, STOW_ADOPT_IGNORE_END, 'stow -v "${stow_ignore_args[@]}"'),
            pkg_root,
            home,
        )

        # Asserted before the render, which would recreate a missing copy.
        assert stowed.returncode == 0, f"stderr={stowed.stderr!r}"
        assert "was missing and is now a copy of" in stowed.stderr
        assert settings_json.is_file() and not settings_json.is_symlink()
        assert settings_json.read_text() == json.dumps(base_content)

        rendered = run_extracted_install_blocks(_render_block(), pkg_root, home)

        assert rendered.returncode == 0, f"stderr={rendered.stderr!r}"
        assert settings_json.is_file() and not settings_json.is_symlink()
        assert json.loads(settings_json.read_text()) == base_content
        assert (home / ".claude").is_symlink()


class TestDanglingSettingsIsReplacedBeforeAnyLaterCheck:
    """A run that stops on a later check never reaches the render, which
    would otherwise be what replaces a dangling or missing settings.json."""

    def test_dangling_symlink_becomes_a_copy_of_base_and_warns_once(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        base_text = json.dumps({"otherKey": "base-value"})
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text(base_text)
        home = _make_home(tmp_path / "home")
        settings_json = home / ".claude" / "settings.json"
        missing_target = tmp_path / "missing-tracked-settings.json"
        settings_json.symlink_to(missing_target)

        result = _run_blocks(
            _dangling_replacement_block() + "echo continued\n",
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(home / "decoy-config-dir")},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stdout == "continued\n", f"stderr={result.stderr!r}"
        expected_warning = (
            f"[install] warning: {settings_json} was a symlink to a missing file and is now a copy of"
            " settings.base.json, so settings it held (such as enabledPlugins) are not carried over\n"
        )
        assert result.stderr.count(expected_warning) == 1, f"stderr={result.stderr!r}"
        assert not settings_json.is_symlink()
        assert settings_json.read_text() == base_text
        assert not missing_target.exists()
        assert list((home / ".claude").iterdir()) == [settings_json]

    def test_regular_file_is_left_untouched(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text("{}")
        home = _make_home(tmp_path / "home")
        settings_json = home / ".claude" / "settings.json"
        settings_text = json.dumps({"theme": "dark"})
        settings_json.write_text(settings_text)

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert settings_json.read_text() == settings_text
        assert result.stderr == ""

    def test_symlink_to_an_existing_file_is_left_untouched(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text("{}")
        home = _make_home(tmp_path / "home")
        target = tmp_path / "existing-settings.json"
        target_text = json.dumps({"theme": "dark"})
        target.write_text(target_text)
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(target)

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert settings_json.is_symlink()
        assert target.read_text() == target_text
        assert result.stderr == ""

    def test_absent_file_stays_absent(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text("{}")
        home = _make_home(tmp_path / "home")

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert list((home / ".claude").iterdir()) == []
        assert result.stderr == ""

    def test_file_missing_from_a_tree_folded_claude_dir_becomes_a_copy_of_base_and_warns_once(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        package_dir = repo_dir / "claude" / ".claude"
        base_text = json.dumps({"otherKey": "base-value"})
        (package_dir / "settings.base.json").write_text(base_text)
        home = _make_tree_folded_home(tmp_path / "home", package_dir)
        settings_json = home / ".claude" / "settings.json"

        first = _run_blocks(_dangling_replacement_block(), home, repo_dir)
        second = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert first.returncode == 0, f"stderr={first.stderr!r}"
        assert first.stderr == (
            f"[install] warning: {settings_json} was missing and is now a copy of"
            " settings.base.json, so settings it held (such as enabledPlugins) are not carried over\n"
        )
        assert not settings_json.is_symlink()
        assert settings_json.read_text() == base_text
        assert list(package_dir.glob("settings.json*")) == [package_dir / "settings.json"]
        assert second.returncode == 0, f"stderr={second.stderr!r}"
        assert second.stderr == ""

    def test_absent_file_under_a_claude_dir_linked_outside_the_repo_stays_absent(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text("{}")
        other_dir = tmp_path / "dotfiles-claude"
        other_dir.mkdir()
        home = _make_tree_folded_home(tmp_path / "home", other_dir)

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert list(other_dir.iterdir()) == []
        assert result.stderr == ""

    def test_failed_copy_aborts_and_leaves_no_temp_file(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        # No settings.base.json written -- the copy fails.
        home = _make_home(tmp_path / "home")
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(tmp_path / "missing-tracked-settings.json")

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert result.returncode == 1, f"stderr={result.stderr!r}"
        assert f"[install] error: {settings_json} was a symlink to a missing file and could not be written" in result.stderr
        assert "no deny rules or hooks are active" in result.stderr
        assert "is now a copy of" not in result.stderr
        assert list((home / ".claude").iterdir()) == [settings_json]
        assert settings_json.is_symlink()

    @pytest.mark.parametrize(
        "rejected_base",
        [
            pytest.param(
                '<<<<<<< ours\n{"otherKey": "ours"}\n=======\n{"otherKey": "theirs"}\n>>>>>>> theirs\n',
                id="unresolved_conflict",
            ),
            pytest.param("[]", id="array"),
            pytest.param('{"otherKey": "first"}\n{"otherKey": "second"}\n', id="two_concatenated_objects"),
        ],
    )
    def test_base_that_is_not_one_json_object_aborts_and_leaves_the_link(
        self, tmp_path: Path, rejected_base: str
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text(rejected_base)
        home = _make_home(tmp_path / "home")
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(tmp_path / "missing-tracked-settings.json")

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir)

        assert result.returncode == 1, f"stderr={result.stderr!r}"
        assert "no deny rules or hooks are active" in result.stderr
        assert "is now a copy of" not in result.stderr
        assert settings_json.is_symlink()
        assert list((home / ".claude").iterdir()) == [settings_json]

    @pytest.mark.parametrize("jq_exit_status", [None, 126, 127], ids=["absent", "exits_126", "exits_127"])
    def test_jq_that_cannot_run_does_not_stop_the_copy(self, tmp_path: Path, jq_exit_status: int | None) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        base_text = json.dumps({"otherKey": "base-value"})
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text(base_text)
        home = _make_home(tmp_path / "home")
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(tmp_path / "missing-tracked-settings.json")
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        if jq_exit_status is None:
            search_path = build_path_without("jq", bin_dir)
        else:
            write_prewarmed_stub(bin_dir / "jq", f"#!/bin/bash\nexit {jq_exit_status}\n")
            search_path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"

        result = _run_blocks(_dangling_replacement_block(), home, repo_dir, extra_env={"PATH": search_path})

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stderr.count("[install] warning:") == 1, f"stderr={result.stderr!r}"
        assert not settings_json.is_symlink()
        assert settings_json.read_text() == base_text
        assert list((home / ".claude").iterdir()) == [settings_json]

    def test_refused_owner_check_leaves_the_link_and_the_run_continues(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        (repo_dir / "claude" / ".claude" / "settings.base.json").write_text("{}")
        recorded_arguments = tmp_path / "owner-check-arguments"
        write_prewarmed_stub(
            repo_dir / "claude" / ".claude" / "scripts" / "render-settings.sh",
            f"#!/bin/bash\nprintf '%s\\n' \"$@\" > {shlex.quote(str(recorded_arguments))}\nexit 1\n",
        )
        home = _make_home(tmp_path / "home")
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(tmp_path / "missing-tracked-settings.json")

        result = _run_blocks(_dangling_replacement_block() + "echo continued\n", home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert result.stdout == "continued\n", f"stderr={result.stderr!r}"
        assert settings_json.is_symlink()
        assert list((home / ".claude").iterdir()) == [settings_json]
        assert recorded_arguments.read_text().splitlines() == [
            "--check-config-dir-owner",
            str(os.geteuid()),
            str(home / ".claude"),
        ]

    def test_only_the_bash_floor_block_runs_before_the_replacement(self) -> None:
        """A command ahead of the block could end the run with the link still dangling.
        TestBashFloorCheckPlacement pins that the bash floor block is the first one."""
        before_block = INSTALL_SH.read_text().split(_DANGLING_REPLACEMENT_START)[0]
        preceding_blocks, _, after_last_block = before_block.rpartition("— end\n")
        offenders = [line for line in after_last_block.splitlines() if line.strip() and not line.startswith("#")]

        assert preceding_blocks.count("— start\n") == 1
        assert offenders == [], f"commands between the bash floor block and the replacement: {offenders}"


class TestRenderInvokeBlockAbortsOnMissingBase:
    """The render-abort invariant doesn't depend on stow at all -- runs only
    the render-settings-invoke block against a $REPO_DIR with no
    settings.base.json."""

    def test_render_invoke_block_exits_non_zero_when_base_is_missing(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        # No settings.base.json written -- render-settings.sh's own
        # missing-base check fails the render.
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode != 0, (
            "a failed render-settings.sh must abort the extracted "
            f"render-settings-invoke block; got exit 0, stderr={result.stderr!r}"
        )
        assert "settings.base.json not found" in result.stderr, (
            "the abort must come from the render's own diagnostic, not from a "
            f"missing library; stderr={result.stderr!r}"
        )
        assert not (home / ".claude" / "settings.json").exists()

    def test_failure_names_the_step_the_exit_status_and_what_was_skipped(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == 1
        assert "[install] error: render-settings.sh failed (exit 1)" in result.stderr
        assert (
            "stopped before machine-level opt-ins, "
            "marketplace and project-plugin registration, and ~/.local/bin PATH wiring"
        ) in result.stderr
        assert "Fix the error above, then re-run ./install.sh" in result.stderr

    def test_failure_without_a_settings_json_says_no_deny_rules_or_hooks_are_active(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == 1
        assert "no deny rules or hooks are active until the render succeeds" in result.stderr

    def test_failure_over_an_existing_settings_json_does_not_claim_the_floor_is_missing(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text(
            json.dumps({"permissions": {"deny": ["Bash(sudo *)"]}})
        )

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == 1
        assert "no deny rules or hooks are active" not in result.stderr

    @pytest.mark.parametrize("cap_kill_status", [124, 137, 143])
    def test_cap_kill_status_is_reported_as_the_cap_firing_without_pointing_at_an_absent_error(
        self, tmp_path: Path, cap_kill_status: int
    ) -> None:
        """A render killed by the timeout wrapper exits 124, 137, or 143 with
        no output of its own, so install.sh must say what happened and must
        not send the user to an error above that was never printed."""
        repo_dir = _make_render_repo(tmp_path / "repo")
        stub = repo_dir / "claude" / ".claude" / "scripts" / "render-settings.sh"
        stub.unlink()
        stub.write_text(f"#!/bin/bash\nexit {cap_kill_status}\n")
        stub.chmod(0o755)
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == cap_kill_status
        assert f"did not finish within its 5s cap (exit {cap_kill_status})" in result.stderr
        assert "Fix the error above" not in result.stderr
        assert "Re-run ./install.sh" in result.stderr

    def test_hung_render_is_killed_by_the_cap_and_aborts_with_the_cap_kill_status(
        self, tmp_path: Path
    ) -> None:
        """A stub that exits with a cap-kill status passes with or without the
        timeout wrapper. A stub that outlasts the scaled cap passes only when
        the block runs the render under `timeout`."""
        repo_dir = _make_render_repo(tmp_path / "repo")
        stub = repo_dir / "claude" / ".claude" / "scripts" / "render-settings.sh"
        stub.unlink()
        stub.write_text(f"#!/bin/bash\nsleep {scaled_shim_sleep(TIMEOUT_SHIM_SLEEP_SECONDS)}\n")
        stub.chmod(0o755)
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        if not write_scaled_timeout_shim(bin_dir):
            pytest.skip("neither timeout(1) nor gtimeout(1) available")

        with assert_cap_engaged(bin_dir, production_cap=5):
            result = _run_blocks(
                _render_block(),
                home,
                repo_dir,
                extra_env={"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"},
            )

        assert result.returncode == 124
        assert "did not finish within its 5s cap (exit 124)" in result.stderr

    @pytest.mark.parametrize("cap_kill_status", [124, 137, 143])
    def test_cap_kill_without_a_settings_json_says_no_deny_rules_or_hooks_are_active(
        self, tmp_path: Path, cap_kill_status: int
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        stub = repo_dir / "claude" / ".claude" / "scripts" / "render-settings.sh"
        stub.unlink()
        stub.write_text(f"#!/bin/bash\nexit {cap_kill_status}\n")
        stub.chmod(0o755)
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == cap_kill_status
        assert "no deny rules or hooks are active until the render succeeds" in result.stderr

    def test_success_prints_the_rendered_path(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert f"[install] rendered {home}/.claude/settings.json" in result.stdout
        assert "warning" not in result.stderr

    def test_diverged_config_dir_holding_a_base_file_warns_that_only_the_default_profile_was_rendered(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        other_profile = tmp_path / "other-profile"
        other_profile.mkdir()
        (other_profile / "settings.base.json").write_text("{}")

        result = _run_blocks(
            _render_block(),
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(other_profile)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert (home / ".claude" / "settings.json").exists()
        assert not (other_profile / "settings.json").exists()
        assert f"CLAUDE_CONFIG_DIR={other_profile} ~/.claude/scripts/render-settings.sh" in result.stderr

    def test_diverged_config_dir_warning_quotes_a_profile_path_with_a_space(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        other_profile = tmp_path / "other profile"
        other_profile.mkdir()
        (other_profile / "settings.base.json").write_text("{}")

        result = _run_blocks(
            _render_block(),
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(other_profile)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        suggested_command = result.stderr.rsplit("run: ", 1)[1]
        assert shlex.split(suggested_command) == [
            f"CLAUDE_CONFIG_DIR={other_profile}",
            "~/.claude/scripts/render-settings.sh",
        ]

    def test_diverged_config_dir_holding_a_rendered_settings_json_warns_it_gets_no_new_rules(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        other_profile = tmp_path / "other-profile"
        other_profile.mkdir()
        (other_profile / "settings.base.json").write_text("{}")
        (other_profile / "settings.json").write_text(
            json.dumps({"permissions": {"deny": ["Bash(sentinel-denied-command)"]}})
        )

        result = _run_blocks(
            _render_block(),
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(other_profile)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "that profile gets no new permissions.deny or hooks until" in result.stderr
        assert "or hooks at all" not in result.stderr

    @pytest.mark.parametrize("settings_json_state", ["missing", "dangling_symlink", "directory"])
    def test_diverged_config_dir_without_a_regular_settings_json_file_warns_it_has_no_rules_at_all(
        self, tmp_path: Path, settings_json_state: str
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        other_profile = tmp_path / "other-profile"
        other_profile.mkdir()
        (other_profile / "settings.base.json").write_text("{}")
        if settings_json_state == "dangling_symlink":
            (other_profile / "settings.json").symlink_to(tmp_path / "no-such-target.json")
        elif settings_json_state == "directory":
            (other_profile / "settings.json").mkdir()

        result = _run_blocks(
            _render_block(),
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(other_profile)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "that profile gets no permissions.deny or hooks at all until" in result.stderr
        assert "no new permissions.deny" not in result.stderr

    def test_diverged_config_dir_without_a_base_file_does_not_warn(self, tmp_path: Path) -> None:
        """The suggested render command would fail for a profile that holds no
        settings.base.json, and ensure-settings-render.sh stays silent for
        the same profile."""
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        other_profile = tmp_path / "other-profile"
        other_profile.mkdir()

        result = _run_blocks(
            _render_block(),
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(other_profile)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "warning" not in result.stderr

    def test_config_dir_spelling_the_default_profile_differently_does_not_warn(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        (tmp_path / "alias-of-default").symlink_to(home / ".claude")

        result = _run_blocks(
            _render_block(),
            home,
            repo_dir,
            extra_env={"CLAUDE_CONFIG_DIR": str(tmp_path / "alias-of-default")},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "warning" not in result.stderr


class TestRecoveryToolingPrecedesRenderAbort:
    """The relocation manifest and wrapper are the tooling a broken install
    needs, so a render abort must not skip them."""

    def test_manifest_and_relocate_wrapper_exist_after_a_render_abort(self, tmp_path: Path) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".local" / "bin").mkdir(parents=True)

        result = _run_blocks(extract_install_sh_span(REPO_RELOCATION_MANIFEST_START, _RENDER_END), home, repo_dir)

        assert result.returncode != 0, "the render step must still abort"
        assert (home / ".claude-config-source").read_text().strip() == str(repo_dir)
        assert os.access(home / ".local" / "bin" / "relocate-claude-config", os.X_OK)


class TestRelocateWrapperCopyFailureDoesNotBlockTheRender:
    """The wrapper is recovery tooling, not the security floor: a failed copy
    warns, and the render that delivers permissions.deny still runs."""

    def test_uncreatable_wrapper_destination_warns_and_the_render_still_runs(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        # No $HOME/.local/bin, so `install` cannot create the destination.
        assert not (home / ".local").exists()

        result = _run_blocks(extract_install_sh_span(REPO_RELOCATION_MANIFEST_START, _RENDER_END), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "warning: could not install relocate-claude-config" in result.stderr
        assert json.loads((home / ".claude" / "settings.json").read_text()) == {"otherKey": "base-value"}


class TestRelocationManifestWriteFailureDoesNotBlockTheRender:
    """The manifest is recovery tooling like the wrapper: a failed write warns,
    and the render that delivers permissions.deny still runs."""

    def test_unwritable_manifest_path_warns_and_the_render_still_runs(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        (home / ".local" / "bin").mkdir(parents=True)
        # A directory at the manifest path fails the write even when the suite runs as root.
        (home / ".claude-config-source").mkdir()

        result = _run_blocks(extract_install_sh_span(REPO_RELOCATION_MANIFEST_START, _RENDER_END), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "warning: could not write" in result.stderr
        assert json.loads((home / ".claude" / "settings.json").read_text()) == {"otherKey": "base-value"}
        assert os.access(home / ".local" / "bin" / "relocate-claude-config", os.X_OK)


_UPGRADE_BASE = {"otherKey": "base-value", "hooks": session_start_render_hooks()}
_UPGRADE_PRIOR = {
    "theme": "dark",
    "enabledPlugins": {"example-plugin@claude-config": True},
    "env": {"DISABLE_TELEMETRY": "1", "HAND_SET_NAME": "kept"},
}


def _make_upgrade_package(pkg_root: Path, base_content: dict, kept_text: str) -> Path:
    """A checkout that tracks both settings files. Returns its package directory."""
    pkg_root.mkdir()
    _make_package(pkg_root, base_content)
    package_dir = pkg_root / "claude" / ".claude"
    (package_dir / "settings.json").write_text(kept_text)
    git_init_and_stage_without_commit(pkg_root, ["claude/.claude/settings.json"])
    return package_dir


class TestUpgradeOverTheKeptSettingsFile:
    """The first install after the split, on a machine whose settings.json is the old link."""

    @pytest.fixture(autouse=True)
    def _real_stow(self) -> None:
        require_real_binary("stow", CI_INSTALL_STOW_STEP_NAME, absent_on_macos=True)

    def test_keeps_the_users_values_and_leaves_the_kept_file_alone(self, tmp_path: Path) -> None:
        pkg_root = tmp_path / "pkg"
        kept_text = json.dumps(_UPGRADE_PRIOR)
        package_dir = _make_upgrade_package(pkg_root, _UPGRADE_BASE, kept_text)
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(package_dir / "settings.json")

        first = _run_stow_and_render(pkg_root, home)

        assert first.returncode == 0, f"stderr={first.stderr!r}"
        assert settings_json.is_file() and not settings_json.is_symlink()
        assert json.loads(settings_json.read_text()) == {**_UPGRADE_BASE, **_UPGRADE_PRIOR}
        assert "dropped" not in first.stderr
        overlay = home / ".claude" / "settings.overlay.json"
        assert json.loads(overlay.read_text()) == {"env": {"DISABLE_TELEMETRY": "1"}}
        assert (package_dir / "settings.json").read_text() == kept_text

        second = _run_stow_and_render(pkg_root, home)

        assert second.returncode == 0, f"stderr={second.stderr!r}"
        assert settings_json.is_file() and not settings_json.is_symlink()
        assert (package_dir / "settings.json").read_text() == kept_text

    def test_a_tree_folded_claude_dir_renders_the_package_file_in_place(self, tmp_path: Path) -> None:
        pkg_root = tmp_path / "pkg"
        package_dir = _make_upgrade_package(pkg_root, _UPGRADE_BASE, json.dumps(_UPGRADE_PRIOR))
        home = _make_tree_folded_home(tmp_path / "home", package_dir)

        first = _run_stow_and_render(pkg_root, home)
        second = _run_stow_and_render(pkg_root, home)

        assert first.returncode == 0, f"stderr={first.stderr!r}"
        assert second.returncode == 0, f"stderr={second.stderr!r}"
        assert (home / ".claude").is_symlink()
        assert json.loads((package_dir / "settings.json").read_text()) == {**_UPGRADE_BASE, **_UPGRADE_PRIOR}
        assert json.loads((package_dir / "settings.overlay.json").read_text()) == {"env": {"DISABLE_TELEMETRY": "1"}}

    def test_the_repositorys_own_kept_file_seeds_no_overlay(self, tmp_path: Path) -> None:
        pkg_root = tmp_path / "pkg"
        base = json.loads(SETTINGS_BASE_JSON.read_text())
        package_dir = _make_upgrade_package(pkg_root, base, KEPT_SETTINGS_JSON.read_text())
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(package_dir / "settings.json")

        first = _run_stow_and_render(pkg_root, home)
        second = _run_stow_and_render(pkg_root, home)

        assert first.returncode == 0, f"stderr={first.stderr!r}"
        assert second.returncode == 0, f"stderr={second.stderr!r}"
        assert not (home / ".claude" / "settings.overlay.json").exists()
        assert settings_json.is_file() and not settings_json.is_symlink()
        rendered = json.loads(settings_json.read_text())
        assert rendered["hooks"] == base["hooks"]
        assert rendered["permissions"]["deny"] == base["permissions"]["deny"]


class TestFirstRenderFromADanglingSymlinkedSettingsJson:
    """A dangling-symlink settings.json has no content to carry forward, so
    the first render is exactly base. This pins that outcome as a decision
    rather than an accident (see
    docs/design-decisions/settings-base-ships-no-session-ui-keys.md)."""

    def test_dangling_symlink_renders_exactly_the_real_base_with_nothing_dropped(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home")
        shutil.copy(SETTINGS_BASE_JSON, home / ".claude" / "settings.base.json")
        # The symlink targets a tracked-file path that does not exist.
        settings_json = home / ".claude" / "settings.json"
        settings_json.symlink_to(repo_dir / "claude" / ".claude" / "settings.json")

        result = _run_blocks(_render_block(), home, repo_dir)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "dropped" not in result.stderr
        assert result.stderr.count(dangling_settings_symlink_warning(settings_json)) == 1
        rendered = json.loads(settings_json.read_text())
        real_base = json.loads(SETTINGS_BASE_JSON.read_text())
        assert rendered == real_base

    def test_value_chosen_after_the_first_render_persists_across_later_renders(
        self, tmp_path: Path
    ) -> None:
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home")
        shutil.copy(SETTINGS_BASE_JSON, home / ".claude" / "settings.base.json")
        first = _run_blocks(_render_block(), home, repo_dir)
        assert first.returncode == 0, f"stderr={first.stderr!r}"
        rendered_path = home / ".claude" / "settings.json"
        rendered = json.loads(rendered_path.read_text())
        rendered["model"] = "opus"
        rendered_path.write_text(json.dumps(rendered))

        second = _run_blocks(_render_block(), home, repo_dir)

        assert second.returncode == 0, f"stderr={second.stderr!r}"
        assert json.loads(rendered_path.read_text())["model"] == "opus"


class TestAbortsOnRenderFailure:
    def test_continuity_hardening_runs_even_when_render_fails(self, tmp_path: Path) -> None:
        """Pins install.sh's ordering: continuity-hardening (chmod 700
        ~/.claude, chmod 600 ~/.claude.json) sits ahead of the render step so
        it always runs, even when a subsequent render failure aborts the
        rest of the script."""
        repo_dir = _make_render_repo(tmp_path / "repo")
        # No settings.base.json written -- render-settings.sh's own
        # missing-base check fails the render, after hardening has run.
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        claude_json = home / ".claude.json"
        claude_json.write_text("{}")
        claude_json.chmod(0o664)

        result = _run_blocks(extract_install_sh_span(CONTINUITY_HARDENING_START, _RENDER_END), home, repo_dir)

        assert result.returncode != 0, "the render step must still abort"
        assert "settings.base.json not found" in result.stderr
        assert oct((home / ".claude").stat().st_mode)[-3:] == "700"
        assert oct(claude_json.stat().st_mode)[-3:] == "600"


class TestUnstowedClaudeSkillsExitFollowsTheRender:
    def test_dangling_settings_symlink_is_rendered_before_the_claude_skills_exit(
        self, tmp_path: Path
    ) -> None:
        """The render needs only the claude package, so it runs before install.sh
        exits non-zero for an unstowed claude-skills."""
        repo_dir = _make_render_repo(tmp_path / "repo")
        home = _make_home(tmp_path / "home", {"otherKey": "base-value"})
        settings_path = home / ".claude" / "settings.json"
        settings_path.symlink_to(tmp_path / "missing-tracked-settings.json")

        result = _run_blocks(
            extract_install_sh_span(STOW_ADOPT_IGNORE_END, SKILLS_BLOCKED_EXIT_END),
            home,
            repo_dir,
            extra_env={"skills_migration_blocks_adopt": "1"},
        )

        assert result.returncode != 0, f"stderr={result.stderr!r}"
        assert "claude-skills was not stowed" in result.stderr
        assert settings_path.is_file() and not settings_path.is_symlink()
        assert json.loads(settings_path.read_text()) == {"otherKey": "base-value"}


class TestRcInvocationPrecedesRenderCall:
    """A failed first render must still leave the repairing rc block installed,
    so the rc-invocation function runs before render-settings-invoke. The
    relevant INSTALL_TEST_FIXTURE markers wrap only the function
    *definitions*; the span test below runs them in file order, including the
    bare call site between them."""

    def test_rc_block_is_installed_even_when_the_render_fails(self, tmp_path: Path) -> None:
        """Runs the real rc-block-helpers, settings-render-rc, and
        render-settings-invoke blocks concatenated in their original file
        order -- including the bare ensure_settings_render call site between
        them -- against a base file that forces the render to fail. The rc
        block must still be installed despite the subsequent abort: a fresh
        install whose first render fails must not also lose its own repair
        mechanism."""
        home = tmp_path / "home"
        home.mkdir()
        # No settings.base.json -- render-settings.sh's own missing-base
        # check fails the render.
        repo_dir = _make_render_repo(tmp_path / "repo")

        result = _run_blocks(extract_install_sh_span(RC_HELPERS_START, _RENDER_END), home, repo_dir)

        assert result.returncode != 0, "the render step must still abort"
        assert "settings.base.json not found" in result.stderr
        bashrc = (home / ".bashrc").read_text()
        assert "ensure-settings-render.sh" in bashrc, (
            f"the rc block must be installed despite the render failure; stderr={result.stderr!r}"
        )
        assert not (home / ".claude" / "settings.json").exists()
