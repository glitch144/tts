"""Desktop launcher: starts the local server in a child process and opens a
native window (pywebview / Edge WebView2). Falls back to the default browser.

No terminal is shown when launched with pythonw.exe.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
BASE = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent

# Make the portable bundle self-contained before importing app/engines.
os.environ.setdefault("TTS_HOME", str(BASE / "models"))
os.environ["PATH"] = str(BASE / "bin") + os.pathsep + os.environ.get("PATH", "")


def alert(message: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, message, "TTS Builder", 0x10)
    except Exception:
        print(message, file=sys.stderr)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_health(port: int, timeout: float = 180.0) -> None:
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as res:
                if res.status == 200:
                    return
        except Exception as exc:  # server starting
            last = exc
            time.sleep(0.25)
    raise RuntimeError(f"TTS Builder did not start: {last}")


def serve(port: int) -> None:
    import uvicorn

    from app import app

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def spawn_server(port: int) -> subprocess.Popen:
    cmd = [sys.executable]
    if not FROZEN:
        cmd.append(str(Path(__file__).resolve()))
    cmd += ["--serve", "--port", str(port)]
    return subprocess.Popen(cmd, cwd=str(BASE))


def run_desktop() -> None:
    port = free_port()
    child = spawn_server(port)
    url = f"http://127.0.0.1:{port}"
    try:
        wait_health(port)
        try:
            import webview

            webview.create_window(
                "TTS Builder",
                url,
                width=1180,
                height=880,
                min_size=(920, 680),
            )
            webview.start()
        except Exception as exc:
            # WebView2/pywebview unavailable: use the normal browser and keep
            # the server alive until this process is closed.
            webbrowser.open(url)
            print(f"TTS Builder is running at {url} ({exc})", file=sys.stderr)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
    except Exception as exc:
        child.terminate()
        alert(str(exc))
        raise
    finally:
        try:
            child.terminate()
            child.wait(timeout=10)
        except Exception:
            pass


def main() -> None:
    if "--serve" in sys.argv:
        port = 7860
        if "--port" in sys.argv:
            try:
                port = int(sys.argv[sys.argv.index("--port") + 1])
            except Exception:
                pass
        serve(port)
        return
    run_desktop()


if __name__ == "__main__":
    main()
