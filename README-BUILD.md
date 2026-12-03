# TTS Builder — builder guide

This is the **technical** guide. The person using the app should read
[README-WINDOWS.md](README-WINDOWS.md); they only run `TTSBuilder-Setup.exe`.

The Windows installer must be built on a **Windows 10/11 x64** machine. It
cannot be cross-compiled from Linux/macOS.

---

## What the build produces

```
build\TTSBuilder\
  runtime\python.exe      embedded Python 3.11 + packages
  bin\ffmpeg.exe          portable ffmpeg
  models\                 XTTS-v2 weights
  app.py, desktop.py, core\, engines\, static\
  TTS Builder.bat           portable launcher

dist\TTSBuilder-Portable.zip
dist\TTSBuilder-Setup.exe   (if Inno Setup 6 is installed)
```

The end user runs the Setup, gets a desktop icon, and never sees Python or a
terminal.

---

## Build prerequisites

- Windows 10/11 x64, 16 GB RAM, ~10 GB free disk.
- Internet (downloads Python embeddable, torch, ffmpeg, XTTS model).
- PowerShell 5+.
- Optional: **Inno Setup 6** for the one-click `.exe` installer.
  https://jrsoftware.org/isdl.php

---

## Build

From the `local-tts` folder in PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\build_windows.ps1
```

This downloads and assembles everything. It can take 20–60 minutes depending on
the connection/speed. The XTTS-v2 model is ~1.8 GB and is included in the
installer.

If Inno Setup 6 is installed, the script also produces
`dist\TTSBuilder-Setup.exe`. Otherwise use the portable zip:

```
dist\TTSBuilder-Portable.zip
```

Extract it, double-click `TTS Builder.bat`; no Python install.

To skip the model download during the build:

```powershell
.\build_windows.ps1 -SkipModel
```

The app will download the model on the first job (needs internet), so only do
this if you want a smaller initial build.

---

## What the script does

1. Downloads the **Python 3.11 embeddable** zip and enables
   `Lib\site-packages` + `import site`.
2. Bootstraps pip and installs:
   - `torch`/`torchaudio` CPU wheels,
   - FastAPI/uvicorn/python-docx/python-multipart,
   - `pywebview` (native window; Edge WebView2),
   - `coqui-tts` (XTTS-v2).
3. Copies the app (`app.py`, `core`, `engines`, `static`, `desktop.py`).
4. Downloads a portable **ffmpeg** into `bin\`.
5. Pre-downloads the **XTTS-v2** model into `models\` with `TTS_HOME`.
6. Creates `TTS Builder.bat`, zips the folder, and runs Inno Setup if present.

`desktop.py` sets `TTS_HOME=<app>\models` and prepends `<app>\bin` to `PATH`
before starting the server, so the portable app is self-contained.

---

## Manual / developer setup (no installer)

For development only:

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-desktop.txt
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install coqui-tts
python desktop.py        :: native window
:: or
python app.py            :: browser at http://127.0.0.1:7860
```

The **dummy** engine needs no model. Use it to test the UI and ffmpeg pipeline
before downloading a model.

### F5-TTS (optional, higher quality)

F5 is not included in the simple installer. For advanced use:

```bat
pip install f5-tts
```

F5 needs the **exact transcript** of the reference clip. The UI shows a
transcript field for F5. The simple/non-technical build uses XTTS-v2 because it
needs no transcript.

---

## Non-technical experience

End user:

1. Run `TTSBuilder-Setup.exe` → Next → Install.
2. Double-click **TTS Builder**.
3. Paste text.
4. Click **Record a 10-second voice sample** and read one sentence.
5. **Start batch job**.
6. **Preview** / **Download MP3**.

No Python, no ffmpeg setup, no model download, no localhost URL, no extension.

---

## WebView2 / fallback

The native window uses Edge WebView2 (included with Windows 11; usually present
on Windows 10). If it is missing, `desktop.py` falls back to the default browser
at the local URL. For a guaranteed native window, install the WebView2 Runtime
from Microsoft and rebuild.

---

## Troubleshooting the build

| Problem | Fix |
|---|---|
| PowerShell blocks the script | `Set-ExecutionPolicy -Scope Process Bypass` |
| pip cannot find packages | Check internet/proxy; retry. |
| torch is huge/slow | CPU wheel index is slow; use a mirror or a faster connection. |
| coqui-tts install fails | Try Python 3.11 and a clean build folder; see the coqui-tts docs. |
| Model download fails | Re-run `.\build_windows.ps1`; or use `-SkipModel` and let the app download on first job. |
| Inno Setup not found | Install Inno Setup 6, or ship the portable zip. |
| Installer too large / Inno fails | Ship the portable zip; Inno 6 handles large setups but needs disk. |
| `tar.exe` missing | Zip `build\TTSBuilder` with 7-Zip manually. |
| App window blank | Install WebView2 Runtime, or use the browser fallback. |

---

## Licenses

- XTTS-v2 weights: Coqui Public Model License — **non-commercial**.
- F5-TTS: check the model card for the weights; code MIT.
- Clone only voices you have permission to use.
