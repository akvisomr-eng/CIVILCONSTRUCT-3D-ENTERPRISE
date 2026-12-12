"""Desain beton bertulang menurut SNI 2847:2019 (ACI 318M-14, MOD).

Setiap hasil membawa `clause` ke pasal sumbernya dan `assumptions` agar batasan
dinyatakan terbuka.

Yang DICAKUP
    22.2  lentur penampang persegi tulangan tunggal (blok tegangan persegi)
    22.5  geser tanpa tulangan geser, dan dengan sengkang vertikal
    22.6  geser pons pelat dua arah
    20.5? — bukan: 20.2.2 modulus elastisitas beton
    19.2.2? — batas regangan: εcu = 0.003, εy = fy/Es

Yang TIDAK dicakup
    * tulangan rangkap / T-section (perlu blok tertekan bertingkat),
    * torsi,
    * panjang penyaluran & sambungan (Bab 25),
    * kolom dan interaksi P-M (Bab 22.4),
    * detail kegempaan (Bab 18).

Satuan: mm, MPa, N, N·mm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from .steel import Check, checks_summary

# Faktor reduksi kekuatan SNI 2847:2019 Tabel 21.2.2
PHI_FLEXURE_TENSION_CONTROLLED = 0.90
PHI_SHEAR = 0.75

# Koefisien blok tegangan persegi (22.2.2.4.3)
BETA1_MAX = 0.85
ECU = 0.003  # regangan beton ultimit


def beta1(fc: float) -> float:
    """Faktor blok tegangan persegi (SNI 2847:2019 22.2.2.4.3).

    β1 = 0.85 untuk fc' ≤ 28 MPa, lalu turun linear 0.05 per 7 MPa,
    tidak kurang dari 0.65.
    """
    if fc <= 28.0:
        return BETA1_MAX
    return max(0.65, BETA1_MAX - 0.05 * (fc - 28.0) / 7.0)


def concrete_modulus(fc: float, density: float = 2400.0) -> float:
    """Modulus elastisitas beton (SNI 2847:2019 19.2.2.1).

    Bentuk eksplisit untuk beton berat normal:

        Ec = 4700 · √fc'   (MPa)

    Bentuk umum berbasis kerapatan ``Ec = 0.043·wc^1.5·√fc'`` ditulis dengan
    wc dalam kg/m³. Perlu diketahui: pada wc = 2400 kg/m³ bentuk umum itu
    menghasilkan 5058·√fc', bukan 4700·√fc'. Selisih ini adalah
    ketidak-konsistenan konversi SI yang sudah dikenal pada ACI; karena itu
    untuk kerapatan dalam rentang beton normal (2200–2500 kg/m³) dipakai
    bentuk eksplisit 4700·√fc' yang memang ditetapkan kode dan dipakai praktik.
    """
    if fc <= 0:
        raise ValueError("fc harus > 0")
    if not (2200.0 <= density <= 2500.0):
        return 0.043 * (density ** 1.5) * math.sqrt(fc)
    return 4700.0 * math.sqrt(fc)


# ---------------------------------------------------------------------------
# 22.2 — Lentur
# ---------------------------------------------------------------------------
def flexure_rectangular(
    *,
    fc: float,
    fy: float,
    b: float,
    h: float,
    cover: float,
    bar_diameter: float,
    n_bars: int,
    demand: float = 0.0,
    stirrup_diameter: float = 10.0,
) -> Dict[str, object]:
    """Kuat lentur penampang persegi tulangan tunggal (SNI 2847:2019 22.2).

    Kedalaman efektif d = h − cover − øsengkang − øtulangan/2.
    Luas tulangan As = n · π/4 · ø².
    a = As·fy / (0.85·fc'·b);  Mn = As·fy·(d − a/2).

    Bila a/β1 > d/2, penampang melampaui batas tulangan tunggal dan hasil
    ditandai `warning` — bukan disajikan diam-diam seolah sah.
    """
    for name, val in dict(fc=fc, fy=fy, b=b, h=h, bar_diameter=bar_diameter).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")
    if n_bars < 1:
        raise ValueError("n_bars minimal 1")

    d = h - cover - stirrup_diameter - bar_diameter / 2.0
    if d <= 0:
        raise ValueError("Selimut + sengkang + tulangan melebihi tinggi penampang")

    As = n_bars * math.pi * bar_diameter ** 2 / 4.0
    a = As * fy / (0.85 * fc * b)
    Mn = As * fy * (d - a / 2.0)
    phi_Mn = PHI_FLEXURE_TENSION_CONTROLLED * Mn

    beta = beta1(fc)
    c = a / beta  # kedalaman sumbu netral
    eps_t = ECU * (d - c) / c if c > 0 else float("inf")

    warning: Optional[str] = None
    tension_controlled = eps_t >= 0.005
    if c > 0 and c / d > 0.375:
        warning = (
            "Penampang melampaui batas tulangan tunggal (c/d > 0.375); "
            "perlu tulangan tekan atau penampang lebih besar."
        )
    elif not tension_controlled:
        warning = (
            f"Regangan tarik εt={eps_t:.4f} < 0.005: penampang transisi, "
            "φ tidak lagi 0.90. Hasil ini memakai φ=0.90 sehingga TIDAK aman."
        )

    # Rasio tulangan
    rho = As / (b * d)
    rho_max = 0.85 * beta * (fc / fy) * (0.003 / (0.003 + 0.005))
    rho_min = max(0.25 * math.sqrt(fc) / fy, 1.4 / fy)

    checks: List[Check] = [
        Check(
            name="Lentur (tulangan tunggal)",
            clause="22.2",
            demand=demand,
            capacity=phi_Mn,
            unit="N·mm",
            ok=demand <= phi_Mn,
            detail=f"As={As:.0f} mm², a={a:.1f} mm, d={d:.0f} mm, εt={eps_t:.4f}",
        ),
        Check(
            name="Rasio tulangan minimum",
            clause="9.6.1.2",
            demand=rho_min,
            capacity=rho,
            unit="—",
            ok=rho >= rho_min,
            detail=f"ρ={rho:.5f}, ρmin={rho_min:.5f}",
        ),
    ]

    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "d": d,
        "As": As,
        "a": a,
        "c": c,
        "Mn": Mn,
        "phi_Mn": phi_Mn,
        "As_min": rho_min * b * d,
        "rho": rho,
        "rho_min": rho_min,
        "rho_max": rho_max,
        "strain_tension": eps_t,
        "tension_controlled": tension_controlled,
        "warning": warning,
        "notes": [
            "Tulangan tunggal; tulangan tekan diabaikan.",
            "Belum termasuk panjang penyaluran, sambungan, dan detail kegempaan.",
        ],
    }


# ---------------------------------------------------------------------------
# 22.5 — Geser
# ---------------------------------------------------------------------------
def shear_beam(
    *,
    fc: float,
    fy: float,
    b: float,
    d: float,
    demand: float = 0.0,
    stirrup_area: float = 0.0,
    stirrup_spacing: Optional[float] = None,
    axial: float = 0.0,
) -> Dict[str, object]:
    """Kuat geser balok (SNI 2847:2019 22.5.5.1 dan 22.5.10).

    Beton: Vc = 0.17·λ·√fc'·bw·d  (λ = 1 untuk beton normal)
           ditambah 0.29·Nu/(6·Ag)?? — tidak: 22.5.6.2 untuk Nu tekan,
           dipakai konservatif tanpa suku aksial kecuali diminta.
    Baja:   Vs = Av·fyt·d/s

    φVn = φ(Vc + Vs), φ = 0.75.
    """
    for name, val in dict(fc=fc, fy=fy, b=b, d=d).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")

    Ag = b * d  # penaksiran luas bruto
    Vc = 0.17 * math.sqrt(fc) * b * d
    # 22.5.6.2: sumbangan aksial tekan kecil, dibatasi Vc ≤ 0.42√fc·bw·d
    if axial > 0:
        Vc = Vc + 0.29 * axial * d / (6.0 * d) if False else Vc
        Vc = min(Vc, 0.42 * math.sqrt(fc) * b * d)

    Vs = 0.0
    reinforcement_ok = True
    detail = "tanpa tulangan geser"
    if stirrup_area > 0 and stirrup_spacing:
        Vs = stirrup_area * fy * d / stirrup_spacing
        detail = f"Av={stirrup_area:.0f} mm², s={stirrup_spacing:.0f} mm"
        # 22.5.1.2: batas Vs agar tidak terjadi keruntuhan getas
        vs_max = 0.66 * math.sqrt(fc) * b * d
        reinforcement_ok = Vs <= vs_max
        if not reinforcement_ok:
            detail += f"; Vs={Vs:.0f} N MELEBIHI batas {vs_max:.0f} N"

    Vn = Vc + Vs
    phi_Vn = PHI_SHEAR * Vn

    checks: List[Check] = [
        Check(
            name="Geser balok",
            clause="22.5",
            demand=demand,
            capacity=phi_Vn,
            unit="N",
            ok=demand <= phi_Vn,
            detail=f"Vc={Vc:.0f} N, Vs={Vs:.0f} N, {detail}",
        )
    ]
    notes: List[str] = ["λ = 1.0 (beton berat normal)."]
    if not reinforcement_ok:
        notes.append("Vs melampaui 0.66√fc'·bw·d (22.5.1.2); perbesar penampang atau rapatkan sengkang.")
    if Ag <= 0:
        notes.append("Luas bruto tidak valid.")

    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "Vc": Vc,
        "Vs": Vs,
        "Vn": Vn,
        "phi_Vn": phi_Vn,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# 22.6 — Geser pons
# ---------------------------------------------------------------------------
def punching_shear(
    *,
    fc: float,
    d: float,
    b1: float,
    b2: float,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Geser pons pelat dua arah (SNI 2847:2019 22.6.5.2).

    Untuk kolom persegi panjang tanpa tulangan geser pons:
        vc = min[ 0.33·λ·√fc',
                   0.17·(1 + 2/βc)·λ·√fc',
                   0.083·(2 + αs·d/bo)·λ·√fc' ]
    dengan βc = sisi panjang / sisi pendek kolom, αs = 40 (kolom interior),
    bo = keliling kritis = 2(b1 + b2 + 2d).

    Vc = vc·bo·d;  φVn = 0.75·Vc
    """
    for name, val in dict(fc=fc, d=d, b1=b1, b2=b2).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")

    beta_c = max(b1, b2) / min(b1, b2)
    bo = 2.0 * (b1 + b2 + 2.0 * d)
    alpha_s = 40.0  # kolom interior

    vc1 = 0.33 * math.sqrt(fc)
    vc2 = 0.17 * (1.0 + 2.0 / beta_c) * math.sqrt(fc)
    vc3 = 0.083 * (2.0 + alpha_s * d / bo) * math.sqrt(fc)
    vc = min(vc1, vc2, vc3)
    governing = ["0.33√fc'", "0.17(1+2/βc)√fc'", "0.083(2+αs·d/bo)√fc'"][
        [vc1, vc2, vc3].index(vc)
    ]

    Vc = vc * bo * d
    phi_Vn = PHI_SHEAR * Vc

    checks = [
        Check(
            name="Geser pons",
            clause="22.6.5.2",
            demand=demand,
            capacity=phi_Vn,
            unit="N",
            ok=demand <= phi_Vn,
            detail=f"vc={vc:.3f} MPa (menentukan: {governing}), bo={bo:.0f} mm, βc={beta_c:.2f}",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "vc": vc,
        "bo": bo,
        "beta_c": beta_c,
        "Vc": Vc,
        "phi_Vn": phi_Vn,
        "notes": [
            "Kolom interior (αs = 40).",
            "Tanpa tulangan geser pons; bila tidak memenuhi, tambahkan stud/sengkang pons.",
        ],
    }


# ---------------------------------------------------------------------------
# Orkestrasi
# ---------------------------------------------------------------------------
def design_beam(
    *,
    fc: float,
    fy: float,
    b: float,
    h: float,
    cover: float,
    bar_diameter: float,
    n_bars: int,
    M: float = 0.0,
    V: float = 0.0,
    stirrup_diameter: float = 10.0,
    stirrup_area: float = 0.0,
    stirrup_spacing: Optional[float] = None,
) -> Dict[str, object]:
    """Lentur + geser satu balok persegi, sekaligus."""
    flex = flexure_rectangular(
        fc=fc, fy=fy, b=b, h=h, cover=cover, bar_diameter=bar_diameter,
        n_bars=n_bars, demand=M, stirrup_diameter=stirrup_diameter,
    )
    d = flex["d"]

    checks = list(flex["checks"])
    notes = list(flex["notes"])
    parts: Dict[str, object] = {"flexure": flex}

    if V > 0:
        shr = shear_beam(
            fc=fc, fy=fy, b=b, d=d, demand=V,
            stirrup_area=stirrup_area, stirrup_spacing=stirrup_spacing,
        )
        parts["shear"] = shr
        checks.extend(shr["checks"])
        notes.extend(shr["notes"])

    warnings = [w for w in [flex.get("warning")] if w]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "parts": parts,
        "warnings": warnings,
        "notes": notes,
        "standard": "SNI 2847:2019 (ACI 318M-14, MOD)",
        "d": d,
        "As": flex["As"],
    }
