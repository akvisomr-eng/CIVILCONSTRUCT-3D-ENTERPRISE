"""CIVILCONSTRUCT 3D ENTERPRISE - API gateway.

Serves the validated engineering engine, the demonstration library, the standards
registry, terrain workflows and project persistence. In production the built web
client is mounted at "/" so the whole workstation is served from one port.
"""
from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .routers import analysis, benchmark, demo, projects, sections, standards, terrain

app = FastAPI(
    title="CIVILCONSTRUCT 3D ENTERPRISE API",
    version="0.1.0",
    description=(
        "Engineering core API: structural analysis (direct stiffness / FEM), "
        "section properties, terrain earthwork, standards registry and project "
        "persistence. All numerical results are traceable to a real solver."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

for r in (analysis, demo, sections, standards, terrain, benchmark, projects):
    app.include_router(r.router)

init_db()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "civilconstruct-3d-enterprise"}


# --- Serve the built web client (if present) -------------------------------
_DIST = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "web", "dist")
_DIST = os.path.abspath(_DIST)
if os.path.isdir(_DIST):
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
else:
    @app.get("/")
    def root():
        return {
            "message": "CIVILCONSTRUCT 3D ENTERPRISE API",
            "docs": "/docs",
            "note": "Web client not built yet. Run `npm run build` in packages/web.",
        }
