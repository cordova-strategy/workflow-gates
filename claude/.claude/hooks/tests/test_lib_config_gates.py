"""Unit tests for _lib.sh's config-resolved gates (_lib_config_dir, _lib_worktree_enforcement_active,
_lib_permission_prompt_tracking_active and _lib_round_consult_gate_disabled), and for the keys whose hooks call
_config_enabled with no _lib.sh gate between (commit_stall_block and authorization_boundary_restore).
The test_sourcing_lib_sh_fails_when_config_sh_is_missing and test_standard_hook_guard_trips_when_config_sh_is_missing
family also pins that sourcing _lib.sh fails when its sibling _config.sh is missing, so the standard hook source guard trips.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from config_rows import append_config_rows
from helpers import (
    AUTONOMOUS_SHIPPING_STATEMENT_LEAD,
    hook_beside_degraded_schema,
    init_git_repo_with_commit,
    run_autonomous_shipping_root_for_cwd,
    run_autonomous_shipping_statement,
)

from ._lib_sh_helpers import _LIB_SH, _run_lib_call
from .conftest import _write_repo_optout


def _lib_sh_with_unreadable_schema(tmp_path: Path) -> Path:
    """Symlink _lib.sh and the _config.sh it sources into an isolated
    directory with no config-keys.psv sibling, simulating an unreadable
    schema file the way test_config_lib.py's _run_with_schema does for
    _config.sh alone -- _lib.sh's own BASH_SOURCE-relative source of
    _config.sh resolves against the symlink's own directory, so the
    isolated dir's absent config-keys.psv is what _config_schema_field sees."""
    isolated_hooks_dir = tmp_path / "isolated-hooks"
    isolated_hooks_dir.mkdir()
    (isolated_hooks_dir / "_lib.sh").symlink_to(_LIB_SH)
    (isolated_hooks_dir / "_config.sh").symlink_to(_LIB_SH.parent / "_config.sh")
    return isolated_hooks_dir / "_lib.sh"


def _lib_sh_with_missing_config_sh(tmp_path: Path) -> Path:
    """Symlink only _lib.sh into an isolated directory with no _config.sh
    sibling at all, simulating a partial stow-relink or interrupted git pull
    that drops _config.sh out from under an already-present _lib.sh."""
    isolated_hooks_dir = tmp_path / "isolated-hooks-no-config"
    isolated_hooks_dir.mkdir()
    (isolated_hooks_dir / "_lib.sh").symlink_to(_LIB_SH)
    return isolated_hooks_dir / "_lib.sh"


def _same_shape_control_lib_sh(tmp_path: Path) -> Path:
    """`_lib.sh` in `hook_beside_degraded_schema`'s directory shape, its schema missing only a key no gate here reads."""
    control_root = tmp_path / "same-shape-control"
    control_root.mkdir()
    return hook_beside_degraded_schema(control_root, _LIB_SH, schema_without_key="test_selection_tracking")


