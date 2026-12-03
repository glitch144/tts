"""Common engine interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EngineInfo:
    name: str
    label: str
    description: str
    needs_ref_text: bool = False
    package: str = ""
    license: str = ""
    extra: dict = field(default_factory=dict)


class EngineError(RuntimeError):
    pass


class Engine:
    info: EngineInfo

    def load(self, params: dict) -> None:
        """Load model weights. Called once per engine per worker."""
        raise NotImplementedError

    def unload(self) -> None:
        """Release model memory when switching engines."""

    def synthesize(
        self,
        text: str,
        ref_wav: Path,
        ref_text: str,
        params: dict,
        out_path: Path,
    ) -> None:
        """Write a mono 24 kHz WAV to out_path."""
        raise NotImplementedError
