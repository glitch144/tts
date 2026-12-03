@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo No .venv found. Create it first:
  echo   py -3.11 -m venv .venv
  echo   .venv\Scripts\activate
  echo   pip install -r requirements-desktop.txt
  echo   pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
  echo   pip install coqui-tts
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0desktop.py"
