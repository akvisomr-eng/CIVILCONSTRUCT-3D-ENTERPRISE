# CIVILCONSTRUCT 3D ENTERPRISE

**Universal Civil & Structural Engineering Laboratory** — a modular, full-stack
engineering workstation: survey → measure → design → model → analyse → document.

> **Engineering integrity is the top priority.** This platform does not invent
> solver output, fabricate standards, or show a green "safe" indicator for an
> incomplete calculation. Every number is traceable to a method, a model and a
> convergence status. See [Validation & classification](#validation--classification).

---

## What is actually implemented (and what is not)

We are building the **validated engineering core first**, rather than a superficial
collection of screens. This table is the honest status.

| Area | Status | Evidence |
|---|---|---|
| 2D/3D frame & truss solver (direct stiffness) | **Implemented & validated** | `cengine/structural/solver.py`, 7/7 closed-form benchmarks |
| Consistent-mass modal analysis | **Implemented & validated** | SS beam f₁ = 39.0889 Hz vs 39.0888 Hz analytical |
| Section property engine (17 steel profiles + custom) | **Implemented** | `cengine/sections.py`, `/api/sections/*` |
| Terrain grid, cut/fill (averaging method), contours | **Implemented** | `cengine/terrain.py`, `/api/terrain/*` |
| Rankine earth pressure (retaining wall demo) | **Implemented (preliminary)** | `/api/demo/retaining_wall` |
| Project persistence + versioning | **Implemented** | SQLAlchemy store, `/api/projects/*` |
| Interactive 2D viewport w/ N·V·M diagrams, deformed shape | **Implemented** | `FrameViewport2D.tsx` |
| 3D massing viewport (BIM-style solids) | **Implemented — visualisation only** | `MassingViewport3D.tsx` |
| Standards registry (edition + validation status) | **Implemented (registry only)** | `cengine/standards.py` |
| Steel/concrete **design checks** (SNI/ACI/AISC) | **Planned / partial** | see registry statuses |
| IFC import/export, FEM shell mesh, response spectrum, time-history, P-Delta, buckling | **Planned** | not exposed in UI |
| BOQ / AHSP cost, 4D construction, fabrication, digital twin, AR, AI copilot | **Planned** | not exposed in UI |

Anything labelled *planned* has **no UI control** — there are no fake buttons.

---

## Architecture

```
packages/
  engineering-core/        Python numerical engine (pure, testable)
    cengine/
      model.py             Structural model (nodes, members, materials, sections, loads)
      sections.py          Section geometry → A, I, J, S, r (parallel-axis)
      geometry.py          Vectors, member transformation matrices
      terrain.py           GridSurface, earthwork (averaging), contours
      standards.py         Code registry with validation status
      demo_projects.py     7 synthetic demonstration models
      structural/
        solver.py          DirectStiffnessSolver (static + modal)
        benchmark.py       6 closed-form analytical benchmarks
    tests/                 pytest suite (unit + benchmark regression)
  api/                     FastAPI service + static host of the web client
    app/
      db.py                SQLAlchemy models (SQLite dev / PostgreSQL prod)
      serialize.py         numpy-safe result serialisation
      routers/             analysis, demo, sections, standards, terrain, benchmark, projects
    run.py                 entry point (adds engineering-core to sys.path)
  web/                     React + TypeScript + Three.js workstation
    src/
      lib/api.ts           Typed API client
      lib/engineering.ts   Result post-processing (diagrams, summaries)
      components/          Ribbon shell, explorer, viewports, results, terrain, standards
    scripts/smoke.mjs      Headless DOM integration test against the live API
```

**One coordinated project model**: units are metres / newtons / (kg·m⁻³);
a project is stored as `{ model, demoId, result }` and survives save, reopen and
version bump.

### Cloud deployment

The same codebase also runs as a serverless deployment:

```
api/index.py            Vercel Python function — full /api/* router (18 routes)
api/_lib/engine/        Copy of cengine, bundled so the solver runs on Vercel
api/_lib/store.py       Project storage via Supabase PostgREST
supabase/migrations/    projects + audit_log, RLS, indexes, triggers
vercel.json             Vite build, static dist, SPA rewrite, function config
```

Status, URLs, secrets policy and **open limitations** are documented in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). That file is the single source of
truth for what is verified and what is not.

---

## Quick start

### 1. Engineering core + tests

```bash
cd packages/engineering-core
python3 -m pip install numpy scipy pytest
python3 -m pytest -q                       # 13 tests
python3 -m cengine.structural.benchmark    # 7/7 analytical benchmarks
```

