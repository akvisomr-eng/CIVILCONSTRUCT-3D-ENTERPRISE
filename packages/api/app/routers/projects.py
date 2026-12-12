"""Project persistence endpoints (create / list / get / save / version / delete)."""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import Project, get_db

router = APIRouter(prefix="/api/projects", tags=["projects"])


class CreateProject(BaseModel):
    name: str
    owner: str = "demo"
    dimension: str = "2D"
    data: Dict[str, Any]


class UpdateProject(BaseModel):
    name: Optional[str] = None
    data: Dict[str, Any]


@router.get("/")
def list_projects(db: Session = Depends(get_db), owner: str = "demo"):
    rows = db.query(Project).filter(Project.owner == owner).order_by(Project.updated_at.desc()).all()
    # de-duplicate by name keeping the highest version
    latest: Dict[str, dict] = {}
    for r in rows:
        s = r.to_summary()
        key = s["name"]
        if key not in latest or s["version"] > latest[key]["version"]:
            latest[key] = s
    return list(latest.values())


@router.post("/")
def create_project(body: CreateProject, db: Session = Depends(get_db)):
    pid = uuid.uuid4().hex
    proj = Project(
        id=pid, name=body.name, owner=body.owner, dimension=body.dimension,
        data=json.dumps(body.data, default=str), version=1,
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return proj.to_summary()


@router.get("/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return {**proj.to_summary(), "data": json.loads(proj.data)}


@router.put("/{project_id}")
def update_project(project_id: str, body: UpdateProject, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    proj.name = body.name or proj.name
    proj.data = json.dumps(body.data, default=str)
    proj.version = proj.version  # overwrite in place
    db.commit()
    return proj.to_summary()


@router.post("/{project_id}/version")
def save_version(project_id: str, body: CreateProject, db: Session = Depends(get_db)):
    """Save a new version of an existing project (version + 1), keeping history."""
    parent = db.get(Project, project_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Project not found")
    new_id = uuid.uuid4().hex
    proj = Project(
        id=new_id, name=body.name or parent.name, owner=body.owner or parent.owner,
        dimension=body.dimension or parent.dimension,
        data=json.dumps(body.data, default=str), version=parent.version + 1,
        parent_id=project_id,
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return proj.to_summary()


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    db.delete(proj)
    db.commit()
    return {"deleted": project_id}
