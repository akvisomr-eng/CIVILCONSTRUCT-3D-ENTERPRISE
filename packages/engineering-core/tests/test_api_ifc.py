"""Uji HTTP impor IFC (#7 celah impor BIM).

Rute diuji lewat server HTTP sungguhan (harness yang sama dengan tes API lain),
bukan dengan memanggil fungsi secara langsung — kesalahan routing, status kode,
dan bentuk respons hanya muncul di jalur nyata.
"""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api
from cengine.demo_ifc import DEMO_IFC


def _get(port: int, path: str):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())
    finally:
        conn.close()


def _post(port: int, path: str, payload):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        body = json.dumps(payload).encode("utf-8")
        conn.request("POST", path, body=body,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read()
        try:
            return resp.status, json.loads(raw)
        except json.JSONDecodeError:
            return resp.status, raw
    finally:
        conn.close()


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
def test_demo_summary_ok(port):
    status, data = _get(port, "/api/bim/demo/ifc/summary")
    assert status == 200
    assert data["schema"] == "IFC4"
    assert data["length_unit"] == "mm"
    assert data["length_scale"] == pytest.approx(0.001)


def test_demo_summary_reports_elements(port):
    _, data = _get(port, "/api/bim/demo/ifc/summary")
    assert data["walls"] == 2
    assert data["slabs"] == 1
    assert data["skipped"] == {}


def test_demo_summary_storey_elevations(port):
    _, data = _get(port, "/api/bim/demo/ifc/summary")
    by_name = {s["name"]: s["elevation_m"] for s in data["storeys"]}
    assert by_name["Lantai 1"] == pytest.approx(0.0)
    assert by_name["Lantai 2"] == pytest.approx(3.2)


# ---------------------------------------------------------------------------
# Impor
# ---------------------------------------------------------------------------
def test_import_requires_ifc_field(port):
    status, data = _post(port, "/api/bim/import/ifc", {})
    assert status == 400
    assert "ifc" in json.dumps(data).lower()


def test_import_rejects_non_ifc_text(port):
    status, data = _post(port, "/api/bim/import/ifc", {"ifc": "halo dunia"})
    assert status == 400
    assert "IFC" in json.dumps(data)


def test_import_rejects_truncated_file(port):
    broken = DEMO_IFC.replace("END-ISO-10303-21;", "")
    status, _ = _post(port, "/api/bim/import/ifc", {"ifc": broken})
    assert status == 400


def test_import_summary(port):
    status, data = _post(port, "/api/bim/import/ifc",
                         {"ifc": DEMO_IFC, "include": ["summary"]})
    assert status == 200
    assert data["ok"] is True
    assert data["import"]["walls"] == 2
    assert data["import"]["length_unit"] == "mm"


def test_import_takeoff_in_metres(port):
    """Nilai m³ harus wajar: 6,0 m³ — bukan 6·10⁻⁹ atau 6 miliar."""
    status, data = _post(port, "/api/bim/import/ifc",
                         {"ifc": DEMO_IFC, "include": ["summary", "takeoff"]})
    assert status == 200
    l1 = data["takeoff"]["by_level"]["Lantai 1"]
    l2 = data["takeoff"]["by_level"]["Lantai 2"]
    assert l1["wall_volume_m3"] == pytest.approx(6.0)
    assert l2["slab_volume_m3"] == pytest.approx(9.6)
    assert l2["slab_area_m2"] == pytest.approx(48.0)


def test_import_plan_for_level(port):
    status, data = _post(port, "/api/bim/import/ifc",
                         {"ifc": DEMO_IFC, "include": ["plan"], "level": "Lantai 1"})
    assert status == 200
    assert data["level"] == "Lantai 1"
    assert isinstance(data["plan"], dict)


def test_import_rejects_bad_include_type(port):
    status, _ = _post(port, "/api/bim/import/ifc",
                      {"ifc": DEMO_IFC, "include": "summary"})
    assert status == 400


def test_import_does_not_echo_whole_file(port):
    """Respons harus ringkas; tidak boleh memuntahkan berkas masukan."""
    _, data = _post(port, "/api/bim/import/ifc", {"ifc": DEMO_IFC, "include": ["summary"]})
    assert "ISO-10303-21" not in json.dumps(data)


def test_import_note_states_method(port):
    _, data = _post(port, "/api/bim/import/ifc", {"ifc": DEMO_IFC, "include": ["summary"]})
    assert "void" in data["note"]
