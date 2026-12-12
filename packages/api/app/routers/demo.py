"""Demonstration project library endpoints.

All demos are explicitly synthetic / illustrative and must not be used for real
construction. Several run through the real solver; terrain/geotechnical demos use
real numerical workflows (cut-fill volumes, Rankine earth pressure).
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from cengine import demo_projects
from cengine.model import model_to_dict

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/")
def list_demos():
    return demo_projects.list_demos()


@router.get("/{demo_id}")
def get_demo(demo_id: str):
    try:
        built = demo_projects.build_demo(demo_id)
    except KeyError:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Unknown demo: {demo_id}")
    if hasattr(built, "model_dump") or hasattr(built, "dict") or isinstance(built, dict):
        # terrain / geotech demo returns a plain dict
        return built
    return model_to_dict(built)


@router.post("/{demo_id}/analyze")
def analyze_demo(demo_id: str):
    """Build a demo and immediately run the static solver on it (if structural)."""
    from cengine.structural.solver import DirectStiffnessSolver
    from ..serialize import result_to_dict
    from fastapi import HTTPException

    built = demo_projects.build_demo(demo_id)
    if not hasattr(built, "members"):
        raise HTTPException(status_code=400, detail="Demo is not a structural model (no solver workflow).")
    solver = DirectStiffnessSolver(built)
    result = solver.solve_static()
    out = result_to_dict(result)
    out["model"] = model_to_dict(built)
    out["meta"] = next((d for d in demo_projects.list_demos() if d["id"] == demo_id), {})
    return out
