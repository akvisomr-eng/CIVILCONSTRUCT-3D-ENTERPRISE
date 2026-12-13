"""Fungsi serverless TERPISAH untuk impor DWG.

Mengapa dipisah
---------------
``ezdwg`` (pembaca DWG) adalah ekstensi Rust ~2 MB. Bila diimpor di
``api/index.py``, seluruh bundel fungsi utama ikut membawanya — termasuk
rute struktur, harga, dan BIM yang tidak pernah menyentuh DWG. Memisahkannya
ke fungsi sendiri berarti biaya muat hanya dibayar ketika DWG benar-benar
dipakai.

Wilayah tanggung jawab
----------------------
Fungsi ini menerima **DWG** (base64 atau kunci objek di Storage) dan
mengembalikan hasil analisa yang bentuknya **identik** dengan rute DXF di
``api/index.py`` — supaya klien memakai satu jalur tampilan untuk kedua
format, dan tidak ada dua logika hitung yang dapat menyimpang.

Rute DXF tetap di ``api/index.py`` dan tidak menyentuh modul ini.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import tempfile
import traceback
from http.server import BaseHTTPRequestHandler
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

# --- jalur modul inti: sama dengan api/index.py ------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))
for _path in (os.path.join(_HERE, "_lib", "engine"),
              os.path.join(_HERE, "_lib"),
              _HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from cengine import design_import as di          # noqa: E402
from cengine import dwg_import                    # noqa: E402

try:  # penyimpanan opsional: hanya dipakai untuk berkas dari Storage
    from _lib import store as store  # type: ignore  # noqa: E402
except Exception:  # noqa: BLE001
    try:
        import store  # type: ignore  # noqa: E402
    except Exception:  # noqa: BLE001
        store = None  # type: ignore

MAX_BYTES = 24_000_000


class ApiError(Exception):
    def __init__(self, status: int, detail: str, hint=None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        #: Data tambahan bagi klien (mis. usulan satuan). Tidak wajib.
        self.hint = hint


def _clean(value: Any) -> Any:
    """NaN/Infinity bukan JSON sah; ubah ke null agar klien tidak gagal parse."""
    import math

    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def _decode_base64(text: str) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except Exception:  # noqa: BLE001
        raise ApiError(400, "content_base64 bukan base64 yang sah")


def _fetch_from_storage(path: str) -> bytes:
    """Ambil berkas dari bucket desain lewat tautan bertanda tangan."""
    if store is None:
        raise ApiError(503, "penyimpanan tidak tersedia; kirim content_base64")
    url = store.storage_signed_url(path, 120)
    if not url:
        raise ApiError(400, "berkas tidak ditemukan di penyimpanan, atau "
                            "penyimpanan belum dikonfigurasi")
    import urllib.request

    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            return resp.read()
    except Exception as e:  # noqa: BLE001
        raise ApiError(400, f"berkas tidak dapat diambil dari penyimpanan: {e}")


def _payload(body: Optional[dict]) -> Tuple[bytes, Dict[str, Any]]:
    if not isinstance(body, dict):
        raise ApiError(400, "Body JSON wajib berisi berkas DWG")
    if isinstance(body.get("content_base64"), str):
        raw = _decode_base64(body["content_base64"])
    elif isinstance(body.get("path"), str):
        raw = _fetch_from_storage(body["path"])
    else:
        raise ApiError(400, "Kirim 'content_base64' (berkas kecil) atau "
                            "'path' hasil /api/design/upload (berkas besar).")
    if not raw:
        raise ApiError(400, "berkas kosong")
    if len(raw) > MAX_BYTES:
        raise ApiError(413, f"berkas melebihi {MAX_BYTES // 1_000_000} MB")
    if not raw[:6].startswith(b"AC10"):
        raise ApiError(
            400,
            "berkas bukan DWG yang sah (header 'AC10xx' tidak ditemukan). "
            "Bila ini DXF, pakai rute /api/design/dxf/*; bila DWG dari "
            "AutoCAD versi sangat baru, simpan ulang sebagai DXF.")
    return raw, body


def _params(body: Dict[str, Any]) -> Dict[str, Any]:
    def _num(key: str, default: Optional[float] = None) -> Optional[float]:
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
    # Atap: pengguna yang menentukan kemiringan. Tanpa ini, tidak ada atap —
    # kemiringan 30° adalah kebiasaan, bukan hukum.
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
        "units": body.get("units") or None,
        "level": str(body.get("level") or "Lantai 1"),
        "elevation": _num("elevation", 0.0) or 0.0,
        "wall_thickness_mm": thickness,
        "wall_height_mm": height,
        "snap_tolerance_mm": _num("snap_tolerance_mm", 0.5) or 0.0,
        "roof_pitch_deg": pitch,
        "roof_overhang_mm": overhang,
        "roof_kind": roof_kind,
        "stair_width_mm": stair_width,
        "space_names": [str(n) for n in names] if names else None,
    }


def _analyse(raw: bytes, body: Dict[str, Any]):
    """Tulis ke berkas sementara (ezdwg membaca dari path), lalu analisa."""
    params = _params(body)
    fd, tmp = tempfile.mkstemp(suffix=".dwg")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        try:
            imp, model = dwg_import.analyse_dwg(tmp, **params)
        except di.UnitsMissing as e:
            # 400 dengan usulan satuan: pengguna tidak boleh buntu hanya
            # karena header DWG tidak menyimpan satuan.
            raise ApiError(400, f"DWG tidak dapat dibaca: {e}", hint=e.hint)
        except di.ImportError_ as e:
            raise ApiError(400, f"DWG tidak dapat dibaca: {e}")
        return imp, model
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _analyse_result(imp, model) -> Dict[str, Any]:
    boq = di.quantity_to_boq(imp)
    return _clean({
        "ok": True,
        "format": "dwg",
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
        "note": ("Angka dari geometri DWG (dibaca ezdwg). Dinding tanpa "
                 "ketebalan tidak dihitung dan dilaporkan. Bukaan hanya "
                 "dipotong bila ukurannya terukur; atap hanya bila "
                 "roof_pitch_deg dikirim; besi hanya bila denah menulis "
                 "notasi tulangan."),
    })


def _rab_result(imp, body: Dict[str, Any]) -> Dict[str, Any]:
    """RAB memakai master + AHSP yang DIKIRIM pengguna; tidak ada harga bawaan."""
    if not isinstance(body.get("master"), dict):
        raise ApiError(400, "Field 'master' wajib: harga milik pengguna. "
                            "Server tidak mengarang harga.")
    if not isinstance(body.get("items"), list) or not body["items"]:
        raise ApiError(400, "Field 'items' wajib: daftar AHSP yang dipakai.")

    from cengine import ahsp

    try:
        master = ahsp.PriceMaster.from_dict(body["master"])
        items = [ahsp.AhspItem.from_dict(it) for it in body["items"]]
    except (ahsp.PriceError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"master/AHSP tidak sah: {e}")

    mapping = body.get("mapping")
    if mapping is not None and not isinstance(mapping, dict):
        raise ApiError(400, "Field 'mapping' harus objek {kode BOQ: kode AHSP}")
    try:
        out = di.rab_from_import(
            imp, items=items, master=master,
            overhead_pct=float(body.get("overhead_pct") or 0.0),
            ppn_pct=float(body.get("ppn_pct") or 0.0),
            slab_thickness_m=float(body.get("slab_thickness_m") or 0.12),
            mapping={str(k): str(v) for k, v in (mapping or {}).items()})
    except (ahsp.PriceError, KeyError, TypeError, ValueError) as e:
        raise ApiError(400, f"RAB tidak dapat dihitung: {e}")
    return _clean({"ok": True, "format": "dwg", **out})


_ROUTES = {
    ("POST", "api/design/dwg/analyse"): "analyse",
    ("POST", "api/design/dwg/model3d"): "model3d",
    ("POST", "api/design/dwg/boq"): "boq",
    ("POST", "api/design/dwg/rab"): "rab",
    ("GET", "api/design/dwg/status"): "status",
}


class handler(BaseHTTPRequestHandler):  # noqa: N801 - nama wajib untuk Vercel
    """Handler WSGI-less yang dipakai Vercel untuk berkas ini."""

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # -- util -----------------------------------------------------------------
    def _json(self, status: int, payload: Any) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _path(self) -> str:
        """Normalisasi path.

        Vercel memanggil fungsi ini sebagai /api/dwg (hasil rewrite), tetapi
        bisa juga dengan path asli /api/design/dwg/analyse. Keduanya harus
        menjadi bentuk kanonik yang sama. Prefiks terpanjang diperiksa lebih
        dulu — memeriksa "api/dwg" sebelum "api/design/dwg/..." memotong path
        di tempat yang salah dan menghasilkan 404 yang membingungkan.
        """
        parsed = urlparse(self.path)
        path = parsed.path.strip("/")
        if path.startswith("api/design/dwg"):
            return path
        for prefix in ("api/dwg", "api/index"):
            if path == prefix:
                return "api/design/dwg"
            if path.startswith(prefix + "/"):
                return "api/design/dwg/" + path[len(prefix) + 1:]
        return path

    def _body(self) -> Optional[dict]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return None
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            raise ApiError(400, "Body bukan JSON yang sah.")

    # -- verb -----------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def _dispatch(self, method: str) -> None:
        path = self._path()
        try:
            action = _ROUTES.get((method, path))
            if action is None:
                raise ApiError(404, f"Rute tidak ditemukan: {method} /{path}")

            if action == "status":
                ok = dwg_import.available()
                self._json(200 if ok else 503, {
                    "ok": ok,
                    "reader": "ezdwg",
                    "available": ok,
                    "detail": ("pembaca DWG siap" if ok else
                               "pembaca DWG (ezdwg) tidak terpasang di fungsi "
                               "ini; DXF tetap dapat dipakai"),
                })
                return

            body = self._body()
            raw, body = _payload(body)
            imp, model = _analyse(raw, body)

            if action == "analyse":
                self._json(200, _analyse_result(imp, model))
            elif action == "boq":
                self._json(200, _clean({"ok": True, "format": "dwg",
                                        **di.quantity_to_boq(imp)}))
            elif action == "model3d":
                self._json(200, _clean({"ok": True, "format": "dwg",
                                        **di.model_3d(imp, model)}))
            else:  # rab
                self._json(200, _rab_result(imp, body))
        except ApiError as e:
            body = {"detail": e.detail}
            if getattr(e, "hint", None):
                body["hint"] = e.hint
            self._json(e.status, body)
        except dwg_import.DwgUnavailable as e:
            self._json(503, {"detail": str(e)})
        except Exception as e:  # noqa: BLE001
            # Traceback ke log server saja: jangan bocorkan struktur internal.
            sys.stderr.write("galat dwg tak tertangani: %s\n%s\n"
                             % (e, traceback.format_exc()[-800:]))
            self._json(500, {"detail": ("Kesalahan internal pada fungsi DWG. "
                                        "Ini bukan kesalahan masukan Anda.")})
