"""Titik masuk untuk Erata.exe: menjalankan server lokal lalu membuka browser."""
from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from server import app

HOST = "127.0.0.1"
PREFERRED_PORT = 8000


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, port)) != 0


def _pick_port() -> int:
    if _port_free(PREFERRED_PORT):
        return PREFERRED_PORT
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def main() -> None:
    port = _pick_port()
    url = f"http://{HOST}:{port}"
    server = uvicorn.Server(
        uvicorn.Config(app, host=HOST, port=port, log_level="warning", log_config=None)
    )

    def open_when_ready() -> None:
        for _ in range(100):
            if server.started:
                webbrowser.open(url)
                return
            time.sleep(0.1)

    threading.Thread(target=open_when_ready, daemon=True).start()
    print(f"Erata berjalan di {url}")
    print("Biarkan jendela ini terbuka selama memakai Erata. Tutup jendela ini untuk berhenti.")
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
