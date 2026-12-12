"""Uji HTTP untuk rute biaya (#24), digital twin (#20), point cloud (#21),
dan kopilot (#27)."""
from __future__ import annotations

import copy
import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api
from cengine import demo_projects
from cengine.model import model_to_dict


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
def house():
    return model_to_dict(demo_projects.demo_two_story_rc_house())


# ---------------------------------------------------------------------------
# #24 Biaya
# ---------------------------------------------------------------------------
def test_price_book_demo_is_labelled_synthetic(port):
    status, data = _call(port, "GET", "/api/cost/demo/price-book")
    assert status == 200
    assert data["count"] == 5
    assert all("SINTETIS" in s for s in data["sources"])


def test_demo_bq_arithmetic(port):
    status, data = _call(port, "GET", "/api/cost/demo/bq")
    assert status == 200
    assert data["subtotal"] == pytest.approx(280_905_000.0)
    assert data["overhead"] == pytest.approx(28_090_500.0)
    assert data["tax"] == pytest.approx(round(308_995_500.0 * 0.11, 2))


def test_user_bq_requires_source(port):
    status, data = _call(port, "POST", "/api/cost/bq", {
        "prices": [{"code": "P1", "description": "Galian", "unit": "m3",
                    "unit_price": 100000, "source": "", "effective_date": "2026-01-01"}],
        "lines": [{"code": "1", "unit": "m3", "quantity": 1, "price_code": "P1"}],
    })
    assert status == 400
    assert "source" in data["detail"]


def test_user_bq_computes_from_user_prices(port):
    status, data = _call(port, "POST", "/api/cost/bq", {
        "prices": [{"code": "P1", "description": "Galian", "unit": "m3",
                    "unit_price": 100000, "source": "AHSP", "effective_date": "2026-01-01"}],
        "lines": [{"code": "1", "description": "Galian", "unit": "m3",
                   "quantity": 10, "price_code": "P1"}],
        "overhead_percent": 10, "tax_percent": 11,
    })
    assert status == 200
    assert data["subtotal"] == pytest.approx(1_000_000.0)
    assert data["total"] == pytest.approx(1_221_000.0)
    assert data["rows"][0]["source"] == "AHSP"


def test_user_bq_rejects_missing_price_code(port):
    status, data = _call(port, "POST", "/api/cost/bq", {
        "prices": [{"code": "P1", "description": "G", "unit": "m3",
                    "unit_price": 1, "source": "S", "effective_date": "2026-01-01"}],
        "lines": [{"code": "1", "unit": "m3", "quantity": 1, "price_code": "X"}],
    })
    assert status == 400
    assert "X" in data["detail"]


def test_user_bq_requires_fields(port):
    status, data = _call(port, "POST", "/api/cost/bq", {"prices": [], "lines": []})
    assert status == 400
    assert "prices" in data["detail"]


def test_earned_value_endpoint(port):
    status, data = _call(port, "POST", "/api/cost/earned-value", {
        "bac": 1_000_000, "planned_progress": 50,
        "actual_progress": 40, "actual_cost": 380_000,
    })
    assert status == 200
    assert data["pv"] == pytest.approx(500_000.0)
    assert data["cv"] == pytest.approx(20_000.0)
    assert data["schedule_status"] == "terlambat dari rencana"


def test_earned_value_rejects_bad_progress(port):
    status, data = _call(port, "POST", "/api/cost/earned-value", {
        "bac": 1000, "planned_progress": 200, "actual_progress": 10,
    })
    assert status == 400
    assert "persen" in data["detail"]


# ---------------------------------------------------------------------------
# #20 Digital twin
# ---------------------------------------------------------------------------
def test_as_built_demo(port):
    status, data = _call(port, "GET", "/api/twin/demo/as-built")
    assert status == 200
    assert data["max_deviation_mm"] == pytest.approx(38.0)
    assert data["worst"]["element_id"] == "K3"


def test_as_built_from_user_points(port):
    status, data = _call(port, "POST", "/api/twin/as-built", {
        "points": [{"element_id": "K1", "design": [0, 0, 0], "as_built": [0, 0, 25]}],
        "tolerance": 10,
    })
    assert status == 200
    assert data["by_severity"]["menyimpang"] == 1


def test_as_built_requires_points(port):
    status, data = _call(port, "POST", "/api/twin/as-built", {"points": []})
    assert status == 400
    assert "points" in data["detail"]


def test_thresholds_raise_alarm(port):
    status, data = _call(port, "POST", "/api/twin/thresholds", {
        "readings": {"settlement": [1.0, 12.0]},
        "rules": [{"channel": "settlement", "unit": "mm", "warning": 5, "alarm": 10}],
    })
    assert status == 200
    assert data["alarm_raised"] is True


