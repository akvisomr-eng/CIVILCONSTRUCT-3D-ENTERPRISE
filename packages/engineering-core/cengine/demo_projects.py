"""Demonstration project library.

Seven synthetic demonstration projects (A-G) per the product specification.
Structural models run through the real solver; terrain/geotechnical demos use
real numerical workflows (cut-fill volumes, Rankine earth pressure). All data is
explicitly synthetic / illustrative and must NOT be used for real construction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

from .model import (
    Material, Member, MemberLoad, NodalLoad, Node, Section, StructuralModel,
)
from .sections import SectionProperties, compute_section
from .terrain import GridSurface, volume_between


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _si(props: SectionProperties, name: str) -> Section:
    return Section(
        id=name, name=name,
        A=props.A / 1e6,            # mm^2 -> m^2
        Iz=props.Iz / 1e12,         # mm^4 -> m^4
        Iy=props.Iy / 1e12,
        J=props.J / 1e12,
        rz=props.rz / 1000.0,
        ry=props.ry / 1000.0,
        weight_per_m=props.weight_per_m,
        source="computed from nominal dimensions",
    )


def _regular_frame(stories, bays, span, story_h, mat, sec_beam, sec_col,
                   w_beam, fixity, name, dimension="2D") -> StructuralModel:
    m = StructuralModel(id=name.lower().replace(" ", "_"), name=name, dimension=dimension)
    m.add_material(mat)
    m.add_section(sec_beam)
    m.add_section(sec_col)
    for lvl in range(stories + 1):
        y = lvl * story_h
        for b in range(bays + 1):
            x = b * span
            rest = [False] * 6
            if lvl == 0:
                rest = list(fixity)
            m.add_node(Node(id=f"N{lvl}_{b}", x=x, y=y, restraint=rest))
    for lvl in range(stories):
        for b in range(bays + 1):
            ni = f"N{lvl}_{b}"; nj = f"N{lvl+1}_{b}"
            m.add_member(Member(id=f"C{lvl}_{b}", ni=ni, nj=nj,
                                material_id=mat.id, section_id=sec_col.id, type="frame2d"))
    for lvl in range(1, stories + 1):
        for b in range(bays):
            ni = f"N{lvl}_{b}"; nj = f"N{lvl}_{b+1}"
            mid = f"B{lvl}_{b}"
            m.add_member(Member(id=mid, ni=ni, nj=nj,
                                material_id=mat.id, section_id=sec_beam.id, type="frame2d"))
            m.add_member_load(MemberLoad(member_id=mid, type="UDL", w=w_beam))
    return m


# ---------------------------------------------------------------------------
# A. Two-storey reinforced concrete house  (RUNNABLE)
# ---------------------------------------------------------------------------
def demo_two_story_rc_house() -> StructuralModel:
    concrete = Material(id="C25", name="Concrete C25/30", E=30e9, nu=0.2,
                        rho=2400.0, fy=420e6, kind="concrete")
    beam = _si(compute_section("rectangle", name="Beam 0.30x0.50",
                               b=300, h=500), "Beam 0.30x0.50")
    col = _si(compute_section("rectangle", name="Column 0.40x0.40",
                              b=400, h=400), "Column 0.40x0.40")
    m = _regular_frame(stories=2, bays=1, span=5.0, story_h=3.0,
                       mat=concrete, sec_beam=beam, sec_col=col,
                       w_beam=-22000.0, fixity=[True, True, True],
                       name="Two-Storey RC House (demo)")
    m.units = {"length": "m", "force": "N"}
    m.notes = ("SYNTHETIC DEMONSTRATION MODEL. 5 m single bay, 3 m storeys. "
               "Gravity UDL 22 kN/m on beams (self-weight + live, illustrative). "
               "Not for construction.")
    return m


# ---------------------------------------------------------------------------
# B. Three-storey commercial building  (RUNNABLE)
# ---------------------------------------------------------------------------
def demo_three_story_commercial() -> StructuralModel:
    concrete = Material(id="C30", name="Concrete C30/37", E=32e9, nu=0.2,
                        rho=2400.0, fy=420e6, kind="concrete")
    beam = _si(compute_section("rectangle", name="Beam 0.35x0.60",
                               b=350, h=600), "Beam 0.35x0.60")
    col = _si(compute_section("rectangle", name="Column 0.50x0.50",
                              b=500, h=500), "Column 0.50x0.50")
    m = _regular_frame(stories=3, bays=2, span=6.0, story_h=3.5,
                       mat=concrete, sec_beam=beam, sec_col=col,
                       w_beam=-30000.0, fixity=[True, True, True],
                       name="Three-Storey Commercial Building (demo)")
    # illustrative wind on top-left joint
    m.add_nodal_load(NodalLoad(node_id="N3_0", fx=40000.0))
    m.units = {"length": "m", "force": "N"}
    m.notes = "SYNTHETIC. 2 bays x 6 m, 3.5 m storeys. UDL 30 kN/m + lateral wind 40 kN. Not for construction."
    return m


# ---------------------------------------------------------------------------
# C. Industrial steel warehouse (portal frame)  (RUNNABLE)
# ---------------------------------------------------------------------------
def demo_steel_warehouse() -> StructuralModel:
    steel = Material(id="S355", name="Structural Steel S355", E=210e9, nu=0.3,
                     rho=7850.0, fy=355e6, kind="steel")
    rafter = _si(compute_section("I", name="UB533x210x82", d=528, bf=208.8,
                                 tw=9.6, tf=13.2), "UB533x210x82")
    col = _si(compute_section("I", name="UC305x305x97", d=307.9, bf=305.3,
                              tw=9.9, tf=15.4), "UC305x305x97")
    m = _regular_frame(stories=1, bays=1, span=24.0, story_h=10.0,
                       mat=steel, sec_beam=rafter, sec_col=col,
                       w_beam=-8000.0, fixity=[True, True, False],  # pinned base
                       name="Industrial Steel Warehouse (demo)")
    m.add_nodal_load(NodalLoad(node_id="N1_0", fx=25000.0))
    m.add_nodal_load(NodalLoad(node_id="N1_1", fx=25000.0))
    m.units = {"length": "m", "force": "N"}
    m.notes = "SYNTHETIC. 24 m single-bay portal, 10 m eaves, pinned bases. Roof UDL 8 kN/m + wind 25 kN. Not for construction."
    return m


# ---------------------------------------------------------------------------
# D. Multi-span bridge (continuous beam)  (RUNNABLE)
# ---------------------------------------------------------------------------
def demo_multi_span_bridge() -> StructuralModel:
    concrete = Material(id="C35", name="Concrete C35/45", E=34e9, nu=0.2,
                        rho=2500.0, fy=420e6, kind="concrete")
    deck = _si(compute_section("rectangle", name="Deck 12.0 x 1.2", b=12000, h=1200),
               "Deck 12.0x1.2")
    m = StructuralModel(id="multi_span_bridge", name="Multi-Span Bridge (demo)", dimension="2D")
    m.add_material(concrete); m.add_section(deck)
    span = 20.0
    n_span = 2
    for i in range(n_span + 1):
        x = i * span
        rest = [True, True, False] if i == 0 else [False, True, False]
        m.add_node(Node(id=f"P{i}", x=x, y=0.0, restraint=rest))
    for i in range(n_span):
        mid = f"G{i}"
        m.add_member(Member(id=mid, ni=f"P{i}", nj=f"P{i+1}",
                            material_id="C35", section_id="Deck 12.0x1.2", type="frame2d"))
        m.add_member_load(MemberLoad(member_id=mid, type="UDL", w=-45000.0))  # 45 kN/m deck
    m.units = {"length": "m", "force": "N"}
    m.notes = "SYNTHETIC. 2 x 20 m continuous deck, 12 m wide, 1.2 m deep. UDL 45 kN/m. Not for construction."
    return m


# ---------------------------------------------------------------------------
# E. Retaining wall on sloped terrain  (GEOTECHNICAL - real Rankine calc)
# ---------------------------------------------------------------------------
def demo_retaining_wall() -> Dict:
    H = 6.0            # wall height (m)
    gamma = 18.0e3     # soil unit weight (N/m3)
    phi = 30.0         # friction angle (deg)
    beta = 15.0        # backfill slope (deg)
    Ka = (np.cos(beta) ** 2) / (np.cos(beta) ** 2 * (1 + np.sqrt(
        (np.sin(phi + beta) / np.cos(beta)) ** 2)) ** 2)  # simplified Rankine w/ slope
    # Standard Rankine for horizontal backfill (beta=0) used for headline value
    Ka0 = np.tan(np.radians(45 - phi / 2)) ** 2
    Pa0 = 0.5 * Ka0 * gamma * H ** 2          # per unit length (N/m)
    # sloped-backfill active pressure (illustrative)
    Pa = 0.5 * Ka * gamma * H ** 2
    # sloped terrain grid
    surf = GridSurface.from_function(
        lambda x, y: 0.15 * x + 0.0 if x >= 0 else 0.0,
        x0=-10, y0=0, dx=1.0, dy=1.0, nx=30, ny=1)
    return {
        "type": "retaining_wall",
        "synthetic": True,
        "H": H, "gamma": gamma, "phi_deg": phi, "beta_deg": beta,
        "Ka_horizontal": float(Ka0), "Pa_per_m_horizontal": float(Pa0),
        "Ka_sloped": float(Ka), "Pa_per_m_sloped": float(Pa),
        "status": "preliminary-geotechnical",
        "notes": ("SYNTHETIC. Rankine active earth pressure (real formula). "
                  "Full wall stability/sliding/overturning checks PLANNED."),
    }


# ---------------------------------------------------------------------------
# F. Road & drainage infrastructure  (TERRAIN earthwork - real cut/fill)
# ---------------------------------------------------------------------------
def demo_road_earthwork() -> Dict:
    nx, ny, dx, dy = 40, 20, 2.0, 2.0
    existing = GridSurface.from_function(
        lambda x, y: 0.05 * x + 0.02 * y, x0=0, y0=0, dx=dx, dy=dy, nx=nx, ny=ny)
    # design: road embankment with a crowned profile
    design = GridSurface.from_function(
        lambda x, y: 0.05 * x + 0.02 * y + 1.2 - 0.02 * (y - ny * dy / 2) ** 2 / 100.0,
        x0=0, y0=0, dx=dx, dy=dy, nx=nx, ny=ny)
    vol = volume_between(existing, design)
    return {
        "type": "road_earthwork",
        "synthetic": True,
        "existing_stats": existing.elevation_stats(),
        "design_stats": design.elevation_stats(),
        "earthwork": vol,
        "status": "earthwork-computed",
        "notes": "SYNTHETIC. Cut/fill volume computed by the terrain engine (averaging method). Alignment/roadworks PLANNED.",
    }


# ---------------------------------------------------------------------------
# G. Large-scale industrial structural facility  (RUNNABLE big frame)
# ---------------------------------------------------------------------------
def demo_large_facility() -> StructuralModel:
    steel = Material(id="S355", name="Structural Steel S355", E=210e9, nu=0.3,
                     rho=7850.0, fy=355e6, kind="steel")
    beam = _si(compute_section("I", name="UB610x229x101", d=602, bf=228.2,
                               tw=11.2, tf=17.3), "UB610x229x101")
    col = _si(compute_section("I", name="UC356x406x287", d=352.3, bf=406.2,
                              tw=16.6, tf=25.7), "UC356x406x287")
    m = _regular_frame(stories=3, bays=4, span=12.0, story_h=9.0,
                       mat=steel, sec_beam=beam, sec_col=col,
                       w_beam=-12000.0, fixity=[True, True, True],
                       name="Large Industrial Facility (demo)")
    m.units = {"length": "m", "force": "N"}
    m.notes = "SYNTHETIC. 4 bays x 12 m, 9 m storeys, fixed bases. UDL 12 kN/m. Not for construction."
    return m


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------
def list_demos() -> List[Dict]:
    return [
        {"id": "two_story_rc_house", "title": "Two-storey RC House", "domain": "Building",
         "runnable": True, "dimension": "2D", "synthetic": True},
        {"id": "three_story_commercial", "title": "Three-storey Commercial Building", "domain": "Building",
         "runnable": True, "dimension": "2D", "synthetic": True},
        {"id": "steel_warehouse", "title": "Industrial Steel Warehouse", "domain": "Steel",
         "runnable": True, "dimension": "2D", "synthetic": True},
        {"id": "multi_span_bridge", "title": "Multi-Span Bridge", "domain": "Bridge",
         "runnable": True, "dimension": "2D", "synthetic": True},
        {"id": "retaining_wall", "title": "Retaining Wall on Sloped Terrain", "domain": "Geotechnical",
         "runnable": True, "dimension": "terrain", "synthetic": True},
        {"id": "road_earthwork", "title": "Road & Drainage Infrastructure", "domain": "Infrastructure",
         "runnable": True, "dimension": "terrain", "synthetic": True},
        {"id": "large_facility", "title": "Large-scale Industrial Facility", "domain": "Industrial",
         "runnable": True, "dimension": "2D", "synthetic": True},
    ]


def build_demo(demo_id: str):
    builders = {
        "two_story_rc_house": demo_two_story_rc_house,
        "three_story_commercial": demo_three_story_commercial,
        "steel_warehouse": demo_steel_warehouse,
        "multi_span_bridge": demo_multi_span_bridge,
        "retaining_wall": demo_retaining_wall,
        "road_earthwork": demo_road_earthwork,
        "large_facility": demo_large_facility,
    }
    if demo_id not in builders:
        raise KeyError(demo_id)
    return builders[demo_id]()
