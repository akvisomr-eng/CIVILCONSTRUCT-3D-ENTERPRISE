"""Verifikasi #22 registrasi & penempatan lapangan (inti matematis AR).

Yang diuji: homografi menemukan pemetaan yang benar, residu terukur jujur,
degenerasi ditolak, dan tidak ada keluaran yang menyatakan "aman".
"""
from __future__ import annotations

import json
import math

import pytest

from cengine import ar


def _rotated_set(n: int = 4, angle_deg: float = 30.0, scale: float = 1 / 50,
                 tx: float = 100.0, ty: float = 200.0):
    """Titik kontrol dengan rotasi + skala + translasi yang diketahui."""
    th = math.radians(angle_deg)
    local = [(0.0, 0.0), (5000.0, 0.0), (5000.0, 3000.0), (0.0, 3000.0), (2500.0, 1500.0)][:n]

    def to_g(x, y):
        return (tx + scale * (x * math.cos(th) - y * math.sin(th)),
                ty + scale * (x * math.sin(th) + y * math.cos(th)))

    return [ar.ControlPoint(f"C{i}", p, to_g(*p)) for i, p in enumerate(local)], local, to_g


# ---------------------------------------------------------------------------
# Registrasi eksak
# ---------------------------------------------------------------------------
def test_exact_registration_has_zero_residual():
    out = ar.register_plane(ar.demo_control_points())
    assert out["exact"] is True
    assert out["residual_rms_m"] == pytest.approx(0.0, abs=1e-9)
    assert out["residual_max_m"] == pytest.approx(0.0, abs=1e-9)


def test_recovers_known_scale():
    cps, _, _ = _rotated_set()
    out = ar.register_plane(cps)
    assert out["scale_m_per_unit"] == pytest.approx(1 / 50, rel=1e-6)
    assert out["scale_y_m_per_unit"] == pytest.approx(1 / 50, rel=1e-6)


def test_overdetermined_is_still_exact():
    cps, _, _ = _rotated_set(n=5)
    out = ar.register_plane(cps)
    assert out["count"] == 5
    assert out["residual_rms_m"] < 1e-6


def test_predicted_global_matches_control_points():
    out = ar.register_plane(ar.demo_control_points())
    for row in out["control_points"]:
        assert row["predicted"] == pytest.approx(row["global"], abs=1e-4)


def test_reports_per_point_residuals():
    out = ar.register_plane(ar.demo_control_points())
    assert len(out["control_points"]) == 4
    assert all("residual_m" in r for r in out["control_points"])


# ---------------------------------------------------------------------------
# Mutu registrasi harus terukur, bukan diasumsikan
# ---------------------------------------------------------------------------
def test_noise_surfaces_as_residual():
    cps, local, to_g = _rotated_set(n=5)
    bad = to_g(*local[2])
    cps[2] = ar.ControlPoint("C2", local[2], (bad[0], bad[1] + 0.005))
    out = ar.register_plane(cps)
    assert out["exact"] is False
    assert out["residual_rms_m"] > 0.0
    assert out["residual_max_m"] > 0.0
    assert out["worst_point"] == "C4"      # titik lain menyerap sebagian galat


def test_uniform_noise_stays_small_with_many_points():
    cps, local, to_g = _rotated_set(n=5)
    jitter = [(0.0, 0.0), (0.002, -0.001), (-0.001, 0.0015), (0.001, 0.001), (0.0, 0.0)]
    adj = []
    for i, cp in enumerate(cps):
        gx, gy = to_g(*local[i])
        adj.append(ar.ControlPoint(cp.name, cp.local, (gx + jitter[i][0], gy + jitter[i][1])))
    out = ar.register_plane(adj)
    assert out["residual_rms_m"] < 0.005


# ---------------------------------------------------------------------------
# Penolakan masukan tak sah
# ---------------------------------------------------------------------------
def test_rejects_fewer_than_four_points():
    with pytest.raises(ar.ArError) as exc:
        ar.register_plane(ar.demo_control_points()[:3])
    assert "minimal 4" in str(exc.value)


def test_rejects_collinear_points():
    collinear = [ar.ControlPoint(f"L{i}", (i * 1000.0, 0.0), (i * 20.0, 0.0)) for i in range(4)]
    with pytest.raises(ar.ArError) as exc:
        ar.register_plane(collinear)
    assert "segaris" in str(exc.value)


def test_rejects_duplicate_names():
    cps = ar.demo_control_points()
    dup = cps[:3] + [ar.ControlPoint("CP-1", (0.0, 6000.0), (100.0, 206.0))]
    with pytest.raises(ar.ArError) as exc:
        ar.register_plane(dup)
    assert "ganda" in str(exc.value)


def test_control_point_validates_shape():
    with pytest.raises(ar.ArError):
        ar.ControlPoint("X", (0.0,), (0.0, 0.0))
    with pytest.raises(ar.ArError):
        ar.ControlPoint("X", ("a", 0.0), (0.0, 0.0))


# ---------------------------------------------------------------------------
# Konversi dua arah
# ---------------------------------------------------------------------------
def test_to_global_maps_origin_correctly():
    reg = ar.register_plane(ar.demo_control_points())
    out = ar.to_global(reg, [(0.0, 0.0)])
    assert out[0]["global"] == pytest.approx([100.0, 200.0], abs=1e-6)


def test_roundtrip_local_global_local():
    reg = ar.register_plane(ar.demo_control_points())
    pts = [(1234.0, 567.0), (4000.0, 3000.0), (7999.0, 5999.0)]
    glob = ar.to_global(reg, pts)
    back = ar.to_local(reg, [tuple(g["global"]) for g in glob])
    for original, recovered in zip(pts, back):
        assert recovered["local"] == pytest.approx(list(original), abs=1e-3)


