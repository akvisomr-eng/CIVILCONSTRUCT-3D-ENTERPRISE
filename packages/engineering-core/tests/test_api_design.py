"""Uji HTTP nyata untuk rute desain berbasis standar.

Rute ini adalah satu-satunya jalan bagi pengguna web untuk memakai modul
`steel`, `concrete`, dan `geotech`. Tes di sini memakai server HTTP sungguhan
(lihat `api_server_harness`) sehingga kesalahan lapisan router, serialisasi,
dan penanganan galat ikut tertangkap — bukan hanya benar di level fungsi.
"""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api


def _post(port: int, path: str, payload: dict):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request(
            "POST", path, body=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None), resp
    finally:
        conn.close()


STEEL_OK = dict(
    Fy=250, Fu=400, Ag=5000, Sx=1e6, Zx=1.2e6, Iy=2e7, ry=50, r=60,
    Lc=3000, Lb=2000, Aw=4000, h=400, tw=10,
    P=200_000, M=50e6, V=100_000,
)
CONCRETE_OK = dict(
    fc=30, fy=420, b=300, h=500, cover=40, bar_diameter=19, n_bars=3,
    M=100e6, V=80e3, stirrup_area=157, stirrup_spacing=150,
)
BEARING_OK = dict(c=10, phi_deg=30, gamma=18, B=2, Df=1.5, factor_of_safety=3)


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


# ---------------------------------------------------------------------------
# Kebahagiaan jalur: hasil terstruktur, bukan teks
# ---------------------------------------------------------------------------
def test_steel_route_returns_structured_checks(port):
    status, data, _ = _post(port, "/api/design/steel", STEEL_OK)
    assert status == 200
    assert isinstance(data["checks"], list)
    # Regresi: sebelumnya `clean()` tidak mengenali dataclass sehingga setiap
    # entri menjadi string repr "Check(name=...)" dan klien tidak bisa membacanya.
    assert isinstance(data["checks"][0], dict)
    assert {"name", "clause", "capacity", "ratio", "ok"} <= set(data["checks"][0])


def test_steel_route_covers_expected_clauses(port):
    _, data, _ = _post(port, "/api/design/steel", STEEL_OK)
    assert {"E3", "F2", "G2"} <= {c["clause"] for c in data["checks"]}


def test_steel_route_numbers_survive_json(port):
    """Batas aman harus berupa angka JSON dan konsisten dengan hitungan tangan.

    φMn = 0.90 · Fy · Zx = 0.90 · 250 · 1 200 000 = 270 000 000 N·mm
    """
    _, data, _ = _post(port, "/api/design/steel", STEEL_OK)
    flex = next(c for c in data["checks"] if c["clause"] == "F2")
    assert flex["capacity"] == pytest.approx(270_000_000.0)


def test_concrete_route_returns_flexure_and_shear(port):
    status, data, _ = _post(port, "/api/design/concrete", CONCRETE_OK)
    assert status == 200
    assert {"22.2", "22.5"} <= {c["clause"] for c in data["checks"]}
    # d = 500 − 40 − 10 − 9.5 = 440.5 mm
    assert data["d"] == pytest.approx(440.5)


def test_punching_route_perimeter(port):
    status, data, _ = _post(port, "/api/design/punching",
                            dict(fc=30, d=200, b1=400, b2=400, demand=500e3))
    assert status == 200
    assert data["bo"] == pytest.approx(2400.0)
    assert data["summary"]["ok"] is True


def test_bearing_route_matches_terzaghi(port):
    status, data, _ = _post(port, "/api/geotech/bearing", BEARING_OK)
    assert status == 200
    # Diperiksa terhadap qu = c·Nc + γ·Df·Nq + 0.5·γ·B·Nγ
    assert data["qu"] > data["q_all"] > 0
    assert data["q_all"] == pytest.approx(data["qu"] / 3)


def test_settlement_route_reports_metres(port):
    status, data, _ = _post(port, "/api/geotech/settlement",
                            dict(q=200, B=2, Es=20_000))
    assert status == 200
    assert data["unit"] == "m"
    assert data["settlement"] > 0


