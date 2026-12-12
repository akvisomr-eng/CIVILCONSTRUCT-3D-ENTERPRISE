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


def _get(p: int, path: str, headers: dict | None = None):
    conn = HTTPConnection("127.0.0.1", p, timeout=60)
    try:
        conn.request("GET", path, headers=headers or {})
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, json.loads(raw)
    finally:
        conn.close()


def _post(p: int, path: str, payload: dict, headers: dict | None = None):
    conn = HTTPConnection("127.0.0.1", p, timeout=60)
    try:
        conn.request("POST", path, body=json.dumps(payload),
                     headers={"Content-Type": "application/json", **(headers or {})})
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


# ---- grup tiang (#12) -------------------------------------------------------

def test_pile_group_route_returns_efficiency(port):
    status, body = _post(port, "/api/geotech/pile-group", {
        "diameter": 0.4, "length": 12, "skin_friction": 30, "end_bearing": 2000,
        "n_rows": 2, "n_cols": 2, "spacing": 1.2, "demand": 1500,
    })
    assert status == 200
    assert body["n_pile"] == 4
    assert body["efficiency"] == pytest.approx(0.7952, abs=1e-3)
    assert body["governing"] in ("individual", "blok")
    assert body["group_ultimate_kN"] == pytest.approx(
        min(body["group_ultimate_individual_kN"], body["group_ultimate_block_kN"]))


def test_pile_group_route_rejects_tight_spacing_with_reason(port):
    status, body = _post(port, "/api/geotech/pile-group", {
        "diameter": 0.4, "length": 12, "skin_friction": 30, "end_bearing": 2000,
        "n_rows": 2, "n_cols": 2, "spacing": 0.8,
    })
    assert status == 400
    # Alasan harus menyebut sebabnya, bukan sekadar "galat".
    assert "2,5" in json.dumps(body, ensure_ascii=False)


def test_pile_group_demo_is_get_verifiable(port):
    """Rute GET demo memungkinkan verifikasi produksi tanpa POST."""
    status, body = _get(port, "/api/geotech/demo/pile-group?n_rows=3&n_cols=3&spacing=1.5")
    assert status == 200
    assert body["n_pile"] == 9
    assert 0 < body["efficiency"] < 1
    assert body["summary"]["count"] == 1


# ---- survei & DTM (#02, #03) ------------------------------------------------

def test_survey_boundary_matches_analytic_area(port):
    """Persegi 30×24 m: luas 720 m², keliling 108 m."""
    status, body = _post(port, "/api/survey/boundary", {
        "polygon": [[0, 0], [30, 0], [30, 24], [0, 24]],
        "z": [12.4, 12.85, 12.62, 12.2],
    })
    assert status == 200
    assert body["area"] == pytest.approx(720.0, abs=1e-9)
    assert body["perimeter"] == pytest.approx(108.0, abs=1e-9)
    assert body["point_count"] == 4
    assert body["z_stats"]["n"] == 4
    assert body["z_stats"]["range"] == pytest.approx(0.65, abs=1e-9)


def test_survey_boundary_triangle_area(port):
    """Segitiga siku 4×3: luas 6 m² (bukan 12 — setengahnya)."""
    status, body = _post(port, "/api/survey/boundary", {
        "polygon": [[0, 0], [4, 0], [0, 3]],
    })
    assert status == 200
    assert body["area"] == pytest.approx(6.0, abs=1e-9)
    assert body["z_stats"] is None


def test_survey_boundary_rejects_degenerate_polygon(port):
    status, body = _post(port, "/api/survey/boundary", {"polygon": [[0, 0], [1, 1]]})
    assert status == 400
    assert "3 titik" in json.dumps(body, ensure_ascii=False)


