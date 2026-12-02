"""claude-config.toml row writer, importable from every test tree through pytest's pythonpath."""
from __future__ import annotations

import os
from pathlib import Path


def _real_config_dirs() -> tuple[Path, ...]:
    real_dirs = [Path.home() / ".claude"]
    if configured_dir := os.environ.get("CLAUDE_CONFIG_DIR"):
        real_dirs.append(Path(configured_dir))
    return tuple(real_dir.resolve() for real_dir in real_dirs)


# Every importing test module loads this at collection, before any fixture points HOME or CLAUDE_CONFIG_DIR at a sandbox.
_REAL_CONFIG_DIRS = _real_config_dirs()


def append_config_rows(config_dir: Path, rows: str) -> Path:
    """Append `rows` unvalidated, so a test can also write a malformed row."""
    if not config_dir.is_absolute():
        raise ValueError(f"append_config_rows: config_dir is relative: {config_dir}")
    resolved_dir = config_dir.resolve()
    for real_dir in _REAL_CONFIG_DIRS:
        if resolved_dir.is_relative_to(real_dir):
            raise ValueError(
                f"append_config_rows: config_dir lies in the real Claude config directory {real_dir}: {config_dir}"
            )
    config_dir.mkdir(parents=True, exist_ok=True)
    # The guard checks config_dir only, so a symlinked claude-config.toml is written through to its target.
    state_file = config_dir / "claude-config.toml"
    with state_file.open("a") as state:
        state.write(rows)
    return state_file
