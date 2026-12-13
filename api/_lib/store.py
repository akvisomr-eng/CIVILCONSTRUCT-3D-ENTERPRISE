"""Penyimpanan proyek di Supabase (PostgREST) untuk deployment serverless.

Memakai REST API Supabase, bukan koneksi Postgres langsung: serverless function
tidak butuh driver database maupun password, dan kunci yang dipakai adalah
publishable key (aman untuk sisi klien menurut Supabase) atau service key bila
disediakan lewat environment variable.

Bila kredensial tidak tersedia, modul melaporkan status "unconfigured" secara
jujur — bukan gagal diam-diam dan bukan mengarang data.
"""
from __future__ import annotations

import json
import os
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

TABLE = "projects"
PRICE_TABLE = "price_masters"

# Nama variabel environment (diisi di Vercel)
ENV_URL = "SUPABASE_URL"
ENV_KEY = "SUPABASE_ANON_KEY"


def _cfg() -> tuple[Optional[str], Optional[str]]:
    url = os.environ.get(ENV_URL) or os.environ.get("VITE_SUPABASE_URL")
    key = (
        os.environ.get(ENV_KEY)
        or os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("VITE_SUPABASE_ANON_KEY")
    )
    if not url or not key:
        return None, None
    return url.rstrip("/"), key


def configured() -> bool:
    url, key = _cfg()
    return bool(url and key)


