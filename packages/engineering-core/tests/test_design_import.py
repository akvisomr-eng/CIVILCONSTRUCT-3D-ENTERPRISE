"""Tes impor denah DXF → 3D → BOQ → RAB.

Semua DXF di sini ditulis tangan sebagai teks, MENIRU keluaran AutoCAD
(LWPOLYLINE, BLOCKS+INSERT, array MINSERT, MTEXT), bukan keluaran ``to_dxf``
modul ini — supaya yang diuji benar-benar kemampuan membaca berkas asing.
"""

from __future__ import annotations

import math

import pytest

from cengine import design_import as di


def _dxf(body: str, *, insunits: int | None = 4) -> str:
    head = ["0", "SECTION", "2", "HEADER"]
    if insunits is not None:
        head += ["9", "$INSUNITS", "70", str(insunits)]
    head += ["0", "ENDSEC"]
    body_lines = [ln for ln in body.split("\n")]
    # buang baris kosong di ujung: berkas DXF sah selalu berakhir pada
    # pasangan (0, EOF), dan nilai kosong akan dianggap baris hilang.
    while body_lines and body_lines[-1] == "":
        body_lines.pop()
    return "\n".join(head + ["0", "SECTION", "2", "ENTITIES"] + body_lines
                     + ["0", "ENDSEC", "0", "EOF"]) + "\n"


def _line(x1, y1, x2, y2, layer="DINDING") -> str:
    return (f"0\nLINE\n8\n{layer}\n10\n{x1}\n20\n{y1}\n11\n{x2}\n21\n{y2}")


def _room(x0, y0, w, h, layer="DINDING") -> str:
    """Ruang persegi dari 4 garis terpisah (cara gambar paling umum)."""
    return "\n".join([
        _line(x0, y0, x0 + w, y0, layer),
        _line(x0 + w, y0, x0 + w, y0 + h, layer),
        _line(x0 + w, y0 + h, x0, y0 + h, layer),
        _line(x0, y0 + h, x0, y0, layer),
    ])


def _text(x, y, value, layer="TEKS") -> str:
    return (f"0\nTEXT\n8\n{layer}\n10\n{x}\n20\n{y}\n40\n200\n1\n{value}")


# ---------------------------------------------------------------------------
# Satuan
# ---------------------------------------------------------------------------
def test_meter_dibaca_benar():
    """DXF dalam meter: 6×4 m = 24 m², bukan 24 juta mm²."""
    imp, model = di.analyse_dxf(
        _dxf(_room(0, 0, 6, 4), insunits=6),
        wall_thickness_mm=150)
    assert imp.units.name == "meter"
    assert imp.units.factor == 1000.0
    assert len(imp.spaces) == 1
    assert imp.spaces[0].area_m2 == pytest.approx(24.0, rel=1e-9)


def test_inci_dibaca_benar():
    """DXF dalam inci: 120×96 in = 10×8 ft = 7,432258 m²."""
    imp, _ = di.analyse_dxf(
        _dxf(_room(0, 0, 120, 96), insunits=1),
        wall_thickness_mm=150)
    luas = imp.spaces[0].area_m2
    assert luas == pytest.approx(3.048 * 2.4384, rel=1e-9)


def test_tanpa_satuan_ditolak_bukan_ditebak():
    """$INSUNITS kosong = luas tidak dapat dihitung. Harus ditolak."""
    with pytest.raises(di.ImportError_) as e:
        di.analyse_dxf(_dxf(_room(0, 0, 4000, 3000), insunits=0))
    pesan = str(e.value)
    assert "satuan" in pesan and "menebak" in pesan


def test_satuan_tidak_dikenal_disebut_nilainya():
    with pytest.raises(di.ImportError_) as e:
        di.read_units([(9, "$INSUNITS"), (70, "3")])   # 3 = mil (bukan panjang)
    assert "3" in str(e.value)


def test_satuan_eksplisit_menimpa_header():
    """Berkas salah simpan (header mm, gambar meter) dapat dikoreksi."""
    imp, _ = di.analyse_dxf(
        _dxf(_room(0, 0, 4000, 3000), insunits=4),
        units="m", wall_thickness_mm=150)
    assert imp.units.source == "eksplisit"
    # 4000 "m" × 3000 "m" = 12.000.000 m² — absurd, dan memang itu isi berkas.
    assert imp.spaces[0].area_m2 == pytest.approx(12_000_000.0, rel=1e-9)


