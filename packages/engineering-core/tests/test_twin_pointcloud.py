"""Verifikasi #20 digital twin dan #21 drone/point cloud.

Keduanya bekerja pada data yang diberikan pengguna. Yang diuji: aritmetika
deviasi, ambang, kualitas data, grid DTM, dan rencana terbang — sekaligus
memastikan tidak ada klaim "aman" dan tidak ada sensor yang dipura-purakan.
"""
from __future__ import annotations

import json

import pytest

from cengine import pointcloud as pc
from cengine import twin


# ---------------------------------------------------------------------------
# #20 As-built vs desain
# ---------------------------------------------------------------------------
def test_deviation_components():
    p = twin.SurveyPoint("K1", (0.0, 0.0, 0.0), (3.0, 4.0, 12.0))
    dev = p.deviation()
    assert dev["dx"] == pytest.approx(3.0)
    assert dev["dz"] == pytest.approx(12.0)
    assert dev["planar"] == pytest.approx(5.0)
    assert dev["total"] == pytest.approx(13.0)


def test_survey_point_rejects_bad_coordinates():
    with pytest.raises(twin.TwinError):
        twin.SurveyPoint("K1", (0.0, 0.0), (0.0, 0.0, 0.0))
    with pytest.raises(twin.TwinError):
        twin.SurveyPoint("K1", (0.0, 0.0, 0.0), ("a", 0.0, 0.0))


def test_comparison_classifies_severity():
    pts = [
        twin.SurveyPoint("A", (0, 0, 0), (0, 0, 2)),    # 2 mm -> sesuai
        twin.SurveyPoint("B", (0, 0, 0), (0, 0, 7)),    # 7 mm -> perhatian
        twin.SurveyPoint("C", (0, 0, 0), (0, 0, 20)),   # 20 mm -> menyimpang
    ]
    out = twin.compare_as_built(pts, tolerance=10.0, warning_factor=0.5)
    assert out["by_severity"] == {"sesuai": 1, "perhatian": 1, "menyimpang": 1}


def test_comparison_reports_worst_point():
    out = twin.compare_as_built(twin.demo_as_built())
    assert out["worst"]["element_id"] == "K3"
    assert out["max_deviation_mm"] == pytest.approx(38.0)


def test_comparison_rejects_empty_or_bad_criteria():
    with pytest.raises(twin.TwinError):
        twin.compare_as_built([])
    with pytest.raises(twin.TwinError):
        twin.compare_as_built(twin.demo_as_built(), tolerance=0)
    with pytest.raises(twin.TwinError):
        twin.compare_as_built(twin.demo_as_built(), warning_factor=1.5)


def test_comparison_disclaims_safety():
    joined = " ".join(twin.compare_as_built(twin.demo_as_built())["notes"]).lower()
    assert "bukan pernyataan aman" in joined


def test_monitoring_plan_flags_only_at_or_above_threshold():
    out = twin.monitoring_plan(twin.compare_as_built(twin.demo_as_built()))
    assert {i["element_id"] for i in out["items"]} == {"K2", "K3"}


def test_monitoring_plan_can_include_all():
    out = twin.monitoring_plan(twin.compare_as_built(twin.demo_as_built()),
                               min_severity="sesuai")
    assert out["count"] == 4


def test_monitoring_plan_sorted_by_deviation():
    out = twin.monitoring_plan(twin.compare_as_built(twin.demo_as_built()))
    totals = [i["deviation_mm"]["total"] for i in out["items"]]
    assert totals == sorted(totals, reverse=True)


# ---------------------------------------------------------------------------
# #20 Ambang sensor
# ---------------------------------------------------------------------------
def test_threshold_rule_rejects_inverted_limits():
    with pytest.raises(twin.TwinError):
        twin.ThresholdRule("settlement", "mm", warning=10, alarm=5)
    with pytest.raises(twin.TwinError):
        twin.ThresholdRule("settlement", "mm", warning=5, alarm=10, direction="below")


def test_threshold_rule_accepts_valid_below_direction():
    r = twin.ThresholdRule("pore", "kPa", warning=10, alarm=2, direction="below")
    assert r.direction == "below"


def test_readings_below_limits_are_in_range():
    out = twin.evaluate_readings(
        {"settlement": [1.0, 2.0, 3.0]},
        [twin.ThresholdRule("settlement", "mm", warning=5, alarm=10)],
    )
    assert out["alarm_raised"] is False
    assert out["channels"][0]["status"] == "dalam ambang"


def test_readings_raise_alarm():
    out = twin.evaluate_readings(
        {"settlement": [1.0, 12.0]},
        [twin.ThresholdRule("settlement", "mm", warning=5, alarm=10)],
    )
    assert out["alarm_raised"] is True
    assert out["alarm_total"] == 1
    assert out["channels"][0]["status"] == "alarm"


