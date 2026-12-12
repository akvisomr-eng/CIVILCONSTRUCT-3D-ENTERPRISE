"""Verifikasi mesin CAD 2D: geometri, operasi, layer, snap, undo/redo."""
from __future__ import annotations

import math

import pytest

from cengine import cad2d as C


# ---------------------------------------------------------------------------
# Primitif
# ---------------------------------------------------------------------------
def test_line_length_and_angle():
    l = C.Line((0, 0), (3, 4))
    assert l.length() == pytest.approx(5.0)
    assert l.angle_deg() == pytest.approx(math.degrees(math.atan2(4, 3)))


def test_line_direction_is_unit_vector():
    l = C.Line((10, 10), (10, 30))
    dx, dy = l.direction()
    assert dx == pytest.approx(0.0)
    assert dy == pytest.approx(1.0)


def test_polyline_closed_length_and_area():
    """Persegi 8000×6000: keliling 28000, luas 48 000 000."""
    p = C.Polyline([(0, 0), (8000, 0), (8000, 6000), (0, 6000)], closed=True)
    assert p.length() == pytest.approx(28000.0)
    assert p.area() == pytest.approx(48_000_000.0)


def test_polyline_open_has_no_area():
    p = C.Polyline([(0, 0), (1000, 0), (1000, 1000)], closed=False)
    assert p.area() == 0.0
    assert p.length() == pytest.approx(2000.0)


def test_arc_sweep_and_length():
    """Busur 0..90 derajat, r=100 -> panjang = (π/2)·100."""
    a = C.Arc((0, 0), 100, 0, 90)
    assert a.sweep_deg() == pytest.approx(90.0)
    assert a.length() == pytest.approx(math.pi / 2 * 100)


def test_arc_wraps_through_zero():
    a = C.Arc((0, 0), 10, 350, 10)
    assert a.sweep_deg() == pytest.approx(20.0)


def test_arc_point_at_cardinal_points():
    a = C.Arc((0, 0), 100, 0, 90)
    assert a.point_at(0.0) == pytest.approx((100.0, 0.0), abs=1e-9)
    assert a.point_at(1.0) == pytest.approx((0.0, 100.0), abs=1e-9)


def test_circle_circumference_and_area():
    c = C.Circle((0, 0), 50)
    assert c.length() == pytest.approx(2 * math.pi * 50)
    assert c.area() == pytest.approx(math.pi * 2500)


# ---------------------------------------------------------------------------
# Operasi geometri
# ---------------------------------------------------------------------------
def test_line_intersection_perpendicular():
    a = C.Line((0, 0), (10, 0))
    b = C.Line((5, -5), (5, 5))
    assert C.line_intersection(a, b) == pytest.approx((5.0, 0.0), abs=1e-9)


def test_line_intersection_parallel_returns_none():
    a = C.Line((0, 0), (10, 0))
    b = C.Line((0, 5), (10, 5))
    assert C.line_intersection(a, b) is None


def test_line_intersection_extends_beyond_segments():
    """Potong garis TAK terbatas: perpotongan di luar segmen tetap ditemukan."""
    a = C.Line((0, 0), (1, 0))
    b = C.Line((5, -1), (5, 1))
    assert C.line_intersection(a, b) == pytest.approx((5.0, 0.0), abs=1e-9)


def test_offset_left_moves_to_positive_normal():
    """Garis (0,0)->(100,0): normal kiri adalah +y."""
    l = C.Line((0, 0), (100, 0))
    o = C.offset_line(l, 20, "left")
    assert o.start == pytest.approx((0.0, 20.0), abs=1e-9)
    assert o.end == pytest.approx((100.0, 20.0), abs=1e-9)
    assert o.length() == pytest.approx(100.0)


def test_offset_right_mirrors_left():
    l = C.Line((0, 0), (100, 0))
    assert C.offset_line(l, 20, "right").start == pytest.approx((0.0, -20.0), abs=1e-9)


def test_offset_rejects_zero_or_negative():
    l = C.Line((0, 0), (10, 0))
    with pytest.raises(ValueError):
        C.offset_line(l, 0)
    with pytest.raises(ValueError):
        C.offset_line(l, 10, "atas")


def test_trim_between_two_cuts():
    """Garis (0,0)->(100,0) dipotong di x=30 dan x=70 -> panjang 40."""
    l = C.Line((0, 0), (100, 0))
    t = C.trim_line(l, (30, 0), (70, 0))
    assert t is not None
    assert t.length() == pytest.approx(40.0)


