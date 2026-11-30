"""install.sh fixture markers and the extractor the install.sh tests in this directory share."""
from __future__ import annotations

from helpers import REPO_ROOT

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


def extract_install_sh_block(start_marker: str, end_marker: str, required_substring: str) -> str:
    """The text of install.sh between a start and end INSTALL_TEST_FIXTURE marker, exclusive of both.
    Markers rather than syntax matching, so a reordered or edited invocation cannot be silently picked up or missed.
    Fails when a marker is absent or the block lacks `required_substring`, which means the markers are misplaced."""
    install_text = INSTALL_SH.read_text()
    start = install_text.find(start_marker)
    assert start != -1, f"{start_marker!r} not found in {INSTALL_SH}"
    end = install_text.find(end_marker, start)
    assert end != -1, f"{end_marker!r} not found after start marker in {INSTALL_SH}"
    block = install_text[start + len(start_marker) : end]
    assert required_substring in block, (
        f"extracted block is missing {required_substring!r}; markers in "
        f"{INSTALL_SH} are probably misplaced. Got: {block!r}"
    )
    return block
