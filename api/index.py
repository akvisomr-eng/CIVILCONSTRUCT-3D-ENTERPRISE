"""API CIVILCONSTRUCT 3D ENTERPRISE untuk deployment serverless Vercel.

Satu entrypoint yang mengarahkan semua /api/* lalu lintas ke router yang sesuai.
Mesin numerik (cengine) ikut dibundel, sehingga analisis berjalan dengan metode
kekakuan langsung yang sama seperti di layanan FastAPI lokal — bukan simulasi.

Penyimpanan proyek memakai Supabase (PostgREST), lihat _lib/store.py.
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

# Mesin numerik dibundel bersama handler ini
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib"))

import numpy as np
from dataclasses import asdict, is_dataclass  # noqa: E402

from cengine import concrete, demo_projects, geotech, sections, standards, steel, terrain  # noqa: E402
from cengine.model import model_from_dict, model_to_dict  # noqa: E402
from cengine.structural.benchmark import run_benchmarks  # noqa: E402
from cengine.structural.solver import DirectStiffnessSolver  # noqa: E402

import store  # noqa: E402

# ---------------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def clean(v: Any) -> Any:
    """Ubah numpy scalar/array dan dataclass menjadi tipe JSON biasa.

    Dataclass perlu ditangani eksplisit: tanpa ini, objek seperti `Check`
    dari modul desain akan diserialisasi menjadi string repr, sehingga klien
    menerima teks bukan struktur data.
    """
    if is_dataclass(v) and not isinstance(v, type):
        # Hormati `as_dict()` bila ada: ia dapat memuat properti turunan
        # seperti `ratio`, yang tidak terlihat oleh `asdict()`.
        custom = getattr(v, "as_dict", None)
        return clean(custom() if callable(custom) else asdict(v))
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, np.ndarray):
        return clean(v.tolist())
    return v


def result_payload(result) -> Dict[str, Any]:
    from cengine.structural.solver import AnalysisResult

    assert isinstance(result, AnalysisResult)
    mf = {}
    for mid, f in result.member_forces.items():
        mf[mid] = {
            "axial_i": f.axial_i, "shear_y_i": f.shear_y_i, "moment_z_i": f.moment_z_i,
            "axial_j": f.axial_j, "shear_y_j": f.shear_y_j, "moment_z_j": f.moment_z_j,
            "shear_z_i": f.shear_z_i, "torsion_i": f.torsion_i, "moment_y_i": f.moment_y_i,
            "shear_z_j": f.shear_z_j, "torsion_j": f.torsion_j, "moment_y_j": f.moment_y_j,
            "length": f.length,
        }
    return clean({
        "method": result.method,
        "dimension": result.dimension,
        "solver_status": result.solver_status,
        "dof_count": result.dof_count,
        "displacements": result.displacements,
        "reactions": result.reactions,
        "member_forces": mf,
        "max_displacement": result.max_displacement,
        "notes": result.notes,
        "frequencies_hz": result.frequencies_hz,
        "mode_shapes": result.mode_shapes,
        "metadata": result.metadata,
    })


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
Handler = Callable[[str, Dict[str, Any], Dict[str, Any], Optional[dict]], Tuple[int, Any]]
ROUTES: list[tuple[str, str, Handler]] = []


def route(method: str, pattern: str):
    def deco(fn: Handler) -> Handler:
        ROUTES.append((method, pattern, fn))
        return fn
    return deco


def match(pattern: str, path: str) -> Optional[Dict[str, str]]:
    a = pattern.strip("/").split("/")
    b = path.strip("/").split("/")
    if len(a) != len(b):
        return None
    params: Dict[str, str] = {}
    for pa, pb in zip(a, b):
        if pa.startswith("{") and pa.endswith("}"):
            params[pa[1:-1]] = pb
        elif pa != pb:
            return None
    return params


def use_supabase() -> bool:
    return store.configured()


# ---- sistem ----
@route("GET", "api/health")
def _health(_p, _q, _b, _body):
    return 200, {
        "status": "ok",
        "service": "civilconstruct-3d-enterprise",
        "runtime": "vercel-serverless",
        "engine": "cengine (direct stiffness)",
        "storage": store.health(),
    }


@route("GET", "api/benchmark")
def _benchmark(_p, _q, _b, _body):
    results = run_benchmarks()
    items = [{
        "name": r.name, "passed": bool(r.passed),
        "computed": float(r.computed), "expected": float(r.expected),
        "rel_error": float(r.rel_error), "tolerance": float(r.tolerance),
        "detail": r.detail,
    } for r in results]
    return 200, {
        "all_passed": bool(all(r.passed for r in results)),
        "count": len(results),
        "passed": int(sum(1 for r in results if r.passed)),
        "results": items,
    }


# ---- demonstrasi ----
@route("GET", "api/demo")
def _demos(_p, _q, _b, _body):
    return 200, demo_projects.list_demos()


@route("GET", "api/demo/{demo_id}")
def _demo(p, _q, _b, _body):
    try:
        built = demo_projects.build_demo(p["demo_id"])
    except KeyError:
        raise ApiError(404, f"Demo tidak dikenal: {p['demo_id']}")
    if hasattr(built, "members"):
        return 200, model_to_dict(built)
    return 200, clean(built)


@route("POST", "api/demo/{demo_id}/analyze")
def _demo_analyze(p, _q, _b, _body):
    try:
        built = demo_projects.build_demo(p["demo_id"])
    except KeyError:
        raise ApiError(404, f"Demo tidak dikenal: {p['demo_id']}")
    if not hasattr(built, "members"):
        raise ApiError(400, "Demo ini bukan model struktur (tanpa alur solver).")
    result = DirectStiffnessSolver(built).solve_static()
    out = result_payload(result)
    out["model"] = model_to_dict(built)
    out["meta"] = next((d for d in demo_projects.list_demos() if d["id"] == p["demo_id"]), {})
    return 200, out


# ---- analisis ----
@route("POST", "api/analysis/run")
def _analysis(_p, _q, _b, body):
    if not body or "model" not in body:
        raise ApiError(400, "Body harus memuat 'model'.")
    try:
        m = model_from_dict(body["model"])
    except Exception as e:
        raise ApiError(400, f"Model tidak valid: {e}")
    solver = DirectStiffnessSolver(m)
    result = solver.solve_static(
        case=body.get("case", "default"),
        include_self_weight=bool(body.get("include_self_weight", False)),
    )
    out = result_payload(result)
    if body.get("modal"):
        out["modal"] = result_payload(solver.solve_modal(num_modes=int(body.get("num_modes", 4))))
    out["traceability"] = {
        "method": result.method,
        "dimension": result.dimension,
        "solver_status": result.solver_status,
        "warning": None if result.solver_status == "converged"
        else "Solver tidak konvergen; hasil TIDAK sah untuk desain.",
        "note": "Hasil numerik metode kekakuan langsung. Pemeriksaan desain kode adalah modul terpisah.",
    }
    return 200, out


# ---- penampang ----
@route("GET", "api/sections/library")
def _sections(_p, _q, _b, _body):
    out = []
    for name, s in sections.STANDARD_SECTIONS.items():
        out.append({
            "name": name, "shape": s.shape,
            "A_mm2": s.A, "Iz_mm4": s.Iz, "Iy_mm4": s.Iy, "J_mm4": s.J,
            "Sz_mm3": s.Sz, "Sy_mm3": s.Sy, "rz_mm": s.rz, "ry_mm": s.ry,
            "weight_kg_m": s.weight_per_m, "verified": s.verified,
            "note": "Sifat penampang dihitung dari dimensi nominal; verifikasi terhadap standar baja berlaku.",
        })
    return 200, clean(out)


@route("POST", "api/sections/compute")
def _section_compute(_p, _q, _b, body):
    if not body or not body.get("shape"):
        raise ApiError(400, "shape wajib diisi")
    kwargs = {k: v for k, v in body.items() if k not in ("shape", "name")}
    try:
        p = sections.compute_section(body["shape"], name=body.get("name", body["shape"]), **kwargs)
    except Exception as e:
        raise ApiError(400, str(e))
    return 200, clean({
        "name": p.name, "shape": p.shape, "A_mm2": p.A, "Iz_mm4": p.Iz,
        "Iy_mm4": p.Iy, "J_mm4": p.J, "Sz_mm3": p.Sz, "Sy_mm3": p.Sy,
        "rz_mm": p.rz, "ry_mm": p.ry, "weight_kg_m": p.weight_per_m,
    })


# ---- desain sesuai standar ----


def _design_body(body, required):
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    missing = [k for k in required if k not in body]
    if missing:
        raise ApiError(400, f"Field wajib belum ada: {', '.join(missing)}")
    return body


def _design_result(fn, body, required):
    _design_body(body, required)
    try:
        return clean(fn(**body))
    except TypeError as e:
        raise ApiError(400, f"Argumen tidak sesuai: {e}")
    except ValueError as e:
        raise ApiError(400, str(e))


@route("POST", "api/design/steel")
def _design_steel(_p, _q, _b, body):
    """Pemeriksaan baja SNI 1729:2020 (D2/E3/F2/G2)."""
    res = _design_result(steel.design_member, body, ["Fy", "Fu", "Ag", "Sx", "Zx", "Iy", "ry", "r", "Lc", "Lb", "Aw", "h", "tw"])
    return 200, res


@route("POST", "api/design/concrete")
def _design_concrete(_p, _q, _b, body):
    """Desain balok beton SNI 2847:2019 (22.2 lentur, 22.5 geser)."""
    res = _design_result(concrete.design_beam, body, ["fc", "fy", "b", "h", "cover", "bar_diameter", "n_bars"])
    return 200, res


@route("POST", "api/design/punching")
def _design_punching(_p, _q, _b, body):
    """Geser pons SNI 2847:2019 (22.6)."""
    res = _design_result(concrete.punching_shear, body, ["fc", "d", "b1", "b2"])
    return 200, res


@route("POST", "api/geotech/bearing")
def _geotech_bearing(_p, _q, _b, body):
    """Daya dukung dangkal Terzaghi (1943)."""
    res = _design_result(geotech.bearing_capacity_terzaghi, body, ["c", "phi_deg", "gamma", "B", "Df"])
    return 200, res


@route("POST", "api/geotech/settlement")
def _geotech_settlement(_p, _q, _b, body):
    """Penurunan elastis pondasi."""
    res = _design_result(geotech.elastic_settlement, body, ["q", "B", "Es"])
    return 200, res


@route("POST", "api/geotech/slope")
def _geotech_slope(_p, _q, _b, body):
    """Stabilitas lereng tak hingga."""
    res = _design_result(geotech.infinite_slope_fs, body, ["beta_deg", "phi_deg"])
    return 200, res


@route("POST", "api/geotech/pile")
def _geotech_pile(_p, _q, _b, body):
    """Kapasitas tiang tunggal dari tahanan satuan yang diberikan pengguna."""
    res = _design_result(geotech.pile_capacity_single, body, ["diameter", "length", "skin_friction", "end_bearing"])
    return 200, res


@route("POST", "api/geotech/lateral")
def _geotech_lateral(_p, _q, _b, body):
    """Tekanan tanah lateral Rankine."""
    res = _design_result(geotech.lateral_earth_pressure, body, ["phi_deg", "gamma", "H"])
    return 200, res


# ---- standar ----
@route("GET", "api/standards")
def _standards(_p, _q, _b, _body):
    return 200, [s.__dict__ for s in standards.list_standards()]


@route("GET", "api/standards/active")
def _standards_active(_p, q, _b, _body):
    codes = [c.strip() for c in (q.get("codes", [""])[0] or "").split(",") if c.strip()]
    return 200, [s.__dict__ for s in standards.active_standards(codes)]


# ---- terain ----
@route("POST", "api/terrain/earthwork")
def _earthwork(_p, _q, _b, body):
    try:
        existing = terrain.GridSurface.from_dict(body["existing"])
        design = terrain.GridSurface.from_dict(body["design"])
        vol = terrain.volume_between(existing, design)
    except Exception as e:
        raise ApiError(400, f"Grid tidak valid: {e}")
    return 200, clean({
        "earthwork": vol if isinstance(vol, dict) else vol.__dict__,
        "existing_stats": existing.elevation_stats(),
        "design_stats": design.elevation_stats(),
        "note": "Galian/timbunan dihitung metode rata-rata pada grid sejajar.",
    })


@route("POST", "api/terrain/contour")
def _contour(_p, _q, _b, body):
    grid = terrain.GridSurface.from_dict(body["grid"])
    level = float(body.get("level", 0.0))
    segs = grid.contour(level)
    return 200, {"level": level, "segments": [list(s) for s in segs], "count": len(segs)}


# ---- proyek (Supabase) ----
def _need_store():
    if not use_supabase():
        raise ApiError(
            503,
            "Penyimpanan proyek belum dikonfigurasi pada deployment ini. "
            "Set SUPABASE_URL dan SUPABASE_ANON_KEY di Vercel.",
        )


@route("GET", "api/projects")
def _projects(_p, q, _b, _body):
    _need_store()
    owner = (q.get("owner", ["demo"])[0]) or "demo"
    return 200, store.list_projects(owner)


@route("POST", "api/projects")
def _project_create(_p, _q, _b, body):
    _need_store()
    if not body or not body.get("name") or body.get("data") is None:
        raise ApiError(400, "name dan data wajib diisi")
    return 200, store.create_project(
        body["name"], body["data"],
        dimension=body.get("dimension", "2D"), owner=body.get("owner", "demo"),
    )


@route("GET", "api/projects/{pid}")
def _project_get(p, _q, _b, _body):
    _need_store()
    row = store.get_project(p["pid"])
    if row is None:
        raise ApiError(404, "Proyek tidak ditemukan")
    return 200, row


@route("PUT", "api/projects/{pid}")
def _project_update(p, _q, _b, body):
    _need_store()
    row = store.update_project(p["pid"], (body or {}).get("name"), (body or {}).get("data"))
    if row is None:
        raise ApiError(404, "Proyek tidak ditemukan")
    return 200, row


@route("POST", "api/projects/{pid}/version")
def _project_version(p, _q, _b, body):
    _need_store()
    row = store.save_version(
        p["pid"], (body or {}).get("name", ""), (body or {}).get("data"),
        dimension=(body or {}).get("dimension", "2D"),
    )
    if row is None:
        raise ApiError(404, "Proyek induk tidak ditemukan")
    return 200, row


@route("DELETE", "api/projects/{pid}")
def _project_delete(p, _q, _b, _body):
    _need_store()
    if not store.delete_project(p["pid"]):
        raise ApiError(404, "Proyek tidak ditemukan atau gagal dihapus")
    return 200, {"deleted": p["pid"]}


# ---------------------------------------------------------------------------
# HTTP handler Vercel
# ---------------------------------------------------------------------------
class handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, apikey")

    def _json(self, status: int, payload: Any):
        raw = json.dumps(payload, default=str, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        # Set here rather than relying on the vercel.json header rule alone, so
        # the contract is visible and testable in the function itself.
        #
        # Note on a false alarm: a deleted project kept appearing in
        # GET /api/projects while the same route with a query string returned
        # the truth. That looked like edge caching, but a HEAD probe from
        # outside the sandbox returned `X-Vercel-Cache: MISS` and `Age: 0`,
        # proving the edge was not caching. The stale responses came from the
        # verification tool, which caches by URL. Kept anyway: API data that
        # changes must never be cached.
        self.send_header("Cache-Control", "no-store, no-cache, max-age=0, must-revalidate")
        self._cors()
        self.end_headers()
        # HEAD must carry the same headers (including Content-Length) as GET but
        # no message body, per RFC 9110.
        if not getattr(self, "_head_only", False):
            self.wfile.write(raw)

    def _dispatch(self, method: str):
        parsed = urlparse(self.path)
        path = parsed.path.strip("/")
        # Vercel dapat memanggil handler dengan /api/index atau path penuh
        if path.startswith("api/index"):
            path = path[len("api/index"):].strip("/")
            path = f"api/{path}" if path else "api"
        query = parse_qs(parsed.query)

        length = int(self.headers.get("Content-Length") or 0)
        body = None
        if length > 0:
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except Exception:
                self._json(400, {"detail": "Body bukan JSON yang sah."})
                return

        for m, pattern, fn in ROUTES:
            if m != method:
                continue
            params = match(pattern, path)
            if params is not None:
                try:
                    status, payload = fn(params, query, self.headers, body)
                    self._json(status, payload)
                except ApiError as e:
                    self._json(e.status, {"detail": e.detail})
                except Exception as e:  # galat tak terduga tetap dilaporkan jujur
                    self._json(500, {
                        "detail": f"Kesalahan server: {e}",
                        "trace": traceback.format_exc()[-600:],
                    })
                return

        self._json(404, {"detail": f"Rute tidak ditemukan: {method} /{path}"})

    def do_GET(self):  # noqa: N802
        self._dispatch("GET")

    def do_POST(self):  # noqa: N802
        self._dispatch("POST")

    def do_PUT(self):  # noqa: N802
        self._dispatch("PUT")

    def do_DELETE(self):  # noqa: N802
        self._dispatch("DELETE")

    def do_HEAD(self):  # noqa: N802
        """Jawab HEAD seperti GET tanpa body.

        BaseHTTPRequestHandler membalas 501 Not Implemented untuk metode yang
        tidak punya `do_*`, dalam bentuk HTML. Itu buruk untuk API: monitoring,
        health check, dan pemeriksaan header (mis. `curl -I` untuk melihat
        `X-Vercel-Cache`) semuanya memakai HEAD.
        """
        self._head_only = True
        self._dispatch("GET")

    def do_OPTIONS(self):  # noqa: N802
        self.send_response(204)
        self._cors()
        self.end_headers()
