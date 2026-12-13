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
from cengine import agent_modules, agents, concrete  # agent_modules: daftarkan 9 agen
from cengine.agents import FORBIDDEN_CLAIMS, get_agent


@pytest.fixture()
def port():
    with running_api() as p:
        yield p


def _jsonable(obj):
    """Keluaran mesin memuat dataclass (Check); ubah ke bentuk JSON dulu.

    Rute /api/* memakai clean() untuk ini; tes harus menempuh jalan yang sama
    agar yang diuji benar-benar bentuk yang dikirim server.
    """
    if hasattr(obj, "__dict__") and not isinstance(obj, (dict, list)):
        return {k: _jsonable(v) for k, v in obj.__dict__.items()}
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    return obj


def _post(p: int, path: str, payload: dict):
    payload = _jsonable(payload)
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


# ------------------------------------------------------- enam agen terdaftar
def test_semua_agen_modul_terdaftar(port):
    """Registry harus terisi saat server impor — bukan hanya saat diuji lokal.

    Bug nyata: agent_modules tidak diimpor api/index.py, sehingga /api/agents/
    hanya melihat 'concrete' di server walau berkasnya ada.
    """
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request("GET", "/api/agents/")
        r = conn.getresponse()
        d = json.loads(r.read())
    finally:
        conn.close()
    keys = {a["key"] for a in d["agents"]}
    assert {"concrete", "steel", "geotech", "foundation", "hydraulics", "survey"} <= keys


def test_agen_hidraulika_membaca_manning(port):
    from cengine import hydraulics
    eng = hydraulics.manning_capacity(shape="rect", n=0.013, slope=0.001, depth=1.0, b=2.0)
    st, rep = _post(port, "/api/agents/hydraulics/run", {"engine": eng})
    assert st == 200
    assert rep["findings"]
    assert all(f["clause"] for f in rep["findings"])


def test_agen_geoteknik_membedakan_lereng_dan_daya_dukung(port):
    """Dua mesin memakai kunci factor_of_safety yang sama; ambangnya berbeda."""
    from cengine import geotech
    # Lereng: FS 0,53 < 1,5 -> crit, dan harus disebut "lereng", bukan "daya dukung"
    slope = geotech.infinite_slope_fs(beta_deg=45, phi_deg=28, c=12, gamma=18)
    st, rep = _post(port, "/api/agents/geotech/run", {"engine": slope})
    assert st == 200
    f = [x for x in rep["findings"] if x["key"] == "sf"][0]
    assert "lereng" in f["label"].lower()
    assert f["level"] == "crit"
    # Daya dukung: memakai checks[] Terzaghi, bukan kunci FS
    bear = geotech.bearing_capacity_terzaghi(c=10, phi_deg=30, gamma=18, B=1.5, Df=1.0)
    st, rep2 = _post(port, "/api/agents/geotech/run", {"engine": bear})
    assert st == 200
    assert any("daya dukung" in x["label"].lower() for x in rep2["findings"])


def test_agen_survei_menyebut_keterbatasan_proyeksi(port):
    """Keterbatasan harus ikut tercetak, bukan disembunyikan."""
    st, b = _post(port, "/api/survey/boundary", {
        "polygon": [[0, 0], [30, 0], [30, 24], [0, 24]],
        "z": [12.4, 12.85, 12.62, 12.2, 12.95, 12.55],
        "x0": 0, "y0": 0, "dx": 10, "dy": 8,
    })
    assert st == 200
    st, rep = _post(port, "/api/agents/survey/run", {"engine": b})
    assert st == 200
    blob = json.dumps(rep).lower()
    assert "proyeksi" in blob


# ---------------------------------------------------------------------------
# Agen biaya, jadwal, dan twin — ditambahkan bersama penyambungan UI
# ---------------------------------------------------------------------------
COST_BQ = {"total": 18731250.0, "subtotal": 15625000.0,
           "by_unit": {"m3": 15625000.0, "kg": 5000000.0}, "line_count": 2}
