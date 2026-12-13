"""Tes rute impor desain DXF → 3D → BOQ → RAB."""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api
from cengine import ahsp


@pytest.fixture()
def port():
    with running_api() as p:
        yield p


def _post(p: int, path: str, payload: dict):
    conn = HTTPConnection("127.0.0.1", p, timeout=120)
    try:
        conn.request("POST", path, body=json.dumps(payload),
                     headers={"Content-Type": "application/json"})
        r = conn.getresponse()
        return r.status, json.loads(r.read())
    finally:
        conn.close()


def _dxf(body: str, insunits: int = 4) -> str:
    lines = ["0", "SECTION", "2", "HEADER",
             "9", "$INSUNITS", "70", str(insunits), "0", "ENDSEC",
             "0", "SECTION", "2", "ENTITIES", *body.split("\n"),
             "0", "ENDSEC", "0", "EOF"]
    return "\n".join(lines) + "\n"


def _rect(x, y, w, h) -> str:
    return "\n".join([
        f"0\nLWPOLYLINE\n8\nDINDING\n90\n4\n70\n1\n"
        f"10\n{x}\n20\n{y}\n10\n{x + w}\n20\n{y}\n"
        f"10\n{x + w}\n20\n{y + h}\n10\n{x}\n20\n{y + h}",
    ])


DENAH = _dxf(_rect(0, 0, 5000, 4000) + "\n0\nTEXT\n8\nT\n10\n2000\n20\n2000\n40\n150\n1\nRUANG TAMU")


def test_analyse_membaca_ruang_dan_satuan(port):
    status, d = _post(port, "/api/design/dxf/analyse", {"dxf": DENAH})
    assert status == 200
    assert d["units"]["name"] == "milimeter"
    assert d["spaces"][0]["name"] == "RUANG TAMU"
    assert d["spaces"][0]["area_m2"] == pytest.approx(20.0)
    assert d["boq"]["slab_area_m2"] == pytest.approx(20.0)


def test_analyse_menolak_dwg_dengan_jalan_keluar(port):
    status, d = _post(port, "/api/design/dxf/analyse",
                      {"dxf": "\x00\x01AutoCAD Binary DXF\x1a"})
    assert status == 400
    assert "dwg" in d["detail"].lower()


def test_analyse_menolak_tanpa_satuan(port):
    """Tanpa $INSUNITS, luas tidak dapat dihitung. 400, bukan angka karangan."""
    status, d = _post(port, "/api/design/dxf/analyse",
                      {"dxf": _dxf(_rect(0, 0, 5000, 4000), insunits=0)})
    assert status == 400
    assert "satuan" in d["detail"]


def test_analyse_melaporkan_dinding_tanpa_ketebalan(port):
    status, d = _post(port, "/api/design/dxf/analyse", {"dxf": DENAH})
    assert status == 200
    assert d["walls"] == 0
    assert len(d["walls_without_thickness"]) == 4
    assert d["boq"]["wall_volume_m3"] == 0.0


def test_model3d_mengembalikan_geometri(port):
    status, d = _post(port, "/api/design/dxf/model3d",
                      {"dxf": DENAH, "wall_thickness_mm": 150})
    assert status == 200
    assert len(d["walls"]) == 4
    assert d["bounds_mm"]["max_x"] == 5000.0
    assert d["slabs"][0]["area_m2"] == pytest.approx(20.0)


def test_model3d_menolak_ketebalan_negatif(port):
    status, d = _post(port, "/api/design/dxf/model3d",
                      {"dxf": DENAH, "wall_thickness_mm": -50})
    assert status == 400
    assert "wall_thickness_mm" in d["detail"]


def test_rab_menolak_tanpa_master_harga(port):
    """Server tidak pernah mengarang harga: tanpa master → 400."""
    status, d = _post(port, "/api/design/dxf/rab", {"dxf": DENAH})
    assert status == 400
    assert "master" in d["detail"]
    assert "tidak mengarang" in d["detail"]


def test_rab_menolak_tanpa_ahsp(port):
    status, d = _post(port, "/api/design/dxf/rab",
                      {"dxf": DENAH, "master": ahsp.demo_master().as_dict()})
    assert status == 400
    assert "items" in d["detail"]


