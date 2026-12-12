"""Verifikasi entitas BIM: geometri, jadwal material, denah, potongan, clash."""
from __future__ import annotations

import math

import pytest

from cengine import bim
from cengine.bim import BuildingModel, Opening, Roof, Slab, Stair, Wall


# ---------------------------------------------------------------------------
# Geometri dasar
# ---------------------------------------------------------------------------
def test_polygon_area_square():
    assert bim.polygon_area([(0, 0), (4, 0), (4, 3), (0, 3)]) == pytest.approx(12.0)


def test_polygon_area_is_signed_but_magnitude_correct():
    """Arah lilit membalik tanda, besarannya tetap sama."""
    ccw = bim.polygon_area([(0, 0), (4, 0), (4, 3), (0, 3)])
    cw = bim.polygon_area([(0, 3), (4, 3), (4, 0), (0, 0)])
    assert ccw == pytest.approx(-cw)


def test_point_in_polygon():
    square = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert bim.point_in_polygon((5, 5), square) is True
    assert bim.point_in_polygon((15, 5), square) is False


def test_segment_distance_parallel():
    assert bim.segment_distance((0, 0), (10, 0), (0, 5), (10, 5)) == pytest.approx(5.0)


def test_segment_distance_intersecting_is_zero():
    assert bim.segment_distance((0, 0), (10, 0), (5, -5), (5, 5)) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Dinding & bukaan
# ---------------------------------------------------------------------------
def _wall(**kw):
    base = dict(name="W1", start=(0, 0), end=(5000, 0), thickness=200,
                level="L1", height=3000)
    base.update(kw)
    return Wall(**base)


def test_wall_length_and_areas():
    w = _wall(openings=[Opening("window", 1200, 1500, 1000, 900, "J1")])
    assert w.length() == pytest.approx(5000.0)
    assert w.gross_area() == pytest.approx(15_000_000.0)
    assert w.opening_area() == pytest.approx(1_800_000.0)
    assert w.net_area() == pytest.approx(13_200_000.0)


def test_wall_volume_uses_net_area():
    """Volume = luas bersih × tebal; bukaan mengurangi volume."""
    w = _wall(openings=[Opening("door", 900, 2100, 1000, 0, "P1")])
    expected = (5000 * 3000 - 900 * 2100) * 200
    assert w.volume() == pytest.approx(expected)


def test_wall_direction_and_orientation():
    assert _wall().is_horizontal() is True
    assert _wall().is_vertical() is False
    v = _wall(start=(0, 0), end=(0, 5000))
    assert v.is_vertical() is True


def test_building_rejects_opening_outside_wall():
    m = BuildingModel()
    m.add_level("L1", 0)
    with pytest.raises(ValueError) as exc:
        m.add_wall(_wall(openings=[Opening("door", 900, 2100, 4500, 0)]))
    assert "keluar dari dinding" in str(exc.value)


def test_building_rejects_overlapping_openings():
    m = BuildingModel()
    m.add_level("L1", 0)
    with pytest.raises(ValueError) as exc:
        m.add_wall(_wall(openings=[
            Opening("window", 1200, 1500, 1000, 900),
            Opening("window", 1200, 1500, 1500, 900),
        ]))
    assert "menimpa" in str(exc.value)


def test_building_rejects_opening_taller_than_wall():
    m = BuildingModel()
    m.add_level("L1", 0)
    with pytest.raises(ValueError) as exc:
        m.add_wall(_wall(openings=[Opening("window", 1000, 2500, 500, 900)]))
    assert "lebih tinggi" in str(exc.value)


def test_building_rejects_unknown_level():
    m = BuildingModel()
    with pytest.raises(ValueError):
        m.add_wall(_wall(level="Tidak Ada"))


def test_building_rejects_zero_length_wall():
    m = BuildingModel()
    m.add_level("L1", 0)
    with pytest.raises(ValueError):
        m.add_wall(_wall(start=(0, 0), end=(0, 0)))


# ---------------------------------------------------------------------------
# Pelat, atap, tangga
# ---------------------------------------------------------------------------
def test_slab_area_and_volume():
    s = Slab("S1", "L1", [(0, 0), (8000, 0), (8000, 8000), (0, 8000)], 120)
    assert s.area() == pytest.approx(64_000_000.0)
    assert s.volume() == pytest.approx(64_000_000.0 * 120)


def test_flat_roof_slope_area_equals_plan():
    r = Roof("R", "Atap", 8000, 8000, pitch_deg=0, kind="flat")
    assert r.slope_area() == pytest.approx(r.plan_area())


def test_gable_roof_slope_area_exceeds_plan():
    """Atap miring punya luas permukaan lebih besar daripada luas denah."""
    r = Roof("R", "Atap", 8000, 8000, pitch_deg=30, kind="gable")
    assert r.slope_area() > r.plan_area()


