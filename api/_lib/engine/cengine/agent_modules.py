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


def register_all() -> None:
    """Pastikan semua agen modul terdaftar (dipanggil sekali saat impor)."""
    return None
