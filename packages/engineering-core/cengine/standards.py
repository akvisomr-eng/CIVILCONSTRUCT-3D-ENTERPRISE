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
        code="SNI 1726", title="Beban yang diperhitungkan dalam perencanaan bangunan gedung (Loading)",
        edition="2018 (SNI 1726:2018 / based on ASCE 7-10)", effective_date="2018",
        domain="Loads (dead, live, wind, earthquake, snow)",
        modules=["load-combinations", "wind", "seismic"],
        reference_clauses="Chapter 4-7", validation_status="planned",
        notes="Load combinations configurable. Requires authorised edition for design.",
    ),
    "SNI 1727": Standard(
        code="SNI 1727", title="Tata cara perencanaan ketahanan gempa untuk struktur bangunan gedung (Seismic)",
        edition="2020 (SNI 1727:2020 / based on ASCE 7-16)", effective_date="2020",
        domain="Earthquake / dynamic", modules=["response-spectrum", "seismic-loads"],
        reference_clauses="Chapter 11-17", validation_status="planned",
        notes="Response spectrum workflow configurable.",
    ),
    "SNI 1729": Standard(
        code="SNI 1729", title="Spesifikasi untuk bangunan baja struktural (Steel)",
        edition="2018 (SNI 1729:2018 / based on AISC 360)", effective_date="2018",
        domain="Steel design", modules=["steel-tension", "steel-compression", "steel-bending"],
        reference_clauses="Chapter D-H, J", validation_status="partial",
        notes="Section property engine implemented; member design checks in progress.",
    ),
    "SNI 2847": Standard(
        code="SNI 2847", title="Persyaratan beton struktural (Reinforced concrete)",
        edition="2019 (SNI 2847:2019 / based on ACI 318)", effective_date="2019",
        domain="Reinforced concrete", modules=["rc-flexure", "rc-shear", "rc-punching"],
        reference_clauses="Chapter 6-13", validation_status="partial",
        notes="Flexure/shear checks in progress.",
    ),
    "SNI 8460": Standard(
        code="SNI 8460", title="Metode pengujian kuat tekan beton (Concrete testing)",
        edition="2017", effective_date="2017", domain="Materials testing",
        modules=["material-testing"], reference_clauses="Clause 4-8",
        validation_status="planned", notes="Material testing procedure library.",
    ),
    "ISO 19650": Standard(
        code="ISO 19650", title="Organization and digitization of information about buildings",
        edition="2018/2019", effective_date="2019", domain="BIM / information management",
        modules=["bim-information-management"], reference_clauses="Part 1-2",
        validation_status="planned", notes="BIM data schema aligned; full workflow planned.",
    ),
    "IFC 4": Standard(
        code="IFC 4", title="Industry Foundation Classes", edition="IFC4 ADD2",
        effective_date="2018", domain="BIM interoperability",
        modules=["ifc-import", "ifc-export"], reference_clauses="Schema IFC4",
        validation_status="planned", notes="IFC-compatible data model is in place; import/export parsers planned.",
    ),
}


def list_standards() -> List[Standard]:
    return list(REGISTRY.values())


def get_standard(code: str) -> Standard:
    return REGISTRY[code]


def active_standards(codes: List[str]) -> List[Standard]:
    return [REGISTRY[c] for c in codes if c in REGISTRY]
