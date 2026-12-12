"""Verifikasi desain seismik SNI 1726:2019 (#14).

Fokus uji bukan "apakah angkanya keluar", melainkan **apakah angkanya benar**:

* Bentuk kurva spektrum diuji pada titik yang dapat dihitung tangan.
* Partisipasi modal diuji terhadap batas fisika: ``ΣMeff ≤ 100 %``. Tiga
  kesalahan nyata pernah lolos ke sini — pencampuran arah, energi vs
  perpindahan, dan massa nodal lumped vs matriks massa konsisten — dan
  semuanya menghasilkan angka yang "tampak wajar" satu per satu.
* Geser dasar diuji terhadap hitungan tangan ``Cs·W``.
"""
from __future__ import annotations

import math

import pytest

from cengine import demo_projects, seismic
from cengine.structural.solver import DirectStiffnessSolver


# ---------------------------------------------------------------------------
# Spektrum respons
# ---------------------------------------------------------------------------
def test_spectrum_periods_from_sds_sd1():
    t0, ts = seismic.design_spectrum_periods(1.0, 0.6)
    assert t0 == pytest.approx(0.12)     # 0,2 · 0,6/1,0
    assert ts == pytest.approx(0.6)      # 0,6/1,0


def test_spectrum_starts_at_04_sds():
    """Pada T = 0, Sa = 0,4·SDS (titik awal cabang naik)."""
    r = seismic.design_spectral_acceleration(0.0, sds=1.0, sd1=0.6)
    assert r["Sa_over_g"] == pytest.approx(0.4)


def test_spectrum_plateau_equals_sds():
    for t in (0.12, 0.3, 0.6):
        r = seismic.design_spectral_acceleration(t, sds=1.0, sd1=0.6)
        assert r["Sa_over_g"] == pytest.approx(1.0)


def test_spectrum_rising_branch_is_linear():
    """Setengah jalan dari 0 ke T0 memberi 0,4 + 0,6·0,5 = 0,7·SDS."""
    r = seismic.design_spectral_acceleration(0.06, sds=1.0, sd1=0.6)
    assert r["Sa_over_g"] == pytest.approx(0.7)


def test_spectrum_decaying_branch_is_sd1_over_t():
    r = seismic.design_spectral_acceleration(1.2, sds=1.0, sd1=0.6)
    assert r["Sa_over_g"] == pytest.approx(0.5)      # 0,6/1,2


def test_spectrum_long_period_uses_tl():
    """T > TL: Sa = SD1·TL/T²."""
    r = seismic.design_spectral_acceleration(8.0, sds=1.0, sd1=0.6, tl=4.0)
    assert r["Sa_over_g"] == pytest.approx(0.6 * 4.0 / 64.0)


def test_spectrum_is_continuous_at_ts():
    """Tidak ada lompatan Sa di T = TS."""
    a = seismic.design_spectral_acceleration(0.6, 1.0, 0.6)["Sa_over_g"]
    b = seismic.design_spectral_acceleration(0.6001, 1.0, 0.6)["Sa_over_g"]
    assert abs(a - b) < 0.01


def test_spectrum_curve_is_monotonic_after_plateau():
    curve = seismic.design_spectrum_curve(1.0, 0.6, points=40, t_max=6.0)
    ts = 0.6
    tail = [c["Sa_over_g"] for c in curve if c["T_s"] >= ts]
    assert tail == sorted(tail, reverse=True)


def test_spectrum_rejects_invalid_input():
    with pytest.raises(seismic.SeismicError):
        seismic.design_spectrum_periods(0.0, 0.6)
    with pytest.raises(seismic.SeismicError):
        seismic.design_spectral_acceleration(-1.0, 1.0, 0.6)


# ---------------------------------------------------------------------------
# Geser dasar statik ekivalen
# ---------------------------------------------------------------------------
def test_static_base_shear_matches_hand_calculation():
    """SDS=1,0; R=8; Ie=1; W=10000 kN; T di dataran -> Cs=0,125, V=1250 kN."""
    r = seismic.base_shear_static(sds=1.0, sd1=0.6, R=8.0, Ie=1.0,
                                  W_kN=10000, period_s=0.3)
    assert r["Cs"] == pytest.approx(0.125)
    assert r["V_kN"] == pytest.approx(1250.0)


