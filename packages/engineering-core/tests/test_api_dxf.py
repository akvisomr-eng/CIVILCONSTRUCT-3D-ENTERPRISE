"""Uji HTTP unduhan DXF (#5 celah ekspor)."""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api
from cengine import dxf


def _get(port: int, path: str):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, dict(resp.getheaders()), resp.read()
    finally:
        conn.close()


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


def test_dxf_download_returns_file_not_json(port):
    status, headers, body = _get(port, "/api/cad2d/demo/dxf")
    assert status == 200
    assert headers["Content-Type"] == "application/dxf"
    assert "attachment" in headers["Content-Disposition"]
    assert ".dxf" in headers["Content-Disposition"]
    text = body.decode("utf-8")
    # isi adalah DXF, bukan JSON
    assert text.startswith("0\nSECTION")
    assert not text.lstrip().startswith("{")


def test_dxf_download_declares_r12(port):
    _, _, body = _get(port, "/api/cad2d/demo/dxf")
    text = body.decode("utf-8")
    assert "$ACADVER\n1\nAC1009" in text
    assert text.rstrip().endswith("0\nEOF")


def test_dxf_download_is_not_cached(port):
    _, headers, _ = _get(port, "/api/cad2d/demo/dxf")
    assert "no-store" in headers["Cache-Control"]


def test_dxf_content_length_matches_body(port):
    _, headers, body = _get(port, "/api/cad2d/demo/dxf")
    assert int(headers["Content-Length"]) == len(body)


def test_downloaded_dxf_parses_back(port):
    _, _, body = _get(port, "/api/cad2d/demo/dxf")
    ents = dxf.parse_dxf_entities(body.decode("utf-8"))
    assert len(ents) == 11
    types = [e["type"] for e in ents]
    assert types.count("line") == 7
    assert types.count("text") == 2
    assert types.count("polyline") == 1
    assert types.count("arc") == 1


def test_downloaded_polyline_is_closed(port):
    _, _, body = _get(port, "/api/cad2d/demo/dxf")
    ents = dxf.parse_dxf_entities(body.decode("utf-8"))
    poly = [e for e in ents if e["type"] == "polyline"][0]
    assert poly["closed"] is True
    assert len(poly["points"]) == 4


def test_summary_route_is_json(port):
    status, headers, body = _get(port, "/api/cad2d/demo/dxf/summary")
    assert status == 200
    assert "application/json" in headers["Content-Type"]
    data = json.loads(body)
    assert data["entity_count"] == 11
    assert data["format"] == "DXF R12 (AC1009)"
    assert set(data["by_layer"]) >= {"DINDING", "PINTU", "DIM"}


def test_summary_matches_download(port):
    _, _, body = _get(port, "/api/cad2d/demo/dxf")
    _, _, summ = _get(port, "/api/cad2d/demo/dxf/summary")
    from_file = dxf.dxf_summary(body.decode("utf-8"))
    from_route = json.loads(summ)
    assert from_file["entity_count"] == from_route["entity_count"]
    assert from_file["by_type"] == from_route["by_type"]