def test_dtm_reports_contours_and_slope(port):
    """Lereng tetap 10 m per 10 m -> 45°; kontur datar sejajar."""
    status, body = _post(port, "/api/terrain/dtm", {
        "grid": {"x0": 0, "y0": 0, "dx": 10, "dy": 10,
                 "z": [[0, 0, 0], [10, 10, 10], [20, 20, 20]]},
        "levels": 3,
    })
    assert status == 200
    assert body["stats"]["min"] == pytest.approx(0.0)
    assert body["stats"]["max"] == pytest.approx(20.0)
    assert len(body["levels"]) == 3
    assert body["slope"]["mean_deg"] == pytest.approx(45.0, abs=1e-9)
    assert body["slope"]["max_deg"] == pytest.approx(45.0, abs=1e-9)


def test_dtm_flat_surface_has_no_contours(port):
    """Permukaan datar: tidak ada kontur, bukan kontur di mana-mana."""
    status, body = _post(port, "/api/terrain/dtm", {
        "grid": {"x0": 0, "y0": 0, "dx": 5, "dy": 5,
                 "z": [[7, 7, 7], [7, 7, 7], [7, 7, 7]]},
        "levels": 4,
    })
    assert status == 200
    assert body["levels"] == []
    assert body["slope"]["max_deg"] == pytest.approx(0.0, abs=1e-9)


def test_dtm_contour_segments_are_world_coordinates(port):
    """Segmen kontur memakai koordinat dunia, bukan indeks sel."""
    _, body = _post(port, "/api/terrain/dtm", {
        "grid": {"x0": 100, "y0": 200, "dx": 10, "dy": 10,
                 "z": [[0, 0, 0], [10, 10, 10], [20, 20, 20]]},
        "levels": 2,
    })
    seg = body["levels"][0]["segments"][0]
    assert min(seg[0], seg[2]) >= 100
    assert min(seg[1], seg[3]) >= 200


def test_dtm_rejects_absurd_level_count(port):
    status, _ = _post(port, "/api/terrain/dtm", {
        "grid": {"x0": 0, "y0": 0, "dx": 1, "dy": 1, "z": [[0, 1], [1, 2]]},
        "levels": 500,
    })
    assert status == 400


# ---- rute GET demo (#02, #03) — dapat diverifikasi di produksi --------------

def test_survey_demo_boundary_is_get_verifiable(port):
    status, body = _get(port, "/api/survey/demo/boundary?width=30&depth=24")
    assert status == 200
    assert body["area"] == pytest.approx(720.0, abs=1e-9)
    assert body["perimeter"] == pytest.approx(108.0, abs=1e-9)


def test_dtm_demo_route_returns_contours_without_post(port):
    status, body = _get(port, "/api/terrain/demo/dtm?n=7&levels=4")
    assert status == 200
    assert body["nx"] == 7 and body["ny"] == 7
    assert len(body["levels"]) == 4
    assert any(l["count"] > 0 for l in body["levels"])
    assert body["slope"]["max_deg"] > 0


# ---- rute jalan (#16) ------------------------------------------------------

def test_road_demo_alignment_route(port):
    status, body = _get(port, "/api/road/demo/alignment?speed_kmh=60&radius=300")
    assert status == 200
    assert body["horizontal"]["total_length"] == pytest.approx(350.0)
    assert body["horizontal"]["curves"][0]["deflection_deg"] == pytest.approx(90.0)
    assert body["sight_distance"]["ssd"] == pytest.approx(85.0, abs=0.1)
    assert body["min_radius"]["radius_min"] == pytest.approx(113.4, abs=0.2)
    assert body["vertical"]["A"] == pytest.approx(3.0)
    assert len(body["checks"]) == 2


def test_road_horizontal_post_scs(port):
    status, body = _post(port, "/api/road/horizontal", {
        "radius": 200, "delta_deg": 45, "speed_kmh": 80, "curve_type": "scs"})
    assert status == 200
    assert body["type"] == "scs"
    assert body["spiral_length"] > 0
    assert body["summary"]["ok"] in (True, False)


