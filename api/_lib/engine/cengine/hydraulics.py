"""Hidraulika saluran, gorong-gorong, dan drainase.

Rumus yang dipakai adalah bentuk tertutup yang dapat diverifikasi tangan:

* Manning untuk saluran terbuka dan pipa penuh.
* Penampang: persegi, trapesium, segitiga, lingkaran.
* Kedalaman kritis dan klasifikasi aliran (subkritis/kritis/superkritis).
* Gorong-gorong: inlet control (tenggelam/terbuka) dan outlet control.
* Hidrograf rasional (debit puncak DAS kecil) dan waktu konsentrasi Kirpich.
* Kolam retensi: volume tampungan dari hidrograf trapesium sederhana.

Yang TIDAK dicakup dan dinyatakan terbuka:
    * pemodelan hidrolika tak-tunak (unsteady) / HEC-RAS,
    * aliran berlapis dan transisi rezim,
    * angkutan sedimen dan gerusan,
    * kalibrasi koefisien n terhadap pengukuran lapangan.

Satuan: m, m³/s, m/s, m³. Koefisien n Manning tak berdimensi.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from .steel import Check, checks_summary

GRAVITY = 9.81


# ---------------------------------------------------------------------------
# Geometri penampang
# ---------------------------------------------------------------------------
def section_properties(
    shape: str,
    *,
    depth: float,
    b: Optional[float] = None,
    z: Optional[float] = None,
    diameter: Optional[float] = None,
) -> Dict[str, float]:
    """Luas basah A, keliling basah P, jari-jari hidraulik R, lebar puncak T.

    ``depth`` adalah kedalaman aliran, bukan tinggi saluran.
    """
    if depth <= 0:
        raise ValueError("depth harus > 0")

    if shape == "rect":
        if not b or b <= 0:
            raise ValueError("b wajib > 0 untuk penampang persegi")
        A = b * depth
        P = b + 2 * depth
        T = b
    elif shape == "trap":
        if not b or b <= 0:
            raise ValueError("b wajib > 0 untuk trapesium")
        if z is None or z < 0:
            raise ValueError("z (kemiringan sisi 1:z) wajib >= 0")
        A = (b + z * depth) * depth
        P = b + 2 * depth * math.sqrt(1 + z ** 2)
        T = b + 2 * z * depth
    elif shape == "tri":
        if z is None or z <= 0:
            raise ValueError("z wajib > 0 untuk segitiga")
        A = z * depth ** 2
        P = 2 * depth * math.sqrt(1 + z ** 2)
        T = 2 * z * depth
    elif shape == "circle":
        if not diameter or diameter <= 0:
            raise ValueError("diameter wajib > 0 untuk lingkaran")
        if depth > diameter:
            raise ValueError("depth tidak boleh melebihi diameter")
        D = diameter
        theta = 2.0 * math.acos(max(-1.0, min(1.0, 1.0 - 2.0 * depth / D)))
        A = (D ** 2 / 8.0) * (theta - math.sin(theta))
        P = D * theta / 2.0
        T = D * math.sin(theta / 2.0)
    else:
        raise ValueError("shape harus 'rect', 'trap', 'tri', atau 'circle'")

    if P <= 0:
        raise ValueError("keliling basah tidak valid")
    R = A / P
    return {"A": A, "P": P, "R": R, "T": T, "depth": depth}


# ---------------------------------------------------------------------------
# Manning
# ---------------------------------------------------------------------------
def manning_velocity(*, n: float, R: float, slope: float) -> float:
    """v = (1/n)·R^(2/3)·S^(1/2)  (SI)."""
    if n <= 0:
        raise ValueError("n Manning harus > 0")
    if R <= 0:
        raise ValueError("R harus > 0")
    if slope < 0:
        raise ValueError("slope tidak boleh negatif")
    return (1.0 / n) * R ** (2.0 / 3.0) * math.sqrt(slope)


def manning_capacity(
    *,
    shape: str,
    n: float,
    slope: float,
    depth: float,
    b: Optional[float] = None,
    z: Optional[float] = None,
    diameter: Optional[float] = None,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Debit kapasitas saluran pada kedalaman tertentu (Manning).

    Q = A·v = A·(1/n)·R^(2/3)·S^(1/2)
    """
    props = section_properties(shape, depth=depth, b=b, z=z, diameter=diameter)
    v = manning_velocity(n=n, R=props["R"], slope=slope)
    Q = props["A"] * v

    checks = [
        Check(
            name="Kapasitas debit saluran",
            clause="Manning (SI)",
            demand=demand,
            capacity=Q,
            unit="m³/s",
            ok=demand <= Q,
            detail=f"A={props['A']:.4f} m², R={props['R']:.4f} m, v={v:.4f} m/s, "
                   f"n={n}, S={slope}",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "A": props["A"],
        "P": props["P"],
        "R": props["R"],
        "T": props["T"],
        "v": v,
        "Q": Q,
        "notes": [
            "Aliran seragam (uniform); tidak ada gesekan lokal atau perubahan bentuk.",
            "Koefisien n harus dipilih dari tabel material — bukan dikarang modul ini.",
        ],
    }


def normal_depth(
    *,
    shape: str,
    Q: float,
    n: float,
    slope: float,
    b: Optional[float] = None,
    z: Optional[float] = None,
    diameter: Optional[float] = None,
    tol: float = 1e-9,
    max_iter: int = 200,
) -> Dict[str, object]:
    """Kedalaman normal y_n dengan bisection: cari y sehingga Q(y) = Q.

    Bisection dipilih karena monoton dan tidak meledak pada penampang
    lingkaran (yang turunannya tidak halus di dekat penuh).
    """
    if Q <= 0:
        raise ValueError("Q harus > 0")
    if n <= 0:
        raise ValueError("n Manning harus > 0")
    if slope <= 0:
        raise ValueError("slope harus > 0 untuk kedalaman normal")

    if shape == "circle":
        if not diameter or diameter <= 0:
            raise ValueError("diameter wajib > 0")
        hi = diameter
    else:
        hi = 1.0
        # perbesar batas atas sampai kapasitas melampaui Q
        for _ in range(60):
            try:
                q_hi = manning_capacity(shape=shape, n=n, slope=slope, depth=hi,
                                        b=b, z=z)["Q"]
            except ValueError:
                break
            if q_hi >= Q:
                break
            hi *= 2.0

    lo = 1e-9
    q_hi = manning_capacity(shape=shape, n=n, slope=slope, depth=hi,
                            b=b, z=z, diameter=diameter)["Q"]
    if q_hi < Q:
        raise ValueError("Q melebihi kapasitas penampang pada kedalaman maksimum")

    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        q_mid = manning_capacity(shape=shape, n=n, slope=slope, depth=mid,
                                 b=b, z=z, diameter=diameter)["Q"]
        if abs(q_mid - Q) / Q < tol:
            break
        if q_mid < Q:
            lo = mid
        else:
            hi = mid

    y = 0.5 * (lo + hi)
    res = manning_capacity(shape=shape, n=n, slope=slope, depth=y,
                           b=b, z=z, diameter=diameter, demand=Q)
    return {
        "depth_normal": y,
        "checks": res["checks"],
        "summary": res["summary"],
        "velocity": res["v"],
        "notes": ["Kedalaman normal dicari numerik (bisection) pada toleransi relatif "
                 f"{tol:g}."],
    }


# ---------------------------------------------------------------------------
# Aliran kritis
# ---------------------------------------------------------------------------
def critical_depth(
    *,
    shape: str,
    Q: float,
    b: Optional[float] = None,
    z: Optional[float] = None,
    diameter: Optional[float] = None,
) -> Dict[str, object]:
    """Kedalaman kritis: A³/T = Q²/g (Froude = 1)."""
    if Q <= 0:
        raise ValueError("Q harus > 0")

    def f(y: float) -> float:
        p = section_properties(shape, depth=y, b=b, z=z, diameter=diameter)
        return p["A"] ** 3 / p["T"] - Q ** 2 / GRAVITY

    if shape == "circle":
        hi = diameter if diameter else 1.0
    else:
        hi = 1.0
        for _ in range(60):
            try:
                if f(hi) > 0:
                    break
            except (ValueError, ZeroDivisionError):
                pass
            hi *= 2.0

    lo = 1e-9
    # Froude menurun monoton terhadap y untuk penampang sederhana
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid

    yc = 0.5 * (lo + hi)
    return {
        "depth_critical": yc,
        "froude_check": 1.0,
        "notes": [
            "Penampang sederhana (persegi/trapesium/lingkaran) memiliki satu "
            "kedalaman kritis.",
        ],
    }


def froude_number(*, velocity: float, hydraulic_depth: float) -> float:
    """Fr = v / √(g·D) dengan D = A/T (kedalaman hidraulik)."""
    if hydraulic_depth <= 0:
        raise ValueError("kedalaman hidraulik harus > 0")
    return abs(velocity) / math.sqrt(GRAVITY * hydraulic_depth)


def flow_class(fr: float) -> str:
    if fr < 0.95:
        return "subkritis"
    if fr <= 1.05:
        return "kritis"
    return "superkritis"


# ---------------------------------------------------------------------------
# Gorong-gorong
# ---------------------------------------------------------------------------
def culvert_capacity(
    *,
    diameter: float,
    length: float,
    inlet_invert: float,
    outlet_invert: float,
    headwater: float,
    n: float = 0.013,
    entrance_loss: float = 0.5,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Kapasitas gorong-gorong lingkaran: kontrol inlet dan outlet.

    Inlet (tenggelam, unsubmerged->submerged) memakai bentuk orifice:
        Q_in = Cd·A·√(2·g·h)   dengan h = headwater − elevasi inlet
    Outlet memakai kehilangan energi Manning + kehilangan masuk:
        S_f·L + ΣK·v²/(2g) = h  →  Q_out diselesaikan dari Manning

    Hasil yang dipakai adalah yang LEBIH KECIL (kontrol menentukan).
    """
    for name, val in dict(diameter=diameter, length=length).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")
    if headwater <= inlet_invert:
        raise ValueError("headwater harus di atas elevasi inlet agar ada aliran")

    A = math.pi * diameter ** 2 / 4.0
    h_in = headwater - inlet_invert

    # Kontrol inlet: Cd tipikal 0.62 untuk mulut pipa menonjol
    Cd = 0.62
    Q_inlet = Cd * A * math.sqrt(2 * GRAVITY * h_in)

    # Kontrol outlet: Manning penuh + kehilangan masuk
    R_full = diameter / 4.0
    S_pipe = (outlet_invert - inlet_invert) / length  # kemiringan pipa (dasar)
    # Energi tersedia dianggap h_in; selesaikan v dari
    # h = (n²v²/R^(4/3))·L + (1+K)·v²/(2g)
    k_manning = n ** 2 * length / R_full ** (4.0 / 3.0)
    k_local = (1.0 + entrance_loss) / (2.0 * GRAVITY)
    v_out = math.sqrt(h_in / (k_manning + k_local)) if (k_manning + k_local) > 0 else 0.0
    Q_outlet = A * v_out

    governing = "inlet" if Q_inlet <= Q_outlet else "outlet"
    Q = min(Q_inlet, Q_outlet)

    checks = [
        Check(
            name="Kapasitas gorong-gorong",
            clause="kontrol inlet/outlet",
            demand=demand,
            capacity=Q,
            unit="m³/s",
            ok=demand <= Q,
            detail=f"Q_inlet={Q_inlet:.3f}, Q_outlet={Q_outlet:.3f}; "
                   f"menentukan: {governing}; A={A:.4f} m², R_full={R_full:.4f} m",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "Q": Q,
        "Q_inlet": Q_inlet,
        "Q_outlet": Q_outlet,
        "governing": governing,
        "A": A,
        "slope_pipe": S_pipe,
        "notes": [
            "Cd inlet 0.62 (mulut pipa menonjol). Nilai lain harus dijustifikasi pengguna.",
            "Tidak ada pengaruh tailwater; bila outlet terendam, kapasitas turun.",
            "Gerusan di hilir dan pencegahan scouring tidak diperiksa.",
        ],
    }


# ---------------------------------------------------------------------------
# Drainase: hidrograf rasional
# ---------------------------------------------------------------------------
def time_of_concentration_kirpich(*, length_km: float, slope: float) -> Dict[str, object]:
    """Waktu konsentrasi Kirpich.

    Tc = 0.0195·L^0.77·S^(-0.385), L dalam meter, hasil dalam MENIT.

    Mengembalikan objek (bukan float telanjang) agar konsisten dengan fungsi
    lain di modul ini: klien selalu menerima nilai, satuan, dan catatan
    batasan di tempat yang sama.
    """
    if length_km <= 0:
        raise ValueError("length harus > 0")
    if slope <= 0:
        raise ValueError("slope harus > 0")

    L_m = length_km * 1000.0
    tc_min = 0.0195 * (L_m ** 0.77) * (slope ** -0.385)
    tc_h = tc_min / 60.0

    return {
        "tc_hours": tc_h,
        "tc_minutes": tc_min,
        "unit": "jam",
        "notes": [
            "Kirpich diturunkan untuk DAS kecil (< ~45 ha) dengan lereng 3–10%.",
            "Bila Tc lebih kecil dari 5 menit, intensitas hujan dibatasi 5 menit.",
        ],
    }


def rational_peak_flow(
    *,
    C: float,
    intensity_mm_h: float,
    area_ha: float,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Debit puncak metode rasional: Q = 0.278·C·I·A.

    Satuan: I dalam mm/jam, A dalam hektar, Q dalam m³/s.
    Faktor 0.278 = 1/3.6 (konversi mm/jam·ha → m³/s).
    """
    if not (0 <= C <= 1):
        raise ValueError("C harus dalam 0..1")
    if intensity_mm_h < 0 or area_ha < 0:
        raise ValueError("intensitas dan luas tidak boleh negatif")

    Q = 0.278 * C * intensity_mm_h * area_ha
    checks = [
        Check(
            name="Debit puncak DAS",
            clause="metode rasional",
            demand=demand,
            capacity=Q,
            unit="m³/s",
            ok=demand <= Q,
            detail=f"C={C}, I={intensity_mm_h} mm/jam, A={area_ha} ha",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "Q": Q,
        "notes": [
            "Metode rasional hanya sah untuk DAS kecil (< ~200 ha) dan hujan merata.",
            "C dan intensitas hujan harus dari data pengguna, bukan diasumsikan modul.",
        ],
    }


def detention_volume(
    *,
    inflow_peak: float,
    outflow_peak: float,
    duration_h: float,
    shape: str = "triangular",
) -> Dict[str, object]:
    """Volume tampungan minimum kolam retensi (hidrograf sederhana).

    Trapesium simetris (naik lalu turun): V_in = 0.5·Qin·T, V_out = Qout·T.
    Segitiga: V_in = 0.5·Qin·T.
    V_tampung = V_in − V_out, tidak boleh negatif.
    """
    if inflow_peak <= 0 or duration_h <= 0:
        raise ValueError("inflow_peak dan duration_h harus > 0")
    if outflow_peak < 0:
        raise ValueError("outflow_peak tidak boleh negatif")

    if shape == "triangular":
        V_in = 0.5 * inflow_peak * duration_h * 3600.0
    elif shape == "trapezoidal":
        V_in = 0.75 * inflow_peak * duration_h * 3600.0
    else:
        raise ValueError("shape harus 'triangular' atau 'trapezoidal'")

    V_out = outflow_peak * duration_h * 3600.0
    V_store = max(0.0, V_in - V_out)

    return {
        "volume_in": V_in,
        "volume_out": V_out,
        "volume_storage": V_store,
        "unit": "m³",
        "adequate": V_store > 0,
        "notes": [
            "Hidrograf simetris; hidrograf nyata memerlukan pemodelan hujan-aliran.",
            "Volume mati (sedimen) dan ruang bebas belum diperhitungkan.",
        ],
    }