def test_gable_roof_slope_area_formula():
    """Dua bidang: setiap bidang panjang lereng = (b/2)/cos(pitch)."""
    w, L, pitch = 8000.0, 10000.0, 30.0
    r = Roof("R", "Atap", w, L, pitch_deg=pitch, kind="gable")
    half = w / 2.0
    slope_len = half / math.cos(math.radians(pitch))
    assert r.slope_area() == pytest.approx(2 * slope_len * L, rel=1e-9)


def test_roof_ridge_height():
    """Puncak pelana = (lebar/2)·tan(pitch)."""
    r = Roof("R", "Atap", 8000, 8000, pitch_deg=30, kind="gable")
    assert r.ridge_height() == pytest.approx(4000 * math.tan(math.radians(30)))


def test_stair_riser_and_tread():
    """Riser = rise/risers; tread = run/(risers−1)."""
    st = Stair("T", "L1", total_rise=3500, total_run=4000, width=1200, risers=20)
    assert st.riser_height() == pytest.approx(175.0)
    assert st.tread_depth() == pytest.approx(4000 / 19)


def test_stair_comfort_rule_reports_value():
    st = Stair("T", "L1", total_rise=3500, total_run=4000, width=1200, risers=20)
    comfort = st.comfort_rule()
    # 2·175 + 210.5 = 560.5 mm
    assert comfort["value"] == pytest.approx(560.5, abs=0.1)


def test_stair_rejects_single_riser():
    m = BuildingModel()
    m.add_level("L1", 0)
    with pytest.raises(ValueError):
        m.add_stair(Stair("T", "L1", 3000, 3000, 1000, risers=1))


# ---------------------------------------------------------------------------
# Jadwal material
# ---------------------------------------------------------------------------
def test_takeoff_totals_match_element_sum():
    m = bim.demo_house()
    t = bim.quantity_takeoff(m)
    total_wall_volume = sum(w.volume() for w in m.walls.values()) / 1e9
    summed = sum(v["wall_volume_m3"] for v in t["by_level"].values())
    assert summed == pytest.approx(total_wall_volume, rel=1e-6)


def test_takeoff_counts_openings():
    m = bim.demo_house()
    t = bim.quantity_takeoff(m)
    assert t["counts"]["doors"] == 4
    assert t["counts"]["windows"] == 10
    assert sum(t["door_types"].values()) == 4
    assert sum(t["window_types"].values()) == 10


def test_takeoff_groups_by_material():
    m = bim.demo_house()
    t = bim.quantity_takeoff(m)
    assert "bata" in t["by_material_m3"]
    assert t["by_material_m3"]["bata"] > 0


def test_takeoff_states_exclusions():
    m = bim.demo_house()
    notes = " ".join(bim.quantity_takeoff(m)["notes"]).lower()
    assert "pembesian" in notes


# ---------------------------------------------------------------------------
# Denah & potongan
# ---------------------------------------------------------------------------
def test_storey_plan_cuts_openings_at_height():
    """Jendela (ambang 900, tinggi 1500) terpotong pada 1000.

    Pintu (ambang 0, tinggi 2100) JUGA terpotong pada 1000 — itu benar:
    potongan denah melewati badan pintu. Yang membedakan pintu dan jendela
    adalah ambangnya, bukan apakah ia terpotong.
    """
    m = bim.demo_house()
    plan = bim.storey_plan(m, "Lantai 1", cut_height=1000)
    cuts = [o for w in plan["walls"] for o in w["openings_cut"]]
    assert any(o["kind"] == "window" for o in cuts)
    assert any(o["kind"] == "door" for o in cuts)


def test_storey_plan_above_openings_cuts_nothing():
    """Potongan di atas seluruh bukaan (2500 mm) tidak memotong apa pun.

    Dinding tinggi 3500 sehingga potongan masih di dalam dinding, tetapi
    di atas puncak pintu (2100) dan jendela (2400).
    """
    m = bim.demo_house()
    plan = bim.storey_plan(m, "Lantai 1", cut_height=2500)
    cuts = [o for w in plan["walls"] for o in w["openings_cut"]]
    assert cuts == []


def test_storey_plan_opening_below_cut_is_excluded():
    """Bukaan dengan ambang di atas garis potong tidak terpotong.

    Jendela ambang 900 + tinggi 1500 = puncak 2400. Potong di 2500 -> di atasnya.
    """
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_wall(Wall("W1", (0, 0), (5000, 0), 200, "L1", 3500,
                    openings=[Opening("window", 1200, 1500, 1000, 900, "J1")]))
    below = bim.storey_plan(m, "L1", cut_height=1500)
    above = bim.storey_plan(m, "L1", cut_height=2500)
    assert len(below["walls"][0]["openings_cut"]) == 1
    assert above["walls"][0]["openings_cut"] == []


def test_storey_plan_rejects_unknown_level():
    m = bim.demo_house()
    with pytest.raises(ValueError):
        bim.storey_plan(m, "Lantai 99")


def test_section_reports_walls_crossed():
    m = bim.demo_house()
    sec = bim.section(m, axis="y", position=4000)
    # Dinding internal berada pada y=4000 -> harus terpotong
    names = [w["name"] for w in sec["walls_cut"]]
    assert any("W-I" in n for n in names)


