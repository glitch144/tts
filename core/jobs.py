"""Batch job manager: chunk text, synthesize sequentially, resume from disk."""

from __future__ import annotations

import copy
import json
import queue
import shutil
import threading
import time
import uuid
from pathlib import Path

from core.audio import AudioError, concat_chunks, wav_duration
from core.chunker import chunk_text, normalize_text
from core.voices import VoiceError, VoiceStore
from engines import DEFAULT_ENGINE, ENGINE_CLASSES, EngineRegistry


class JobError(RuntimeError):
    pass


class JobManager:
    def __init__(self, outputs_root: str | Path, voices_root: str | Path) -> None:
        self.root = Path(outputs_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.voices = VoiceStore(voices_root)
        self.registry = EngineRegistry()

        self._jobs: dict[str, dict] = {}
        self._lock = threading.RLock()
        self._cancel: set[str] = set()
        self._queue: queue.Queue[str] = queue.Queue()
        self._worker = threading.Thread(target=self._run, name="tts-worker", daemon=True)
        self._load_existing()
        self._worker.start()

    # ------------------------------------------------------------- persistence
    def _job_dir(self, job_id: str) -> Path:
        return self.root / job_id

    def _save(self, job: dict) -> None:
        job_dir = self._job_dir(job["id"])
        job_dir.mkdir(parents=True, exist_ok=True)
        tmp = job_dir / "job.json.tmp"
        data = copy.deepcopy(job)
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(job_dir / "job.json")

    def _load_existing(self) -> None:
        for job_file in sorted(self.root.glob("*/job.json")):
            try:
                job = json.loads(job_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not job.get("id"):
                continue
            self._jobs[job["id"]] = job
            if job.get("status") in ("running", "queued", "cancelling"):
                job["status"] = "queued"
                job["stage"] = "queued"
                self._queue.put(job["id"])

    # ----------------------------------------------------------------- create
    def create(
        self,
        name: str,
        text: str,
        engine_name: str = DEFAULT_ENGINE,
        voice_id: str | None = None,
        ref_text: str = "",
        params: dict | None = None,
        max_chars: int = 320,
    ) -> dict:
        text = normalize_text(text)
        if not text:
            raise JobError("No text to synthesize")
        if len(text) > 2_000_000:
            raise JobError("Text is too long (2,000,000 characters max)")

        if engine_name not in ENGINE_CLASSES:
            raise JobError(f"Unknown engine: {engine_name}")
        engine_info = ENGINE_CLASSES[engine_name].info

        voice = self.voices.get(voice_id)
        if engine_name != "dummy" and not voice:
            raise JobError("Pick a reference voice (upload a 6–20 s WAV first)")
        if engine_info.needs_ref_text:
            ref_text = (ref_text or (voice or {}).get("ref_text") or "").strip()
            if not ref_text:
                raise JobError(
                    f"{engine_info.label} needs the transcript of the reference clip. "
                    "Fill the Reference transcript field or use XTTS."
                )

        chunks = chunk_text(text, max_chars=max_chars)
        if not chunks:
            raise JobError("No usable chunks after parsing the text")

        job_id = uuid.uuid4().hex[:12]
        job_dir = self._job_dir(job_id)
        (job_dir / "chunks").mkdir(parents=True, exist_ok=True)

        job = {
            "id": job_id,
            "name": (name or "Untitled").strip()[:120],
            "engine": engine_name,
            "voice_id": voice_id or "",
            "ref_text": ref_text,
            "params": params or {},
            "status": "queued",
            "stage": "queued",
            "created": time.time(),
            "started": None,
            "finished": None,
            "error": None,
            "total": len(chunks),
            "done": 0,
            "current": None,
            "duration": 0,
            "output_wav": "",
            "output_mp3": "",
            "text_length": len(text),
            "text": text,
            "chunks": [
                {
                    "index": c.index,
                    "text": c.text,
                    "paragraph": c.paragraph,
                    "pause_after": c.pause_after,
                    "status": "pending",
                    "file": "",
                    "seconds": 0,
                }
                for c in chunks
            ],
        }
        with self._lock:
            self._jobs[job_id] = job
            self._save(job)
        self._queue.put(job_id)
        return copy.deepcopy(job)

    # ------------------------------------------------------------------- view
    @staticmethod
    def _summary(job: dict) -> dict:
        elapsed = 0.0
        if job.get("started"):
            end = job.get("finished") or time.time()
            elapsed = max(0.0, end - job["started"])
        done = job.get("done", 0)
        total = job.get("total", 0)
        eta = None
        if job.get("status") in ("running", "queued") and done > 0 and elapsed > 0:
            eta = (elapsed / done) * max(0, total - done)
        return {
            "id": job["id"],
            "name": job.get("name"),
            "engine": job.get("engine"),
            "voice_id": job.get("voice_id"),
            "status": job.get("status"),
            "stage": job.get("stage"),
            "created": job.get("created"),
            "started": job.get("started"),
            "finished": job.get("finished"),
            "error": job.get("error"),
            "total": total,
            "done": done,
            "current": job.get("current"),
            "duration": job.get("duration", 0),
            "text_length": job.get("text_length", 0),
            "elapsed": round(elapsed, 1),
            "eta": round(eta, 1) if eta is not None else None,
            "output_mp3": job.get("output_mp3", ""),
            "output_wav": job.get("output_wav", ""),
        }

    def list(self) -> list[dict]:
        with self._lock:
            jobs = [self._summary(j) for j in self._jobs.values()]
        return sorted(jobs, key=lambda j: j.get("created") or 0, reverse=True)

    def get(self, job_id: str, include_chunks: bool = False) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                raise JobError("Job not found")
            out = self._summary(job)
            if include_chunks:
                out["chunks"] = [
                    {
                        "index": c["index"],
                        "status": c["status"],
                        "seconds": c.get("seconds", 0),
                        "chars": len(c.get("text", "")),
                    }
                    for c in job.get("chunks", [])
                ]
                out["ref_text"] = job.get("ref_text", "")
                out["params"] = job.get("params", {})
            return out

    # ---------------------------------------------------------------- control
    def cancel(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                raise JobError("Job not found")
            self._cancel.add(job_id)
            if job["status"] in ("queued",):
                job["status"] = "cancelled"
                job["stage"] = "cancelled"
                job["finished"] = time.time()
                self._save(job)
            elif job["status"] == "running":
                job["status"] = "cancelling"
                job["stage"] = "cancelling"
                self._save(job)
            return self._summary(job)

    def resume(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                raise JobError("Job not found")
            if job["status"] == "running":
                raise JobError("Job is already running")
            self._cancel.discard(job_id)
            for chunk in job.get("chunks", []):
                if chunk.get("status") == "failed":
                    chunk["status"] = "pending"
            job["status"] = "queued"
            job["stage"] = "queued"
            job["error"] = None
            job["finished"] = None
            self._save(job)
        self._queue.put(job_id)
        return self._summary(job)

    def delete(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job["status"] in ("running", "queued"):
                self._cancel.add(job_id)
            self._jobs.pop(job_id, None)
        job_dir = self._job_dir(job_id)
        shutil.rmtree(job_dir, ignore_errors=True)

    # ------------------------------------------------------------------ worker
    def _run(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                self._process(job_id)
            except Exception as exc:  # never kill the worker
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job:
                        job["status"] = "failed"
                        job["stage"] = "failed"
                        job["error"] = str(exc)
                        job["finished"] = time.time()
                        self._save(job)
            finally:
                self._queue.task_done()

    def _process(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] == "done":
                return
            if job_id in self._cancel:
                job["status"] = "cancelled"
                job["stage"] = "cancelled"
                job["finished"] = time.time()
                self._save(job)
                return
            job["status"] = "running"
            job["stage"] = "loading"
            job["started"] = job.get("started") or time.time()
            job["finished"] = None
            job["error"] = None
            job["done"] = sum(1 for c in job["chunks"] if c["status"] == "done")
            self._save(job)
            snapshot = copy.deepcopy(job)

        engine_name = snapshot["engine"]
        params = snapshot.get("params") or {}
        voice = self.voices.get(snapshot.get("voice_id"))
        ref_path = self.voices.path(voice["id"]) if voice else Path("")
        ref_text = snapshot.get("ref_text") or (voice or {}).get("ref_text", "")
        job_dir = self._job_dir(job_id)

        # Model load can take minutes; surface it in the UI.
        engine = self.registry.get(engine_name, params)

        for chunk in snapshot["chunks"]:
            with self._lock:
                live = self._jobs.get(job_id)
                if not live:
                    return
                if job_id in self._cancel or live["status"] in ("cancelled", "cancelling"):
                    live["status"] = "cancelled"
                    live["stage"] = "cancelled"
                    live["finished"] = time.time()
                    self._save(live)
                    return

            index = chunk["index"]
            out_path = job_dir / "chunks" / f"{index:05d}.wav"
            rel = f"chunks/{out_path.name}"

            if out_path.exists() and out_path.stat().st_size > 100:
                seconds = wav_duration(out_path)
                with self._lock:
                    live = self._jobs[job_id]
                    c = live["chunks"][index]
                    if c["status"] != "done":
                        c["status"] = "done"
                        c["file"] = rel
                        c["seconds"] = round(seconds, 2)
                        live["done"] = sum(1 for x in live["chunks"] if x["status"] == "done")
                    live["stage"] = "synthesizing"
                    live["current"] = index
                    self._save(live)
                continue

            with self._lock:
                live = self._jobs[job_id]
                live["stage"] = "synthesizing"
                live["current"] = index
                self._save(live)

            tmp_path = out_path.with_suffix(".tmp.wav")
            try:
                engine.synthesize(
                    chunk["text"],
                    ref_path,
                    ref_text,
                    params,
                    tmp_path,
                )
                if not tmp_path.exists() or tmp_path.stat().st_size < 100:
                    raise AudioError("Engine produced no audio")
                tmp_path.replace(out_path)
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                with self._lock:
                    live = self._jobs[job_id]
                    c = live["chunks"][index]
                    c["status"] = "failed"
                    c["error"] = str(exc)
                    live["status"] = "failed"
                    live["stage"] = "failed"
                    live["error"] = f"Chunk {index + 1}: {exc}"
                    live["finished"] = time.time()
                    self._save(live)
                raise

            seconds = wav_duration(out_path)
            with self._lock:
                live = self._jobs[job_id]
                c = live["chunks"][index]
                c["status"] = "done"
                c["file"] = rel
                c["seconds"] = round(seconds, 2)
                live["done"] = sum(1 for x in live["chunks"] if x["status"] == "done")
                self._save(live)

        with self._lock:
            live = self._jobs.get(job_id)
            if not live:
                return
            live["stage"] = "assembling"
            self._save(live)

        chunk_files = []
        pauses = []
        with self._lock:
            live = self._jobs.get(job_id)
            if not live:
                return
            ordered = sorted(live["chunks"], key=lambda c: c["index"])
            for chunk in ordered:
                if not chunk.get("file"):
                    continue
                path = job_dir / chunk["file"]
                if path.exists():
                    chunk_files.append(path)
                    pauses.append(float(chunk.get("pause_after") or 0))
        if not chunk_files:
            raise AudioError("No completed chunks to assemble")

        out_wav = job_dir / "audio.wav"
        wav_path, mp3_path = concat_chunks(chunk_files, pauses, out_wav, job_dir)
        duration = wav_duration(wav_path)

        with self._lock:
            live = self._jobs.get(job_id)
            if not live:
                return
            live["status"] = "done"
            live["stage"] = "done"
            live["finished"] = time.time()
            live["duration"] = round(duration, 2)
            live["output_wav"] = "audio.wav"
            live["output_mp3"] = mp3_path.name
            live["error"] = None
            self._save(live)
