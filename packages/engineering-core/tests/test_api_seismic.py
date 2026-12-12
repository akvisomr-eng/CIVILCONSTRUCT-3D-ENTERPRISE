"""Uji HTTP nyata untuk rute seismik (#14).

Angka acuan berasal dari verifikasi analitik di `test_seismic.py` dan hitungan
tangan: spektrum SDS=1,0 / SD1=0,6 memberi Sa dataran 1,0 g; geser dasar statik
W=10.000 kN dengan R=8 memberi Cs=0,125 dan V=1.250 kN. Tes di sini memastikan
rute HTTP menyampaikan angka yang sama, bukan sekadar fungsi yang benar.
"""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


def _get(p: int, path: str):
    conn = HTTPConnection("127.0.0.1", p, timeout=60)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, json.loads(raw)
    finally:
        conn.close()


def _post(p: int, path: str, payload: dict):
    conn = HTTPConnection("127.0.0.1", p, timeout=60)
    try:
        conn.request("POST", path, body=json.dumps(payload),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, json.loads(raw)
    finally:
        conn.close()


# ---- spektrum ---------------------------------------------------------------

def test_spectrum_returns_points_with_periods(port):
    status, body = _get(port, "/api/seismic/spectrum?sds=1.0&sd1=0.6&points=8")
    assert status == 200
    assert len(body) == 8
    for pt in body:
        assert {"T_s", "Sa_over_g", "T0_s", "TS_s", "TL_s", "branch"} <= set(pt)
        assert pt["T_s"] >= 0
        assert pt["Sa_over_g"] > 0


def test_spectrum_plateau_matches_hand_calculation(port):
    """T0 = 0,2·SD1/SDS = 0,12 s; TS = SD1/SDS = 0,6 s; dataran = SDS."""
    _, body = _get(port, "/api/seismic/spectrum?sds=1.0&sd1=0.6&points=200")
    assert body[0]["T0_s"] == pytest.approx(0.12, abs=1e-9)
    assert body[0]["TS_s"] == pytest.approx(0.6, abs=1e-9)
    plateau = [b for b in body if b["branch"] == "dataran"]
    assert plateau, "harus ada titik pada dataran spektrum"
    for pt in plateau:
        assert pt["Sa_over_g"] == pytest.approx(1.0, abs=1e-9)


def test_spectrum_decays_beyond_ts(port):
    """Sa(T > TS) harus turun monoton."""
    _, body = _get(port, "/api/seismic/spectrum?sds=1.0&sd1=0.6&points=120")
    tail = [b["Sa_over_g"] for b in body if b["T_s"] >= 0.6]
    assert tail == sorted(tail, reverse=True)


# ---- geser dasar statik -----------------------------------------------------

def test_static_base_shear_matches_hand_calculation(port):
    status, body = _post(port, "/api/seismic/base-shear-static",
                         {"sds": 1.0, "sd1": 0.6, "R": 8, "Ie": 1.0,
                          "W_kN": 10000, "period_s": 0.3})
    assert status == 200
    assert body["Cs"] == pytest.approx(0.125, abs=1e-9)
    assert body["V_kN"] == pytest.approx(1250.0, abs=1e-6)


def test_static_base_shear_rejects_missing_mass(port):
    status, body = _post(port, "/api/seismic/base-shear-static",
                         {"sds": 1.0, "sd1": 0.6, "R": 8, "Ie": 1.0})
    assert status == 400
    assert "W_kN" in json.dumps(body)


# ---- modal demo -------------------------------------------------------------

def test_modal_demo_mass_fractions_sum_to_about_one(port):
    status, body = _get(port, "/api/seismic/demo/modal?sds=1.0&sd1=0.6&modes=6")
    assert status == 200
    total = sum(m["mass_fraction_x"] for m in body["modes"])
    assert 0.95 <= total <= 1.0
    assert body["total_mass"] > 0


def test_modal_demo_2d_has_no_fictitious_y_mass(port):
    """Model 2D hanya punya arah X; porsi Y harus nol, bukan hasil dari DOF rotasi."""
    _, body = _get(port, "/api/seismic/demo/modal?sds=1.0&sd1=0.6&modes=4")
    assert body["model"]["dimension"] == "2D"
    assert all(m["mass_fraction_y"] == pytest.approx(0.0) for m in body["modes"])
    assert "y" not in body["modal_base_shear"]
    notes = " ".join(body["notes"])
    assert "2D" in notes and "Y" in notes


def test_modal_shear_is_same_order_as_static(port):
    """Geser modal tidak boleh menghina statik: rasio harus wajar (0,2–3)."""
    _, body = _get(port, "/api/seismic/demo/modal?sds=1.0&sd1=0.6&modes=6")
    v_modal = body["modal_base_shear"]["x"]["V_modal_kN"]
    v_statik = body["static_base_shear"]["V_kN"]
    assert v_modal > 0 and v_statik > 0
    assert 0.2 <= v_modal / v_statik <= 3.0


def test_modal_demo_reports_its_limits(port):
    _, body = _get(port, "/api/seismic/demo/modal")
    joined = " ".join(body["notes"]).lower()
    for limit in ("riwayat waktu", "torsi"):
        assert limit in joined, f"catatan batas harus menyebut {limit}"
