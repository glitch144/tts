# TTS Builder — using the app

This is the **end-user** guide. You do not need Python, a terminal, or the
browser extension.

## Install (one time)

1. Copy `TTSBuilder-Setup.exe` to the PC.
2. Double-click it, click **Next / Install**. It installs into your user folder
   (no admin password).
3. A **TTS Builder** icon appears on the Desktop and in the Start menu.
4. Double-click the icon. A window opens; the first launch takes a few seconds.

The installer already contains everything: Python, ffmpeg, and (in local builds)
the voice model. No downloads on first use.

> If your installer came from the free **GitHub Actions** build, it skips the
> 1.8 GB model to fit GitHub's size limit. In that case the first **Start batch
> job** downloads the model once; keep the app open and connected for 10–20
> minutes. The app shows a notice.

> If you received a **portable zip** instead: extract it anywhere, then
> double-click **TTS Builder.bat**.

## Make an audio file

1. **Paste the text** into the big box, or click **Upload .txt / .docx**
   (Google Docs → File → Download → Microsoft Word/Plain text).
2. **Record a voice sample**:
   - Click **Record a 10-second voice sample**.
   - Read one sentence naturally, then wait for it to stop.
   - The sample is saved as **My voice**.
   - Or use **Add a reference voice** to upload an existing WAV/MP3.
3. Give the job a name (optional).
4. Click **Start batch job**.
5. Watch the progress. Long text can take a while; you can minimize the window.
6. When it says **done**, click **Preview** to listen, or **Download MP3**.

The audio is also saved here:

```
C:\Users\<you>\AppData\Local\TTS Builder\outputs\<job>\audio.mp3
```

The app can stay open; closing the window stops it. Reopen it any time — jobs
that were cut off resume from their chunks.

## Tips

- Use a **quiet room** and a **6–20 second** voice sample, one speaker only.
- The text language must match the Language dropdown.
- 16 GB RAM: close other heavy apps (games, Teams, many Chrome tabs) during a
  long job.
- The voice model is for personal use. Only clone voices you have permission to
  use.
- If the window does not open, the app falls back to your normal browser at
  `http://127.0.0.1:...`; check the icons/taskbar.

## Troubleshooting

| Problem | What to do |
|---|---|
| Nothing happens when I double-click | Wait 10–20 seconds; check the taskbar. Try the Start-menu shortcut. |
| “Microphone permission denied” | Allow the microphone in the prompt; or upload a WAV/MP3 instead. |
| “ffmpeg not found” | The installer may be incomplete; reinstall. |
| “Engine not installed” | Use the installed **XTTS-v2** engine (the simple build includes it). |
| Job says failed | Open the job card; the error is shown. Try a shorter text or restart the app. |
| Out of memory / very slow | Close other apps; split the document into smaller jobs. |
| App window blank | Close and reopen; Windows 11 includes WebView2. |

## For the builder

The technical build steps (Python, ffmpeg, model, Inno Setup) are in
**[README-BUILD.md](README-BUILD.md)**. The person using the app only needs the
`TTSBuilder-Setup.exe` produced there.