def test_conversion_rejects_empty():
    reg = ar.register_plane(ar.demo_control_points())
    with pytest.raises(ar.ArError):
        ar.to_global(reg, [])
    with pytest.raises(ar.ArError):
        ar.to_local(reg, [])


def test_conversion_rejects_bad_matrix():
    with pytest.raises(ar.ArError):
        ar.to_global({"matrix": [[1, 0], [0, 1]]}, [(0.0, 0.0)])


# ---------------------------------------------------------------------------
# Stake-out
# ---------------------------------------------------------------------------
def test_stakeout_positions():
    reg = ar.register_plane(ar.demo_control_points())
    out = ar.stakeout(reg, ar.demo_elements())
    by = {p["label"]: p for p in out["points"]}
    assert by["As kolom K2"]["global"] == pytest.approx([104.0, 200.0], abs=1e-4)
    assert by["As kolom K3"]["global"] == pytest.approx([104.0, 203.0], abs=1e-4)


def test_stakeout_distance_and_azimuth():
    reg = ar.register_plane(ar.demo_control_points())
    out = ar.stakeout(reg, ar.demo_elements(), station=(100.0, 200.0))
    by = {p["label"]: p for p in out["points"]}
    # K3: dx = 4 m, dy = 3 m -> jarak 5 m, azimut atan2(4,3) = 53.13°
    assert by["As kolom K3"]["distance_m"] == pytest.approx(5.0)
    assert by["As kolom K3"]["azimuth_deg"] == pytest.approx(53.13, abs=0.01)
    # K2 tepat di timur -> azimut 90°
    assert by["As kolom K2"]["azimuth_deg"] == pytest.approx(90.0)


def test_stakeout_azimuth_is_clockwise_from_north():
    reg = ar.register_plane(ar.demo_control_points())
    out = ar.stakeout(reg, [ar.FieldPoint("barat", (-1000.0, 0.0))], station=(100.0, 200.0))
    # sumbu lokal y sejajar utara: x negatif = barat alat -> azimut 270°
    assert out["points"][0]["azimuth_deg"] == pytest.approx(270.0)


def test_stakeout_without_station_has_no_distance():
    reg = ar.register_plane(ar.demo_control_points())
    out = ar.stakeout(reg, ar.demo_elements())
    assert "distance_m" not in out["points"][0]
    assert out["station"] is None


def test_stakeout_rejects_duplicate_labels():
    reg = ar.register_plane(ar.demo_control_points())
    with pytest.raises(ar.ArError):
        ar.stakeout(reg, [ar.FieldPoint("A", (0.0, 0.0)), ar.FieldPoint("A", (1.0, 1.0))])


def test_stakeout_rejects_empty():
    reg = ar.register_plane(ar.demo_control_points())
    with pytest.raises(ar.ArError):
        ar.stakeout(reg, [])


# ---------------------------------------------------------------------------
# Cek penempatan
# ---------------------------------------------------------------------------
def test_check_stakeout_all_within():
    reg = ar.register_plane(ar.demo_control_points())
    plan = ar.stakeout(reg, ar.demo_elements())
    measured = [tuple(p["global"]) for p in plan["points"]]
    out = ar.check_stakeout(plan, measured)
    assert out["all_within"] is True
    assert out["max_deviation_m"] == pytest.approx(0.0, abs=1e-6)


def test_check_stakeout_flags_out_of_tolerance():
    reg = ar.register_plane(ar.demo_control_points())
    plan = ar.stakeout(reg, ar.demo_elements())
    measured = [tuple(p["global"]) for p in plan["points"]]
    measured[1] = (measured[1][0] + 0.05, measured[1][1])
    out = ar.check_stakeout(plan, measured, tolerance_m=0.02)
    assert out["all_within"] is False
    assert out["within_count"] == 3
    assert out["max_deviation_m"] == pytest.approx(0.05)


def test_check_stakeout_rejects_count_mismatch():
    reg = ar.register_plane(ar.demo_control_points())
    plan = ar.stakeout(reg, ar.demo_elements())
    with pytest.raises(ar.ArError):
        ar.check_stakeout(plan, [(100.0, 200.0)])


def test_check_stakeout_rejects_bad_tolerance():
    reg = ar.register_plane(ar.demo_control_points())
    plan = ar.stakeout(reg, ar.demo_elements())
    with pytest.raises(ar.ArError):
        ar.check_stakeout(plan, [tuple(p["global"]) for p in plan["points"]], tolerance_m=0)


# ---------------------------------------------------------------------------
# Aturan produk
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("payload", [
    ar.register_plane(ar.demo_control_points()),
    ar.stakeout(ar.register_plane(ar.demo_control_points()),
                ar.demo_elements(), station=(100.0, 200.0)),
])
def test_output_never_claims_safety(payload):
    text = json.dumps(payload, ensure_ascii=False).lower()
    idx = text.find("aman")
    while idx != -1:
        window = text[max(0, idx - 60):idx + 40]
        assert "bukan" in window or "tidak" in window, (
            f"klaim 'aman' tanpa penyangkalan: ...{window}...")
        idx = text.find("aman", idx + 1)


def test_notes_state_no_rendering():
    joined = " ".join(ar.register_plane(ar.demo_control_points())["notes"]).lower()
    assert "titik kontrol" in joined


def test_demo_control_points_are_synthetic_1to1():
    reg = ar.register_plane(ar.demo_control_points())
    assert reg["scale_m_per_unit"] == pytest.approx(0.001, rel=1e-6)
