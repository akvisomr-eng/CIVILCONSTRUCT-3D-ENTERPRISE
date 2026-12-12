"""Verifikasi hidraulika terhadap perhitungan tangan.

Termasuk uji *round-trip*: normal_depth(Q) harus mengembalikan kedalaman yang
bila dimasukkan kembali ke manning_capacity menghasilkan Q semula. Uji seperti
ini menangkap kesalahan pada solver yang tidak terlihat dari satu arah saja.
"""
from __future__ import annotations

import math

import pytest

from cengine import hydraulics as H


# ---------------------------------------------------------------------------
# Geometri
# ---------------------------------------------------------------------------
def test_rect_section_properties():
    """b=5, y=2 -> A=10, P=9, R=10/9, T=5."""
    p = H.section_properties("rect", depth=2, b=5)
    assert p["A"] == pytest.approx(10.0)
    assert p["P"] == pytest.approx(9.0)
    assert p["R"] == pytest.approx(10.0 / 9.0)
    assert p["T"] == pytest.approx(5.0)


def test_trapezoid_section_properties():
    """b=4, z=1.5, y=2 -> A=(4+3)·2=14 ; P=4+2·2·√(1+2.25)."""
    p = H.section_properties("trap", depth=2, b=4, z=1.5)
    assert p["A"] == pytest.approx(14.0)
    assert p["P"] == pytest.approx(4 + 4 * math.sqrt(3.25))
    assert p["T"] == pytest.approx(4 + 6)


def test_triangle_section_properties():
    """z=2, y=3 -> A=2·9=18 ; P=2·3·√5."""
    p = H.section_properties("tri", depth=3, z=2)
    assert p["A"] == pytest.approx(18.0)
    assert p["P"] == pytest.approx(6 * math.sqrt(5.0))


def test_circle_half_full_equals_pipe_values():
    """Pada y = D/2, A = πD²/8 dan R = D/4 — keduanya kebetulan sama dengan
    nilai pipa penuh (dibagi dua). Diperiksa eksplisit agar rumus teta tidak
    diam-diam salah.

    Catatan: pada y = D/2, P = πD/2 sehingga R = A/P = (πD²/8)/(πD/2) = D/4.
    """
    D = 1.0
    p = H.section_properties("circle", depth=D / 2, diameter=D)
    assert p["A"] == pytest.approx(math.pi * D ** 2 / 8, rel=1e-9)
    assert p["P"] == pytest.approx(math.pi * D / 2, rel=1e-9)
    assert p["R"] == pytest.approx(D / 4, rel=1e-9)


def test_circle_section_is_monotonic_in_depth():
    """A dan R naik seiring kedalaman — pemeriksaan kewarasan geometri."""
    D = 1.0
    depths = [0.1, 0.25, 0.5, 0.75, 1.0]
    areas = [H.section_properties("circle", depth=y, diameter=D)["A"] for y in depths]
    assert all(a < b for a, b in zip(areas, areas[1:]))
    # R memuncak di sekitar 0.81·D, jadi hanya diuji naik sampai 0.7·D
    radii = [H.section_properties("circle", depth=y, diameter=D)["R"]
             for y in (0.1, 0.3, 0.5, 0.7)]
    assert all(a < b for a, b in zip(radii, radii[1:]))


def test_circle_full_gives_pipe_area():
    D = 0.8
    p = H.section_properties("circle", depth=D, diameter=D)
    assert p["A"] == pytest.approx(math.pi * D ** 2 / 4, rel=1e-6)
    assert p["R"] == pytest.approx(D / 4, rel=1e-6)


def test_section_rejects_depth_over_diameter():
    with pytest.raises(ValueError):
        H.section_properties("circle", depth=1.5, diameter=1.0)


def test_section_rejects_unknown_shape():
    with pytest.raises(ValueError):
        H.section_properties("oval", depth=1)


# ---------------------------------------------------------------------------
# Manning
# ---------------------------------------------------------------------------
def test_manning_capacity_matches_hand_calculation():
    """b=5, y=2, n=0.015, S=0.001.

    R = 10/9 ; v = (1/0.015)·R^(2/3)·√0.001 ; Q = A·v
    """
    R = 10.0 / 9.0
    v = (1 / 0.015) * R ** (2 / 3) * math.sqrt(0.001)
    Q = 10.0 * v
    res = H.manning_capacity(shape="rect", n=0.015, slope=0.001, depth=2, b=5)
    assert res["v"] == pytest.approx(v, rel=1e-9)
    assert res["Q"] == pytest.approx(Q, rel=1e-9)


