"""Steel / generic section property calculations and a standard section library.

All section properties are derived from first principles given the nominal
dimensions, so the geometry engine is fully traceable. The bundled
``STANDARD_SECTIONS`` table uses *illustrative nominal dimensions*; verify
against the governing edition of the relevant steel standard before production
use (this is stated in the section metadata).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

STEEL_DENSITY = 7850.0  # kg/m^3


@dataclass
class SectionProperties:
    name: str
    shape: str
    A: float                 # cross-sectional area (mm^2)
    Iz: float                # strong-axis 2nd moment about local z (mm^4)
    Iy: float                # weak-axis 2nd moment about local y (mm^4)
    J: float                 # torsional constant (mm^4)
    Sz: float                # strong-axis section modulus (mm^3)
    Sy: float                # weak-axis section modulus (mm^3)
    rz: float                # strong-axis radius of gyration (mm)
    ry: float                # weak-axis radius of gyration (mm)
    weight_per_m: float = 0.0  # kg/m
    dims: Dict[str, float] = field(default_factory=dict)
    source: str = "computed from nominal dimensions"
    verified: bool = False


def _compose_rectangles(rects: List[Tuple[float, float, float, float]]) -> Tuple[float, float, float, float, float, float]:
    """Compose cross-section properties from a list of (cz, cy, w_z, h_y) rects.

    Cross-section coordinates: z horizontal, y vertical (member local axes).
    Returns (A, Iz_about_z, Iy_about_y, cz_c, cy_c, ymax, ymin, zmax, zmin).
    """
    A = sum(w * h for _, _, w, h in rects)
    if A == 0:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    cz_c = sum(w * h * cz for cz, cy, w, h in rects) / A
    cy_c = sum(w * h * cy for cz, cy, w, h in rects) / A
    Iz = 0.0  # about z-axis (uses y distances)
    Iy = 0.0  # about y-axis (uses z distances)
    zmax = zmin = ymax = ymin = 0.0
    for cz, cy, w, h in rects:
        Iz += w * h ** 3 / 12.0 + w * h * (cy - cy_c) ** 2
        Iy += h * w ** 3 / 12.0 + w * h * (cz - cz_c) ** 2
        zmax = max(zmax, cz + w / 2.0)
        zmin = min(zmin, cz - w / 2.0)
        ymax = max(ymax, cy + h / 2.0)
        ymin = min(ymin, cy - h / 2.0)
    return (A, Iz, Iy, cz_c, cy_c, ymax, ymin, zmax, zmin)


def compute_section(shape: str, **params) -> SectionProperties:
    """Compute full section properties for a given shape and dimensions.

    Recognised shapes: I, H, channel, angle, RHS, SHS, CHS, rectangle, circle, T.
    Dimensions are in millimetres.
    """
    shape = shape.lower()
    name = params.pop("name", shape.upper())
    if shape in ("i", "h", "w"):
        d = params["d"]; bf = params["bf"]; tw = params["tw"]; tf = params["tf"]
        recs = [
            (0.0, d / 2 - tf / 2, bf, tf),
            (0.0, -d / 2 + tf / 2, bf, tf),
            (0.0, 0.0, tw, d - 2 * tf),
        ]
        A, Iz, Iy, _, _, ymax, ymin, zmax, zmin = _compose_rectangles(recs)
        J = _approx_J_i(d, bf, tw, tf)
        dims = dict(d=d, bf=bf, tw=tw, tf=tf)
    elif shape == "channel":
        d = params["d"]; bf = params["bf"]; tw = params["tw"]; tf = params["tf"]
        recs = [
            (0.0, d / 2 - tf / 2, bf, tf),
            (0.0, -d / 2 + tf / 2, bf, tf),
            (0.0, 0.0, tw, d - 2 * tf),
        ]
        A, Iz, Iy, cz_c, cy_c, ymax, ymin, zmax, zmin = _compose_rectangles(recs)
        J = _approx_J_i(d, bf, tw, tf)
        dims = dict(d=d, bf=bf, tw=tw, tf=tf)
    elif shape == "angle":
        a = params["a"]; t = params["t"]
        b = params.get("b", a)  # equal by default
        recs = [(b / 2 - t / 2, 0.0, t, b), (0.0, a / 2 - t / 2, a, t)]
        A, Iz, Iy, cz_c, cy_c, ymax, ymin, zmax, zmin = _compose_rectangles(recs)
        # approximate torsion constant for thin angle
        J = (2 * (a + b) - 2 * t) * t ** 3 / 3.0
        dims = dict(a=a, b=b, t=t)
    elif shape in ("rhs",):
        b = params["b"]; h = params["h"]; t = params["t"]
        A = b * h - (b - 2 * t) * (h - 2 * t)
        Iz = b * h ** 3 / 12.0 - (b - 2 * t) * (h - 2 * t) ** 3 / 12.0
        Iy = h * b ** 3 / 12.0 - (h - 2 * t) * (b - 2 * t) ** 3 / 12.0
        J = (2 * (b - t) * (h - t) * t ** 2) / (b + h - 2 * t)
        ymax, ymin, zmax, zmin = h / 2, -h / 2, b / 2, -b / 2
        dims = dict(b=b, h=h, t=t)
    elif shape in ("shs",):
        b = params["b"]; t = params["t"]
        return compute_section("rhs", name=name, b=b, h=b, t=t)
    elif shape == "chs":
        D = params["D"]; t = params["t"]
        d_in = D - 2 * t
        A = math.pi / 4.0 * (D ** 2 - d_in ** 2)
        Iz = Iy = math.pi / 64.0 * (D ** 4 - d_in ** 4)
        J = 2 * Iz  # circular tube torsion
        ymax, ymin, zmax, zmin = D / 2, -D / 2, D / 2, -D / 2
        dims = dict(D=D, t=t)
    elif shape == "rectangle":
        b = params["b"]; h = params["h"]
        A = b * h
        Iz = b * h ** 3 / 12.0
        Iy = h * b ** 3 / 12.0
        J = b * h ** 3 * (1 - 0.63 * h / b) / 3.0 if b >= h else h * b ** 3 * (1 - 0.63 * b / h) / 3.0
        ymax, ymin, zmax, zmin = h / 2, -h / 2, b / 2, -b / 2
        dims = dict(b=b, h=h)
    elif shape == "circle":
        D = params["D"]
        A = math.pi * D ** 2 / 4.0
        Iz = Iy = math.pi * D ** 4 / 64.0
        J = 2 * Iz
        ymax, ymin, zmax, zmin = D / 2, -D / 2, D / 2, -D / 2
        dims = dict(D=D)
    elif shape == "t":
        bf = params["bf"]; tf = params["tf"]; d = params["d"]; tw = params["tw"]
        recs = [(0.0, d / 2 - tf / 2, bf, tf), (0.0, -d / 2 + tw / 2, tw, d - tf)]
        A, Iz, Iy, cz_c, cy_c, ymax, ymin, zmax, zmin = _compose_rectangles(recs)
        J = bf * tf ** 3 / 3.0 + (d - tf) * tw ** 3 / 3.0
        dims = dict(bf=bf, tf=tf, d=d, tw=tw)
    else:
        raise ValueError(f"Unknown section shape: {shape}")

    Sz = Iz / max(abs(ymax), abs(ymin))
    Sy = Iy / max(abs(zmax), abs(zmin))
    rz = (Iz / A) ** 0.5 if A > 0 else 0.0
    ry = (Iy / A) ** 0.5 if A > 0 else 0.0
    weight = A / 1e6 * STEEL_DENSITY  # mm^2 -> m^2 * kg/m^3 -> kg/m
    return SectionProperties(
        name=name, shape=shape, A=A, Iz=Iz, Iy=Iy, J=J, Sz=Sz, Sy=Sy,
        rz=rz, ry=ry, weight_per_m=weight, dims=dims, verified=False,
    )


def _approx_J_i(d, bf, tw, tf):
    """Approximate St Venant torsion constant for an I/H section (mm^4)."""
    return (1.0 / 3.0) * (2 * bf * tf ** 3 + (d - 2 * tf) * tw ** 3)


# ---------------------------------------------------------------------------
# Standard section library (illustrative nominal dimensions).
# Dimensions are typical published values; properties are computed from them.
# Replace with the authorised edition of the relevant steel tables for design.
# ---------------------------------------------------------------------------
_STD_DIMS = {
    "W150x24": dict(shape="I", d=160, bf=102, tw=6.6, tf=10.3),
    "W200x46": dict(shape="I", d=203, bf=133, tw=7.8, tf=11.0),
    "W250x73": dict(shape="I", d=253, bf=146, tw=8.6, tf=14.2),
    "W310x97": dict(shape="I", d=307, bf=165, tw=9.9, tf=15.4),
    "W360x122": dict(shape="I", d=363, bf=191, tw=10.6, tf=16.5),
    "W410x85": dict(shape="I", d=417, bf=140, tw=8.4, tf=13.8),
    "HEA200": dict(shape="I", d=190, bf=200, tw=6.5, tf=10.0),
    "HEB300": dict(shape="I", d=300, bf=300, tw=11.0, tf=19.0),
    "UB305x165x40": dict(shape="I", d=303, bf=165, tw=6.0, tf=10.2),
    "UC305x97": dict(shape="I", d=308, bf=305, tw=8.8, tf=13.8),
    "C200x17": dict(shape="channel", d=203, bf=57, tw=6.1, tf=9.8),
    "L100x100x10": dict(shape="angle", a=100, b=100, t=10),
    "L150x90x12": dict(shape="angle", a=150, b=90, t=12),
    "RHS200x100x8": dict(shape="rhs", b=100, h=200, t=8),
    "SHS150x150x8": dict(shape="shs", b=150, t=8),
    "CHS168x8": dict(shape="chs", D=168, t=8),
    "CHS219x10": dict(shape="chs", D=219, t=10),
}


def build_standard_library() -> Dict[str, SectionProperties]:
    out: Dict[str, SectionProperties] = {}
    for name, p in _STD_DIMS.items():
        out[name] = compute_section(name=name, **p)
    return out


STANDARD_SECTIONS: Dict[str, SectionProperties] = build_standard_library()


def get_section(name: str) -> SectionProperties:
    if name in STANDARD_SECTIONS:
        return STANDARD_SECTIONS[name]
    raise KeyError(f"Section '{name}' not found in library")
