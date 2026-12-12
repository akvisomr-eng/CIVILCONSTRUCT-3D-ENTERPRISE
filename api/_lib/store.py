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


def _request(method: str, path: str, body: Any = None, extra: Dict[str, str] | None = None):
    url, key = _cfg()
    if not url or not key:
        raise RuntimeError("Supabase belum dikonfigurasi (SUPABASE_URL / SUPABASE_ANON_KEY)")

    data = None
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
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


def get_project(pid: str) -> Optional[Dict[str, Any]]:
    rows = _request("GET", f"{TABLE}?select=*&id=eq.{urllib.parse.quote(pid)}&limit=1") or []
    if not rows:
        return None
    row = rows[0]
    return {**summary(row), "data": row.get("data") or {}}


def create_project(name: str, data: Any, dimension: str = "2D", owner: str = "demo") -> Dict[str, Any]:
    row = {
        "id": _uuid(),
        "name": name,
        "owner": owner,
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


def health() -> Dict[str, Any]:
    """Pemeriksaan nyata: apakah tabel proyek dapat dibaca."""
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
        return {"backend": "supabase-postgrest", "status": "error", "detail": str(e)[:300]}