# ---------------------------------------------------------------------------
# Pembacaan ruang
# ---------------------------------------------------------------------------
def test_dua_ruang_terpisah():
    body = _room(0, 0, 4000, 3000) + "\n" + _room(6000, 0, 3000, 3000)
    imp, model = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert len(imp.spaces) == 2
    luas = sorted(round(s.area_m2, 3) for s in imp.spaces)
    assert luas == [9.0, 12.0]
    assert model.counts()["slabs"] == 2


def test_ruang_diberi_nama_dari_teks_di_dalamnya():
    body = _room(0, 0, 4000, 3000) + "\n" + _text(2000, 1500, "RUANG TAMU")
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert imp.spaces[0].name == "RUANG TAMU"
    assert imp.spaces[0].named is True


def test_ruang_tanpa_teks_ditandai_bukan_dikarang():
    """Tanpa label, ruang bernama RUANG-01 dan ditandai named=False.

    Menamai "Kamar Tidur" dari luas adalah karangan; RAB di atas karangan
    lebih berbahaya daripada RAB yang mengaku tidak tahu.
    """
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 4000, 3000)), wall_thickness_mm=120)
    assert imp.spaces[0].name == "RUANG-01"
    assert imp.spaces[0].named is False
    assert imp.stats["spaces_named"] == 0


def test_ruang_di_dalam_ruang_tidak_dihitung_dua_kali():
    """Ruang dalam ruang (selasar di dalam denah) bukan ruang terpisah."""
    body = _room(0, 0, 10000, 8000) + "\n" + _room(2000, 2000, 3000, 2000)
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert len(imp.spaces) == 1
    assert imp.spaces[0].area_m2 == pytest.approx(80.0, rel=1e-9)


