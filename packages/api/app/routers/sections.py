"""Steel / generic section property endpoints."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

from cengine import sections

router = APIRouter(prefix="/api/sections", tags=["sections"])


@router.get("/library")
def section_library() -> List[Dict[str, Any]]:
    out = []
    for name, s in sections.STANDARD_SECTIONS.items():
        out.append({
            "name": name, "shape": s.shape,
            "A_mm2": s.A, "Iz_mm4": s.Iz, "Iy_mm4": s.Iy, "J_mm4": s.J,
            "Sz_mm3": s.Sz, "Sy_mm3": s.Sy, "rz_mm": s.rz, "ry_mm": s.ry,
            "weight_kg_m": s.weight_per_m,
            "verified": s.verified,
            "note": "Properties computed from nominal dimensions; verify against the "
                    "governing steel standard before production use.",
        })
    return out


@router.post("/compute")
def compute_section(req: Dict[str, Any]):
    """Compute section properties from supplied dimensions.

    Body: {"shape": "I", "name": "x", "d": 400, "bf": 200, "tw": 10, "tf": 15}
    """
    shape = req.get("shape")
    if not shape:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="shape is required")
    kwargs = {k: v for k, v in req.items() if k not in ("shape", "name")}
    try:
        p = sections.compute_section(shape, name=req.get("name", shape), **kwargs)
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "name": p.name, "shape": p.shape, "A_mm2": p.A, "Iz_mm4": p.Iz,
        "Iy_mm4": p.Iy, "J_mm4": p.J, "Sz_mm3": p.Sz, "Sy_mm3": p.Sy,
        "rz_mm": p.rz, "ry_mm": p.ry, "weight_kg_m": p.weight_per_m,
    }