def test_trim_with_one_cut_keeps_far_end():
    l = C.Line((0, 0), (100, 0))
    t = C.trim_line(l, (30, 0), None)
    assert t is not None
    assert math.dist(t.start, (30.0, 0.0)) < 1e-9
    assert math.dist(t.end, (100.0, 0.0)) < 1e-9


def test_trim_without_cuts_returns_none():
    assert C.trim_line(C.Line((0, 0), (10, 0)), None, None) is None


def test_trim_projects_point_onto_line():
    """Titik potong yang tidak tepat di garis tetap diproyeksikan, bukan ditolak."""
    l = C.Line((0, 0), (100, 0))
    t = C.trim_line(l, (30, 5), (70, -5))
    assert t is not None
    assert t.length() == pytest.approx(40.0)


# ---------------------------------------------------------------------------
# Fillet
# ---------------------------------------------------------------------------
def test_fillet_right_angle_centre():
    """Dua garis saling tegak lurus di titik asal, r=20 -> pusat (20,20)."""
    a = C.Line((0, 0), (100, 0))
    b = C.Line((0, 0), (0, 100))
    f = C.fillet_lines(a, b, 20)
    assert f["ok"] is True
    assert f["centre"][0] == pytest.approx(20.0, abs=1e-9)
    assert f["centre"][1] == pytest.approx(20.0, abs=1e-9)
    assert f["angle_between_deg"] == pytest.approx(90.0, abs=1e-9)


def test_fillet_tangent_points_are_radius_from_centre():
    a = C.Line((0, 0), (100, 0))
    b = C.Line((0, 0), (0, 100))
    f = C.fillet_lines(a, b, 20)
    for key in ("tangent_a", "tangent_b"):
        pt = f[key]
        d = math.dist(pt, f["centre"])
        assert d == pytest.approx(20.0, abs=1e-9)


def test_fillet_axis_aligned_tangent_points():
    a = C.Line((0, 0), (100, 0))
    b = C.Line((0, 0), (0, 100))
    f = C.fillet_lines(a, b, 20)
    # Titik singgung jatuh tepat di (20,0) dan (0,20)
    pts = sorted([f["tangent_a"], f["tangent_b"]])
    assert pts[0] == pytest.approx((0.0, 20.0), abs=1e-9)
    assert pts[1] == pytest.approx((20.0, 0.0), abs=1e-9)


def test_fillet_parallel_lines_reports_failure():
    a = C.Line((0, 0), (100, 0))
    b = C.Line((0, 50), (100, 50))
    f = C.fillet_lines(a, b, 10)
    assert f["ok"] is False
    assert "sejajar" in f["reason"].lower()


def test_fillet_radius_too_large_reports_failure():
    a = C.Line((0, 0), (10, 0))
    b = C.Line((0, 0), (0, 10))
    f = C.fillet_lines(a, b, 100)
    assert f["ok"] is False
    assert "radius" in f["reason"].lower()


def test_fillet_rejects_non_positive_radius():
    with pytest.raises(ValueError):
        C.fillet_lines(C.Line((0, 0), (10, 0)), C.Line((0, 0), (0, 10)), 0)


# ---------------------------------------------------------------------------
# Extend
# ---------------------------------------------------------------------------
def test_extend_end_to_boundary():
    l = C.Line((0, 0), (10, 0))
    boundary = C.Line((30, -5), (30, 5))
    e = C.extend_line(l, boundary, "end")
    assert e is not None
    assert e.end == pytest.approx((30.0, 0.0), abs=1e-9)
    assert e.start == pytest.approx((0.0, 0.0), abs=1e-9)


def test_extend_start_to_boundary():
    l = C.Line((10, 0), (20, 0))
    boundary = C.Line((0, -5), (0, 5))
    e = C.extend_line(l, boundary, "start")
    assert e is not None
    assert e.start == pytest.approx((0.0, 0.0), abs=1e-9)


def test_extend_parallel_returns_none():
    l = C.Line((0, 0), (10, 0))
    assert C.extend_line(l, C.Line((0, 5), (10, 5))) is None


# ---------------------------------------------------------------------------
# Layer
# ---------------------------------------------------------------------------
def test_layer_table_has_default_layer_zero():
    t = C.LayerTable()
    assert t.get("0") is not None
    assert "0" in t.visible()


def test_duplicate_layer_rejected():
    t = C.LayerTable()
    t.add(C.Layer("DINDING"))
    with pytest.raises(ValueError):
        t.add(C.Layer("DINDING"))