def test_garis_putus_dilaporkan_celahnya():
    """Tiga sisi ruang tertutup, satu sisi hilang → dilaporkan, bukan ruang palsu."""
    body = "\n".join([
        _line(0, 0, 4000, 0), _line(4000, 0, 4000, 3000),
        _line(4000, 3000, 0, 3000),
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert imp.spaces == []
    assert len(imp.open_chains) == 1
    # rantai terbuka: satu ujung di (0,0), ujung lain di (4000,3000).
    # Jarak penutupnya 5000 mm — itu celah yang harus ditutup pengguna.
    assert imp.open_chains[0]["gap"] == pytest.approx(5000.0, rel=1e-6)


def test_snap_menggabungkan_ujung_yang_hampir_sama():
    """Selisih 0,4 mm karena snap CAD tidak boleh membatalkan seluruh ruang."""
    body = "\n".join([
        _line(0, 0, 4000, 0),
        _line(4000, 0.4, 4000, 3000),      # ujung meleset 0,4 mm
        _line(4000, 3000, 0, 3000),
        _line(0, 3000, 0, 0),
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120,
                            snap_tolerance_mm=0.5)
    assert len(imp.spaces) == 1
    assert imp.spaces[0].area_m2 == pytest.approx(12.0, rel=1e-6)


def test_snap_nol_tidak_menutupi_celah_nyata():
    imp, _ = di.analyse_dxf(
        _dxf("\n".join([_line(0, 0, 4000, 0), _line(4000, 0.4, 4000, 3000),
                        _line(4000, 3000, 0, 3000), _line(0, 3000, 0, 0)])),
        wall_thickness_mm=120, snap_tolerance_mm=0)
    assert imp.spaces == []


# ---------------------------------------------------------------------------
# Blok + INSERT  (inilah yang membedakan pembaca ini dari pembaca naif)
# ---------------------------------------------------------------------------
def test_insert_blok_diperluas():
    """INSERT pintu harus menambah geometri, bukan diabaikan."""
    body = (
        "0\nBLOCK\n2\nPINTU-90\n10\n0\n20\n0\n"
        "0\nLINE\n8\nPINTU\n10\n0\n20\n0\n11\n900\n21\n0\n"
        "0\nENDBLK\n"
        "0\nINSERT\n8\nPINTU\n2\nPINTU-90\n10\n1000\n20\n500\n"
    )
    read = di.read_dxf(_dxf(body))
    lines = [e for e in read["entities"] if e.kind == "line"]
    assert len(lines) == 1
    assert lines[0].points == [(1000.0, 500.0), (1900.0, 500.0)]


def test_insert_dengan_skala_dan_rotasi():
    """INSERT berskala 2 dan diputar 90°: geometri harus mengikuti."""
    body = (
        "0\nBLOCK\n2\nB\n10\n0\n20\n0\n"
        "0\nLINE\n10\n0\n20\n0\n11\n100\n21\n0\n"
        "0\nENDBLK\n"
        "0\nINSERT\n2\nB\n10\n0\n20\n0\n41\n2\n42\n2\n50\n90\n"
    )
    read = di.read_dxf(_dxf(body))
    line = [e for e in read["entities"] if e.kind == "line"][0]
    # panjang 100 × skala 2 = 200, arah 90° → sumbu Y
    assert line.points[0] == pytest.approx((0.0, 0.0), abs=1e-9)
    assert line.points[1] == pytest.approx((0.0, 200.0), abs=1e-6)


def test_minsert_larik_menggandakan_geometri():
    """Larikan blok (MINSERT) 3 kolom harus menghasilkan 3 salinan.

    Mengabaikannya membuat denah kehilangan kolom/tiang berulang, lalu BOQ
    melaporkan beton jauh lebih sedikit dari kenyataan.
    """
    body = (
        "0\nBLOCK\n2\nKOLOM\n10\n0\n20\n0\n"
        "0\nLWPOLYLINE\n8\nKOLOM\n90\n4\n70\n1\n"
        "10\n-200\n20\n-200\n10\n200\n20\n-200\n10\n200\n20\n200\n10\n-200\n20\n200\n"
        "0\nENDBLK\n"
        "0\nMINSERT\n2\nKOLOM\n10\n0\n20\n0\n70\n3\n44\n4000\n"
    )
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert imp.stats["entities_after_insert_expansion"] >= 3


def test_insert_tanpa_blok_dilaporkan_bukan_diam():
    read = di.read_dxf(_dxf("0\nINSERT\n2\nTIDAK-ADA\n10\n5\n20\n5\n"))
    assert any("TIDAK-ADA" in s for s in read["skipped"])


def test_entitas_tak_dikenal_dilaporkan():
    """SPLINE/3DFACE tidak dibaca, tetapi harus muncul di daftar 'skipped'."""
    body = "0\nSPLINE\n8\n0\n10\n0\n20\n0\n" + _room(0, 0, 4000, 3000)
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert "SPLINE" in imp.skipped_entities
    assert len(imp.spaces) == 1


# ---------------------------------------------------------------------------
# Ketebalan dinding
# ---------------------------------------------------------------------------
def test_ketebalan_dari_teks_dinding():
    body = _room(0, 0, 4000, 3000) + "\n" + _text(2000, 1500, "DINDING 150")
    imp, model = di.analyse_dxf(_dxf(body))
    assert not imp.unresolved
    assert all(th == 150.0 for _a, _b, th in imp.wall_centrelines)
    # volume dinding = luas bersih × tebal; 4 dinding × panjang × 3000 mm × 150
    takeoff = di.quantity_to_boq(imp)
    assert takeoff["wall_volume_m3"] > 0


def test_dinding_tanpa_ketebalan_tidak_mengarang_volume():
    """Tidak ada teks ketebalan dan tidak ada parameter → tidak ada volume.

    Dinding tetap dilaporkan di 'unresolved' beserta panjangnya, karena
    pengguna perlu tahu berapa banyak yang belum dapat dihitung.
    """
    imp, model = di.analyse_dxf(_dxf(_room(0, 0, 4000, 3000)))
    assert len(imp.unresolved) == 4
    assert imp.wall_centrelines == []
    assert di.quantity_to_boq(imp)["wall_volume_m3"] == 0.0
    assert model.counts()["walls"] == 0


def test_teks_luas_tidak_disalahartikan_sebagai_ketebalan():
    assert di._thickness_from_text("RUANG TAMU") is None
    assert di._thickness_from_text("12.5") == 12.5
    assert di._thickness_from_text("TEBAL 200") == 200.0


# ---------------------------------------------------------------------------
# BOQ & RAB
# ---------------------------------------------------------------------------
def _denah_contoh() -> str:
    body = "\n".join([
        _room(0, 0, 6000, 4000),
        _room(6000, 0, 4000, 4000),
        _text(3000, 2000, "RUANG TAMU"),
        _text(8000, 2000, "KAMAR TIDUR"),
    ])
    return _dxf(body)


def test_boq_dari_geometri_nyata():
    imp, model = di.analyse_dxf(_denah_contoh(), wall_thickness_mm=150,
                                wall_height_mm=3000)
    boq = di.quantity_to_boq(imp)
    # luas lantai 6×4 + 4×4 = 40 m²
    assert boq["slab_area_m2"] == pytest.approx(40.0, rel=1e-9)
    # dinding: (6+4)+(4+4) keliling luar 2×(10+4) = 28 m + sekat 4 m
    assert boq["wall_length_m"] > 0
    assert boq["wall_volume_m3"] == pytest.approx(
        boq["wall_length_m"] * 3.0 * 0.15, rel=1e-9)
    assert len(boq["lines"]) >= 3


def test_rab_memakai_harga_master_bukan_mengarang():
    """RAB dari impor wajib memakai harga yang diberikan; tanpa harga → 400."""
    imp, _ = di.analyse_dxf(_denah_contoh(), wall_thickness_mm=150)
    from cengine import ahsp

    master = ahsp.demo_master()
    items = ahsp.demo_ahsp()
    rab = di.rab_from_import(imp, items=items, master=master, overhead_pct=10.0,
                             ppn_pct=11.0)
    assert rab["grand_total"] > 0
    assert rab["subtotal"] > 0
    # PPN dihitung di atas subtotal + overhead — membandingkannya dengan
    # subtotal saja akan meloloskan bug urutan pajak.
    assert rab["ppn"] == pytest.approx(
        (rab["subtotal"] + rab["overhead"]) * 0.11, rel=1e-9)
    # setiap baris menunjuk kode AHSP yang benar-benar dipakai
    for row in rab["rows"]:
        assert row["ahsp_code"] in {it.code for it in items}


def test_rab_tanpa_area_ruang_tidak_mengarang_baris():
    """Denah tanpa ruang tertutup → volume nol, dan itu dikatakan."""
    imp, _ = di.analyse_dxf(_dxf(_line(0, 0, 1000, 0)), wall_thickness_mm=150)
    from cengine import ahsp
    rab = di.rab_from_import(imp, items=ahsp.demo_ahsp(), master=ahsp.demo_master())
    assert rab["rows"] == []
    assert "tidak ada ruang tertutup" in " ".join(rab["warnings"]).lower()


def test_dwg_ditolak_dengan_jalan_keluar():
    """DWG biner tidak dibaca — pesannya harus menyebut solusinya."""
    binary = "\x00\x01AutoCAD Binary DXF\r\n\x1a\x00"
    with pytest.raises(di.ImportError_) as e:
        di.analyse_dxf(binary)
    pesan = str(e.value)
    assert "DXF" in pesan
    assert "simpan" in pesan.lower() or "ekspor" in pesan.lower()


def test_berkas_kosong_ditolak():
    with pytest.raises(di.ImportError_):
        di.analyse_dxf("   ")


def test_jumlah_baris_ganjil_dilaporkan():
    with pytest.raises(di.ImportError_) as e:
        di.read_dxf("0\nSECTION\n2\nENTITIES\n0\n")
    assert "ganjil" in str(e.value)


# ---------------------------------------------------------------------------
# 3D
# ---------------------------------------------------------------------------
def test_model_3d_punya_dinding_dan_lantai():
    imp, model = di.analyse_dxf(_denah_contoh(), wall_thickness_mm=150,
                                wall_height_mm=3000)
    assert list(model.levels) == ["Lantai 1"]
    assert model.counts()["walls"] > 0
    assert model.counts()["slabs"] == 2
    plan = di.model_3d(imp, model)
    assert plan["level"] == "Lantai 1"
    assert plan["walls"] and plan["slabs"]
    w = plan["walls"][0]
    assert w["height_mm"] == 3000.0
    assert set(("start", "end", "thickness_mm", "length_m")) <= set(w)


def test_luas_dan_keliling_ruang():
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 5000, 4000)), wall_thickness_mm=120)
    sp = imp.spaces[0]
    assert sp.area_m2 == pytest.approx(20.0)
    assert sp.perimeter_m == pytest.approx(18.0)


