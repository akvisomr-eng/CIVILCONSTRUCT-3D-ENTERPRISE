"""Perilaku protokol HTTP handler serverless, diuji lewat soket sungguhan.

Regresi nyata di produksi: `curl -I` (metode HEAD) dibalas
`501 Not Implemented` dengan body **HTML**, karena `BaseHTTPRequestHandler`
hanya melayani metode yang punya `do_<METHOD>`.

Dampaknya bukan kosmetik: monitoring, health check uptime, dan pemeriksaan
header cache semuanya memakai HEAD. Selama 501, satu-satunya cara memeriksa
`X-Vercel-Cache` adalah menebak.

Tes ini sengaja tidak memanggil `handler.do_HEAD` langsung, melainkan mengirim
permintaan HTTP nyata — karena yang menentukan hasil adalah lapisan protokol,
bukan fungsi Python-nya.
"""
from __future__ import annotations

import json

import pytest

from api_server_harness import running_api, request


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


def test_head_is_answered_not_501(port):
    status, _, _ = request(port, "HEAD", "/api/health")
    assert status != 501, "HEAD harus dilayani, bukan 501 Not Implemented"
    assert status == 200


def test_head_carries_no_body(port):
    _, _, body = request(port, "HEAD", "/api/health")
    assert body == b"", f"HEAD tidak boleh punya body, diterima {len(body)} byte"


def test_head_reports_same_content_length_as_headers(port):
    status, headers, body = request(port, "HEAD", "/api/health")
    assert status == 200
    declared = int(headers["content-length"])
    assert declared > 0
    _, get_headers, get_body = request(port, "GET", "/api/health")
    assert declared == len(get_body), "Content-Length pada HEAD harus sama dengan body GET"
    assert headers["content-type"] == get_headers["content-type"]


def test_head_is_json_content_type_not_html(port):
    _, headers, _ = request(port, "HEAD", "/api/health")
    assert headers["content-type"].startswith("application/json")
    assert "html" not in headers["content-type"].lower()


def test_head_exposes_cache_control_for_probing(port):
    """Inilah gunanya HEAD: memeriksa kebijakan cache tanpa mengunduh body."""
    _, headers, _ = request(port, "HEAD", "/api/projects")
    cc = headers.get("cache-control", "")
    assert "no-store" in cc, f"HEAD harus memperlihatkan Cache-Control, dapat {cc!r}"


def test_unknown_route_is_json_404_not_html(port):
    status, headers, body = request(port, "GET", "/api/tidak-ada")
    assert status == 404
    assert headers["content-type"].startswith("application/json")
    assert json.loads(body)["detail"]


def test_cors_advertises_head(port):
    _, headers, _ = request(port, "OPTIONS", "/api/health")
    allow = headers.get("access-control-allow-methods", "")
    assert "HEAD" in allow, f"HEAD harus diiklankan di CORS, dapat {allow!r}"