def test_section_base_and_top_from_level():
    m = bim.demo_house()
    sec = bim.section(m, axis="y", position=4000)
    l2 = next(w for w in sec["walls_cut"] if "Lantai 2" in w["name"])
    assert l2["base"] == pytest.approx(3500.0)
    assert l2["top"] == pytest.approx(7000.0)


# ---------------------------------------------------------------------------
# Clash detection
# ---------------------------------------------------------------------------
def test_corner_meeting_is_not_a_clash():
    """Pertemuan sudut adalah sambungan — bukan bentrok."""
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_wall(Wall("A", (0, 0), (5000, 0), 200, "L1", 3000))
    m.add_wall(Wall("B", (5000, 0), (5000, 5000), 200, "L1", 3000))
    assert bim.clash_report(m)["count"] == 0


def test_tee_junction_is_not_a_clash():
    """Ujung satu dinding menempel di sisi dinding lain: sambungan T."""
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_wall(Wall("A", (0, 0), (8000, 0), 200, "L1", 3000))
    m.add_wall(Wall("B", (4000, 0), (4000, 4000), 200, "L1", 3000))
    assert bim.clash_report(m)["count"] == 0


def test_crossing_walls_are_reported_as_penetration():
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_wall(Wall("A", (0, 0), (8000, 0), 200, "L1", 3000))
    m.add_wall(Wall("B", (4000, -3000), (4000, 3000), 200, "L1", 3000))
    report = bim.clash_report(m)
    assert report["count"] == 1
    assert report["clashes"][0]["type"] == "tembus"
    assert report["ok"] is False


def test_parallel_walls_within_tolerance_are_flagged():
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_wall(Wall("A", (0, 0), (8000, 0), 200, "L1", 3000))
    m.add_wall(Wall("B", (0, 15), (8000, 15), 200, "L1", 3000))
    report = bim.clash_report(m, tolerance=20)
    assert report["count"] == 1
    assert report["clashes"][0]["type"] == "berdekatan"


def test_well_separated_walls_do_not_clash():
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_wall(Wall("A", (0, 0), (8000, 0), 200, "L1", 3000))
    m.add_wall(Wall("B", (0, 1000), (8000, 1000), 200, "L1", 3000))
    assert bim.clash_report(m)["count"] == 0


def test_walls_on_different_levels_are_not_compared():
    m = BuildingModel()
    m.add_level("L1", 0)
    m.add_level("L2", 3500)
    m.add_wall(Wall("A", (0, 0), (8000, 0), 200, "L1", 3000))
    m.add_wall(Wall("B", (4000, -3000), (4000, 3000), 200, "L2", 3000))
    assert bim.clash_report(m)["count"] == 0


def test_demo_house_has_no_clashes():
    """Model demo harus bersih — bila tidak, contoh yang ditampilkan cacat."""
    report = bim.clash_report(bim.demo_house())
    assert report["count"] == 0
    assert report["ok"] is True


# ---------------------------------------------------------------------------
# IFC
# ---------------------------------------------------------------------------
def test_ifc_maps_every_element_class():
    m = bim.demo_house()
    ifc = bim.to_ifc(m)
    for cls in ("IfcBuilding", "IfcBuildingStorey", "IfcGridAxis", "IfcWall",
                "IfcDoor", "IfcWindow", "IfcSlab", "IfcRoof", "IfcStair"):
        assert cls in ifc["by_class"], cls


def test_ifc_entity_count_matches_building():
    m = bim.demo_house()
    ifc = bim.to_ifc(m)
    c = m.counts()
    # Building + storey + grid + wall + pintu + jendela + slab + roof + stair
    expected = (1 + c["levels"] + c["grids"] + c["walls"] + c["doors"]
                + c["windows"] + c["slabs"] + c["roofs"] + c["stairs"])
    assert ifc["count"] == expected


def test_ifc_states_it_is_not_a_file():
    ifc = bim.to_ifc(bim.demo_house())
    notes = " ".join(ifc["notes"]).lower()
    assert "bukan serialisasi" in notes or "bukan berkas" in notes


def test_ifc_attributes_carry_geometry():
    m = bim.demo_house()
    ifc = bim.to_ifc(m)
    wall = next(e for e in ifc["entities"] if e["ifc_class"] == "IfcWall")
    assert wall["attributes"]["Length"] > 0
    assert wall["attributes"]["Thickness"] > 0


# ---------------------------------------------------------------------------
# Model demo
# ---------------------------------------------------------------------------
def test_demo_house_is_labelled_synthetic():
    m = bim.demo_house()
    assert "SINTETIS" in m.name


def test_demo_house_counts():
    c = bim.demo_house().counts()
    assert c["levels"] == 3
    assert c["walls"] == 10
    assert c["doors"] == 4


def test_storey_height_between_levels():
    m = bim.demo_house()
    assert m.storey_height("Lantai 1") == pytest.approx(3500.0)
    assert m.storey_height("Atap") is None
