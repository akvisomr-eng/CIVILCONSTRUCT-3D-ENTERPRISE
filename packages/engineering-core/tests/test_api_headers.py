"""Header respons fungsi serverless harus mencegah data API ter-cache.

Regresi nyata di produksi: proyek yang sudah dihapus dari Supabase **masih**
dikembalikan oleh `GET /api/projects` di URL polos, sementara URL yang sama
dengan query string apa pun mengembalikan kebenaran. Artinya edge menyajikan
salinan lama.

Penyebabnya, `Cache-Control` hanya dideklarasikan di `vercel.json` pada aturan
`headers` untuk `source: /api/(.*)`, dan aturan itu tidak sampai ke fungsi
Python. Handler kini mengirim headernya sendiri; tes ini menjaga agar hal itu
tidak hilang lagi.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).resolve().parents[3]
API = REPO / "api"

sys.path.insert(0, str(API / "_lib" / "engine"))
sys.path.insert(0, str(API / "_lib"))
sys.path.insert(0, str(API))


@pytest.fixture(scope="module")
def handler_mod():
    import index  # noqa: WPS433  (import sengaja: butuh sys.path di atas)

    return index


def _capture_headers(mod, status: int = 200, payload=None) -> dict[str, str]:
    h = mod.handler.__new__(mod.handler)
    h.send_response = MagicMock()
    h.send_header = MagicMock()
    h.end_headers = MagicMock()
    h.wfile = MagicMock()
    h._json(status, payload if payload is not None else {"ok": True})
    return {c.args[0]: c.args[1] for c in h.send_header.call_args_list}


def test_json_response_disables_caching(handler_mod):
    headers = _capture_headers(handler_mod)
    cc = headers.get("Cache-Control", "")
    assert "no-store" in cc, f"Cache-Control hilang/tidak memadai: {cc!r}"


def test_cache_control_forces_revalidation(handler_mod):
    """`no-cache` penting: entri lama harus boleh diganti, bukan dipaku."""
    cc = _capture_headers(handler_mod).get("Cache-Control", "")
    assert "no-cache" in cc, f"Tanpa no-cache, entri basi bisa bertahan: {cc!r}"
    assert "max-age=0" in cc


def test_json_response_is_well_formed(handler_mod):
    headers = _capture_headers(handler_mod, 200, {"a": 1})
    assert headers.get("Content-Type", "").startswith("application/json")
    assert headers.get("Content-Length") == str(len(json.dumps({"a": 1}).encode()))


def test_cors_headers_present(handler_mod):
    headers = _capture_headers(handler_mod)
    assert headers.get("Access-Control-Allow-Origin") == "*"


def test_vercel_json_api_header_matches_handler(handler_mod):
    """Dua tempat mendeklarasikan header yang sama harus sepakat."""
    cfg = json.loads((REPO / "vercel.json").read_text(encoding="utf-8"))
    api_rules = [h for rule in cfg.get("headers", []) if rule.get("source") == "/api/(.*)" for h in rule["headers"]]
    declared = next((h["value"] for h in api_rules if h["key"] == "Cache-Control"), None)
    assert declared is not None, "vercel.json tidak lagi mendeklarasikan Cache-Control untuk /api/(.*)"
    sent = _capture_headers(handler_mod).get("Cache-Control", "")
    assert declared == sent, (
        "Nilai Cache-Control di vercel.json dan di handler berbeda; "
        f"vercel.json={declared!r}, handler={sent!r}"
    )
