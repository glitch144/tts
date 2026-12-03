"""TTS Builder — local batch text-to-speech with voice cloning.

Run:  python app.py
Open: http://127.0.0.1:7860
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.audio import FFMPEG, ffmpeg_path
from core.jobs import JobError, JobManager
from core.textfiles import TextFileError, extract_text
from core.voices import VoiceError
from engines import DEFAULT_ENGINE, engine_infos

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
OUTPUTS = BASE / "outputs"
VOICES = BASE / "voices"
MODEL_DIR = Path(os.environ.get("TTS_HOME", str(BASE / "models")))

OUTPUTS.mkdir(parents=True, exist_ok=True)
VOICES.mkdir(parents=True, exist_ok=True)

manager = JobManager(OUTPUTS, VOICES)

app = FastAPI(title="TTS Builder", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"))


def _installed(module: str) -> bool:
    if not module:
        return True
    try:
        return importlib.util.find_spec(module) is not None
    except Exception:
        return False


def model_ready() -> bool:
    try:
        return MODEL_DIR.exists() and any(MODEL_DIR.rglob("*"))
    except Exception:
        return False


@app.get("/api/health")
def health() -> dict:
    version = None
    try:
        proc = subprocess.run(
            [FFMPEG, "-version"], capture_output=True, text=True, timeout=5
        )
        version = (proc.stdout or "").splitlines()[0] if proc.returncode == 0 else None
    except Exception:
        pass
    return {
        "ok": True,
        "ffmpeg": ffmpeg_path(),
        "ffmpeg_version": version,
        "model_ready": model_ready(),
        "engines": engine_infos(),
    }


ENGINE_MODULES = {"xtts": "TTS", "f5": "f5_tts", "dummy": ""}


@app.get("/api/engines")
def engines() -> list[dict]:
    out = []
    for info in engine_infos():
        item = dict(info)
        item["installed"] = _installed(ENGINE_MODULES.get(info["name"], info.get("package", "")))
        out.append(item)
    return out


# ------------------------------------------------------------------- voices
@app.get("/api/voices")
def voices() -> list[dict]:
    return manager.voices.list()


@app.post("/api/voices")
async def add_voice(
    name: str = Form("Voice"),
    ref_text: str = Form(""),
    file: UploadFile = File(...),
) -> dict:
    suffix = Path(file.filename or "voice.wav").suffix or ".wav"
    fd, tmp_name = tempfile.mkstemp(prefix="ttsbuilder-voice-", suffix=suffix)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        data = await file.read()
        if len(data) > 40 * 1024 * 1024:
            raise VoiceError("Reference audio is too large (40 MB max)")
        tmp.write_bytes(data)
        return manager.voices.add(name, tmp, ref_text)
    except VoiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        tmp.unlink(missing_ok=True)


@app.delete("/api/voices/{voice_id}")
def delete_voice(voice_id: str) -> dict:
    if not manager.voices.delete(voice_id):
        raise HTTPException(status_code=404, detail="Voice not found")
    return {"ok": True}


# --------------------------------------------------------------------- jobs
@app.get("/api/jobs")
def list_jobs() -> list[dict]:
    return manager.list()


@app.post("/api/jobs")
async def create_job(
    text: str = Form(""),
    name: str = Form("Untitled"),
    engine: str = Form(DEFAULT_ENGINE),
    voice_id: str = Form(""),
    language: str = Form("en"),
    ref_text: str = Form(""),
    speed: str = Form(""),
    temperature: str = Form(""),
    nfe_step: str = Form(""),
    max_chars: str = Form("320"),
    file: Optional[UploadFile] = File(None),
) -> dict:
    text = (text or "").strip()
    if file is not None and file.filename:
        suffix = Path(file.filename).suffix or ".txt"
        fd, tmp_name = tempfile.mkstemp(prefix="ttsbuilder-text-", suffix=suffix)
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            data = await file.read()
            if len(data) > 20 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="Text file is too large")
            tmp.write_bytes(data)
            extracted = extract_text(tmp)
            text = (text + "\n\n" + extracted).strip()
            if not name or name == "Untitled":
                name = Path(file.filename).stem
        except TextFileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            tmp.unlink(missing_ok=True)

    params: dict = {
        "language": language or "en",
        "device": "auto",
    }
    if speed.strip():
        try:
            params["speed"] = float(speed)
        except ValueError:
            pass
    if temperature.strip():
        try:
            params["temperature"] = float(temperature)
        except ValueError:
            pass
    if nfe_step.strip():
        try:
            params["nfe_step"] = int(nfe_step)
        except ValueError:
            pass

    try:
        chars = int(max_chars)
    except ValueError:
        chars = 320
    chars = max(120, min(800, chars))

    try:
        job = manager.create(
            name=name,
            text=text,
            engine_name=engine,
            voice_id=voice_id or None,
            ref_text=ref_text,
            params=params,
            max_chars=chars,
        )
    except JobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JobManager._summary(job)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, chunks: int = 0) -> dict:
    try:
        return manager.get(job_id, include_chunks=bool(chunks))
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict:
    try:
        return manager.cancel(job_id)
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/jobs/{job_id}/resume")
def resume_job(job_id: str) -> dict:
    try:
        return manager.resume(job_id)
    except JobError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str) -> dict:
    manager.delete(job_id)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/audio")
def job_audio(job_id: str, format: str = "mp3") -> FileResponse:
    try:
        job = manager.get(job_id)
    except JobError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if job.get("status") != "done":
        raise HTTPException(status_code=409, detail="Job is not finished")
    job_dir = manager._job_dir(job_id)
    if format == "wav":
        path = job_dir / "audio.wav"
        media = "audio/wav"
    else:
        path = job_dir / "audio.mp3"
        media = "audio/mpeg"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")
    return FileResponse(
        path,
        media_type=media,
        filename=f"{(job.get('name') or job_id).replace('/', '_').replace(chr(92), '_')}.{path.suffix.lstrip('.')}",
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=7860, log_level="info")
