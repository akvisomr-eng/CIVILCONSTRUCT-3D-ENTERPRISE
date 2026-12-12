"""Terrain / earthwork endpoints (real cut-fill and contour algorithms)."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from cengine import terrain

router = APIRouter(prefix="/api/terrain", tags=["terrain"])


def _to_grid(d: Dict[str, Any]) -> terrain.GridSurface:
    try:
        return terrain.GridSurface.from_dict(d)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid grid: {e}")


@router.post("/earthwork")
def earthwork(payload: Dict[str, Any]):
    existing = _to_grid(payload["existing"])
    design = _to_grid(payload["design"])
    try:
        vol = terrain.volume_between(existing, design)
    except AssertionError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "earthwork": vol,
        "existing_stats": existing.elevation_stats(),
        "design_stats": design.elevation_stats(),
        "note": "Cut/fill computed by the averaging method over the aligned grids. "
                "Both grids must share origin, spacing and sampling.",
    }


@router.post("/contour")
def contour(payload: Dict[str, Any]):
    grid = _to_grid(payload["grid"])
    level = float(payload.get("level", 0.0))
    segs = grid.contour(level)
    return {"level": level, "segments": [list(s) for s in segs], "count": len(segs)}
