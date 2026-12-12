"""Jalankan `api/index.py` sebagai server HTTP sungguhan untuk pengujian.

Handler Vercel berupa `BaseHTTPRequestHandler`, jadi ia bisa dilayani
`http.server` tanpa Vercel. Ini memungkinkan pemeriksaan yang tidak bisa
dilakukan dengan memanggil method langsung — terutama metode HTTP seperti HEAD
yang perilakunya ditentukan oleh lapisan protokol, bukan oleh fungsi Python.
"""
from __future__ import annotations

import contextlib
import http.client
import threading
from http.server import HTTPServer
from pathlib import Path
from typing import Iterator

REPO = Path(__file__).resolve().parents[3]
API = REPO / "api"


def _import_handler():
    import sys

    for path in (API / "_lib" / "engine", API / "_lib", API):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    import index  # noqa: WPS433

    return index.handler


@contextlib.contextmanager
def running_api() -> Iterator[int]:
    """Jalankan handler di port acak; hasilkan nomor port."""
    handler_cls = _import_handler()
    server = HTTPServer(("127.0.0.1", 0), handler_cls)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(port: int, method: str, path: str) -> tuple[int, dict[str, str], bytes]:
    """Kirim satu permintaan; kembalikan (status, header, body)."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request(method, path)
        resp = conn.getresponse()
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, headers, body
    finally:
        conn.close()
