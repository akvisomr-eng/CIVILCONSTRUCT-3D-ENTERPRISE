"""API CIVILCONSTRUCT 3D ENTERPRISE untuk deployment serverless Vercel.

Satu entrypoint yang mengarahkan semua /api/* lalu lintas ke router yang sesuai.
Mesin numerik (cengine) ikut dibundel, sehingga analisis berjalan dengan metode
kekakuan langsung yang sama seperti di layanan FastAPI lokal — bukan simulasi.

Penyimpanan proyek memakai Supabase (PostgREST), lihat _lib/store.py.
"""
from __future__ import annotations

import json
import base64
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

# Mesin numerik dibundel bersama handler ini
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib", "engine"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lib"))

import math
import numpy as np
from dataclasses import asdict, is_dataclass  # noqa: E402

from cengine import (ahsp, ar, bim, cad2d, concrete, copilot, cost, demo_projects, design_import, dxf, fabrication,  # noqa: E402
                     epm, geotech, hydraulics, ifc, pointcloud, quality, rbac, road,
                     schedule4d, seismic, sections, standards, steel, terrain, twin, agents, agent_modules)
from cengine.model import model_from_dict, model_to_dict  # noqa: E402
# Modul agen mendaftarkan dirinya ke REGISTRY saat diimpor. Tanpa baris ini,
# /api/agents/ hanya melihat agen yang kebetulan diimpor lebih dulu — daftar
# berbeda antara proses lokal dan serverless.
from cengine import agent_modules as _agent_modules  # noqa: E402,F401
from cengine import price_history  # noqa: E402
from cengine import procurement as _proc  # noqa: E402
from cengine.steel import checks_summary  # noqa: E402
from cengine.structural.benchmark import run_benchmarks  # noqa: E402
from cengine.structural.solver import DirectStiffnessSolver  # noqa: E402

import store  # noqa: E402

# ---------------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, status: int, detail: str, hint=None):
        super().__init__(detail)
        self.status = status
        self.detail = detail
        #: Data tambahan untuk klien (mis. usulan satuan). Tidak wajib.
        self.hint = hint


