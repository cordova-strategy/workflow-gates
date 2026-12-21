"""Tests pinning stow-packages.sh's manifest against its consumers:

- every row must name a package directory that actually exists on disk
- every row the manifest prints must actually be stowed, not silently
  dropped by install.sh's loop
- relocate-claude-config.sh's copy of the rows other than `claude` must equal
  the manifest's, and the `claude` row must target `.` as that script's
  `stow` calls assume

Applies the inventory-versus-consumer shape
test_install_sh_sentinel_inventory.py uses for SENTINEL_INVENTORY to the
stow-package manifest instead.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import (
    REPO_ROOT,
    SCRIPTS_DIR,
    link_bash_into,
)

from ._install_sh_blocks import (
    SKILLS_BLOCKED_EXIT_END,
    SKILLS_BLOCKED_EXIT_START,
    SKILLS_PACKAGE_MIGRATION_END,
    SKILLS_PACKAGE_MIGRATION_START,
    STOW_ADOPT_IGNORE_END,
    STOW_ADOPT_IGNORE_START,
    extract_install_sh_block,
    git_init_and_stage_without_commit,
    run_extracted_install_blocks,
    write_stow_packages_stub,
)

_STOW_PACKAGES_SH = SCRIPTS_DIR / "stow-packages.sh"
_RELOCATE_SH = SCRIPTS_DIR / "relocate-claude-config.sh"
_STOW = shutil.which("stow")


def _extract_stow_adopt_block() -> str:
    return extract_install_sh_block(STOW_ADOPT_IGNORE_START, STOW_ADOPT_IGNORE_END, "stow -v")


def _extract_skills_migration_and_stow_adopt_block() -> str:
    """The skills-package-migration block followed by the stow-adopt-ignore
    block, extracted for a single subprocess run -- so
    skills_migration_blocks_adopt, set by the first block, is visible to the
    manifest loop in the second."""
    return (
        extract_install_sh_block(
            SKILLS_PACKAGE_MIGRATION_START,
            SKILLS_PACKAGE_MIGRATION_END,
            "_stow_migration_lib_realpath_resolves_to",
        )
        + "\n"
        + _extract_stow_adopt_block()
    )


def _extract_skills_migration_stow_adopt_and_blocked_exit_blocks() -> str:
    """The skills-package-migration and stow-adopt-ignore blocks followed by
    the claude-skills-blocked-exit block, which owns the hard exit when
    skills_migration_blocks_adopt is set."""
    return (
        _extract_skills_migration_and_stow_adopt_block()
        + "\n"
        + extract_install_sh_block(
            SKILLS_BLOCKED_EXIT_START, SKILLS_BLOCKED_EXIT_END, "claude-skills was not stowed"
        )
    )


def _manifest_rows() -> list[tuple[str, str]]:
    result = subprocess.run(
        [str(_STOW_PACKAGES_SH)], capture_output=True, text=True, check=True
    )
    rows = []
    for line in result.stdout.splitlines():
        package_dir, _, stow_target = line.partition("\t")
        rows.append((package_dir, stow_target))
    return rows


class TestManifestRowsNameRealPackageDirectories:
    def test_every_row_names_a_directory_that_exists_on_disk(self) -> None:
        rows = _manifest_rows()
        assert rows, "stow-packages.sh printed no rows"
        for package_dir, _stow_target in rows:
            assert (REPO_ROOT / package_dir).is_dir(), (
                f"stow-packages.sh printed package directory {package_dir!r}, "
                f"which does not exist under {REPO_ROOT}"
            )


class TestRelocateRelinkPackagesMatchManifest:
    def test_relink_packages_equal_the_manifest_rows_other_than_claude(self, tmp_path: Path) -> None:
        """Without this pin, a package added to stow-packages.sh would be
        linked by install.sh but silently skipped by relocate-claude-config's
        re-link, leaving it dangling after a relocation."""
        result = subprocess.run(
            [
                "bash",
                "-c",
                'source "$1"; declare -p RELINK_PACKAGES; printf "%s\\n" "${RELINK_PACKAGES[@]}"',
                "_",
                str(_RELOCATE_SH),
            ],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "HOME": str(tmp_path)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        lines = result.stdout.split("\n")[:-1]
        assert re.match(r"declare -[a-zA-Z]*a[a-zA-Z]* RELINK_PACKAGES=", lines[0]), (
            f"{_RELOCATE_SH} must declare RELINK_PACKAGES as an array; got {lines[0]!r}"
        )
        manifest_rows = _manifest_rows()
        assert ("claude", ".") in manifest_rows, (
            f"{_STOW_PACKAGES_SH} must list the row 'claude' with target '.': "
            f"the `stow ... claude` calls in {_RELOCATE_SH} hardcode $HOME as their target"
        )
        expected_rows = [f"{package}\t{target}" for package, target in manifest_rows if package != "claude"]
        assert lines[1:] == expected_rows, (
            f"RELINK_PACKAGES in {_RELOCATE_SH} must equal the rows other than 'claude' "
            f"that {_STOW_PACKAGES_SH} prints"
        )


class TestRelocateClaudeStowArgumentsMatchInstallSh:
    def test_the_claude_stow_arguments_equal_install_shs_when_no_package_entry_is_untracked(
        self, tmp_path: Path
    ) -> None:
        """relocate-claude-config.sh cannot source install.sh, so it restates the fixed ignore names, their
        `^\\.claude/<name>$` anchoring and the .DS_Store pattern. Without this pin, a change to install.sh's
        values would leave the two stows treating an entry differently."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        pkg_root = _make_claude_and_claude_skills_repo(tmp_path)
        checkout = tmp_path / "checkout"
        checkout.mkdir()
        argument_printing_stow = 'stow() { printf "stow-call"; printf "\\t%s" "$@"; printf "\\n"; }\n'
        install_script = (
            f'. "{SCRIPTS_DIR / "_stow_migration_lib.sh"}"\n'
            "set -e\n"
            'cd "$1"\n' + argument_printing_stow + _extract_stow_adopt_block()
        )
        relocate_script = (
            'source "$1"\n'
            '_list_untracked_claude_paths() { printf "ok\\0"; }\n'
            + argument_printing_stow
            + 'stow_claude_package "$2"\n'
        )
        env = {**os.environ, "HOME": str(home), "REPO_DIR": str(pkg_root)}

        install_run = subprocess.run(
            ["bash", "-c", install_script, "run_stow", str(pkg_root)],
            capture_output=True, text=True, check=False, env=env,
        )
        relocate_run = subprocess.run(
            ["bash", "-c", relocate_script, "run_relocate", str(_RELOCATE_SH), str(checkout)],
            capture_output=True, text=True, check=False, env=env,
        )

        assert install_run.returncode == 0, f"stderr={install_run.stderr!r}"
        assert relocate_run.returncode == 0, f"stderr={relocate_run.stderr!r}"
        install_claude_call = [
            line.split("\t")[1:] for line in install_run.stdout.splitlines() if line.endswith("\tclaude")
        ]
        relocate_claude_call = [line.split("\t")[1:] for line in relocate_run.stdout.splitlines() if "\t" in line]
        assert len(relocate_claude_call) == 1
        assert install_claude_call == relocate_claude_call


