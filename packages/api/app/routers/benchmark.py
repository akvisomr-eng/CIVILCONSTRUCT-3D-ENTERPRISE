"""Solver validation / benchmark endpoints.

Exposes the independent verification suite so the UI can show, in real time,
that the numerical engine matches closed-form analytical solutions. This is the
"no fake solver output" guarantee made auditable.
"""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

from cengine.structural.benchmark import run_benchmarks

router = APIRouter(prefix="/api/benchmark", tags=["benchmark"])


@router.get("/")
def get_benchmarks() -> Dict[str, Any]:
    results = run_benchmarks()
    items = [
        {
            "name": r.name, "passed": bool(r.passed),
            "computed": float(r.computed), "expected": float(r.expected),
            "rel_error": float(r.rel_error), "tolerance": float(r.tolerance),
            "detail": r.detail,
        }
        for r in results
    ]
    return {
        "all_passed": bool(all(r.passed for r in results)),
        "count": len(results),
        "passed": int(sum(1 for r in results if r.passed)),
        "results": items,
    }
