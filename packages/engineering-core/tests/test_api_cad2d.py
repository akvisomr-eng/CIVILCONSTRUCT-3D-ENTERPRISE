"""Uji HTTP nyata untuk rute CAD 2D (#5 Drafting CAD 2D)."""
from __future__ import annotations

import json
import math
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api


def _call(port: int, method: str, path: str, payload=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request(method, path,
                     body=json.dumps(payload) if payload is not None else None,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


# ---------------------------------------------------------------------------
# Gambar contoh
# ---------------------------------------------------------------------------
def test_demo_drawing_returns_entities_and_layers(port):
    status, data = _call(port, "GET", "/api/cad2d/demo")
    assert status == 200
    assert data["count"] == 5
    names = {l["name"] for l in data["layers"]}
    assert {"DINDING", "DIMENSI", "PINTU"} <= names


def test_demo_bbox_excludes_full_circle_for_arc(port):
    """Busur pintu 0..90 derajat tidak boleh membuat extent negatif."""
    _, data = _call(port, "GET", "/api/cad2d/demo")
    assert data["bbox"]["min_y"] >= 0


def test_demo_plan_returns_measured_dimensions(port):
    status, data = _call(port, "GET", "/api/cad2d/demo/plan")
    assert status == 200
    assert len(data["dimensions"]) == 2
    labels = {d["label"] for d in data["dimensions"]}
    assert "8000.0" in labels
    assert "6000.0" in labels


# ---------------------------------------------------------------------------
# Operasi geometri
# ---------------------------------------------------------------------------
def test_offset_moves_perpendicular_to_positive_normal(port):
    status, data = _call(port, "POST", "/api/cad2d/offset",
                         {"start": [0, 0], "end": [100, 0], "distance": 20})
    assert status == 200
    assert data["start"] == pytest.approx([0.0, 20.0])
    assert data["end"] == pytest.approx([100.0, 20.0])
    assert data["length"] == pytest.approx(100.0)


def test_offset_right_mirrors(port):
    _, data = _call(port, "POST", "/api/cad2d/offset",
                    {"start": [0, 0], "end": [100, 0], "distance": 20, "side": "right"})
    assert data["start"] == pytest.approx([0.0, -20.0])


def test_offset_rejects_bad_side(port):
    status, data = _call(port, "POST", "/api/cad2d/offset",
                         {"start": [0, 0], "end": [100, 0],
                          "distance": 20, "side": "atas"})
    assert status == 400
    assert "side" in data["detail"]


def test_fillet_right_angle_centre(port):
    status, data = _call(port, "POST", "/api/cad2d/fillet",
                         {"a1": [0, 0], "a2": [100, 0],
                          "b1": [0, 0], "b2": [0, 100], "radius": 20})
    assert status == 200
    assert data["ok"] is True
    assert data["centre"] == pytest.approx([20.0, 20.0])
    assert data["angle_between_deg"] == pytest.approx(90.0)
    assert data["arc"]["radius"] == pytest.approx(20.0)


def test_fillet_parallel_reports_failure_not_crash(port):
    status, data = _call(port, "POST", "/api/cad2d/fillet",
                         {"a1": [0, 0], "a2": [100, 0],
                          "b1": [0, 50], "b2": [100, 50], "radius": 10})
    assert status == 200
    assert data["ok"] is False
    assert "sejajar" in data["reason"].lower()


def test_trim_between_two_cuts(port):
    status, data = _call(port, "POST", "/api/cad2d/trim",
                         {"start": [0, 0], "end": [100, 0],
                          "cut_a": [30, 0], "cut_b": [70, 0]})
    assert status == 200
    assert data["ok"] is True
    assert data["line"]["length"] == pytest.approx(40.0)


def test_trim_with_one_cut_keeps_far_end(port):
    _, data = _call(port, "POST", "/api/cad2d/trim",
                    {"start": [0, 0], "end": [100, 0], "cut_a": [30, 0]})
    assert data["ok"] is True
    assert data["line"]["length"] == pytest.approx(70.0)


def test_trim_without_cuts_returns_not_ok(port):
    _, data = _call(port, "POST", "/api/cad2d/trim",
                    {"start": [0, 0], "end": [100, 0]})
    assert data["ok"] is False


# ---------------------------------------------------------------------------
# Validasi masukan
# ---------------------------------------------------------------------------
def test_missing_distance_is_400_named(port):
    status, data = _call(port, "POST", "/api/cad2d/offset",
                         {"start": [0, 0], "end": [10, 0]})
    assert status == 400
    assert "distance" in data["detail"]


def test_non_pair_coordinate_is_400(port):
    status, data = _call(port, "POST", "/api/cad2d/offset",
                         {"start": [0, 0, 0], "end": [10, 0], "distance": 5})
    assert status == 400
    assert "start" in data["detail"]


def test_non_numeric_coordinate_is_400(port):
    status, data = _call(port, "POST", "/api/cad2d/offset",
                         {"start": ["x", 0], "end": [10, 0], "distance": 5})
    assert status == 400


def test_empty_body_is_400(port):
    status, data = _call(port, "POST", "/api/cad2d/fillet", None)
    assert status == 400
    assert "Body" in data["detail"]
