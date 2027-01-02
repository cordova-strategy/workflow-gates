"""install.sh fixture markers, the extractors, the tools its presence check requires, and the stow-fixture helpers."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from helpers import REPO_ROOT, SCRIPTS_DIR

INSTALL_SH = REPO_ROOT / "install.sh"

# Markers around install.sh's shared rc-file helpers (_ensure_rc_block and its siblings).
RC_HELPERS_START = "# INSTALL_TEST_FIXTURE: rc-block-helpers — start\n"
RC_HELPERS_END = "# INSTALL_TEST_FIXTURE: rc-block-helpers — end"

# Marker pairs around install.sh blocks that more than one test file extracts.
STOW_ADOPT_IGNORE_START = "# INSTALL_TEST_FIXTURE: stow-adopt-ignore — start\n"
STOW_ADOPT_IGNORE_END = "# INSTALL_TEST_FIXTURE: stow-adopt-ignore — end"
SKILLS_BLOCKED_EXIT_START = "# INSTALL_TEST_FIXTURE: claude-skills-blocked-exit — start\n"
SKILLS_BLOCKED_EXIT_END = "# INSTALL_TEST_FIXTURE: claude-skills-blocked-exit — end"
CONTINUITY_HARDENING_START = "# INSTALL_TEST_FIXTURE: continuity-hardening — start\n"
CONTINUITY_HARDENING_END = "# INSTALL_TEST_FIXTURE: continuity-hardening — end"
REPO_RELOCATION_MANIFEST_START = "# INSTALL_TEST_FIXTURE: repo-relocation-manifest — start\n"
REPO_RELOCATION_MANIFEST_END = "# INSTALL_TEST_FIXTURE: repo-relocation-manifest — end"
SKILLS_PACKAGE_MIGRATION_START = "# INSTALL_TEST_FIXTURE: skills-package-migration — start\n"
SKILLS_PACKAGE_MIGRATION_END = "# INSTALL_TEST_FIXTURE: skills-package-migration — end"

_PRESENCE_FIXTURE_START = "# INSTALL_TEST_FIXTURE: presence-check — start\n"
_PRESENCE_FIXTURE_END = "# INSTALL_TEST_FIXTURE: presence-check — end"

# Every tool in install.sh's presence-check loop.
PRESENCE_CHECK_TOOLS = ("stow", "git", "gh", "jq", "sha256sum", "claude", "python3")


def _extract_marked_block(fixture_start: str, fixture_end: str) -> str:
    install_text = INSTALL_SH.read_text()
    start = install_text.find(fixture_start)
    assert start != -1, f"{fixture_start!r} not found in {INSTALL_SH}"
    end = install_text.find(fixture_end, start)
    assert end != -1, f"{fixture_end!r} not found after start marker in {INSTALL_SH}"
    return install_text[start + len(fixture_start) : end]


def _extract_presence_check_block() -> str:
    return _extract_marked_block(_PRESENCE_FIXTURE_START, _PRESENCE_FIXTURE_END)


def extract_install_sh_block(start_marker: str, end_marker: str, required_substring: str) -> str:
    """The text of install.sh between a start and end INSTALL_TEST_FIXTURE marker, exclusive of both.
    Markers rather than syntax matching, so a reordered or edited invocation cannot be silently picked up or missed.
    Fails when a marker is absent or the block lacks `required_substring`, which means the markers are misplaced."""
    block = _extract_marked_block(start_marker, end_marker)
    assert required_substring in block, (
        f"extracted block is missing {required_substring!r}; markers in "
        f"{INSTALL_SH} are probably misplaced. Got: {block!r}"
    )
    return block


def extract_install_sh_span(start_marker: str, end_marker: str) -> str:
    """The text of install.sh from start_marker through end_marker, inclusive of both.
    Unlike extract_install_sh_block, it keeps the other fixture blocks and the unwrapped statements between them,
    in their file order."""
    install_text = INSTALL_SH.read_text()
    start = install_text.find(start_marker)
    assert start != -1, f"{start_marker!r} not found in {INSTALL_SH}"
    end = install_text.find(end_marker, start)
    assert end != -1, f"{end_marker!r} not found after start marker in {INSTALL_SH}"
    return install_text[start : end + len(end_marker)]


def run_extracted_install_blocks(
    block_script_body: str, pkg_root: Path, home: Path, *, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    """Runs `block_script_body` in `pkg_root` as $REPO_DIR. Sources _stow_migration_lib.sh first
    because install.sh sources it before the extracted blocks."""
    script = (
        f'. "{SCRIPTS_DIR / "_stow_migration_lib.sh"}"\n'
        "set -e\n"
        'cd "$1"\n' + block_script_body
    )
    return subprocess.run(
        ["bash", "-c", script, "run_install_blocks", str(pkg_root)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "HOME": str(home), "REPO_DIR": str(pkg_root), **(extra_env or {})},
        timeout=30,
    )


def write_stow_packages_stub(
    scripts_dir: Path, package_dirs: list[str], *, exit_status: int = 0
) -> None:
    """A stub rather than a symlink to the real stow-packages.sh, which also lists
    a claude-skills package directory that fixtures need not create."""
    stub_lines = ["#!/usr/bin/env bash"]
    stub_lines += [f"printf '{package_dir}\\t.\\n'" for package_dir in package_dirs]
    if exit_status:
        stub_lines.append(f"exit {exit_status}")
    stub = scripts_dir / "stow-packages.sh"
    stub.write_text("\n".join(stub_lines) + "\n")
    stub.chmod(0o755)


def git_init_and_stage_without_commit(repo_root: Path, tracked_paths: list[str]) -> None:
    """No commit: `git ls-files` reads the index, so staged paths already count as tracked,
    and a commit would need a throwaway user.name/user.email."""
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True, timeout=10)
    subprocess.run(["git", "add", *tracked_paths], cwd=repo_root, check=True, timeout=10)
