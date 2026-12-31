from __future__ import annotations

from pathlib import Path


def plant_shadow_module(directory: Path, module_name: str) -> Path:
    """Return the file that importing the planted module creates."""
    import_record = directory / f"{module_name}-was-imported"
    (directory / f"{module_name}.py").write_text(f"open({str(import_record)!r}, 'w').close()\n")
    return import_record
