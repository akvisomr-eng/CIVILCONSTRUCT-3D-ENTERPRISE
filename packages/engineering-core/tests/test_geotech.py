"""Verifikasi geoteknik terhadap tabel dan rumus yang dapat dicek tangan."""
from __future__ import annotations

import math

import pytest

from cengine import geotech


# ---------------------------------------------------------------------------
# Faktor daya dukung Terzaghi
# ---------------------------------------------------------------------------
def test_terzaghi_nc_nq_match_standard_tables():
    """Nc dan Nq analitis harus cocok tabel Terzaghi.

    Tabel standar: φ=0 -> Nc=5.14, Nq=1.0
                   φ=30 -> Nc≈37.2, Nq≈22.5
    """
    f0 = geotech.terzaghi_factors(0)
    assert f0["Nc"] == pytest.approx(5.14)
    assert f0["Nq"] == pytest.approx(1.0)

    f30 = geotech.terzaghi_factors(30)
    assert f30["Nc"] == pytest.approx(37.2, abs=0.3)
    assert f30["Nq"] == pytest.approx(22.5, abs=0.3)


def test_terzaghi_ngamma_within_10_percent_of_table():
    """Nγ bentuk (Nq−1)·tan(1.4φ) mendekati tabel Terzaghi.

    Tabel: φ=30 -> ~19.7 ; φ=35 -> ~42.4
    """
    f30 = geotech.terzaghi_factors(30)
    f35 = geotech.terzaghi_factors(35)
    assert f30["Ngamma"] == pytest.approx(19.7, rel=0.10)
    assert f35["Ngamma"] == pytest.approx(42.4, rel=0.10)


def test_terzaghi_factors_increase_with_phi():
    vals = [geotech.terzaghi_factors(p) for p in (0, 10, 20, 30, 40)]
    assert all(a["Nc"] < b["Nc"] for a, b in zip(vals, vals[1:]))
    assert all(a["Nq"] < b["Nq"] for a, b in zip(vals, vals[1:]))
    ng = [v["Ngamma"] for v in vals]
    assert all(a < b for a, b in zip(ng, ng[1:]))


def test_terzaghi_rejects_out_of_range_phi():
    with pytest.raises(ValueError):
        geotech.terzaghi_factors(60)
    with pytest.raises(ValueError):
        geotech.terzaghi_factors(-5)


# ---------------------------------------------------------------------------
# Daya dukung dangkal
# ---------------------------------------------------------------------------
def test_bearing_capacity_strip_matches_formula():
    """c=10, φ=30, γ=18, B=2, Df=1.5, jalur menerus.

    qu = c·Nc + γ·Df·Nq + 0.5·γ·B·Nγ
    """
    N = geotech.terzaghi_factors(30)
    res = geotech.bearing_capacity_terzaghi(
        c=10, phi_deg=30, gamma=18, B=2, Df=1.5, shape="strip", factor_of_safety=3,
    )
    expected = 10 * N["Nc"] + 18 * 1.5 * N["Nq"] + 0.5 * 18 * 2 * N["Ngamma"]
    assert res["qu"] == pytest.approx(expected, rel=1e-9)
    assert res["q_all"] == pytest.approx(expected / 3)


def test_bearing_capacity_shape_factors_differ():
    base = dict(c=10, phi_deg=30, gamma=18, B=2, Df=1.5, factor_of_safety=3)
    strip = geotech.bearing_capacity_terzaghi(**base, shape="strip")
    square = geotech.bearing_capacity_terzaghi(**base, shape="square")
    circle = geotech.bearing_capacity_terzaghi(**base, shape="circle")
    assert square["qu"] != strip["qu"]
    assert circle["qu"] != square["qu"]


def test_bearing_capacity_safety_factor_reduces_allowable():
    a = geotech.bearing_capacity_terzaghi(c=10, phi_deg=30, gamma=18, B=2, Df=1.5, factor_of_safety=2)
    b = geotech.bearing_capacity_terzaghi(c=10, phi_deg=30, gamma=18, B=2, Df=1.5, factor_of_safety=4)
    assert b["q_all"] < a["q_all"]


def test_bearing_capacity_demand_check():
    ok = geotech.bearing_capacity_terzaghi(c=10, phi_deg=30, gamma=18, B=2, Df=1.5, demand=100)
    fail = geotech.bearing_capacity_terzaghi(c=10, phi_deg=30, gamma=18, B=2, Df=1.5, demand=10_000)
    assert ok["summary"]["ok"] is True
    assert fail["summary"]["ok"] is False


def test_bearing_capacity_states_groundwater_gap():
    res = geotech.bearing_capacity_terzaghi(c=0, phi_deg=30, gamma=18, B=2, Df=1.5)
    joined = " ".join(res["notes"]).lower()
    assert "muka air" in joined


