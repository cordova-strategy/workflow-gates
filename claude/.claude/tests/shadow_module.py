"""Plants a module that a script's inline Python must not import."""
from __future__ import annotations

from pathlib import Path


def plant_shadow_module(directory: Path, module_name: str) -> Path:
    """Write `<module_name>.py` into `directory` and return the file that importing it creates."""
    import_record = directory / f"{module_name}-was-imported"
    (directory / f"{module_name}.py").write_text(f"open({str(import_record)!r}, 'w').close()\n")
    return import_record