def test_importance_factor_increases_shear():
    a = seismic.base_shear_static(sds=1.0, sd1=0.6, R=8.0, Ie=1.0, W_kN=1000, period_s=0.3)
    b = seismic.base_shear_static(sds=1.0, sd1=0.6, R=8.0, Ie=1.5, W_kN=1000, period_s=0.3)
    assert b["V_kN"] > a["V_kN"]
    assert b["V_kN"] / a["V_kN"] == pytest.approx(1.5)


def test_minimum_cs_is_applied():
    """R sangat besar -> Cs mentah kecil; batas bawah 0,044·SDS·Ie harus menang."""
    r = seismic.base_shear_static(sds=1.0, sd1=0.6, R=50.0, Ie=1.0,
                                  W_kN=1000, period_s=0.3)
    assert r["Cs"] == pytest.approx(max(0.044 * 1.0 * 1.0, r["Cs_raw"]))
    assert "0,044" in r["governing"] or r["Cs"] >= 0.044


def test_absolute_minimum_cs():
    r = seismic.base_shear_static(sds=0.05, sd1=0.02, R=50.0, Ie=1.0,
                                  W_kN=1000, period_s=0.3)
    assert r["Cs"] >= 0.01 - 1e-12


def test_approximate_period_used_when_missing():
    r = seismic.base_shear_static(sds=1.0, sd1=0.6, R=8.0, Ie=1.0,
                                  W_kN=1000, hn_m=12.0)
    assert r["Ta_s"] == pytest.approx(0.0466 * 12.0 ** 0.9, rel=1e-6)


def test_static_base_shear_rejects_invalid():
    with pytest.raises(seismic.SeismicError):
        seismic.base_shear_static(sds=1.0, sd1=0.6, R=0, Ie=1.0, W_kN=100)
    with pytest.raises(seismic.SeismicError):
        seismic.base_shear_static(sds=1.0, sd1=0.6, R=8, Ie=1.0, W_kN=0)


# ---------------------------------------------------------------------------
# Partisipasi modal — batas fisika
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def modal_case():
    model = demo_projects.demo_two_story_rc_house()
    solver = DirectStiffnessSolver(model)
    result = solver.solve_modal(num_modes=6)
    cons, _ = solver._constrained()
    free = [i for i in range(solver.N) if i not in set(cons)]
    modes = seismic.modal_participation(
        result.mode_shapes, solver.node_ids, solver.idx, solver.ndof,
        solver.M, free, model.dimension,
    )
    return model, solver, result, modes


def test_participation_sums_never_exceed_total_mass(modal_case):
    """ΣMeff ≤ 100 % massa. Pernah terbaca 140–162 % karena matriks massa salah."""
    _, _, _, modes = modal_case
    for axis in ("x", "y"):
        total = sum(m[f"mass_fraction_{axis}"] for m in modes)
        assert total <= 1.0 + 1e-6, f"Σ porsi {axis} = {total:.3%} > 100 %"


def test_participation_first_mode_dominates_x(modal_case):
    """Mode pertama harus mengambil porsi terbesar pada arah X portal 2D."""
    _, _, _, modes = modal_case
    fracs = [m["mass_fraction_x"] for m in modes]
    assert fracs[0] == pytest.approx(max(fracs))
    assert fracs[0] > 0.5


def test_participation_2d_has_no_y_mass(modal_case):
    """Model 2D tidak punya DOF Y: Meff_y harus nol, dan itu diberi keterangan."""
    model, _, _, modes = modal_case
    assert model.dimension == "2D"
    assert all(m["mass_eff_y"] == pytest.approx(0.0) for m in modes)
    assert any("2D" in (m.get("note") or "") for m in modes)


def test_participation_rejects_empty():
    with pytest.raises(seismic.SeismicError):
        seismic.modal_participation({}, [], {}, 3, None, [])