class TestRefusesWhenResolvedRootLacksAPackage:
    def test_refuses_when_resolved_repo_dir_is_missing_a_listed_package(
        self, tmp_path: Path
    ) -> None:
        """Deny-path counterpart to the row-existence check above, mirroring
        test_register_marketplace.py's TestSelfLocation shape: readlink -f
        fully canonicalizes a symlinked invocation, so the only way to
        exercise the legitimacy check's failure mode is a plain (non-symlink)
        copy of the script placed outside a real checkout, mimicking what a
        miscalculated self-location would produce. Self-location only counts
        directory levels, not names, so nesting the copy three levels below
        tmp_path (with no "claude" subdirectory anywhere under it) is enough
        to make tmp_path resolve as REPO_DIR with no "claude" package."""
        fake_scripts_dir = tmp_path / "some" / "nested" / "scripts"
        fake_scripts_dir.mkdir(parents=True)
        fake_script = fake_scripts_dir / "stow-packages.sh"
        fake_script.write_text(_STOW_PACKAGES_SH.read_text())
        fake_script.chmod(0o755)

        result = subprocess.run(
            [str(fake_script)], capture_output=True, text=True, check=False
        )

        assert result.returncode == 1
        assert result.stdout == ""
        assert "refusing to list a package that doesn't exist" in result.stderr


