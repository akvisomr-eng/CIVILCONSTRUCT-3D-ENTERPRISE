"""Verifikasi desain beton bertulang SNI 2847:2019.

Nilai acuan dihitung manual dan ditulis di komentar, sehingga tes membuktikan
kebenaran rumus — bukan hanya bahwa fungsinya berjalan.
"""
from __future__ import annotations

import math

import pytest

from cengine import concrete


# ---------------------------------------------------------------------------
# Material
# ---------------------------------------------------------------------------
def test_beta1_at_and_below_28mpa_is_085():
    assert concrete.beta1(20) == pytest.approx(0.85)
    assert concrete.beta1(28) == pytest.approx(0.85)


def test_beta1_decreases_by_005_per_7mpa():
    # 35 MPa: 0.85 − 0.05·(35−28)/7 = 0.80
    assert concrete.beta1(35) == pytest.approx(0.80)


def test_beta1_floor_is_065():
    assert concrete.beta1(60) == pytest.approx(0.65)
    assert concrete.beta1(100) == pytest.approx(0.65)


def test_concrete_modulus_normal_weight():
    # 4700·√30 = 25 743.0 MPa
    assert concrete.concrete_modulus(30) == pytest.approx(4700 * math.sqrt(30))
    assert concrete.concrete_modulus(25) == pytest.approx(23_500.0)


# ---------------------------------------------------------------------------
# 22.2 — Lentur
# ---------------------------------------------------------------------------
def test_flexure_matches_hand_calculation():
    """Balok 300×500, fc'=30, fy=420, 3D19, selimut 40, sengkang D10.

    d = 500 − 40 − 10 − 19/2 = 440.5 mm
    As = 3·π/4·19² = 850.6 mm²
    a = 850.6·420/(0.85·30·300) = 46.71 mm
    Mn = 850.6·420·(440.5 − 46.71/2) = 148.99 kN·m
    φMn = 0.90·Mn = 134.1 kN·m
    """
    res = concrete.flexure_rectangular(
        fc=30, fy=420, b=300, h=500, cover=40,
        bar_diameter=19, n_bars=3, demand=100e6,
    )
    d = 500 - 40 - 10 - 19 / 2
    As = 3 * math.pi * 19 ** 2 / 4
    a = As * 420 / (0.85 * 30 * 300)
    Mn = As * 420 * (d - a / 2)

    assert res["d"] == pytest.approx(d)
    assert res["As"] == pytest.approx(As, rel=1e-9)
    assert res["a"] == pytest.approx(a, rel=1e-9)
    assert res["Mn"] == pytest.approx(Mn, rel=1e-9)
    assert res["phi_Mn"] == pytest.approx(0.90 * Mn, rel=1e-9)
    assert res["summary"]["ok"] is True


def test_flexure_reports_understrength_when_demand_exceeds_capacity():
    res = concrete.flexure_rectangular(
        fc=30, fy=420, b=300, h=500, cover=40, bar_diameter=19, n_bars=3,
        demand=500e6,
    )
    assert res["summary"]["ok"] is False


def test_flexure_flags_over_reinforcement():
    """Tulangan berlebih harus DIPERINGATKAN, bukan lolos diam-diam."""
    res = concrete.flexure_rectangular(
        fc=30, fy=420, b=300, h=500, cover=40, bar_diameter=25, n_bars=8,
    )
    assert res["warning"] is not None
    assert res["tension_controlled"] is False


def test_flexure_minimum_reinforcement_enforced():
    """1D10 pada balok besar jauh di bawah ρmin -> gagal."""
    res = concrete.flexure_rectangular(
        fc=30, fy=420, b=400, h=700, cover=40, bar_diameter=10, n_bars=1,
    )
    check = next(c for c in res["checks"] if "minimum" in c.name.lower())
    assert check.ok is False


def test_flexure_rejects_impossible_geometry():
    """Selimut + sengkang melebihi tinggi: d <= 0, harus ditolak."""
    with pytest.raises(ValueError):
        concrete.flexure_rectangular(
            fc=30, fy=420, b=300, h=60, cover=40,
            bar_diameter=25, n_bars=4, stirrup_diameter=12,
        )


def test_flexure_accepts_tight_but_valid_geometry():
    """h=100 dengan selimut 40 masih menyisakan d > 0: bukan galat."""
    res = concrete.flexure_rectangular(
        fc=30, fy=420, b=300, h=100, cover=40,
        bar_diameter=19, n_bars=2, stirrup_diameter=10,
    )
    assert res["d"] == pytest.approx(100 - 40 - 10 - 9.5)
    assert res["d"] > 0