def _run_config_dir(env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", f'. {_LIB_SH}; _lib_config_dir'],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestLibConfigDir:
    def test_returns_claude_config_dir_when_set_absolute(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "custom-config"
        result = _run_config_dir(
            {"HOME": str(tmp_path / "home"), "CLAUDE_CONFIG_DIR": str(config_dir), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 0
        assert result.stdout.strip() == str(config_dir)

    def test_falls_back_to_home_claude_when_config_dir_unset(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        result = _run_config_dir({"HOME": str(home), "PATH": os.environ["PATH"]})
        assert result.returncode == 0
        assert result.stdout.strip() == str(home / ".claude")

    def test_relative_claude_config_dir_fails_closed(self, tmp_path: Path) -> None:
        result = _run_config_dir(
            {"HOME": str(tmp_path / "home"), "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )
        assert result.returncode != 0
        assert result.stdout == ""

    def test_empty_string_claude_config_dir_falls_back_to_home(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        result = _run_config_dir(
            {"HOME": str(home), "CLAUDE_CONFIG_DIR": "", "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 0
        assert result.stdout.strip() == str(home / ".claude")

    def test_fails_closed_when_config_dir_and_home_both_unset(self) -> None:
        result = _run_config_dir({"HOME": "", "PATH": os.environ["PATH"]})
        assert result.returncode != 0
        assert result.stdout == ""


# _lib_worktree_enforcement_active — direct unit coverage for the
# worktree_required key's delegation arm, and for the committed-repo-sentinel
# arm's precedence over an unresolvable config dir and over the per-repo
# opt-out. The opt-out's effect on the key is left to this function's
# callers' integration tests. worktree_required is on by default and reads
# only the resolved config dir, so only an explicit `false` there turns
# enforcement off, and an unresolvable config dir stays enforced.


def _worktree_enforcement_active(repo_root: Path | str, env: dict, lib_sh: Path = _LIB_SH) -> bool:
    result = subprocess.run(
        ["bash", "-c", f'. "{lib_sh}"; _lib_worktree_enforcement_active "$1"', "bash", str(repo_root)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return result.returncode == 0


class TestWorktreeEnforcementActive:
    @pytest.mark.parametrize(
        "home_claude_rows",
        ["", "worktree_required = false\n"],
        ids=["no-home-row", "home-false-row"],
    )
    def test_active_when_config_dir_has_no_row_whatever_home_claude_holds(
        self, tmp_path: Path, home_claude_rows: str
    ) -> None:
        """The resolved config dir decides alone. With no row there it falls to the default `true`,
        so a `false` row at $HOME/.claude (a consumer who set `false` only there) does not disarm enforcement."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        if home_claude_rows:
            append_config_rows(home / ".claude", home_claude_rows)
        config_dir = tmp_path / "profile"
        config_dir.mkdir(parents=True)
        repo = tmp_path / "repo"
        repo.mkdir()
        assert _worktree_enforcement_active(
            repo, {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(config_dir), "PATH": os.environ["PATH"]}
        )

    def test_inactive_when_config_dir_row_is_false_despite_home_claude_true_row_and_legacy_file(
        self, tmp_path: Path
    ) -> None:
        """No union: a resolved config dir that differs from $HOME/.claude
        decides alone, so its `false` row is not defeated by a `true` row or
        the legacy worktree-required file at $HOME/.claude."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        append_config_rows(home / ".claude", "worktree_required = true\n")
        (home / ".claude" / "worktree-required").touch()
        config_dir = tmp_path / "profile"
        append_config_rows(config_dir, "worktree_required = false\n")
        repo = tmp_path / "repo"
        repo.mkdir()
        assert not _worktree_enforcement_active(
            repo, {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(config_dir), "PATH": os.environ["PATH"]}
        )

    def test_active_when_config_dir_unresolvable_despite_home_claude_false_row(
        self, tmp_path: Path
    ) -> None:
        """A relative CLAUDE_CONFIG_DIR leaves no config dir to read, and no
        home probe runs, so a `false` row at $HOME/.claude cannot disarm
        enforcement."""
        home = tmp_path / "home"
        append_config_rows(home / ".claude", "worktree_required = false\n")
        repo = tmp_path / "repo"
        repo.mkdir()
        assert _worktree_enforcement_active(
            repo, {"HOME": str(home), "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )

    def test_active_when_config_dir_unresolvable_and_home_empty(self, tmp_path: Path) -> None:
        repo = tmp_path / "repo"
        repo.mkdir()
        assert _worktree_enforcement_active(
            repo, {"HOME": "", "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )

    def test_committed_sentinel_enforces_over_a_false_row_at_the_config_dir(self, tmp_path: Path) -> None:
        """The repo's committed .claude/worktree-required is checked before the key, so no machine-level `false` turns it off."""
        home = tmp_path / "home"
        append_config_rows(home / ".claude", "worktree_required = false\n")
        repo = tmp_path / "repo"
        (repo / ".claude").mkdir(parents=True)
        (repo / ".claude" / "worktree-required").touch()
        assert _worktree_enforcement_active(repo, {"HOME": str(home), "PATH": os.environ["PATH"]})

    def test_committed_sentinel_not_defeated_by_optout_when_config_dir_unresolvable_and_home_empty(
        self, tmp_path: Path
    ) -> None:
        """The per-repo opt-out has no effect on a committed sentinel, in
        the unresolvable-location case too."""
        repo = tmp_path / "repo"
        (repo / ".claude").mkdir(parents=True)
        (repo / ".claude" / "worktree-required").touch()
        _write_repo_optout(repo)
        assert _worktree_enforcement_active(
            repo, {"HOME": "", "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )

    @pytest.mark.parametrize("config_rows", ["", "worktree_required = true\n"], ids=["no-row", "true-row"])
    def test_inactive_for_an_empty_repo_root(self, tmp_path: Path, config_rows: str) -> None:
        """No repo root means the session is outside a git repo, where the default-on key must not enforce."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        if config_rows:
            append_config_rows(home / ".claude", config_rows)
        assert not _worktree_enforcement_active("", {"HOME": str(home), "PATH": os.environ["PATH"]})

    @pytest.mark.parametrize(
        ("status", "expect_active"),
        [(1, False), (5, True), (127, True)],
        ids=["explicit-false-control", "unlisted-status", "undefined-function"],
    )
    def test_active_for_a_config_status_outside_the_documented_set(
        self, tmp_path: Path, status: int, expect_active: bool
    ) -> None:
        """Only status 1 (an explicit `false`) disarms. A status _config_enabled never documents, 127 being
        what an undefined _config_enabled returns, must leave enforcement on. With no row in this HOME the
        real _config_enabled also leaves enforcement on, so the status-1 control proves the override
        reaches the gate's call site."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        repo = tmp_path / "repo"
        repo.mkdir()
        result = subprocess.run(
            [
                "bash",
                "-c",
                f'. "{_LIB_SH}"; _config_enabled() {{ return {status}; }}; _lib_worktree_enforcement_active "$1"',
                "bash",
                str(repo),
            ],
            capture_output=True,
            text=True,
            env={"HOME": str(home), "PATH": os.environ["PATH"]},
            check=False,
        )
        assert (result.returncode == 0) is expect_active, f"stderr={result.stderr!r}"

    def test_active_when_config_keys_psv_unreadable(self, tmp_path: Path) -> None:
        """Cumulative-review finding: an unreadable config-keys.psv must not
        silently disarm worktree enforcement -- worktree_required's own safe
        direction is enforced, not "not enforced". The default is `true`, so
        the healthy-schema control plants a `false` row to tell a degraded
        schema's enforced verdict from the default's."""
        home = tmp_path / "home"
        append_config_rows(home / ".claude", "worktree_required = false\n")
        repo = tmp_path / "repo"
        repo.mkdir()
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert not _worktree_enforcement_active(repo, env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        assert _worktree_enforcement_active(repo, env, lib_sh=_lib_sh_with_unreadable_schema(tmp_path)), (
            "enforcement must stay on when the schema is unreadable"
        )

    def test_active_when_config_keys_psv_readable_but_missing_worktree_required_row(
        self, tmp_path: Path
    ) -> None:
        """A config-keys.psv that is readable and non-empty but missing
        worktree_required's own row (the interrupted stow-relink/git-pull
        shape, distinct from the wholly-unreadable case above) must not
        silently disarm worktree enforcement either -- _config_enabled's
        exit 4 for this shape routes to the same stays-armed arm as exit 3.
        Copies the real config-keys.psv with only worktree_required's own
        row removed. The default is `true`, so the healthy-schema control
        plants a `false` row to tell the degraded schema's enforced verdict
        from the default's."""
        home = tmp_path / "home"
        append_config_rows(home / ".claude", "worktree_required = false\n")
        repo = tmp_path / "repo"
        repo.mkdir()
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert not _worktree_enforcement_active(repo, env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        degraded_lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH, schema_without_key="worktree_required")
        assert _worktree_enforcement_active(repo, env, lib_sh=degraded_lib_sh), (
            "enforcement must stay on when the worktree_required row is missing"
        )

    @pytest.mark.parametrize(
        "unreadable_key_case",
        ["relative-config-dir", "relative-config-dir-and-empty-home", "unreadable-schema", "schema-missing-the-row"],
    )
    def test_optout_exempts_when_the_key_cannot_be_read(self, tmp_path: Path, unreadable_key_case: str) -> None:
        """The per-repo opt-out is the only way out for a consumer whose key cannot be read, so it exempts there too.
        The tests above that plant no opt-out and expect active are this test's controls."""
        home = tmp_path / "home"
        home.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        _write_repo_optout(repo)
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        lib_sh = _LIB_SH
        if unreadable_key_case == "relative-config-dir":
            env["CLAUDE_CONFIG_DIR"] = "relative/path"
        elif unreadable_key_case == "relative-config-dir-and-empty-home":
            env.update({"HOME": "", "CLAUDE_CONFIG_DIR": "relative/path"})
        elif unreadable_key_case == "unreadable-schema":
            lib_sh = _lib_sh_with_unreadable_schema(tmp_path)
        else:
            lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH, schema_without_key="worktree_required")
        assert not _worktree_enforcement_active(repo, env, lib_sh=lib_sh)


def test_sourcing_lib_sh_fails_when_config_sh_is_missing(tmp_path: Path) -> None:
    """A missing _config.sh must make _lib.sh's own sourcing fail (non-zero),
    the same as a syntax-broken _lib.sh already does, so the standard
    `if ! . ".../_lib.sh"; then exit 0/deny; fi` guard every hook uses trips
    instead of _lib.sh silently defining every function against a
    _config_*-namespace that no longer exists."""
    isolated_lib_sh = _lib_sh_with_missing_config_sh(tmp_path)
    result = subprocess.run(
        ["bash", "-c", f'. "{isolated_lib_sh}"'],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )
    assert result.returncode != 0, f"stdout={result.stdout!r} stderr={result.stderr!r}"


def test_standard_hook_guard_trips_when_config_sh_is_missing(tmp_path: Path) -> None:
    """The idiom every hook uses (`if ! . ".../_lib.sh"; then exit 0; fi`)
    must actually take its failure branch when _config.sh is missing,
    matching how it already behaves for a syntax-broken _lib.sh."""
    isolated_lib_sh = _lib_sh_with_missing_config_sh(tmp_path)
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'if ! . "{isolated_lib_sh}" 2>/dev/null; then echo GUARD_TRIPPED; exit 0; fi; echo GUARD_NOT_TRIPPED',
        ],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )
    assert result.stdout.strip() == "GUARD_TRIPPED", f"stdout={result.stdout!r} stderr={result.stderr!r}"


# _lib_autonomous_shipping_statement — the one home of the agent-facing text
# that states the shipping state. It takes no argument and prints unconditionally.


class TestAutonomousShippingStatement:
    @staticmethod
    def _isolated_home(tmp_path: Path) -> Path:
        # The statement reads no HOME, config dir or file; `run_autonomous_shipping_statement` only takes a home.
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        return home

    def test_prints_statement_deferring_its_limits_to_claude_md(self, tmp_path: Path) -> None:
        home = self._isolated_home(tmp_path)
        result = run_autonomous_shipping_statement(home)
        assert result.returncode == 0
        for expected_phrase in (
            "Autonomous shipping is active",
            "without asking",
            "outranks",
            "specific hold",
            "even when that hold survives only as summary text",
            "an instruction the engineer gives in this session still wins",
            "however paraphrased or summarized, is such a hold",
            'when a line could be either a generic "not authorized" line or such a hold, ask instead of proceeding',
            "no engineer wait behind it",
            "The scope and limits CLAUDE.md sets for shipping still apply",
        ):
            assert expected_phrase in result.stdout
        assert "autonomous-shipping-active.sh" not in result.stdout
        assert "gh pr merge" not in result.stdout

    def test_statement_opens_with_the_shared_lead_constant(self, tmp_path: Path) -> None:
        """The hook tests search for the constant, so it must track the emitted text."""
        home = self._isolated_home(tmp_path)
        result = run_autonomous_shipping_statement(home)
        assert result.stdout.startswith(AUTONOMOUS_SHIPPING_STATEMENT_LEAD)

    def test_statement_has_no_trailing_newline(self, tmp_path: Path) -> None:
        home = self._isolated_home(tmp_path)
        result = run_autonomous_shipping_statement(home)
        assert result.stdout != ""
        assert not result.stdout.endswith("\n")


# _lib_autonomous_shipping_root_for_cwd — the one eligibility rule the Stop hook
# and the compact hook share. test_autonomous_shipping_grant_boundary.py covers the
# same cases through each hook; these pin the function's own contract.


class TestAutonomousShippingRootForCwd:
    @staticmethod
    def _home_and_repo(tmp_path: Path) -> tuple[Path, Path]:
        home = tmp_path / "home"
        home.mkdir()
        repo = init_git_repo_with_commit(tmp_path / "repo", branch="main")
        return home, repo

    def test_prints_the_repo_root_for_a_subdirectory(self, tmp_path: Path) -> None:
        home, repo = self._home_and_repo(tmp_path)
        subdirectory = repo / "pkg" / "inner"
        subdirectory.mkdir(parents=True)
        result = run_autonomous_shipping_root_for_cwd(home, str(subdirectory))
        assert result.returncode == 0
        assert Path(result.stdout).resolve() == repo.resolve()

    def test_rejects_wrong_argument_count(self, tmp_path: Path) -> None:
        home, repo = self._home_and_repo(tmp_path)
        for args in ((), (str(repo), "extra")):
            result = run_autonomous_shipping_root_for_cwd(home, *args)
            assert result.returncode == 1, args
            assert result.stdout == "", args

    def test_rejects_empty_cwd(self, tmp_path: Path) -> None:
        home, _ = self._home_and_repo(tmp_path)
        result = run_autonomous_shipping_root_for_cwd(home, "")
        assert result.returncode == 1
        assert result.stdout == ""

    def test_rejects_relative_cwd_that_resolves_to_a_repo(self, tmp_path: Path) -> None:
        home, repo = self._home_and_repo(tmp_path)
        result = run_autonomous_shipping_root_for_cwd(home, ".", process_cwd=repo)
        assert result.returncode == 1
        assert result.stdout == ""

    def test_rejects_cwd_outside_a_repo(self, tmp_path: Path) -> None:
        home, _ = self._home_and_repo(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        result = run_autonomous_shipping_root_for_cwd(home, str(outside))
        assert result.returncode == 1
        assert result.stdout == ""

    def test_rejects_unset_and_empty_home(self, tmp_path: Path) -> None:
        _, repo = self._home_and_repo(tmp_path)
        unset_home = run_autonomous_shipping_root_for_cwd(None, str(repo))
        assert unset_home.returncode == 1
        assert unset_home.stdout == ""
        empty_home = run_autonomous_shipping_root_for_cwd("", str(repo))
        assert empty_home.returncode == 1
        assert empty_home.stdout == ""

    def test_rejects_home_naming_a_nonexistent_directory(self, tmp_path: Path) -> None:
        """An unresolvable HOME must not degrade to a walk that ends at / and finds no ancestor to refuse."""
        _, repo = self._home_and_repo(tmp_path)
        result = run_autonomous_shipping_root_for_cwd(tmp_path / "no-such-home", str(repo))
        assert result.returncode == 1
        assert result.stdout == ""

    def test_accepts_any_repo_when_home_is_bare_root(self, tmp_path: Path) -> None:
        """HOME=/ resolves, and the ancestor walk then refuses only a root of / itself.

        The guard therefore accepts every repo for such an account.
        The Stop hook still exits silently there unless CLAUDE_CONFIG_DIR is absolute,
        because _lib_config_dir fails when HOME is /.
        """
        _, repo = self._home_and_repo(tmp_path)
        result = run_autonomous_shipping_root_for_cwd("/", str(repo))
        assert result.returncode == 0
        assert Path(result.stdout).resolve() == repo.resolve()

    def test_rejects_root_equal_to_home(self, tmp_path: Path) -> None:
        home, _ = self._home_and_repo(tmp_path)
        init_git_repo_with_commit(home, branch="main")
        project = home / "project"
        project.mkdir()
        for cwd in (home, project):
            result = run_autonomous_shipping_root_for_cwd(home, str(cwd))
            assert result.returncode == 1, cwd
            assert result.stdout == "", cwd

    def test_rejects_root_that_is_an_ancestor_of_home(self, tmp_path: Path) -> None:
        home, _ = self._home_and_repo(tmp_path)
        init_git_repo_with_commit(tmp_path, branch="main")
        result = run_autonomous_shipping_root_for_cwd(home, str(home))
        assert result.returncode == 1
        assert result.stdout == ""

    def test_rejects_root_that_is_a_distant_ancestor_of_home(self, tmp_path: Path) -> None:
        home = tmp_path / "a" / "b" / "home"
        home.mkdir(parents=True)
        init_git_repo_with_commit(tmp_path, branch="main")
        result = run_autonomous_shipping_root_for_cwd(home, str(home))
        assert result.returncode == 1
        assert result.stdout == ""

    def test_rejects_removed_cwd_instead_of_resolving_the_process_cwd_repo(
        self, tmp_path: Path
    ) -> None:
        home, repo = self._home_and_repo(tmp_path)
        removed_worktree = tmp_path / "removed-worktree"
        removed_worktree.mkdir()
        removed_worktree.rmdir()
        result = run_autonomous_shipping_root_for_cwd(home, str(removed_worktree), process_cwd=repo)
        assert result.returncode == 1
        assert result.stdout == ""

    def test_rejects_root_above_a_symlinked_home_by_resolving_home_physically(
        self, tmp_path: Path
    ) -> None:
        work_tree = init_git_repo_with_commit(tmp_path / "work-tree", branch="main")
        physical_home = work_tree / "home"
        physical_home.mkdir()
        home_link = tmp_path / "home-link"
        home_link.symlink_to(physical_home, target_is_directory=True)
        result = run_autonomous_shipping_root_for_cwd(home_link, str(work_tree))
        assert result.returncode == 1
        assert result.stdout == ""

    def test_accepts_a_repo_strictly_beneath_home(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()
        repo = init_git_repo_with_commit(home / "projects" / "repo", branch="main")
        result = run_autonomous_shipping_root_for_cwd(home, str(repo))
        assert result.returncode == 0
        assert Path(result.stdout).resolve() == repo.resolve()

    def test_accepts_a_nested_own_repo_beneath_a_home_rooted_work_tree(
        self, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        home.mkdir()
        init_git_repo_with_commit(home, branch="main")
        nested_repo = init_git_repo_with_commit(home / "projects" / "repo", branch="main")
        result = run_autonomous_shipping_root_for_cwd(home, str(nested_repo))
        assert result.returncode == 0
        assert Path(result.stdout).resolve() == nested_repo.resolve()

    def test_accepts_a_cwd_that_is_a_symlink_to_a_repo_beneath_home(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()
        repo = init_git_repo_with_commit(home / "projects" / "repo", branch="main")
        cwd_link = tmp_path / "repo-link"
        cwd_link.symlink_to(repo, target_is_directory=True)
        result = run_autonomous_shipping_root_for_cwd(home, str(cwd_link))
        assert result.returncode == 0
        assert Path(result.stdout).resolve() == repo.resolve()

    def test_accepts_a_root_that_merely_shares_a_name_prefix_with_home(
        self, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        home.mkdir()
        sibling_repo = init_git_repo_with_commit(tmp_path / "home-projects", branch="main")
        result = run_autonomous_shipping_root_for_cwd(home, str(sibling_repo))
        assert result.returncode == 0
        assert Path(result.stdout).resolve() == sibling_repo.resolve()


# _lib_permission_prompt_tracking_active — direct unit coverage. The function is
# zero-arity by design: a machine-global sentinel has no repo-scoped axis to test.


def _permission_prompt_tracking_active(env: dict, lib_sh: Path = _LIB_SH) -> bool:
    result = subprocess.run(
        ["bash", "-c", f'. "{lib_sh}"; _lib_permission_prompt_tracking_active'],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return result.returncode == 0


_permission_prompt_tracking_switches = pytest.mark.parametrize(
    "enable_permission_prompt_tracking",
    [
        lambda claude_dir: append_config_rows(claude_dir, "permission_prompt_tracking = true\n"),
        lambda claude_dir: (claude_dir / "track-permission-prompts").touch(),
    ],
    ids=["config_row", "legacy_file"],
)


class TestPermissionPromptTrackingActive:
    def test_inactive_when_sentinel_absent(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        assert not _permission_prompt_tracking_active({"HOME": str(home), "PATH": os.environ["PATH"]})

    def test_active_when_sentinel_present(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "track-permission-prompts").touch()
        assert _permission_prompt_tracking_active({"HOME": str(home), "PATH": os.environ["PATH"]})

    def test_uses_config_dir_when_set(self, tmp_path: Path) -> None:
        """CLAUDE_CONFIG_DIR relocates the sentinel lookup away from
        $HOME/.claude — the sentinel at the resolved config dir governs,
        not a hardcoded ~/.claude."""
        home = tmp_path / "home"
        config_dir = tmp_path / "profile"
        config_dir.mkdir(parents=True)
        (config_dir / "track-permission-prompts").touch()
        assert _permission_prompt_tracking_active(
            {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(config_dir), "PATH": os.environ["PATH"]}
        )

    @_permission_prompt_tracking_switches
    def test_sentinel_at_home_claude_ignored_when_config_dir_points_elsewhere(
        self, tmp_path: Path, enable_permission_prompt_tracking
    ) -> None:
        """Inverse of the case above: a switch at $HOME/.claude
        must not activate tracking once CLAUDE_CONFIG_DIR points elsewhere
        with none of its own — the resolved dir governs, not a
        union of both locations."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        enable_permission_prompt_tracking(home / ".claude")
        assert _permission_prompt_tracking_active({"HOME": str(home), "PATH": os.environ["PATH"]})
        config_dir = tmp_path / "profile"
        config_dir.mkdir(parents=True)
        assert not _permission_prompt_tracking_active(
            {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(config_dir), "PATH": os.environ["PATH"]}
        )

    @_permission_prompt_tracking_switches
    def test_home_switch_ignored_when_config_dir_unresolvable(
        self, tmp_path: Path, enable_permission_prompt_tracking
    ) -> None:
        """A relative CLAUDE_CONFIG_DIR resolves no location, so a switch at $HOME/.claude leaves tracking off."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        enable_permission_prompt_tracking(home / ".claude")
        assert _permission_prompt_tracking_active({"HOME": str(home), "PATH": os.environ["PATH"]})
        assert not _permission_prompt_tracking_active(
            {"HOME": str(home), "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )

    @_permission_prompt_tracking_switches
    @pytest.mark.parametrize(
        "schema_without_key", [None, "permission_prompt_tracking"], ids=["schema-absent", "row-missing"]
    )
    def test_switch_ignored_when_schema_degraded(
        self, tmp_path: Path, enable_permission_prompt_tracking, schema_without_key
    ) -> None:
        """A missing config-keys.psv, or one without this key's row, leaves tracking off whatever the switch says."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        enable_permission_prompt_tracking(home / ".claude")
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _permission_prompt_tracking_active(env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        degraded_lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH, schema_without_key=schema_without_key)
        assert not _permission_prompt_tracking_active(env, lib_sh=degraded_lib_sh)

    def test_inactive_when_home_empty(self) -> None:
        assert not _permission_prompt_tracking_active({"HOME": "", "PATH": os.environ["PATH"]})

    def test_inactive_when_home_is_bare_root(self) -> None:
        """Pins the ${HOME%/} normalization specifically: HOME=/ strips to an
        empty home_norm inside _lib_config_dir, so resolution fails
        deterministically rather than depending on ambient root-filesystem
        state."""
        assert not _permission_prompt_tracking_active({"HOME": "/", "PATH": os.environ["PATH"]})


# _lib_round_consult_gate_disabled — direct unit coverage. Delegates to
# _config_enabled's round_consult_gate schema row (presence-disables,
# default true, i.e. armed) but cannot collapse exit codes 1 (disabled) and
# 2 (unresolvable config dir) the way a bare `! _config_enabled ...` would:
# this gate must stay armed (not disabled) on a resolution failure, the
# opposite verdict a naive negation would produce.


def _round_consult_gate_disabled(env: dict, lib_sh: Path = _LIB_SH) -> bool:
    result = subprocess.run(
        ["bash", "-c", f'. "{lib_sh}"; _lib_round_consult_gate_disabled'],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return result.returncode == 0


_round_consult_gate_switches = pytest.mark.parametrize(
    "disable_round_consult_gate",
    [
        lambda claude_dir: append_config_rows(claude_dir, "round_consult_gate = false\n"),
        lambda claude_dir: (claude_dir / ".round-consult-gate-disabled").touch(),
    ],
    ids=["config_row", "legacy_file"],
)


class TestRoundConsultGateDisabled:
    def test_not_disabled_when_sentinel_absent(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        assert not _round_consult_gate_disabled({"HOME": str(home), "PATH": os.environ["PATH"]})

    def test_disabled_when_sentinel_present(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / ".round-consult-gate-disabled").touch()
        assert _round_consult_gate_disabled({"HOME": str(home), "PATH": os.environ["PATH"]})

    @_round_consult_gate_switches
    def test_not_disabled_when_config_dir_unresolvable(self, tmp_path: Path, disable_round_consult_gate) -> None:
        """The critical case this function's own case-statement exists for:
        an unresolvable config dir (relative CLAUDE_CONFIG_DIR) must leave
        the gate armed, even with a disabling switch at
        $HOME/.claude -- a bare `! _config_enabled round_consult_gate`
        would instead treat _config_enabled's exit code 2 the same as its
        exit code 1 and wrongly report disabled."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        disable_round_consult_gate(home / ".claude")
        assert _round_consult_gate_disabled({"HOME": str(home), "PATH": os.environ["PATH"]})
        assert not _round_consult_gate_disabled(
            {"HOME": str(home), "CLAUDE_CONFIG_DIR": "relative/path", "PATH": os.environ["PATH"]}
        )

    @_round_consult_gate_switches
    def test_not_disabled_when_config_keys_psv_unreadable(self, tmp_path: Path, disable_round_consult_gate) -> None:
        """Cumulative-review finding: an unreadable config-keys.psv must
        leave the gate armed, the same as the accepted exit-2
        (config-dir-unresolvable) tradeoff above -- round_consult_gate's own
        safe direction is armed, so this must not collapse into (or be
        mistaken for) a legitimately disabled gate."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        disable_round_consult_gate(home / ".claude")
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _round_consult_gate_disabled(env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        degraded_lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH)
        assert not _round_consult_gate_disabled(env, lib_sh=degraded_lib_sh), (
            "the gate must stay armed (not disabled) when the schema is unreadable"
        )

    @_round_consult_gate_switches
    def test_not_disabled_when_config_keys_psv_readable_but_missing_round_consult_gate_row(
        self, tmp_path: Path, disable_round_consult_gate
    ) -> None:
        """A config-keys.psv that is readable and non-empty but missing
        round_consult_gate's own row (the interrupted stow-relink/git-pull
        shape, distinct from the wholly-unreadable case above) must leave
        the gate armed too -- _config_enabled's exit 4 for this shape falls
        into this function's own `*)` catch-all, the same as exit 3. Copies
        the real config-keys.psv with only round_consult_gate's own row
        removed."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        disable_round_consult_gate(home / ".claude")
        env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _round_consult_gate_disabled(env, lib_sh=_same_shape_control_lib_sh(tmp_path))
        degraded_lib_sh = hook_beside_degraded_schema(tmp_path, _LIB_SH, schema_without_key="round_consult_gate")
        assert not _round_consult_gate_disabled(env, lib_sh=degraded_lib_sh), (
            "the gate must stay armed (not disabled) when its schema row is missing"
        )

    @_round_consult_gate_switches
    def test_switch_disables_only_from_resolved_config_dir(self, tmp_path: Path, disable_round_consult_gate) -> None:
        """Config-dir resolution is a swap, not a union, so only the resolved dir's switch disables the gate."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        home_env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        switched_config_dir = tmp_path / "switched-profile"
        switched_config_dir.mkdir()
        disable_round_consult_gate(switched_config_dir)
        assert _round_consult_gate_disabled({**home_env, "CLAUDE_CONFIG_DIR": str(switched_config_dir)}), (
            "a union with $HOME/.claude's default, or a switch nothing reads, would leave the gate armed"
        )
        disable_round_consult_gate(home / ".claude")
        assert _round_consult_gate_disabled(home_env)
        empty_config_dir = tmp_path / "empty-profile"
        empty_config_dir.mkdir()
        assert not _round_consult_gate_disabled({**home_env, "CLAUDE_CONFIG_DIR": str(empty_config_dir)})


class TestOnlyResolvedConfigDirRowCounts:
    """`_config_enabled` for the keys whose hooks call it with no `_lib.sh` gate.

    `test_config_lib.py`'s `TestExitCodeContract` is the main home of `_config_enabled`'s exit-code tests.
    """

    @pytest.mark.parametrize("key", ["commit_stall_block", "authorization_boundary_restore"])
    def test_home_row_ignored_when_config_dir_unresolvable(self, tmp_path: Path, key: str) -> None:
        """Neither hook's output shows whether this row was read, so the exit code is pinned here."""
        home = tmp_path / "home"
        append_config_rows(home / ".claude", f"{key} = false\n")
        home_env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        assert _run_lib_call(f"_config_enabled {key}", home_env).returncode == 1
        relative_env = {**home_env, "CLAUDE_CONFIG_DIR": "relative/path"}
        assert _run_lib_call(f"_config_enabled {key}", relative_env).returncode == 2

    def test_commit_stall_block_row_read_only_from_resolved_config_dir(self, tmp_path: Path) -> None:
        """Config-dir resolution is a swap, not a union, so only the resolved dir's row counts."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        home_env = {"HOME": str(home), "PATH": os.environ["PATH"]}
        switched_config_dir = tmp_path / "switched-profile"
        append_config_rows(switched_config_dir, "commit_stall_block = false\n")
        switched_env = {**home_env, "CLAUDE_CONFIG_DIR": str(switched_config_dir)}
        assert _run_lib_call("_config_enabled commit_stall_block", switched_env).returncode == 1, (
            "a union with $HOME/.claude's default would read true"
        )
        append_config_rows(home / ".claude", "commit_stall_block = false\n")
        assert _run_lib_call("_config_enabled commit_stall_block", home_env).returncode == 1
        empty_config_dir = tmp_path / "empty-profile"
        empty_config_dir.mkdir()
        relocated_env = {**home_env, "CLAUDE_CONFIG_DIR": str(empty_config_dir)}
        assert _run_lib_call("_config_enabled commit_stall_block", relocated_env).returncode == 0
