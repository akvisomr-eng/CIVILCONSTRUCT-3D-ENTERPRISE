"""Uji HTTP nyata untuk rute hidraulika."""
from __future__ import annotations

import json
import math
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api


def _post(port: int, path: str, payload: dict):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("POST", path, body=json.dumps(payload),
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


def test_capacity_matches_manning(port):
    status, data = _post(port, "/api/hydraulics/capacity",
                         dict(shape="rect", n=0.015, slope=0.001, depth=2, b=5))
    assert status == 200
    R = 10.0 / 9.0
    v = (1 / 0.015) * R ** (2 / 3) * math.sqrt(0.001)
    assert data["Q"] == pytest.approx(10.0 * v, rel=1e-9)


def test_normal_depth_roundtrips_through_http(port):
    _, data = _post(port, "/api/hydraulics/normal-depth",
                    dict(shape="rect", Q=5.0, n=0.015, slope=0.001, b=5))
    assert data["depth_normal"] > 0
    _, back = _post(port, "/api/hydraulics/capacity",
                    dict(shape="rect", n=0.015, slope=0.001,
                         depth=data["depth_normal"], b=5))
    assert back["Q"] == pytest.approx(5.0, rel=1e-5)


def test_critical_depth_matches_formula(port):
    _, data = _post(port, "/api/hydraulics/critical-depth",
                    dict(shape="rect", Q=10.0, b=5))
    assert data["depth_critical"] == pytest.approx((2.0 ** 2 / 9.81) ** (1 / 3), rel=1e-6)


def test_culvert_reports_governing_control(port):
    _, data = _post(port, "/api/hydraulics/culvert",
                    dict(diameter=0.6, length=5, inlet_invert=10,
                         outlet_invert=9.9, headwater=10.2))
    assert data["governing"] in ("inlet", "outlet")
    assert data["Q"] == pytest.approx(min(data["Q_inlet"], data["Q_outlet"]))


def test_runoff_matches_rational_formula(port):
    _, data = _post(port, "/api/hydraulics/runoff",
                    dict(C=0.6, intensity_mm_h=100, area_ha=10))
    assert data["Q"] == pytest.approx(0.278 * 0.6 * 100 * 10, rel=1e-9)


def test_detention_volume(port):
    _, data = _post(port, "/api/hydraulics/detention",
                    dict(inflow_peak=2.0, outflow_peak=0.5, duration_h=1.0))
    assert data["volume_storage"] == pytest.approx(1800.0)


def test_time_of_concentration(port):
    _, data = _post(port, "/api/hydraulics/tc", dict(length_km=1.0, slope=0.01))
    expected_min = 0.0195 * (1000.0 ** 0.77) * (0.01 ** -0.385)
    assert data["tc_hours"] == pytest.approx(expected_min / 60.0, rel=1e-6)
    assert data["tc_minutes"] == pytest.approx(expected_min, rel=1e-6)
    assert data["unit"] == "jam"


def test_invalid_shape_rejected_with_actionable_message(port):
    status, data = _post(port, "/api/hydraulics/capacity",
                         dict(shape="oval", n=0.015, slope=0.001, depth=2))
    assert status == 400
    for opt in ("rect", "trap", "tri", "circle"):
        assert opt in data["detail"]
