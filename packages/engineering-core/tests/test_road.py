"""Tes alinyemen jalan (#16) — setiap angka diverifikasi terhadap rumus tangan.

Acuan AASHTO Green Book 2011 dan rumus geometri jalan yang dapat dihitung
ulang dengan kalkulator. Tes ini sengaja menuliskan angka acuannya secara
eksplisit agar kesalahan satuan atau tertukarnya tabel gesek langsung
tertangkap.
"""
from __future__ import annotations

import math

import pytest

from cengine import road


# ---- jari-jari minimum & superelevasi -------------------------------------

def test_min_radius_matches_aashto_80_kmh():
    """V=80, e=8%, f=0,14 → R = 6400/(127·0,22) = 229,06 m."""
    r = road.min_radius(80, 0.08)
    assert r["friction"] == pytest.approx(0.140, abs=1e-9)
    assert r["radius_min"] == pytest.approx(229.06, abs=0.05)


def test_required_superelevation_returns_e_needed():
    """R=200, V=80: e = 6400/(127·200) − 0,14 = 0,25197 − 0,14 = 0,11197."""
    e = road.required_superelevation(200, 80, e_max=0.08)
    assert e["e_required"] == pytest.approx(0.11197, abs=1e-5)
    assert e["e_used"] == pytest.approx(0.08, abs=1e-12)
    assert e["limited_by_e_max"] is True


def test_gentle_curve_needs_no_superelevation():
    """R=1000, V=80: e = 0,0504 − 0,14 < 0 → 0, bukan angka negatif."""
    e = road.required_superelevation(1000, 80, e_max=0.08)
    assert e["e_required"] < 0
    assert e["e_used"] == 0.0
    assert e["no_superelevation_needed"] is True


# ---- tikungan horizontal --------------------------------------------------

def test_simple_curve_geometry_by_hand():
    """R=200, Δ=45°: Tc=82,84; Lc=157,08; Ec=16,48."""
    c = road.horizontal_curve_simple(200, 45)
    assert c["tangent"] == pytest.approx(200 * math.tan(math.radians(22.5)), abs=1e-9)
    assert c["tangent"] == pytest.approx(82.84, abs=0.01)
    assert c["length_curve"] == pytest.approx(157.08, abs=0.01)
    assert c["external"] == pytest.approx(16.48, abs=0.01)


def test_scs_spiral_is_limited_by_geometry_on_sharp_turns():
    """Pada Δ=30° dan R=100, Ls minimum melebihi batas geometri → dipotong."""
    c = road.horizontal_curve_scs(100, 30, 80)
    assert c["spiral_limited_by_geometry"] is True
    assert c["spiral_length"] < c["spiral_min"]
    assert c["length_total"] > 0


def test_scs_total_length_exceeds_simple_arc():
    """Spiral menambah panjang: Ltotal SCS > Lc busur sederhana."""
    scs = road.horizontal_curve_scs(200, 45, 80)
    simple = road.horizontal_curve_simple(200, 45)
    assert scs["length_total"] > simple["length_curve"]
    assert scs["theta_s_deg"] > 0


# ---- jarak pandang henti --------------------------------------------------

def test_ssd_uses_braking_friction_not_lateral():
    """Penjaga regresi: f pengereman (0,31) ≠ f samping (0,14) untuk 80 km/jam.

    Memakai f samping menghasilkan SSD 235,6 m dan K lengkung vertikal
    84 m/% — tiga kali lipat nilai AASHTO.
    """
    s = road.stopping_sight_distance(80, 0)
    assert s["friction"] == pytest.approx(0.31, abs=1e-9)
    assert s["ssd"] == pytest.approx(136.9, abs=0.2)
    assert road.braking_friction(80) > road.design_friction(80)


@pytest.mark.parametrize("v,tabel", [(40, 50), (60, 85), (80, 130), (100, 185)])
def test_ssd_matches_aashto_within_conservative_margin(v, tabel):
    """SSD tidak boleh lebih pendek dari tabel AASHTO (aman = lebih panjang)."""
    ssd = road.stopping_sight_distance(v, 0)["ssd"]
    assert ssd >= tabel - 1.0, f"SSD {v} km/j: {ssd:.1f} < tabel {tabel}"


def test_ssd_grows_uphill_vs_downhill():
    """Menurun memperpanjang jarak pengereman."""
    up = road.stopping_sight_distance(80, +4)["ssd"]
    flat = road.stopping_sight_distance(80, 0)["ssd"]
    down = road.stopping_sight_distance(80, -4)["ssd"]
    assert up < flat < down


def test_ssd_rejects_impossible_downgrade():
    """Kelandaian turun curam membuat f+g ≤ 0,02 → harus ditolak, bukan inf."""
    with pytest.raises(ValueError):
        road.stopping_sight_distance(100, -35)


# ---- lengkung vertikal ----------------------------------------------------

def test_vertical_crest_K_lands_near_aashto():
    """A=5%, S=136,9 m → K ≈ 28,5 m/% (AASHTO 80 km/jam ≈ 26)."""
    ssd = road.stopping_sight_distance(80, 0)["ssd"]
    v = road.vertical_curve(3, -2, ssd)
    assert v["type"] == "crest"
    assert v["A"] == pytest.approx(5.0)
    assert v["K"] == pytest.approx(28.5, abs=0.5)
    assert 20 < v["K"] < 40, "K tidak masuk akal — periksa tabel gesek"


