"""Tes agen modul: penjaga traceable, klaim terlarang, dan konversi satuan.

Dua bug nyata yang dikunci di sini:

1. Rute beton/baja meneruskan kN·m apa adanya ke mesin ber-satuan N·mm,
   sehingga rasio lentur tampak ~0 dan penampang yang tidak memadai dilaporkan
   lolos. Selisihnya 10^6 — bukan pembulatan.
2. Agen bisa menghasilkan narasi dengan angka yang tidak pernah dihitung mesin.
   Itu ditolak (422), bukan diperingatkan.
"""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api
from cengine import agents, concrete


@pytest.fixture()
def port():
    with running_api() as p:
        yield p


def _post(p: int, path: str, payload: dict):
    conn = HTTPConnection("127.0.0.1", p, timeout=120)
    try:
        conn.request("POST", path, body=json.dumps(payload),
                     headers={"Content-Type": "application/json"})
        r = conn.getresponse()
        return r.status, json.loads(r.read())
    finally:
        conn.close()


# --------------------------------------------------------------- penjaga murni
def test_angka_karangan_ditolak():
    with pytest.raises(agents.AgentError):
        agents.assert_traceable("diperkirakan kuat pada beban 300 kN", allowed=[120, 0.85])


def test_angka_sah_diterima():
    agents.assert_traceable("rasio 0,850 dan momen 120", allowed=[120, 0.85])


def test_klaim_keselamatan_ditolak():
    with pytest.raises(agents.AgentError):
        agents.assert_no_claim("struktur ini aman untuk dibangun")


# --------------------------------------------------- konversi satuan di rute
def test_beton_knm_dikonversi_ke_n_mm(port):
    """120 kN·m harus jadi 1,2e8 N·mm, bukan 120 N·mm."""
    st, d = _post(port, "/api/design/concrete", {
        "fc": 25, "fy": 420, "b": 300, "h": 500, "cover": 40,
        "bar_diameter": 19, "n_bars": 4, "M": 120,
    })
    assert st == 200
    lentur = d["checks"][0]
    assert lentur["demand"] == pytest.approx(120e6)
    # Rasio yang benar untuk penampang ini ~0,694; bug lama memberi ~7e-7.
    assert lentur["ratio"] == pytest.approx(0.6943, abs=1e-3)
    assert d["input_units"]["M"] == "kN·m"


def test_beton_menolak_input_bukan_angka(port):
    st, d = _post(port, "/api/design/concrete", {
        "fc": 25, "fy": 420, "b": 300, "h": 500, "cover": 40,
        "bar_diameter": 19, "n_bars": 4, "M": "besar",
    })
    assert st == 400
    assert "bukan angka" in d["detail"]


def test_baja_knm_dikonversi_ke_n_mm(port):
    st, d = _post(port, "/api/design/steel", {
        "Fy": 250, "Fu": 410, "Ag": 5720, "Sx": 842000, "Zx": 966000,
        "Iy": 16.6e6, "ry": 54.1, "r": 14, "Lc": 5000, "Lb": 5000,
        "Aw": 3120, "h": 300, "tw": 8, "M": 80,
    })
    assert st == 200
    lentur = [c for c in d["checks"] if c["clause"] == "F2"][0]
    assert lentur["ratio"] == pytest.approx(0.3739, abs=1e-3)


# ------------------------------------------------------------ rute agen modul
def test_daftar_agen_tersedia(port):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", "/api/agents/")
        r = conn.getresponse()
        d = json.loads(r.read())
    finally:
        conn.close()
    keys = {a["key"] for a in d["agents"]}
    assert "concrete" in keys


def test_agen_membaca_keluaran_mesin(port):
    st, eng = _post(port, "/api/design/concrete", {
        "fc": 25, "fy": 420, "b": 300, "h": 500, "cover": 40,
        "bar_diameter": 19, "n_bars": 4, "M": 120,
    })
    assert st == 200
    st, rep = _post(port, "/api/agents/concrete/run",
                    {"engine": eng, "inputs": {"M_kNm": 120}})
    assert st == 200
    # Laporan dua bagian wajib ada, dengan pasal dan penafian.
    assert rep["report"]["summary_client"]
    assert "22.2" in rep["report"]["summary_technical"]
    assert "insinyur penanggung jawab" in rep["report"]["disclaimer"]
    assert all(f["clause"] for f in rep["findings"] if f["key"] != "kosong")


def test_agen_menandai_kegagalan_sebagai_crit(port):
    st, eng = _post(port, "/api/design/concrete", {
        "fc": 25, "fy": 420, "b": 300, "h": 500, "cover": 40,
        "bar_diameter": 19, "n_bars": 4, "M": 400,
    })
    assert st == 200
    assert eng["checks"][0]["ok"] is False
    st, rep = _post(port, "/api/agents/concrete/run", {"engine": eng})
    assert st == 200
    crit = [f for f in rep["findings"] if f["level"] == "crit"]
    assert crit, "kegagalan mesin harus muncul sebagai temuan crit"
    assert rep["advice"], "kegagalan harus menghasilkan saran"


def test_agen_modul_tak_dikenal_422(port):
    st, d = _post(port, "/api/agents/tidak-ada/run", {"engine": {}})
    assert st == 422


def test_agen_tanpa_engine_400(port):
    st, d = _post(port, "/api/agents/concrete/run", {})
    assert st == 400


def test_agen_tidak_pernah_menyatakan_aman(port):
    """Hukum produk: agen hanya menyarankan, tidak pernah menyatakan layak."""
    st, eng = _post(port, "/api/design/concrete", {
        "fc": 25, "fy": 420, "b": 300, "h": 500, "cover": 40,
        "bar_diameter": 19, "n_bars": 4, "M": 120,
    })
    st, rep = _post(port, "/api/agents/concrete/run", {"engine": eng})
    blob = json.dumps(rep).lower()
    for claim in agents.FORBIDDEN_CLAIMS:
        assert claim not in rep["report"]["summary_client"].lower()
        assert claim not in rep["report"]["summary_technical"].lower()