def test_polyline_tertutup_dibaca_sebagai_ruang():
    body = ("0\nLWPOLYLINE\n8\nDINDING\n90\n4\n70\n1\n"
            "10\n0\n20\n0\n10\n3000\n20\n0\n10\n3000\n20\n2000\n10\n0\n20\n2000")
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=120)
    assert len(imp.spaces) == 1
    assert imp.spaces[0].area_m2 == pytest.approx(6.0, rel=1e-9)


# ---------------------------------------------------------------------------
# Bukaan pintu/jendela — dipotong dari luas dinding
# ---------------------------------------------------------------------------
def _dxf_with_door() -> str:
    """Ruang 5×4 m dengan satu pintu 900×2100 di tengah dinding selatan.

    Blok 'PINTU-900' digambar sebagai persegi 900 × 2100, sehingga ukurannya
    dapat diverifikasi dari geometri — bukan dari nama blok.
    """
    blok = "\n".join([
        "0", "BLOCK", "2", "PINTU-900", "10", "0", "20", "0",
        "0", "LWPOLYLINE", "8", "PINTU", "90", "4", "70", "1",
        "10", "0", "20", "0", "10", "900", "20", "0",
        "10", "900", "20", "2100", "10", "0", "20", "2100",
        "0", "ENDBLK",
    ])
    body = "\n".join([
        _room(0, 0, 5000, 4000),
        blok,
        "0", "INSERT", "8", "PINTU", "2", "PINTU-900",
        "10", "2500", "20", "0",
    ])
    return _dxf(body)