def test_road_vertical_never_negative(port):
    status, body = _post(port, "/api/road/vertical", {
        "g1_pct": 2, "g2_pct": -1, "speed_kmh": 60})
    assert status == 200
    assert body["vertical"]["length"] >= 0.0


def test_road_alignment_rejects_bad_points(port):
    status, body = _post(port, "/api/road/alignment", {
        "points": "0,0; 0,0", "radius": 300, "speed_kmh": 60})
    assert status == 400


# ---- master data harga & RAB (#29, #30) ------------------------------------

def test_price_master_demo_route(port):
    status, body = _get(port, "/api/price/master/demo")
    assert status == 200
    assert body["counts"]["materials"] >= 5
    assert body["counts"]["wages"] >= 3
    assert body["counts"]["transports"] >= 1
    assert body["missing_sources"] == []


def test_price_ahsp_demo_includes_items_and_master(port):
    """Rute demo WAJIB mengirim definisi AHSP + master.

    Tanpa `items`/`master`, tombol 'hitung ulang' di layar #30 gagal dengan
    'Cannot read properties of undefined' — bug yang sempat lolos karena
    hanya rute GET yang diuji tanpa memeriksa bentuk responsnya.
    """
    status, body = _get(port, "/api/price/ahsp/demo")
    assert status == 200
    assert "items" in body and len(body["items"]) == 2
    assert "master" in body and body["master"]["materials"]
    assert body["items"][0]["components"], "komponen AHSP harus ikut dikirim"
    assert body["rab"]["grand_total"] > 0


def test_price_rab_route_computes_with_supplied_master(port):
    status, body = _post(port, "/api/price/rab", {
        "master": {
            "materials": [{"code": "SMN", "name": "Semen", "unit": "kg",
                           "unit_price": 1450, "source": "kontrak", "date": "2026-01-15"}],
            "wages": [], "tools": [], "transports": [],
        },
        "items": [{"code": "A", "name": "Beton", "unit": "m3", "source": "AHSP", "date": "2026-01-15",
                   "components": [{"kind": "bahan", "code": "SMN", "coefficient": 350}]}],
        "volumes": {"A": 2}, "ppn_pct": 11, "as_of": "2026-02-01",
    })
    assert status == 200
    assert body["subtotal"] == pytest.approx(2 * 350 * 1450)
    assert body["grand_total"] == pytest.approx(body["subtotal"] * 1.11)
    assert body["freshness"]["ok"] is True


def test_price_rab_rejects_missing_component_price(port):
    status, body = _post(port, "/api/price/rab", {
        "master": {"materials": [], "wages": [], "tools": [], "transports": []},
        "items": [{"code": "A", "name": "X", "unit": "m3", "source": "AHSP", "date": "2026-01-15",
                   "components": [{"kind": "bahan", "code": "HANTU", "coefficient": 1}]}],
        "volumes": {"A": 1},
    })
    assert status == 400
    assert "HANTU" in body["detail"]


def test_price_rab_route_flags_stale_prices(port):
    status, body = _post(port, "/api/price/rab", {
        "master": {
            "materials": [{"code": "SMN", "name": "Semen", "unit": "kg",
                           "unit_price": 1000, "source": "kontrak lama", "date": "2024-01-01"}],
            "wages": [], "tools": [], "transports": [],
        },
        "items": [{"code": "A", "name": "X", "unit": "m3", "source": "AHSP", "date": "2026-01-15",
                   "components": [{"kind": "bahan", "code": "SMN", "coefficient": 1}]}],
        "volumes": {"A": 1}, "as_of": "2026-12-12", "max_age_days": 90,
    })
    assert status == 200
    assert body["freshness"]["ok"] is False
    assert body["freshness"]["stale_count"] == 1


def test_price_master_validate_rejects_unsourced(port):
    status, body = _post(port, "/api/price/master/validate", {
        "materials": [{"code": "SMN", "name": "Semen", "unit": "kg",
                       "unit_price": 1500, "source": "", "date": "2026-01-15"}],
    })
    assert status == 400
    assert "sumber" in body["detail"]


