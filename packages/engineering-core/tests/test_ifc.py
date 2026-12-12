"""Verifikasi impor IFC (#7 celah impor).

Fixture ``fixtures/demo-house.ifc`` dihasilkan oleh IfcOpenShell 0.9 — bukan
tulisan tangan — sehingga menguji parser terhadap berkas yang benar-benar sah
menurut implementasi IFC pihak ketiga.

Fokus uji: **skala satuan**. Berkas IFC nyata menyatakan geometri dalam mm
sementara ``IfcBuildingStorey.Elevation`` sering dalam meter. Salah menangani
ini membuat dinding 6 m terbaca 6000 m — tampak wajar, salah total.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from cengine import ifc
from cengine.bim import BuildingModel

FIXTURE = Path(__file__).parent / "fixtures" / "demo-house.ifc"


@pytest.fixture(scope="module")
def text() -> str:
    return FIXTURE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def imported(text: str) -> ifc.IfcImport:
    return ifc.parse_ifc(text)


@pytest.fixture(scope="module")
def model(imported: ifc.IfcImport) -> BuildingModel:
    return ifc.ifc_model_to_building(imported)


# ---------------------------------------------------------------------------
# Pembacaan dasar
# ---------------------------------------------------------------------------
def test_fixture_is_real_ifc(text):
    assert text.startswith("ISO-10303-21;")
    assert "FILE_SCHEMA(('IFC4'))" in text
    assert text.rstrip().endswith("END-ISO-10303-21;")


def test_parses_all_entities(imported):
    assert imported.summary()["entity_count"] > 40


def test_detects_millimetre_unit(imported):
    assert imported.length_unit == "mm"
    assert imported.length_scale == pytest.approx(0.001)


def test_reads_two_storeys(imported):
    assert len(imported.storeys) == 2
    names = [s["name"] for s in imported.storeys]
    assert names == ["Lantai 1", "Lantai 2"]


def test_reads_walls_and_slab(imported):
    assert len(imported.walls) == 2
    assert len(imported.slabs) == 1


def test_nothing_is_silently_skipped(imported):
    """Elemen yang dilewati harus dihitung, bukan dihilangkan diam-diam."""
    assert imported.skipped == {}


# ---------------------------------------------------------------------------
# Skala satuan — inti kebenaran geometri
# ---------------------------------------------------------------------------
def test_wall_lengths_converted_to_millimetres(model):
    """bim.py bekerja dalam mm; berkas mm 6000 harus tetap 6000 (bukan 6 juta)."""
    lengths = sorted(round(w.length(), 3) for w in model.walls.values())
    assert lengths == [4000.0, 6000.0]


def test_wall_thickness_and_height_in_millimetres(model):
    for wall in model.walls.values():
        assert wall.thickness == pytest.approx(200.0)
        assert wall.height == pytest.approx(3000.0)


def test_slab_area_and_thickness(model):
    slab = next(iter(model.slabs.values()))
    assert slab.area() == pytest.approx(48_000_000.0)   # 8 m x 6 m dalam mm²
    assert slab.thickness == pytest.approx(200.0)


def test_storey_elevations_in_millimetres(model):
    elevations = {k: round(v.elevation, 3) for k, v in model.levels.items()}
    assert elevations["Lantai 1"] == pytest.approx(0.0)
    assert elevations["Lantai 2"] == pytest.approx(3200.0)


def test_levels_are_sorted_by_elevation(model):
    order = [lv.elevation for lv in model.levels.values()]
    assert order == sorted(order)


# ---------------------------------------------------------------------------
# Penempatan elemen pada level
# ---------------------------------------------------------------------------
def test_walls_belong_to_first_storey(model):
    assert {w.level for w in model.walls.values()} == {"Lantai 1"}


def test_slab_belongs_to_second_storey(model):
    slab = next(iter(model.slabs.values()))
    assert slab.level == "Lantai 2"


def test_wall_names_preserved(model):
    assert set(model.walls) == {"Dinding A", "Dinding B"}


# ---------------------------------------------------------------------------
# Parsing angka — bug senyap yang pernah terjadi
# ---------------------------------------------------------------------------
def test_scientific_notation_is_one_number():
    """``5.E+06`` adalah satu angka, bukan ``5`` dan ``06``."""
    assert ifc._numbers("((0.,0.),(5.E+06,150000.))") == [0.0, 0.0, 5000000.0, 150000.0]


def test_negative_and_small_numbers():
    assert ifc._numbers("(-1.5E-03, 2, .5)") == pytest.approx([-0.0015, 2.0, 0.5])


def test_number_regex_ignores_entity_id_hash():
    assert ifc._numbers("#123") == [123.0]


# ---------------------------------------------------------------------------
# Penanganan berkas bermasalah
# ---------------------------------------------------------------------------
def test_rejects_non_ifc_text():
    with pytest.raises(ifc.IfcError) as exc:
        ifc.parse_ifc("bukan berkas IFC sama sekali")
    assert "ISO-10303-21" in str(exc.value)


def test_rejects_truncated_file(text):
    with pytest.raises(ifc.IfcError) as exc:
        ifc.parse_ifc(text.replace("END-ISO-10303-21;", ""))
    assert "tidak lengkap" in str(exc.value)


def test_rejects_unbalanced_entity(text):
    """Kurung yang tidak ditutup harus ditolak, bukan menghasilkan model kosong."""
    broken = text.replace("(0.,0.),(0.,200.)", "(0.,0.),(0.,200.", 1)
    assert broken != text, "fixture tidak memuat profil yang diharapkan"
    with pytest.raises(ifc.IfcError):
        ifc.parse_ifc(broken)


def test_rejects_file_without_storeys():
    minimal = (
        "ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
        "#1=IFCPROJECT('a',$,'P',$,$,$,$,$,$);\n"
        "ENDSEC;\nEND-ISO-10303-21;\n"
    )
    imp = ifc.parse_ifc(minimal)
    with pytest.raises(ifc.IfcError) as exc:
        ifc.ifc_model_to_building(imp)
    assert "IfcBuildingStorey" in str(exc.value)


# ---------------------------------------------------------------------------
# Nama entitas
# ---------------------------------------------------------------------------
def test_entity_name_uses_schema_index(imported):
    # IfcRoot: GlobalId, OwnerHistory, Name, Description
    assert ifc._entity_name(imported.entities, 16, "fallback").startswith("Lantai")


def test_entity_name_falls_back_when_missing():
    from cengine.ifc import _Ent, _entity_name
    ent = {1: _Ent(1, "IFCWALL", "'guid',$,$,$,$,$,$,$")}
    assert _entity_name(ent, 1, "cadangan") == "cadangan"


# ---------------------------------------------------------------------------
# Integrasi dengan BIM
# ---------------------------------------------------------------------------
def test_imported_model_supports_quantity_takeoff(model):
    from cengine import bim
    takeoff = bim.quantity_takeoff(model)
    # dua dinding 6 m & 4 m, tinggi 3 m, tebal 0,2 m -> 6,0 m3
    assert takeoff["by_level"]["Lantai 1"]["wall_volume_m3"] == pytest.approx(6.0)
    assert takeoff["by_level"]["Lantai 2"]["slab_volume_m3"] == pytest.approx(9.6)


def test_imported_model_can_produce_plan(model):
    from cengine import bim
    plan = bim.storey_plan(model, "Lantai 1")
    assert "walls" in plan or "entities" in plan or isinstance(plan, dict)

# ---------------------------------------------------------------------------
# Bukaan dari void (berkas dengan pintu)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def door_imported() -> ifc.IfcImport:
    from cengine.demo_ifc_door import DEMO_IFC_DOOR
    return ifc.parse_ifc(DEMO_IFC_DOOR)


@pytest.fixture(scope="module")
def door_model(door_imported: ifc.IfcImport) -> BuildingModel:
    return ifc.ifc_model_to_building(door_imported)


def test_opening_is_detected(door_imported):
    assert len(door_imported.openings) == 1
    assert door_imported.summary()["openings"] == 1


def test_opening_size_from_void(door_model):
    wall = door_model.walls["Dinding A"]
    assert len(wall.openings) == 1
    door = wall.openings[0]
    assert door.kind == "door"
    assert door.width == pytest.approx(900.0)
    assert door.height == pytest.approx(2100.0)


def test_opening_offset_is_scaled(door_model):
    """Offset placement (mm) harus terskala seperti profil.

    Regresi nyata: offset 3000 mm ditambahkan mentah ke panjang dinding yang
    sudah dalam mm, lalu ter-clamp ke 5100 mm — pintu di ujung dinding, diam
    tanpa galat.
    """
    door = door_model.walls["Dinding A"].openings[0]
    assert door.offset == pytest.approx(3000.0)
    assert door.sill == pytest.approx(0.0)


def test_opening_fits_inside_wall(door_model):
    wall = door_model.walls["Dinding A"]
    door = wall.openings[0]
    assert 0 <= door.offset
    assert door.offset + door.width <= wall.length()


def test_wall_without_opening_stays_empty(door_model):
    assert door_model.walls["Dinding B"].openings == []


def test_door_reduces_wall_net_area(door_model):
    from cengine import bim
    takeoff = bim.quantity_takeoff(door_model)
    l1 = takeoff["by_level"]["Lantai 1"]
    gross = 6.0 * 3.0 + 4.0 * 3.0
    assert l1["wall_net_area_m2"] == pytest.approx(gross - 0.9 * 2.1)
    assert l1["doors"] == 1

# ---------------------------------------------------------------------------
# Translasi placement
# ---------------------------------------------------------------------------
def test_wall_placement_is_scaled():
    """Dinding B digeser ke (10 m, 5 m): harus menjadi (10000, 5100) mm."""
    from cengine.demo_ifc_offset import DEMO_IFC_OFFSET
    model = ifc.ifc_model_to_building(ifc.parse_ifc(DEMO_IFC_OFFSET))
    wall = model.walls["Dinding B"]
    assert wall.start[0] == pytest.approx(10000.0)
    assert wall.start[1] == pytest.approx(5100.0)
    assert wall.end[0] == pytest.approx(14000.0)
    # panjang tetap 4 m meski dipindah
    assert wall.length() == pytest.approx(4000.0)