def test_pintu_dipotong_dari_luas_dinding():
    """Dinding 5 m × 3 m × 0,15 m, dikurangi pintu 0,9 × 2,1 m."""
    imp, _ = di.analyse_dxf(_dxf_with_door(), wall_thickness_mm=150,
                            wall_height_mm=3000)
    assert len(imp.openings) == 1
    op = imp.openings[0]
    assert op["kind"] == "door"
    assert op["width_mm"] == pytest.approx(900.0)
    assert op["height_mm"] == pytest.approx(2100.0)

    boq = di.quantity_to_boq(imp)
    # dinding selatan: 5 m × 3 m × 0,15 = 2,25 m³ dikurangi 0,9×2,1×0,15 = 0,2835
    assert boq["opening_area_m2"] == pytest.approx(1.89)
    selisih = boq["wall_volume_gross_m3"] - boq["wall_volume_m3"]
    assert selisih == pytest.approx(1.89 * 0.15)


def test_bukaan_tanpa_ukuran_tidak_dipotong():
    """Blok pintu tanpa geometri terukur: tidak dipotong, dilaporkan."""
    body = "\n".join([
        _room(0, 0, 5000, 4000),
        "0", "BLOCK", "2", "PINTU", "10", "0", "20", "0", "0", "ENDBLK",
        "0", "INSERT", "8", "PINTU", "2", "PINTU", "10", "2500", "20", "0",
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150)
    assert imp.openings == []
    assert imp.openings_unplaced
    boq = di.quantity_to_boq(imp)
    assert boq["opening_area_m2"] == 0.0
    assert boq["wall_volume_m3"] == pytest.approx(boq["wall_volume_gross_m3"])


def test_bukaan_jauh_dari_dinding_tidak_dipaksa():
    """INSERT pintu di tengah ruang bukan bukaan dinding — jangan dipotong."""
    body = "\n".join([
        _room(0, 0, 5000, 4000),
        "0", "BLOCK", "2", "PINTU-900", "10", "0", "20", "0",
        "0", "LWPOLYLINE", "8", "PINTU", "90", "4", "70", "1",
        "10", "0", "20", "0", "10", "900", "20", "0",
        "10", "900", "20", "2100", "10", "0", "20", "2100",
        "0", "ENDBLK",
        "0", "INSERT", "2", "PINTU-900", "10", "2500", "20", "2000",
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150)
    assert imp.openings == []
    assert imp.openings_unplaced
    assert "tidak menempel" in str(imp.openings_unplaced[0]["reason"])


def test_bukaan_lebih_lebar_dari_dinding_dilaporkan():
    body = "\n".join([
        _room(0, 0, 2000, 2000),
        "0", "BLOCK", "2", "PINTU-3000", "10", "0", "20", "0",
        "0", "LWPOLYLINE", "8", "PINTU", "90", "4", "70", "1",
        "10", "0", "20", "0", "10", "3000", "20", "0",
        "10", "3000", "20", "2100", "10", "0", "20", "2100",
        "0", "ENDBLK",
        "0", "INSERT", "2", "PINTU-3000", "10", "1000", "20", "0",
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150)
    assert imp.openings == []
    assert any("melebihi panjang dinding" in str(u["reason"])
               for u in imp.openings_unplaced)


def test_ukuran_bukaan_diukur_bukan_dari_nama_blok():
    """Blok bernama PINTU-600 tetapi geometrinya 900 mm → yang dipakai 900."""
    body = "\n".join([
        _room(0, 0, 5000, 4000),
        "0", "BLOCK", "2", "PINTU-600", "10", "0", "20", "0",
        "0", "LWPOLYLINE", "8", "PINTU", "90", "4", "70", "1",
        "10", "0", "20", "0", "10", "900", "20", "0",
        "10", "900", "20", "2100", "10", "0", "20", "2100",
        "0", "ENDBLK",
        "0", "INSERT", "2", "PINTU-600", "10", "2500", "20", "0",
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150)
    assert imp.openings[0]["width_mm"] == pytest.approx(900.0)


def test_jendela_dikenali_sebagai_jendela():
    body = "\n".join([
        _room(0, 0, 5000, 4000),
        "0", "BLOCK", "2", "JENDELA-1200", "10", "0", "20", "0",
        "0", "LWPOLYLINE", "8", "JENDELA", "90", "4", "70", "1",
        "10", "0", "20", "0", "10", "1200", "20", "0",
        "10", "1200", "20", "1500", "10", "0", "20", "1500",
        "0", "ENDBLK",
        "0", "INSERT", "2", "JENDELA-1200", "10", "2500", "20", "4000",
    ])
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150)
    assert imp.openings and imp.openings[0]["kind"] == "window"


# ---------------------------------------------------------------------------
# Atap & tangga dari denah
# ---------------------------------------------------------------------------
def test_atap_dari_tapak_bangunan():
    """Ruang 10×8 m, kemiringan 30°: luas miring = tapak / cos(30°)."""
    body = _room(0, 0, 10000, 8000)
    imp, model = di.analyse_dxf(_dxf(body), wall_thickness_mm=150,
                                roof_pitch_deg=30, roof_overhang_mm=0)
    assert imp.roof is not None
    assert imp.roof["plan_area_m2"] == pytest.approx(80.0)
    assert imp.roof["slope_area_m2"] == pytest.approx(80.0 / math.cos(math.radians(30)), rel=1e-6)


def test_atap_tidak_dibuat_tanpa_ruang():
    """Denah tanpa ruang tertutup tidak boleh menghasilkan atap karangan."""
    imp, _ = di.analyse_dxf(_dxf(_line(0, 0, 1000, 0)), wall_thickness_mm=150,
                            roof_pitch_deg=30)
    assert imp.roof is None
    # dinding tetap terhitung (satu garis = satu dinding); yang harus TIDAK ada
    # hanyalah baris atap — mengarang atap di denah tanpa ruang berarti
    # menambah luas genteng yang tidak pernah diminta.
    codes = {l["code"] for l in di.quantity_to_boq(imp)["lines"]}
    assert "BOQ-ATAP" not in codes and "BOQ-RANGKA-ATAP" not in codes


def test_atap_tidak_dihitung_bila_tidak_diminta():
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 5000, 4000)), wall_thickness_mm=150)
    assert imp.roof is None