def test_manning_velocity_rejects_zero_n():
    with pytest.raises(ValueError):
        H.manning_velocity(n=0, R=1, slope=0.001)


def test_capacity_demand_check():
    ok = H.manning_capacity(shape="rect", n=0.015, slope=0.001, depth=2, b=5, demand=10)
    fail = H.manning_capacity(shape="rect", n=0.015, slope=0.001, depth=2, b=5, demand=100)
    assert ok["summary"]["ok"] is True
    assert fail["summary"]["ok"] is False


def test_normal_depth_roundtrip():
    """Uji dua arah: Q -> y_n -> Q harus kembali ke nilai semula."""
    for Q in (0.5, 5.0, 18.0):
        nd = H.normal_depth(shape="rect", Q=Q, n=0.015, slope=0.001, b=5)
        back = H.manning_capacity(
            shape="rect", n=0.015, slope=0.001, depth=nd["depth_normal"], b=5
        )["Q"]
        assert back == pytest.approx(Q, rel=1e-6)


def test_normal_depth_trapezoid_roundtrip():
    nd = H.normal_depth(shape="trap", Q=12.0, n=0.025, slope=0.002, b=6, z=2)
    back = H.manning_capacity(
        shape="trap", n=0.025, slope=0.002, depth=nd["depth_normal"], b=6, z=2
    )["Q"]
    assert back == pytest.approx(12.0, rel=1e-5)


def test_normal_depth_circle_roundtrip():
    nd = H.normal_depth(shape="circle", Q=0.35, n=0.013, slope=0.005, diameter=0.8)
    back = H.manning_capacity(
        shape="circle", n=0.013, slope=0.005, depth=nd["depth_normal"], diameter=0.8
    )["Q"]
    assert back == pytest.approx(0.35, rel=1e-4)


def test_normal_depth_increases_with_flow():
    low = H.normal_depth(shape="rect", Q=2.0, n=0.015, slope=0.001, b=5)
    high = H.normal_depth(shape="rect", Q=8.0, n=0.015, slope=0.001, b=5)
    assert high["depth_normal"] > low["depth_normal"]


def test_normal_depth_refuses_capacity_overrun():
    with pytest.raises(ValueError):
        H.normal_depth(shape="circle", Q=99.0, n=0.013, slope=0.001, diameter=0.5)


# ---------------------------------------------------------------------------
# Aliran kritis
# ---------------------------------------------------------------------------
def test_critical_depth_rectangle_matches_formula():
    """Persegi lebar: yc = (q²/g)^(1/3), q = Q/b."""
    Q, b = 10.0, 5.0
    q = Q / b
    yc = (q ** 2 / 9.81) ** (1 / 3)
    res = H.critical_depth(shape="rect", Q=Q, b=b)
    assert res["depth_critical"] == pytest.approx(yc, rel=1e-6)


def test_critical_depth_satisfies_froude_one():
    res = H.critical_depth(shape="rect", Q=10.0, b=5.0)
    yc = res["depth_critical"]
    props = H.section_properties("rect", depth=yc, b=5.0)
    v = 10.0 / props["A"]
    fr = H.froude_number(velocity=v, hydraulic_depth=props["A"] / props["T"])
    assert fr == pytest.approx(1.0, rel=1e-4)


def test_flow_classification():
    assert H.flow_class(0.5) == "subkritis"
    assert H.flow_class(1.0) == "kritis"
    assert H.flow_class(2.0) == "superkritis"


# ---------------------------------------------------------------------------
# Gorong-gorong
# ---------------------------------------------------------------------------
def test_culvert_reports_both_controls_and_governing():
    res = H.culvert_capacity(
        diameter=1.0, length=20.0, inlet_invert=10.0, outlet_invert=9.9,
        headwater=11.0,
    )
    assert res["Q"] == pytest.approx(min(res["Q_inlet"], res["Q_outlet"]))
    assert res["governing"] in ("inlet", "outlet")
    assert res["A"] == pytest.approx(math.pi * 0.25)


