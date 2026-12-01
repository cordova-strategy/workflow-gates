"""claude-config.toml row writer, importable from every test tree through pytest's pythonpath."""
from __future__ import annotations

from pathlib import Path


def append_config_rows(config_dir: Path, rows: str) -> Path:
    """Append `rows` unvalidated, so a test can also write a malformed row."""
    config_dir.mkdir(parents=True, exist_ok=True)
    state_file = config_dir / "claude-config.toml"
    with state_file.open("a") as state:
        state.write(rows)
    return state_file