def _make_two_package_repo(tmp_path: Path) -> Path:
    """A throwaway 'claude' package mirroring this repo's real shape (enough
    content for stow_untracked_package_entries to run cleanly) plus a second,
    unrelated package -- this test's stub stow-packages.sh manifest lists
    both, so install.sh's loop must stow both or the second package's marker
    file is never symlinked.

    A real git repo, not just a directory tree: stow_untracked_package_entries
    tells adopted content apart from package content via `git ls-files`.
    """
    pkg_root = tmp_path / "pkg"
    skills = pkg_root / "claude" / ".claude" / "skills" / "example"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("# example skill\n")
    scripts_dir = pkg_root / "claude" / ".claude" / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "_stow_migration_lib.sh").symlink_to(
        SCRIPTS_DIR / "_stow_migration_lib.sh"
    )
    second_pkg = pkg_root / "second-pkg"
    second_pkg.mkdir(parents=True)
    (second_pkg / "marker.txt").write_text("second package content\n")
    # Shaped like one of stow_ignore_args' hardcoded --ignore patterns
    # (install.sh: --ignore='^\.claude/plans$'), which install.sh's loop
    # must attach only to the "claude" row -- if it attached to every row
    # instead, this entry would be silently skipped rather than symlinked.
    second_pkg_plans = second_pkg / ".claude" / "plans"
    second_pkg_plans.mkdir(parents=True)
    (second_pkg_plans / "example.md").write_text("# second package plan\n")

    write_stow_packages_stub(scripts_dir, ["claude", "second-pkg"])

    git_init_and_stage_without_commit(
        pkg_root, ["claude/.claude/skills", "claude/.claude/scripts", "second-pkg"]
    )
    return pkg_root


