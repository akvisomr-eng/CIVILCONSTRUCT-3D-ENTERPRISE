"""Engineering standards / code registry endpoints."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

from cengine import standards

router = APIRouter(prefix="/api/standards", tags=["standards"])


@router.get("/")
def list_standards() -> List[Dict[str, Any]]:
    return [s.__dict__ for s in standards.list_standards()]


@router.get("/active")
def active_standards(codes: str = "") -> List[Dict[str, Any]]:
    code_list = [c.strip() for c in codes.split(",") if c.strip()]
    return [s.__dict__ for s in standards.active_standards(code_list)]