# ---------------------------------------------------------------------------
# 22.5 — Geser
# ---------------------------------------------------------------------------
def test_shear_concrete_contribution_matches_22_5_5_1():
    """Vc = 0.17·√30·300·440 = 0.17·5.477·300·440 ≈ 122 942 N."""
    res = concrete.shear_beam(fc=30, fy=420, b=300, d=440)
    expected = 0.17 * math.sqrt(30) * 300 * 440
    assert res["Vc"] == pytest.approx(expected, rel=1e-9)
    assert res["Vs"] == 0.0
    assert res["phi_Vn"] == pytest.approx(0.75 * expected)


def test_shear_stirrups_add_vs():
    """Av=157 mm² (2D10), fyt=420, d=440, s=150 -> Vs = 157·420·440/150."""
    res = concrete.shear_beam(
        fc=30, fy=420, b=300, d=440,
        stirrup_area=157, stirrup_spacing=150,
    )
    expected_vs = 157 * 420 * 440 / 150
    assert res["Vs"] == pytest.approx(expected_vs, rel=1e-9)
    assert res["phi_Vn"] > 0.75 * res["Vc"]


def test_shear_rejects_excessive_vs():
    """Vs terlalu besar -> harus dinyatakan, bukan diterima."""
    res = concrete.shear_beam(
        fc=30, fy=420, b=300, d=440,
        stirrup_area=2000, stirrup_spacing=50,
    )
    assert any("melebihi" in n.lower() or "melampaui" in n.lower() for n in res["notes"])


# ---------------------------------------------------------------------------
# 22.6 — Geser pons
# ---------------------------------------------------------------------------
def test_punching_bo_is_perimeter_at_d_over_2():
    """bo = 2(b1 + b2 + 2d) untuk kolom interior."""
    res = concrete.punching_shear(fc=30, d=200, b1=400, b2=400)
    assert res["bo"] == pytest.approx(2 * (400 + 400 + 2 * 200))
    assert res["beta_c"] == pytest.approx(1.0)


def test_punching_governing_expression_for_square_column():
    """Kolom persegi -> βc=1, suku kedua = 0.51√fc' (tidak menentukan).

    αs·d/bo = 40·200/2400 = 3.33 -> 0.083·(2+3.33)√fc' = 0.4425√fc'
    min(0.33, 0.51, 0.4425) = 0.33 -> 0.33√fc' yang menentukan.
    """
    res = concrete.punching_shear(fc=30, d=200, b1=400, b2=400)
    vc1 = 0.33 * math.sqrt(30)
    vc2 = 0.17 * (1 + 2 / 1.0) * math.sqrt(30)
    vc3 = 0.083 * (2 + 40 * 200 / 2400) * math.sqrt(30)
    assert res["vc"] == pytest.approx(min(vc1, vc2, vc3))


def test_punching_elongated_column_reduces_vc2():
    """Kolom memanjang (βc besar) menurunkan suku 0.17(1+2/βc)√fc'."""
    square = concrete.punching_shear(fc=30, d=200, b1=400, b2=400)
    long = concrete.punching_shear(fc=30, d=200, b1=1200, b2=300)
    assert long["beta_c"] > square["beta_c"]
    assert long["vc"] <= square["vc"] * 1.0001


# ---------------------------------------------------------------------------
# Orkestrasi
# ---------------------------------------------------------------------------
def test_design_beam_combines_flexure_and_shear():
    res = concrete.design_beam(
        fc=30, fy=420, b=300, h=500, cover=40, bar_diameter=19, n_bars=3,
        M=100e6, V=80e3, stirrup_area=157, stirrup_spacing=150,
    )
    clauses = {c.clause for c in res["checks"]}
    assert "22.2" in clauses
    assert "22.5" in clauses
    assert res["standard"].startswith("SNI 2847")


def test_design_beam_carries_warning_forward():
    res = concrete.design_beam(
        fc=30, fy=420, b=300, h=500, cover=40, bar_diameter=25, n_bars=8,
        M=50e6,
    )
    assert res["warnings"], "Peringatan tulangan berlebih harus diteruskan"


def test_design_beam_states_what_it_does_not_cover():
    res = concrete.design_beam(
        fc=30, fy=420, b=300, h=500, cover=40, bar_diameter=19, n_bars=3, M=50e6,
    )
    joined = " ".join(res["notes"]).lower()
    assert "panjang penyaluran" in joined
    assert "kegempaan" in joined