def test_locked_layer_blocks_editing():
    t = C.LayerTable()
    t.add(C.Layer("DINDING", locked=True))
    with pytest.raises(ValueError) as exc:
        t.require_editable("DINDING")
    assert "terkunci" in str(exc.value)


def test_frozen_layer_is_hidden():
    t = C.LayerTable()
    t.add(C.Layer("DINDING", frozen=True))
    assert "DINDING" not in t.visible()


def test_unknown_layer_rejected():
    t = C.LayerTable()
    with pytest.raises(ValueError):
        t.require_editable("TIDAK ADA")


# ---------------------------------------------------------------------------
# Dimensi
# ---------------------------------------------------------------------------
def test_dimension_measures_distance():
    d = C.Dimension((0, 0), (3000, 4000))
    assert d.measured() == pytest.approx(5000.0)
    assert d.label() == "5000.0"


def test_dimension_custom_text_overrides():
    d = C.Dimension((0, 0), (1000, 0), text="±0.000")
    assert d.label() == "±0.000"


# ---------------------------------------------------------------------------
# Snap
# ---------------------------------------------------------------------------
def test_snap_finds_endpoint():
    l = C.Line((0, 0), (1000, 0))
    s = C.snap_point((30, 20), [l], tolerance=50)
    assert s is not None
    assert s["kind"] == "endpoint"
    assert s["point"] == (0.0, 0.0)


def test_snap_prefers_endpoint_over_midpoint():
    """Titik tengah garis 1000 mm ada di 500; cursor dekat 500 tetapi ada
    ujung lain dalam toleransi -> ujung menang karena prioritas."""
    l = C.Line((0, 0), (40, 0))
    s = C.snap_point((45, 0), [l], tolerance=100)
    assert s["kind"] == "endpoint"


def test_snap_finds_midpoint_when_no_endpoint_near():
    l = C.Line((0, 0), (1000, 0))
    s = C.snap_point((505, 5), [l], tolerance=50)
    assert s is not None
    assert s["kind"] == "midpoint"
    assert s["point"][0] == pytest.approx(500.0)


def test_snap_finds_intersection():
    """Persilangan diambil alih-alih titik tengah ketika koordinatnya sama.

    Regresi: dulu urutannya midpoint > intersection sehingga hasil bergantung
    pada urutan pemeriksaan internal, bukan pada aturan yang dinyatakan.
    """
    a = C.Line((0, 0), (1000, 0))
    b = C.Line((500, -500), (500, 500))
    s = C.snap_point((505, 5), [a, b], tolerance=30)
    assert s is not None
    assert s["kind"] == "intersection"
    assert s["point"] == pytest.approx((500.0, 0.0), abs=1e-9)


def test_snap_intersection_beats_midpoint_at_same_point():
    """Dua garis berpotongan tepat di titik tengah keduanya."""
    a = C.Line((0, 0), (1000, 0))
    b = C.Line((500, -500), (500, 500))
    s = C.snap_point((502, 3), [a, b], tolerance=20)
    assert s["kind"] == "intersection"


def test_snap_finds_centre_of_circle():
    c = C.Circle((1000, 1000), 200)
    s = C.snap_point((1010, 1005), [c], tolerance=50)
    assert s is not None
    assert s["kind"] == "center"


def test_snap_grid_when_nothing_else():
    s = C.snap_point((107, 93), [], tolerance=50, grid=100)
    assert s is not None
    assert s["kind"] == "grid"
    assert s["point"] == (100.0, 100.0)


def test_snap_returns_none_outside_tolerance():
    l = C.Line((0, 0), (100, 0))
    assert C.snap_point((5000, 5000), [l], tolerance=50) is None


def test_snap_respects_kind_filter():
    """Bila midpoint dilarang, titik tengah tidak boleh dikembalikan."""
    l = C.Line((0, 0), (1000, 0))
    s = C.snap_point((505, 5), [l], tolerance=50, kinds=("endpoint",))
    assert s is None


def test_snap_rejects_zero_tolerance():
    with pytest.raises(ValueError):
        C.snap_point((0, 0), [], tolerance=0)


# ---------------------------------------------------------------------------
# Gambar & undo/redo
# ---------------------------------------------------------------------------
def test_add_and_undo():
    d = C.Drawing()
    d.add(C.Line((0, 0), (10, 0)))
    assert len(d.entities) == 1
    assert d.can_undo() is True
    assert d.undo() is True
    assert len(d.entities) == 0


def test_redo_restores_after_undo():
    d = C.Drawing()
    d.add(C.Line((0, 0), (10, 0)))
    d.undo()
    assert d.can_redo() is True
    d.redo()
    assert len(d.entities) == 1


