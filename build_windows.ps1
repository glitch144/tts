# TTS Builder — Windows build script (run once on a Windows PC).
#
# Produces a portable folder with an embedded Python runtime, ffmpeg, and the
# XTTS-v2 model, then optionally a one-click installer with Inno Setup.
#
# Usage (normal PowerShell, no admin):
#   Set-ExecutionPolicy -Scope Process Bypass
#   .\build_windows.ps1
#
# Requirements for the BUILDER: Windows 10/11 x64, internet, ~8 GB free,
# Inno Setup 6 for the .exe installer (optional).

param(
  [string]$PythonVersion = "3.11.9",
  [string]$Root = $PSScriptRoot,
  [string]$Dist = "",
  [switch]$SkipModel
)

$ErrorActionPreference = "Stop"
if (-not $Dist) { $Dist = Join-Path $Root "build\TTSBuilder" }
$Root = (Resolve-Path $Root).Path
$Dist = [System.IO.Path]::GetFullPath($Dist)

Write-Host "TTS Builder build"
Write-Host "  source: $Root"
Write-Host "  output: $Dist"

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Warn($text) { Write-Host "WARNING: $text" -ForegroundColor Yellow }

Step "Preparing folders"
if (Test-Path $Dist) { Remove-Item -Recurse -Force $Dist }
foreach ($dir in @("", "runtime", "bin", "models", "assets", "static", "core", "engines")) {
  New-Item -ItemType Directory -Force -Path (Join-Path $Dist $dir) | Out-Null
}

Step "Python $PythonVersion embeddable"
$pyZip = Join-Path $env:TEMP "python-$PythonVersion-embed-amd64.zip"
if (-not (Test-Path $pyZip)) {
  Invoke-WebRequest "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $pyZip
}
Expand-Archive -Path $pyZip -DestinationPath (Join-Path $Dist "runtime") -Force

$pth = Get-ChildItem (Join-Path $Dist "runtime") -Filter "python*._pth" | Select-Object -First 1
$stdlib = Get-ChildItem (Join-Path $Dist "runtime") -Filter "python*.zip" | Select-Object -First 1
if (-not $pth -or -not $stdlib) { throw "Unexpected Python embeddable layout" }
@($stdlib.Name, ".", "Lib\site-packages", "import site") | Set-Content -Path $pth.FullName -Encoding ASCII

$python = Join-Path $Dist "runtime\python.exe"
if (-not (Test-Path $python)) { throw "python.exe not found in runtime" }

Step "pip bootstrap"
$getPip = Join-Path $env:TEMP "ttsbuilder-get-pip.py"
Invoke-WebRequest "https://bootstrap.pypa.io/get-pip.py" -OutFile $getPip
& $python $getPip --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "get-pip failed" }
& $python -m pip install --no-warn-script-location --upgrade pip setuptools wheel
if ($LASTEXITCODE -ne 0) { throw "pip bootstrap failed" }

Step "Python packages (this downloads ~2 GB)"
& $python -m pip install --no-warn-script-location torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE -ne 0) { throw "torch install failed" }
& $python -m pip install --no-warn-script-location -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "base requirements install failed" }
& $python -m pip install --no-warn-script-location pywebview
if ($LASTEXITCODE -ne 0) { Warn "pywebview failed; the app will use the browser fallback." }
& $python -m pip install --no-warn-script-location coqui-tts
if ($LASTEXITCODE -ne 0) { throw "coqui-tts install failed" }

Step "Copying the app"
Copy-Item (Join-Path $Root "app.py") (Join-Path $Dist "app.py") -Force
Copy-Item (Join-Path $Root "desktop.py") (Join-Path $Dist "desktop.py") -Force
Copy-Item (Join-Path $Root "core\*") (Join-Path $Dist "core") -Recurse -Force
Copy-Item (Join-Path $Root "engines\*") (Join-Path $Dist "engines") -Recurse -Force
Copy-Item (Join-Path $Root "static\*") (Join-Path $Dist "static") -Recurse -Force
Copy-Item (Join-Path $Root "assets\*") (Join-Path $Dist "assets") -Recurse -Force
foreach ($file in @("README.md", "README-WINDOWS.md", "requirements.txt", "requirements-desktop.txt")) {
  $src = Join-Path $Root $file
  if (Test-Path $src) { Copy-Item $src (Join-Path $Dist $file) -Force }
}

Step "ffmpeg"
$ffZip = Join-Path $env:TEMP "ffmpeg-release-essentials.zip"
if (-not (Test-Path $ffZip)) {
  Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $ffZip
}
$ffExtract = Join-Path $env:TEMP "ttsbuilder-ffmpeg"
if (Test-Path $ffExtract) { Remove-Item -Recurse -Force $ffExtract }
Expand-Archive -Path $ffZip -DestinationPath $ffExtract -Force
$ffmpeg = Get-ChildItem $ffExtract -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
$ffprobe = Get-ChildItem $ffExtract -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
if (-not $ffmpeg) { throw "ffmpeg.exe not found in the downloaded archive" }
Copy-Item $ffmpeg.FullName (Join-Path $Dist "bin\ffmpeg.exe") -Force
if ($ffprobe) { Copy-Item $ffprobe.FullName (Join-Path $Dist "bin\ffprobe.exe") -Force }

Step "XTTS-v2 model"
if ($SkipModel) {
  Warn "Skipping model download; the first job will download it (needs internet)."
} else {
  $env:TTS_HOME = Join-Path $Dist "models"
  try {
    & $python -c "from TTS.api import TTS; TTS('tts_models/multilingual/multi-dataset/xtts_v2')"
    if ($LASTEXITCODE -ne 0) { throw "model download command failed" }
    if (-not (Get-ChildItem (Join-Path $Dist "models") -Recurse -File | Select-Object -First 1)) {
      Warn "Model folder looks empty; the first job will download the model."
    }
  } catch {
    Warn "Model pre-download failed: $($_.Exception.Message)"
    Warn "The app will try to download it on first use."
  }
}

Step "Launcher"
@"
@echo off
cd /d "%~dp0"
start "" "%~dp0runtime\pythonw.exe" "%~dp0desktop.py"
"@ | Set-Content (Join-Path $Dist "TTS Builder.bat") -Encoding ASCII

if (Test-Path (Join-Path $Root "INSTALL.txt")) {
  Copy-Item (Join-Path $Root "INSTALL.txt") (Join-Path $Dist "INSTALL.txt") -Force
}

Step "Portable zip"
$outDir = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$zip = Join-Path $outDir "TTSBuilder-Portable.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
tar.exe -a -c -f $zip -C $Dist .
if ($LASTEXITCODE -ne 0) { Warn "tar zip failed; use 7-Zip to zip $Dist manually." }
else { Write-Host "  $zip" }

Step "Inno Setup installer (optional)"
$iscc = @(
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
  "C:\Program Files\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
  & $iscc (Join-Path $Root "installer.iss")
  if ($LASTEXITCODE -eq 0) {
    Write-Host "  $outDir\TTSBuilder-Setup.exe"
  } else {
    Warn "Inno Setup failed; the portable zip still works."
  }
} else {
  Warn "Inno Setup 6 not found. Install it to build the one-click Setup.exe,"
  Warn "or ship the portable folder/zip (run 'TTS Builder.bat')."
}

Write-Host "`nDone."
Write-Host "Portable folder: $Dist"
Write-Host "End-user install: run TTSBuilder-Setup.exe, or extract the portable zip and double-click 'TTS Builder.bat'."