COST_EV = {"cpi": 0.921, "spi": 0.875, "pv": 2.0e9, "ev": 1.75e9, "ac": 1.9e9}
SCHEDULE = {"project_duration": 19, "critical_path": ["A", "B", "C"],
            "activities": [{"id": "A", "total_float": 0}, {"id": "B", "total_float": 0},
                           {"id": "C", "total_float": 0}]}
TWIN = {"count": 3, "by_severity": {"sesuai": 2, "perhatian": 0, "menyimpang": 1},
        "worst": {"element_id": "B2", "deviation_mm": {"dx": 1.0, "dy": 2.0,
                                                          "dz": 3.0, "total": 14.5}}}


def test_agent_cost_bq_traceable():
    """Kode satuan seperti 'm3' tidak boleh bocor sebagai angka ke laporan."""
    rep = get_agent("cost").run({"engine": COST_BQ})
    assert any(f.key == "total" for f in rep.findings)
    assert "18731250" in rep.summary_technical.replace(".", "")


def test_agent_cost_earned_value_marks_both_flags():
    rep = get_agent("cost").run({"engine": COST_EV})
    levels = {f.key: f.level for f in rep.findings}
    assert levels["cpi"] == "warn" and levels["spi"] == "warn"
    actions = " ".join(a.action for a in rep.advice)
    assert "biaya" in actions.lower()


def test_agent_schedule_reports_critical_path():
    rep = get_agent("schedule").run({"engine": SCHEDULE})
    cp = next(f for f in rep.findings if f.key == "critical_path")
    assert cp.value == "A → B → C"
    dur = next(f for f in rep.findings if f.key == "project_duration")
    assert dur.value == 19


def test_agent_twin_counts_severity_and_worst():
    rep = get_agent("twin").run({"engine": TWIN})
    sev = {f.key: f.value for f in rep.findings if f.key.startswith("sev_")}
    assert sev == {"sev_sesuai": 2, "sev_perhatian": 0, "sev_menyimpang": 1}
    worst = next(f for f in rep.findings if f.key == "worst_total")
    assert worst.value == 14.5


def test_new_agents_never_claim_safety():
    """Hukum produk: tidak ada agen baru yang boleh menyatakan aman/layak."""
    for key, eng in (("cost", COST_BQ), ("schedule", SCHEDULE), ("twin", TWIN)):
        rep = get_agent(key).run({"engine": eng})
        blob = (rep.summary_client + " " + rep.summary_technical).lower()
        for claim in FORBIDDEN_CLAIMS:
            assert claim not in blob, f"{key} memuat klaim '{claim}'"


# ---------------------------------------------------------------------------
# Lembar SAP per pekerjaan (#32) — dua sisi menempel pada satu pekerjaan
# ---------------------------------------------------------------------------
def test_earned_value_uses_cost_and_schedule_status_keys():
    """Lembar SAP dulu membaca `status` yang tidak ada, sehingga sel kosong.

    Sel kosong terbaca sebagai nol oleh pembaca laporan. Kunci nyata adalah
    `cost_status` dan `schedule_status`; tes ini mengunci keduanya.
    """
    from cengine import cost
    ev = cost.earned_value(bac=2.0e9, planned_progress=50.0,
                           actual_progress=45.0, actual_cost=1.05e9)
    assert "cost_status" in ev and "schedule_status" in ev
    assert "status" not in ev
    assert ev["cost_status"] == "melebihi anggaran"
    assert ev["schedule_status"] == "terlambat dari rencana"


def test_earned_value_variance_formulas():
    """CV = EV − AC, SV = EV − PV. Saya sempat menulis AC − AC untuk SV."""
    from cengine import cost
    ev = cost.earned_value(bac=2.0e9, planned_progress=50.0,
                           actual_progress=45.0, actual_cost=1.05e9)
    assert ev["cv"] == pytest.approx(ev["ev"] - ev["ac"])
    assert ev["sv"] == pytest.approx(ev["ev"] - ev["pv"])


