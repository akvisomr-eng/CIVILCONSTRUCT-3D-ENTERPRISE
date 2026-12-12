"""Verifikasi serialisasi DXF R12 (#5 celah ekspor).

Pembaca kembali memakai parser mandiri modul ini, sehingga uji bolak-balik
tidak menambah dependensi. Format juga diperiksa terhadap kaidah DXF:
pasangan kode/nilai genap, header AC1009, tabel layer, dan penutup EOF.
"""
from __future__ import annotations

import pytest

from cengine import cad2d, dxf
from cengine.cad2d import Arc, Circle, Dimension, Drawing, Layer, Line, Polyline, Text


# ---------------------------------------------------------------------------
# Kaidah format
# ---------------------------------------------------------------------------
def test_output_has_even_number_of_lines():
    """DXF adalah pasangan baris (kode grup, nilai)."""
    text = dxf.to_dxf(cad2d.demo_drawing())
    assert text.endswith("\n")
    assert len(text.splitlines()) % 2 == 0


def test_header_declares_r12_and_millimetres():
    text = dxf.to_dxf(cad2d.demo_drawing())
    assert "$ACADVER\n1\nAC1009" in text
    assert "$INSUNITS\n70\n4" in text


def test_ends_with_eof():
    text = dxf.to_dxf(cad2d.demo_drawing())
    assert text.rstrip().endswith("0\nEOF")


def test_sections_present():
    text = dxf.to_dxf(cad2d.demo_drawing())
    for section in ("HEADER", "TABLES", "ENTITIES"):
        assert f"2\n{section}" in text


def test_layer_table_lists_drawing_layers():
    d = Drawing()
    d.layers.add(Layer("DINDING", "#ff0000"))
    d.add(Line((0, 0), (1000, 0), "DINDING"))
    text = dxf.to_dxf(d)
    assert "0\nLAYER\n2\nDINDING" in text
    assert "0\nLAYER\n2\n0" in text      # layer 0 selalu ada


def test_frozen_layer_marked_in_table():
    d = Drawing()
    d.layers.add(Layer("BEKU", "#00ff00", frozen=True))
    text = dxf.to_dxf(d)
    idx = text.find("2\nBEKU")
    assert text[idx:idx + 40].find("70\n1") != -1


# ---------------------------------------------------------------------------
# Bolak-balik entitas
# ---------------------------------------------------------------------------
def test_line_roundtrip():
    d = Drawing()
    d.add(Line((0.0, 0.0), (8000.0, 3000.0), "0"))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert len(ents) == 1
    e = ents[0]
    assert e["type"] == "line"
    assert e["start"] == pytest.approx([0.0, 0.0])
    assert e["end"] == pytest.approx([8000.0, 3000.0])


def test_circle_roundtrip():
    d = Drawing()
    d.add(Circle((1000.0, 2000.0), 500.0))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert ents[0]["type"] == "circle"
    assert ents[0]["center"] == pytest.approx([1000.0, 2000.0])
    assert ents[0]["radius"] == pytest.approx(500.0)


def test_arc_roundtrip_keeps_angles():
    d = Drawing()
    d.add(Arc((0.0, 0.0), 900.0, 0.0, 90.0))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert ents[0]["type"] == "arc"
    assert ents[0]["start_deg"] == pytest.approx(0.0)
    assert ents[0]["end_deg"] == pytest.approx(90.0)
    assert ents[0]["radius"] == pytest.approx(900.0)


def test_polyline_roundtrip_keeps_closed_flag():
    d = Drawing()
    d.add(Polyline([(0, 0), (1000, 0), (1000, 500), (0, 500)], closed=True))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert ents[0]["type"] == "polyline"
    assert ents[0]["closed"] is True
    assert len(ents[0]["points"]) == 4
    assert ents[0]["points"][2] == pytest.approx([1000.0, 500.0])


def test_open_polyline_stays_open():
    d = Drawing()
    d.add(Polyline([(0, 0), (1000, 0)]))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert ents[0]["closed"] is False


def test_text_roundtrip():
    d = Drawing()
    d.add(Text((250.0, 500.0), "DENAH LANTAI 1", 250.0))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert ents[0]["type"] == "text"
    assert ents[0]["text"] == "DENAH LANTAI 1"
    assert ents[0]["height"] == pytest.approx(250.0)


def test_layer_preserved_per_entity():
    d = Drawing()
    d.layers.add(Layer("PINTU"))
    d.add(Arc((0, 0), 900, 0, 90, "PINTU"))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert ents[0]["layer"] == "PINTU"


