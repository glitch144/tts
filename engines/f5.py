"""F5-TTS adapter.

Needs a short reference transcript in addition to the reference WAV.
Code is MIT; check the model card/license before publishing.
"""

from __future__ import annotations

from pathlib import Path

from .base import Engine, EngineError, EngineInfo


class F5Engine(Engine):
    info = EngineInfo(
        name="f5",
        label="F5-TTS (voice clone, quality)",
        description="Zero-shot voice cloning. Requires the transcript of the reference clip.",
        needs_ref_text=True,
        package="f5-tts",
        license="Code MIT; check model card for weights",
    )

    def __init__(self) -> None:
        self.f5 = None
        self.device = "cpu"

    def load(self, params: dict) -> None:
        if self.f5 is not None:
            return
        try:
            from f5_tts.api import F5TTS
        except Exception as exc:  # pragma: no cover
            raise EngineError(
                "F5-TTS is not installed. In the app venv run:\n"
                "  pip install f5-tts\n"
                "See README-WINDOWS.md."
            ) from exc

        self.device = (params.get("device") or "cpu").lower()
        if self.device == "auto":
            self.device = "cpu"
        model = params.get("model") or "F5TTS_v1_Base"
        try:
            self.f5 = F5TTS(model=model, device=self.device)
        except Exception as exc:
            raise EngineError(f"Could not load F5-TTS ({model}): {exc}") from exc

    def unload(self) -> None:
        self.f5 = None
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
        if self.f5 is None:
            raise EngineError("F5 engine is not loaded")
        if not ref_text or not ref_text.strip():
            raise EngineError(
                "F5-TTS needs the transcript of the reference clip. "
                "Add it in the Reference transcript field (or pick XTTS)."
            )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        kwargs = {
            "ref_file": str(ref_wav),
            "ref_text": ref_text.strip(),
            "gen_text": text,
            "file_wave": str(out_path),
            "file_spect": None,
        }
        for key in ("nfe_step", "cfg_strength", "sway_sampling_coef", "speed", "seed"):
            value = params.get(key)
            if value is None or value == "":
                continue
            if key in ("nfe_step", "seed"):
                kwargs[key] = int(float(value))
            else:
                kwargs[key] = float(value)

        try:
            self.f5.infer(**kwargs)
        except TypeError:
            # Be tolerant of API drift between f5-tts releases.
            kwargs.pop("file_spect", None)
            kwargs.pop("seed", None)
            try:
                self.f5.infer(**kwargs)
            except Exception as exc:
                raise EngineError(f"F5 synthesis failed: {exc}") from exc
        except Exception as exc:
            raise EngineError(f"F5 synthesis failed: {exc}") from exc

        if not out_path.exists() or out_path.stat().st_size < 100:
            raise EngineError("F5 produced an empty file")
