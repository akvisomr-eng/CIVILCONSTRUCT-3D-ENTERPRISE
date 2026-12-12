# API reference

Base URL: `http://localhost:8000` · interactive docs: `/docs` (OpenAPI).
The built web client is served from `/` by the same process.

All responses are JSON. Errors use FastAPI's `{"detail": "..."}` shape.
Units throughout: **m, N, Pa, kg/m³**.

---

## Analysis

### `POST /api/analysis/run`
Run the direct stiffness solver on a structural model.

```json
{
  "model": { "id": "...", "dimension": "2D", "nodes": [...], "members": [...],
             "materials": [...], "sections": [...],
             "nodal_loads": [], "member_loads": [] },
  "case": "default",
  "include_self_weight": false,
  "modal": false,
  "num_modes": 4
}
```

Response adds `traceability` to the normal result payload:

```json
{
  "method": "direct stiffness (2D frame/truss, consistent mass)",
  "dimension": "2D", "solver_status": "converged", "dof_count": 18,
  "displacements": { "N1_0": [ux, uy, rz] },
  "reactions":     { "N0_0": [rx, ry, mz] },
  "member_forces": { "C0_0": { "axial_i":..., "shear_y_i":..., "moment_z_i":..., "length": 3.0 } },
  "max_displacement": 0.000325,
  "frequencies_hz": [], "mode_shapes": {},
  "modal": { ... same shape ... },          // only when modal=true
  "traceability": { "method": "...", "solver_status": "converged",
                    "warning": null, "note": "...not a code design check..." }
}
```

### Demo models
| Endpoint | Purpose |
|---|---|
| `GET /api/demo/` | list demos (`id, title, domain, runnable, dimension, synthetic`) |
| `GET /api/demo/{id}` | full model **or** terrain/geotech result dict |
| `POST /api/demo/{id}/analyze` | build + solve a structural demo, returns `model` and `meta` |

---

## Sections

- `GET /api/sections/library` → 17 steel profiles with `A, Iz, Iy, J, Sz, Sy, rz, ry, weight`.
- `POST /api/sections/compute` → properties from dimensions:
  `{"shape":"I","d":400,"bf":200,"tw":10,"tf":15}` → same fields (mm units).

All computed profiles are returned with `verified: false` until checked against a
licensed standard table.

---

## Terrain

### `POST /api/terrain/earthwork`
```json
{ "existing": {"x0":0,"y0":0,"dx":10,"dy":10,"z":[[...]]},
  "design":   {"x0":0,"y0":0,"dx":10,"dy":10,"z":[[...]]} }
```
→ `{ earthwork: {cut, fill, net, cell_area}, existing_stats, design_stats, note }`
(averaging method; grids must align).

### `POST /api/terrain/contour`
`{"grid": {...}, "level": 12.5}` → `{ level, segments: [[x1,y1,x2,y2], ...], count }`

---

## Standards

- `GET /api/standards/` → registry entries with `code, edition, effective_date,
  domain, modules[], reference_clauses, validation_status, notes`.
- `GET /api/standards/active?codes=SNI 1726,SNI 2847` → selected entries.
  **Nothing is active unless explicitly requested.**

---

## Validation

`GET /api/benchmark/` → `{ all_passed, count, passed, results:[{name, computed,
expected, rel_error, tolerance, passed, detail}] }`. Runs the live analytical
benchmark suite against the current engine.

---

## Projects

| Method | Path | Body / notes |
|---|---|---|
| `GET` | `/api/projects/?owner=demo` | latest version per project name |
| `POST` | `/api/projects/` | `{name, dimension, data}` → summary |
| `GET` | `/api/projects/{id}` | summary + `data` |
| `PUT` | `/api/projects/{id}` | `{name?, data}` — overwrite |
| `POST` | `/api/projects/{id}/version` | `{name, dimension, data}` → new row, `version+1`, `parent_id` set |
| `DELETE` | `/api/projects/{id}` | `{deleted: id}` |

A saved project's `data` is `{ "model": <structural model>, "demoId": <id|null>,
"result": <analysis result|null> }`, so a model can be reopened and re-analysed
without re-entering geometry.

---

## Health

`GET /api/health` → `{"status":"ok"}`.