def _headers(key: str) -> Dict[str, str]:
    """Susun header PostgREST yang benar untuk kedua jenis kunci Supabase.

    - Kunci JWT (legacy ``anon``/``service_role``) dipakai sebagai Bearer token.
    - Kunci baru ``sb_publishable_...``/``sb_secret_...`` BUKAN JWT; hanya
      dikirim lewat header ``apikey``. Mengirimnya sebagai Bearer ditolak.
    """
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if key.count(".") == 2 and key.startswith("ey"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _request(method: str, path: str, body: Any = None, extra: Dict[str, str] | None = None):
    url, key = _cfg()
    if not url or not key:
        raise RuntimeError("Supabase belum dikonfigurasi (SUPABASE_URL / SUPABASE_ANON_KEY)")

    data = None
    headers = _headers(key)
    if extra:
        headers.update(extra)
    if body is not None:
        data = json.dumps(body, default=str).encode("utf-8")

    req = urllib.request.Request(f"{url}/rest/v1/{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"Supabase {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Supabase tidak dapat dijangkau: {e.reason}") from e
    except OSError as e:
        # Termasuk ssl.SSLZeroReturnError saat koneksi diputus di tengah handshake
        raise RuntimeError(f"Koneksi Supabase terputus: {e}") from e


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uuid() -> str:
    import uuid

    return uuid.uuid4().hex


def summary(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "owner": row.get("owner", "demo"),
        "organization_id": row.get("organization_id", "demo"),
        "dimension": row.get("dimension", "2D"),
        "version": row.get("version", 1),
        "parent_id": row.get("parent_id"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def list_projects(owner: str = "demo") -> List[Dict[str, Any]]:
    q = (
        f"{TABLE}?select=*&owner=eq.{urllib.parse.quote(owner)}"
        "&order=updated_at.desc&limit=500"
    )
    rows = _request("GET", q) or []
    latest: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        s = summary(r)
        cur = latest.get(s["name"])
        if cur is None or (s.get("version") or 0) > (cur.get("version") or 0):
            latest[s["name"]] = s
    return list(latest.values())


def list_projects_for_org(organization_id: str) -> List[Dict[str, Any]]:
    """Daftar proyek satu organisasi, versi terbaru per nama.

    Berbeda dari `list_projects(owner)` yang menyaring per pelaku, fungsi ini
    menyaring per TENANT. Itulah batas keamanan yang benar: anggota satu
    organisasi boleh berbagi proyek, organisasi lain tidak.
    """
    q = (
        f"{TABLE}?select=*"
        f"&organization_id=eq.{urllib.parse.quote(organization_id)}"
        "&order=updated_at.desc&limit=500"
    )
    rows = _request("GET", q) or []
    latest: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        s = summary(r)
        cur = latest.get(s["name"])
        if cur is None or (s.get("version") or 0) > (cur.get("version") or 0):
            latest[s["name"]] = s
    return list(latest.values())


def get_project(pid: str) -> Optional[Dict[str, Any]]:
    rows = _request("GET", f"{TABLE}?select=*&id=eq.{urllib.parse.quote(pid)}&limit=1") or []
    if not rows:
        return None
    row = rows[0]
    return {**summary(row), "data": row.get("data") or {}}


def create_project(
    name: str, data: Any, dimension: str = "2D", owner: str = "demo",
    organization_id: str = "demo",
) -> Dict[str, Any]:
    row = {
        "id": _uuid(),
        "name": name,
        "owner": owner,
        "organization_id": organization_id,
        "dimension": dimension,
        "data": data,
        "version": 1,
        "created_at": _now(),
        "updated_at": _now(),
    }
    out = _request("POST", TABLE, body=row, extra={"Prefer": "return=representation"})
    return summary((out or [row])[0])


def save_version(pid: str, name: str, data: Any, dimension: str = "2D", owner: str = "demo") -> Optional[Dict[str, Any]]:
    parent = get_project(pid)
    if parent is None:
        return None
    row = {
        "id": _uuid(),
        "name": name or parent["name"],
        "owner": owner or parent.get("owner", "demo"),
        "dimension": dimension or parent.get("dimension", "2D"),
        "data": data,
        "version": int(parent.get("version", 1)) + 1,
        "parent_id": pid,
        "created_at": _now(),
        "updated_at": _now(),
    }
    out = _request("POST", TABLE, body=row, extra={"Prefer": "return=representation"})
    return summary((out or [row])[0])


def list_versions(pid: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Riwayat versi satu proyek.

    Rantai versi diikuti lewat `parent_id`: versi N+1 mencatat versi N sebagai
    induknya. Baris proyek asli (tanpa parent_id) ikut disertakan sebagai
    versi 1 — tanpa itu, riwayat akan tampak dimulai dari versi 2.

    Mengembalikan daftar ringkasan (tanpa `data`) karena riwayat dipakai untuk
    navigasi; isi versi tertentu diambil lewat `get_project(id)`.
    """
    rows = _request(
        "GET",
        f"{TABLE}?select=*&parent_id=eq.{urllib.parse.quote(pid)}"
        "&order=version.asc&limit=500",
    ) or []
    root = get_project(pid)
    out: List[Dict[str, Any]] = []
    if root is not None:
        out.append(summary(root))
    for r in rows:
        out.append(summary(r))
    # Versi anak dapat punya anak lagi; ambil rantai lanjutan satu per satu.
    seen = {row.get("id") for row in out}
    frontier = [row.get("id") for row in out if row.get("parent_id")]
    while frontier and len(out) < 500:
        nxt = []
        for child in frontier:
            deeper = _request(
                "GET",
                f"{TABLE}?select=*&parent_id=eq.{urllib.parse.quote(str(child))}"
                "&order=version.asc&limit=500",
            ) or []
            for r in deeper:
                if r.get("id") in seen:
                    continue
                seen.add(r.get("id"))
                out.append(summary(r))
                nxt.append(r.get("id"))
        frontier = nxt
    out.sort(key=lambda r: (r.get("version") or 0, r.get("created_at") or ""))
    return out[:limit]


def update_project(pid: str, name: Optional[str], data: Any) -> Optional[Dict[str, Any]]:
    body: Dict[str, Any] = {"data": data, "updated_at": _now()}
    if name:
        body["name"] = name
    out = _request(
        "PATCH", f"{TABLE}?id=eq.{urllib.parse.quote(pid)}", body=body,
        extra={"Prefer": "return=representation"},
    )
    if not out:
        return None
    return summary(out[0])


def delete_project(pid: str) -> bool:
    try:
        _request("DELETE", f"{TABLE}?id=eq.{urllib.parse.quote(pid)}")
        return True
    except RuntimeError:
        return False


AUDIT_TABLE = "audit_log"


def write_audit(rows: List[Dict[str, Any]]) -> bool:
    """Tulis jejak audit. Kegagalan audit TIDAK boleh membatalkan operasi data.

    Mengembalikan True bila tertulis. Bila penyimpanan belum dikonfigurasi
    atau tabel belum ada, kembalikan False — pemanggil mencatatnya, bukan
    melempar galat yang akan menyembunyikan keberhasilan operasi sebenarnya.
    """
    if not rows:
        return True
    if not configured():
        return False
    try:
        _request("POST", AUDIT_TABLE, body=rows, extra={"Prefer": "return=minimal"})
        return True
    except RuntimeError:
        return False


def list_audit(organization_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Baca jejak audit satu organisasi, terbaru lebih dulu."""
    if not configured():
        raise RuntimeError("Supabase belum dikonfigurasi")
    limit = max(1, min(int(limit), 500))
    q = (
        f"{AUDIT_TABLE}?select=*"
        f"&organization_id=eq.{urllib.parse.quote(organization_id)}"
        f"&order=created_at.desc&limit={limit}"
    )
    return _request("GET", q) or []


def health() -> Dict[str, Any]:
    """Pemeriksaan nyata: apakah tabel proyek dapat dibaca.

    Status dibedakan agar dapat ditindaklanjuti, bukan sekadar 'error':
    kunci ditolak (401/403), tabel belum ada (404), atau galat lain.
    """
    if not configured():
        return {
            "backend": "none",
            "status": "unconfigured",
            "detail": "SUPABASE_URL / SUPABASE_ANON_KEY belum diset",
        }
    try:
        rows = _request("GET", f"{TABLE}?select=id&limit=1") or []
        return {
            "backend": "supabase-postgrest",
            "status": "ok",
            "table": TABLE,
            "probe_rows": len(rows),
        }
    except RuntimeError as e:
        msg = str(e)
        if msg.startswith("Supabase 401") or msg.startswith("Supabase 403"):
            status = "key_rejected"
            hint = "Kunci API ditolak. Pastikan memakai kunci publishable/anon yang benar untuk proyek ini."
        elif msg.startswith("Supabase 404"):
            status = "table_missing"
            hint = "Tabel 'projects' belum ada. Jalankan supabase/migrations/0001_init.sql."
        else:
            status = "error"
            hint = "Periksa SUPABASE_URL dan konektivitas jaringan function."
        return {
            "backend": "supabase-postgrest",
            "status": status,
            "detail": msg[:300],
            "hint": hint,
            "schema_file": "supabase/migrations/0001_init.sql",
        }



# ---------------------------------------------------------------------------
# Master data harga ber-versi (#29)
# ---------------------------------------------------------------------------
# Tabel terpisah dari `projects`: master data harga adalah aset TENANT, bukan
# proyek. Satu organisasi memakai satu rantai versi untuk semua RAB-nya.
#
# Skema yang dibutuhkan di Supabase (SQL di docs/API.md):
#   price_masters(id uuid pk, organization_id text, version int4,
#                 created_at timestamptz, created_by text, note text,
#                 changes jsonb, master jsonb, parent_id uuid null)

def list_price_versions(organization_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Riwayat versi master harga satu organisasi, terbaru dulu.

    `organization_id` WAJIB dan disaring di sisi server (query), bukan di
    klien: menyaring di klien berarti data tenant lain tetap terkirim.
    """
    if not organization_id:
        raise ValueError("organization_id wajib untuk membaca master harga")
    q = (
        f"{PRICE_TABLE}?select=*"
        f"&organization_id=eq.{urllib.parse.quote(organization_id)}"
        f"&order=version.desc&limit={int(limit)}"
    )
    rows = _request("GET", q) or []
    return [_price_summary(r) for r in rows]


def _price_summary(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row.get("id"),
        "organization_id": row.get("organization_id"),
        "version": row.get("version"),
        "created_at": row.get("created_at"),
        "created_by": row.get("created_by"),
        "note": row.get("note"),
        "changes": row.get("changes") or [],
        "counts": (row.get("master") or {}).get("counts"),
        "parent_id": row.get("parent_id"),
    }


def get_price_version(organization_id: str, version: int) -> Optional[Dict[str, Any]]:
    """Satu versi lengkap dengan snapshot master (dipakai untuk menghitung RAB)."""
    q = (
        f"{PRICE_TABLE}?select=*"
        f"&organization_id=eq.{urllib.parse.quote(organization_id)}"
        f"&version=eq.{int(version)}&limit=1"
    )
    rows = _request("GET", q) or []
    if not rows:
        return None
    row = rows[0]
    return {**_price_summary(row), "master": row.get("master") or {}}


def latest_price_version(organization_id: str) -> Optional[Dict[str, Any]]:
    rows = list_price_versions(organization_id, limit=1)
    if not rows:
        return None
    return get_price_version(organization_id, int(rows[0]["version"]))


def create_price_version(
    organization_id: str, version: int, created_by: str, note: str,
    master: Dict[str, Any], changes: List[Dict[str, Any]],
    parent_id: Optional[str] = None,
) -> Dict[str, Any]:
    row = {
        "id": _uuid(),
        "organization_id": organization_id,
        "version": int(version),
        "created_at": _now(),
        "created_by": created_by,
        "note": note,
        "changes": changes,
        "master": master,
        "parent_id": parent_id,
    }
    out = _request("POST", PRICE_TABLE, body=row,
                   extra={"Prefer": "return=representation"})
    return _price_summary((out or [row])[0])

# ---------------------------------------------------------------------------
# Supabase Storage — berkas desain biner (DWG)
# ---------------------------------------------------------------------------
#: Bucket privat untuk berkas desain. Berkas TIDAK publik: tautan unduhan
#: hanya berlaku sementara, dan pemiliknya tetap organisasi.
DESIGN_BUCKET = "desain"


def design_upload_path(organization_id: str, name: str, digest: str,
                       suffix: str) -> str:
    """Susun kunci objek yang aman dan deterministik.

    Nama asli TIDAK dipakai apa adanya: ia dapat berisi spasi, garis miring,
    atau unicode yang membingungkan penyimpanan objek dan membuat dua berkas
    berbeda saling menimpa. Yang dipakai adalah organisasi + sidik isi.
    """
    import re

    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", (name or "berkas")).strip("-")[:60]
    org = re.sub(r"[^A-Za-z0-9._-]+", "-", (organization_id or "anon"))[:40]
    return f"{org}/{digest[:32]}-{safe or 'berkas'}.{suffix.lstrip('.') or 'bin'}"


def storage_put(path: str, data: bytes, content_type: str = "application/octet-stream",
                *, upsert: bool = True) -> Dict[str, Any]:
    """Unggah objek ke bucket desain. Mengembalikan metadata ringkas."""
    url, key = _cfg()
    if not url or not key:
        raise RuntimeError("Supabase belum dikonfigurasi (SUPABASE_URL / SUPABASE_ANON_KEY)")

    headers = _headers(key)
    headers.update({
        "Content-Type": content_type,
        "x-upsert": "true" if upsert else "false",
    })
    target = f"{url}/storage/v1/object/{DESIGN_BUCKET}/{urllib.parse.quote(path)}"
    req = urllib.request.Request(target, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return {"path": path, "bytes": len(data),
                    "response": json.loads(raw) if raw.strip() else None}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Unggah ke Storage gagal ({e.code}): {detail}") from e
    except OSError as e:
        raise RuntimeError(f"Koneksi Storage terputus: {e}") from e


def storage_signed_url(path: str, expires_seconds: int = 600) -> Optional[str]:
    """Tautan unduhan sementara. Bucket privat; tautan ini yang membuka akses."""
    url, key = _cfg()
    if not url or not key:
        return None
    headers = _headers(key)
    headers["Content-Type"] = "application/json"
    body = json.dumps({"expiresIn": int(expires_seconds)}).encode()
    target = f"{url}/storage/v1/object/sign/{DESIGN_BUCKET}/{urllib.parse.quote(path)}"
    req = urllib.request.Request(target, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "{}")
    except (urllib.error.HTTPError, urllib.error.URLError, OSError, ValueError):
        return None
    signed = payload.get("signedURL") or payload.get("signedUrl")
    if not signed:
        return None
    return f"{url}/storage/v1{signed}" if signed.startswith("/") else signed


def storage_info() -> Dict[str, Any]:
    """Status Storage untuk /api/health — jujur bila belum siap."""
    url, key = _cfg()
    if not url or not key:
        return {"bucket": DESIGN_BUCKET, "status": "belum dikonfigurasi"}
    return {"bucket": DESIGN_BUCKET, "status": "ok", "privat": True}

