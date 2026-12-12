"""Verifikasi pemeriksaan baja SNI 1729:2020 terhadap nilai yang dapat dihitung tangan.

Setiap hasil dibandingkan dengan perhitungan manual yang ditulis di komentar,
sehingga tes membuktikan *kebenaran rumus*, bukan sekadar bahwa fungsi berjalan.
"""
from __future__ import annotations

import math

import pytest

from cengine import steel
from cengine.sections import build_standard_library


# ---------------------------------------------------------------------------
# D2 — Tarik
# ---------------------------------------------------------------------------
def test_tension_yield_matches_hand_calculation():
    """Fy=250 MPa, Ag=5000 mm² -> φPn = 0.90·250·5000 = 1 125 000 N."""
    res = steel.tension(Fy=250, Fu=400, Ag=5000, demand=1_000_000)
    c = res["checks"][0]
    assert c.capacity == pytest.approx(1_125_000.0)
    assert c.ok is True


def test_tension_rupture_governs_when_net_area_is_small():
    """An kecil: patah netto menentukan, bukan leleh bruto."""
    res = steel.tension(Fy=250, Fu=400, Ag=5000, An=1000, U=0.9)
    rupture = res["checks"][1]
    # φ·Fu·U·An = 0.75·400·0.9·1000 = 270 000
    assert rupture.capacity == pytest.approx(270_000.0)
    # Patah netto punya rasio terbesar -> ia yang menentukan.
    assert res["summary"]["governing"]["clause"] == "D2-2"


def test_tension_without_net_area_states_the_gap_honestly():
    res = steel.tension(Fy=250, Fu=400, Ag=5000)
    assert len(res["checks"]) == 1
    assert any("patah netto" in n.lower() for n in res["notes"])


def test_tension_failure_detected():
    res = steel.tension(Fy=250, Fu=400, Ag=5000, demand=2_000_000)
    assert res["summary"]["ok"] is False


# ---------------------------------------------------------------------------
# E3 — Tekan
# ---------------------------------------------------------------------------
def test_compression_elastic_branch_uses_e3_3():
    """Lc/r besar -> cabang elastis, Fcr = 0.877·Fe."""
    Lc, r, Fy = 6000.0, 30.0, 250.0
    res = steel.compression(Fy=Fy, Ag=5000, r=r, Lc=Lc)
    sl = Lc / r  # 200
    Fe = math.pi ** 2 * 200_000 / sl ** 2
    assert res["branch"].startswith("elastis")
    assert res["fcr"] == pytest.approx(0.877 * Fe)
    assert res["checks"][0].capacity == pytest.approx(0.90 * 0.877 * Fe * 5000)


def test_compression_inelastic_branch_uses_e3_2():
    """Lc/r kecil -> cabang inelastis, Fcr = 0.658^(Fy/Fe)·Fy."""
    Lc, r, Fy = 2000.0, 60.0, 250.0
    res = steel.compression(Fy=Fy, Ag=5000, r=r, Lc=Lc)
    sl = Lc / r
    Fe = math.pi ** 2 * 200_000 / sl ** 2
    assert res["branch"].startswith("inelastis")
    assert res["fcr"] == pytest.approx((0.658 ** (Fy / Fe)) * Fy)


def test_compression_slenderness_limit_is_4_71_sqrt_E_over_Fy():
    res = steel.compression(Fy=250, Ag=5000, r=50, Lc=3000)
    assert res["slenderness_limit"] == pytest.approx(4.71 * math.sqrt(200_000 / 250))


def test_compression_fcr_never_exceeds_fy():
    """Batas fisik: tegangan kritis tidak boleh melampaui leleh."""
    res = steel.compression(Fy=250, Ag=5000, r=100, Lc=1.0)
    assert res["fcr"] <= 250.0 * 1.0001


# ---------------------------------------------------------------------------
# F2 — Lentur
# ---------------------------------------------------------------------------
def test_flexure_plastic_zone_gives_mp():
    """Lb sangat pendek -> Mn = Mp = Fy·Zx."""
    res = steel.flexure(Fy=250, Sx=1_000_000, Zx=1_200_000, Iy=20_000_000,
                        ry=50, Lb=100)
    assert res["Mn"] == pytest.approx(250 * 1_200_000)
    assert res["zone"].startswith("plastis")


def test_flexure_never_exceeds_mp_in_transition():
    res = steel.flexure(Fy=250, Sx=1_000_000, Zx=1_200_000, Iy=20_000_000,
                        ry=50, Lb=3000)
    assert res["Mn"] <= res["Mp"] + 1e-6


def test_flexure_long_span_is_weaker_than_mp():
    """Lb panjang -> tekuk torsi-lateral menurunkan kapasitas."""
    short = steel.flexure(Fy=250, Sx=1_000_000, Zx=1_200_000, Iy=20_000_000,
                          ry=50, Lb=100)
    long = steel.flexure(Fy=250, Sx=1_000_000, Zx=1_200_000, Iy=20_000_000,
                         ry=50, Lb=12_000)
    assert long["Mn"] < short["Mn"]


def test_flexure_lp_matches_f2_5():
    res = steel.flexure(Fy=250, Sx=1_000_000, Zx=1_200_000, Iy=20_000_000,
                        ry=50, Lb=100)
    assert res["Lp"] == pytest.approx(1.76 * 50 * math.sqrt(200_000 / 250))


def test_flexure_lr_greater_than_lp():
    """Konsistensi fisik: batas elastis harus di atas batas plastis."""
    res = steel.flexure(Fy=250, Sx=1_000_000, Zx=1_200_000, Iy=20_000_000,
                        ry=50, Lb=100, J=5_000_000, ho=400)
    assert res["Lr"] > res["Lp"]


