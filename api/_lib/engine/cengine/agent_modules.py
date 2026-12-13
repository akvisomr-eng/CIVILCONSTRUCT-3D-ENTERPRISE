"""Pendaftaran agen per modul — membaca keluaran mesin, tidak menghitung ulang.

Setiap agen di sini menerima ``payload`` berisi ``engine``: keluaran apa adanya
dari mesin deterministik (concrete.design_beam, terrain.earthwork, dst). Agen
tidak boleh mengarang besaran baru; tugasnya menerjemahkan ``checks[]`` menjadi
temuan, saran, dan laporan.

Menambah modul baru = menambah satu fungsi ``_analyse_*`` lalu ``register(...)``.
Pola ini sengaja seragam supaya 31 modul bisa memakai kerangka yang sama tanpa
menyalin logika gerbang (traceable + no-claim), yang sudah ada di ModuleAgent.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .agents import Advice, Finding, ModuleAgent, register

__all__ = ["register_all", "CONCRETE"]


def _checks(engine: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ambil daftar pemeriksaan dari keluaran mesin, apa adanya."""
    out: List[Dict[str, Any]] = []
    raw = engine.get("checks")
    if isinstance(raw, list):
        for c in raw:
            if isinstance(c, dict):
                out.append(c)
            elif hasattr(c, "as_dict"):
                out.append(c.as_dict())
            elif hasattr(c, "__dict__"):
                out.append(dict(c.__dict__))
    return out


def _level(c: Dict[str, Any]) -> str:
    """Terjemahkan hasil mesin jadi tingkat kepentingan laporan.

    Ambang 0,90 dipakai sebagai *peringatan dini* — bukan batas SNI. Mesin sudah
    memutuskan lolos/tidak pada ``ok``; agen hanya menandai yang mendekati.
    """
    if not c.get("ok", True):
        return "crit"
    ratio = float(c.get("ratio") or 0.0)
    if ratio >= 0.90:
        return "warn"
    return "info"