@pytest.mark.skipif(_STOW is None, reason="stow binary not on PATH")
class TestInstallShStowsEveryManifestRow:
    def test_a_second_manifest_row_is_stowed_not_only_the_first(
        self, tmp_path: Path
    ) -> None:
        """A regression test for a loop that silently degrades back to a
        hardcoded single `stow ... claude` line: with a stub manifest
        printing two rows, both packages' content must land under $HOME."""
        home = tmp_path / "home"
        # install.sh's own `mkdir -p "$HOME/.claude"` (run before this block,
        # not itself extracted) forces .claude to unfold before stow ever
        # runs -- reproduce that precondition directly, as the sibling
        # test_install_sh_stow_adopt_ignore.py tests also do.
        (home / ".claude").mkdir(parents=True)
        pkg_root = _make_two_package_repo(tmp_path)

        result = _run_stow_adopt_block_only(pkg_root, home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert (home / ".claude" / "skills").is_symlink(), (
            "the first manifest row ('claude') must still be stowed; "
            f"stow output: {result.stderr!r}"
        )
        assert (home / "marker.txt").is_symlink(), (
            "the second manifest row ('second-pkg') must also be stowed -- "
            "a hardcoded loop covering only the first row would leave "
            f"$HOME/marker.txt missing; stow output: {result.stderr!r}"
        )

    def test_stow_ignore_args_are_not_attached_to_a_non_claude_row(
        self, tmp_path: Path
    ) -> None:
        """Regression test for a loop collapsed back to one unconditional
        `stow ... "$package_dir"` call for every row: that shape still
        passes every other test in this file, since none of them plant an
        --ignore-shaped entry under a non-'claude' package to notice
        stow_ignore_args leaking onto it. second-pkg's '.claude/plans' entry
        (set up in _make_two_package_repo, shaped like the hardcoded
        '^\\.claude/plans$' --ignore pattern) must still be symlinked
        normally -- install.sh's loop attaches stow_ignore_args only to the
        row named 'claude'."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        pkg_root = _make_two_package_repo(tmp_path)

        result = _run_stow_adopt_block_only(pkg_root, home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert (home / ".claude" / "plans").is_symlink(), (
            "second-pkg's '.claude/plans' entry must be symlinked, not "
            "ignored -- stow_ignore_args belongs only to the 'claude' row; "
            f"stow output: {result.stderr!r}"
        )


def _make_claude_and_claude_skills_repo(tmp_path: Path) -> Path:
    """A throwaway top-level 'claude' package (enough for
    stow_untracked_package_entries to run cleanly) plus a real
    'claude-skills' package shaped like this repo's own claude-skills/skills
    stow target -- named to match stow-packages.sh's real row names, since
    install.sh's claude-skills stow-skip check matches package_dir ==
    "claude-skills" by field name, not position.

    stow-packages.sh is symlinked in rather than stubbed: it self-locates
    via its own $0, so following the symlink resolves to the real repo
    checkout and prints its real manifest rows regardless of pkg_root's own
    layout -- same technique as test_install_sh_stow_adopt_ignore.py's
    _make_package.
    """
    pkg_root = tmp_path / "pkg"
    scripts_dir = pkg_root / "claude" / ".claude" / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "_stow_migration_lib.sh").symlink_to(
        SCRIPTS_DIR / "_stow_migration_lib.sh"
    )
    (scripts_dir / "stow-packages.sh").symlink_to(SCRIPTS_DIR / "stow-packages.sh")
    (pkg_root / "claude" / "marker.txt").write_text("claude package content\n")

    other_skill = pkg_root / "claude-skills" / "skills" / "other-skill"
    other_skill.mkdir(parents=True)
    (other_skill / "SKILL.md").write_text("# other skill\n")

    git_init_and_stage_without_commit(
        pkg_root, ["claude/.claude/scripts", "claude/marker.txt", "claude-skills"]
    )
    return pkg_root


def _run_skills_migration_and_stow_adopt_block(
    pkg_root: Path, home: Path
) -> subprocess.CompletedProcess:
    return run_extracted_install_blocks(
        _extract_skills_migration_and_stow_adopt_block(), pkg_root, home
    )


def _run_skills_migration_stow_adopt_and_blocked_exit_blocks(
    pkg_root: Path, home: Path
) -> subprocess.CompletedProcess:
    return run_extracted_install_blocks(
        _extract_skills_migration_stow_adopt_and_blocked_exit_blocks(), pkg_root, home
    )


def _run_stow_adopt_block_only(pkg_root: Path, home: Path) -> subprocess.CompletedProcess:
    return run_extracted_install_blocks(_extract_stow_adopt_block(), pkg_root, home)


@pytest.mark.skipif(_STOW is None, reason="stow binary not on PATH")
class TestSkillsMigrationBlocksClaudeSkillsStow:
    def test_real_directory_at_skills_target_skips_the_stow_call_not_merges_into_it(
        self, tmp_path: Path
    ) -> None:
        """Regression test for the claude-skills stow-skip check: a real,
        non-symlink ~/.claude/skills with pre-existing content must not be
        silently unfolded and merged into by stow (no --ignore args are
        attached to the claude-skills row) -- that would reintroduce the
        exact "ghost skill" duplication class GH-849 exists to fix. Runs the
        skills-package-migration, stow-adopt-ignore and
        claude-skills-blocked-exit blocks together in one subprocess, so the
        flag the first block sets is visible to the manifest loop and to the
        exit check. The install must hard-fail (non-zero exit) rather than
        silently continue with claude-skills unstowed."""
        home = tmp_path / "home"
        skills_dir = home / ".claude" / "skills"
        skills_dir.mkdir(parents=True)
        (skills_dir / "existing.md").write_text("# pre-existing, real content\n")
        pkg_root = _make_claude_and_claude_skills_repo(tmp_path)

        result = _run_skills_migration_stow_adopt_and_blocked_exit_blocks(pkg_root, home)

        assert result.returncode != 0, f"stderr={result.stderr!r}"
        assert "skipping stow of claude-skills" in result.stderr
        assert "claude-skills was not stowed" in result.stderr
        assert skills_dir.is_dir() and not skills_dir.is_symlink()
        assert (skills_dir / "existing.md").read_text() == "# pre-existing, real content\n"
        assert not (skills_dir / "other-skill").exists(), (
            "the claude-skills package's own content must not be merged "
            f"into the real pre-existing directory; stderr={result.stderr!r}"
        )
        assert (home / "marker.txt").is_symlink(), (
            "the unrelated 'claude' row is stowed before the manifest loop "
            "reaches claude-skills, so it must still succeed even though "
            "the claude-skills-blocked-exit block then fails the run"
        )

    def test_stow_adopt_ignore_block_alone_does_not_exit_for_a_blocked_claude_skills(
        self, tmp_path: Path
    ) -> None:
        """Runs only the skills-package-migration and stow-adopt-ignore blocks
        against a real ~/.claude/skills directory. It fails if an exit is
        re-added inside the stow-adopt-ignore block, which would fire before
        install.sh renders settings.json."""
        home = tmp_path / "home"
        skills_dir = home / ".claude" / "skills"
        skills_dir.mkdir(parents=True)
        (skills_dir / "existing.md").write_text("# pre-existing, real content\n")
        pkg_root = _make_claude_and_claude_skills_repo(tmp_path)

        result = _run_skills_migration_and_stow_adopt_block(pkg_root, home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "skipping stow of claude-skills" in result.stderr
        assert "claude-skills was not stowed" not in result.stderr
        assert (home / "marker.txt").is_symlink(), (
            "the unrelated 'claude' row must still be stowed when the "
            "claude-skills row is skipped"
        )

    def test_regular_file_at_skills_target_skips_the_stow_call_and_hard_fails(
        self, tmp_path: Path
    ) -> None:
        """Mirrors the real-directory case above for the "neither symlink
        nor directory" branch: a plain regular file at ~/.claude/skills must
        also skip the claude-skills stow and hard-fail the install, not
        merge or silently succeed with exit 0."""
        home = tmp_path / "home"
        skills_path = home / ".claude" / "skills"
        skills_path.parent.mkdir(parents=True)
        skills_path.write_text("not a directory, not a symlink\n")
        pkg_root = _make_claude_and_claude_skills_repo(tmp_path)

        result = _run_skills_migration_stow_adopt_and_blocked_exit_blocks(pkg_root, home)

        assert result.returncode != 0, f"stderr={result.stderr!r}"
        assert "skipping stow of claude-skills" in result.stderr
        assert "claude-skills was not stowed" in result.stderr
        assert skills_path.is_file() and not skills_path.is_symlink()
        assert (home / "marker.txt").is_symlink(), (
            "the unrelated 'claude' row is stowed before the manifest loop "
            "reaches claude-skills, so it must still succeed even though "
            "the claude-skills-blocked-exit block then fails the run"
        )

    def test_symlink_pointing_elsewhere_at_skills_target_skips_the_stow_call_and_hard_fails(
        self, tmp_path: Path
    ) -> None:
        """A ~/.claude/skills symlink resolving into neither the old nor the
        new skills location must also skip the claude-skills stow and
        hard-fail the install -- stow would otherwise refuse outright with
        no --ignore protecting this row, aborting every other package's
        stow call too."""
        home = tmp_path / "home"
        home_claude_dir = home / ".claude"
        home_claude_dir.mkdir(parents=True)
        pkg_root = _make_claude_and_claude_skills_repo(tmp_path)
        unrelated_target = tmp_path / "somewhere-else" / "not-skills-at-all"
        unrelated_target.mkdir(parents=True)
        skills_link = home_claude_dir / "skills"
        skills_link.symlink_to(unrelated_target)

        result = _run_skills_migration_stow_adopt_and_blocked_exit_blocks(pkg_root, home)

        assert result.returncode != 0, f"stderr={result.stderr!r}"
        assert "skipping stow of claude-skills" in result.stderr
        assert "claude-skills was not stowed" in result.stderr
        assert skills_link.is_symlink() and skills_link.resolve() == unrelated_target.resolve(), (
            "the unrelated symlink must be left exactly alone"
        )
        assert (home / "marker.txt").is_symlink(), (
            "the unrelated 'claude' row is stowed before the manifest loop "
            "reaches claude-skills, so it must still succeed even though "
            "the claude-skills-blocked-exit block then fails the run"
        )

    def test_orphaned_content_at_old_package_path_does_not_block_the_stow(
        self, tmp_path: Path
    ) -> None:
        """A stale old-path symlink that removes cleanly, with real content
        left behind at claude/.claude/skills (e.g. an untracked leftover
        never migrated by a `git mv`), must not block claude-skills' own
        stow -- skills_migration_blocks_adopt is set only for content
        genuinely sitting at ~/.claude/skills, not leftovers at the
        superseded package-side path."""
        home = tmp_path / "home"
        home_claude_dir = home / ".claude"
        home_claude_dir.mkdir(parents=True)
        pkg_root = _make_claude_and_claude_skills_repo(tmp_path)

        orphaned_dir = pkg_root / "claude" / ".claude" / "skills"
        orphaned_dir.mkdir(parents=True)
        (orphaned_dir / "leftover.md").write_text("# orphaned content\n")
        (home_claude_dir / "skills").symlink_to(orphaned_dir)

        result = _run_skills_migration_stow_adopt_and_blocked_exit_blocks(pkg_root, home)

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        assert "removed" in result.stderr and "stale symlink" in result.stderr
        assert "still holds real content" in result.stderr
        skills_dir = home_claude_dir / "skills"
        assert skills_dir.is_symlink()
        assert (skills_dir / "other-skill").exists(), (
            "claude-skills' own content must land under ~/.claude/skills "
            f"when nothing blocks the stow; stderr={result.stderr!r}"
        )

    # The rm-failure sub-case has no combined-block test alongside the three
    # above: chmod'ing ~/.claude unwritable to force the rm failure also
    # blocks the unrelated "claude" package's own stow call, since its
    # package tree includes a .claude/scripts subtree that must be created
    # under the same now-read-only directory. See
    # test_install_sh_skills_migration.py's
    # test_rm_failure_sets_skills_migration_blocks_adopt for that branch's
    # flag-observation coverage instead.


def _make_repo_with_stub_manifest(
    tmp_path: Path, package_dirs: list[str], *, exit_status: int = 0
) -> Path:
    """A minimal package tree whose stub stow-packages.sh lists `package_dirs`
    and exits `exit_status`. These deny-path tests exercise the manifest
    loop's own error handling before any `stow` invocation is reached, so no
    real stow-packages.sh or claude-skills package content is needed."""
    pkg_root = tmp_path / "pkg"
    scripts_dir = pkg_root / "claude" / ".claude" / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "_stow_migration_lib.sh").symlink_to(
        SCRIPTS_DIR / "_stow_migration_lib.sh"
    )
    write_stow_packages_stub(scripts_dir, package_dirs, exit_status=exit_status)

    git_init_and_stage_without_commit(pkg_root, ["claude/.claude/scripts"])
    return pkg_root


class TestManifestEnumerationDenyPaths:
    def test_enumeration_failure_exits_nonzero_and_attempts_no_stow(
        self, tmp_path: Path
    ) -> None:
        """A stow-packages.sh that fails outright must abort the install
        with a clear message, not fall through and attempt to stow an
        empty or partial manifest."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        pkg_root = _make_repo_with_stub_manifest(tmp_path, [], exit_status=1)

        result = _run_stow_adopt_block_only(pkg_root, home)

        assert result.returncode != 0
        assert "could not enumerate stow packages" in result.stderr
        assert not any((home / ".claude").iterdir()), (
            "no package should have been stowed into $HOME/.claude when "
            "enumeration failed before the manifest loop ever ran"
        )

    def test_manifest_missing_claude_row_exits_nonzero(self, tmp_path: Path) -> None:
        """A manifest that never prints a row named 'claude' -- the
        mandatory package -- must abort rather than silently continue
        having stowed nothing essential."""
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        pkg_root = _make_repo_with_stub_manifest(tmp_path, [])

        result = _run_stow_adopt_block_only(pkg_root, home)

        assert result.returncode != 0
        assert "manifest has no row named 'claude'" in result.stderr


def _bin_dir_with_readlink_returning_garbage_on_failure(tmp_path: Path) -> Path:
    """A PATH directory mirroring real system binaries, but with `readlink`
    replaced by a stub mimicking BSD readlink -f's dangling-target bug: it
    prints a partial/garbage path to stdout AND exits non-zero, unlike GNU
    readlink, which prints nothing on failure. Same PATH-stub technique as
    test_install_sh_local_bin_path.py's _bin_dir_with_failing_syntax_check."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "readlink"
    stub.write_text('#!/bin/sh\nprintf "%s" "/garbage-partial-path"\nexit 1\n')
    stub.chmod(0o755)
    link_bash_into(bin_dir)
    for real_bin_dir in (Path("/bin"), Path("/usr/bin")):
        if not real_bin_dir.is_dir():
            continue
        for entry in real_bin_dir.iterdir():
            if entry.name == "readlink":
                continue
            dest = bin_dir / entry.name
            if not dest.exists():
                dest.symlink_to(entry)
    return bin_dir


class TestSelfLocationSurvivesReadlinkCorruption:
    def test_dangling_readlink_garbage_does_not_corrupt_repo_dir(
        self, tmp_path: Path
    ) -> None:
        """A readlink -f that fails but still writes partial garbage to
        stdout (the documented BSD dangling-symlink bug) must not corrupt
        REPO_DIR via string concatenation. Locks in the two-step
        exit-status-checked fix over the old `cmd1 || cmd2`-inside-`$()`
        form, which would have fed
        "/garbage-partial-path" + "$0" (concatenated, no separator) into
        dirname, producing a REPO_DIR that resolves to nothing real."""
        bin_dir = _bin_dir_with_readlink_returning_garbage_on_failure(tmp_path)

        result = subprocess.run(
            [str(_STOW_PACKAGES_SH)],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PATH": str(bin_dir)},
        )

        assert result.returncode == 0, f"stderr={result.stderr!r}"
        rows = dict(line.split("\t") for line in result.stdout.splitlines())
        assert rows.get("claude") == ".", f"stdout={result.stdout!r}"
        assert rows.get("claude-skills") == ".claude", f"stdout={result.stdout!r}"