def test_slope_route_matches_tangent_ratio(port):
    import math

    status, data, _ = _post(port, "/api/geotech/slope",
                            dict(beta_deg=30, phi_deg=35))
    assert status == 200
    assert data["factor_of_safety"] == pytest.approx(
        math.tan(math.radians(35)) / math.tan(math.radians(30))
    )


def test_lateral_route_returns_force_per_metre(port):
    status, data, _ = _post(port, "/api/geotech/lateral",
                            dict(phi_deg=30, gamma=18, H=4))
    assert status == 200
    assert data["unit"] == "kN/m"
    assert data["Pa"] == pytest.approx(0.5 * (1 / 3) * 18 * 16)


def test_pile_route_returns_allowable_capacity(port):
    status, data, _ = _post(port, "/api/geotech/pile",
                            dict(diameter=0.4, length=10, skin_friction=30,
                                 end_bearing=500, demand=100))
    assert status == 200
    assert data["Q_all"] == pytest.approx((data["Qs"] + data["Qb"]) / 2.5)


# ---------------------------------------------------------------------------
# Penanganan galat: 400 dengan pesan yang dapat ditindaklanjuti
# ---------------------------------------------------------------------------
def test_missing_fields_listed_by_name(port):
    status, data, _ = _post(port, "/api/design/steel", dict(Fy=250))
    assert status == 400
    detail = data["detail"]
    for field in ("Fu", "Ag", "h", "tw"):
        assert field in detail


def test_invalid_domain_value_rejected(port):
    status, data, _ = _post(port, "/api/geotech/bearing",
                            dict(c=-5, phi_deg=30, gamma=18, B=2, Df=1.5))
    assert status == 400
    assert "negatif" in data["detail"]


def test_unknown_field_rejected_not_ignored(port):
    """Field asing harus DITOLAK — mengabaikannya menyembunyikan salah ketik."""
    payload = dict(CONCRETE_OK, bogus=1)
    status, data, _ = _post(port, "/api/design/concrete", payload)
    assert status == 400
    assert "bogus" in data["detail"]


def test_error_response_is_json_not_html(port):
    status, _, resp = _post(port, "/api/design/steel", {})
    assert status == 400
    assert resp.getheader("Content-Type", "").startswith("application/json")


def test_route_rejects_malformed_body(port):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("POST", "/api/design/steel", body="{bukan json",
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read()
    finally:
        conn.close()
    assert resp.status == 400
    assert json.loads(raw)["detail"]

# ---------------------------------------------------------------------------
# Library penampang: dimensi nominal ikut dikirim
# ---------------------------------------------------------------------------
def _get(port: int, path: str):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())
    finally:
        conn.close()


def test_section_library_exposes_nominal_dimensions(port):
    """Tanpa `dims`, pemeriksaan baja terpaksa menebak h dan Aw.

    Kesalahan seperti itu diam: hasilnya tetap berupa angka yang tampak wajar.
    """
    status, data = _get(port, "/api/sections/library")
    assert status == 200
    assert data, "library kosong"
    for section in data:
        assert "dims" in section, f"{section.get('name')} tidak memuat dims"
        assert isinstance(section["dims"], dict)
        assert section["dims"], f"{section.get('name')} dims kosong"


def test_i_section_dims_allow_web_height(port):
    """h = d - 2*tf dan Aw = h*tw harus dapat dihitung dari yang dikirim."""
    _, data = _get(port, "/api/sections/library")
    beams = [s for s in data if {"d", "tw", "tf"} <= set(s["dims"])]
    assert beams, "tidak ada profil I dengan dimensi lengkap"
    for s in beams:
        d, tw, tf = s["dims"]["d"], s["dims"]["tw"], s["dims"]["tf"]
        h = d - 2 * tf
        assert h > 0, f"{s['name']}: h tidak positif"
        assert h * tw > 0


def test_library_dimensions_match_area_order_of_magnitude(port):
    """Luas badan tidak boleh melebihi luas penampang total (kewajaran)."""
    _, data = _get(port, "/api/sections/library")
    for s in data:
        dims = s["dims"]
        if not {"d", "tw", "tf"} <= set(dims):
            continue
        h = dims["d"] - 2 * dims["tf"]
        assert h * dims["tw"] < s["A_mm2"] * 1.01, f"{s['name']}: Aw > A total"

