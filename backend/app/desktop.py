"""Desktop entry point (M14, SPEC §5.7): the API and the built frontend in a native window.

Used by the packaged macOS app; from source: `uv run --group package python -m app.desktop`.
"""

import multiprocessing
import os
import socket
import sys
import threading
import time
from pathlib import Path

HOST = "127.0.0.1"  # same loopback-only rule as `python -m app`
PREFERRED_PORT = int(os.environ.get("DIAGRAMMA_PORT", "8787"))
STARTUP_TIMEOUT_S = 20.0


def _free_port() -> int:
    """The usual port if free (stable URL), else any free one: the app can run beside `run.sh`."""
    for port in (PREFERRED_PORT, 0):
        with socket.socket() as sock:
            try:
                sock.bind((HOST, port))
            except OSError:
                continue
            return int(sock.getsockname()[1])
    raise RuntimeError("no free local port")


def _use_bundled_frontend() -> None:
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle and "DIAGRAMMA_FRONTEND_DIST" not in os.environ:
        os.environ["DIAGRAMMA_FRONTEND_DIST"] = str(Path(bundle) / "frontend_dist")


def main() -> None:
    _use_bundled_frontend()
    import uvicorn
    import webview

    from app.main import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise SystemExit("Diagramma: the local server did not start")
        time.sleep(0.05)

    def shutdown() -> None:
        # Quitting from the Dock or Cmd+Q ends the process soon after, so stop the children first.
        for child in multiprocessing.active_children():  # job workers and their manager
            child.terminate()
        server.should_exit = True

    window = webview.create_window("Diagramma", f"http://{HOST}:{port}", width=1440, height=900)
    window.events.closed += shutdown  # Cmd+Q skips code after webview.start()
    webview.start()


if __name__ == "__main__":
    # Needed in a frozen app: the job pool starts workers with "spawn", which re-runs this binary.
    multiprocessing.freeze_support()
    main()
