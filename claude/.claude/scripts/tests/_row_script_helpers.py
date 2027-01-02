"""Runner shared by the tests of the scripts that read `gh pr list` rows as JSON on stdin."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def run_script_on_json_rows(script: Path, rows: list[dict], *script_args: str) -> str:
    completed = subprocess.run(
        [sys.executable, "-I", str(script), *script_args],
        input=json.dumps(rows), capture_output=True, text=True, check=True,
    )
    return completed.stdout