def test_new_action_clears_redo():
    d = C.Drawing()
    d.add(C.Line((0, 0), (10, 0)))
    d.undo()
    d.add(C.Line((0, 0), (20, 0)))
    assert d.can_redo() is False


def test_undo_with_empty_history_returns_false():
    assert C.Drawing().undo() is False
    assert C.Drawing().redo() is False


def test_history_is_bounded():
    """Batas riwayat menjaga memori: aksi lama terbuang, bukan tumbuh terus."""
    d = C.Drawing(max_history=3)
    for i in range(10):
        d.add(C.Line((i, 0), (i + 1, 0)))
    undos = 0
    while d.undo():
        undos += 1
    assert undos == 3


def test_undo_restores_removed_entity():
    d = C.Drawing()
    line = C.Line((0, 0), (10, 0))
    d.add(line)
    d.remove(line)
    assert len(d.entities) == 0
    d.undo()
    assert len(d.entities) == 1


def test_replace_tracks_history():
    d = C.Drawing()
    old = C.Line((0, 0), (10, 0))
    d.add(old)
    d.replace(old, C.Line((0, 0), (99, 0)))
    assert d.entities[0].length() == pytest.approx(99.0)
    d.undo()
    assert d.entities[0].length() == pytest.approx(10.0)


def test_locked_layer_prevents_add():
    d = C.Drawing()
    d.layers.add(C.Layer("KUNCI", locked=True))
    with pytest.raises(ValueError):
        d.add(C.Line((0, 0), (10, 0), layer="KUNCI"))


def test_frozen_layer_entities_are_hidden():
    """Bekukan layer SETELAH objeknya ada — layer beku menolak penyuntingan."""
    d = C.Drawing()
    d.layers.add(C.Layer("BEKU"))
    d.add(C.Line((0, 0), (10, 0), layer="BEKU"))
    d.add(C.Line((0, 0), (20, 0), layer="0"))
    d.layers.get("BEKU").frozen = True
    assert len(d.entities) == 2
    assert len(d.visible_entities()) == 1


def test_frozen_layer_blocks_new_entities():
    """Layer beku bukan hanya disembunyikan: ia tidak boleh ditulisi."""
    d = C.Drawing()
    d.layers.add(C.Layer("BEKU", frozen=True))
    with pytest.raises(ValueError):
        d.add(C.Line((0, 0), (10, 0), layer="BEKU"))


def test_total_length_sums_entities():
    d = C.Drawing()
    d.add(C.Line((0, 0), (10, 0)))
    d.add(C.Circle((0, 0), 10))
    assert d.total_length() == pytest.approx(10 + 2 * math.pi * 10)


def test_bbox_covers_all_entities():
    d = C.Drawing()
    d.add(C.Line((0, 0), (100, 0)))
    d.add(C.Circle((50, 50), 10))
    bb = d.bbox()
    assert bb["min_x"] == pytest.approx(0.0)
    assert bb["max_y"] == pytest.approx(60.0)


def test_bbox_of_arc_uses_actual_arc_not_full_circle():
    """Regresi: busur 0..90 derajat tidak boleh memberi bbox lingkaran penuh."""
    d = C.Drawing()
    d.add(C.Arc((1000, 1000), 500, 0, 90))
    bb = d.bbox()
    assert bb["min_x"] == pytest.approx(1000.0), "busur tidak menyentuh x < 1000"
    assert bb["min_y"] == pytest.approx(1000.0), "busur tidak menyentuh y < 1000"
    assert bb["max_x"] == pytest.approx(1500.0)
    assert bb["max_y"] == pytest.approx(1500.0)


def test_bbox_of_arc_includes_passing_cardinal():
    """Busur 270..90 derajat melewati titik terendah (270°) dan teratas (90°)."""
    d = C.Drawing()
    d.add(C.Arc((0, 0), 100, 270, 90))
    bb = d.bbox()
    assert bb["min_y"] == pytest.approx(-100.0)
    assert bb["max_y"] == pytest.approx(100.0)


def test_bbox_empty_drawing_is_none():
    assert C.Drawing().bbox() is None


def test_demo_drawing_structure():
    d = C.demo_drawing()
    assert len(d.entities) == 5
    layers = {l.name for l in d.layers.layers.values()}
    assert {"DINDING", "DIMENSI", "PINTU"} <= layers


def test_drawing_states_missing_export():
    d = C.Drawing()
    notes = " ".join(d.as_dict()["notes"]).lower()
    assert "dxf" in notes
