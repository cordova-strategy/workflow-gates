"""Declares a second account root for tests that read more than one."""
from __future__ import annotations

from pathlib import Path


def _declare_second_account(tmp_path: Path, monkeypatch, name: str) -> Path:
    """A second call replaces the first declaration rather than adding to it."""
    account = tmp_path / name
    (account / "projects").mkdir(parents=True)
    roots_file = tmp_path / "roots"
    roots_file.write_text(f"{account}\n")
    monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(roots_file))
    return account