def test_vertical_sag_chosen_when_rising():
    """g1 < g2 → cekung (sag), bukan cembung."""
    v = road.vertical_curve(-2, 3, 137)
    assert v["type"] == "sag"
    assert v["length"] > 0


def test_vertical_curve_zero_change_is_straight():
    v = road.vertical_curve(2, 2, 137)
    assert v["length"] == 0.0
    assert v["A"] == 0.0


# ---- alinyemen poligon ----------------------------------------------------

def test_alignment_azimuth_and_deflection():
    """(0,0)→(120,0) ke timur = azimut 90°; lalu →(120,90) ke utara = 0°.

    Defleksi 90° ke kiri (berbelok berlawanan jarum jam).
    """
    a = road.horizontal_alignment("0,0; 120,0; 120,90")
    assert a["total_length"] == pytest.approx(210.0)
    assert a["chord"] == pytest.approx(math.hypot(120, 90))
    assert a["legs"][0]["azimuth_deg"] == pytest.approx(90.0)
    assert a["legs"][1]["azimuth_deg"] == pytest.approx(0.0)
    c = a["curves"][0]
    assert c["deflection_deg"] == pytest.approx(90.0)
    assert c["side"] == "kiri"


def test_alignment_right_turn_detected():
    a = road.horizontal_alignment("0,0; 100,0; 100,-80")
    assert a["curves"][0]["side"] == "kanan"


def test_alignment_rejects_zero_length_segment():
    with pytest.raises(ValueError):
        road.horizontal_alignment("0,0; 0,0; 10,0")


# ---- pemeriksaan & bundel -------------------------------------------------

def test_sharp_curve_fails_min_radius_check():
    """R=150 pada 80 km/jam < R_min 229 m → pemeriksaan harus GAGAL."""
    curve = road.horizontal_curve_simple(150, 60)
    checks = road.road_checks(curve, 80)
    gov = [c for c in checks if c.name == "Jari-jari minimum"][0]
    assert gov.ok is False
    assert gov.ratio > 1.0


def test_wide_curve_passes_all_checks():
    curve = road.horizontal_curve_simple(500, 30)
    checks = road.road_checks(curve, 60)
    assert all(c.ok for c in checks)


def test_alignment_bundle_is_self_consistent():
    b = road.alignment_bundle("0,0; 200,0; 200,150", radius=300, speed_kmh=60,
                              g1_pct=2, g2_pct=-1)
    assert b["summary"]["ok"] in (True, False)
    assert b["superelevation"]["e_used"] <= 0.08
    assert b["sight_distance"]["ssd"] > 50
    assert b["vertical"]["A"] == pytest.approx(3.0)
    assert len(b["checks"]) == 2


def test_radius_above_minimum_is_reported_honestly():
    """R jauh di atas minimum: rasio < 1, bukan diklaim pas."""
    curve = road.horizontal_curve_simple(1000, 20)
    checks = road.road_checks(curve, 60)
    gov = checks[0]
    assert gov.ok is True
    assert gov.ratio < 0.5


def test_vertical_curve_never_returns_negative_length():
    """Regresi: A=3, S=45 memberi L mentah −129,3 m.

    Rumus S > L menyelesaikan S terhadap L; bila hasilnya negatif berarti
    kelandaian itu sendiri sudah memenuhi jarak pandang. Panjang harus 0
    dan ditandai, bukan dicetak sebagai angka negatif.
    """
    v = road.vertical_curve(2, -1, 45)
    assert v["length_raw"] < 0
    assert v["length"] == 0.0
    assert v["satisfied_by_grades"] is True


@pytest.mark.parametrize("g1,g2", [(3, -2), (5, -4), (-2, 3), (2, 2), (1, 0.99)])
def test_vertical_curve_length_always_non_negative(g1, g2):
    for ssd in (45, 85, 137, 250, 300):
        v = road.vertical_curve(g1, g2, ssd)
        assert v["length"] >= 0.0
        assert "length_raw" in v and "satisfied_by_grades" in v


def test_vertical_curve_shape_is_consistent_for_zero_change():
    """A = 0 harus mengembalikan kunci yang SAMA dengan cabang lain."""
    a = road.vertical_curve(2, 2, 137)
    b = road.vertical_curve(3, -2, 137)
    assert set(a.keys()) == set(b.keys())


def test_ssd_floor_is_reported_not_hidden():
    """Pada 40 km/jam tabel yang menentukan — harus dilaporkan terbuka."""
    s = road.stopping_sight_distance(40, 0)
    assert s["ssd"] == pytest.approx(50.0, abs=0.1)
    assert s["governed_by"] == "tabel AASHTO"
    assert s["ssd_computed"] < s["ssd_table"]


def test_vertical_K_is_null_when_no_curve_needed():
    """K = 0 akan terbaca sebagai lengkung sangat tajam; harus None."""
    v = road.vertical_curve(2, -1, 45)
    assert v["satisfied_by_grades"] is True
    assert v["K"] is None


def test_vertical_K_present_when_curve_exists():
    v = road.vertical_curve(3, -2, 137)
    assert v["satisfied_by_grades"] is False
    assert v["K"] == pytest.approx(v["length"] / v["A"])