def _forbidden_to_api_error(fn):
    """Ubah `rbac.Forbidden` menjadi 403 pada batas router.

    Tanpa ini, penolakan izin lolos ke penangan galat umum dan dilaporkan
    sebagai 500 "Kesalahan server" — pengguna tidak akan pernah tahu bahwa
    yang terjadi adalah penolakan hak akses, dan pemantauan akan salah
    mengira ada kerusakan server.
    """
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except rbac.Forbidden as e:
            raise ApiError(403, str(e))

    return wrapper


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
    # Penanda build: tanpa ini tidak ada cara memastikan deployment yang
    # sedang LIVE benar-benar memuat kode terbaru — rute yang butuh header
    # tidak dapat diperiksa dari luar, dan "build lulus" bukan bukti.
    commit = (os.environ.get("VERCEL_GIT_COMMIT_SHA") or "").strip()
    return 200, {
        "status": "ok",
        "service": "civilconstruct-3d-enterprise",
        "runtime": "vercel-serverless",
        "engine": "cengine (direct stiffness)",
        "build": {
            "commit": commit[:7] if commit else None,
            "routes": len(ROUTES),
            "has_price_versions": any(
                pat == "api/price/versions" for _, pat, _ in ROUTES),
        },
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
            # Dimensi nominal diperlukan pemeriksaan baja (h badan, Aw, kelangsingan).
            # Tanpanya, pemanggil terpaksa menebak angka penampang — sumber salah
            # yang tidak terlihat.
            "dims": dict(s.dims or {}),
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


def _as_float(v) -> float:
    """Angka dari klien, dengan galat 400 yang jelas bila bukan angka.

    Input salah harus 400, bukan 500: "M: 'besar'" adalah kesalahan pemanggil,
    bukan kerusakan server.
    """
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ApiError(400, f"Nilai '{v}' bukan angka") from None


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
    """Pemeriksaan baja SNI 1729:2020 (D2/E3/F2/G2).

    Sama seperti beton: layar mengetik kN·m dan kN, mesin memakai N·mm dan N.
    Tanpa konversi ini rasio momen terhadap kapasitas tampak nol, sehingga
    profil yang sebenarnya tidak memadai dilaporkan lolos.
    """
    for k in ("P", "V"):
        if k in body:
            body[k] = _as_float(body[k]) * 1.0e3       # kN -> N
    if "M" in body:
        body["M"] = _as_float(body["M"]) * 1.0e6       # kN·m -> N·mm
    res = _design_result(steel.design_member, body, ["Fy", "Fu", "Ag", "Sx", "Zx", "Iy", "ry", "r", "Lc", "Lb", "Aw", "h", "tw"])
    res["input_units"] = {"M": "kN·m", "P/V": "kN", "Fy/Fu": "MPa", "panjang": "mm"}
    res["engine_units"] = {"M": "N·mm", "P/V": "N"}
    return 200, res


@route("POST", "api/design/concrete")
def _design_concrete(_p, _q, _b, body):
    """Desain balok beton SNI 2847:2019 (22.2 lentur, 22.5 geser).

    Konversi satuan di sini, bukan di layar: cengine bekerja dalam mm, MPa, N,
    N·mm sedangkan insinyur mengetik kN·m dan kN. Dulu nilai kN·m diteruskan
    apa adanya, sehingga 120 kN·m dibaca mesin sebagai 120 N·mm — rasio lentur
    tampak 0,00000069 alih-alih 0,694, dan penampang yang sebenarnya tidak
    memadai dilaporkan lolos. Selisihnya 10^6, jadi ini bukan pembulatan.
    """
    if "M" in body:
        body["M"] = _as_float(body["M"]) * 1.0e6      # kN·m -> N·mm
    if "V" in body:
        body["V"] = _as_float(body["V"]) * 1.0e3      # kN   -> N
    res = _design_result(concrete.design_beam, body, ["fc", "fy", "b", "h", "cover", "bar_diameter", "n_bars"])
    res["input_units"] = {"M": "kN·m", "V": "kN", "fc/fy": "MPa", "b/h/cover": "mm"}
    res["engine_units"] = {"M": "N·mm", "V": "N"}
    return 200, res


@route("GET", "api/agents/")
def _agents_list(_p, _q, _b, _body):
    """Daftar agen modul yang tersedia, beserta peran dan standarnya."""
    return 200, {"agents": agents.list_agents(), "count": len(agents.list_agents())}


@route("POST", "api/agents/{key}/run")
def _agents_run(params, _q, _b, body):
    """Jalankan agen satu modul atas keluaran mesin yang sudah ada.

    Body: {"engine": <keluaran mesin apa adanya>, "inputs": {...}}.
    Agen tidak menghitung ulang; ia membaca ``checks[]`` dan menyusun temuan,
    saran, serta laporan dua bagian. Bila narasi memuat angka yang tidak ada di
    keluaran mesin, permintaan gagal 422 — bukan lolos ke berkas cetak.
    """
    key = (params or {}).get("key", "")
    if not body or "engine" not in body:
        raise ApiError(400, "Field 'engine' wajib: kirim keluaran mesin apa adanya")
    try:
        report = agents.get_agent(key).run(body)
    except agents.AgentError as e:
        raise ApiError(422, str(e)) from None
    return 200, report.to_dict()


@route("POST", "api/design/punching")
def _design_punching(_p, _q, _b, body):
    """Geser pons SNI 2847:2019 (22.6).

    ``Vu`` diketik dalam kN; mesin memakai N. Tanpa konversi ini kapasitas
    pons terlihat jauh lebih besar daripada bebannya.
    """
    # Mesin memakai nama `demand`, bukan `Vu`. Selama rute hanya mengenal "Vu",
    # gaya pons dalam kN diteruskan apa adanya dan dibaca mesin sebagai N:
    # 450 kN menjadi 450 N, rasio tampak 0,0002 (lolos) padahal seharusnya
    # ~0,089. Selisih 10^3 — bukan pembulatan. Konversi di satu tempat.
    for kunci in ("demand", "Vu", "N"):
        if kunci in body:
            body[kunci] = _as_float(body[kunci]) * 1.0e3    # kN -> N
    res = _design_result(concrete.punching_shear, body, ["fc", "d", "b1", "b2"])
    res["input_units"] = {"demand/Vu/N": "kN", "fc": "MPa", "d/b1/b2": "mm"}
    res["engine_units"] = {"demand/Vu/N": "N"}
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


@route("GET", "api/geotech/demo/pile-group")
def _geotech_pile_group_demo(_p, q, _b, _body):
    """Grup tiang contoh 2x2 — dipakai untuk memverifikasi rute tanpa POST."""
    return 200, clean(geotech.pile_group_capacity(
        diameter=float(q.get("diameter", ["0.4"])[0]),
        length=float(q.get("length", ["12"])[0]),
        skin_friction=float(q.get("skin_friction", ["30"])[0]),
        end_bearing=float(q.get("end_bearing", ["2000"])[0]),
        n_rows=int(q.get("n_rows", ["2"])[0]),
        n_cols=int(q.get("n_cols", ["2"])[0]),
        spacing=float(q.get("spacing", ["1.2"])[0]),
        demand=float(q.get("demand", ["1500"])[0]),
    ))


@route("POST", "api/geotech/pile-group")
def _geotech_pile_group(_p, _q, _b, body):
    """Kapasitas grup tiang: efisiensi Converse-Labarre vs keruntuhan blok."""
    return 200, _design_result(
        geotech.pile_group_capacity, body,
        ["diameter", "length", "skin_friction", "end_bearing",
         "n_rows", "n_cols", "spacing"])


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


# ---- master data harga & AHSP (#29) ----

@route("GET", "api/price/master/demo")
def _price_master_demo(_p, _q, _b, _body):
    """Master data CONTOH (bahan, upah, alat, angkutan) — ditandai sintetis."""
    m = ahsp.demo_master()
    return 200, clean(m.as_dict())


@route("POST", "api/price/master/validate")
def _price_master_validate(_p, _q, _b, body):
    """Validasi master data kiriman pengguna. Tidak menyimpan apa pun."""
    try:
        m = ahsp.PriceMaster.from_dict(body or {})
    except ahsp.PriceError as e:
        raise ApiError(400, str(e))
    d = m.as_dict()
    d["freshness"] = ahsp.price_freshness(
        m, str((body or {}).get("as_of") or "2026-12-12"),
        int((body or {}).get("max_age_days") or 90))
    return 200, clean(d)


@route("GET", "api/price/ahsp/demo")
def _price_ahsp_demo(_p, q, _b, _body):
    """AHSP contoh + HSP hasil hitung — dapat diverifikasi produksi tanpa POST."""
    m = ahsp.demo_master()
    items = ahsp.demo_ahsp()
    out = []
    for it in items:
        try:
            out.append(ahsp.compute_hsp(it, m).as_dict())
        except ahsp.PriceError as e:
            out.append({"code": it.code, "error": str(e)})
    volumes = {items[0].code: float(q.get("volume_beton", ["12.5"])[0])}
    rab = ahsp.rab_with_wbs(items, m, volumes,
                            wbs={items[0].code: "3.1", items[1].code: "3.2"},
                            ppn_pct=float(q.get("ppn", ["11"])[0]))
    return 200, clean({
        "hsp": out,
        "rab": rab,
        # Definisi AHSP ikut dikirim supaya klien bisa menghitung ulang dengan
        # volume pengguna tanpa menyalin koefisien ke bundel JS.
        "items": [it.as_dict() for it in items],
        "master": m.as_dict(),
    })


@route("POST", "api/price/ahsp")
def _price_ahsp(_p, _q, _b, body):
    """Hitung HSP satu/semua AHSP dari master data kiriman pengguna."""
    try:
        m = ahsp.PriceMaster.from_dict(body.get("master") or {})
        items = [ahsp.AhspItem(
            code=i["code"], name=i.get("name", i["code"]), unit=i.get("unit", "ls"),
            components=[ahsp.ResourceUse(**c) for c in i.get("components", [])],
            source=i.get("source", ""), date=i.get("date", ""),
            transport_code=i.get("transport_code"),
            haul_km=float(i.get("haul_km", 0.0)),
            overhead_pct=float(i.get("overhead_pct", 0.0)),
            note=i.get("note", ""),
        ) for i in (body.get("items") or [])]
        out = [ahsp.compute_hsp(it, m).as_dict() for it in items]
    except (ahsp.PriceError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"AHSP tidak dapat dihitung: {e}")
    return 200, clean({"hsp": out, "count": len(out)})


@route("POST", "api/price/rab")
def _price_rab(_p, _q, _b, body):
    """Generator RAB: volume pengguna x HSP, dikelompokkan per WBS."""
    try:
        m = ahsp.PriceMaster.from_dict(body.get("master") or {})
        items = [ahsp.AhspItem(
            code=i["code"], name=i.get("name", i["code"]), unit=i.get("unit", "ls"),
            components=[ahsp.ResourceUse(**c) for c in i.get("components", [])],
            source=i.get("source", ""), date=i.get("date", ""),
            transport_code=i.get("transport_code"),
            haul_km=float(i.get("haul_km", 0.0)),
            overhead_pct=float(i.get("overhead_pct", 0.0)),
            note=i.get("note", ""),
        ) for i in (body.get("items") or [])]
        if not items:
            raise ahsp.PriceError("tidak ada pekerjaan untuk dihitung")
        rab = ahsp.rab_with_wbs(
            items, m, {k: float(v) for k, v in (body.get("volumes") or {}).items()},
            wbs=body.get("wbs") or {},
            ppn_pct=float(body.get("ppn_pct", 0.0)))
        rab["freshness"] = ahsp.price_freshness(
            m, str(body.get("as_of") or "2026-12-12"),
            int(body.get("max_age_days") or 90))
    except (ahsp.PriceError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"RAB tidak dapat disusun: {e}")
    return 200, clean(rab)


# ---- pengadaan (#30b) ----

@route("POST", "api/procurement/evaluate")
def _proc_evaluate(_p, _q, _b, body):
    """Saring & pilih penawaran: termurah di antara yang MEMENUHI SYARAT.

    Body: {"vendors":[{id,name,source,registered}],
           "offers":[{vendor_id,item_code,unit_price,quantity,valid_until,lead_time_days}],
           "as_of":"2026-12-12","required":{"BJ-01":20}}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        vendors = [_proc.Vendor(
            id=str(v["id"]), name=str(v.get("name", v["id"])),
            source=str(v.get("source", "")), registered=str(v.get("registered", "")),
        ) for v in (body.get("vendors") or [])]
        offers = [_proc.Offer(
            vendor_id=str(o["vendor_id"]), item_code=str(o["item_code"]),
            unit_price=float(o["unit_price"]), quantity=float(o["quantity"]),
            valid_until=str(o.get("valid_until", "")),
            lead_time_days=int(o.get("lead_time_days") or 0),
            note=str(o.get("note", "")),
        ) for o in (body.get("offers") or [])]
        return 200, clean(_proc.evaluate_offers(
            vendors, offers, as_of=str(body.get("as_of") or ""),
            required={k: float(v) for k, v in (body.get("required") or {}).items()} or None,
        ))
    except (_proc.ProcurementError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"Evaluasi penawaran gagal: {e}")


@route("POST", "api/procurement/po")
def _proc_po(_p, _q, _b, body):
    """Susun PO dari baris pemenang.

    Body: {"lines":[{item_code,description,unit,quantity,unit_price,vendor_id}],
           "tax_percent":11,"overhead_percent":3}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        lines = [_proc.PoLine(
            item_code=str(x["item_code"]), description=str(x.get("description", "")),
            unit=str(x.get("unit", "ls")), quantity=float(x["quantity"]),
            unit_price=float(x["unit_price"]), vendor_id=str(x["vendor_id"]),
        ) for x in (body.get("lines") or [])]
        return 200, clean(_proc.build_po(
            lines, tax_percent=float(body.get("tax_percent") or 0.0),
            overhead_percent=float(body.get("overhead_percent") or 0.0),
        ))
    except (_proc.ProcurementError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"PO tidak dapat disusun: {e}")


@route("POST", "api/procurement/reconcile")
def _proc_reconcile(_p, _q, _b, body):
    """Penerimaan vs PO. Kekurangan dilaporkan, bukan dianggap selesai.

    Body: {"lines":[...sama seperti po...],
           "receipts":[{item_code,vendor_id,quantity,received_date}]}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        lines = [_proc.PoLine(
            item_code=str(x["item_code"]), description=str(x.get("description", "")),
            unit=str(x.get("unit", "ls")), quantity=float(x["quantity"]),
            unit_price=float(x["unit_price"]), vendor_id=str(x["vendor_id"]),
        ) for x in (body.get("lines") or [])]
        receipts = [_proc.Receipt(
            item_code=str(r["item_code"]), vendor_id=str(r["vendor_id"]),
            quantity=float(r["quantity"]), received_date=str(r.get("received_date", "")),
            note=str(r.get("note", "")),
        ) for r in (body.get("receipts") or [])]
        return 200, clean(_proc.reconcile_receipt(lines, receipts))
    except (_proc.ProcurementError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"Rekonsiliasi gagal: {e}")


@route("POST", "api/procurement/payment")
def _proc_payment(_p, _q, _b, body):
    """Termin pembayaran dari total PO. Jumlah persen harus tepat 100%.

    Body: {"total":383005500,"terms":[{name,percent,due_days}]}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        terms = [_proc.Term(
            name=str(t["name"]), percent=float(t["percent"]),
            due_days=int(t.get("due_days") or 0),
        ) for t in (body.get("terms") or [])]
        return 200, clean(_proc.payment_schedule(float(body.get("total") or 0.0), terms))
    except (_proc.ProcurementError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"Termin tidak dapat disusun: {e}")


@route("POST", "api/procurement/cashflow")
def _proc_cashflow(_p, _q, _b, body):
    """Arus kas pengadaan: komitmen vs realisasi per bulan.

    Body: {"po_total":383005500,"as_of":"2026-12-12",
           "receipts":[["2026-12-01",250000000]]}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        rc = [(str(t[0]), float(t[1])) for t in (body.get("receipts") or [])]
        return 200, clean(_proc.cashflow(
            float(body.get("po_total") or 0.0), rc,
            as_of=str(body.get("as_of") or "")))
    except (_proc.ProcurementError, KeyError, TypeError, ValueError, IndexError) as e:
        raise ApiError(400, f"Arus kas gagal: {e}")



# ---- jalan & raya (alinyemen) ----

@route("POST", "api/road/horizontal")
def _road_horizontal(_p, _q, _b, body):
    """Tikungan horizontal: busur sederhana, SCS, dan superelevasi."""
    _design_body(body, ["radius", "delta_deg", "speed_kmh"])
    kind = (body.get("curve_type") or "simple").lower()
    try:
        return 200, clean(_road_horizontal_payload(body, kind))
    except (TypeError, ValueError) as e:
        raise ApiError(400, f"Tikungan tidak valid: {e}")


def _road_horizontal_payload(body, kind):
    if kind in ("scs", "spiral"):
        res = road.horizontal_curve_scs(
            radius=float(body["radius"]), delta_deg=float(body["delta_deg"]),
            speed_kmh=float(body["speed_kmh"]),
            e_max=float(body.get("e_max", 0.08)))
    else:
        res = road.horizontal_curve_simple(
            radius=float(body["radius"]), delta_deg=float(body["delta_deg"]))
    res["superelevation"] = road.required_superelevation(
        float(body["radius"]), float(body["speed_kmh"]),
        float(body.get("e_max", 0.08)))
    res["min_radius"] = road.min_radius(
        float(body["speed_kmh"]), float(body.get("e_max", 0.08)))
    checks = road.road_checks(res, float(body["speed_kmh"]),
                              float(body.get("e_max", 0.08)))
    res["checks"] = [c.as_dict() for c in checks]
    res["summary"] = checks_summary(checks)
    return res


@route("POST", "api/road/vertical")
def _road_vertical(_p, _q, _b, body):
    """Lengkung vertikal dari jarak pandang henti (AASHTO)."""
    _design_body(body, ["g1_pct", "g2_pct", "speed_kmh"])
    try:
        speed = float(body["speed_kmh"])
        grade = float(body.get("grade_ref_pct", 0.0))
        ssd = road.stopping_sight_distance(speed, grade)
        s_use = float(body.get("ssd", ssd["ssd"]))
        vert = road.vertical_curve(float(body["g1_pct"]), float(body["g2_pct"]),
                                   s_use, body.get("curve_type"))
    except (TypeError, ValueError) as e:
        raise ApiError(400, f"Lengkung vertikal tidak valid: {e}")
    return 200, clean({"sight_distance": ssd, "vertical": vert})


@route("POST", "api/road/alignment")
def _road_alignment(_p, _q, _b, body):
    """Alinyemen lengkap dari koordinat titik + kelayakan tikungan."""
    _design_body(body, ["points", "radius", "speed_kmh"])
    try:
        res = road.alignment_bundle(
            points_csv=str(body["points"]),
            radius=float(body["radius"]),
            speed_kmh=float(body["speed_kmh"]),
            e_max=float(body.get("e_max", 0.08)),
            g1_pct=None if body.get("g1_pct") is None else float(body["g1_pct"]),
            g2_pct=None if body.get("g2_pct") is None else float(body["g2_pct"]),
        )
    except (TypeError, ValueError) as e:
        raise ApiError(400, f"Alinyemen tidak valid: {e}")
    return 200, clean(res)


@route("GET", "api/road/demo/alignment")
def _road_demo_alignment(_p, q, _b, _body):
    """Alinyemen contoh 3 titik — dapat diverifikasi produksi tanpa POST."""
    speed = float(q.get("speed_kmh", ["60"])[0])
    radius = float(q.get("radius", ["300"])[0])
    return 200, clean(road.alignment_bundle(
        points_csv=q.get("points", ["0,0; 200,0; 200,150"])[0],
        radius=radius, speed_kmh=speed,
        g1_pct=float(q.get("g1_pct", ["2"])[0]),
        g2_pct=float(q.get("g2_pct", ["-1"])[0]),
    ))


# ---- hidraulika ----
@route("POST", "api/hydraulics/capacity")
def _hyd_capacity(_p, _q, _b, body):
    """Kapasitas debit saluran (Manning)."""
    return 200, _design_result(hydraulics.manning_capacity, body, ["shape", "n", "slope", "depth"])


@route("POST", "api/hydraulics/normal-depth")
def _hyd_normal(_p, _q, _b, body):
    """Kedalaman normal untuk debit tertentu (bisection pada Manning)."""
    return 200, _design_result(hydraulics.normal_depth, body, ["shape", "Q", "n", "slope"])


@route("POST", "api/hydraulics/critical-depth")
def _hyd_critical(_p, _q, _b, body):
    """Kedalaman kritis (Fr = 1)."""
    return 200, _design_result(hydraulics.critical_depth, body, ["shape", "Q"])


@route("POST", "api/hydraulics/culvert")
def _hyd_culvert(_p, _q, _b, body):
    """Kapasitas gorong-gorong: kontrol inlet dan outlet."""
    return 200, _design_result(
        hydraulics.culvert_capacity, body,
        ["diameter", "length", "inlet_invert", "outlet_invert", "headwater"])


@route("POST", "api/hydraulics/runoff")
def _hyd_runoff(_p, _q, _b, body):
    """Debit puncak metode rasional."""
    return 200, _design_result(hydraulics.rational_peak_flow, body, ["C", "intensity_mm_h", "area_ha"])


@route("POST", "api/hydraulics/detention")
def _hyd_detention(_p, _q, _b, body):
    """Volume tampungan kolam retensi."""
    return 200, _design_result(hydraulics.detention_volume, body, ["inflow_peak", "outflow_peak", "duration_h"])


@route("POST", "api/hydraulics/tc")
def _hyd_tc(_p, _q, _b, body):
    """Waktu konsentrasi Kirpich (jam)."""
    return 200, _design_result(hydraulics.time_of_concentration_kirpich, body, ["length_km", "slope"])


# ---- CAD 2D: mesin geometri gambar ----


def _cad_coords(body, *keys):
    """Ambil pasangan koordinat [x, y] dari body, dengan galat yang jelas."""
    out = {}
    for k in keys:
        v = body.get(k)
        if not (isinstance(v, (list, tuple)) and len(v) == 2):
            raise ApiError(400, f"'{k}' harus berupa [x, y]")
        try:
            out[k] = (float(v[0]), float(v[1]))
        except (TypeError, ValueError):
            raise ApiError(400, f"'{k}' harus berisi angka")
    return out


@route("GET", "api/cad2d/demo")
def _cad_demo(_p, _q, _b, _body):
    """Gambar contoh SINTETIS: entitas, layer, extent, panjang total."""
    d = cad2d.demo_drawing()
    payload = d.as_dict()
    payload["bbox"] = d.bbox()
    payload["total_length"] = d.total_length()
    return 200, clean(payload)


@route("POST", "api/cad2d/offset")
def _cad_offset(_p, _q, _b, body):
    """Garis sejajar pada jarak tertentu. Field: start, end, distance, side."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    pts = _cad_coords(body, "start", "end")
    if "distance" not in body:
        raise ApiError(400, "Field wajib belum ada: distance")
    try:
        out = cad2d.offset_line(
            cad2d.Line(pts["start"], pts["end"]),
            float(body["distance"]), body.get("side", "left"))
    except ValueError as e:
        raise ApiError(400, str(e))
    return 200, clean(out.as_dict())


@route("POST", "api/cad2d/fillet")
def _cad_fillet(_p, _q, _b, body):
    """Busur transisi antara dua ruas garis lurus."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    pts = _cad_coords(body, "a1", "a2", "b1", "b2")
    if "radius" not in body:
        raise ApiError(400, "Field wajib belum ada: radius")
    try:
        res = cad2d.fillet_lines(
            cad2d.Line(pts["a1"], pts["a2"]),
            cad2d.Line(pts["b1"], pts["b2"]),
            float(body["radius"]))
    except ValueError as e:
        raise ApiError(400, str(e))
    if res.get("ok"):
        res = dict(res)
        res["arc"] = res["arc"].as_dict()
    return 200, clean(res)


@route("POST", "api/cad2d/trim")
def _cad_trim(_p, _q, _b, body):
    """Potong garis di antara dua titik potong (boleh salah satu kosong)."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    pts = _cad_coords(body, "start", "end")
    cuts = {}
    for k in ("cut_a", "cut_b"):
        v = body.get(k)
        if v is None:
            cuts[k] = None
        else:
            if not (isinstance(v, (list, tuple)) and len(v) == 2):
                raise ApiError(400, f"'{k}' harus [x, y] atau null")
            cuts[k] = (float(v[0]), float(v[1]))
    try:
        out = cad2d.trim_line(cad2d.Line(pts["start"], pts["end"]), cuts["cut_a"], cuts["cut_b"])
    except ValueError as e:
        raise ApiError(400, str(e))
    if out is None:
        return 200, {"ok": False, "reason": "Tidak ada bagian garis yang tersisa"}
    return 200, {"ok": True, "line": clean(out.as_dict())}


@route("GET", "api/cad2d/demo/plan")
def _cad_plan(_p, _q, _b, _body):
    """Denah contoh sebagai data gambar + dimensi terukur."""
    d = cad2d.demo_drawing()
    dims = [e.as_dict() for e in d.entities if isinstance(e, cad2d.Dimension)]
    return 200, clean({
        "drawing": d.as_dict(),
        "dimensions": dims,
        "bbox": d.bbox(),
    })


# ---- BIM: entitas, jadwal, denah, clash, IFC ----
@route("GET", "api/bim/demo")
def _bim_demo(_p, _q, _b, _body):
    """Model bangunan demonstrasi (SINTETIS) dengan entitas ber-atribut."""
    return 200, clean(bim.demo_house().as_dict())


@route("GET", "api/bim/demo/takeoff")
def _bim_takeoff(_p, _q, _b, _body):
    """Jadwal material dari model demonstrasi."""
    return 200, clean(bim.quantity_takeoff(bim.demo_house()))


@route("GET", "api/bim/demo/plan")
def _bim_plan(_p, q, _b, _body):
    """Denah per level. Parameter: level, cut_height."""
    level = (q.get("level", ["Lantai 1"])[0])
    cut = float(q.get("cut_height", ["1000"])[0])
    try:
        return 200, clean(bim.storey_plan(bim.demo_house(), level, cut_height=cut))
    except ValueError as e:
        raise ApiError(400, str(e))


@route("GET", "api/bim/demo/section")
def _bim_section(_p, q, _b, _body):
    """Potongan vertikal. Parameter: axis (x|y), position."""
    axis = q.get("axis", ["x"])[0]
    pos = float(q.get("position", ["0"])[0])
    try:
        return 200, clean(bim.section(bim.demo_house(), axis=axis, position=pos))
    except ValueError as e:
        raise ApiError(400, str(e))


@route("GET", "api/bim/demo/clash")
def _bim_clash(_p, q, _b, _body):
    """Deteksi benturan. Parameter: tolerance (mm)."""
    tol = float(q.get("tolerance", ["20"])[0])
    return 200, clean(bim.clash_report(bim.demo_house(), tolerance=tol))


@route("GET", "api/bim/demo/ifc")
def _bim_ifc(_p, _q, _b, _body):
    """Pemetaan entitas ke kelas IFC4 (bukan berkas .ifc)."""
    return 200, clean(bim.to_ifc(bim.demo_house()))


# ---- penjadwalan 4D ----
@route("GET", "api/schedule/demo")
def _sched_demo(_p, _q, _b, _body):
    """Jadwal contoh SINTETIS: CPM lengkap, lintasan kritis, biaya."""
    return 200, clean(schedule4d.schedule(schedule4d.demo_schedule()))


@route("GET", "api/schedule/demo/s-curve")
def _sched_scurve(_p, _q, _b, _body):
    """Kurva-S progres & biaya per periode."""
    return 200, clean(schedule4d.s_curve(schedule4d.demo_schedule()))


@route("GET", "api/schedule/demo/resources")
def _sched_res(_p, _q, _b, _body):
    """Histogram beban sumber daya per periode."""
    return 200, clean(schedule4d.resource_histogram(schedule4d.demo_schedule()))


@route("POST", "api/schedule/compute")
def _sched_compute(_p, _q, _b, body):
    """CPM untuk aktivitas yang dikirim pengguna.

    Body: {"activities":[{"id","name","duration","predecessors":[["A","FS",0]],
           "resources":{"pekerja":2},"cost":0}], "project_start":0}
    """
    if not body or not isinstance(body.get("activities"), list) or not body["activities"]:
        raise ApiError(400, "Field 'activities' wajib berupa daftar tidak kosong")

    try:
        acts = [
            schedule4d.Activity(
                id=str(a["id"]), name=str(a.get("name", a["id"])),
                duration=float(a["duration"]),
                predecessors=[(str(p[0]), str(p[1]), float(p[2])) for p in a.get("predecessors", [])],
                resources={str(k): float(v) for k, v in (a.get("resources") or {}).items()},
                cost=float(a.get("cost", 0.0)),
            )
            for a in body["activities"]
        ]
    except (KeyError, TypeError, ValueError, IndexError) as e:
        raise ApiError(400, f"Aktivitas tidak sah: {e}")

    try:
        return 200, clean(schedule4d.schedule(acts, project_start=float(body.get("project_start", 0.0))))
    except schedule4d.ScheduleError as e:
        raise ApiError(400, str(e))


# ---- fabrikasi ----
@route("GET", "api/fabrication/demo/bbs")
def _fab_bbs(_p, _q, _b, _body):
    """Bar bending schedule contoh SINTETIS per diameter."""
    return 200, clean(fabrication.bbs_summary(fabrication.demo_bbs()))


@route("POST", "api/fabrication/cut")
def _fab_cut(_p, _q, _b, body):
    """Pemetaan potongan ke panjang standar (first-fit decreasing).

    Body: {"demands":[6076,6076,4038],"stock_length":12000,"kerf":0}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    demands = body.get("demands")
    if not isinstance(demands, list) or not demands:
        raise ApiError(400, "Field 'demands' wajib berupa daftar panjang tidak kosong")
    if "stock_length" not in body:
        raise ApiError(400, "Field wajib belum ada: stock_length")
    try:
        return 200, clean(fabrication.cut_stock(
            [float(d) for d in demands], float(body["stock_length"]),
            kerf=float(body.get("kerf", 0.0))))
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


# ---- kendali mutu & HSE ----
@route("GET", "api/quality/inspection")
def _qc_inspection(_p, _q, _b, _body):
    """Ringkasan checklist inspeksi contoh SINTETIS."""
    return 200, clean(quality.inspection_summary(quality.demo_inspection()))


@route("GET", "api/hse/hazards")
def _hse_hazards(_p, _q, _b, _body):
    """Register bahaya contoh SINTETIS dengan skor risiko 5×5."""
    return 200, clean(quality.hazard_register(quality.demo_hazards()))


@route("POST", "api/hse/risk")
def _hse_risk(_p, _q, _b, body):
    """Skor risiko untuk satu bahaya. Body: {"likelihood":3,"severity":5}."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        return 200, clean(quality.risk_score(int(body["likelihood"]), int(body["severity"])))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/quality/strength")