# ---------------------------------------------------------------------------
# G2 — Geser
# ---------------------------------------------------------------------------
def test_shear_plastic_gives_full_cv():
    """h/tw kecil -> Cv = 1.0, φVn = 1.00·0.6·Fy·Aw."""
    res = steel.shear(Fy=250, Aw=4000, h=400, tw=10)
    assert res["Cv"] == pytest.approx(1.0)
    # 0.6·250·4000 = 600 000
    assert res["checks"][0].capacity == pytest.approx(600_000.0)


def test_shear_slender_web_reduces_capacity():
    slender = steel.shear(Fy=250, Aw=4000, h=2000, tw=5)
    stocky = steel.shear(Fy=250, Aw=4000, h=400, tw=10)
    assert slender["Cv"] < 1.0
    assert slender["checks"][0].capacity < stocky["checks"][0].capacity


def test_shear_cv_formula_matches_g2_elastic():
    Fy, h, tw = 250.0, 2000.0, 5.0
    res = steel.shear(Fy=Fy, Aw=4000, h=h, tw=tw)
    ratio = h / tw
    expected = 1.10 * math.sqrt(5.34 * 200_000 / Fy) / ratio
    assert res["Cv"] == pytest.approx(expected)


# ---------------------------------------------------------------------------
# Orkestrasi
# ---------------------------------------------------------------------------
def test_design_member_runs_every_applicable_check():
    res = steel.design_member(
        Fy=250, Fu=400, Ag=5000, Sx=1e6, Zx=1.2e6, Iy=2e7, ry=50, r=60,
        Lc=3000, Lb=2000, Aw=4000, h=400, tw=10,
        P=200_000, M=50_000_000, V=100_000,
    )
    clauses = {c.clause for c in res["checks"]}
    assert {"E3", "F2", "G2"} <= clauses
    assert res["standard"].startswith("SNI 1729")


def test_design_member_says_what_it_does_not_cover():
    res = steel.design_member(
        Fy=250, Fu=400, Ag=5000, Sx=1e6, Zx=1.2e6, Iy=2e7, ry=50, r=60,
        Lc=3000, Lb=2000, Aw=4000, h=400, tw=10, P=1000, M=1e6, V=1000,
    )
    joined = " ".join(res["notes"]).lower()
    assert "h1" in joined, "Interaksi aksial-lentur harus dinyatakan tidak tercakup"


def test_design_member_switches_to_tension_for_negative_p():
    res = steel.design_member(
        Fy=250, Fu=400, Ag=5000, Sx=1e6, Zx=1.2e6, Iy=2e7, ry=50, r=60,
        Lc=3000, Lb=2000, Aw=4000, h=400, tw=10, P=-100_000,
    )
    assert {c.clause for c in res["checks"]} == {"D2-1"}


# ---------------------------------------------------------------------------
# Integrasi dengan pustaka penampang nyata
# ---------------------------------------------------------------------------
def test_checks_against_real_library_section():
    """Profil W250x73 dari pustaka: dimensi nyata, hasil harus wajar."""
    lib = build_standard_library()
    sec = lib["W250x73"]
    # d ≈ 253 mm, bf ≈ 254 mm, tf ≈ 8.6 mm, tw ≈ 8.6 mm (nominal)
    d = sec.dims.get("d", 253.0)
    res = steel.design_member(
        Fy=250, Fu=400,
        Ag=sec.A, Sx=sec.Sz, Zx=sec.Sz * 1.12, Iy=sec.Iy, ry=sec.ry,
        r=sec.ry, Lc=6000, Lb=6000,
        Aw=(d - 2 * sec.dims.get("tf", 8.6)) * sec.dims.get("tw", 8.6),
        h=d - 2 * sec.dims.get("tf", 8.6), tw=sec.dims.get("tw", 8.6),
        P=300_000, M=80_000_000, V=150_000, J=sec.J, ho=d,
    )
    assert res["summary"]["count"] >= 3
    assert isinstance(res["summary"]["ok"], bool)


def test_invalid_input_rejected():
    with pytest.raises(ValueError):
        steel.tension(Fy=-250, Fu=400, Ag=5000)
    with pytest.raises(ValueError):
        steel.compression(Fy=250, Ag=0, r=50, Lc=3000)
    with pytest.raises(ValueError):
        steel.shear(Fy=250, Aw=4000, h=0, tw=0)


# ---------------------------------------------------------------------------
# Pemilihan pemeriksaan yang menentukan
# ---------------------------------------------------------------------------
def test_governing_picks_smallest_capacity_when_no_demand():
    """Tanpa permintaan beban, yang menentukan = kapasitas terkecil.

    Regresi: sebelumnya rasio semua nol sehingga pemilihan jatuh ke entri
    pertama (kapasitas besar), yang justru menyesatkan.
    """
    res = steel.tension(Fy=250, Fu=400, Ag=5000, An=1000, U=0.9)
    gov = res["summary"]["governing"]
    assert gov["capacity"] == pytest.approx(270_000.0)
    assert res["summary"]["min_capacity"] == pytest.approx(270_000.0)


def test_governing_picks_largest_ratio_when_demand_present():
    """Dengan beban besar, yang menentukan = rasio terbesar."""
    res = steel.tension(Fy=250, Fu=400, Ag=5000, An=1000, U=0.9, demand=200_000)
    gov = res["summary"]["governing"]
    # 200 000 / 270 000 = 0.741 (D2-2) vs 200 000 / 1 125 000 = 0.178 (D2-1)
    assert gov["clause"] == "D2-2"
    assert gov["ratio"] == pytest.approx(200_000 / 270_000)