def test_rab_menghitung_dengan_harga_pengguna(port):
    status, d = _post(port, "/api/design/dxf/rab", {
        "dxf": DENAH, "wall_thickness_mm": 150,
        "master": ahsp.demo_master().as_dict(),
        "items": [it.as_dict() for it in ahsp.demo_ahsp()],
        "overhead_pct": 10, "ppn_pct": 11,
        "mapping": {"BOQ-LANTAI": "AHSP-BETON-K250"},
    })
    assert status == 200
    assert d["grand_total"] > 0
    # luas 20 m² × 0,12 m = 2,4 m³ beton; HSP dari master, bukan angka baru
    assert d["matched"][0]["quantity"] == pytest.approx(2.4)
    assert d["ppn"] == pytest.approx((d["subtotal"] + d["overhead"]) * 0.11)


def test_rab_melaporkan_pekerjaan_tanpa_padanan(port):
    """BOQ yang tidak punya AHSP padanan harus DILAPORKAN, bukan dibuang."""
    status, d = _post(port, "/api/design/dxf/rab", {
        "dxf": DENAH, "wall_thickness_mm": 150,
        "master": ahsp.demo_master().as_dict(),
        "items": [it.as_dict() for it in ahsp.demo_ahsp()],
    })
    assert status == 200
    codes = {u["boq_code"] for u in d["unmapped"]}
    assert "BOQ-DINDING" in codes


def test_rab_memakai_pemetaan_eksplisit(port):
    status, d = _post(port, "/api/design/dxf/rab", {
        "dxf": DENAH, "wall_thickness_mm": 150,
        "master": ahsp.demo_master().as_dict(),
        "items": [it.as_dict() for it in ahsp.demo_ahsp()],
        "mapping": {"BOQ-LANTAI": "AHSP-BESI", "BOQ-DINDING": "AHSP-BETON-K250"},
    })
    assert status == 200
    ahsp_codes = {m["ahsp_code"] for m in d["matched"]}
    assert "AHSP-BESI" in ahsp_codes


def test_rab_master_tidak_sah_dilaporkan_400(port):
    status, d = _post(port, "/api/design/dxf/rab", {
        "dxf": DENAH,
        "master": {"materials": [{"code": "X"}]},   # tanpa harga/sumber
        "items": [it.as_dict() for it in ahsp.demo_ahsp()],
    })
    assert status == 400
    assert "wajib" in d["detail"]


def test_rab_tebal_pelat_dapat_diubah(port):
    base = {"dxf": DENAH, "master": ahsp.demo_master().as_dict(),
            "items": [it.as_dict() for it in ahsp.demo_ahsp()],
            "mapping": {"BOQ-LANTAI": "AHSP-BETON-K250"}}
    _s, a = _post(port, "/api/design/dxf/rab", {**base, "slab_thickness_m": 0.10})
    _s, b = _post(port, "/api/design/dxf/rab", {**base, "slab_thickness_m": 0.12})
    assert b["grand_total"] > a["grand_total"]


def test_galat_server_tidak_membocorkan_traceback(port):
    """500 tidak boleh mengirim traceback: ia membocorkan struktur internal."""
    status, d = _post(port, "/api/design/dxf/rab", {
        "dxf": DENAH, "master": "bukan objek", "items": "bukan daftar"})
    assert status == 400
    assert "trace" not in d


def test_tidak_ada_nama_fungsi_ganda_di_index():
    """Penjaga tabrakan nama: dua ``def`` bernama sama saling menimpa diam-diam.

    Insiden nyata: helper impor DXF bernama ``_design_body`` menimpa helper
    validasi rute jalan/hidraulika, membuat 15 rute gagal dengan TypeError.
    Python tidak mengeluh; hanya tes yang menangkapnya.
    """
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parents[3] / "api" / "index.py"
    nama = re.findall(r"^def (\w+)\(", src.read_text(), re.M)
    ganda = {n for n in nama if nama.count(n) > 1}
    assert not ganda, f"fungsi bernama ganda di api/index.py: {sorted(ganda)}"


def test_contoh_dxf_dapat_diunduh_dan_terbaca(port):
    """Contoh harus benar-benar terbaca — contoh yang rusak lebih buruk daripada tidak ada."""
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", "/api/design/dxf/sample")
        r = conn.getresponse()
        assert r.status == 200
        text = r.read().decode()
    finally:
        conn.close()

    status, d = _post(port, "/api/design/dxf/analyse", {"dxf": text})
    assert status == 200
    assert len(d["spaces"]) == 3
    assert d["boq"]["slab_area_m2"] == pytest.approx(46.0)
    assert d["thickness_hint_mm"] == 150.0