# ---------------------------------------------------------------------------
# Penurunan elastis
# ---------------------------------------------------------------------------
def test_elastic_settlement_matches_formula():
    """s = q·B·(1−ν²)·I/Es ; persegi fleksibel I=0.82."""
    res = geotech.elastic_settlement(q=200, B=2, Es=20_000, nu=0.3, shape="square")
    expected = 200 * 2 * (1 - 0.09) * 0.82 / 20_000
    assert res["settlement"] == pytest.approx(expected, rel=1e-9)


def test_rigid_footing_settles_less_than_flexible():
    flexible = geotech.elastic_settlement(q=200, B=2, Es=20_000, flexible=True)
    rigid = geotech.elastic_settlement(q=200, B=2, Es=20_000, flexible=False)
    assert rigid["settlement"] < flexible["settlement"]


def test_elastic_settlement_rejects_bad_poisson():
    with pytest.raises(ValueError):
        geotech.elastic_settlement(q=200, B=2, Es=20_000, nu=0.6)


# ---------------------------------------------------------------------------
# Tekanan tanah
# ---------------------------------------------------------------------------
def test_rankine_coefficients_for_30_degrees():
    """Ka = (1−sin30)/(1+sin30) = 0.5/1.5 = 1/3 ; Kp = 3."""
    k = geotech.rankine_coefficients(30)
    assert k["Ka"] == pytest.approx(1 / 3, rel=1e-9)
    assert k["Kp"] == pytest.approx(3.0, rel=1e-9)


def test_rankine_ka_times_kp_equals_one():
    for phi in (0, 15, 25, 35, 45):
        k = geotech.rankine_coefficients(phi)
        assert k["Ka"] * k["Kp"] == pytest.approx(1.0, rel=1e-9)


def test_lateral_pressure_matches_rankine():
    """Pa = 0.5·Ka·γ·H² ; H=4, γ=18, φ=30."""
    res = geotech.lateral_earth_pressure(phi_deg=30, gamma=18, H=4)
    ka = 1 / 3
    assert res["Pa_soil"] == pytest.approx(0.5 * ka * 18 * 16)
    assert res["lever_arm"] == pytest.approx(4 / 3)


def test_lateral_pressure_includes_surcharge():
    without = geotech.lateral_earth_pressure(phi_deg=30, gamma=18, H=4)
    with_q = geotech.lateral_earth_pressure(phi_deg=30, gamma=18, H=4, surcharge=10)
    assert with_q["Pa"] > without["Pa"]
    assert with_q["Pa_surcharge"] == pytest.approx((1 / 3) * 10 * 4)


def test_lateral_pressure_with_water_adds_hydrostatic():
    dry = geotech.lateral_earth_pressure(phi_deg=30, gamma=18, H=4)
    wet = geotech.lateral_earth_pressure(phi_deg=30, gamma=18, H=4, water_depth=2)
    assert wet["Pa_water"] > 0
    assert wet["Pa"] != dry["Pa"]


# ---------------------------------------------------------------------------
# Stabilitas lereng
# ---------------------------------------------------------------------------
def test_infinite_slope_dry_friction_only():
    """FS = tanφ/tanβ ; φ=35, β=30."""
    res = geotech.infinite_slope_fs(beta_deg=30, phi_deg=35)
    assert res["factor_of_safety"] == pytest.approx(
        math.tan(math.radians(35)) / math.tan(math.radians(30)), rel=1e-9
    )


def test_slope_fs_increases_with_phi():
    low = geotech.infinite_slope_fs(beta_deg=30, phi_deg=25)
    high = geotech.infinite_slope_fs(beta_deg=30, phi_deg=40)
    assert high["factor_of_safety"] > low["factor_of_safety"]


def test_slope_fs_decreases_with_steeper_angle():
    flat = geotech.infinite_slope_fs(beta_deg=20, phi_deg=35)
    steep = geotech.infinite_slope_fs(beta_deg=40, phi_deg=35)
    assert steep["factor_of_safety"] < flat["factor_of_safety"]


def test_slope_fs_cohesion_adds_resistance():
    no_c = geotech.infinite_slope_fs(beta_deg=30, phi_deg=30, c=0, depth=2)
    with_c = geotech.infinite_slope_fs(beta_deg=30, phi_deg=30, c=20, depth=2)
    assert with_c["factor_of_safety"] > no_c["factor_of_safety"]


def test_slope_submerged_reduces_gamma():
    dry = geotech.infinite_slope_fs(beta_deg=30, phi_deg=30, gamma=20)
    wet = geotech.infinite_slope_fs(beta_deg=30, phi_deg=30, gamma=20, submerged=True)
    assert wet["gamma_used"] == pytest.approx(20 - 9.81)