def _qc_strength(_p, _q, _b, body):
    """Terima/tolak hasil uji kuat tekan terhadap kuat rencana.

    Body: {"design_strength":30,"results":[33.2,31.5],"min_ratio":0.85}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        return 200, clean(quality.concrete_strength_result(
            design_strength=float(body["design_strength"]),
            results=[float(r) for r in body["results"]],
            min_ratio=float(body.get("min_ratio", 0.85))))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


# ---- manajemen biaya (#24) ----
@route("GET", "api/cost/demo/price-book")
def _cost_book(_p, _q, _b, _body):
    """Basis data harga CONTOH SINTETIS — bukan harga pasar."""
    return 200, clean(cost.price_book(cost.demo_price_book()))


@route("GET", "api/cost/demo/bq")
def _cost_bq(_p, _q, _b, _body):
    """Bill of quantities contoh: volume x harga satuan + overhead & pajak."""
    book = cost.price_book(cost.demo_price_book())
    return 200, clean(cost.bill_of_quantities(cost.demo_bq(), book,
                                              overhead_percent=10.0, tax_percent=11.0))


@route("POST", "api/cost/bq")
def _cost_bq_user(_p, _q, _b, body):
    """BOQ dari harga MILIK PENGGUNA. Setiap item wajib punya 'source' & tanggal.

    Body: {"prices":[{"code","description","unit","unit_price","source",
           "effective_date"}],
           "lines":[{"code","description","unit","quantity","price_code"}],
           "overhead_percent":0,"tax_percent":0}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    prices = body.get("prices")
    lines = body.get("lines")
    if not isinstance(prices, list) or not prices:
        raise ApiError(400, "Field 'prices' wajib berupa daftar tidak kosong")
    if not isinstance(lines, list) or not lines:
        raise ApiError(400, "Field 'lines' wajib berupa daftar tidak kosong")
    try:
        items = [cost.PriceItem(
            code=str(p["code"]), description=str(p["description"]),
            unit=str(p["unit"]), unit_price=float(p["unit_price"]),
            source=str(p["source"]), effective_date=str(p["effective_date"])) for p in prices]
        bq = [cost.BQLine(code=str(l["code"]), description=str(l.get("description", "")),
                          unit=str(l["unit"]), quantity=float(l["quantity"]),
                          price_code=str(l["price_code"])) for l in lines]
        book = cost.price_book(items)
        return 200, clean(cost.bill_of_quantities(
            bq, book, overhead_percent=float(body.get("overhead_percent", 0.0)),
            tax_percent=float(body.get("tax_percent", 0.0))))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/cost/earned-value")
