"""Engineering standards & code registry.

Modules are explicitly tagged as `implemented`, `planned`, or
`visualization-only`. No standard is assumed active unless the user configures
it, and design modules must reference an authorised edition. Where a standard
is not licensed/available, the platform requires user-provided authorised
references or documented public sources.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class Standard:
    code: str
    title: str
    edition: str
    effective_date: str
    domain: str
    modules: List[str]
    reference_clauses: str
    validation_status: str  # implemented | planned | visualization-only
    notes: str = ""


REGISTRY: Dict[str, Standard] = {
    "SNI 1726": Standard(
        code="SNI 1726",
        title="Tata cara perencanaan ketahanan gempa untuk struktur bangunan gedung dan nongedung",
        edition="2019 (SNI 1726:2019)", effective_date="2019",
        domain="Desain seismik (geser dasar, spektrum respons, simpangan)",
        modules=["seismic"],
        reference_clauses="Pasal 6.4 (spektrum), 7.8.1 (geser dasar), 7.8.6 (simpangan)",
        validation_status="partial",
        notes="Spektrum respons desain, geser dasar statik ekivalen, partisipasi modal, "
              "dan simpangan antar-lantai diimplementasikan (cengine.seismic). Belum ada: "
              "spektrum situs MCER dengan amplifikasi, kombinasi dua arah 100%/30%, torsi "
              "bawaan & tak terduga, CQC, dan riwayat waktu. Kombinasi beban belum ada modul.",
    ),
    "SNI 1727": Standard(
        code="SNI 1727",
        title="Beban desain minimum dan kriteria terkait untuk bangunan gedung dan struktur lain",
        edition="2020 (SNI 1727:2020 / based on ASCE 7-16)", effective_date="2020",
        domain="Beban (mati, hidup, angin, hujan; salju/es tidak dicakup)",
        modules=["load-combinations", "wind"],
        reference_clauses="Bab 2, 4-7",
        validation_status="planned",
        notes="Revisi dari SNI 1727:2013. Beban salju dan beban es belum diakomodasi; "
              "beban gempa diatur di SNI 1726. Memerlukan edisi resmi untuk perancangan.",
    ),
    "SNI 1729": Standard(
        code="SNI 1729",
        title="Spesifikasi untuk bangunan gedung baja struktural",
        edition="2020 (SNI 1729:2020 / adopsi identik AISC 360-16)", effective_date="2020",
        domain="Desain baja", modules=["steel-tension", "steel-compression", "steel-bending"],
        reference_clauses="Bab D-H, J", validation_status="partial",
        notes="Revisi dari SNI 1729:2015 (AISC 360-10). Mesin sifat penampang sudah "
              "diterapkan; pemeriksaan desain elemen masih dalam pengerjaan.",
    ),
    "SNI 2847": Standard(
        code="SNI 2847",
        title="Persyaratan beton struktural untuk bangunan gedung dan penjelasan",
        edition="2019 (SNI 2847:2019 / ACI 318M-14 dan ACI 318RM-14, MOD)", effective_date="2019",
        domain="Beton bertulang", modules=["rc-flexure", "rc-shear", "rc-punching"],
        reference_clauses="Bab 6-13, 17, 19, 26",
        validation_status="partial",
        notes="Revisi dari SNI 2847:2013 (ACI 318M-11). Pemeriksaan lentur/geser masih "
              "dalam pengerjaan.",
    ),
    "SNI 8460": Standard(
        code="SNI 8460",
        title="Persyaratan perancangan geoteknik",
        edition="2017 (SNI 8460:2017)", effective_date="2017",
        domain="Desain geoteknik (stabilitas lereng, fondasi, struktur penahan)",
        modules=["geotechnical-parameters", "slope-stability", "foundation-bearing"],
        reference_clauses="Bab 4-9",
        validation_status="planned",
        notes="Mencakup data geoteknik, stabilitas lereng, fondasi, struktur penahan, "
              "dan kegempaan geoteknik. Belum ada modul yang diterapkan.",
    ),
    "ISO 19650": Standard(
        code="ISO 19650", title="Organisasi dan digitalisasi informasi tentang bangunan dan pekerjaan rekayasa — manajemen informasi",
        edition="2018/2019", effective_date="2019", domain="BIM / manajemen informasi",
        modules=["bim-information-management"], reference_clauses="Part 1-2",
        validation_status="planned", notes="BIM data schema aligned; full workflow planned.",
    ),
    "IFC 4": Standard(
        code="IFC 4", title="Industry Foundation Classes (kelas fondasi industri) — skema data BIM", edition="IFC4 ADD2",
        effective_date="2018", domain="Interoperabilitas BIM",
        modules=["ifc-import"], reference_clauses="Schema IFC4",
        validation_status="partial",
        notes="Impor IFC4 STEP berjalan (gate cengine.ifc): profil swept solid, satuan, "
              "elevasi lantai, bukaan dari void. Ekspor balik ke .ifc belum ada.",
    ),
}


def list_standards() -> List[Standard]:
    return list(REGISTRY.values())


def get_standard(code: str) -> Standard:
    return REGISTRY[code]


def active_standards(codes: List[str]) -> List[Standard]:
    return [REGISTRY[c] for c in codes if c in REGISTRY]
