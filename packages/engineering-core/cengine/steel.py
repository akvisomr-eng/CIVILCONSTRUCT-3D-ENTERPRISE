"""Pemeriksaan desain baja menurut SNI 1729:2020 (adopsi identik AISC 360-16).

Semua rumus diambil dari pasal yang disebutkan. Setiap hasil membawa `clause`
agar dapat diaudit ke sumbernya, dan `assumptions` agar batasan yang dipakai
dinyatakan terbuka — bukan disembunyikan.

Yang DICAKUP
    D2  tarik: leleh penampang bruto & patah penampang netto
    E3  tekan: tekuk lentur dengan kurva Fcr dua cabang
    F2  lentur penampang kompak: leleh, tekuk torsi-lateral inelastis & elastis
    G2  geser: badan tanpa pengaku

Yang TIDAK dicakup (dinyatakan, bukan diam-diam diabaikan)
    * penampang langsing / elemen tak kompak (klasifikasi F3-F5, E7),
    * torsi dan puntir campuran (H1-H4),
    * sambungan, baut, las (J),
    * kombinasi beban dan amplifikasi orde kedua (C, Bab 2 dari SNI 1727).

Satuan: masukan SI — panjang mm, tegangan MPa, gaya N, momen N·mm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

# Faktor resistensi SNI 1729:2020
PHI_TENSION_YIELD = 0.90
PHI_TENSION_RUPTURE = 0.75
PHI_COMPRESSION = 0.90
PHI_FLEXURE = 0.90
PHI_SHEAR = 1.00

E_STEEL = 200_000.0  # MPa, modulus elastisitas baja struktural


def _require_positive(**kw: float) -> None:
    for name, value in kw.items():
        if value is None or not (value > 0):
            raise ValueError(f"{name} harus > 0, diterima {value!r}")


@dataclass
class Check:
    """Satu baris pemeriksaan: kapasitas, permintaan, rasio, dan dasar pasal."""

    name: str
    clause: str
    demand: float
    capacity: float
    unit: str
    ok: bool
    detail: str = ""

    @property
    def ratio(self) -> float:
        return self.demand / self.capacity if self.capacity else float("inf")

    def as_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "clause": self.clause,
            "demand": self.demand,
            "capacity": self.capacity,
            "unit": self.unit,
            "ratio": self.ratio,
            "ok": self.ok,
            "detail": self.detail,
        }


def checks_summary(checks: List[Check]) -> Dict[str, object]:
    """Ringkas daftar pemeriksaan.

    `governing` adalah pemeriksaan yang menentukan. Bila ada permintaan beban,
    itu yang rasionya terbesar. Bila demand = 0 (mode kapasitas saja), rasio
    semua pemeriksaan nol dan pemilihan jatuh ke kapasitas TERKECIL — itulah
    yang benar-benar membatasi penampang.
    """
    if not checks:
        return {"ok": True, "governing": None, "count": 0}

    if any(c.demand > 0 for c in checks):
        gov = max(checks, key=lambda c: c.ratio)
    else:
        gov = min(checks, key=lambda c: c.capacity)

    return {
        "ok": all(c.ok for c in checks),
        "governing": gov.as_dict(),
        "max_ratio": max(c.ratio for c in checks),
        "min_capacity": min(c.capacity for c in checks),
        "count": len(checks),
    }


# ---------------------------------------------------------------------------
# D2 — Tarik
# ---------------------------------------------------------------------------
def tension(
    Fy: float, Fu: float, Ag: float, An: Optional[float] = None,
    U: float = 1.0, demand: float = 0.0,
) -> Dict[str, object]:
    """Kuat tarik nominal penampang (SNI 1729:2020 D2).

    ``Ag`` luas bruto dan ``An`` luas netto (mm²). Bila ``An`` tidak diberikan,
    patah netto tidak diperiksa dan itu dinyatakan pada ``notes``.
    ``U`` adalah faktor geser tertunda (D3); 1.0 berarti lubang tidak
    diperhitungkan.
    """
    _require_positive(Fy=Fy, Fu=Fu, Ag=Ag)
    if not (0 < U <= 1.0):
        raise ValueError("U harus dalam (0, 1]")

    pn_yield = Fy * Ag
    checks = [
        Check(
            name="Tarik leleh (bruto)",
            clause="D2-1",
            demand=demand,
            capacity=PHI_TENSION_YIELD * pn_yield,
            unit="N",
            ok=demand <= PHI_TENSION_YIELD * pn_yield,
            detail=f"φ·Fy·Ag = {PHI_TENSION_YIELD}·{Fy}·{Ag}",
        )
    ]
    notes: List[str] = []
    if An is not None and An > 0:
        Ae = U * An
        pn_rupture = Fu * Ae
        checks.append(
            Check(
                name="Tarik patah (netto)",
                clause="D2-2",
                demand=demand,
                capacity=PHI_TENSION_RUPTURE * pn_rupture,
                unit="N",
                ok=demand <= PHI_TENSION_RUPTURE * pn_rupture,
                detail=f"φ·Fu·U·An = {PHI_TENSION_RUPTURE}·{Fu}·{U}·{An}",
            )
        )
    else:
        notes.append("An tidak diberikan: patah netto (D2-2) tidak diperiksa.")

    return {"checks": checks, "summary": checks_summary(checks), "notes": notes}


# ---------------------------------------------------------------------------
# E3 — Tekan
# ---------------------------------------------------------------------------
def compression(
    Fy: float, Ag: float, r: float, Lc: float, demand: float = 0.0,
    E: float = E_STEEL,
) -> Dict[str, object]:
    """Kuat tekan aksial nominal (SNI 1729:2020 E3).

    Dua cabang kurva tekuk:
        Lc/r ≤ 4.71·√(E/Fy)  →  Fcr = 0.658^(Fy/Fe) · Fy   (E3-2, inelastis)
        Lc/r >  4.71·√(E/Fy)  →  Fcr = 0.877 · Fe            (E3-3, elastis)
    dengan Fe = π²E/(Lc/r)².

    ``Lc`` panjang efektif (K·L) dalam mm, ``r`` jari-jari girasi (mm).
    """
    _require_positive(Fy=Fy, Ag=Ag, r=r, Lc=Lc, E=E)

    slenderness = Lc / r
    limit = 4.71 * math.sqrt(E / Fy)
    Fe = math.pi ** 2 * E / slenderness ** 2

    if slenderness <= limit:
        Fcr = (0.658 ** (Fy / Fe)) * Fy
        branch = "inelastis (E3-2)"
    else:
        Fcr = 0.877 * Fe
        branch = "elastis (E3-3)"

    Pn = Fcr * Ag
    phi_Pn = PHI_COMPRESSION * Pn
    checks = [
        Check(
            name="Tekan aksial (tekuk lentur)",
            clause="E3",
            demand=demand,
            capacity=phi_Pn,
            unit="N",
            ok=demand <= phi_Pn,
            detail=f"Lc/r={slenderness:.1f} (batas {limit:.1f}), Fe={Fe:.1f} MPa, Fcr={Fcr:.1f} MPa, cabang {branch}",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "slenderness": slenderness,
        "slenderness_limit": limit,
        "fe": Fe,
        "fcr": Fcr,
        "branch": branch,
        "notes": [
            "Elemen penampang dianggap tidak langsing (E7 tidak diperiksa).",
        ],
    }


# ---------------------------------------------------------------------------
# F2 — Lentur
# ---------------------------------------------------------------------------
def _ltb_parameters(
    E: float, Fy: float, ry: float, rts: float, J: float, c: float,
    Sx: float, ho: float,
) -> tuple[float, float]:
    """Batas panjang tanpa pengaku Lp dan Lr menurut F2-5 dan F2-6."""
    Lp = 1.76 * ry * math.sqrt(E / Fy)
    inside = (J * c) / (Sx * ho) + math.sqrt(((J * c) / (Sx * ho)) ** 2 + 0.0770 * (ho / rts) ** 2)
    Lr = 1.95 * rts * (E / (0.7 * Fy)) * math.sqrt(inside)
    return Lp, Lr


def flexure(
    Fy: float, Sx: float, Zx: float, Iy: float, ry: float, Lb: float,
    demand: float = 0.0, E: float = E_STEEL, Cb: float = 1.0,
    J: Optional[float] = None, ho: Optional[float] = None,
) -> Dict[str, object]:
    """Kuat lentur nominal balok I kompak (SNI 1729:2020 F2).

    Tiga zona tekuk torsi-lateral:
        Lb ≤ Lp        →  Mn = Mp = Fy·Zx                     (F2-1)
        Lp < Lb ≤ Lr   →  Mn = Cb[Mp − (Mp − 0.7FySx)(Lb−Lp)/(Lr−Lp)] ≤ Mp  (F2-2)
        Lb > Lr        →  Mn = Fcr·Sx ≤ Mp                    (F2-3), F2-4

    ``rts`` didekati √(Iy·ho/(2·Sx)) bila tidak diketahui; ``c`` = 1 untuk
    penampang I simetris ganda.
    """
    _require_positive(Fy=Fy, Sx=Sx, Zx=Zx, Iy=Iy, ry=ry, E=E)
    if Lb < 0:
        raise ValueError("Lb tidak boleh negatif")

    Mp = Fy * Zx
    if ho is None or ho <= 0:
        # Penaksiran konservatif: jarak antara pusat sayap.
        ho = 2.0 * math.sqrt(max(Iy, 1e-9) / max(Sx, 1e-9)) * 10.0
        ho_note = "ho ditaksir dari Sx dan Iy; berikan nilai sebenarnya untuk ketelitian penuh."
    else:
        ho_note = ""
    rts = math.sqrt(max(Iy * ho / (2.0 * Sx), 1e-9))
    J_eff = J if (J is not None and J > 0) else 0.0

    Lp, Lr = _ltb_parameters(E, Fy, ry, rts, J_eff, 1.0, Sx, ho)

    if Lb <= Lp:
        Mn = Mp
        zone = "plastis (Lb ≤ Lp)"
    elif Lb <= Lr:
        Mn = Cb * (Mp - (Mp - 0.7 * Fy * Sx) * (Lb - Lp) / (Lr - Lp))
        Mn = min(Mn, Mp)
        zone = "tekuk torsi-lateral inelastis (Lp < Lb ≤ Lr)"
    else:
        Fcr = (Cb * math.pi ** 2 * E / (Lb / rts) ** 2) * math.sqrt(
            1.0 + 0.078 * (J_eff / (Sx * ho)) * (Lb / rts) ** 2
        )
        Mn = min(Fcr * Sx, Mp)
        zone = "tekuk torsi-lateral elastis (Lb > Lr)"

    phi_Mn = PHI_FLEXURE * Mn
    phi_Mp = PHI_FLEXURE * Mp
    checks = [
        Check(
            name="Lentur (penampang kompak)",
            clause="F2",
            demand=demand,
            capacity=phi_Mn,
            unit="N·mm",
            ok=demand <= phi_Mn,
            detail=f"{zone}; Lb={Lb:.0f} mm, Lp={Lp:.0f} mm, Lr={Lr:.0f} mm, Cb={Cb}",
        )
    ]
    notes = [
        "Penampang dianggap kompak (F3 tidak diperiksa).",
        "Sayap dan badan dianggap tidak langsing.",
    ]
    if ho_note:
        notes.append(ho_note)
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "Mn": Mn,
        "Mp": Mp,
        "capacity_yield": phi_Mp,
        "Lp": Lp,
        "Lr": Lr,
        "zone": zone,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# G2 — Geser
# ---------------------------------------------------------------------------
def shear(
    Fy: float, Aw: float, h: float, tw: float, demand: float = 0.0,
    E: float = E_STEEL,
) -> Dict[str, object]:
    """Kuat geser nominal badan tanpa pengaku (SNI 1729:2020 G2).

    Cv ditentukan dari h/tw relatif terhadap 2.24·√(E/Fy):
        h/tw ≤ 2.24√(E/Fy)  →  φ = 1.00, Cv = 1.0
        selebihnya          →  Elastis: φ = 0.90, Cv = 1.10·√(kv·E/Fy)/(h/tw)

    Vn = 0.6·Fy·Aw·Cv
    """
    _require_positive(Fy=Fy, Aw=Aw, h=h, tw=tw, E=E)

    ratio = h / tw
    limit_plastic = 2.24 * math.sqrt(E / Fy)
    kv = 5.34  # badan tanpa pengaku

    if ratio <= limit_plastic:
        Cv = 1.0
        phi = PHI_SHEAR
        regime = "leleh geser"
    else:
        Cv = 1.10 * math.sqrt(kv * E / Fy) / ratio
        Cv = min(Cv, 1.0)
        phi = 0.90
        regime = "tekuk geser elastis"

    Vn = 0.6 * Fy * Aw * Cv
    phi_Vn = phi * Vn
    checks = [
        Check(
            name="Geser badan",
            clause="G2",
            demand=demand,
            capacity=phi_Vn,
            unit="N",
            ok=demand <= phi_Vn,
            detail=f"h/tw={ratio:.1f} (batas {limit_plastic:.1f}), Cv={Cv:.3f}, {regime}",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "Cv": Cv,
        "h_over_tw": ratio,
        "regime": regime,
        "notes": ["Tanpa pengaku badan (kv = 5.34)."],
    }


# ---------------------------------------------------------------------------
# Orkestrasi: satu batang baja, semua pemeriksaan sekaligus
# ---------------------------------------------------------------------------
def design_member(
    *,
    Fy: float,
    Fu: float,
    Ag: float,
    Sx: float,
    Zx: float,
    Iy: float,
    ry: float,
    r: float,
    Lc: float,
    Lb: float,
    Aw: float,
    h: float,
    tw: float,
    P: float = 0.0,
    M: float = 0.0,
    V: float = 0.0,
    compression_positive: bool = True,
    **kwargs,
) -> Dict[str, object]:
    """Jalankan D2 (tarik) atau E3 (tekan) sesuai tanda P, lalu F2 dan G2.

    ``P`` positif = tekan (default). Isi ``compression_positive=False`` bila
    konvensi tanda Anda sebaliknya.
    """
    checks: List[Check] = []
    notes: List[str] = []
    parts: Dict[str, object] = {}

    axial_demand = abs(P)
    is_compression = (P >= 0) if compression_positive else (P <= 0)

    if is_compression:
        res = compression(Fy=Fy, Ag=Ag, r=r, Lc=Lc, demand=axial_demand)
        parts["compression"] = res
    else:
        res = tension(Fy=Fy, Fu=Fu, Ag=Ag, demand=axial_demand, U=kwargs.get("U", 1.0), An=kwargs.get("An"))
        parts["tension"] = res
    checks.extend(res["checks"])
    notes.extend(res.get("notes", []))

    if M > 0:
        flex = flexure(
            Fy=Fy, Sx=Sx, Zx=Zx, Iy=Iy, ry=ry, Lb=Lb, demand=M,
            E=kwargs.get("E", E_STEEL), Cb=kwargs.get("Cb", 1.0),
            J=kwargs.get("J"), ho=kwargs.get("ho"),
        )
        parts["flexure"] = flex
        checks.extend(flex["checks"])
        notes.extend(flex.get("notes", []))

    if V > 0:
        shr = shear(Fy=Fy, Aw=Aw, h=h, tw=tw, demand=V, E=kwargs.get("E", E_STEEL))
        parts["shear"] = shr
        checks.extend(shr["checks"])
        notes.extend(shr.get("notes", []))

    summary = checks_summary(checks)
    notes.append(
        "Belum termasuk interaksi aksial-lentur (H1) dan stabilitas rangka (C). "
        "Untuk batang dengan P dan M bersamaan, hasil ini optimistis."
    )
    return {
        "checks": checks,
        "summary": summary,
        "parts": parts,
        "notes": notes,
        "standard": "SNI 1729:2020 (AISC 360-16)",
    }