def _cost_ev(_p, _q, _b, body):
    """Analisis varians. Body: {"bac","planned_progress","actual_progress","actual_cost"}."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        return 200, clean(cost.earned_value(
            bac=float(body["bac"]), planned_progress=float(body["planned_progress"]),
            actual_progress=float(body["actual_progress"]),
            actual_cost=float(body.get("actual_cost", 0.0))))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


# ---- digital twin (#20) ----
@route("GET", "api/twin/demo/as-built")
def _twin_demo(_p, _q, _b, _body):
    """Banding as-built vs desain pada titik survei CONTOH SINTETIS."""
    return 200, clean(twin.compare_as_built(twin.demo_as_built()))


@route("POST", "api/twin/as-built")
def _twin_asbuilt(_p, _q, _b, body):
    """Banding as-built dari data survei pengguna.

    Body: {"points":[{"element_id","design":[x,y,z],"as_built":[x,y,z],"point_label"}],
           "tolerance":10,"warning_factor":0.5}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    pts = body.get("points")
    if not isinstance(pts, list) or not pts:
        raise ApiError(400, "Field 'points' wajib berupa daftar tidak kosong")
    try:
        points = [twin.SurveyPoint(
            element_id=str(p["element_id"]),
            design=tuple(float(c) for c in p["design"]),
            as_built=tuple(float(c) for c in p["as_built"]),
            point_label=str(p.get("point_label", ""))) for p in pts]
        return 200, clean(twin.compare_as_built(
            points, tolerance=float(body.get("tolerance", 10.0)),
            warning_factor=float(body.get("warning_factor", 0.5))))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/twin/thresholds")
