"""#27 Kopilot AI teknik — analisis deterministik, BUKAN model bahasa.

Repo ini tidak memuat LLM, dan modul ini tidak berpura-pura menjadi LLM.
Yang dikerjakan: pemeriksaan berbasis aturan terhadap keluaran solver dan model
struktur, lalu menyusun **saran** yang dapat dilacak.

Hukum produk yang ditegakkan modul ini (dan diuji otomatis):

    Kopilot HANYA boleh menyarankan.
    Kopilot TIDAK PERNAH menyatakan struktur aman, layak, atau boleh dipakai.

Karena itu ``FORBIDDEN_CLAIMS`` diperiksa pada setiap keluaran; pelanggaran
melempar galat, bukan sekadar peringatan. Kesimpulan akhir selalu "perlu
peninjauan insinyur penanggung jawab".
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence

__all__ = [
    "CopilotError",
    "Finding",
    "check_model",
    "review_analysis",
    "suggest_alternatives",
    "assert_no_safety_claim",
    "DEMO_CASE",
]

# Frasa yang DILARANG muncul sebagai pernyataan kopilot.
FORBIDDEN_CLAIMS = (
    "aman",
    "selamat",
    "layak pakai",
    "boleh dipakai",
    "boleh dibangun",
    "terjamin",
    "tidak perlu diperiksa",
)

CLOSING = (
    "Kesimpulan: saran ini bukan persetujuan. Keputusan akhir wajib diambil "
    "insinyur penanggung jawab setelah memeriksa model dan asumsi."
)

_SEVERITY_ORDER = {"info": 0, "saran": 1, "peringatan": 2, "kritis": 3}


class CopilotError(ValueError):
    """Keluaran kopilot melanggar aturan produk."""


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str          # info | saran | peringatan | kritis
    message: str
    basis: str             # bukti angka / lokasi
    suggestion: str

    def __post_init__(self) -> None:
        if self.severity not in _SEVERITY_ORDER:
            raise CopilotError(f"severity tidak dikenal: {self.severity}")
        if not self.message.strip():
            raise CopilotError(f"temuan {self.code}: pesan kosong")


def _as_dict(f: Finding) -> Dict[str, str]:
    return {
        "code": f.code,
        "severity": f.severity,
        "message": f.message,
        "basis": f.basis,
        "suggestion": f.suggestion,
    }


def assert_no_safety_claim(payload: object) -> None:
    """Tolak keluaran yang menyatakan aman/terjamin (aturan produk)."""
    text = _flatten(payload).lower()
    for phrase in FORBIDDEN_CLAIMS:
        idx = text.find(phrase)
        while idx != -1:
            window = text[max(0, idx - 50): idx + len(phrase) + 50]
            negated = ("tidak" in window or "bukan" in window
                       or "belum" in window or "tak " in window)
            if not negated:
                raise CopilotError(
                    f"Keluaran kopilot menyatakan '{phrase}' tanpa penyangkalan: "
                    f"...{window.strip()}..."
                )
            idx = text.find(phrase, idx + 1)


def _flatten(obj: object) -> str:
    parts: List[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, (list, tuple, set)):
            for v in node:
                walk(v)
        elif isinstance(node, str):
            parts.append(node)

    walk(obj)
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Pemeriksaan model struktur (tanpa solver)
# ---------------------------------------------------------------------------
def check_model(model: object) -> Dict[str, object]:
    """Periksa kelengkapan & kestabilan model SEBELUM dianalisis.

    Menerima objek ``StructuralModel`` (duck-typed) agar tidak menambah impor
    melingkar.
    """
    findings: List[Finding] = []

    nodes = getattr(model, "nodes", {}) or {}
    members = getattr(model, "members", {}) or {}
    materials = getattr(model, "materials", {}) or {}
    sections = getattr(model, "sections", {}) or {}

    if not nodes:
        findings.append(Finding(
            "M-001", "kritis", "Model tidak memiliki simpul.",
            "nodes kosong", "Tambahkan simpul sebelum analisis.",
        ))
    if not members:
        findings.append(Finding(
            "M-002", "kritis", "Model tidak memiliki batang.",
            "members kosong", "Tambahkan batang dan hubungkan ke simpul.",
        ))

    # Referensi menggantung
    for mid, mem in members.items():
        if mem.ni not in nodes:
            findings.append(Finding(
                "M-003", "kritis", f"Batang {mid} menunjuk simpul awal yang tidak ada.",
                f"ni={mem.ni}", "Perbaiki konektivitas batang.",
            ))
        if mem.nj not in nodes:
            findings.append(Finding(
                "M-004", "kritis", f"Batang {mid} menunjuk simpul akhir yang tidak ada.",
                f"nj={mem.nj}", "Perbaiki konektivitas batang.",
            ))
        if mem.material_id not in materials:
            findings.append(Finding(
                "M-005", "kritis", f"Batang {mid}: material '{mem.material_id}' tidak ada.",
                f"material_id={mem.material_id}", "Definisikan material atau ganti referensi.",
            ))
        if mem.section_id not in sections:
            findings.append(Finding(
                "M-006", "kritis", f"Batang {mid}: penampang '{mem.section_id}' tidak ada.",
                f"section_id={mem.section_id}", "Definisikan penampang atau ganti referensi.",
            ))
        # panjang nol -> kekakuan tak hingga
        a = nodes.get(mem.ni)
        b = nodes.get(mem.nj)
        if a is not None and b is not None:
            L = math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))
            if L <= 1e-9:
                findings.append(Finding(
                    "M-007", "kritis", f"Batang {mid} memiliki panjang nol.",
                    f"L={L:g}", "Pisahkan simpul atau hapus batang.",
                ))

    # Tumpuan: apakah ada minimal satu tumpuan penuh?
    restrained = [
        n for n in nodes.values()
        if any(getattr(n, "restraint", []))
    ]
    if nodes and not restrained:
        findings.append(Finding(
            "M-010", "kritis", "Tidak ada simpul yang ditumpu.",
            "semua restraint False",
            "Tambahkan tumpuan; tanpa tumpuan sistem bergerak bebas (mekanisme).",
        ))

    # Mekanisme bidang: simpul pada satu garis lurus dengan tumpuan rol sejajar
    if nodes and restrained:
        xs = {round(n.x, 6) for n in nodes.values()}
        ys = {round(n.y, 6) for n in nodes.values()}
        if len(xs) == 1 or len(ys) == 1:
            findings.append(Finding(
                "M-011", "peringatan",
                "Seluruh simpul segaris; model kemungkinan hanya rangka batang bidang.",
                f"jumlah x unik={len(xs)}, y unik={len(ys)}",
                "Periksa apakah ada bidang lain yang belum dimodelkan.",
            ))

    # Asumsi yang harus disebut
    findings.append(Finding(
        "A-001", "info",
        "Analisis memakai teori elastis linier (orde pertama).",
        "metode solver: direct stiffness",
        "Untuk struktur langsing, periksa efek orde kedua secara terpisah.",
    ))
    findings.append(Finding(
        "A-002", "info",
        "Faktor beban dan kombinasi tidak ditetapkan modul ini.",
        "belum ada kombinasi beban pada masukan",
        "Terapkan kombinasi sesuai standar yang berlaku sebelum desain.",
    ))

    return _wrap(findings, context={"nodes": len(nodes), "members": len(members)})


# ---------------------------------------------------------------------------
# Tinjauan hasil analisis
# ---------------------------------------------------------------------------
def review_analysis(result: object, *, drift_limit: Optional[float] = None) -> Dict[str, object]:
    """Tinjau keluaran solver: status, perpindahan, reaksi, gaya batang."""
    findings: List[Finding] = []
    status = str(getattr(result, "solver_status", "unknown"))

    if status == "singular-matrix":
        findings.append(Finding(
            "S-001", "kritis",
            "Matriks kekakuan singular — model tidak stabil (mekanisme).",
            "solver_status='singular-matrix'",
            "Tambahkan tumpuan/pengaku; jangan memakai hasil ini untuk desain.",
        ))
    elif status != "converged":
        findings.append(Finding(
            "S-002", "peringatan", f"Solver berhenti dengan status '{status}'.",
            f"solver_status='{status}'", "Periksa masukan dan ulangi analisis.",
        ))

    max_disp = float(getattr(result, "max_displacement", 0.0) or 0.0)
    if drift_limit is not None and drift_limit > 0 and max_disp > drift_limit:
        findings.append(Finding(
            "S-010", "peringatan",
            "Perpindahan maksimum melampaui batas yang ditetapkan pengguna.",
            f"max_disp={max_disp:.6g} m > batas {drift_limit:.6g} m",
            "Tinjau kekakuan atau batas layan yang dipakai; batas berasal dari pengguna.",
        ))

    forces = getattr(result, "member_forces", {}) or {}
    if forces:
        axial = {k: abs(getattr(v, "axial_i", 0.0)) for k, v in forces.items()}
        moment = {k: max(abs(getattr(v, "moment_z_i", 0.0)), abs(getattr(v, "moment_z_j", 0.0)))
                  for k, v in forces.items()}
        top_axial = max(axial, key=axial.get)
        top_moment = max(moment, key=moment.get)
        findings.append(Finding(
            "S-020", "info",
            f"Batang dengan gaya aksial terbesar: {top_axial}.",
            f"N = {axial[top_axial]:.6g} N",
            "Periksa batang ini untuk tekuk bila tekan.",
        ))
        findings.append(Finding(
            "S-021", "info",
            f"Batang dengan momen terbesar: {top_moment}.",
            f"M = {moment[top_moment]:.6g} N·m",
            "Periksa kapasitas lentur batang ini terhadap standar desain.",
        ))
        if any(getattr(v, "axial_i", 0.0) < -1e-6 for v in forces.values()):
            findings.append(Finding(
                "S-022", "saran",
                "Terdapat batang dengan gaya aksial tekan.",
                "min(axial_i) < 0",
                "Periksa tekuk (Euler) dan panjang efektif batang tekan.",
            ))

    reactions = getattr(result, "reactions", {}) or {}
    if reactions:
        total_v = sum(v[1] for v in reactions.values() if len(v) > 1)
        findings.append(Finding(
            "S-030", "info",
            "Rekap reaksi vertikal dihitung dari keluaran solver.",
            f"ΣR_y = {total_v:.6g} N pada {len(reactions)} tumpuan",
            "Cocokkan dengan total beban vertikal sebagai pemeriksaan mandiri.",
        ))

    return _wrap(findings, context={
        "solver_status": status,
        "dof_count": int(getattr(result, "dof_count", 0) or 0),
        "max_displacement": max_disp,
    })


# ---------------------------------------------------------------------------
# Saran alternatif
# ---------------------------------------------------------------------------
def suggest_alternatives(*, max_displacement: float, span: float,
                         current_section: Optional[str] = None) -> Dict[str, object]:
    """Saran alternatif berbasis rasio lendutan — tanpa mengklaim kelayakan.

    Ambang (1/250 dan 1/360) lazim dipakai sebagai batas layan, tetapi modul
    menyebutnya sebagai **rujukan**, bukan keputusan.
    """
    if span <= 0:
        raise CopilotError("bentang harus > 0")
    if max_displacement < 0:
        raise CopilotError("perpindahan tidak boleh negatif")

    ratio = span / max_displacement if max_displacement > _EPS else None
    findings: List[Finding] = []

    if ratio is None:
        findings.append(Finding(
            "L-001", "info", "Perpindahan dapat diabaikan pada presisi mesin.",
            f"L/delta > {1/ _EPS:g}", "Tidak ada saran lendutan.",
        ))
    else:
        findings.append(Finding(
            "L-002", "info",
            "Rasio lendutan dihitung terhadap bentang yang diberikan.",
            f"L/δ = {ratio:.1f} (L={span:g} m, δ={max_displacement:g} m)",
            "Bandingkan dengan batas layan yang Anda gunakan.",
        ))
        if ratio < 250:
            findings.append(Finding(
                "L-010", "variansi" if False else "saran",
                "Lendutan relatif besar terhadap bentang.",
                f"L/δ = {ratio:.1f} < rujukan 1/250",
                "Pertimbangkan menambah tinggi penampang, mengurangi bentang, "
                "atau menambah tumpuan — lalu analisis ulang.",
            ))
        if ratio < 360:
            findings.append(Finding(
                "L-011", "info",
                "Rujukan yang lebih ketat (1/360) juga terlampaui.",
                f"L/δ = {ratio:.1f} < 360",
                "Periksa persyaratan layan pada standar/fungsi bangunan Anda.",
            ))

    if current_section:
        findings.append(Finding(
            "L-020", "info",
            f"Penampang saat ini ditinjau: {current_section}.",
            "masukan pengguna",
            "Alternatif yang disarankan harus dihitung ulang kekuatannya, "
            "bukan dipilih langsung.",
        ))

    alternatives = [
        {
            "option": "Perbesar tinggi penampang",
            "effect": "menambah I → lendutan turun kira-kira sebanding pangkat tiga tinggi",
            "check": "hitung ulang kapasitas lentur & geser",
        },
        {
            "option": "Kurangi bentang efektif (tambah tumpuan)",
            "effect": "lendutan turun tajam, momen juga berubah",
            "check": "periksa distribusi momen dan reaksi baru",
        },
        {
            "option": "Tambah kekangan ujung",
            "effect": "mengurangi lendutan, menambah momen ujung",
            "check": "periksa putaran sudut dan momen tumpuan",
        },
    ]

    return _wrap(findings, context={"ratio": ratio, "alternatives": alternatives})


_EPS = 1e-12


# ---------------------------------------------------------------------------
def _wrap(findings: Sequence[Finding], *, context: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    rows = [_as_dict(f) for f in findings]
    rows.sort(key=lambda r: _SEVERITY_ORDER[str(r["severity"])], reverse=True)
    counts: Dict[str, int] = {k: 0 for k in _SEVERITY_ORDER}
    for r in rows:
        counts[str(r["severity"])] += 1

    payload: Dict[str, object] = {
        "findings": rows,
        "count": len(rows),
        "by_severity": counts,
        "requires_review": counts["kritis"] > 0 or counts["peringatan"] > 0,
        "closing": CLOSING,
        "notes": [
            "Analisis berbasis aturan deterministik — bukan model bahasa.",
            "Saran harus dihitung ulang oleh insinyur penanggung jawab.",
            "Kopilot tidak pernah menyatakan struktur aman atau layak pakai.",
        ],
    }
    if context:
        payload["context"] = context
    assert_no_safety_claim(payload)
    return payload


DEMO_CASE: Dict[str, str] = {
    "description": "Kasus demo: model tanpa tumpuan pada satu sisi",
    "expected": "temuan kritis M-010 bila tidak ada tumpuan",
}
