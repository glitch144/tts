"""Reference-voice storage: normalize uploads to mono 24 kHz WAV."""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

from core.audio import AudioError, normalize_reference, wav_duration


class VoiceError(RuntimeError):
    pass


class VoiceStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "voices.json"
        self._lock = threading.Lock()
        self._voices: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if self.index_path.exists():
            try:
                data = json.loads(self.index_path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self._voices = {v["id"]: v for v in data if v.get("id")}
            except Exception:
                self._voices = {}

    def _save(self) -> None:
        tmp = self.index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(self._voices.values()), indent=2), encoding="utf-8")
        tmp.replace(self.index_path)

    def list(self) -> list[dict]:
        with self._lock:
            return sorted(self._voices.values(), key=lambda v: v.get("created", 0), reverse=True)

    def get(self, voice_id: str | None) -> dict | None:
        if not voice_id:
            return None
        with self._lock:
            return self._voices.get(voice_id)

    def add(self, name: str, src_path: str | Path, ref_text: str = "") -> dict:
        voice_id = uuid.uuid4().hex[:12]
        out = self.root / f"{voice_id}.wav"
        try:
            duration = normalize_reference(src_path, out)
        except AudioError as exc:
            raise VoiceError(str(exc)) from exc
        if duration < 1.0:
            out.unlink(missing_ok=True)
            raise VoiceError("Reference audio is shorter than 1 second")
        record = {
            "id": voice_id,
            "name": (name or "Voice").strip()[:80],
            "file": out.name,
            "duration": round(duration, 2),
            "ref_text": (ref_text or "").strip(),
            "created": time.time(),
        }
        with self._lock:
            self._voices[voice_id] = record
            self._save()
        return record

    def delete(self, voice_id: str) -> bool:
        with self._lock:
            record = self._voices.pop(voice_id, None)
            if not record:
                return False
            (self.root / record["file"]).unlink(missing_ok=True)
            self._save()
        return True

    def path(self, voice_id: str) -> Path:
        record = self.get(voice_id)
        if not record:
            raise VoiceError("Voice not found")
        path = self.root / record["file"]
        if not path.exists():
            raise VoiceError("Voice file is missing")
        return path