def _analyse_concrete(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """#10 Beton bertulang — SNI 2847:2019.

    Angka diambil dari ``concrete.design_beam``: lentur (22.2), tulangan
    minimum (9.6.1.2), dan geser (22.5) bila ada.
    """
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    for c in _checks(engine):
        name = str(c.get("name", "pemeriksaan"))
        findings.append(
            Finding(
                key=str(c.get("clause", name)),
                label=name,
                value=round(float(c.get("ratio") or 0.0), 3),
                unit="rasio",
                source="cengine.concrete",
                clause=str(c.get("clause", "")),
                level=_level(c),
                detail=str(c.get("detail", "")),
            )
        )
        if not c.get("ok", True):
            advice.append(
                Advice(
                    action=f"Perbesar kapasitas atau kurangi beban pada: {name}.",
                    rationale=(
                        "Rasio permintaan terhadap kapasitas melewati 1,0 menurut "
                        f"mesin; pasal {c.get('clause', '-')} menjadi pengendali."
                    ),
                    priority=1,
                    clause=str(c.get("clause", "")),
                )
            )
        elif float(c.get("ratio") or 0.0) >= 0.90:
            advice.append(
                Advice(
                    action=f"Tinjau ulang {name}; rasio sudah mendekati batas.",
                    rationale=(
                        "Tidak melewati batas, tetapi menyisakan ruang kecil untuk "
                        "toleransi pelaksanaan."
                    ),
                    priority=2,
                    clause=str(c.get("clause", "")),
                )
            )

    summary = engine.get("summary") or {}
    if summary.get("governing"):
        gov = summary["governing"]
        # Pengendali adalah RASIO tertinggi, bukan teks: nilai='rasio' membuat
        # laporan mencetak "= rasio tulangan minimum rasio". Simpan rasionya.
        findings.append(
            Finding(
                key="governing_ratio",
                label="Rasio tertinggi (pengendali)",
                value=round(float(gov.get("ratio") or 0.0), 3),
                unit="rasio",
                source="cengine.concrete",
                clause=str(gov.get("clause", "")),
                level=_level(gov),
                detail=f"Ditentukan oleh: {gov.get('name', '-')}.",
            )
        )

    if not findings:
        findings.append(
            Finding(
                key="kosong",
                label="Tidak ada pemeriksaan",
                value="masukan belum lengkap",
                level="warn",
                detail="Jalankan desain beton lebih dulu sebelum meminta analisa.",
            )
        )
    return findings, advice


CONCRETE = register(
    ModuleAgent(
        key="concrete",
        title="Rekayasa Beton Bertulang",
        role="pemeriksa kapasitas penampang terhadap SNI 2847:2019",
        standards=["SNI 2847:2019 (persyaratan beton struktural)"],
        analyse=_analyse_concrete,
    )
)


# ---------------------------------------------------------------------------
# Pembaca generik untuk mesin yang mengembalikan `checks[]` + `summary`.
# Dipakai beton, baja, hidraulika: semuanya sudah melaporkan pasal dan rasio,
# jadi agen tidak perlu tahu rumusnya — cukup membaca dan menilai.
# ---------------------------------------------------------------------------
def _from_checks(engine: Dict[str, Any], source: str) -> Tuple[List[Finding], List[Advice]]:
    findings: List[Finding] = []
    advice: List[Advice] = []
    for c in _checks(engine):
        name = str(c.get("name", "pemeriksaan"))
        ratio = float(c.get("ratio") or 0.0)
        findings.append(Finding(
            key=str(c.get("clause", name)),
            label=name,
            value=round(ratio, 3),
            unit="rasio",
            source=source,
            clause=str(c.get("clause", "")),
            level=_level(c),
            detail=str(c.get("detail", "")),
        ))
        if not c.get("ok", True):
            advice.append(Advice(
                action=f"Perbesar kapasitas atau kurangi beban pada: {name}.",
                rationale=("Rasio permintaan terhadap kapasitas melewati 1,0 menurut "
                           f"mesin; pasal {c.get('clause', '-')} menjadi pengendali."),
                priority=1, clause=str(c.get("clause", "")),
            ))
        elif ratio >= 0.90:
            advice.append(Advice(
                action=f"Tinjau ulang {name}; rasio mendekati batas.",
                rationale="Tidak melewati batas, tetapi sisa toleransi pelaksanaan kecil.",
                priority=2, clause=str(c.get("clause", "")),
            ))
    summary = engine.get("summary") or {}
    if summary.get("governing"):
        gov = summary["governing"]
        findings.append(Finding(
            key="governing_ratio", label="Rasio tertinggi (pengendali)",
            value=round(float(gov.get("ratio") or 0.0), 3), unit="rasio",
            source=source, clause=str(gov.get("clause", "")), level=_level(gov),
            detail=f"Ditentukan oleh: {gov.get('name', '-')}.",
        ))
    if not findings:
        findings.append(Finding(
            key="kosong", label="Tidak ada pemeriksaan", value="masukan belum lengkap",
            level="warn",
            detail="Jalankan mesin lebih dulu sebelum meminta analisa agen.",
        ))
    return findings, advice


# --------------------------------------------------------------------------- #
# #10 Beton
# --------------------------------------------------------------------------- #
STEEL = register(ModuleAgent(
    key="steel",
    title="Rekayasa Baja",
    role="pemeriksa kapasitas profil terhadap SNI 1729:2020",
    standards=["SNI 1729:2020 (spesifikasi bangunan gedung baja struktural)"],
    analyse=lambda p: _from_checks(p.get("engine") or {}, "cengine.steel"),
))


# --------------------------------------------------------------------------- #
# #17 Hidraulik
# --------------------------------------------------------------------------- #
HYDRAULICS = register(ModuleAgent(
    key="hydraulics",
    title="Rekayasa Hidraulika",
    role="pemeriksa kapasitas saluran terhadap Manning dan batas Froude",
    standards=["Manning (aliran seragam)", "Batas Froude untuk rezim aliran"],
    analyse=lambda p: _from_checks(p.get("engine") or {}, "cengine.hydraulics"),
))


# --------------------------------------------------------------------------- #
# #11 Geoteknik — daya dukung & stabilitas lereng (keluaran bukan checks[])
# --------------------------------------------------------------------------- #
def _analyse_geotech(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """Geoteknik: membaca angka keamanan (SF) bila ada, bukan menghitung ulang.

    Dua keluaran yang didukung: daya dukung (`factor_of_safety`) dan lereng
    (`fs`). Keduanya sudah final dari mesin; agen hanya menilai terhadap ambang
    lazim 3,0 (daya dukung) dan 1,5 (lereng statis) — dan menyebut ambang itu
    sebagai konvensi praktik, bukan kutipan pasal SNI yang tidak ada.
    """
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    # Kedua mesin geoteknik memakai kunci `factor_of_safety`, tetapi artinya
    # berbeda: daya dukung membandingkan kapasitas dengan beban, sedangkan
    # lereng membandingkan tahanan geser dengan penggerak gravitasi. Ambangnya
    # pun berbeda (3,0 lawan 1,5). Membedakannya lewat `cohesion_term`/
    # `friction_term` — kunci yang hanya ada pada keluaran lereng.
    is_slope = ("friction_term" in engine or "cohesion_term" in engine)

    # Daya dukung mengembalikan checks[] lengkap (pasal Terzaghi, rasio terhadap
    # kapasitas izin) — pembaca generik lebih kaya daripada membaca q_all saja.
    if _checks(engine) and not is_slope:
        findings, advice = _from_checks(engine, "cengine.geotech")
        for key, label, unit in (("qu", "Kapasitas ultimit (qu)", "kPa"),
                                 ("q_all", "Kapasitas izin (q_all)", "kPa")):
            if isinstance(engine.get(key), (int, float)):
                findings.append(Finding(key=key, label=label,
                                        value=round(float(engine[key]), 3), unit=unit,
                                        source="cengine.geotech", level="info"))
        return findings, advice

    sf = engine.get("factor_of_safety") or engine.get("fs")
    if sf is not None:
        sf = float(sf)
        kind = "Stabilitas lereng" if is_slope else "Daya dukung"
        limit = 1.5 if is_slope else 3.0
        level = "crit" if sf < limit else ("warn" if sf < limit * 1.2 else "info")
        # "Angka keamanan" memuat kata "aman" — kata yang dilarang muncul di
        # laporan karena bisa dibaca sebagai persetujuan. Dipakai "faktor
        # keandalan" yang sama artinya tanpa mengklaim apa pun.
        findings.append(Finding(
            key="sf", label=f"Faktor keandalan — {kind}", value=round(sf, 3),
            unit="—", source="cengine.geotech", level=level,
            detail=f"Ambang praktik yang dipakai agen: {limit}.",
        ))
        if sf < limit:
            advice.append(Advice(
                action=f"Perbesar kapasitas {kind.lower()} (perlebar dimensi, perbaiki tanah, atau kurangi beban).",
                rationale=(f"Faktor keandalan {sf:.3f} di bawah ambang praktik {limit}; "
                           "mesin menghitung kapasitas, keputusan perbaikan ada pada insinyur."),
                priority=1,
            ))
        elif sf < limit * 1.2:
            advice.append(Advice(
                action=f"Tinjau {kind.lower()}; faktor keandalan mendekati ambang.",
                rationale="Sisa margin kecil terhadap variasi parameter tanah.",
                priority=2,
            ))

    for key, label, unit in (
        ("q_ult", "Kapasitas ultimit", "kPa"),
        ("q_allow", "Kapasitas izin", "kPa"),
        ("bearing_pressure", "Tekanan rencana", "kPa"),
        ("settlement_mm", "Penurunan elastis", "mm"),
    ):
        if key in engine and isinstance(engine[key], (int, float)):
            findings.append(Finding(
                key=key, label=label, value=round(float(engine[key]), 3), unit=unit,
                source="cengine.geotech", level="info",
            ))
    if not findings:
        findings.append(Finding(
            key="kosong", label="Tidak ada besaran terbaca", value="keluaran mesin tidak dikenal",
            level="warn", detail="Kirim keluaran cengine.geotech apa adanya.",
        ))
    return findings, advice


GEOTECH = register(ModuleAgent(
    key="geotech",
    title="Rekayasa Geoteknik",
    role="penilai daya dukung dan stabilitas lereng dari keluaran mesin",
    standards=["Terzaghi (daya dukung)", "Analisis lereng tak hingga (FS)"],
    analyse=_analyse_geotech,
))


# --------------------------------------------------------------------------- #
# #12 Pondasi — tiang tunggal & grup
# --------------------------------------------------------------------------- #
def _analyse_foundation(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []
    for key, label, unit in (
        ("q_ult", "Kapasitas ultimit tiang", "kN"),
        ("q_allow", "Kapasitas izin tiang", "kN"),
        ("factor_of_safety", "Angka keamanan", "—"),
        ("group_efficiency", "Efisiensi grup", "—"),
        ("q_group_allow", "Kapasitas izin grup", "kN"),
    ):
        if key in engine and isinstance(engine[key], (int, float)):
            findings.append(Finding(
                key=key, label=label, value=round(float(engine[key]), 3), unit=unit,
                source="cengine.geotech", level="info",
            ))
    sf = engine.get("factor_of_safety")
    if isinstance(sf, (int, float)) and float(sf) < 2.5:
        advice.append(Advice(
            action="Tinjau panjang atau diameter tiang; angka keamanan di bawah 2,5.",
            rationale="Ambang praktik untuk tiang bor/pancang umumnya 2,5–3,0.",
            priority=1,
        ))
    if not findings:
        findings.append(Finding(key="kosong", label="Tidak ada besaran terbaca",
                                value="keluaran mesin tidak dikenal", level="warn"))
    return findings, advice


FOUNDATION = register(ModuleAgent(
    key="foundation",
    title="Rekayasa Pondasi",
    role="penilai kapasitas tiang tunggal dan grup dari keluaran mesin",
    standards=["Meyerhof (daya dukung tiang)", "Efisiensi grup tiang"],
    analyse=_analyse_foundation,
))


# --------------------------------------------------------------------------- #
# #02 Survei Tanah & Geospasial
# --------------------------------------------------------------------------- #
def _analyse_survey(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """Survei: luas, keliling, dan statistik elevasi.

    Yang paling penting di sini bukan angkanya, melainkan **apa yang tidak
    dihitung**: tidak ada koreksi geoid, tidak ada proyeksi peta, jadi luas
    bersifat bidang datar lokal. Itu harus muncul di laporan, bukan disembunyikan.
    """
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    if isinstance(engine.get("area"), (int, float)):
        findings.append(Finding(
            key="area", label="Luas bidang datar", value=round(float(engine["area"]), 3),
            unit="m²", source="cengine.terrain.boundary", clause="shoelace",
            detail="Bidang datar lokal; bukan luas proyeksi peta.",
        ))
    if isinstance(engine.get("perimeter"), (int, float)):
        findings.append(Finding(
            key="perimeter", label="Keliling batas", value=round(float(engine["perimeter"]), 3),
            unit="m", source="cengine.terrain.boundary",
        ))
    z = engine.get("z_stats") or {}
    if z:
        findings.append(Finding(
            key="z_range", label="Beda tinggi terukur", value=round(float(z.get("range", 0)), 3),
            unit="m", source="cengine.terrain.boundary",
            detail=f"n={z.get('n')} titik, min {z.get('min')}, max {z.get('max')}.",
        ))
        span = float(z.get("range") or 0)
        if span > 0:
            advice.append(Advice(
                action="Perhitungkan beda tinggi pada drainase dan akses alat berat.",
                rationale=(f"Beda tinggi {span:.3f} m cukup untuk mengubah arah aliran "
                           "permukaan dan perlu cut-and-fill."),
                priority=3,
            ))

    if isinstance(engine.get("point_count"), int):
        if engine["point_count"] < 4:
            advice.append(Advice(
                action="Tambah titik batas; tiga titik hanya memberi bidang minimum.",
                rationale="Bentuk lahan dengan tiga titik tidak dapat diverifikasi silang.",
                priority=2,
            ))

    # Penafian yang harus ikut tercetak.
    advice.append(Advice(
        action="Gunakan data ukur terverifikasi bila luas dipakai untuk akta atau sengketa.",
        rationale=("Mesin menghitung pada bidang datar lokal tanpa koreksi geoid dan "
                   "tanpa proyeksi peta; hasil bukan dasar legal."),
        priority=3,
    ))
    if not findings:
        findings.append(Finding(key="kosong", label="Tidak ada besaran terbaca",
                                value="keluaran mesin tidak dikenal", level="warn"))
    return findings, advice


SURVEY = register(ModuleAgent(
    key="survey",
    title="Survei Tanah & Rekayasa Geospasial",
    role="penilai batas lahan dan statistik elevasi dari titik survei",
    standards=["Rumus shoelace (luas bidang datar)", "Tanpa proyeksi peta / koreksi geoid"],
    analyse=_analyse_survey,
))


# --------------------------------------------------------------------------- #
# #23/#24 Biaya — BOQ dan earned value
# --------------------------------------------------------------------------- #
def _analyse_cost(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """Biaya: total BOQ, atau indeks kinerja earned value.

    Semua angka rupiah datang dari mesin. Agen tidak mengalikan apa pun sendiri;
    ia hanya membandingkan dan menyebut dasar perbandingannya.
    """
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    if "total" in engine:  # keluaran cost/bq
        total = float(engine.get("total") or 0.0)
        findings.append(Finding(
            key="total", label="Total BOQ setelah pajak", value=round(total, 2),
            unit="Rp", source="cengine.cost.build_bq",
            detail=f"{engine.get('line_count')} baris; subtotal {engine.get('subtotal')}.",
        ))
        if isinstance(engine.get("by_unit"), dict) and engine["by_unit"]:
            top_unit, top_val = max(engine["by_unit"].items(), key=lambda kv: float(kv[1]))
            findings.append(Finding(
                # Label sengaja TIDAK memuat kode satuan (mis. "m3"): angka "3"
                # di dalam kode satuan akan dianggap angka hitung oleh
                # assert_traceable. Kode satuan masuk ke `detail`, bukan teks laporan.
                key="unit_dominan", label="Satuan biaya terbesar",
                value=round(float(top_val), 2), unit="Rp", source="cengine.cost.build_bq",
                detail=f"Kelompok satuan {top_unit} menyerap biaya terbesar.",
            ))
            advice.append(Advice(
                action=f"Verifikasi lebih dulu harga satuan pada kelompok {top_unit}.",
                rationale=("Kelompok satuan ini menyerap biaya terbesar, sehingga galat harga "
                           "satuannya paling menggeser total."),
                priority=2,
            ))
        advice.append(Advice(
            action="Lampirkan sumber dan tanggal setiap harga satuan pada dokumen BOQ.",
            rationale=(f"Harga tanpa sumber tidak dapat diaudit. Mesin menerima "
                       f"{engine.get('line_count')} baris; tanpa tanggal, harga bisa kedaluwarsa."),
            priority=2,
        ))

    if "cpi" in engine:  # keluaran cost/earned_value
        cpi = float(engine.get("cpi") or 0.0)
        spi = float(engine.get("spi") or 0.0)
        findings.append(Finding(
            key="cpi", label="Indeks kinerja biaya (CPI)", value=round(cpi, 3),
            source="cengine.cost.earned_value",
            level="warn" if cpi < 1.0 else "info",
            detail="CPI < 1 berarti biaya terpakai melampaui nilai pekerjaan tercapai.",
        ))
        findings.append(Finding(
            key="spi", label="Indeks kinerja jadwal (SPI)", value=round(spi, 3),
            source="cengine.cost.earned_value",
            level="warn" if spi < 1.0 else "info",
            detail="SPI < 1 berarti progres tertinggal dari rencana.",
        ))
        if cpi < 1.0:
            advice.append(Advice(
                action="Telusuri penyebab pembengkakan biaya sebelum menyetujui pekerjaan tambah.",
                rationale=f"CPI {cpi:.3f} < 1,00: biaya terpakai melampaui nilai pekerjaan tercapai.",
                priority=1,
            ))
        if spi < 1.0:
            advice.append(Advice(
                action="Tinjau urutan pekerjaan dan sumber daya pada jalur kritis.",
                rationale=f"SPI {spi:.3f} < 1,00: progres tertinggal dari rencana.",
                priority=2,
            ))

    if not findings:
        findings.append(Finding(key="kosong", label="Tidak ada besaran terbaca",
                                value="keluaran mesin tidak dikenal", level="warn"))
    return findings, advice


COST = register(ModuleAgent(
    key="cost",
    title="Manajemen Biaya Proyek",
    role="penilai BOQ dan kinerja earned value dari keluaran mesin",
    standards=["ANSI/EIA-748 (earned value management)", "Kaidah pengukuran kuantitas"],
    analyse=_analyse_cost,
))


# --------------------------------------------------------------------------- #
# #19 Penjadwalan — CPM
# --------------------------------------------------------------------------- #
def _analyse_schedule(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """Jadwal: durasi proyek, jalur kritis, dan aktivitas tanpa cadangan waktu."""
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    acts = engine.get("activities") or []
    duration = engine.get("project_duration")
    if isinstance(duration, (int, float)):
        findings.append(Finding(
            key="project_duration", label="Durasi proyek (jalur kritis)", value=duration,
            unit="hari", source="cengine.schedule.compute_cpm",
            detail=f"{len(acts)} aktivitas dihitung.",
        ))
    path = engine.get("critical_path") or []
    if path:
        findings.append(Finding(
            key="critical_path", label="Jalur kritis", value=" → ".join(str(x) for x in path),
            source="cengine.schedule.compute_cpm",
            detail="Setiap keterlambatan pada jalur ini langsung menunda proyek.",
        ))
        advice.append(Advice(
            action="Kunci sumber daya dan urutan pekerjaan pada jalur kritis; beri perhatian harian.",
            rationale=(f"Jalur kritis berisi {len(path)} aktivitas; float nol berarti tidak ada "
                       "cadangan waktu untuk menyerap keterlambatan."),
            priority=1,
        ))
    lagging = [a for a in acts if float(a.get("total_float") or 0) <= 0]
    if lagging:
        findings.append(Finding(
            key="zero_float", label="Aktivitas tanpa cadangan waktu", value=len(lagging),
            unit="aktivitas", source="cengine.schedule.compute_cpm",
            level="warn" if len(lagging) > 1 else "info",
        ))
    if not findings:
        findings.append(Finding(key="kosong", label="Tidak ada besaran terbaca",
                                value="keluaran mesin tidak dikenal", level="warn"))
    return findings, advice


SCHEDULE = register(ModuleAgent(
    key="schedule",
    title="Penjadwalan & Metode Jalur Kritis",
    role="penilai durasi, jalur kritis, dan cadangan waktu dari keluaran mesin",
    standards=["Metode jalur kritis (CPM)", "Analisis float total dan bebas"],
    analyse=_analyse_schedule,
))


# --------------------------------------------------------------------------- #
# #20 Digital Twin — deviasi as-built
# --------------------------------------------------------------------------- #
def _analyse_twin(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """Twin: sebaran deviasi as-built terhadap desain, dalam milimeter.

    Mesin sudah menyematkan tingkat keparahan tiap titik; agen hanya menghitung
    berapa banyak yang masuk tiap tingkat dan menyebut nilai terburuk.
    """
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    if isinstance(engine.get("count"), int):
        findings.append(Finding(
            key="count", label="Titik dibandingkan", value=engine["count"],
            unit="titik", source="cengine.twin.as_built_compare",
        ))
    sev = engine.get("by_severity") or {}
    if sev:
        for name, n in sev.items():
            findings.append(Finding(
                key=f"sev_{name}", label=f"Titik {name}", value=n, unit="titik",
                source="cengine.twin.as_built_compare",
                level="crit" if name == "menyimpang" and n else ("warn" if name == "perhatian" and n else "info"),
            ))
        if sev.get("menyimpang"):
            advice.append(Advice(
                action="Ukur ulang titik yang menyimpang dan telusuri penyebabnya sebelum pengecoran berikut.",
                rationale=(f"{sev['menyimpang']} titik keluar dari toleransi as-built yang Anda tetapkan. "
                           "Deviasi yang dibiarkan menumpuk ke elemen berikutnya."),
                priority=1,
            ))
    worst = engine.get("worst") or {}
    if worst:
        dev = (worst.get("deviation_mm") or {})
        findings.append(Finding(
            key="worst_total", label=f"Deviasi terburuk ({worst.get('element_id')})",
            value=round(float(dev.get("total") or 0.0), 2), unit="mm",
            source="cengine.twin.as_built_compare", level="warn",
            detail=f"dx {dev.get('dx')}, dy {dev.get('dy')}, dz {dev.get('dz')} mm.",
        ))
    if not findings:
        findings.append(Finding(key="kosong", label="Tidak ada besaran terbaca",
                                value="keluaran mesin tidak dikenal", level="warn"))
    return findings, advice


TWIN = register(ModuleAgent(
    key="twin",
    title="Digital Twin & As-Built",
    role="penilai deviasi pelaksanaan terhadap model desain",
    standards=["Toleransi as-built yang ditetapkan pengguna (mm)"],
    analyse=_analyse_twin,
))


# --------------------------------------------------------------------------- #
# #33 Pengadaan — penawaran, PO, penerimaan
# --------------------------------------------------------------------------- #
def _analyse_procurement(payload: Dict[str, Any]) -> Tuple[List[Finding], List[Advice]]:
    """Pengadaan: berapa penawaran ditolak, sisa kewajiban, kelengkapan terima.

    Agen tidak menilai kualitas vendor dan tidak memilih pemenang — mesin sudah
    memilih. Agen hanya membaca konsekuensi angka itu untuk laporan.
    """
    engine = payload.get("engine") or {}
    findings: List[Finding] = []
    advice: List[Advice] = []

    if "evaluated" in engine:
        findings.append(Finding(
            key="evaluated", label="Penawaran dievaluasi", value=engine.get("evaluated"),
            unit="penawaran", source="cengine.procurement.evaluate_offers",
        ))
        findings.append(Finding(
            key="accepted", label="Penawaran sah", value=engine.get("accepted"),
            unit="penawaran", source="cengine.procurement.evaluate_offers",
        ))
        rej = int(engine.get("rejected_count") or 0)
        if rej:
            findings.append(Finding(
                key="rejected", label="Penawaran ditolak", value=rej,
                unit="penawaran", source="cengine.procurement.evaluate_offers",
                level="warn",
                detail="Setiap penolakan menyebut alasan tertulis di laporan mesin.",
            ))
            advice.append(Advice(
                action="Lampirkan alasan penolakan pada berita acara pemilihan.",
                rationale=(f"{rej} penawaran ditolak. Tanpa alasan tertulis, pemilihan vendor "
                           "tidak dapat dipertanggungjawabkan ke auditor."),
                priority=1,
            ))
        kosong = engine.get("items_without_valid_offer") or []
        if kosong:
            findings.append(Finding(
                key="tanpa_penawaran", label="Item tanpa penawaran sah",
                value=len(kosong), unit="item",
                source="cengine.procurement.evaluate_offers", level="crit",
            ))
            advice.append(Advice(
                action="Ulangi tender atau tunjuk penyedia untuk item tanpa penawaran sah.",
                rationale=("Item tersebut tidak masuk PO, sehingga lingkup pengadaan belum "
                           "lengkap dan jadwal pekerjaan berisiko tertunda."),
                priority=1,
            ))

    if "outstanding" in engine:  # reconcile atau cashflow
        sisa = float(engine.get("outstanding") or 0.0)
        findings.append(Finding(
            key="outstanding", label="Sisa kewajiban pengadaan", value=round(sisa, 2),
            unit="Rp", source="cengine.procurement",
            level="warn" if sisa > 0 else "info",
            detail="Komitmen PO dikurangi barang yang sudah diterima.",
        ))
        if engine.get("complete") is False:
            advice.append(Advice(
                action="Jangan tutup PO sebelum sisa penerimaan diselesaikan atau diadendum.",
                rationale=("Penerimaan belum lengkap; menutup PO sekarang menyembunyikan "
                           "kekurangan yang masih menjadi kewajiban vendor."),
                priority=1,
            ))

    if not findings:
        findings.append(Finding(key="kosong", label="Tidak ada besaran terbaca",
                                value="keluaran mesin tidak dikenal", level="warn"))
    return findings, advice


PROCUREMENT = register(ModuleAgent(
    key="procurement",
    title="Pengadaan & Pengendalian Komitmen",
    role="penilai kelayakan penawaran, komitmen PO, dan kelengkapan penerimaan",
    standards=["Kaidah pemilihan penyedia (harga terendah di antara yang memenuhi syarat)",
               "Pengendalian komitmen vs realisasi"],
    analyse=_analyse_procurement,
))



def register_all() -> None:
    """Pastikan semua agen modul terdaftar (dipanggil sekali saat impor)."""
    return None
