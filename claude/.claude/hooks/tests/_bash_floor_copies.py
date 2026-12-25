"""The shipped files that carry the bash floor check, shared by the hooks and scripts test trees."""

from __future__ import annotations

from helpers import HOOKS_DIR, REPO_ROOT

CONFIG_SH = HOOKS_DIR / "_config.sh"
PLUGIN_LIBS = sorted((REPO_ROOT / "plugins").glob("*/hooks/_lib.sh"))
FLOOR_COPIES = [CONFIG_SH, *PLUGIN_LIBS]
