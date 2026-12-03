"""ffmpeg helpers: voice normalization, chunk assembly, loudness, MP3."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

FFMPEG = os.environ.get("TTSBUILDER_FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("TTSBUILDER_FFPROBE", "ffprobe")
SAMPLE_RATE = 24000


class AudioError(RuntimeError):
    pass


def ffmpeg_path() -> str | None:
    return shutil.which(FFMPEG)


def _run(args: list[str], cwd: Path | None = None) -> None:
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except FileNotFoundError as exc:
        raise AudioError(
            f"ffmpeg not found ({FFMPEG}). Install ffmpeg and put it on PATH, "
            "or set TTSBUILDER_FFMPEG."
        ) from exc
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace")[-1200:]
        raise AudioError(f"ffmpeg failed: {' '.join(args[:6])}…\n{tail}")


def wav_duration(path: str | Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / float(wf.getframerate() or SAMPLE_RATE)
    except Exception:
        return 0.0


def normalize_reference(src: str | Path, dst: str | Path, max_seconds: float = 30.0) -> float:
    """Convert any browser audio to mono 24 kHz PCM WAV, capped at max_seconds."""
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(src),
            "-t", str(max_seconds),
            "-ac", "1", "-ar", str(SAMPLE_RATE),
            "-c:a", "pcm_s16le",
            str(dst),
        ]
    )
    return wav_duration(dst)


def make_silence(dst: str | Path, seconds: float, sample_rate: int = SAMPLE_RATE) -> None:
    _run(
        [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i",
            f"anullsrc=r={sample_rate}:cl=mono",
            "-t", f"{max(0.01, seconds):.3f}",
            "-c:a", "pcm_s16le",
            str(dst),
        ]
    )


def _concat_entry(path: Path) -> str:
    # ffmpeg concat demuxer quoting; our job paths never contain quotes.
    safe = path.as_posix().replace("'", "'\\''")
    return f"file '{safe}'"


def concat_chunks(
    chunk_files: list[Path],
    pauses: list[float],
    out_wav: str | Path,
    work_dir: str | Path,
    sample_rate: int = SAMPLE_RATE,
    loudnorm: bool = True,
) -> tuple[Path, Path]:
    """Concatenate chunk WAVs (with pauses), normalize loudness, write MP3.

    Returns (wav_path, mp3_path).
    """
    if not chunk_files:
        raise AudioError("No audio chunks to concatenate")

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_wav = Path(out_wav)

    silence_dir = Path(tempfile.mkdtemp(prefix="ttsbuilder-sil-", dir=str(work_dir)))
    silence_cache: dict[float, Path] = {}
    lines: list[str] = []

    for index, chunk in enumerate(chunk_files):
        lines.append(_concat_entry(Path(chunk)))
        pause = float(pauses[index]) if index < len(pauses) else 0.0
        if index < len(chunk_files) - 1 and pause > 0.01:
            key = round(pause, 2)
            silence = silence_cache.get(key)
            if silence is None:
                silence = silence_dir / f"silence-{key}.wav"
                make_silence(silence, key, sample_rate)
                silence_cache[key] = silence
            lines.append(_concat_entry(silence))

    list_path = work_dir / "concat.txt"
    list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    raw_wav = work_dir / "audio-raw.wav"
    _run(
        [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(list_path),
            "-ar", str(sample_rate), "-ac", "1", "-c:a", "pcm_s16le",
            str(raw_wav),
        ]
    )

    if loudnorm:
        _run(
            [
                FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_wav),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", str(sample_rate), "-ac", "1", "-c:a", "pcm_s16le",
                str(out_wav),
            ]
        )
        raw_wav.unlink(missing_ok=True)
    else:
        raw_wav.replace(out_wav)

    mp3_path = out_wav.with_suffix(".mp3")
    _run(
        [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(out_wav),
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", str(sample_rate), "-ac", "1",
            str(mp3_path),
        ]
    )

    shutil.rmtree(silence_dir, ignore_errors=True)
    list_path.unlink(missing_ok=True)
    return out_wav, mp3_path