# ---------------------------------------------------------------------------
# Dimensi
# ---------------------------------------------------------------------------
def test_dimension_explodes_to_line_and_text():
    d = Drawing()
    d.add(Dimension((0.0, 0.0), (8000.0, 0.0), offset=500.0))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    types = [e["type"] for e in ents]
    assert types.count("line") == 3       # garis ukur + 2 garis bantu
    assert types.count("text") == 1


def test_dimension_measure_text_is_correct():
    d = Drawing()
    d.add(Dimension((0.0, 0.0), (8000.0, 0.0), offset=500.0))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    texts = [e for e in ents if e["type"] == "text"]
    assert texts[0]["text"] == "8000.0"


def test_dimension_to_entities_geometry():
    dim = Dimension((0.0, 0.0), (1000.0, 0.0), offset=100.0)
    objs = dim.to_entities()
    assert len(objs) == 4
    measure_line = objs[0]
    assert isinstance(measure_line, Line)
    # normal = (-dy, dx)/L; arah ukur +x -> normal +y, jadi offset +100 ke +y
    assert measure_line.start == pytest.approx((0.0, 100.0))
    assert measure_line.end == pytest.approx((1000.0, 100.0))


def test_dimension_rejects_zero_length():
    dim = Dimension((5.0, 5.0), (5.0, 5.0))
    with pytest.raises(ValueError):
        dim.to_entities()


def test_dimension_custom_text_honoured():
    d = Drawing()
    d.add(Dimension((0.0, 0.0), (1000.0, 0.0), text="±1000"))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    assert [e["text"] for e in ents if e["type"] == "text"] == ["±1000"]


# ---------------------------------------------------------------------------
# Rekap
# ---------------------------------------------------------------------------
def test_summary_counts_demo_entities():
    text = dxf.to_dxf(cad2d.demo_drawing())
    out = dxf.dxf_summary(text)
    assert out["entity_count"] == 11
    assert out["by_type"]["polyline"] == 1
    assert out["by_type"]["arc"] == 1
    assert out["by_type"]["text"] == 2
    assert out["format"] == "DXF R12 (AC1009)"


def test_summary_lists_layers():
    out = dxf.dxf_summary(dxf.to_dxf(cad2d.demo_drawing()))
    assert set(out["by_layer"]) >= {"DINDING", "PINTU", "DIM"}


# ---------------------------------------------------------------------------
# Warna ACI
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("hexcolor,aci", [
    ("#ff0000", 1), ("#ffff00", 2), ("#00ff00", 3), ("#00ffff", 4),
    ("#0000ff", 5), ("#ff00ff", 6), ("#ffffff", 7),
])
def test_aci_mapping_exact_colors(hexcolor, aci):
    assert dxf.aci_from_hex(hexcolor) == aci


def test_aci_accepts_without_hash():
    assert dxf.aci_from_hex("ff0000") == 1


def test_aci_rejects_bad_color():
    with pytest.raises(dxf.DxfError):
        dxf.aci_from_hex("#ff00")
    with pytest.raises(dxf.DxfError):
        dxf.aci_from_hex("#zzzzzz")


# ---------------------------------------------------------------------------
# Penolakan masukan
# ---------------------------------------------------------------------------
def test_rejects_non_drawing():
    with pytest.raises(dxf.DxfError):
        dxf.to_dxf("bukan drawing")


def test_rejects_unknown_entity():
    d = Drawing()
    d.entities.append(object())
    with pytest.raises(dxf.DxfError) as exc:
        dxf.to_dxf(d)
    assert "tidak didukung" in str(exc.value)


def test_parser_rejects_odd_line_count():
    with pytest.raises(dxf.DxfError):
        dxf.parse_dxf_entities("0\nSECTION\n2")


def test_parser_rejects_non_numeric_code():
    with pytest.raises(dxf.DxfError):
        dxf.parse_dxf_entities("XX\nSECTION\n0\nEOF\n")


# ---------------------------------------------------------------------------
# Geometri tidak berubah oleh ekspor
# ---------------------------------------------------------------------------
def test_export_preserves_lengths():
    d = cad2d.demo_drawing()
    original = sum(e.length() for e in d.entities if hasattr(e, "length"))
    ents = dxf.parse_dxf_entities(dxf.to_dxf(d))
    import math
    total = 0.0
    for e in ents:
        if e["type"] == "line":
            total += math.dist(e["start"], e["end"])
        elif e["type"] == "circle":
            total += 2 * math.pi * e["radius"]
        elif e["type"] == "arc":
            sweep = (e["end_deg"] - e["start_deg"]) % 360 or 360.0
            total += math.radians(sweep) * e["radius"]
        elif e["type"] == "polyline":
            pts = e["points"] + ([e["points"][0]] if e["closed"] else [])
            total += sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    # dimensi menambah garis bantu, jadi total hanya boleh bertambah
    assert total >= original - 1e-6
