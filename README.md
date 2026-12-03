# TTS Builder (local)

A system-level batch TTS app with voice cloning. No browser extension, no Google
Docs capture.

```
text (paste / .docx / .txt)
  → clean + chunk
  → local clone TTS (XTTS-v2, optional F5-TTS)
  → per-chunk WAVs (resumable)
  → ffmpeg concat + loudness normalize
  → audio.wav + audio.mp3
```

## For the person using it

Install `TTSBuilder-Setup.exe` (built once; see below), double-click **TTS Builder
TTS**, record a 10-second voice sample, paste text, generate, save the MP3. See
**[README-WINDOWS.md](README-WINDOWS.md)**.

No Python, terminal, ffmpeg setup, or model download.

## For the builder

The one-click Windows installer must be built on Windows:

- **[README-BUILD.md](README-BUILD.md)** — build script, Inno Setup, portable
  zip, model/ffmpeg bundling.
- `build_windows.ps1` → `build\TTSBuilder` + `dist\TTSBuilder-Setup.exe`
  (if Inno Setup 6 is installed).
- `installer.iss` — Inno Setup definition.

Developer run:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-desktop.txt
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install coqui-tts        :: XTTS-v2 (easy clone, no transcript)
:: or
pip install f5-tts           :: F5-TTS (better quality, needs reference transcript)
python desktop.py            :: native window
:: or
python app.py                :: browser at http://127.0.0.1:7860
```

## Engines

| Engine | Clone | Ref transcript | Notes |
|---|---|---|---|
| XTTS-v2 | yes | no | Easiest; CPML non-commercial |
| F5-TTS | yes | **yes** | Better quality; harder install |
| dummy | no | no | Sine tones; test the pipeline/UI |

The app loads one engine at a time to fit 16 GB. The Intel NPU is not used by
the clone models; they run on CPU. Batch mode makes that acceptable.

## Output

```
outputs/<job-id>/
  audio.wav
  audio.mp3
  chunks/00000.wav …
  job.json
```

Jobs are resumable: chunk files are skipped on restart. Closing the window stops
the app; reopen it and queued jobs resume.

## Tests

```bash
cd local-tts
python3 -m unittest discover -s tests -v
```

The dummy pipeline test exercises chunking, the background worker, ffmpeg
concat/loudness/MP3, and job manifests without any model weights.