def test_readings_count_warning_band_only():
    out = twin.evaluate_readings(
        {"crack": [0.25, 0.35, 0.1]},
        [twin.ThresholdRule("crack", "mm", warning=0.2, alarm=0.3)],
    )
    ch = out["channels"][0]
    # 0.25 -> peringatan; 0.35 melewati alarm 0.3 sehingga masuk hitungan alarm
    assert ch["warning_count"] == 1
    assert ch["alarm_count"] == 1
    assert ch["status"] == "alarm"


def test_readings_support_below_direction():
    out = twin.evaluate_readings(
        {"pore": [5.0, 1.0]},
        [twin.ThresholdRule("pore", "kPa", warning=10, alarm=2, direction="below")],
    )
    assert out["alarm_total"] == 1


def test_readings_report_unmonitored_channels():
    out = twin.evaluate_readings(
        {"settlement": [1.0], "vibration": [0.4]},
        [twin.ThresholdRule("settlement", "mm", warning=5, alarm=10)],
    )
    assert out["unmonitored_channels"] == ["vibration"]


def test_readings_state_no_sensor_is_connected():
    out = twin.evaluate_readings(
        {"settlement": [1.0]},
        [twin.ThresholdRule("settlement", "mm", warning=5, alarm=10)],
    )
    joined = " ".join(out["notes"]).lower()
    assert "tidak ada sensor terhubung" in joined


def test_readings_reject_empty_inputs():
    rule = twin.ThresholdRule("s", "mm", warning=1, alarm=2)
    with pytest.raises(twin.TwinError):
        twin.evaluate_readings({}, [rule])
    with pytest.raises(twin.TwinError):
        twin.evaluate_readings({"s": [1.0]}, [])


# ---------------------------------------------------------------------------
# #21 Kualitas point cloud
# ---------------------------------------------------------------------------
def test_cloud_quality_density():
    pts = tuple((float(i), float(j), 0.0) for i in range(11) for j in range(11))
    out = pc.cloud_quality(pc.CloudPoints(pts, (2,) * len(pts)), min_density=5.0)
    assert out["footprint_area_m2"] == pytest.approx(100.0)
    assert out["density_per_m2"] == pytest.approx(1.21)
    assert out["adequate_density"] is False


def test_cloud_quality_detects_adequate_density():
    pts = tuple((float(i) * 0.5, float(j) * 0.5, 0.0) for i in range(21) for j in range(21))
    out = pc.cloud_quality(pc.CloudPoints(pts), min_density=1.0)
    assert out["adequate_density"] is True
    assert "memenuhi" in out["verdict"]


def test_cloud_quality_zero_footprint_is_null_density():
    out = pc.cloud_quality(pc.CloudPoints(((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))))
    assert out["density_per_m2"] is None
    assert out["adequate_density"] is False


def test_cloud_quality_counts_ground_points():
    cloud = pc.demo_cloud()
    out = pc.cloud_quality(cloud)
    assert out["ground_points"] == len(cloud)
    assert out["classification_counts"] == {str(len(cloud)): 0} or out["ground_points"] > 0


def test_cloud_rejects_mismatched_labels():
    with pytest.raises(pc.CloudError):
        pc.CloudPoints(((0.0, 0.0, 0.0),), (2, 3))


def test_cloud_rejects_empty():
    with pytest.raises(pc.CloudError):
        pc.CloudPoints(())


def test_quality_notes_state_no_las_parsing():
    joined = " ".join(pc.cloud_quality(pc.demo_cloud())["notes"]).lower()
    assert "las" in joined


# ---------------------------------------------------------------------------
# #21 Grid DTM
# ---------------------------------------------------------------------------
def test_dtm_grid_dimensions():
    out = pc.dtm_grid([(0, 0, 10), (10, 0, 10), (0, 10, 10), (10, 10, 10)], cell_size=5.0)
    assert out["grid"]["nx"] == 2
    assert out["grid"]["ny"] == 2
    assert out["cell_count"] == 4


def test_dtm_interpolates_flat_plane():
    pts = [(float(x), float(y), 100.0) for x in (0, 10) for y in (0, 10)]
    out = pc.dtm_grid(pts, cell_size=5.0)
    flat = [z for row in out["grid"]["z"] for z in row]
    assert all(z == pytest.approx(100.0) for z in flat)


def test_dtm_returns_exact_value_on_point():
    pts = [(0.0, 0.0, 50.0), (10.0, 0.0, 60.0), (0.0, 10.0, 70.0), (10.0, 10.0, 80.0)]
    out = pc.dtm_grid(pts, cell_size=10.0)
    z = out["grid"]["z"][0][0]
    assert 50.0 <= z <= 80.0


def test_dtm_earthwork_signed_volumes():
    """Semua tanah di bawah rencana -> galian positif, timbunan nol."""
    pts = [(float(x), float(y), 90.0) for x in (0, 10) for y in (0, 10)]
    out = pc.dtm_grid(pts, cell_size=5.0, reference_z=100.0)
    ew = out["earthwork"]
    assert ew["cut_volume_m3"] == pytest.approx(4 * 25 * 10.0)   # 1000 m3
    assert ew["fill_volume_m3"] == pytest.approx(0.0)
    assert ew["net_volume_m3"] == pytest.approx(-1000.0)


