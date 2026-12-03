"""Tone generator for testing the job pipeline without model weights."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from .base import Engine, EngineInfo


class DummyEngine(Engine):
    info = EngineInfo(
        name="dummy",
        label="Test tone (no model)",
        description="Generates a sine tone per chunk. For UI/pipeline testing only.",
        needs_ref_text=False,
        package="",
        license="—",
    )

    def load(self, params: dict) -> None:
        pass

    def synthesize(
        self,
        text: str,
        ref_wav: Path,
        ref_text: str,
        params: dict,
        out_path: Path,
    ) -> None:
        rate = 24000
        seconds = min(6.0, max(0.4, len(text) / 18.0))
        frames = int(rate * seconds)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            data = bytearray()
            for i in range(frames):
                # short fade in/out so the tone is not clicky
                env = min(1.0, i / (rate * 0.02), (frames - i) / (rate * 0.02))
                sample = int(9000 * env * math.sin(2 * math.pi * 440 * i / rate))
                data.extend(struct.pack("<h", sample))
            wf.writeframes(bytes(data))
