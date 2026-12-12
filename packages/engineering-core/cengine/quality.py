"""Kendali mutu & inspeksi, serta keselamatan kerja (HSE).

Modul ini TIDAK mengarang nilai target. Yang dikerjakan adalah aritmetika
yang dapat diperiksa: penerimaan uji, kelengkapan inspeksi, dan skor risiko.

Kendali mutu (#25)
    * AcceptanceSampling — uji terima berdasarkan rencana sampel (n, c) dan
      jumlah cacat yang ditemukan. Keputusan: terima / tolak.
    * InspectionChecklist — daftar butir inspeksi dengan status nyata;
      kelengkapan dihitung, bukan diklaim.
    * concrete_strength_class — kelas kuat tekan dari hasil uji silinder/hammer
      terhadap kuat rencana (persentase, bukan vonis "aman").

Keselamatan (#26)
    * risk_score — matriks kekerapan × keparahan (5×5) dengan tingkat yang
      dapat dipertanggungjawabkan.
    * hazard_register — daftar bahaya, skor, dan tingkat pengendalian.
    * ppe_matrix — alat pelindung diri wajib per jenis pekerjaan.

Batas yang dinyatakan terbuka:
    * rencana sampel harus dari standar/spesifikasi pengguna (AQL ditentukan
      pengguna, bukan modul ini);
    * ambang risiko memakai matriks 5×5 yang lazim, bukan angka wajib regulasi;
    * tidak ada klaim "pekerjaan aman" — hanya klasifikasi tingkat risiko.

Satuan: MPa untuk kuat tekan. Skor risiko: bilangan bulat 1..25.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

# ---------------------------------------------------------------------------
# Kendali mutu
# ---------------------------------------------------------------------------
INSPECTION_STATUSES = ("lulus", "gagal", "belum")


@dataclass
class AcceptanceSampling:
    """Uji terima atribut (single sampling).

    ``n`` = ukuran sampel, ``c`` = jumlah maksimum cacat yang masih diterima.
    """
    n: int
    c: int

    def __post_init__(self) -> None:
        if self.n < 1:
            raise ValueError("n (ukuran sampel) minimal 1")
        if self.c < 0:
            raise ValueError("c (batas cacat) tidak boleh negatif")
        if self.c >= self.n:
            raise ValueError("c harus lebih kecil dari n agar rencana bermakna")

    def decide(self, defects: int) -> Dict[str, object]:
        """Keputusan terima/tolak untuk sejumlah cacat yang ditemukan."""
        if defects < 0:
            raise ValueError("jumlah cacat tidak boleh negatif")
        if defects > self.n:
            raise ValueError(f"cacat ({defects}) tidak boleh melebihi ukuran sampel ({self.n})")

        accepted = defects <= self.c
        return {
            "n": self.n, "c": self.c, "defects": defects,
            "accepted": accepted,
            "decision": "terima" if accepted else "tolak",
            "margin": self.c - defects,
            "notes": [
                "Rencana sampel (n, c) adalah masukan pengguna, bukan ditentukan modul ini.",
                "Uji terima atribut tidak menyatakan struktur aman; ia hanya menerima "
                "atau menolak satu lot berdasarkan cacat yang ditemukan.",
            ],
        }


@dataclass
class InspectionItem:
    id: str
    description: str
    status: str = "belum"     # lulus | gagal | belum
    evidence: Optional[str] = None
    witness: Optional[str] = None

    def as_dict(self) -> Dict[str, object]:
        return {
            "id": self.id, "description": self.description, "status": self.status,
            "evidence": self.evidence, "witness": self.witness,
        }


def inspection_summary(items: Sequence[InspectionItem]) -> Dict[str, object]:
    """Kelengkapan & hasil checklist inspeksi.

    Butir "belum" tidak dihitung sebagai lulus — itu inti kejujurannya.
    """
    if not items:
        raise ValueError("Checklist kosong: tidak ada butir untuk diperiksa")

    for it in items:
        if it.status not in INSPECTION_STATUSES:
            raise ValueError(
                f"Butir '{it.id}' berstatus '{it.status}'; yang sah: {', '.join(INSPECTION_STATUSES)}")

    counts = {s: sum(1 for it in items if it.status == s) for s in INSPECTION_STATUSES}
    total = len(items)
    complete = counts["lulus"] + counts["gagal"]
    open_items = counts["belum"]

    # Hanya checklist yang SELESAI dan tanpa kegagalan yang dapat dinyatakan tertutup.
    closed = complete == total and counts["gagal"] == 0

    return {
        "items": [it.as_dict() for it in items],
        "total": total,
        "passed": counts["lulus"],
        "failed": counts["gagal"],
        "open": open_items,
        "complete": complete == total,
        "closed": closed,
        "completion_percent": round(100.0 * complete / total, 1),
        "verdict": (
            "tertutup — semua butir lulus" if closed
            else "ditolak — ada butir gagal" if counts["gagal"]
            else f"terbuka — {open_items} butir belum diperiksa"
        ),
        "notes": [
            "Butir 'belum' tidak dihitung sebagai lulus.",
            "Keputusan akhir tetap milik pengawas/ahli; modul ini hanya merangkum status.",
        ],
    }


def concrete_strength_result(
    *,
    design_strength: float,
    results: Sequence[float],
    min_ratio: float = 0.85,
) -> Dict[str, object]:
    """Ringkas hasil uji kuat tekan terhadap kuat rencana (fc').

    Kriteria yang dipakai di sini SEDERHANA dan dinyatakan terbuka:
      * rata-rata ≥ design_strength
      * setiap nilai ≥ design_strength · min_ratio

    Kriteria penerimaan beton menurut standar memakai beberapa syarat
    berpasangan (mis. rata-rata 3 uji berurutan). Modul ini sengaja tidak
    mengklaim memakai standar itu; ``min_ratio`` harus disesuaikan pengguna.
    """
    if design_strength <= 0:
        raise ValueError("design_strength harus > 0")
    if not results:
        raise ValueError("Butuh minimal satu hasil uji")
    if any(r < 0 for r in results):
        raise ValueError("Hasil uji tidak boleh negatif")
    if not (0 < min_ratio <= 1.0):
        raise ValueError("min_ratio harus dalam (0, 1]")

    avg = sum(results) / len(results)
    lowest = min(results)
    threshold = design_strength * min_ratio

    avg_ok = avg >= design_strength
    each_ok = lowest >= threshold
    accepted = avg_ok and each_ok

    return {
        "design_strength": design_strength,
        "sample_count": len(results),
        "average": round(avg, 2),
        "minimum": round(lowest, 2),
        "threshold_min": round(threshold, 2),
        "average_ok": avg_ok,
        "minimum_ok": each_ok,
        "accepted": accepted,
        "ratio_of_design": round(avg / design_strength, 3),
        "notes": [
            "Kriteria di sini SEDERHANA (rata-rata dan nilai minimum), bukan "
            "prosedur penerimaan lengkap standar beton.",
            "min_ratio default 0.85 adalah masukan yang harus dikonfirmasi pengguna.",
            "Hasil uji harus berasal dari laboratorium; modul ini tidak membuat nilai.",
        ],
    }


def demo_inspection() -> List[InspectionItem]:
    """Checklist inspeksi struktur SINTETIS dengan satu butir terbuka."""
    return [
        InspectionItem("Q1", "Dimensi bekisting sesuai gambar", "lulus", "foto-01", "pengawas A"),
        InspectionItem("Q2", "Tulangan sesuai BBS (diameter & jumlah)", "lulus", "foto-02", "pengawas A"),
        InspectionItem("Q3", "Selimut beton terpasang", "lulus", "foto-03"),
        InspectionItem("Q4", "Sengkang rapat di daerah tumpuan", "gagal", "foto-04", "pengawas B"),
        InspectionItem("Q5", "Slump test dalam toleransi", "belum"),
    ]


# ---------------------------------------------------------------------------
# HSE
# ---------------------------------------------------------------------------
SEVERITY_LABELS = {
    1: "dapat diabaikan",
    2: "ringan",
    3: "sedang",
    4: "berat",
    5: "fatal",
}
LIKELIHOOD_LABELS = {
    1: "sangat jarang",
    2: "jarang",
    3: "mungkin",
    4: "sering",
    5: "hampir pasti",
}


def risk_score(likelihood: int, severity: int) -> Dict[str, object]:
    """Skor risiko 5×5 = L × S (1..25) beserta tingkatnya.

    Ambang tingkat (lazim dipakai, dinyatakan terbuka):
        1–4 rendah, 5–9 sedang, 10–15 tinggi, 16–25 ekstrem
    """
    for name, v in (("likelihood", likelihood), ("severity", severity)):
        if not (1 <= v <= 5):
            raise ValueError(f"{name} harus bilangan bulat 1..5, diterima {v!r}")

    score = likelihood * severity
    if score <= 4:
        level, action = "rendah", "pantau; kendali rutin"
    elif score <= 9:
        level, action = "sedang", "kendali tambahan; tinjau berkala"
    elif score <= 15:
        level, action = "tinggi", "kendali wajib sebelum kerja dimulai"
    else:
        level, action = "ekstrem", "hentikan pekerjaan sampai risiko diturunkan"

    return {
        "likelihood": likelihood, "severity": severity,
        "likelihood_label": LIKELIHOOD_LABELS[likelihood],
        "severity_label": SEVERITY_LABELS[severity],
        "score": score, "level": level, "required_action": action,
        "notes": [
            "Skor = kekerapan × keparahan pada matriks 5×5.",
            "Ambang tingkat adalah konvensi umum, bukan angka wajib regulasi.",
            "Modul ini tidak pernah menyatakan pekerjaan aman; ia mengklasifikasikan risiko.",
        ],
    }


@dataclass
class Hazard:
    id: str
    description: str
    likelihood: int
    severity: int
    control: str = ""

    def score(self) -> Dict[str, object]:
        return risk_score(self.likelihood, self.severity)

    def as_dict(self) -> Dict[str, object]:
        r = self.score()
        return {
            "id": self.id, "description": self.description,
            "likelihood": self.likelihood, "severity": self.severity,
            "score": r["score"], "level": r["level"],
            "required_action": r["required_action"],
            "control": self.control,
        }


def hazard_register(hazards: Sequence[Hazard]) -> Dict[str, object]:
    """Daftar bahaya dengan ringkasan tingkat risiko."""
    if not hazards:
        raise ValueError("Register bahaya kosong")

    rows = [h.as_dict() for h in hazards]
    by_level: Dict[str, int] = {}
    for r in rows:
        by_level[r["level"]] = by_level.get(r["level"], 0) + 1

    highest = max(rows, key=lambda r: r["score"])
    return {
        "hazards": sorted(rows, key=lambda r: -r["score"]),
        "by_level": by_level,
        "highest": highest,
        "count": len(rows),
        "stop_work_required": highest["level"] == "ekstrem",
        "notes": [
            "Bahaya dan penilaian adalah masukan pengguna (hasil observasi lapangan).",
            "Tidak ada pernyataan 'aman'; hanya klasifikasi dan tindakan yang disyaratkan.",
            "Pengendalian mengikuti urutan: eliminasi, substitusi, rekayasa, administratif, APD.",
        ],
    }


PPE_BY_WORK = {
    "struktur": ["helm", "sepatu_safety", "sarung_tangan", "rompi"],
    "pengelasan": ["helm_las", "sarung_tangan_las", "apron_kulit", "sepatu_safety"],
    "kerja_ketinggian": ["full_body_harness", "helm", "sepatu_safety", "rompi"],
    "galian": ["helm", "sepatu_safety", "rompi", "pelindung_pernapasan"],
    "listrik": ["sarung_tangan_isolasi", "helm", "sepatu_dielektrik", "pelindung_mata"],
}


def ppe_matrix(work_types: Sequence[str]) -> Dict[str, object]:
    """Gabungan APD wajib untuk satu atau lebih jenis pekerjaan.

    Jenis pekerjaan yang tidak dikenal DILAPORKAN, bukan diabaikan diam-diam —
    APD yang tidak terdaftar bisa berarti pekerjaan berisiko tidak tercakup.
    """
    if not work_types:
        raise ValueError("Butuh minimal satu jenis pekerjaan")

    sets: Dict[str, List[str]] = {}
    unknown: List[str] = []
    for w in work_types:
        if w in PPE_BY_WORK:
            sets[w] = list(PPE_BY_WORK[w])
        else:
            unknown.append(w)

    combined = sorted({item for items in sets.values() for item in items})

    return {
        "by_work": sets,
        "combined": combined,
        "unknown_work_types": unknown,
        "complete": not unknown,
        "notes": [
            "Daftar APD adalah pedoman umum; penilaian risiko spesifik lokasi tetap wajib.",
            "Jenis pekerjaan tak dikenal dilaporkan, bukan dilewati.",
        ],
    }


def demo_hazards() -> List[Hazard]:
    """Register bahaya SINTETIS untuk pekerjaan struktur."""
    return [
        Hazard("H1", "Jatuh dari ketinggian saat bekisting", 3, 5,
               "Perancah bersertifikat, harness, railing"),
        Hazard("H2", "Tertimpa material saat pengangkatan", 2, 5,
               "Rigging plan, zona larangan, tag line"),
        Hazard("H3", "Terpapar debu silika saat pemotongan", 4, 2,
               "Pemotongan basah, masker N95"),
        Hazard("H4", "Tersengat listrik dari alat sementara", 2, 4,
               "ELCB, grounding, kabel berinsulasi"),
    ]