# ---- master data harga ber-versi (#29) -------------------------------------

_ID = {"X-User-Id": "u1", "X-Organization-Id": "orgA", "X-Role": "admin"}
_ENG = {"X-User-Id": "u1", "X-Organization-Id": "orgA", "X-Role": "engineer"}
_VIEW = {"X-User-Id": "u1", "X-Organization-Id": "orgA", "X-Role": "viewer"}


def test_price_versions_require_identity(port):
    """Master harga adalah aset organisasi; anonim tidak boleh membaca."""
    status, body = _get(port, "/api/price/versions")
    assert status == 401
    assert "identitas" in body["detail"]


def test_price_versions_reject_invalid_identity(port):
    status, body = _get(port, "/api/price/versions", headers={
        "X-User-Id": "u1", "X-Organization-Id": "orgA", "X-Role": "raja"})
    assert status == 401


def test_engineer_cannot_write_price_master(port):
    """Pemisahan tugas: penyusun RAB tidak boleh mengubah harga dasarnya.

    Penolakan harus 403 (bukan 500): percobaan akses tidak sah bukan
    kesalahan server, dan menyamarkannya sebagai 500 menyembunyikan niat.
    """
    status, body = _post(port, "/api/price/versions",
                         {"master": {"materials": []}}, headers=_ENG)
    assert status == 403
    assert "harga:write" in body["detail"]


def test_viewer_cannot_write_price_master(port):
    status, body = _post(port, "/api/price/versions",
                         {"master": {"materials": []}}, headers=_VIEW)
    assert status == 403


def test_viewer_may_read_price_master(port):
    """Viewer boleh melihat RAB, jadi izin bacanya harus ada.

    Tanpa Supabase, jawabannya 503 (penyimpanan belum ada) — BUKAN 403.
    503 di sini membuktikan izin lolos dan yang kurang hanyalah basis data.
    """
    status, body = _get(port, "/api/price/versions", headers=_VIEW)
    assert status in (200, 503)
    assert status != 403


def test_price_versions_diff_requires_from_and_to(port):
    status, body = _get(port, "/api/price/versions/diff", headers=_ID)
    assert status == 400
    assert "wajib" in body["detail"]


def test_price_versions_diff_rejects_bad_version(port):
    status, body = _get(port, "/api/price/versions/diff?from=x&to=2", headers=_ID)
    assert status == 400


def test_static_routes_win_over_parameterised(port):
    """Penjaga urutan rute: /versions/diff tidak boleh tertangkap {version}.

    Sebelum diperbaiki, urutan pendaftaran membuat /versions/diff dan
    /versions/summary ditangani sebagai "versi bernama diff" sehingga
    membalas "nomor versi harus bilangan bulat" — pesan yang menyesatkan.
    """
    status, body = _get(port, "/api/price/versions/diff", headers=_ID)
    assert status == 400
    assert "wajib diisi" in body["detail"], (
        "rute diff tidak tercapai — periksa urutan ROUTES")

    status, body = _get(port, "/api/price/versions/summary", headers=_ID)
    assert status in (200, 503), (
        "rute summary tertangkap rute parametrik")
    assert "nomor versi" not in str(body.get("detail", ""))


def test_health_reports_build_identity(port):
    """Penanda build: jumlah rute harus cocok dengan yang terdaftar.

    Tanpa ini, memastikan deployment produksi memuat kode terbaru hanya bisa
    ditebak — dan rute yang butuh header tidak dapat diperiksa dari luar.
    """
    import index  # noqa: WPS433 — modul API yang sama dengan server uji

    status, body = _get(port, "/api/health")
    assert status == 200
    assert body["status"] == "ok"
    b = body["build"]
    assert b["routes"] == len(index.ROUTES)
    assert b["has_price_versions"] is True
    assert "commit" in b
