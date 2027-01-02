"""Path spies shared by the routing-guard and pr-cost tests."""
from __future__ import annotations

import builtins
import io
import os
from collections.abc import Callable


class _PathSpies:

    def __init__(self) -> None:
        self.opened: list[str] = []
        self.listed: list[str] = []

    @staticmethod
    def _without_python_modules(paths: list[str]) -> list[str]:
        return [p for p in paths if not p.endswith((".py", ".pyc", ".pth")) and "__pycache__" not in p]

    def opened_paths(self) -> list[str]:
        return self._without_python_modules(self.opened)

    def listed_paths(self) -> list[str]:
        return self._without_python_modules(self.listed)

    def all_paths(self) -> list[str]:
        return self.opened_paths() + self.listed_paths()


def _install_path_spies(monkeypatch) -> _PathSpies:
    spies = _PathSpies()

    def recorded(target: list[str], real: Callable) -> Callable:
        def spy(path=".", *args, **kwargs):
            if isinstance(path, str | bytes | os.PathLike):
                target.append(os.fsdecode(path))
            return real(path, *args, **kwargs)
        return spy

    monkeypatch.setattr(builtins, "open", recorded(spies.opened, builtins.open))
    monkeypatch.setattr(io, "open", recorded(spies.opened, io.open))
    monkeypatch.setattr(os, "open", recorded(spies.opened, os.open))
    monkeypatch.setattr(os, "scandir", recorded(spies.listed, os.scandir))
    monkeypatch.setattr(os, "listdir", recorded(spies.listed, os.listdir))
    return spies
