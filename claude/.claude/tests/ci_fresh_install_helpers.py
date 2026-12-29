"""Calls into scripts/_ci-fresh-install-lib.sh, shared by the fresh-install tests."""
from __future__ import annotations

import subprocess

from helpers import REPO_ROOT

_LIB = REPO_ROOT / "scripts" / "_ci-fresh-install-lib.sh"

# What install.sh and register-marketplace.sh print, spelled out here.
INSTALL_WARNING = "warning:"
ADDING = "→ adding"
RE_REGISTERING = "→ re-registering"
INSTALLING = "→ installing"
ALREADY_REGISTERED = "already registered"


def run_fresh_install_lib(script: str, *arguments: str) -> subprocess.CompletedProcess:
    """Run `script` in a bash that has sourced the library, with `arguments` as its positional parameters."""
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail\n. "$1"\nshift\n{script}', "bash", str(_LIB), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