# ---------------------------------------------------------------------------
# Geser dasar modal
# ---------------------------------------------------------------------------
def test_modal_base_shear_is_physically_plausible(modal_case):
    """V modal harus sebanding dengan V statik, bukan 7x lebih besar.

    Pernah muncul 102.729 kN vs 14.141 kN karena konstanta g diterapkan dua
    kali (berat dihitung dari massa, lalu gaya dikalikan g lagi).
    """
    _, _, result, modes = modal_case
    total_mass = modes[0]["total_mass"]
    v_modal = seismic.modal_base_shear(
        modes=modes, frequencies_hz=result.frequencies_hz,
        total_mass=total_mass, sds=1.0, sd1=0.6, direction="x",
    )["V_modal_kN"]

    W = total_mass * seismic.G
    v_static = seismic.base_shear_static(
        sds=1.0, sd1=0.6, R=8.0, Ie=1.0, W_kN=W, hn_m=6.0,
    )["V_kN"]

    assert 0.2 < v_modal / v_static < 3.0, (
        f"V modal {v_modal:.0f} kN vs statik {v_static:.0f} kN — rasio di luar akal"
    )


def test_modal_base_shear_scales_with_sds(modal_case):
    _, _, result, modes = modal_case
    total_mass = modes[0]["total_mass"]
    kw = dict(modes=modes, frequencies_hz=result.frequencies_hz,
              total_mass=total_mass, sd1=0.6, direction="x")
    a = seismic.modal_base_shear(sds=1.0, **kw)["V_modal_kN"]
    b = seismic.modal_base_shear(sds=2.0, **kw)["V_modal_kN"]
    assert b > a


def test_modal_base_shear_rejects_bad_direction(modal_case):
    _, _, result, modes = modal_case
    with pytest.raises(seismic.SeismicError):
        seismic.modal_base_shear(modes=modes, frequencies_hz=result.frequencies_hz,
                                 total_mass=1.0, sds=1.0, sd1=0.6, direction="z")


# ---------------------------------------------------------------------------
# Simpangan antar-lantai
# ---------------------------------------------------------------------------
def test_storey_drift_uses_relative_displacement():
    displacements = {"A": [0.010, 0.0, 0.0], "B": [0.020, 0.0, 0.0]}
    storeys = [
        {"name": "L1", "nodes": ["A"], "height_m": 3.0},
        {"name": "L2", "nodes": ["B"], "height_m": 3.0},
    ]
    r = seismic.storey_drift(displacements=displacements, storeys=storeys, cd=5.5, ie=1.0)
    # L1: 0,010 - 0 = 0,010 -> Cd 5,5 -> 0,055 m vs izin 0,020·3 = 0,060
    assert r["storeys"][0]["design_drift_m"] == pytest.approx(0.055)
    assert r["storeys"][0]["ok"] is True
    # L2: 0,020 - 0,010 = 0,010
    assert r["storeys"][1]["design_drift_m"] == pytest.approx(0.055)


def test_storey_drift_detects_exceedance():
    displacements = {"A": [0.020, 0.0, 0.0]}
    storeys = [{"name": "L1", "nodes": ["A"], "height_m": 3.0}]
    r = seismic.storey_drift(displacements=displacements, storeys=storeys, cd=5.5, ie=1.0)
    # 5,5 · 0,020 = 0,110 m > izin 0,060 m
    assert r["storeys"][0]["ok"] is False


def test_storey_drift_limit_for_higher_risk():
    displacements = {"A": [0.001, 0.0, 0.0]}
    storeys = [{"name": "L1", "nodes": ["A"], "height_m": 3.0}]
    r = seismic.storey_drift(displacements=displacements, storeys=storeys,
                             cd=1.0, ie=1.0, risk_category="III")
    assert r["limit_ratio"] == pytest.approx(0.015)


def test_storey_drift_rejects_invalid():
    with pytest.raises(seismic.SeismicError):
        seismic.storey_drift(displacements={}, storeys=[], cd=0, ie=1.0)


# ---------------------------------------------------------------------------
# Massa nodal
# ---------------------------------------------------------------------------
def test_nodal_mass_is_positive_and_split():
    model = demo_projects.demo_two_story_rc_house()
    masses = seismic.nodal_masses_from_model(model)
    assert seismic.total_mass(masses) > 0
    assert all(v >= 0 for v in masses.values())
    assert sum(masses.values()) == pytest.approx(seismic.total_mass(masses))
