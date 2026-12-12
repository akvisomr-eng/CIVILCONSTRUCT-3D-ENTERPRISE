"""Structural analysis endpoints (real solver + modal)."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from cengine.model import model_from_dict
from cengine.structural.solver import DirectStiffnessSolver

from ..serialize import result_to_dict

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


class AnalyzeRequest(BaseModel):
    model: Dict[str, Any]
    case: str = "default"
    include_self_weight: bool = False
    modal: bool = False
    num_modes: int = 4


@router.post("/run")
def run_analysis(req: AnalyzeRequest):
    try:
        m = model_from_dict(req.model)
    except Exception as e:  # malformed model
        raise HTTPException(status_code=400, detail=f"Invalid model: {e}")

    solver = DirectStiffnessSolver(m)
    result = solver.solve_static(case=req.case, include_self_weight=req.include_self_weight)
    out = result_to_dict(result)
    if req.modal:
        modal = solver.solve_modal(num_modes=req.num_modes)
        out["modal"] = result_to_dict(modal)
    out["traceability"] = {
        "method": result.method,
        "dimension": result.dimension,
        "solver_status": result.solver_status,
        "warning": (
            None if result.solver_status == "converged"
            else "Solver did not converge; results are NOT valid for design."
        ),
        "note": "Results are numerical outputs of the direct stiffness method. "
                "Code-compliant design checks are a separate module.",
    }
    return out