def test_slope_rejects_invalid_angles():
    with pytest.raises(ValueError):
        geotech.infinite_slope_fs(beta_deg=0, phi_deg=30)
    with pytest.raises(ValueError):
        geotech.infinite_slope_fs(beta_deg=30, phi_deg=95)


# ---------------------------------------------------------------------------
# Tiang
# ---------------------------------------------------------------------------
def test_pile_capacity_matches_formula():
    """D=0.4 m, L=10 m, fs=30 kPa, qb=500 kPa.

    Qs = π·0.4·10·30 = 376.99 kN
    Qb = (π/4)·0.16·500 = 62.83 kN
    """
    res = geotech.pile_capacity_single(
        diameter=0.4, length=10, skin_friction=30, end_bearing=500,
    )
    assert res["Qs"] == pytest.approx(math.pi * 0.4 * 10 * 30, rel=1e-9)
    assert res["Qb"] == pytest.approx(math.pi * 0.16 / 4 * 500, rel=1e-9)
    assert res["Q_all"] == pytest.approx(res["Qu"] / 2.5, rel=1e-9)


def test_pile_capacity_declares_inputs_are_user_supplied():
    res = geotech.pile_capacity_single(
        diameter=0.4, length=10, skin_friction=30, end_bearing=500,
    )
    joined = " ".join(res["notes"]).lower()
    assert "input" in joined
    assert "spt" in joined


def test_pile_capacity_demand_check():
    res = geotech.pile_capacity_single(
        diameter=0.4, length=10, skin_friction=30, end_bearing=500, demand=10_000,
    )
    assert res["summary"]["ok"] is False


# ---------------------------------------------------------------------------
# Grup tiang (#12)
# ---------------------------------------------------------------------------
def test_pile_group_efficiency_matches_hand_calculation():
    """η Converse-Labarre untuk 2x2, D=0,4 m, s=1,2 m harus 0,7952."""
    from cengine import geotech

    r = geotech.pile_group_capacity(
        diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
        n_rows=2, n_cols=2, spacing=1.2,
    )
    import math

    theta = math.degrees(math.atan(0.4 / 1.2))
    expected = 1 - theta * 2 * 2 / (90 * 4)
    assert r["efficiency"] == pytest.approx(expected, abs=1e-12)
    assert r["n_pile"] == 4


def test_pile_group_block_failure_matches_hand_calculation():
    """Blok 1,6 x 1,6 m: 2·(1,6+1,6)·12·30 + 1,6²·2000 = 7.424 kN."""
    from cengine import geotech

    r = geotech.pile_group_capacity(
        diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
        n_rows=2, n_cols=2, spacing=1.2,
    )
    assert r["group_ultimate_block_kN"] == pytest.approx(7424.0, abs=1e-6)


def test_pile_group_governing_is_the_smaller_mechanism():
    from cengine import geotech

    r = geotech.pile_group_capacity(
        diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
        n_rows=2, n_cols=2, spacing=1.2,
    )
    assert r["group_ultimate_kN"] == min(
        r["group_ultimate_individual_kN"], r["group_ultimate_block_kN"])
    assert r["governing"] == (
        "individual"
        if r["group_ultimate_individual_kN"] <= r["group_ultimate_block_kN"]
        else "blok"
    )


def test_pile_group_rejects_too_tight_spacing():
    """s < 2,5·D ditolak — gesekan selimut bertumpang tindih."""
    from cengine import geotech

    with pytest.raises(ValueError, match="2,5"):
        geotech.pile_group_capacity(
            diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
            n_rows=2, n_cols=2, spacing=0.8,
        )


def test_pile_group_rejects_fractional_count():
    from cengine import geotech

    with pytest.raises(ValueError, match="bilangan bulat"):
        geotech.pile_group_capacity(
            diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
            n_rows=2.5, n_cols=2, spacing=1.2,
        )


def test_pile_group_efficiency_drops_with_more_rows():
    """Efisiensi turun saat jumlah tiang bertambah (lebih banyak tumpang tindih)."""
    from cengine import geotech

    small = geotech.pile_group_capacity(
        diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
        n_rows=2, n_cols=2, spacing=1.2)
    large = geotech.pile_group_capacity(
        diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
        n_rows=4, n_cols=4, spacing=1.2)
    assert large["efficiency"] < small["efficiency"]
    assert 0.0 < large["efficiency"] <= 1.0


def test_pile_group_single_row_single_column_equals_efficiency_one():
    """m=n=1: tidak ada tumpang tindih, η harus 1."""
    from cengine import geotech

    r = geotech.pile_group_capacity(
        diameter=0.4, length=12, skin_friction=30, end_bearing=2000,
        n_rows=1, n_cols=1, spacing=1.2)
    assert r["efficiency"] == pytest.approx(1.0, abs=1e-12)
    assert r["group_ultimate_individual_kN"] == pytest.approx(
        r["single_pile_ultimate_kN"], rel=1e-12)
