"""Tes impor DWG: pembaca (cengine.dwg_import) dan fungsi serverless (api/dwg.py).

Berkas DWG dibuat oleh ``ezdwg`` di dalam tes, sehingga isinya diketahui
persis — ini menguji pembaca terhadap bitstream DWG sungguhan, bukan terhadap
struktur karangan. Bila ``ezdwg`` tidak terpasang, tes yang membutuhkannya
di-skip (bukan gagal diam-diam), sedangkan tes perilaku "tidak tersedia"
tetap dijalankan.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import math
import socket
import threading
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path

import pytest

from cengine import design_import as di
from cengine import dwg_import

ezdwg = pytest.importorskip("ezdwg", reason="pembaca DWG (ezdwg) tidak terpasang")


# ---------------------------------------------------------------------------
# DWG contoh yang diketahui isinya
# ---------------------------------------------------------------------------
def _write_denah(path: Path, *, insunits: int = 4) -> Path:
    d = ezdwg.new("AC1015")
    d.header["insunits"] = insunits
    d.layers["DINDING"] = {"color_index": 7}
    d.layers["TEKS"] = {"color_index": 3}
    ms = d.modelspace()
    for (x, y, w, h) in [(0, 0, 5000, 4000), (5000, 0, 4000, 4000)]:
        ms.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
                          layer="DINDING", closed=True)
    ms.add_text("RUANG TAMU", (1500, 1800, 0), height=150, layer="TEKS")
    ms.add_text("KAMAR 1", (6200, 1800, 0), height=150, layer="TEKS")
    ms.add_text("DINDING 150", (1500, 600, 0), height=100, layer="TEKS")
    d.export_dwg(str(path))
    return path


@pytest.fixture(scope="module")
def denah(tmp_path_factory) -> Path:
    return _write_denah(tmp_path_factory.mktemp("dwg") / "denah.dwg")


# ---------------------------------------------------------------------------
# Pembaca
# ---------------------------------------------------------------------------
def test_dwg_terbaca_dengan_geometri_benar(denah):
    read = dwg_import.read_dwg(str(denah))
    assert read["units"].name == "milimeter"
    assert read["skipped"] == []
    polys = [e for e in read["entities"] if e.kind == "polyline"]
    assert len(polys) == 2
    xs = [p[0] for p in polys[0].points]
    assert max(xs) - min(xs) == pytest.approx(5000.0)
    assert all(e.closed for e in polys)


def test_nama_lapisan_diresolusi_dari_handle(denah):
    """DWG menyimpan handle lapisan, bukan nama; nama harus diresolusi."""
    read = dwg_import.read_dwg(str(denah))
    layers = {e.layer for e in read["entities"]}
    assert "DINDING" in layers and "TEKS" in layers


def test_analisa_dwg_sampai_boq(denah):
    imp, model = dwg_import.analyse_dwg(str(denah), wall_thickness_mm=150)
    assert [(s.name, s.area_m2) for s in imp.spaces] == [
        ("RUANG TAMU", 20.0), ("KAMAR 1", 16.0)]
    boq = di.quantity_to_boq(imp)
    assert boq["slab_area_m2"] == pytest.approx(36.0)
    # keliling: 2×(5+4) + 2×(4+4) = 34 m; 34 × 3,0 × 0,15 = 15,3 m³
    assert boq["wall_length_m"] == pytest.approx(34.0)
    assert boq["wall_volume_m3"] == pytest.approx(15.3)
    assert model.counts()["walls"] == 8


def test_tanpa_insunits_ditolak_bukan_ditebak(tmp_path):
    """INSUNITS 0 = luas tidak dapat dihitung. Harus 400, bukan angka karangan."""
    p = _write_denah(tmp_path / "tanpa-satuan.dwg", insunits=0)
    with pytest.raises(di.ImportError_) as e:
        dwg_import.read_dwg(str(p))
    assert "INSUNITS" in str(e.value)
    assert "menebak" in str(e.value)


def test_satuan_eksplisit_menimpa_insunits(tmp_path):
    p = _write_denah(tmp_path / "satuan0.dwg", insunits=0)
    read = dwg_import.read_dwg(str(p), units="mm")
    assert read["units"].name == "milimeter"
    assert read["units"].source == "eksplisit"


def test_berkas_bukan_dwg_ditolak(tmp_path):
    p = tmp_path / "rusak.dwg"
    p.write_bytes(b"\x00\x01bukan dwg sama sekali" * 10)
    with pytest.raises(di.ImportError_) as e:
        dwg_import.read_dwg(str(p))
    assert "DWG tidak dapat dibaca" in str(e.value) or "tidak dapat dibaca" in str(e.value)


def test_ketebalan_tidak_diketahui_dilaporkan(tmp_path):
    """Tanpa teks/parameter ketebalan, dinding TIDAK menghasilkan volume.

    DWG ini sengaja TIDAK memuat teks "DINDING 150": pada contoh sebelumnya
    teks itu menebal satu dinding terdekat, sehingga tes akan mengukur
    perilaku yang berbeda dari yang dimaksud.
    """
    src = ezdwg.new("AC1015")
    src.header["insunits"] = 4
    src.layers["DINDING"] = {"color_index": 7}
    ms = src.modelspace()
    ms.add_lwpolyline([(0, 0), (5000, 0), (5000, 4000), (0, 4000)],
                      layer="DINDING", closed=True)
    p = tmp_path / "tanpa-tebal.dwg"
    src.export_dwg(str(p))

    imp, _ = dwg_import.analyse_dwg(str(p))
    assert imp.wall_centrelines == []
    assert imp.unresolved
    assert di.quantity_to_boq(imp)["wall_volume_m3"] == 0.0


def test_insert_blok_diperluas_di_dwg(tmp_path):
    """INSERT di DWG harus diperluas seperti di DXF — satu perilaku, dua format."""
    src = ezdwg.new("AC1015")
    src.header["insunits"] = 4
    src.layers["PINTU"] = {"color_index": 5}
    ms = src.modelspace()
    ms.add_line((0, 0, 0), (900, 0, 0), layer="PINTU")
    p = tmp_path / "blok.dwg"
    src.export_dwg(str(p))
    read = dwg_import.read_dwg(str(p))
    lines = [e for e in read["entities"] if e.kind == "line"]
    assert lines and lines[0].points[1][0] == pytest.approx(900.0)


# ---------------------------------------------------------------------------
# Fungsi serverless api/dwg.py
# ---------------------------------------------------------------------------
def _load_module():
    root = Path(__file__).resolve().parents[3]
    sys_path = [str(root / "api"), str(root / "api" / "_lib" / "engine")]
    import sys
    for p in sys_path:
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location("api_dwg_fn", root / "api" / "dwg.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


mod = _load_module()


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def dwg_port():
    port = _free_port()
    srv = HTTPServer(("127.0.0.1", port), mod.handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()


def _call(port: int, method: str, path: str, payload=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if body else {}
        conn.request(method, path, body=body, headers=headers)
        r = conn.getresponse()
        raw = r.read()
        return r.status, (json.loads(raw) if raw.strip() else {})
    finally:
        conn.close()


def test_status_melaporkan_pembaca_tersedia(dwg_port):
    status, d = _call(dwg_port, "GET", "/api/design/dwg/status")
    assert status == 200
    assert d["available"] is True and d["reader"] == "ezdwg"


def test_rute_analyse_mengembalikan_bentuk_sama_dengan_dxf(dwg_port, denah):
    b64 = base64.b64encode(denah.read_bytes()).decode()
    status, d = _call(dwg_port, "POST", "/api/design/dwg/analyse",
                      {"content_base64": b64, "wall_thickness_mm": 150})
    assert status == 200
    assert d["format"] == "dwg"
    # kunci yang dipakai layar harus sama dengan respons DXF
    for key in ("units", "spaces", "walls", "boq", "open_chains",
                "walls_without_thickness", "thickness_hint_mm"):
        assert key in d, key
    assert d["boq"]["slab_area_m2"] == pytest.approx(36.0)


def test_rute_rab_menolak_tanpa_master(dwg_port, denah):
    b64 = base64.b64encode(denah.read_bytes()).decode()
    status, d = _call(dwg_port, "POST", "/api/design/dwg/rab", {"content_base64": b64})
    assert status == 400
    assert "master" in d["detail"]


def test_rute_rab_menghitung_dengan_harga_pengguna(dwg_port, denah):
    from cengine import ahsp

    b64 = base64.b64encode(denah.read_bytes()).decode()
    status, d = _call(dwg_port, "POST", "/api/design/dwg/rab", {
        "content_base64": b64, "wall_thickness_mm": 150,
        "master": ahsp.demo_master().as_dict(),
        "items": [it.as_dict() for it in ahsp.demo_ahsp()],
        "mapping": {"BOQ-LANTAI": "AHSP-BETON-K250"},
        "ppn_pct": 11,
    })
    assert status == 200
    # 36 m² × 0,12 = 4,32 m³ × HSP
    assert d["matched"][0]["quantity"] == pytest.approx(4.32)
    assert d["grand_total"] > 0


def test_rute_menolak_berkas_bukan_dwg(dwg_port):
    status, d = _call(dwg_port, "POST", "/api/design/dwg/analyse",
                      {"content_base64": base64.b64encode(b"bukan dwg").decode()})
    assert status == 400
    assert "AC10" in d["detail"]


def test_rute_menolak_base64_rusak(dwg_port):
    status, d = _call(dwg_port, "POST", "/api/design/dwg/analyse",
                      {"content_base64": "@@@bukan"})
    assert status == 400
    assert "base64" in d["detail"]


def test_rute_tanpa_berkas_menyebut_pilihannya(dwg_port):
    status, d = _call(dwg_port, "POST", "/api/design/dwg/analyse", {})
    assert status == 400
    assert "content_base64" in d["detail"] and "path" in d["detail"]


def test_rute_tidak_dikenal_menyebut_path_lengkap(dwg_port):
    status, d = _call(dwg_port, "GET", "/api/design/dwg/tidakada")
    assert status == 404
    assert d["detail"].endswith("/api/design/dwg/tidakada")


def test_parameter_tidak_sah_dilaporkan_400(dwg_port, denah):
    b64 = base64.b64encode(denah.read_bytes()).decode()
    status, d = _call(dwg_port, "POST", "/api/design/dwg/analyse",
                      {"content_base64": b64, "wall_thickness_mm": -5})
    assert status == 400
    assert "wall_thickness_mm" in d["detail"]


# ---------------------------------------------------------------------------
# Bukaan, atap, pembesian — dari DWG, bukan hanya DXF
# ---------------------------------------------------------------------------
def _write_lengkap(path: Path) -> Path:
    """DWG 6×5 m: satu ruang berteks, satu pintu 900×2100, notasi besi."""
    d = ezdwg.new("AC1015")
    d.header["insunits"] = 4
    for name in ("DINDING", "TEKS", "PINTU"):
        d.layers[name] = {"color_index": 7}
    ms = d.modelspace()
    ms.add_lwpolyline([(0, 0), (6000, 0), (6000, 5000), (0, 5000)],
                      layer="DINDING", closed=True)
    ms.add_text("RUANG TAMU", insert=(3000, 2500), height=250, layer="TEKS")
    ms.add_text("BESI D13-150", insert=(3000, 2000), height=200, layer="TEKS")
    blk = d.blocks.new("PINTU-900")
    blk.add_lwpolyline([(0, 0), (900, 0), (900, 2100), (0, 2100)],
                       layer="PINTU", closed=True)
    ms.add_blockref("PINTU-900", (3000, 0), layer="PINTU")
    d.export_dwg(str(path))
    return path


def test_definisi_blok_terbaca_dari_dwg(tmp_path):
    """`ezdwg.read()` tidak punya .blocks; geometri blok harus tetap terbaca."""
    read = dwg_import.read_dwg(str(_write_lengkap(tmp_path / "blok.dwg")))
    assert "PINTU-900" in read["blocks"]
    assert len(read["blocks"]["PINTU-900"]) == 1


def test_pintu_dwg_memotong_volume_dinding(tmp_path):
    p = _write_lengkap(tmp_path / "pintu.dwg")
    imp, _ = dwg_import.analyse_dwg(str(p), wall_thickness_mm=150,
                                    wall_height_mm=3000)
    assert len(imp.openings) == 1
    op = imp.openings[0]
    assert op["kind"] == "door"
    assert op["width_mm"] == 900.0 and op["height_mm"] == 2100.0

    boq = di.quantity_to_boq(imp)
    # keliling 22 m × 3 m × 0,15 = 9,9 m³ dikurangi 0,9 × 2,1 × 0,15 = 0,2835
    assert boq["wall_volume_gross_m3"] == pytest.approx(9.9, rel=1e-6)
    assert boq["wall_volume_m3"] == pytest.approx(9.6165, rel=1e-6)


def test_atap_dan_besi_dari_dwg(tmp_path):
    p = _write_lengkap(tmp_path / "atap.dwg")
    imp, _ = dwg_import.analyse_dwg(str(p), wall_thickness_mm=150,
                                    roof_pitch_deg=30, roof_overhang_mm=0)
    assert imp.spaces[0].name == "RUANG TAMU"
    assert imp.roof["plan_area_m2"] == pytest.approx(30.0)
    assert imp.rebar["total_kg"] == pytest.approx(30 * 2 * (1.0419 / 0.15), abs=0.5)


def test_dwg_tanpa_blok_tidak_melaporkan_galat(tmp_path):
    """Denah tanpa blok itu normal — jangan buat pengguna mencari masalah."""
    read = dwg_import.read_dwg(str(_write_denah(tmp_path / "polos.dwg")))
    assert read["blocks"] == {}
    assert read["skipped"] == []


def _post_dwg(port: int, path: Path, extra: dict):
    """Kirim DWG sebagai base64 + parameter tambahan ke rute analyse."""
    b64 = base64.b64encode(path.read_bytes()).decode()
    return _call(port, "POST", "/api/design/dwg/analyse",
                 {"content_base64": b64, **extra})


def test_rute_menolak_kemiringan_atap_tidak_masuk_akal(dwg_port, tmp_path):
    p = _write_lengkap(tmp_path / "pitch.dwg")
    status, body = _post_dwg(dwg_port, p, {"roof_pitch_deg": 95})
    assert status == 400
    assert "roof_pitch_deg" in body["detail"]


def test_rute_menolak_space_names_bukan_daftar(dwg_port, tmp_path):
    p = _write_lengkap(tmp_path / "names.dwg")
    status, body = _post_dwg(dwg_port, p, {"space_names": "Gudang"})
    assert status == 400
    assert "space_names" in body["detail"]


def test_rute_menerima_space_names(dwg_port, tmp_path):
    """Denah tanpa teks ruang dapat dinamai lewat API."""
    d = ezdwg.new("AC1015")
    d.header["insunits"] = 4
    d.layers["DINDING"] = {"color_index": 7}
    d.modelspace().add_lwpolyline(
        [(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
        layer="DINDING", closed=True)
    p = tmp_path / "tanpa-nama.dwg"
    d.export_dwg(str(p))

    status, body = _post_dwg(dwg_port, p, {"wall_thickness_mm": 150})
    assert status == 200
    assert body["spaces"][0]["named"] is False
    assert body["spaces"][0]["name"] == "RUANG-01"

    status, body = _post_dwg(dwg_port, p,
                             {"wall_thickness_mm": 150,
                              "space_names": ["Gudang"]})
    assert status == 200
    assert body["spaces"][0]["name"] == "Gudang"
    assert body["spaces"][0]["named"] is True


def test_rute_menolak_satuan_hilang_dengan_usulan(dwg_port, tmp_path):
    """INSUNITS 0 → 400 + hint satuan, bukan buntu tanpa jalan keluar."""
    d = ezdwg.new("AC1015")          # sengaja tanpa insunits
    d.layers["DINDING"] = {"color_index": 7}
    d.modelspace().add_lwpolyline(
        [(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        layer="DINDING", closed=True)
    p = tmp_path / "tanpa-satuan.dwg"
    d.export_dwg(str(p))

    status, body = _post_dwg(dwg_port, p, {"wall_thickness_mm": 150})
    assert status == 400
    assert "satuan" in body["detail"].lower()
    assert body["hint"]["usulan"] == "mm"
    assert body["hint"]["kandidat"]

    status, body = _post_dwg(dwg_port, p,
                             {"wall_thickness_mm": 150, "units": "mm"})
    assert status == 200
    assert body["boq"]["slab_area_m2"] == 48.0
