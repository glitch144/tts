# Build TTS Builder with GitHub Actions (free Windows runner)

This folder is ready to upload to a GitHub repository. No Windows PC or VM is
needed; GitHub runs the Windows build.

## 1. Create a GitHub repo

Use a **public** repository (free Actions/release assets; the source contains no
personal data). Name it e.g. `tts-builder-build`.

## 2. Upload this folder

Upload the **contents** of this folder to the repo root, including `.github` and
`build_windows.ps1`.

```bash
git init
git add .
git commit -m "TTS Builder"
git branch -M main
git remote add origin https://github.com/<you>/tts-builder-build.git
git push -u origin main
```

## 3. Run the build

Repo → **Actions** → **Build TTS Builder for Windows** → **Run workflow**.
Takes roughly 20–60 minutes.

## 4. Download the installer

**Releases** → `TTS Builder build N` → download `TTSBuilder-Setup.exe`.

Or: Actions → the run → **Artifacts** → `TTSBuilder-windows`.

## 5. Install on the target PC

Copy `TTSBuilder-Setup.exe`, run it, click Next/Install. A desktop icon appears.
The first batch job downloads the XTTS model (~1.8 GB), then generation starts.

## Notes

- The workflow uses `-SkipModel` so the installer stays under GitHub's per-file
  limit. The model downloads on first use; the app shows a notice.
- To bundle the model, build on a Windows PC with `build_windows.ps1` (without
  `-SkipModel`) or use a cloud Windows VM.
- Delete the repo after downloading the installer if you want it temporary.
- XTTS-v2 weights are non-commercial; only clone voices you have permission to use.