### 2. API + workstation (single port)

```bash
cd packages/api
python3 -m pip install -r requirements.txt
python3 run.py            # http://0.0.0.0:8000  (docs at /docs)
```

### 3. Front-end (dev, hot reload)

```bash
cd packages/web
npm install
npm run dev               # http://0.0.0.0:5173  (proxies /api → :8000)
npm run build             # production bundle → packages/web/dist
npm run smoke             # headless UI integration test (needs API on :8000)
```

After `npm run build`, `python3 run.py` serves the whole workstation on
**http://localhost:8000** — no separate front-end server required.

### Database

SQLite by default (`packages/api/civilconstruct.db`) for zero-setup dev.
For production / Supabase, set a PostgreSQL URL:

```bash
export DATABASE_URL="postgresql+psycopg2://user:pass@host:5432/civilconstruct"
```

`init_db()` creates the schema on boot. Never commit credentials — `.env*` is ignored.

---

## Validation & classification

The solver is checked against **closed-form analytical solutions** on every run
(`GET /api/benchmark/`, surfaced live in the UI):

| Benchmark | Analytical reference | Result |
|---|---|---|
| Cantilever, tip point load | PL³/3EI | PASS (rel err 0.0000 %) |
| Simply supported, central load | PL³/48EI | PASS |
| Simply supported, UDL | 5wL⁴/384EI | PASS |
| Triangular pin-jointed truss | statics | PASS (3605.55 N) |
| 3D cantilever, strong axis | PL³/3EI | PASS |
| 3D cantilever, weak axis (I_y coupling) | PL³/3EI_y | PASS |
| Simply supported, modal | fundamental frequency | PASS (39.0889 vs 39.0888 Hz) |

The 3D element is additionally asserted to be symmetric positive semi-definite
with **exactly six rigid-body zero eigenvalues** (`tests/test_solver.py`), and a
full 162-DOF braced space frame is regression-tested for stability and global
equilibrium.

Every displayed result is labelled with one of these classes:

1. **Visualization** — geometry massing, load arrows.
2. **Preliminary numerical analysis** — *what the solver produces today*.
3. **Validated numerical analysis** — benchmarks passing **and** convergence confirmed.
4. **Code-based design checks** — *planned* (registry marks standards `partial`/`planned`).
5. **Engineer-reviewed documentation** — outside the software.

A converged solver run is **not** a code-compliant design. All real construction
requires qualified engineering review.

---

## Traceability

Each result carries `method`, `dimension`, `solver_status`, `dof_count`,
displacements, reactions, member forces and the exact model used. The
**Results → Traceability** tab lists materials, boundary conditions, loads,
mesh formulation, convergence and design-standard status; **Export CSV** writes
the same header so a report can never be detached from its assumptions.

---

## Demonstration library (all synthetic)

`GET /api/demo/` returns 7 demonstration projects; every one is flagged
`"synthetic": true` in the API and badged **SYNTHETIC** in the UI:

two-storey RC house (2 bays) · three-storey commercial (3 bays) ·
industrial steel warehouse (3-bay portal) · multi-span bridge (4 spans) ·
retaining wall on sloped terrain · road & drainage earthwork ·
large industrial facility (5 bays) · **3D steel space frame (2×2 bays, 162 DOF)**.

They are illustrative only and must never be used for construction.

---

## Conventions

- **Units:** m, N, Pa, kg/m³. Displacements shown in mm; forces in kN in the UI.
- **DOF order:** 2D `[ux, uy, rz]`; 3D `[ux, uy, uz, rx, ry, rz]`.
- **Element types:** `frame2d`, `truss2d`, `frame3d`, `truss3d`.
- **Sign conventions:** member forces are reported in element local axes at the
  i- and j-ends; support reactions follow the support-on-structure convention
  (a positive `R_y` acts upward on the structure).

---

## Roadmap (in order)

1. ~~Engineering core + API + 3D viewport + validated 2D/3D solver~~ ✅
2. Parametric CAD/geometry kernel, survey import, contour/profile views
3. BIM objects, levels/grids, plan & section extraction
4. Steel & RC design checks against configured standards
5. Foundation & geotechnical workflows, IFC exchange
6. BOQ/cost (configurable Indonesian pricing, no invented prices), 4D, fabrication
7. AI copilot (advisory only), digital twin ingestion, AR delivery

---

## License / disclaimer

Engineering software under development. Numerical results are preliminary until a
qualified engineer reviews them. The authors accept no liability for use in
construction without independent professional verification.