def test_culvert_inlet_controls_when_pipe_is_short():
    """Pipa pendek: gesekan kecil, sehingga mulut masuk (inlet) yang membatasi."""
    res = H.culvert_capacity(
        diameter=0.6, length=5.0, inlet_invert=10.0, outlet_invert=9.9,
        headwater=10.2,
    )
    assert res["governing"] == "inlet"
    assert res["Q"] == pytest.approx(res["Q_inlet"])


def test_culvert_outlet_controls_when_pipe_is_long():
    """Pipa panjang: gesekan Manning mendominasi, outlet yang membatasi.

    Dulu tes ini ditulis dengan asumsi inlet menang pada pipa 30 m — asumsi itu
    salah dan tertangkap oleh tes, bukan oleh pembacaan kode.
    """
    res = H.culvert_capacity(
        diameter=0.6, length=30.0, inlet_invert=10.0, outlet_invert=9.7,
        headwater=10.3,
    )
    assert res["governing"] == "outlet"
    assert res["Q"] == pytest.approx(res["Q_outlet"])


def test_culvert_capacity_grows_with_headwater():
    low = H.culvert_capacity(diameter=1.0, length=20, inlet_invert=10,
                             outlet_invert=9.9, headwater=10.5)
    high = H.culvert_capacity(diameter=1.0, length=20, inlet_invert=10,
                              outlet_invert=9.9, headwater=12.0)
    assert high["Q"] > low["Q"]


def test_culvert_rejects_headwater_below_inlet():
    with pytest.raises(ValueError):
        H.culvert_capacity(diameter=1.0, length=20, inlet_invert=10,
                           outlet_invert=9.9, headwater=9.5)


def test_culvert_states_tailwater_gap():
    res = H.culvert_capacity(diameter=1.0, length=20, inlet_invert=10,
                             outlet_invert=9.9, headwater=11)
    assert any("tailwater" in n.lower() for n in res["notes"])


# ---------------------------------------------------------------------------
# Drainase
# ---------------------------------------------------------------------------
def test_kirpich_matches_formula():
    """Tc = 0.0195·L^0.77·S^-0.385 (menit) ; L dalam meter."""
    L_km, S = 1.0, 0.01
    expected_min = 0.0195 * ((L_km * 1000) ** 0.77) * (S ** -0.385)
    res = H.time_of_concentration_kirpich(length_km=L_km, slope=S)
    assert res["tc_minutes"] == pytest.approx(expected_min, rel=1e-9)
    assert res["tc_hours"] == pytest.approx(expected_min / 60.0, rel=1e-9)
    assert res["unit"] == "jam"


def test_rational_method_matches_formula():
    """Q = 0.278·C·I·A."""
    Q = 0.278 * 0.6 * 100 * 10
    res = H.rational_peak_flow(C=0.6, intensity_mm_h=100, area_ha=10)
    assert res["Q"] == pytest.approx(Q, rel=1e-9)


def test_rational_rejects_coefficient_out_of_range():
    with pytest.raises(ValueError):
        H.rational_peak_flow(C=1.4, intensity_mm_h=100, area_ha=10)


def test_detention_volume_triangular():
    """Qin=2, Qout=0.5, T=1 jam -> Vin=0.5·2·3600=3600 ; Vout=1800 ; V=1800."""
    res = H.detention_volume(inflow_peak=2.0, outflow_peak=0.5, duration_h=1.0)
    assert res["volume_in"] == pytest.approx(3600.0)
    assert res["volume_out"] == pytest.approx(1800.0)
    assert res["volume_storage"] == pytest.approx(1800.0)


def test_detention_volume_trapezoidal_is_larger():
    tri = H.detention_volume(inflow_peak=2.0, outflow_peak=0.5, duration_h=1.0,
                            shape="triangular")
    trap = H.detention_volume(inflow_peak=2.0, outflow_peak=0.5, duration_h=1.0,
                             shape="trapezoidal")
    assert trap["volume_storage"] > tri["volume_storage"]


def test_detention_volume_floors_at_zero():
    """Bila outflow > inflow, tidak ada tampungan yang dibutuhkan."""
    res = H.detention_volume(inflow_peak=1.0, outflow_peak=5.0, duration_h=1.0)
    assert res["volume_storage"] == 0.0
    assert res["adequate"] is False
