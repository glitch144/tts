from __future__ import annotations

from .base import Engine, EngineError, EngineInfo
from .dummy import DummyEngine
from .f5 import F5Engine
from .xtts import XttsEngine

ENGINE_CLASSES = {
    "xtts": XttsEngine,
    "f5": F5Engine,
    "dummy": DummyEngine,
}

DEFAULT_ENGINE = "xtts"


def engine_infos() -> list[dict]:
    infos = []
    for name, cls in ENGINE_CLASSES.items():
        info: EngineInfo = cls.info
        infos.append(
            {
                "name": name,
                "label": info.label,
                "description": info.description,
                "needs_ref_text": info.needs_ref_text,
                "package": info.package,
                "license": info.license,
            }
        )
    return infos


class EngineRegistry:
    """One engine loaded at a time; a 16 GB machine cannot hold several models.

    The worker thread is the only caller, so no lock is required here.
    """

    def __init__(self) -> None:
        self._name: str | None = None
        self._engine: Engine | None = None

    def get(self, name: str, params: dict) -> Engine:
        if name not in ENGINE_CLASSES:
            raise EngineError(f"Unknown engine: {name}")
        if self._name == name and self._engine is not None:
            return self._engine

        if self._engine is not None:
            try:
                self._engine.unload()
            except Exception:
                pass
            self._engine = None
            self._name = None

        engine = ENGINE_CLASSES[name]()
        engine.load(params)
        self._engine = engine
        self._name = name
        return engine

    def unload(self) -> None:
        if self._engine is not None:
            try:
                self._engine.unload()
            except Exception:
                pass
        self._engine = None
        self._name = None