def test_kemiringan_atap_tidak_masuk_akal_ditolak():
    with pytest.raises(di.DesignError):
        di.roof_from_footprint(
            [di.Space("A", [(0, 0), (1000, 0), (1000, 1000)], True, 1.0, 4.0, (0.5, 0.5))],
            pitch_deg=95)


def test_atap_masuk_boq():
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 10000, 8000)), wall_thickness_mm=150,
                            roof_pitch_deg=30, roof_overhang_mm=0)
    boq = di.quantity_to_boq(imp)
    codes = {l["code"] for l in boq["lines"]}
    assert "BOQ-ATAP" in codes and "BOQ-RANGKA-ATAP" in codes
    atap = next(l for l in boq["lines"] if l["code"] == "BOQ-ATAP")
    assert atap["quantity"] == pytest.approx(80.0 / math.cos(math.radians(30)), rel=1e-6)


def test_tangga_dari_teks_riser():
    """Teks 'TANGGA 18R' + tinggi lantai 3000 → riser 166,67 mm."""
    body = _room(0, 0, 5000, 4000) + "\n" + _text(2500, 2000, "TANGGA 18R")
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150,
                            wall_height_mm=3000)
    assert imp.stair is not None
    assert imp.stair["risers"] == 18
    assert imp.stair["riser_height_mm"] == pytest.approx(166.67, abs=0.01)
    assert imp.stair["comfortable"] is True


