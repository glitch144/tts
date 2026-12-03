"""XTTS-v2 adapter (coqui-tts).

Reference audio only; no reference transcript required.
Model license: Coqui Public Model License (non-commercial).
"""

from __future__ import annotations

from pathlib import Path

from .base import Engine, EngineError, EngineInfo


class XttsEngine(Engine):
    info = EngineInfo(
        name="xtts",
        label="XTTS-v2 (voice clone)",
        description="Zero-shot voice cloning from a short reference WAV. No transcript needed.",
        needs_ref_text=False,
        package="coqui-tts",
        license="Coqui Public Model License — non-commercial",
    )

    def __init__(self) -> None:
        self.tts = None
        self.device = "cpu"

    def load(self, params: dict) -> None:
        if self.tts is not None:
            return
        try:
            import torch
            from TTS.api import TTS
        except Exception as exc:  # pragma: no cover - depends on install
            raise EngineError(
                "XTTS is not installed. In the app venv run:\n"
                "  pip install coqui-tts\n"
                "and install a CPU torch build. See README-WINDOWS.md."
            ) from exc

        requested = (params.get("device") or "auto").lower()
        if requested == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = requested

        try:
            self.tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(self.device)
        except Exception as exc:
            raise EngineError(f"Could not load XTTS-v2: {exc}") from exc

    def unload(self) -> None:
        self.tts = None
        try:
            import gc

            gc.collect()
        except Exception:
            pass

    def synthesize(
        self,
        text: str,
        ref_wav: Path,
        ref_text: str,
        params: dict,
        out_path: Path,
    ) -> None:
        if self.tts is None:
            raise EngineError("XTTS engine is not loaded")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        language = params.get("language") or "en"
        kwargs = {
            "text": text,
            "speaker_wav": str(ref_wav),
            "language": language,
            "file_path": str(out_path),
            "split_sentences": False,
        }
        speed = params.get("speed")
        if speed:
            kwargs["speed"] = float(speed)
        temperature = params.get("temperature")
        if temperature is not None:
            kwargs["temperature"] = float(temperature)
        try:
            self.tts.tts_to_file(**kwargs)
        except TypeError:
            # Older/newer coqui-tts variants may not accept every kwarg.
            kwargs.pop("speed", None)
            kwargs.pop("temperature", None)
            self.tts.tts_to_file(**kwargs)
        except Exception as exc:
            raise EngineError(f"XTTS synthesis failed: {exc}") from exc
        if not out_path.exists() or out_path.stat().st_size < 100:
            raise EngineError("XTTS produced an empty file")