def _twin_thresholds(_p, _q, _b, body):
    """Evaluasi pembacaan terhadap ambang pengguna (tidak ada sensor terhubung).

    Body: {"readings":{"settlement":[1.2,3.4]},"rules":[{"channel","unit",
           "warning","alarm","direction"}]}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    readings = body.get("readings")
    rules = body.get("rules")
    if not isinstance(readings, dict) or not readings:
        raise ApiError(400, "Field 'readings' wajib berupa objek tidak kosong")
    if not isinstance(rules, list) or not rules:
        raise ApiError(400, "Field 'rules' wajib berupa daftar tidak kosong")
    try:
        parsed = [twin.ThresholdRule(
            channel=str(r["channel"]), unit=str(r["unit"]),
            warning=float(r["warning"]), alarm=float(r["alarm"]),
            direction=str(r.get("direction", "above"))) for r in rules]
        series = {str(k): [float(v) for v in vals] for k, vals in readings.items()}
        return 200, clean(twin.evaluate_readings(series, parsed))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


# ---- drone & point cloud (#21) ----
@route("GET", "api/pointcloud/demo/quality")
def _pc_demo(_p, _q, _b, _body):
    """Kualitas data point cloud CONTOH SINTETIS (kepadatan & klasifikasi)."""
    return 200, clean(pointcloud.cloud_quality(pointcloud.demo_cloud()))


@route("POST", "api/pointcloud/quality")
def _pc_quality(_p, _q, _b, body):
    """Body: {"points":[[x,y,z],...],"classification":[2,...],"min_density":50}."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    pts = body.get("points")
    if not isinstance(pts, list) or not pts:
        raise ApiError(400, "Field 'points' wajib berupa daftar tidak kosong")
    try:
        cloud = pointcloud.CloudPoints(
            tuple(tuple(float(c) for c in p) for p in pts),
            tuple(int(c) for c in body.get("classification", [])))
        return 200, clean(pointcloud.cloud_quality(
            cloud, min_density=float(body.get("min_density", 50.0))))
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/pointcloud/dtm")
def _pc_dtm(_p, _q, _b, body):
    """Grid DTM IDW + volume galian/timbunan terhadap elevasi rencana.

    Body: {"points":[[x,y,z],...],"cell_size":4.0,"reference_z":101.0}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    pts = body.get("points")
    if not isinstance(pts, list) or not pts:
        raise ApiError(400, "Field 'points' wajib berupa daftar tidak kosong")
    if "cell_size" not in body:
        raise ApiError(400, "Field wajib belum ada: cell_size")
    try:
        ref = body.get("reference_z")
        return 200, clean(pointcloud.dtm_grid(
            [tuple(float(c) for c in p) for p in pts],
            cell_size=float(body["cell_size"]),
            power=float(body.get("power", 2.0)),
            neighbours=int(body.get("neighbours", 4)),
            reference_z=float(ref) if ref is not None else None))
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/pointcloud/flight-plan")
def _pc_flight(_p, _q, _b, body):
    """Rencana terbang drone. Body: {"area_width_m","area_length_m","altitude_m",
    "camera_hfov_deg","overlap_percent","sidelap_percent"}."""
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    try:
        return 200, clean(pointcloud.flight_plan(
            area_width_m=float(body["area_width_m"]),
            area_length_m=float(body["area_length_m"]),
            altitude_m=float(body["altitude_m"]),
            camera_hfov_deg=float(body["camera_hfov_deg"]),
            overlap_percent=float(body.get("overlap_percent", 70.0)),
            sidelap_percent=float(body.get("sidelap_percent", 60.0))))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


# ---- kopilot (#27) ----
@route("GET", "api/copilot/demo")
def _copilot_demo(_p, _q, _b, _body):
    """Tinjauan contoh pada model demo: periksa model + tinjau hasil analisis."""
    model = demo_projects.demo_two_story_rc_house()
    from cengine.structural.solver import DirectStiffnessSolver
    result = DirectStiffnessSolver(model).solve_static()
    check = copilot.check_model(model)
    review = copilot.review_analysis(result, drift_limit=0.005)
    return 200, clean({
        "check": check,
        "review": review,
        "suggestions": copilot.suggest_alternatives(
            max_displacement=result.max_displacement, span=4.0),
        "rule": "Kopilot hanya menyarankan; tidak pernah menyatakan struktur aman.",
    })


@route("POST", "api/copilot/review")
def _copilot_review(_p, _q, _b, body):
    """Tinjau model pengguna lalu analisis.

    Body: {"model": {model sesuai /api/analysis/run}, "drift_limit":0.005}
    """
    if not body or not isinstance(body.get("model"), dict):
        raise ApiError(400, "Field 'model' wajib berupa objek model struktur")
    try:
        model = model_from_dict(body["model"])
    except Exception as e:  # noqa: BLE001 - masukan pengguna
        raise ApiError(400, f"Model tidak sah: {e}")
    from cengine.structural.solver import DirectStiffnessSolver
    check = copilot.check_model(model)
    result = DirectStiffnessSolver(model).solve_static()
    limit = body.get("drift_limit")
    review = copilot.review_analysis(
        result, drift_limit=float(limit) if limit is not None else None)
    return 200, clean({"check": check, "review": review,
                       "rule": "Kopilot hanya menyarankan; tidak pernah menyatakan struktur aman."})


# ---- ekspor DXF (#5) ----
@route("GET", "api/cad2d/demo/dxf")
def _cad_dxf_demo(_p, _q, _b, _body):
    """Unduh gambar contoh sebagai berkas DXF R12."""
    text = dxf.to_dxf(cad2d.demo_drawing())
    return 200, RawFile(text, "application/dxf", "gambar-contoh.dxf")


@route("GET", "api/cad2d/demo/dxf/summary")
def _cad_dxf_summary(_p, _q, _b, _body):
    """Rekap isi DXF contoh: jumlah entitas per jenis & layer (tanpa unduh)."""
    return 200, clean(dxf.dxf_summary(dxf.to_dxf(cad2d.demo_drawing())))


# ---- desain seismik (#14 gempa) ----
@route("GET", "api/seismic/spectrum")
def _seismic_spectrum(_p, q, _b, _body):
    """Kurva spektrum respons desain.

    Query: sds, sd1, tl (opsional), points (opsional)
    """
    return 200, clean(seismic.design_spectrum_curve(
        float(q.get("sds", ["1.0"])[0]),
        float(q.get("sd1", ["0.6"])[0]),
        tl=float(q.get("tl", ["4.0"])[0]),
        points=int(q.get("points", ["40"])[0]),
    ))


@route("POST", "api/seismic/base-shear-static")
def _seismic_static(_p, _q, _b, body):
    """Geser dasar statik ekivalen V = Cs·W (Pasal 7.8.1.1)."""
    return 200, _design_result(
        seismic.base_shear_static, body, ["sds", "sd1", "R", "Ie", "W_kN"])


@route("GET", "api/seismic/demo/modal")
def _seismic_modal_demo(_p, q, _b, _body):
    """Partisipasi modal rumah 2 lantai contoh + geser modal.

    Query: sds, sd1, tl, modes
    """
    sds = float(q.get("sds", ["1.0"])[0])
    sd1 = float(q.get("sd1", ["0.6"])[0])
    tl = float(q.get("tl", ["4.0"])[0])
    n_modes = int(q.get("modes", ["6"])[0])

    model = demo_projects.demo_two_story_rc_house()
    solver = DirectStiffnessSolver(model)
    result = solver.solve_modal(num_modes=n_modes)
    cons, _ = solver._constrained()
    free = [i for i in range(solver.N) if i not in set(cons)]
    modes = seismic.modal_participation(
        result.mode_shapes, solver.node_ids, solver.idx, solver.ndof,
        solver.M, free, model.dimension)

    total_mass = modes[0]["total_mass"] if modes else 0.0
    shear = {}
    if total_mass > 0:
        shear["x"] = seismic.modal_base_shear(
            modes=modes, frequencies_hz=result.frequencies_hz,
            total_mass=total_mass, sds=sds, sd1=sd1, tl=tl, direction="x")
        if model.dimension != "2D":
            shear["y"] = seismic.modal_base_shear(
                modes=modes, frequencies_hz=result.frequencies_hz,
                total_mass=total_mass, sds=sds, sd1=sd1, tl=tl, direction="y")

    static = None
    if total_mass > 0:
        static = seismic.base_shear_static(
            sds=sds, sd1=sd1, R=8.0, Ie=1.0, W_kN=total_mass * seismic.G, hn_m=6.0)

    return 200, clean({
        "model": {"id": model.id, "name": model.name, "dimension": model.dimension,
                  "nodes": len(model.nodes), "members": len(model.members)},
        "frequencies_hz": result.frequencies_hz,
        "periods_s": [1.0 / f if f > 0 else None for f in result.frequencies_hz],
        "total_mass": total_mass,
        "modes": modes,
        "modal_base_shear": shear,
        "static_base_shear": static,
        "notes": [
            "Partisipasi modal memakai matriks massa solver, bukan massa nodal lumped. "
            "Mencampur keduanya pernah menghasilkan ΣMeff > 100 %.",
            "Model 2D hanya punya arah horizontal X; arah Y diberi porsi nol dengan keterangan.",
            "Belum ada: spektrum situs MCER, kombinasi 100%/30%, torsi, CQC, riwayat waktu.",
        ],
    })


# ---- impor IFC (#7 BIM) ----
def _ifc_demo_text():
    """Berkas contoh IFC4 sah (dibuat IfcOpenShell 0.9, bukan tulisan tangan)."""
    from cengine.demo_ifc import DEMO_IFC
    return DEMO_IFC


def _ifc_summary(imp):
    """Ringkasan impor — sebutkan satuan agar skala bisa diperiksa pengguna."""
    s = imp.summary()
    return {
        "schema": s["schema"],
        "entity_count": s["entity_count"],
        "length_unit": s["length_unit"],
        "length_scale": s["length_scale"],
        "storeys": [
            {"name": st["name"], "elevation_m": round(float(st["elevation"]), 4)}
            for st in imp.storeys
        ],
        "walls": len(imp.walls),
        "slabs": len(imp.slabs),
        "roofs": len(imp.roofs),
        "openings": len(imp.openings),
        "skipped": s["skipped"],
        "unit_note": ("Geometri IFC dibaca dalam satuan berkas lalu dikonversi ke "
                      "milimeter — satuan internal cengine.bim."),
    }


@route("GET", "api/bim/demo/ifc/summary")
def _ifc_demo_summary(_p, _q, _b, _body):
    """Rekap berkas IFC contoh tanpa mengunduh."""
    try:
        imp = ifc.parse_ifc(_ifc_demo_text())
    except ifc.IfcError as e:
        raise ApiError(500, f"berkas contoh tidak dapat dibaca: {e}")
    return 200, clean(_ifc_summary(imp))


# ---------------------------------------------------------------------------
# Impor desain lantai: DXF → ruang → 3D → BOQ → RAB
# ---------------------------------------------------------------------------
_DESIGN_MAX = 12_000_000


def _dxf_text(body):
    """Ambil teks DXF dari body; tolak yang bukan teks dengan pesan jelas.

    Nama fungsi sengaja BUKAN ``_design_body``: nama itu sudah dipakai helper
    validasi body untuk rute jalan/hidraulika, dan menimpanya membuat 15 rute
    itu gagal dengan ``TypeError`` — kesalahan yang tertangkap tes, tetapi
    tidak akan terlihat sampai rute tersebut dipanggil.
    """
    if not body or not isinstance(body.get("dxf"), str):
        raise ApiError(
            400,
            "Field 'dxf' wajib berisi TEKS berkas DXF. Berkas .dwg tidak "
            "dapat dibaca: buka di AutoCAD/LibreCAD lalu simpan ulang sebagai "
            "DXF ASCII dan kirim isi berkasnya.")
    text = body["dxf"]
    if len(text) > _DESIGN_MAX:
        raise ApiError(413, f"berkas DXF melebihi batas {_DESIGN_MAX // 1_000_000} MB")
    return text


def _design_params(body):
    def _num(key, default=None):
        v = body.get(key)
        if v is None:
            return default
        try:
            return float(v)
        except (TypeError, ValueError):
            raise ApiError(400, f"'{key}' harus bilangan, diberikan {v!r}")

    height = _num("wall_height_mm", 3000.0)
    if height is not None and height <= 0:
        raise ApiError(400, "wall_height_mm harus > 0")
    thickness = _num("wall_thickness_mm")
    if thickness is not None and thickness <= 0:
        raise ApiError(400, "wall_thickness_mm harus > 0")
    pitch = _num("roof_pitch_deg")
    if pitch is not None and not (0 <= pitch < 80):
        raise ApiError(400, "roof_pitch_deg harus 0..80 derajat")
    overhang = _num("roof_overhang_mm", 600.0) or 0.0
    if overhang < 0:
        raise ApiError(400, "roof_overhang_mm tidak boleh negatif")
    roof_kind = str(body.get("roof_kind") or "gable").lower()
    if roof_kind not in ("flat", "gable"):
        raise ApiError(400, "roof_kind harus 'flat' atau 'gable'")
    stair_width = _num("stair_width_mm", 1200.0) or 0.0
    if stair_width <= 0:
        raise ApiError(400, "stair_width_mm harus > 0")
    names = body.get("space_names")
    if names is not None and not isinstance(names, list):
        raise ApiError(400, "space_names harus daftar nama ruang")
    return {
        "level": str(body.get("level") or "Lantai 1"),
        "elevation": _num("elevation", 0.0) or 0.0,
        "units": body.get("units") or None,
        "wall_thickness_mm": thickness,
        "wall_height_mm": height,
        "snap_tolerance_mm": _num("snap_tolerance_mm", 0.5) or 0.0,
        "roof_pitch_deg": pitch,
        "roof_overhang_mm": overhang,
        "roof_kind": roof_kind,
        "stair_width_mm": stair_width,
        "space_names": [str(n) for n in names] if names else None,
    }


def _design_analyse(body):
    text = _dxf_text(body)
    params = _design_params(body)
    try:
        imp, model = design_import.analyse_dxf(text, **params)
    except design_import.UnitsMissing as e:
        # 400 dengan petunjuk: pengguna tidak boleh buntu hanya karena
        # berkasnya tidak menyimpan satuan. Usulan TIDAK diterapkan di sini —
        # klien yang menampilkannya, pengguna yang memilih.
        err = ApiError(400, f"DXF tidak dapat dibaca: {e}")
        err.hint = e.hint
        raise err
    except design_import.ImportError_ as e:
        raise ApiError(400, f"DXF tidak dapat dibaca: {e}")
    except Exception as e:  # noqa: BLE001 - masukan pengguna
        raise ApiError(400, f"DXF tidak sah: {e}")
    return imp, model


# ---------------------------------------------------------------------------
# Unggah berkas desain biner (DWG) — jalur untuk berkas besar
# ---------------------------------------------------------------------------
_DESIGN_UPLOAD_MAX = 24_000_000        # batas isi mentah (base64 lebih besar)


def _design_signature(raw: bytes) -> str:
    """Tentukan format dari ISI berkas, bukan dari nama.

    Ekstensi berbohong: DWG bernama .dxf dan DXF bernama .dwg adalah kesalahan
    yang umum. Yang menentukan adalah header biner/teksnya.
    """
    if raw[:6] == b"AC1015" or raw[:6] == b"AC1018" or raw[:6] == b"AC1021" \
            or raw[:6] == b"AC1024" or raw[:6] == b"AC1027" or raw[:6] == b"AC1032" \
            or raw[:4] == b"AC10":
        return "dwg"
    head = raw[:2048].lstrip()
    if head.startswith(b"0") and b"SECTION" in raw[:4096]:
        return "dxf"
    if b"\x00" in raw[:1024]:
        return "biner-tak-dikenal"
    return "tak-dikenal"


@route("POST", "api/design/upload")
def _design_upload(_p, _q, _b, body):
    """Simpan berkas desain (DWG) di Storage; kembalikan kunci objek + tautan.

    Berkas biner tidak dapat dikirim sebagai teks seperti DXF. Body:
    ``{"name": "denah.dwg", "content_base64": "...", "units": "mm"?}``.
    Untuk berkas kecil, rute /api/design/dwg/* cukup memakai base64 langsung;
    rute ini untuk berkas besar supaya tidak menembus batas body JSON.
    """
    _need_identity(_b)
    _need_store()
    if not body or not isinstance(body.get("content_base64"), str):
        raise ApiError(400, "Field 'content_base64' wajib berisi isi berkas "
                            "dalam base64")
    name = str(body.get("name") or "berkas.dwg")
    try:
        raw = base64.b64decode(body["content_base64"], validate=True)
    except Exception:
        raise ApiError(400, "content_base64 bukan base64 yang sah")
    if not raw:
        raise ApiError(400, "berkas kosong")
    if len(raw) > _DESIGN_UPLOAD_MAX:
        raise ApiError(413, f"berkas melebihi {_DESIGN_UPLOAD_MAX // 1_000_000} MB")

    fmt = _design_signature(raw)
    if fmt == "biner-tak-dikenal":
        raise ApiError(400, "berkas biner tidak dikenali. DWG yang sah diawali "
                            "'AC10xx'; bila ini DWG dari versi sangat baru, "
                            "simpan ulang sebagai DXF.")

    import hashlib

    digest = hashlib.sha256(raw).hexdigest()
    suffix = "dwg" if fmt == "dwg" else ("dxf" if fmt == "dxf" else "bin")
    path = store.design_upload_path(_b.get("X-Organization-Id") or "anon",
                                    name, digest, suffix)
    try:
        meta = store.storage_put(path, raw,
                                 "application/acad" if fmt == "dwg" else "application/dxf")
    except RuntimeError as e:
        raise ApiError(503, f"penyimpanan berkas tidak tersedia: {e}")
    url = store.storage_signed_url(path, 600)
    return 201, clean({
        "ok": True, "path": path, "bytes": len(raw), "format": fmt,
        "sha256": digest, "download_url": url,
        "note": ("Tautan unduhan berlaku 10 menit. Berkas disimpan privat per "
                 "organisasi."),
    })


@route("GET", "api/design/storage")
def _design_storage(_p, _q, _b, _body):
    """Status Storage desain; dipakai layar untuk memilih jalur unggah."""
    return 200, clean({"ok": True, **store.storage_info(),
                       "batas_mb": _DESIGN_UPLOAD_MAX // 1_000_000})


@route("GET", "api/design/dxf/sample")
def _design_sample(_p, _q, _b, _body):
    """Contoh DXF 3 ruang (SINTETIS) untuk mencoba alur impor tanpa CAD."""
    return 200, RawFile(design_import.sample_dxf(), "application/dxf",
                        "contoh-denah-3-ruang.dxf")


@route("POST", "api/design/dxf/analyse")
def _design_analyse_route(_p, _q, _b, body):
    """Baca denah: ruang, dinding, satuan terbaca, dan apa yang belum terhitung."""
    imp, model = _design_analyse(body)
    boq = design_import.quantity_to_boq(imp)
    return 200, clean({
        "ok": True,
        "units": {"name": imp.units.name, "per_mm": imp.units.factor,
                  "source": imp.units.source, "raw": imp.units.raw_insunits},
        "spaces": [{"name": s.name, "named": s.named, "area_m2": s.area_m2,
                    "perimeter_m": s.perimeter_m, "centroid_m": s.centroid_m,
                    "vertex_count": len(s.polygon_mm)} for s in imp.spaces],
        "walls": imp.stats["walls_with_thickness"],
        "walls_without_thickness": imp.unresolved,
        "thickness_hint_mm": imp.thickness_hint_mm,
        "open_chains": imp.open_chains,
        "skipped_entities": imp.skipped_entities,
        "openings": imp.openings,
        "openings_unplaced": imp.openings_unplaced,
        "roof": imp.roof,
        "stair": imp.stair,
        "rebar": imp.rebar,
        "rebar_spec": imp.rebar_spec,
        "stats": imp.stats,
        "boq": boq,
        "note": ("Angka berasal dari geometri DXF. Dinding tanpa ketebalan "
                 "TIDAK dihitung dan muncul di walls_without_thickness. "
                 "Bukaan dipotong hanya bila ukurannya terukur; atap hanya "
                 "bila roof_pitch_deg dikirim; besi hanya bila denah menulis "
                 "notasi tulangan."),
    })


@route("POST", "api/design/dxf/model3d")
def _design_model3d_route(_p, _q, _b, body):
    """Geometri untuk viewport 3D: dinding, lantai, batas kamera."""
    imp, model = _design_analyse(body)
    return 200, clean({"ok": True, **design_import.model_3d(imp, model)})


@route("POST", "api/design/dxf/boq")
def _design_boq_route(_p, _q, _b, body):
    imp, _model = _design_analyse(body)
    return 200, clean({"ok": True, **design_import.quantity_to_boq(imp)})


@route("POST", "api/design/dxf/rab")
def _design_rab_route(_p, _q, _b, body):
    """BOQ → RAB memakai master harga dan AHSP yang DIKIRIM pengguna.

    Harga tidak pernah dikarang di server: tanpa `master`/`items`, jawabannya
    400 yang menyebutkan apa yang kurang.
    """
    imp, _model = _design_analyse(body)
    if not isinstance(body.get("master"), dict):
        raise ApiError(400, "Field 'master' wajib: harga bahan/upah/alat "
                            "milik pengguna. Server tidak mengarang harga.")
    if not isinstance(body.get("items"), list) or not body["items"]:
        raise ApiError(400, "Field 'items' wajib: daftar AHSP (koefisien) "
                            "yang akan dipakai menghitung volume.")
    try:
        master = ahsp.PriceMaster.from_dict(body["master"])
        items = [ahsp.AhspItem.from_dict(it) for it in body["items"]]
    except (ahsp.PriceError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"master/AHSP tidak sah: {e}")
    mapping = body.get("mapping")
    if mapping is not None and not isinstance(mapping, dict):
        raise ApiError(400, "Field 'mapping' harus objek {kode BOQ: kode AHSP}")
    try:
        out = design_import.rab_from_import(
            imp, items=items, master=master,
            overhead_pct=float(body.get("overhead_pct") or 0.0),
            ppn_pct=float(body.get("ppn_pct") or 0.0),
            slab_thickness_m=float(body.get("slab_thickness_m") or 0.12),
            mapping={str(k): str(v) for k, v in (mapping or {}).items()})
    except (ahsp.PriceError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"RAB tidak dapat dihitung: {e}")
    return 200, clean({"ok": True, **out})


@route("POST", "api/bim/import/ifc")
def _ifc_import(_p, _q, _b, body):
    """Impor IFC dari teks STEP.

    Body: {"ifc": "<isi berkas IFC>", "include": ["summary","takeoff","plan"]}
    Berkas dikirim sebagai teks (IFC adalah STEP ASCII), maksimum 8 MB.
    """
    if not body or not isinstance(body.get("ifc"), str):
        raise ApiError(400, "Field 'ifc' wajib berisi teks berkas IFC")
    text = body["ifc"]
    if len(text) > 8_000_000:
        raise ApiError(413, "berkas IFC melebihi batas 8 MB")
    try:
        imp = ifc.parse_ifc(text)
        model = ifc.ifc_model_to_building(imp, name=str(body.get("name") or "Impor IFC"))
    except ifc.IfcError as e:
        raise ApiError(400, f"IFC tidak dapat dibaca: {e}")
    except Exception as e:  # noqa: BLE001 - masukan pengguna
        raise ApiError(400, f"IFC tidak sah: {e}")

    include = body.get("include") or ["summary"]
    if not isinstance(include, list):
        raise ApiError(400, "Field 'include' harus berupa daftar")
    out = {"ok": True}
    if "summary" in include:
        out["import"] = _ifc_summary(imp)
    if "takeoff" in include:
        out["takeoff"] = bim.quantity_takeoff(model)
    if "plan" in include:
        level = body.get("level") or next(iter(model.levels))
        out["level"] = level
        out["plan"] = bim.storey_plan(model, str(level))
    if "clash" in include:
        out["clash"] = bim.clash_report(model)
    out["note"] = ("Impor IFC menghitung dari geometri swept solid; bukaan tanpa "
                   "void dihitung dari filler dan ditandai sumbernya.")
    return 200, clean(out)


# ---- rekayasa AR: registrasi & penempatan lapangan (#22) ----
@route("GET", "api/ar/demo/registration")
def _ar_demo(_p, _q, _b, _body):
    """Registrasi CONTOH SINTETIS: denah 8000x6000 mm -> lapangan."""
    return 200, clean(ar.register_plane(ar.demo_control_points()))


@route("POST", "api/ar/register")
def _ar_register(_p, _q, _b, body):
    """Hitung homografi lokal -> global dari titik kontrol pengguna.

    Body: {"control_points":[{"name","local":[x,y],"global":[E,N]}],...}
    """
    if not body:
        raise ApiError(400, "Body JSON wajib diisi")
    cps = body.get("control_points")
    if not isinstance(cps, list) or not cps:
        raise ApiError(400, "Field 'control_points' wajib berupa daftar tidak kosong")
    try:
        points = [ar.ControlPoint(
            name=str(c["name"]),
            local=tuple(float(v) for v in c["local"]),
            global_=tuple(float(v) for v in c["global"])) for c in cps]
        return 200, clean(ar.register_plane(points))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/ar/to-global")
def _ar_to_global(_p, _q, _b, body):
    """Konversi titik lokal -> global. Body: {"registration":{...},"points":[[x,y],...]}."""
    if not body or not isinstance(body.get("registration"), dict):
        raise ApiError(400, "Field 'registration' wajib berupa objek registrasi")
    pts = body.get("points")
    if not isinstance(pts, list) or not pts:
        raise ApiError(400, "Field 'points' wajib berupa daftar tidak kosong")
    try:
        return 200, clean({"points": ar.to_global(
            body["registration"], [tuple(float(v) for v in p) for p in pts])})
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/ar/to-local")
def _ar_to_local(_p, _q, _b, body):
    """Konversi titik global -> lokal (invers homografi)."""
    if not body or not isinstance(body.get("registration"), dict):
        raise ApiError(400, "Field 'registration' wajib berupa objek registrasi")
    pts = body.get("points")
    if not isinstance(pts, list) or not pts:
        raise ApiError(400, "Field 'points' wajib berupa daftar tidak kosong")
    try:
        return 200, clean({"points": ar.to_local(
            body["registration"], [tuple(float(v) for v in p) for p in pts])})
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/ar/stakeout")
def _ar_stakeout(_p, _q, _b, body):
    """Daftar titik untuk ditandai, opsional jarak & azimut dari alat.

    Body: {"registration":{...},"points":[{"label","local":[x,y]}],
           "station":[E,N]}
    """
    if not body or not isinstance(body.get("registration"), dict):
        raise ApiError(400, "Field 'registration' wajib berupa objek registrasi")
    pts = body.get("points")
    if not isinstance(pts, list) or not pts:
        raise ApiError(400, "Field 'points' wajib berupa daftar tidak kosong")
    station = body.get("station")
    try:
        fp = [ar.FieldPoint(label=str(p["label"]),
                            local=tuple(float(v) for v in p["local"])) for p in pts]
        st = tuple(float(v) for v in station) if isinstance(station, list) else None
        return 200, clean(ar.stakeout(body["registration"], fp, station=st))
    except KeyError as e:
        raise ApiError(400, f"Field wajib belum ada: {e.args[0]}")
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


@route("POST", "api/ar/check")
def _ar_check(_p, _q, _b, body):
    """Cek penempatan terukur terhadap rencana.

    Body: {"planned":{...hasil stakeout...},"measured":[[E,N],...],
           "tolerance_m":0.02}
    """
    if not body or not isinstance(body.get("planned"), dict):
        raise ApiError(400, "Field 'planned' wajib berupa objek hasil stakeout")
    measured = body.get("measured")
    if not isinstance(measured, list) or not measured:
        raise ApiError(400, "Field 'measured' wajib berupa daftar tidak kosong")
    try:
        return 200, clean(ar.check_stakeout(
            body["planned"], [tuple(float(v) for v in m) for m in measured],
            tolerance_m=float(body.get("tolerance_m", 0.02))))
    except (TypeError, ValueError) as e:
        raise ApiError(400, str(e))


# ---- manajemen proyek perusahaan (EPM) ----


IDENTITY_HEADERS = ("x-user-id", "x-organization-id", "x-role")


def _identity_headers_present(headers) -> bool:
    """True bila klien MENGIRIM header identitas (walau tidak lengkap).

    Ini membedakan "mode demonstrasi tanpa identitas" dari "klien mencoba
    login tetapi headernya salah". Yang kedua harus 401, bukan diperlakukan
    sebagai anonim yang boleh menulis.
    """
    if not headers:
        return False
    lowered = {str(k).lower() for k, _ in headers.items()}
    return any(h in lowered for h in IDENTITY_HEADERS)


def _principal(headers):
    """Identitas dari header; None berarti anonim."""
    return rbac.principal_from_headers(headers or {})


def _authorize(headers, permission, *, entity="proyek", entity_id=None, action=None):
    """Tegakkan izin dan tulis jejak audit untuk percobaan yang ditolak.

    Penolakan tetap dicatat: percobaan akses yang gagal justru informasi
    keamanan yang paling berguna.
    """
    principal = _principal(headers)
    try:
        rbac.require(principal, permission)
    except rbac.Forbidden as e:
        _audit(principal, action or f"{permission}:ditolak", entity, entity_id,
               f"ditolak: {e}")
        raise ApiError(403, str(e))
    return principal


def _guard_project(headers, permission, pid):
    """Pastikan pelaku boleh menyentuh proyek `pid`. Mengembalikan principal.

    Dipakai oleh baca, ubah, versi baru, dan hapus. Bila identitas tidak
    dikirim, mode demonstrasi dipertahankan (kembalian None). Bila identitas
    dikirim tetapi tidak sah -> 401. Bila proyek milik organisasi lain -> 403,
    BUKAN 404: menyembunyikan keberadaan proyek akan membuat pengguna
    mengira datanya hilang, padahal ia hanya tidak berhak.
    """
    principal = _principal(headers)
    if _identity_headers_present(headers) and principal is None:
        raise ApiError(401, "Header identitas tidak sah")
    if principal is None:
        return None

    # Izin diperiksa SEBELUM menyentuh penyimpanan: penolakan 403 tidak boleh
    # tertutup 503 ketika basis data belum dikonfigurasi.
    rbac.require(principal, permission)
    _need_store()
    row = store.get_project(pid)
    if row is None:
        raise ApiError(404, "Proyek tidak ditemukan")
    row_org = row.get("organization_id")
    if row_org and row_org != principal.organization_id:
        _audit(principal, f"{permission}:ditolak", "proyek", pid,
               f"organisasi {row_org} bukan {principal.organization_id}")
        raise ApiError(403, "Proyek milik organisasi lain")
    return principal


def _audit(principal, action, entity, entity_id=None, detail=None):
    """Tulis satu entri audit. Kegagalan audit tidak menggagalkan operasi."""
    if hasattr(store, "write_audit"):
        row = rbac.audit_event(principal, action, entity, entity_id, detail).as_row()
        store.write_audit([row])
    return True


@route("GET", "api/epm/roles")
def _epm_roles(_p, _q, _b, _body):
    """Daftar peran dan izin yang dikenal — untuk ditampilkan di UI."""
    return 200, {
        "roles": [
            {"role": role, "permissions": rbac.permissions_for(role)}
            for role in ("viewer", "engineer", "admin", "owner")
        ],
        "permissions": sorted(rbac.PERMISSIONS),
        "notes": [
            "Deny by default: izin di luar daftar ini selalu ditolak.",
            "Identitas dikirim lewat header X-User-Id, X-Organization-Id, X-Role.",
            "Admin tidak dapat mengubah organisasi; hanya owner.",
        ],
    }


@route("GET", "api/epm/whoami")
def _epm_whoami(_p, _q, headers, _body):
    """Identitas pelaku menurut header, beserta izin efektifnya."""
    principal = _principal(headers)
    if principal is None:
        raise ApiError(401, "Identitas tidak lengkap: kirim X-User-Id, X-Organization-Id, dan X-Role yang sah")
    return 200, {
        "principal": principal.as_dict(),
        "permissions": sorted(principal.permissions()),
    }


@route("GET", "api/epm/identity")
def _epm_identity(_p, _q, headers, _body):
    """Identitas pelaku DAN tingkat kepercayaannya.

    Berbeda dari `/api/epm/whoami` yang hanya menyebut peran, rute ini
    menyatakan apakah identitas itu benar-benar terverifikasi. Header tanpa
    token dilaporkan `verified: false` supaya layar tidak menampilkan jaminan
    keamanan yang tidak ada.
    """
    return 200, epm.identity_trust(headers).as_dict()


@route("GET", "api/epm/members")
@_forbidden_to_api_error
def _epm_members(_p, _q, headers, _body):
    """Anggota organisasi pelaku. Perlu izin anggota:read.

    Penyimpanan anggota belum ada di basis data; rute ini menyatakan itu
    secara eksplisit alih-alih mengembalikan daftar kosong yang tampak sah.
    """
    principal = _authorize(headers, "anggota:read", entity="anggota")
    return 200, {
        "organization_id": principal.organization_id,
        "members": [],
        "storage": "belum-tersedia",
        "notes": [
            "Tabel anggota organisasi belum ada di basis data; daftar ini "
            "kosong karena belum tersimpan, bukan karena organisasinya kosong.",
            "Tambahkan anggota lewat /api/epm/members saat penyimpanan siap; "
            "validasinya sudah tersedia (cengine.epm.validate_member_input).",
        ],
    }


@route("POST", "api/epm/members")
@_forbidden_to_api_error
def _epm_member_add(_p, _q, headers, body):
    """Validasi penambahan anggota. Gagal 503 selama penyimpanan belum ada.

    Yang TIDAK dilakukan: menerima masukan lalu berpura-pura menyimpannya.
    Validasi tetap dijalankan lebih dulu sehingga pengguna melihat kesalahan
    masukannya, bukan pesan penyimpanan yang menutupinya.
    """
    principal = _authorize(headers, "anggota:write", entity="anggota", action="anggota:create")
    body = body or {}
    try:
        clean_member = epm.validate_member_input(
            user_id=body.get("user_id", ""),
            role=body.get("role", ""),
            organization_id=principal.organization_id,
            existing=[m for m in (body.get("existing") or []) if isinstance(m, str)],
        )
    except ValueError as e:
        raise ApiError(400, str(e))
    raise ApiError(
        503,
        f"Anggota {clean_member['user_id']} lolos validasi, tetapi penyimpanan "
        "anggota belum ada di basis data. Tidak ada yang disimpan.",
    )


@route("GET", "api/epm/tenant-audit")
@_forbidden_to_api_error
def _epm_tenant_audit(_p, q, headers, _body):
    """Periksa daftar entitas terhadap organisasi pelaku (perlu audit:read)."""
    principal = _authorize(headers, "audit:read", entity="audit")
    pid = (q.get("project_id", [""])[0] or "").strip()
    rows = []
    if pid:
        try:
            row = store.get_project(pid)
        except RuntimeError as e:
            raise ApiError(503, str(e))
        if row is not None:
            rows = [row]
    try:
        return 200, clean(epm.tenant_audit(rows, principal.organization_id))
    except ValueError as e:
        raise ApiError(400, str(e))


@route("GET", "api/epm/audit")
@_forbidden_to_api_error
def _epm_audit(_p, q, headers, _body):
    """Jejak audit organisasi pelaku. Perlu izin audit:read."""
    principal = _authorize(headers, "audit:read", entity="audit")
    limit = int((q.get("limit", ["100"])[0]) or 100)
    try:
        rows = store.list_audit(principal.organization_id, limit)
    except RuntimeError as e:
        raise ApiError(503, str(e))
    return 200, clean(rows)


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


@route("GET", "api/survey/demo/boundary")
def _survey_demo_boundary(_p, q, _b, _body):
    """Batas lahan contoh — agar rute dapat diverifikasi di produksi tanpa POST."""
    w = float(q.get("width", ["30"])[0])
    d = float(q.get("depth", ["24"])[0])
    poly = [(0.0, 0.0), (w, 0.0), (w, d), (0.0, d)]
    return 200, clean({
        **terrain.boundary_area_and_perimeter(poly),
        "point_count": 4,
        "z_stats": None,
        "notes": [
            "Persegi contoh: luas harus w x d, keliling 2(w+d).",
            "Koordinat bidang datar lokal; tanpa proyeksi peta.",
        ],
    })


@route("POST", "api/survey/boundary")
def _survey_boundary(_p, _q, _b, body):
    """Luas & keliling batas lahan (shoelace) + statistik elevasi titik ukur."""
    try:
        polygon = [(float(x), float(y)) for x, y in body["polygon"]]
    except (KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"polygon harus daftar [x, y]: {e}")
    if len(polygon) < 3:
        raise ApiError(400, "batas lahan butuh minimal 3 titik")
    geom = terrain.boundary_area_and_perimeter(polygon)

    zs = [float(v) for v in (body.get("z") or [])]
    z_stats = None
    if zs:
        z_stats = {
            "n": len(zs),
            "min": min(zs),
            "max": max(zs),
            "mean": sum(zs) / len(zs),
            "range": max(zs) - min(zs),
        }
    return 200, clean({
        **geom,
        "z_stats": z_stats,
        "point_count": len(polygon),
        "notes": [
            "Koordinat diperlakukan sebagai bidang datar lokal; tanpa proyeksi peta.",
            "Luas memakai rumus shoelace pada poligon tertutup.",
        ],
    })


@route("GET", "api/terrain/demo/dtm")
def _terrain_demo_dtm(_p, q, _b, _body):
    """DTM contoh (bukit deterministik) — dapat diverifikasi tanpa POST."""
    n = int(q.get("n", ["7"])[0])
    dx = float(q.get("dx", ["10"])[0])
    levels = int(q.get("levels", ["4"])[0])
    z = [[round(40 + 6 * math.sin(i / 2.6) * math.cos(j / 3.1) + 0.35 * i, 3)
          for j in range(n)] for i in range(n)]
    grid = terrain.GridSurface(x0=0.0, y0=0.0, dx=dx, dy=dx,
                               z=np.array(z, dtype=float))
    stats = grid.elevation_stats()
    span = stats["max"] - stats["min"]
    out = []
    if span > 0 and 2 <= levels <= 40:
        for k in range(1, levels + 1):
            lv = stats["min"] + span * k / (levels + 1)
            segs = grid.contour(lv)
            out.append({"level": lv, "count": len(segs),
                        "segments": [list(sg) for sg in segs]})
    slope = grid.slope_deg()
    return 200, clean({
        "nx": grid.nx, "ny": grid.ny, "dx": grid.dx, "dy": grid.dy,
        "stats": stats, "levels": out,
        "slope": {"max_deg": float(slope.max()), "mean_deg": float(slope.mean()),
                  "grid": slope.tolist()},
        "notes": ["Demo sintetis: bukit deterministik, bukan survei nyata.",
                  "Kontur marching squares; kemiringan gradien terpusat."],
    })


@route("POST", "api/terrain/dtm")
def _terrain_dtm(_p, _q, _b, body):
    """DTM: statistik, kontur berlapis, dan peta kemiringan dari satu grid."""
    try:
        grid = terrain.GridSurface.from_dict(body["grid"])
    except Exception as e:
        raise ApiError(400, f"Grid tidak valid: {e}")
    n_levels = int(body.get("levels", 6) or 6)
    if n_levels < 2 or n_levels > 40:
        raise ApiError(400, "levels harus antara 2 dan 40")

    stats = grid.elevation_stats()
    lo, hi = stats["min"], stats["max"]
    span = hi - lo
    levels = []
    if span > 0:
        for k in range(1, n_levels + 1):
            lv = lo + span * k / (n_levels + 1)
            segs = grid.contour(lv)
            levels.append({
                "level": lv,
                "count": len(segs),
                "segments": [list(s) for s in segs],
            })

    slope = grid.slope_deg()
    return 200, clean({
        "nx": grid.nx, "ny": grid.ny, "dx": grid.dx, "dy": grid.dy,
        "stats": stats,
        "levels": levels,
        "slope": {
            "max_deg": float(slope.max()),
            "mean_deg": float(slope.mean()),
            "grid": slope.tolist(),
        },
        "notes": [
            "Kontur memakai marching squares pada grid teratur.",
            "Kemiringan memakai gradien terpusat; tepi grid kurang akurat.",
            "TIN tak teratur, impor LAS/LAZ, dan profil memanjang belum ada.",
        ],
    })


@route("POST", "api/terrain/contour")
def _contour(_p, _q, _b, body):
    grid = terrain.GridSurface.from_dict(body["grid"])
    level = float(body.get("level", 0.0))
    segs = grid.contour(level)
    return 200, {"level": level, "segments": [list(s) for s in segs], "count": len(segs)}


# ---- master data harga ber-versi (#29) ----

def _need_identity(headers):
    """Master harga adalah aset organisasi: tanpa identitas sah, tidak ada."""
    if not _identity_headers_present(headers):
        raise ApiError(401, "Master data harga butuh identitas organisasi "
                            "(X-User-Id, X-Organization-Id, X-Role)")
    principal = _principal(headers)
    if principal is None:
        raise ApiError(401, "Header identitas tidak sah")
    return principal


@route("GET", "api/price/versions")
def _price_versions(_p, _q, headers, _body):
    """Riwayat versi master harga organisasi pelaku.

    Penyaringan tenant dilakukan di sisi penyimpanan (query), bukan di klien.
    """
    _need_identity(headers)
    principal = _authorize(headers, "harga:read", entity="harga")
    _need_store()
    rows = store.list_price_versions(principal.organization_id)
    return 200, {"organization_id": principal.organization_id,
                 "versions": rows, "count": len(rows)}


# CATATAN URUTAN: rute statis HARUS didaftarkan sebelum rute berparameter.
# `api/price/versions/{version}` cocok untuk segmen apa pun, termasuk "diff"
# dan "summary". Ketika urutannya terbalik, /versions/diff ditangani sebagai
# "versi bernama diff" dan membalas "nomor versi harus bilangan bulat" —
# pesan yang menyesatkan, karena rutenya tidak pernah tercapai.

@route("GET", "api/price/versions/diff")
def _price_versions_diff(_p, q, headers, _body):
    """Bandingkan dua versi tersimpan: apa yang berubah dan berapa harganya."""
    _need_identity(headers)
    principal = _authorize(headers, "harga:read", entity="harga")
    # Validasi masukan SEBELUM memeriksa penyimpanan: parameter yang salah
    # adalah kesalahan pengguna (400), bukan konfigurasi server (503).
    raw_from = (q.get("from") or [""])[0].strip()
    raw_to = (q.get("to") or [""])[0].strip()
    if not raw_from or not raw_to:
        raise ApiError(400, "from dan to wajib diisi (nomor versi)")
    try:
        a, b = int(raw_from), int(raw_to)
    except ValueError:
        raise ApiError(400, f"from/to harus bilangan bulat (diberikan '{raw_from}', '{raw_to}')")
    if a < 1 or b < 1:
        raise ApiError(400, "nomor versi dimulai dari 1")
    _need_store()
    rom = store.get_price_version(principal.organization_id, a)
    to = store.get_price_version(principal.organization_id, b)
    if rom is None or to is None:
        raise ApiError(404, "salah satu versi tidak ditemukan")
    try:
        ma = ahsp.PriceMaster.from_dict(rom["master"])
        mb = ahsp.PriceMaster.from_dict(to["master"])
    except ahsp.PriceError as e:
        raise ApiError(500, f"data versi tersimpan tidak sah: {e}")
    changes = price_history.diff_masters(ma, mb)
    return 200, {"from": a, "to": b,
                 "changes": [c.as_dict() for c in changes],
                 "count": len(changes)}


@route("GET", "api/price/versions/summary")
def _price_versions_summary(_p, _q, headers, _body):
    """Ringkasan riwayat: jumlah versi, perubahan terbesar pada harga."""
    _need_identity(headers)
    principal = _authorize(headers, "harga:read", entity="harga")
    _need_store()
    rows = store.list_price_versions(principal.organization_id)
    versions = [price_history.PriceVersion(
        int(r["version"]), r.get("created_at") or "", r.get("created_by") or "",
        r.get("note") or "", ahsp.PriceMaster(), changes=r.get("changes") or [])
        for r in rows]
    return 200, price_history.summarize_history(versions)


@route("GET", "api/price/versions/{version}")
def _price_version(p, _q, headers, _body):
    _need_identity(headers)
    principal = _authorize(headers, "harga:read", entity="harga")
    try:
        v = int(p["version"])
    except ValueError:
        raise ApiError(400, "nomor versi harus bilangan bulat")
    _need_store()
    row = store.get_price_version(principal.organization_id, v)
    if row is None:
        raise ApiError(404, f"Versi {v} tidak ada untuk organisasi ini")
    return 200, row


@route("POST", "api/price/versions")
def _price_version_create(_p, _q, headers, body):
    """Simpan versi master baru. Menolak versi tanpa perubahan nyata."""
    _need_identity(headers)
    principal = _authorize(headers, "harga:write", entity="harga")
    _need_store()

    if not body or body.get("master") is None:
        raise ApiError(400, "body harus memuat 'master'")
    try:
        master = ahsp.PriceMaster.from_dict(body["master"])
    except ahsp.PriceError as e:
        raise ApiError(400, str(e))

    history: list = []
    latest = store.latest_price_version(principal.organization_id)
    if latest is not None:
        prev_master = ahsp.PriceMaster.from_dict(latest.get("master") or {})
        history = [price_history.PriceVersion(
            int(latest["version"]), latest.get("created_at") or "",
            latest.get("created_by") or "sistem", latest.get("note") or "",
            prev_master)]
        parent_id = latest.get("id")
    else:
        parent_id = None

    try:
        ver = price_history.next_version(
            history, master, principal.user_id, store._now(),
            str(body.get("note") or ""))
    except price_history.VersionError as e:
        raise ApiError(400, str(e))

    saved = store.create_price_version(
        principal.organization_id, ver.version, principal.user_id, ver.note,
        master.as_dict(), [c.as_dict() for c in ver.changes], parent_id)
    _audit(principal, "harga:versi-baru", "harga", str(ver.version),
           f"{len(ver.changes)} perubahan")
    return 201, {**saved, "change_count": len(ver.changes)}


# ---- proyek (Supabase) ----
def _need_store():
    if not use_supabase():
        raise ApiError(
            503,
            "Penyimpanan proyek belum dikonfigurasi pada deployment ini. "
            "Set SUPABASE_URL dan SUPABASE_ANON_KEY di Vercel.",
        )


@route("GET", "api/projects")
@_forbidden_to_api_error
def _projects(_p, q, headers, _body):
    """Daftar proyek. Bila identitas dikirim, cakupannya dibatasi organisasi.

    Regresi yang ditutup di sini: sebelumnya `owner` diambil bulat-bulat dari
    query string tanpa pemeriksaan. Siapa pun yang mengetahui nama owner lain
    dapat membaca proyeknya. Kini:

    * dengan identitas sah -> hanya proyek organisasi pelaku (`owner` diabaikan);
    * tanpa identitas -> mode demonstrasi tetap jalan (owner=demo), dan
      `owner` boleh dipilih; ini akses publik yang disengaja pada data demo;
    * header identitas yang tidak sah -> 401, bukan turun ke mode demo.
    """
    principal = _principal(headers)
    if _identity_headers_present(headers) and principal is None:
        raise ApiError(401, "Header identitas tidak sah")

    if principal is not None:
        rbac.require(principal, "proyek:read")
        _need_store()
        rows = store.list_projects_for_org(principal.organization_id)
        return 200, rows

    _need_store()
    owner = (q.get("owner", ["demo"])[0]) or "demo"
    return 200, store.list_projects(owner)


@route("POST", "api/projects")
@_forbidden_to_api_error
def _project_create(_p, _q, headers, body):
    """Buat proyek. Bila identitas dikirim, izin DAN tenant ditegakkan.

    Tanpa header identitas, perilaku lama (mode demonstrasi `owner=demo`)
    dipertahankan — tetapi header yang ADA namun tidak sah tidak pernah
    diperlakukan sebagai pengguna anonim yang boleh menulis.
    """
    if not body or not body.get("name") or body.get("data") is None:
        raise ApiError(400, "name dan data wajib diisi")

    raw_identity = bool(_identity_headers_present(headers))
    principal = _principal(headers)
    if raw_identity and principal is None:
        raise ApiError(401, "Header identitas tidak sah: periksa X-User-Id, "
                            "X-Organization-Id, dan X-Role")
    if principal is not None:
        principal = _authorize(headers, "proyek:write", action="proyek:create")
        owner = principal.user_id
        org = principal.organization_id
        requested_org = (body.get("organization_id") or "").strip()
        if requested_org and requested_org != org:
            raise ApiError(403, "organization_id tidak boleh berbeda dari organisasi pelaku")
    else:
        owner = body.get("owner", "demo")
        org = (body.get("organization_id") or "demo").strip() or "demo"

    # Ketersediaan penyimpanan diperiksa SETELAH otorisasi: kegagalan
    # konfigurasi tidak boleh menyamarkan penolakan 403/401.
    _need_store()
    row = store.create_project(
        body["name"], body["data"],
        dimension=body.get("dimension", "2D"), owner=owner,
        organization_id=org,
    )
    _audit(principal, "proyek:create", "proyek", row.get("id"),
           f"dibuat oleh {owner} di {org}")
    return 200, row


@route("GET", "api/projects/{pid}")
@_forbidden_to_api_error
def _project_get(p, _q, headers, _body):
    _guard_project(headers, "proyek:read", p["pid"])
    _need_store()
    row = store.get_project(p["pid"])
    if row is None:
        raise ApiError(404, "Proyek tidak ditemukan")
    return 200, row


@route("GET", "api/projects/{pid}/versions")
@_forbidden_to_api_error
def _project_versions(p, q, headers, _body):
    """Riwayat versi satu proyek, terbaru terakhir.

    Sebelum rute ini ada, versi hanya bisa DITULIS. Riwayat yang tidak dapat
    dibaca bukan riwayat — pengguna tidak bisa kembali ke versi lama.
    """
    _guard_project(headers, "proyek:read", p["pid"])
    _need_store()
    limit = int((q.get("limit", ["50"])[0]) or 50)
    if not hasattr(store, "list_versions"):
        raise ApiError(501, "Penyimpanan ini tidak menyediakan riwayat versi")
    try:
        return 200, clean(store.list_versions(p["pid"], limit))
    except RuntimeError as e:
        raise ApiError(503, str(e))


@route("PUT", "api/projects/{pid}")
@_forbidden_to_api_error
def _project_update(p, _q, headers, body):
    principal = _guard_project(headers, "proyek:write", p["pid"])
    _need_store()
    row = store.update_project(p["pid"], (body or {}).get("name"), (body or {}).get("data"))
    if row is None:
        raise ApiError(404, "Proyek tidak ditemukan")
    _audit(principal, "proyek:update", "proyek", p["pid"])
    return 200, row


@route("POST", "api/projects/{pid}/version")
@_forbidden_to_api_error
def _project_version(p, _q, headers, body):
    principal = _guard_project(headers, "proyek:version", p["pid"])
    _need_store()
    row = store.save_version(
        p["pid"], (body or {}).get("name", ""), (body or {}).get("data"),
        dimension=(body or {}).get("dimension", "2D"),
    )
    if row is None:
        raise ApiError(404, "Proyek induk tidak ditemukan")
    _audit(principal, "proyek:version", "proyek", row.get("id"),
           f"versi {row.get('version')} dari {p['pid']}")
    return 200, row


@route("DELETE", "api/projects/{pid}")
@_forbidden_to_api_error
def _project_delete(p, _q, headers, _body):
    principal = _guard_project(headers, "proyek:delete", p["pid"])
    _need_store()
    if not store.delete_project(p["pid"]):
        raise ApiError(404, "Proyek tidak ditemukan atau gagal dihapus")
    _audit(principal, "proyek:delete", "proyek", p["pid"])
    return 200, {"deleted": p["pid"]}


# ---------------------------------------------------------------------------
# Balasan berkas (unduhan)
# ---------------------------------------------------------------------------
class RawFile:
    """Balasan non-JSON: isi berkas + tipe MIME + nama unduhan.

    Dispatcher membalas JSON untuk semua rute; kelas ini adalah satu-satunya
    jalur yang mengirim isi berkas apa adanya (mis. DXF) agar pengguna dapat
    mengunduhnya, bukan menyalin JSON berisi teks berkas.
    """

    __slots__ = ("content", "mime", "filename")

    def __init__(self, content: str, mime: str, filename: str):
        self.content = content
        self.mime = mime
        self.filename = filename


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

    def _raw(self, status: int, file: RawFile):
        raw = file.content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", file.mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Content-Disposition", f'attachment; filename="{file.filename}"')
        self.send_header("Cache-Control", "no-store, no-cache, max-age=0, must-revalidate")
        self._cors()
        self.end_headers()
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
                    if isinstance(payload, RawFile):
                        self._raw(status, payload)
                    else:
                        self._json(status, payload)
                except ApiError as e:
                    body = {"detail": e.detail}
                    if getattr(e, "hint", None):
                        body["hint"] = e.hint
                    self._json(e.status, body)
                except Exception as e:  # noqa: BLE001 - galat tak terduga
                    # Traceback dicatat di log server, TIDAK dikirim ke klien:
                    # ia membocorkan struktur berkas, nama internal, dan kadang
                    # data pengguna. Klien hanya perlu tahu bahwa ini kesalahan
                    # server, bukan masukan mereka.
                    import logging
                    logging.getLogger("api").exception(
                        "galat tak tertangani pada %s /%s", method, path)
                    self._json(500, {
                        "detail": (f"Kesalahan internal server saat memproses "
                                   f"{method} /{path}. Ini bukan kesalahan "
                                   "masukan Anda — silakan laporkan dengan "
                                   "waktu kejadian."),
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