def test_tangga_tanpa_teks_tidak_dikarang():
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 5000, 4000)), wall_thickness_mm=150)
    assert imp.stair is None


def test_tangga_riser_tidak_nyaman_dilaporkan():
    """20 riser untuk 3000 mm = 150 mm (masih nyaman); 40 riser = 75 mm (tidak)."""
    body = _room(0, 0, 5000, 4000) + "\n" + _text(2500, 2000, "TANGGA 40R")
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150, wall_height_mm=3000)
    assert imp.stair is not None
    assert imp.stair["risers"] == 40
    assert imp.stair["comfortable"] is False


def test_tangga_masuk_boq():
    body = _room(0, 0, 5000, 4000) + "\n" + _text(2500, 2000, "TANGGA 18R")
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150, wall_height_mm=3000)
    boq = di.quantity_to_boq(imp)
    tangga = next(l for l in boq["lines"] if l["code"] == "BOQ-TANGGA")
    # run = 17 × 300 = 5100 mm; 5,1 × 1,2 × 3,0 / 2 = 9,18 m³
    assert tangga["quantity"] == pytest.approx(9.18, rel=1e-6)


def test_rab_memakai_atap_dan_tangga_bila_ahsp_tersedia():
    """BOQ atap/tangga dipetakan bila AHSP-nya ada; tanpa AHSP → dilaporkan."""
    from cengine import ahsp

    body = (_room(0, 0, 10000, 8000) + "\n"
            + _text(5000, 4000, "TANGGA 18R"))
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150,
                            wall_height_mm=3000, roof_pitch_deg=30)
    rab = di.rab_from_import(
        imp, items=ahsp.demo_ahsp(), master=ahsp.demo_master(),
        mapping={"BOQ-LANTAI": "AHSP-BETON-K250"})
    unmapped_codes = {u["boq_code"] for u in rab["unmapped"]}
    # demo AHSP tidak punya ATAP/TANGGA → harus DILAPORKAN, bukan dibuang
    assert "BOQ-ATAP" in unmapped_codes
    assert "BOQ-TANGGA" in unmapped_codes
    assert all(u["reason"] for u in rab["unmapped"])


# ---------------------------------------------------------------------------
# Satuan tidak dinyatakan: ditolak, TETAPI dengan usulan yang dapat dipilih
# ---------------------------------------------------------------------------
def test_satuan_hilang_menolak_dengan_usulan():
    """$INSUNITS = 0 → tetap 400, tetapi kini membawa usulan yang beralasan."""
    body = _room(0, 0, 8000, 6000)          # 8 × 6 m bila satuan mm
    raw = _dxf(body, insunits=0)            # tanpa satuan, seperti DWG INSUNITS 0
    with pytest.raises(di.UnitsMissing) as err:
        di.read_dxf(raw)
    hint = err.value.hint
    assert hint["usulan"] == "mm"
    assert hint["yakin"] is False            # 8 m juga wajar dalam satuan lain
    assert any(k["satuan"] == "mm" for k in hint["kandidat"])
    # usulan TIDAK diterapkan: tanpa units eksplisit, tetap gagal
    with pytest.raises(di.UnitsMissing):
        di.analyse_dxf(raw, wall_thickness_mm=150)


def test_satuan_hilang_dapat_dilanjutkan_dengan_pilihan_pengguna():
    body = _room(0, 0, 8000, 6000)
    raw = _dxf(body, insunits=0)
    imp, _ = di.analyse_dxf(raw, wall_thickness_mm=150, units="mm")
    assert imp.units.name == "milimeter"
    assert di.quantity_to_boq(imp)["slab_area_m2"] == pytest.approx(48.0)


def test_usulan_satuan_hanya_satu_kandidat_dinyatakan_yakin():
    """Bentang 2 m tidak mungkin dalam mm (2 mm); hanya 'm' yang wajar... """
    g = di.guess_units(2)     # 2 mm / 2 m / 0,6 ft
    # 2 unit: m → 2 m (wajar), ft → 0,61 m (di bawah 1 m), mm → 0,002 m
    assert g["usulan"] == "m"
    assert g["yakin"] is True