def test_analysis_reports_solver_status_not_safety():
    """SAP2000: keluaran menyebut status solver, bukan pernyataan aman."""
    from cengine.model import model_from_dict
    from cengine.structural.solver import DirectStiffnessSolver
    from api_server_harness import running_api  # noqa: F401 - pastikan konteks API

    import json, urllib.request
    demo = json.loads(urllib.request.urlopen(
        "http://127.0.0.1:8000/api/demo/two_story_rc_house").read())
    res = DirectStiffnessSolver(model_from_dict(demo)).solve_static()
    assert res.solver_status == "converged"
    assert res.max_displacement > 0
    blob = (getattr(res, "notes", "") or "").lower()
    for claim in FORBIDDEN_CLAIMS:
        assert claim not in blob


# ---------------------------------------------------------------------------
# #10 Beton: geser pons — jebakan satuan 10^3
# ---------------------------------------------------------------------------
def test_punching_route_converts_demand_from_kN_to_N():
    """Mesin memakai `demand`, bukan `Vu`.

    Selama rute hanya mengenal "Vu", gaya pons dalam kN diteruskan apa adanya
    dan dibaca mesin sebagai N: 450 kN menjadi 450 N, rasio tampak 0,0002
    (lolos) padahal 0,246. Selisih 10^3 — bukan pembulatan, dan lolosnya
    palsu. Tes ini mengunci konversi pada kunci yang benar-benar dipakai.
    """
    import json
    from urllib.request import Request, urlopen

    body = json.dumps({"demand": 450, "fc": 25, "d": 440,
                       "b1": 400, "b2": 400}).encode()
    req = Request("http://127.0.0.1:8000/api/design/punching", data=body,
                  headers={"Content-Type": "application/json"}, method="POST")
    res = json.loads(urlopen(req).read())
    check = res["checks"][0]

    # 450 kN = 450000 N harus sampai ke mesin sebagai N.
    assert check["demand"] == pytest.approx(450_000.0)
    # Hitungan tangan: bo = 3360 mm, vc = 1,650 MPa, phiVc = 1829,5 kN.
    assert check["capacity"] == pytest.approx(1_829_520.0, rel=1e-3)
    assert check["ratio"] == pytest.approx(0.246, abs=0.002)
    assert res["input_units"]["demand/Vu/N"] == "kN"


def test_punching_rejects_unknown_key_loudly():
    """Kunci yang salah harus DITOLAK, bukan diteruskan lalu salah 10^3.

    Mesin hanya mengenal `demand`. Mengirim `Vu` menghasilkan 400 dengan pesan
    jelas — itu perilaku yang benar: lebih baik menolak masukan daripada
    menghitung rasio 0,0002 yang tampak memenuhi syarat. Rute tetap mengonversi
    `Vu`/`N` bila suatu saat alias ditambahkan, tetapi mesin tidak menerimanya.
    """
    import json
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    body = json.dumps({"Vu": 450, "fc": 25, "d": 440,
                       "b1": 400, "b2": 400}).encode()
    req = Request("http://127.0.0.1:8000/api/design/punching", data=body,
                  headers={"Content-Type": "application/json"}, method="POST")
    with pytest.raises(HTTPError) as exc:
        urlopen(req)
    assert exc.value.code == 400
    pesan = exc.value.read().decode()
    assert "demand" in pesan or "unexpected keyword" in pesan


def test_shear_with_stirrups_increases_capacity():
    """Sengkang harus menurunkan rasio geser — bukan sekadar kolom kosong."""
    from cengine import concrete
    tanpa = concrete.shear_beam(fc=25, fy=420, b=300, d=440, demand=60_000.0)
    dengan = concrete.shear_beam(fc=25, fy=420, b=300, d=440, demand=60_000.0,
                                 stirrup_area=157.0, stirrup_spacing=150.0)
    r_tanpa = tanpa["summary"]["governing"]["ratio"]
    r_dengan = dengan["summary"]["governing"]["ratio"]
    assert r_dengan < r_tanpa, "sengkang harus menaikkan kapasitas geser"
    # 60/(Vc=112,3 kN) vs 60/(Vc+Vs) — rasio turun nyata, bukan pembulatan.
    assert r_tanpa == pytest.approx(0.712, abs=0.01)
    assert r_dengan == pytest.approx(0.261, abs=0.01)
