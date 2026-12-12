"""Uji HTTP nyata untuk rute BIM (#7 Arsitektur BIM)."""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api


def _get(port: int, path: str):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


def test_demo_model_has_attributed_entities(port):
    status, data = _get(port, "/api/bim/demo")
    assert status == 200
    assert data["counts"]["walls"] == 10
    assert data["counts"]["levels"] == 3
    wall = data["walls"][0]
    # Entitas harus ber-atribut, bukan sekadar geometri visual.
    assert wall["ifc_class"] == "IfcWall"
    assert wall["net_area"] > 0
    assert wall["volume"] > 0
    assert isinstance(wall["openings"], list)


def test_demo_model_is_labelled_synthetic(port):
    _, data = _get(port, "/api/bim/demo")
    assert "SINTETIS" in data["name"]


def test_takeoff_returns_materials_and_counts(port):
    status, data = _get(port, "/api/bim/demo/takeoff")
    assert status == 200
    assert data["counts"]["doors"] == 4
    assert data["by_material_m3"]["bata"] > 0
    assert sum(data["door_types"].values()) == 4


def test_takeoff_notes_exclusions(port):
    _, data = _get(port, "/api/bim/demo/takeoff")
    assert any("pembesian" in n.lower() for n in data["notes"])


def test_plan_cuts_at_requested_height(port):
    status, data = _get(port, "/api/bim/demo/plan?level=Lantai%201&cut_height=1000")
    assert status == 200
    assert data["level"] == "Lantai 1"
    assert data["cut_height"] == 1000.0
    assert len(data["walls"]) == 5
    assert len(data["grids"]) == 6


def test_plan_above_openings_has_no_cuts(port):
    _, data = _get(port, "/api/bim/demo/plan?level=Lantai%201&cut_height=2500")
    cuts = [o for w in data["walls"] for o in w["openings_cut"]]
    assert cuts == []


def test_plan_rejects_unknown_level(port):
    status, data = _get(port, "/api/bim/demo/plan?level=Lantai%2099")
    assert status == 400
    assert "tidak dikenal" in data["detail"]


def test_section_returns_elevations(port):
    status, data = _get(port, "/api/bim/demo/section?axis=y&position=4000")
    assert status == 200
    assert data["axis"] == "y"
    l2 = next(w for w in data["walls_cut"] if "Lantai 2" in w["name"])
    assert l2["base"] == pytest.approx(3500.0)


def test_section_rejects_bad_axis(port):
    status, data = _get(port, "/api/bim/demo/section?axis=z&position=0")
    assert status == 400


def test_clash_report_is_clean_for_demo(port):
    status, data = _get(port, "/api/bim/demo/clash")
    assert status == 200
    assert data["count"] == 0
    assert data["ok"] is True


def test_ifc_maps_all_classes(port):
    status, data = _get(port, "/api/bim/demo/ifc")
    assert status == 200
    assert data["schema"] == "IFC4"
    for cls in ("IfcWall", "IfcDoor", "IfcWindow", "IfcSlab", "IfcBuildingStorey"):
        assert cls in data["by_class"], cls


def test_ifc_states_it_is_not_a_file(port):
    _, data = _get(port, "/api/bim/demo/ifc")
    joined = " ".join(data["notes"]).lower()
    assert "bukan" in joined
