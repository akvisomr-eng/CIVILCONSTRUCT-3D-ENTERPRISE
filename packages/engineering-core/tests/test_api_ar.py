"""Uji HTTP untuk rute rekayasa AR (#22)."""
from __future__ import annotations

import json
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


@pytest.fixture(scope="module")
def registration(port):
    status, data = _call(port, "GET", "/api/ar/demo/registration")
    assert status == 200
    return data


def test_demo_registration_is_exact(port):
    status, data = _call(port, "GET", "/api/ar/demo/registration")
    assert status == 200
    assert data["exact"] is True
    assert data["count"] == 4
    assert data["scale_m_per_unit"] == pytest.approx(0.001, rel=1e-6)


def test_register_from_user_control_points(port):
    status, data = _call(port, "POST", "/api/ar/register", {"control_points": [
        {"name": "A", "local": [0, 0], "global": [10, 20]},
        {"name": "B", "local": [1000, 0], "global": [12, 20]},
        {"name": "C", "local": [1000, 1000], "global": [12, 22]},
        {"name": "D", "local": [0, 1000], "global": [10, 22]},
    ]})
    assert status == 200
    assert data["exact"] is True
    assert data["scale_m_per_unit"] == pytest.approx(0.002, rel=1e-6)


def test_register_rejects_collinear_points(port):
    status, data = _call(port, "POST", "/api/ar/register", {"control_points": [
        {"name": f"L{i}", "local": [i * 1000, 0], "global": [i * 20, 0]} for i in range(4)
    ]})
    assert status == 400
    assert "segaris" in data["detail"]


def test_register_rejects_too_few_points(port):
    status, data = _call(port, "POST", "/api/ar/register", {"control_points": [
        {"name": "A", "local": [0, 0], "global": [0, 0]},
        {"name": "B", "local": [1, 0], "global": [1, 0]},
        {"name": "C", "local": [1, 1], "global": [1, 1]},
    ]})
    assert status == 400
    assert "minimal 4" in data["detail"]


def test_register_requires_field(port):
    status, data = _call(port, "POST", "/api/ar/register", {"control_points": []})
    assert status == 400
    assert "control_points" in data["detail"]


def test_to_global_roundtrip(port, registration):
    status, out = _call(port, "POST", "/api/ar/to-global",
                        {"registration": registration, "points": [[4000, 3000]]})
    assert status == 200
    assert out["points"][0]["global"] == pytest.approx([104.0, 203.0], abs=1e-4)


def test_to_local_roundtrip(port, registration):
    status, out = _call(port, "POST", "/api/ar/to-local",
                        {"registration": registration, "points": [[104.0, 203.0]]})
    assert status == 200
    assert out["points"][0]["local"] == pytest.approx([4000.0, 3000.0], abs=1e-3)


def test_conversion_requires_registration(port):
    status, data = _call(port, "POST", "/api/ar/to-global", {"points": [[0, 0]]})
    assert status == 400
    assert "registration" in data["detail"]


def test_conversion_requires_points(port, registration):
    status, data = _call(port, "POST", "/api/ar/to-global", {"registration": registration})
    assert status == 400
    assert "points" in data["detail"]


def test_stakeout_with_station(port, registration):
    status, data = _call(port, "POST", "/api/ar/stakeout", {
        "registration": registration,
        "points": [{"label": "K2", "local": [4000, 0]},
                   {"label": "K3", "local": [4000, 3000]}],
        "station": [100.0, 200.0],
    })
    assert status == 200
    by = {p["label"]: p for p in data["points"]}
    assert by["K2"]["global"] == pytest.approx([104.0, 200.0], abs=1e-4)
    assert by["K2"]["azimuth_deg"] == pytest.approx(90.0)
    assert by["K3"]["distance_m"] == pytest.approx(5.0)


def test_stakeout_without_station(port, registration):
    status, data = _call(port, "POST", "/api/ar/stakeout", {
        "registration": registration,
        "points": [{"label": "K1", "local": [0, 0]}],
    })
    assert status == 200
    assert "distance_m" not in data["points"][0]


def test_stakeout_requires_points(port, registration):
    status, data = _call(port, "POST", "/api/ar/stakeout", {"registration": registration})
    assert status == 400
    assert "points" in data["detail"]


def test_check_stakeout_flags_deviation(port, registration):
    _, plan = _call(port, "POST", "/api/ar/stakeout", {
        "registration": registration,
        "points": [{"label": "K2", "local": [4000, 0]},
                   {"label": "K3", "local": [4000, 3000]}],
    })
    status, data = _call(port, "POST", "/api/ar/check", {
        "planned": plan,
        "measured": [[104.0, 200.0], [104.0, 203.05]],
        "tolerance_m": 0.02,
    })
    assert status == 200
    assert data["within_count"] == 1
    assert data["all_within"] is False
    assert data["max_deviation_m"] == pytest.approx(0.05)


def test_check_stakeout_all_within(port, registration):
    _, plan = _call(port, "POST", "/api/ar/stakeout", {
        "registration": registration,
        "points": [{"label": "K2", "local": [4000, 0]}],
    })
    status, data = _call(port, "POST", "/api/ar/check", {
        "planned": plan, "measured": [[104.0, 200.0]],
    })
    assert status == 200
    assert data["all_within"] is True


def test_check_stakeout_count_mismatch(port, registration):
    _, plan = _call(port, "POST", "/api/ar/stakeout", {
        "registration": registration,
        "points": [{"label": "K2", "local": [4000, 0]}],
    })
    status, data = _call(port, "POST", "/api/ar/check", {
        "planned": plan, "measured": [[104.0, 200.0], [104.0, 203.0]],
    })
    assert status == 400
    assert "tidak sama" in data["detail"]


def test_check_requires_planned(port):
    status, data = _call(port, "POST", "/api/ar/check", {"measured": [[0, 0]]})
    assert status == 400
    assert "planned" in data["detail"]


def test_ar_payloads_do_not_claim_safety(port, registration):
    _, plan = _call(port, "POST", "/api/ar/stakeout", {
        "registration": registration,
        "points": [{"label": "K2", "local": [4000, 0]}],
        "station": [100.0, 200.0],
    })
    text = json.dumps([registration, plan], ensure_ascii=False).lower()
    idx = text.find("aman")
    while idx != -1:
        window = text[max(0, idx - 60):idx + 40]
        assert "bukan" in window or "tidak" in window
        idx = text.find("aman", idx + 1)