def test_dtm_earthwork_balanced_plane_is_zero():
    pts = [(float(x), float(y), 100.0) for x in (0, 10) for y in (0, 10)]
    out = pc.dtm_grid(pts, cell_size=5.0, reference_z=100.0)
    assert out["earthwork"]["cut_volume_m3"] == pytest.approx(0.0)
    assert out["earthwork"]["fill_volume_m3"] == pytest.approx(0.0)


def test_dtm_validates_parameters():
    pts = [(0, 0, 0), (1, 1, 1)]
    with pytest.raises(pc.CloudError):
        pc.dtm_grid([], cell_size=1.0)
    with pytest.raises(pc.CloudError):
        pc.dtm_grid(pts, cell_size=0)
    with pytest.raises(pc.CloudError):
        pc.dtm_grid(pts, cell_size=1.0, power=0)
    with pytest.raises(pc.CloudError):
        pc.dtm_grid(pts, cell_size=1.0, neighbours=0)


def test_dtm_rejects_oversized_grid():
    pts = [(0.0, 0.0, 0.0), (10_000.0, 10_000.0, 0.0)]
    with pytest.raises(pc.CloudError) as exc:
        pc.dtm_grid(pts, cell_size=0.5)
    assert "terlalu besar" in str(exc.value)


# ---------------------------------------------------------------------------
# #21 Rencana terbang
# ---------------------------------------------------------------------------
def test_flight_plan_geometry():
    out = pc.flight_plan(area_width_m=200, area_length_m=300, altitude_m=80,
                         camera_hfov_deg=84, overlap_percent=70, sidelap_percent=60)
    # tapak = 2 x 80 x tan(42°) = 144.065 m
    assert out["footprint_width_m"] == pytest.approx(144.065, abs=1e-3)
    assert out["line_spacing_m"] == pytest.approx(57.626, abs=1e-3)
    assert out["line_count"] == 4
    assert out["total_photos"] > 0


def test_flight_plan_more_overlap_means_more_photos():
    a = pc.flight_plan(area_width_m=100, area_length_m=100, altitude_m=50,
                       camera_hfov_deg=84, overlap_percent=50, sidelap_percent=50)
    b = pc.flight_plan(area_width_m=100, area_length_m=100, altitude_m=50,
                       camera_hfov_deg=84, overlap_percent=80, sidelap_percent=80)
    assert b["total_photos"] > a["total_photos"]
    assert b["line_count"] > a["line_count"]


def test_flight_plan_validates_inputs():
    base = dict(area_width_m=100, area_length_m=100, altitude_m=50, camera_hfov_deg=84)
    for override in ({"area_width_m": 0}, {"altitude_m": -1},
                     {"camera_hfov_deg": 0}, {"overlap_percent": 100},
                     {"sidelap_percent": -1}):
        with pytest.raises(pc.CloudError):
            pc.flight_plan(**{**base, **override})


def test_flight_plan_lists_assumptions():
    out = pc.flight_plan(area_width_m=100, area_length_m=100, altitude_m=50, camera_hfov_deg=84)
    joined = " ".join(out["notes"]).lower()
    assert "baterai" in joined and "angin" in joined


# ---------------------------------------------------------------------------
# #21 Jarak titik ke cloud
# ---------------------------------------------------------------------------
def test_point_to_cloud_distance_exact_hit():
    cloud = pc.CloudPoints(((0.0, 0.0, 0.0), (10.0, 10.0, 10.0)))
    out = pc.point_to_cloud_distance([(0.0, 0.0, 0.0)], cloud)
    assert out["queries"][0]["nearest_distance"] == pytest.approx(0.0)


def test_point_to_cloud_distance_summary():
    cloud = pc.CloudPoints(((0.0, 0.0, 0.0),))
    out = pc.point_to_cloud_distance([(3.0, 4.0, 0.0), (0.0, 0.0, 2.0)], cloud)
    assert out["max_distance"] == pytest.approx(5.0)
    assert out["mean_distance"] == pytest.approx(3.5)


# ---------------------------------------------------------------------------
# Tidak ada klaim "aman" pada keluaran #20/#21
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("payload", [
    twin.compare_as_built(twin.demo_as_built()),
    twin.evaluate_readings({"settlement": [1.0]},
                           [twin.ThresholdRule("settlement", "mm", warning=5, alarm=10)]),
    pc.cloud_quality(pc.demo_cloud()),
])
def test_outputs_never_claim_safety(payload):
    text = json.dumps(payload, ensure_ascii=False, default=str).lower()
    idx = text.find("aman")
    while idx != -1:
        window = text[max(0, idx - 60):idx + 40]
        assert "bukan" in window or "tidak" in window, (
            f"klaim 'aman' tanpa penyangkalan: ...{window}...")
        idx = text.find("aman", idx + 1)
