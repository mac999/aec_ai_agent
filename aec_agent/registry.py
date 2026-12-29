"""Name -> class registry shared by every pluggable part."""
from __future__ import annotations

import importlib
import pkgutil


class Registry:
    """Plugins register with a decorator; modules are imported on first use."""

    def __init__(self, kind: str, package: str):
        self.kind, self.package = kind, package
        self._items: dict[str, type] = {}
        self._loaded = False

    def register(self, name: str):
        def deco(cls):
            if name in self._items and self._items[name] is not cls:
                raise ValueError(f"duplicate {self.kind}: {name}")
            self._items[name] = cls
            return cls
        return deco

    def _load(self) -> None:
        if self._loaded:
            return
        pkg = importlib.import_module(self.package)
        for m in pkgutil.iter_modules(pkg.__path__):
            importlib.import_module(f"{self.package}.{m.name}")
        self._loaded = True

    def get(self, name: str) -> type:
        self._load()
        if name not in self._items:
            raise KeyError(f"unknown {self.kind} '{name}'; have {self.names()}")
        return self._items[name]

    def create(self, name: str, *args, **kwargs):
        return self.get(name)(*args, **kwargs)

    def classes(self) -> list[type]:
        self._load()
        return list(self._items.values())

    def names(self) -> list[str]:
        self._load()
        return sorted(self._items)
