"""Uji HTTP untuk rute 4D, fabrikasi, kendali mutu, dan HSE."""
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


# ---------------------------------------------------------------------------
# Penjadwalan 4D
# ---------------------------------------------------------------------------
def test_schedule_demo_returns_full_cpm(port):
    status, data = _call(port, "GET", "/api/schedule/demo")
    assert status == 200
    assert data["duration"] == pytest.approx(30.0)
    assert data["critical_path"] == ["A", "B", "C", "E", "F", "G", "H"]
    assert len(data["activities"]) == 8


def test_schedule_demo_marks_float(port):
    _, data = _call(port, "GET", "/api/schedule/demo")
    by = {a["id"]: a for a in data["activities"]}
    assert by["D"]["critical"] is False
    assert by["D"]["total_float"] == pytest.approx(4.0)


def test_s_curve_reaches_hundred_percent(port):
    status, data = _call(port, "GET", "/api/schedule/demo/s-curve")
    assert status == 200
    assert data["periods"][-1]["percent_complete"] == pytest.approx(100.0, abs=0.01)


def test_resource_histogram_lists_trades(port):
    _, data = _call(port, "GET", "/api/schedule/demo/resources")
    assert set(data["resources"]) == {"mandor", "pekerja", "tukang"}
    assert data["peak"]["pekerja"] > 0


def test_compute_accepts_user_activities(port):
    status, data = _call(port, "POST", "/api/schedule/compute", {"activities": [
        {"id": "A", "name": "Mulai", "duration": 3},
        {"id": "B", "name": "Lanjut", "duration": 4, "predecessors": [["A", "FS", 0]]},
    ]})
    assert status == 200
    assert data["duration"] == pytest.approx(7.0)
    assert set(data["critical_ids"]) == {"A", "B"}


def test_compute_reports_cycle_as_400(port):
    status, data = _call(port, "POST", "/api/schedule/compute", {"activities": [
        {"id": "A", "duration": 1, "predecessors": [["B", "FS", 0]]},
        {"id": "B", "duration": 1, "predecessors": [["A", "FS", 0]]},
    ]})
    assert status == 400
    assert "siklus" in data["detail"].lower()


def test_compute_rejects_empty_activities(port):
    status, data = _call(port, "POST", "/api/schedule/compute", {"activities": []})
    assert status == 400
    assert "activities" in data["detail"]


def test_compute_rejects_malformed_activity(port):
    status, data = _call(port, "POST", "/api/schedule/compute",
                         {"activities": [{"id": "A"}]})
    assert status == 400
    assert "tidak sah" in data["detail"]


# ---------------------------------------------------------------------------
# Fabrikasi
# ---------------------------------------------------------------------------
def test_bbs_demo_groups_by_diameter(port):
    status, data = _call(port, "GET", "/api/fabrication/demo/bbs")
    assert status == 200
    assert set(data["by_diameter"]) == {"D10", "D19"}
    assert data["by_diameter"]["D19"]["bars"] == 14


def test_bbs_total_mass_is_plausible(port):
    _, data = _call(port, "GET", "/api/fabrication/demo/bbs")
    # 14 batang D19 + 40 sengkang D10 untuk satu balok: ratusan kg
    assert 150 < data["total_mass_kg"] < 250


def test_cut_stock_endpoint(port):
    status, data = _call(port, "POST", "/api/fabrication/cut",
                         {"demands": [5000, 5000, 2000], "stock_length": 6000})
    assert status == 200
    assert data["stock_count"] == 3
    assert data["total_waste_length"] == pytest.approx(6000.0)


def test_cut_stock_rejects_impossible_piece(port):
    status, data = _call(port, "POST", "/api/fabrication/cut",
                         {"demands": [9000], "stock_length": 6000})
    assert status == 400
    assert "tidak mungkin" in data["detail"]


def test_cut_stock_requires_stock_length(port):
    status, data = _call(port, "POST", "/api/fabrication/cut",
                         {"demands": [1000]})
    assert status == 400
    assert "stock_length" in data["detail"]


# ---------------------------------------------------------------------------
# Kendali mutu
# ---------------------------------------------------------------------------
def test_inspection_refuses_to_close_with_open_items(port):
    status, data = _call(port, "GET", "/api/quality/inspection")
    assert status == 200
    assert data["closed"] is False
    assert data["open"] == 1


def test_strength_acceptance(port):
    status, data = _call(port, "POST", "/api/quality/strength",
                         {"design_strength": 30, "results": [33.2, 31.5, 29.8]})
    assert status == 200
    assert data["accepted"] is True
    assert data["average"] == pytest.approx(31.5)


def test_strength_rejects_low_minimum(port):
    _, data = _call(port, "POST", "/api/quality/strength",
                    {"design_strength": 30, "results": [40, 40, 20]})
    assert data["accepted"] is False


def test_strength_requires_design_strength(port):
    status, data = _call(port, "POST", "/api/quality/strength", {"results": [30]})
    assert status == 400
    assert "design_strength" in data["detail"]


# ---------------------------------------------------------------------------
# HSE
# ---------------------------------------------------------------------------
def test_hazard_register_sorted_and_scored(port):
    status, data = _call(port, "GET", "/api/hse/hazards")
    assert status == 200
    scores = [h["score"] for h in data["hazards"]]
    assert scores == sorted(scores, reverse=True)
    assert data["highest"]["score"] == scores[0]


def test_risk_endpoint_returns_level_and_action(port):
    status, data = _call(port, "POST", "/api/hse/risk",
                         {"likelihood": 3, "severity": 5})
    assert status == 200
    assert data["score"] == 15
    assert data["level"] == "tinggi"
    assert "kendali" in data["required_action"].lower()


def test_risk_rejects_out_of_range(port):
    status, data = _call(port, "POST", "/api/hse/risk",
                         {"likelihood": 9, "severity": 1})
    assert status == 400
    assert "1..5" in data["detail"]


def test_risk_requires_both_fields(port):
    status, data = _call(port, "POST", "/api/hse/risk", {"likelihood": 3})
    assert status == 400
    assert "severity" in data["detail"]


def test_no_endpoint_claims_safety(port):
    """Aturan produk: respons tidak boleh menyatakan pekerjaan 'aman'."""
    for path in ("/api/hse/hazards", "/api/quality/inspection"):
        _, data = _call(port, "GET", path)
        text = json.dumps(data, ensure_ascii=False).lower()
        idx = text.find("aman")
        while idx != -1:
            window = text[max(0, idx - 60):idx + 40]
            assert "tidak" in window or "bukan" in window, (
                f"{path} menyatakan 'aman' tanpa penyangkalan: ...{window}...")
            idx = text.find("aman", idx + 1)