def test_usulan_satuan_tanpa_geometri_tidak_mengarang():
    g = di.guess_units(0)
    assert g["usulan"] is None


# ---------------------------------------------------------------------------
# Ruang tanpa teks: dilaporkan, dan boleh dinamai pengguna
# ---------------------------------------------------------------------------
def test_ruang_tanpa_teks_dilaporkan_lengkap():
    """Ruang tanpa teks tetap RUANG-01, tetapi kini dengan posisi yang jelas."""
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 5000, 4000)), wall_thickness_mm=150)
    assert imp.spaces[0].named is False
    assert imp.spaces[0].name == "RUANG-01"
    rep = imp.stats["unnamed_spaces"]
    assert len(rep) == 1
    assert rep[0]["area_m2"] == pytest.approx(20.0)
    assert rep[0]["centroid_m"] == pytest.approx([2.5, 2.0], abs=0.01)


def test_ruang_tanpa_teks_dapat_dinamai_pengguna():
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 5000, 4000)),
                            wall_thickness_mm=150, space_names=["Gudang"])
    assert imp.spaces[0].name == "Gudang"
    assert imp.spaces[0].named is True
    assert imp.stats["unnamed_spaces"] == []


def test_nama_pengguna_tidak_menimpa_nama_dari_gambar():
    """Ruang yang sudah berteks mempertahankan namanya."""
    body = _room(0, 0, 5000, 4000) + "\n" + _text(2500, 2000, "KAMAR TIDUR")
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150,
                            space_names=["Gudang"])
    assert imp.spaces[0].name == "KAMAR TIDUR"
    assert imp.spaces[0].named is True


# ---------------------------------------------------------------------------
# Pembesian
# ---------------------------------------------------------------------------
def test_massa_besi_dari_rumus_bukan_hafalan():
    """D10 = 0,617 kg/m dan D13 = 1,042 kg/m (rumus baja 7850 kg/m³)."""
    assert di.rebar_unit_mass(10) == pytest.approx(0.6165, abs=1e-3)
    assert di.rebar_unit_mass(13) == pytest.approx(1.0419, abs=1e-3)


def test_notasi_tulangan_dibaca():
    assert di.parse_rebar("BESI D13-150")["diameter_mm"] == 13
    assert di.parse_rebar("TULANGAN Ø10 @200")["spacing_mm"] == 200
    assert di.parse_rebar("D10-150") == di.parse_rebar("D10-150")


def test_notasi_tak_jelas_tidak_dikarang():
    assert di.parse_rebar("BESI") is None
    assert di.parse_rebar("D13") is None          # tanpa jarak
    assert di.parse_rebar("D99-150") is None      # diameter mustahil
    assert di.parse_rebar("D13-5") is None        # jarak mustahil


def test_berat_besi_pelat_dapat_dihitung_ulang():
    spec = di.parse_rebar("D13-150")
    r = di.rebar_from_area(36.0, spec)
    # 36 m² × (1,0419/0,15) × 2 arah = 500,1 kg
    assert r["total_kg"] == pytest.approx(500.1, abs=0.5)
    assert r["kg_per_m2"] == pytest.approx(13.89, abs=0.01)


def test_pembesian_masuk_boq_dan_rab():
    body = (_room(0, 0, 6000, 6000) + "\n" + _text(3000, 3000, "BESI D13-150"))
    imp, _ = di.analyse_dxf(_dxf(body), wall_thickness_mm=150)
    assert imp.rebar is not None
    boq = di.quantity_to_boq(imp)
    besi = next(l for l in boq["lines"] if l["code"] == "BOQ-BESI")
    assert besi["quantity"] == pytest.approx(36 * 2 * (1.0419 / 0.15), abs=0.5)

    from cengine import ahsp

    rab = di.rab_from_import(imp, items=ahsp.demo_ahsp(),
                             master=ahsp.demo_master(),
                             mapping={"BOQ-BESI": "AHSP-BESI"})
    assert rab["grand_total"] > 0
    assert any(m["boq_code"] == "BOQ-BESI" for m in rab["matched"])


def test_tanpa_notasi_besi_tidak_ada_baris_pembesian():
    imp, _ = di.analyse_dxf(_dxf(_room(0, 0, 5000, 4000)), wall_thickness_mm=150)
    assert imp.rebar is None
    assert not any(l["code"] == "BOQ-BESI"
                   for l in di.quantity_to_boq(imp)["lines"])