def test_thresholds_reject_inverted_rule(port):
    status, data = _call(port, "POST", "/api/twin/thresholds", {
        "readings": {"s": [1.0]},
        "rules": [{"channel": "s", "unit": "mm", "warning": 10, "alarm": 5}],
    })
    assert status == 400
    assert "alarm" in data["detail"]


# ---------------------------------------------------------------------------
# #21 Point cloud
# ---------------------------------------------------------------------------
def test_cloud_quality_demo(port):
    status, data = _call(port, "GET", "/api/pointcloud/demo/quality")
    assert status == 200
    assert data["point_count"] == 122
    assert data["footprint_area_m2"] == pytest.approx(400.0)


def test_cloud_quality_from_points(port):
    status, data = _call(port, "POST", "/api/pointcloud/quality", {
        "points": [[0, 0, 0], [10, 0, 0], [0, 10, 0], [10, 10, 0]],
        "min_density": 0.01,
    })
    assert status == 200
    assert data["footprint_area_m2"] == pytest.approx(100.0)
    assert data["density_per_m2"] == pytest.approx(0.04)


def test_dtm_cut_volume(port):
    status, data = _call(port, "POST", "/api/pointcloud/dtm", {
        "points": [[0, 0, 90], [10, 0, 90], [0, 10, 90], [10, 10, 90]],
        "cell_size": 5, "reference_z": 100,
    })
    assert status == 200
    assert data["earthwork"]["cut_volume_m3"] == pytest.approx(1000.0)


def test_dtm_requires_cell_size(port):
    status, data = _call(port, "POST", "/api/pointcloud/dtm",
                         {"points": [[0, 0, 0], [1, 1, 1]]})
    assert status == 400
    assert "cell_size" in data["detail"]


def test_flight_plan_endpoint(port):
    status, data = _call(port, "POST", "/api/pointcloud/flight-plan", {
        "area_width_m": 200, "area_length_m": 300, "altitude_m": 80,
        "camera_hfov_deg": 84,
    })
    assert status == 200
    assert data["line_count"] == 4
    assert data["total_photos"] == 28


def test_flight_plan_requires_dimensions(port):
    status, data = _call(port, "POST", "/api/pointcloud/flight-plan",
                         {"area_width_m": 100})
    assert status == 400
    assert "area_length_m" in data["detail"]


# ---------------------------------------------------------------------------
# #27 Kopilot
# ---------------------------------------------------------------------------
def test_copilot_demo_reports_no_critical(port):
    status, data = _call(port, "GET", "/api/copilot/demo")
    assert status == 200
    assert data["review"]["by_severity"]["kritis"] == 0
    assert "hanya menyarankan" in data["rule"]


def test_copilot_review_healthy_model(port, house):
    status, data = _call(port, "POST", "/api/copilot/review",
                         {"model": house, "drift_limit": 0.005})
    assert status == 200
    assert data["review"]["context"]["solver_status"] == "converged"
    assert data["review"]["by_severity"]["kritis"] == 0


def test_copilot_flags_mechanism_as_critical(port, house):
    bad = copy.deepcopy(house)
    for node in bad["nodes"]:
        node["restraint"] = [False] * 6
    status, data = _call(port, "POST", "/api/copilot/review", {"model": bad})
    assert status == 200
    review_codes = {f["code"] for f in data["review"]["findings"] if f["severity"] == "kritis"}
    check_codes = {f["code"] for f in data["check"]["findings"] if f["severity"] == "kritis"}
    assert "S-001" in review_codes      # solver melaporkan singular
    assert "M-010" in check_codes       # pemeriksaan model menemukan tanpa tumpuan
    assert data["review"]["requires_review"] is True


def test_copilot_never_claims_safe(port, house):
    _, data = _call(port, "POST", "/api/copilot/review", {"model": house})
    text = json.dumps(data, ensure_ascii=False).lower()
    idx = text.find("aman")
    count = 0
    while idx != -1:
        window = text[max(0, idx - 60):idx + 40]
        assert "tidak" in window or "bukan" in window, (
            f"kopilot menyatakan aman: ...{window}...")
        count += 1
        idx = text.find("aman", idx + 1)
    assert count >= 1   # setidaknya kalimat penyangkalan memang ada


def test_copilot_requires_model(port):
    status, data = _call(port, "POST", "/api/copilot/review", {"model": {}})
    assert status == 400
    assert "tidak sah" in data["detail"].lower() or "model" in data["detail"].lower()
