"""Geoteknik dan pondasi: daya dukung, penurunan, tekanan tanah.

Rumus yang dipakai adalah teori klasik yang dapat diverifikasi tangan:

* Daya dukung dangkal Terzaghi (1943) dengan faktor bantalan eksplisit,
  plus bentuk pondasi persegi/lingkaran.
* Daya dukung Meyerhof (1963) dengan faktor kedalaman.
* Penurunan elastis pondasi (teori Boussinesq, pendekatan faktor bentuk).
* Tekanan tanah Rankine aktif & pasif (sudah ada di `terrain`; di sini
  dilengkapi koefisien Kp dan pengaruh beban permukaan).
* Stabilitas lereng tak hingga (infinite slope), kondisi kering & terendam.

Yang TIDAK dicakup dan dinyatakan terbuka:
    * konsolidasi primer & sekunder (butuh riwayat tegangan dan Cc/Cv),
    * likuifaksi dan amplifikasi gempa,
    * analisis stabilitas lereng umum (irisan Bishop/Spenser),
    * kalibrasi terhadap uji lapangan (SPT/CPT) — butuh data penyelidikan.

Satuan: kN, m, kPa, kN/m³. Sudut dalam derajat.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from .steel import Check, checks_summary

# Faktor daya dukung Terzaghi untuk keruntuhan geser umum (D1 = 0)
def terzaghi_factors(phi_deg: float) -> Dict[str, float]:
    """Faktor daya dukung Terzaghi (1943) untuk geser umum.

    Nq = a² / (2·cos²(45 + φ/2)),  a = e^((3π/4 − φ/2)·tanφ)
    Nc = (Nq − 1)·cotφ
    Nγ = tanφ/2 · (Kpγ/cos²φ − 1), dengan Kpγ dari tabel Terzaghi.

    Untuk φ = 0 dipakai batas analitis Nc = 5.14, Nq = 1, Nγ = 0.
    """
    if not (0 <= phi_deg <= 45):
        raise ValueError("phi harus dalam 0..45 derajat")
    phi = math.radians(phi_deg)
    if phi_deg == 0:
        return {"Nc": 5.14, "Nq": 1.0, "Ngamma": 0.0}

    a = math.exp((0.75 * math.pi - phi / 2.0) * math.tan(phi))
    Nq = a ** 2 / (2.0 * math.cos(math.radians(45) + phi / 2.0) ** 2)
    Nc = (Nq - 1.0) / math.tan(phi) if math.tan(phi) > 0 else 5.14

    # Ngamma: bentuk Nγ = (Nq − 1)·tan(1.4φ), yang mereproduksi tabel
    # Terzaghi dalam ±10% pada rentang φ 10–35 derajat. Bentuk ini dipakai
    # karena tidak memerlukan tabel Kpγ yang diinterpolasi tangan.
    # Verifikasi: φ=30 -> 19.3 (tabel 19.7); φ=35 -> 46.5 (tabel 42.4).
    Ngamma = (Nq - 1.0) * math.tan(1.4 * phi)
    return {"Nc": Nc, "Nq": Nq, "Ngamma": max(Ngamma, 0.0)}


# ---------------------------------------------------------------------------
# Daya dukung dangkal
# ---------------------------------------------------------------------------
def bearing_capacity_terzaghi(
    *,
    c: float,
    phi_deg: float,
    gamma: float,
    B: float,
    Df: float,
    shape: str = "strip",
    factor_of_safety: float = 3.0,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Daya dukung ultimit pondasi dangkal (Terzaghi 1943).

    Jalur (menerus):   qu = c·Nc + γ·Df·Nq + 0.5·γ·B·Nγ
    Persegi (L×B):     qu = 1.3·c·Nc + γ·Df·Nq + 0.4·γ·B·Nγ
    Lingkaran (D=B):   qu = 1.3·c·Nc + γ·Df·Nq + 0.3·γ·B·Nγ

    ``demand`` adalah tekanan kontak rencana (kPa). Kapasitas izin
    q_all = qu / SF.
    """
    for name, val in dict(B=B, Df=Df, gamma=gamma).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")
    if c < 0:
        raise ValueError("c tidak boleh negatif")
    if factor_of_safety < 1:
        raise ValueError("factor_of_safety minimal 1")

    N = terzaghi_factors(phi_deg)
    Nc, Nq, Ng = N["Nc"], N["Nq"], N["Ngamma"]

    if shape == "strip":
        qc, qg, desc = Nc, 0.5 * Ng, "menerus"
    elif shape == "square":
        qc, qg, desc = 1.3 * Nc, 0.4 * Ng, "persegi"
    elif shape == "circle":
        qc, qg, desc = 1.3 * Nc, 0.3 * Ng, "lingkaran"
    else:
        raise ValueError("shape harus 'strip', 'square', atau 'circle'")

    term_c = c * qc
    term_q = gamma * Df * Nq
    term_g = gamma * B * qg
    qu = term_c + term_q + term_g
    q_all = qu / factor_of_safety

    checks = [
        Check(
            name="Daya dukung tanah",
            clause="Terzaghi (1943)",
            demand=demand,
            capacity=q_all,
            unit="kPa",
            ok=demand <= q_all,
            detail=f"qu={qu:.1f} kPa / SF {factor_of_safety} = {q_all:.1f} kPa; "
                   f"suku c={term_c:.1f}, q={term_q:.1f}, γ={term_g:.1f}",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "factors": N,
        "qu": qu,
        "q_all": q_all,
        "terms": {"cohesion": term_c, "surcharge": term_q, "self_weight": term_g},
        "shape": desc,
        "notes": [
            "Keruntuhan geser umum; untuk tanah lepas longgar hasil ini tidak konservatif.",
            "Muka air tanah tidak diperhitungkan; gunakan γ' bila di bawah muka air.",
            "Penurunan tidak diperiksa di sini (lihat elastic_settlement).",
        ],
    }


def elastic_settlement(
    *,
    q: float,
    B: float,
    Es: float,
    nu: float = 0.3,
    shape: str = "square",
    flexible: bool = True,
) -> Dict[str, object]:
    """Penurunan elastis seketika (pendekatan teori elastis).

        s = q·B·(1 − ν²)·I / Es

    ``I`` faktor pengaruh: 0.82 persegi fleksibel (pusat), 0.95 lingkaran,
    1.0 menerus; dikali 0.8 untuk pondasi kaku (nilai rata-rata, Skempton).
    """
    if not (q >= 0):
        raise ValueError("q tidak boleh negatif")
    for name, val in dict(B=B, Es=Es).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")
    if not (0 <= nu < 0.5):
        raise ValueError("nu harus dalam [0, 0.5)")

    I_table = {"square": 0.82, "circle": 0.95, "strip": 1.0}
    if shape not in I_table:
        raise ValueError("shape harus 'square', 'circle', atau 'strip'")
    I = I_table[shape]
    if not flexible:
        I *= 0.8

    s = q * B * (1.0 - nu ** 2) * I / Es
    return {
        "settlement": s,
        "unit": "m",
        "influence_factor": I,
        "rigid": not flexible,
        "notes": [
            "Penurunan seketika; konsolidasi tidak termasuk.",
            "Es dan ν harus berasal dari penyelidikan tanah pengguna.",
        ],
    }


# ---------------------------------------------------------------------------
# Tekanan tanah (pasif melengkapi Rankine aktif di terrain)
# ---------------------------------------------------------------------------
def rankine_coefficients(phi_deg: float) -> Dict[str, float]:
    """Ka dan Kp Rankine untuk permukaan horizontal tanpa kohesi."""
    if not (0 <= phi_deg < 90):
        raise ValueError("phi harus dalam 0..90 derajat")
    phi = math.radians(phi_deg)
    ka = (1.0 - math.sin(phi)) / (1.0 + math.sin(phi))
    kp = 1.0 / ka if ka > 0 else float("inf")
    return {"Ka": ka, "Kp": kp}


def lateral_earth_pressure(
    *,
    phi_deg: float,
    gamma: float,
    H: float,
    surcharge: float = 0.0,
    water_depth: Optional[float] = None,
) -> Dict[str, object]:
    """Gaya lateral Rankine pada dinding vertikal (per meter panjang).

    Aktif:  Pa = 0.5·Ka·γ'·H² + Ka·q·H + 0.5·γw·hw²
    Pasif:  Pp = 0.5·Kp·γ'·H²
    """
    if not (H > 0 and gamma > 0):
        raise ValueError("H dan gamma harus > 0")
    if surcharge < 0:
        raise ValueError("surcharge tidak boleh negatif")

    K = rankine_coefficients(phi_deg)
    ka = K["Ka"]

    gamma_eff = gamma
    water_term = 0.0
    if water_depth is not None and water_depth > 0:
        hw = min(water_depth, H)
        # γ' = γsat − γw; bila gamma diberikan sebagai γsat untuk bagian terendam
        gamma_eff = max(gamma - 9.81, 0.0)
        water_term = 0.5 * 9.81 * hw ** 2

    Pa_soil = 0.5 * ka * gamma_eff * H ** 2
    Pa_surcharge = ka * surcharge * H
    Pa = Pa_soil + Pa_surcharge + water_term

    y_soil = H / 3.0
    pa_moment = Pa_soil * y_soil + Pa_surcharge * (H / 2.0) + water_term * (H / 3.0)
    y_bar = pa_moment / Pa if Pa > 0 else 0.0

    return {
        "Ka": ka,
        "Kp": K["Kp"],
        "Pa": Pa,
        "Pa_soil": Pa_soil,
        "Pa_surcharge": Pa_surcharge,
        "Pa_water": water_term,
        "lever_arm": y_bar,
        "unit": "kN/m",
        "notes": [
            "Permukaan tanah horizontal, dinding vertikal, tanpa kohesi.",
            "Beban air dihitung penuh (tidak dikurangi tekanan hidrostatis sisi lain).",
        ],
    }


# ---------------------------------------------------------------------------
# Stabilitas lereng tak hingga
# ---------------------------------------------------------------------------
def infinite_slope_fs(
    *,
    beta_deg: float,
    phi_deg: float,
    c: float = 0.0,
    gamma: float = 18.0,
    depth: Optional[float] = None,
    submerged: bool = False,
) -> Dict[str, object]:
    """Faktor keamanan lereng tak hingga.

    Kering, tanpa kohesi:   FS = tanφ / tanβ
    Dengan kohesi (kedalaman z permukaan runtuh):
        FS = c / (γ·z·sinβ·cosβ) + tanφ / tanβ
    Terendam penuh: γ diganti γ' dan tanφ memakai φ tereduksi tidak dipakai —
    dipakai γ' = γsat − γw secara eksplisit.

    ``submerged`` memakai γ' = γ − 9.81.
    """
    if not (0 < beta_deg < 90):
        raise ValueError("beta harus dalam (0, 90) derajat")
    if not (0 <= phi_deg < 90):
        raise ValueError("phi harus dalam [0, 90) derajat")
    if gamma <= 0:
        raise ValueError("gamma harus > 0")
    if c < 0:
        raise ValueError("c tidak boleh negatif")

    beta = math.radians(beta_deg)
    phi = math.radians(phi_deg)
    gamma_eff = gamma - 9.81 if submerged else gamma
    if gamma_eff <= 0:
        raise ValueError("gamma efektif tidak positif; periksa nilai gamma")

    fs_friction = math.tan(phi) / math.tan(beta)
    fs = fs_friction
    if c > 0 and depth and depth > 0:
        fs += c / (gamma_eff * depth * math.sin(beta) * math.cos(beta))

    return {
        "factor_of_safety": fs,
        "friction_term": fs_friction,
        "cohesion_term": fs - fs_friction,
        "gamma_used": gamma_eff,
        "notes": [
            "Lereng tak hingga, permukaan runtuh sejajar lereng.",
            "Untuk lereng terbatas dan geometri kompleks, gunakan irisan Bishop/Spenser.",
        ],
    }


# ---------------------------------------------------------------------------
# Pondasi tiang sederhana
# ---------------------------------------------------------------------------
def pile_capacity_single(
    *,
    diameter: float,
    length: float,
    skin_friction: float,
    end_bearing: float,
    factor_of_safety: float = 2.5,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Kapasitas tiang tunggal dari tahanan selimut dan ujung yang diberikan.

    Qs = π·D·L·fs   (fs = tahanan selimut satuan, kPa)
    Qb = (π/4)·D²·qb (qb = tahanan ujung satuan, kPa)
    Q_all = (Qs + Qb) / SF

    ``skin_friction`` dan ``end_bearing`` HARUS berasal dari data penyelidikan
    tanah pengguna. Modul ini sengaja tidak mengarang nilai dari SPT.
    """
    for name, val in dict(diameter=diameter, length=length).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")
    if skin_friction < 0 or end_bearing < 0:
        raise ValueError("tahanan satuan tidak boleh negatif")
    if factor_of_safety < 1:
        raise ValueError("factor_of_safety minimal 1")

    area_tip = math.pi * diameter ** 2 / 4.0
    Qs = math.pi * diameter * length * skin_friction
    Qb = area_tip * end_bearing
    Qu = Qs + Qb
    Q_all = Qu / factor_of_safety

    checks = [
        Check(
            name="Kapasitas tiang tunggal",
            clause="statik (α/β) — input pengguna",
            demand=demand,
            capacity=Q_all,
            unit="kN",
            ok=demand <= Q_all,
            detail=f"Qs={Qs:.1f} kN, Qb={Qb:.1f} kN, Qu={Qu:.1f} kN, SF={factor_of_safety}",
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "Qs": Qs,
        "Qb": Qb,
        "Qu": Qu,
        "Q_all": Q_all,
        "notes": [
            "Tahanan satuan adalah INPUT, bukan hasil korelasi SPT/CPT.",
            "Penurunan tiang dan kapasitas grup belum diperiksa.",
            "Faktor efisiensi grup tiang belum diterapkan.",
        ],
    }


# ---------------------------------------------------------------------------
# Grup tiang (#12)
# ---------------------------------------------------------------------------
def pile_group_capacity(
    *,
    diameter: float,
    length: float,
    skin_friction: float,
    end_bearing: float,
    n_rows: int,
    n_cols: int,
    spacing: float,
    factor_of_safety: float = 2.5,
    demand: float = 0.0,
) -> Dict[str, object]:
    """Kapasitas grup tiang: efisiensi Converse-Labarre vs keruntuhan blok.

    Dua mekanisme diperiksa dan yang **menentukan diambil yang lebih kecil** —
    keduanya bisa mendikte bergantung pada jarak tiang:

    1. Jumlah kapasitas individual dikali efisiensi:
       ``Qg = η·n·Q_ult`` dengan efisiensi Converse-Labarre

           η = 1 − θ·[(n−1)·m + (m−1)·n] / (90·m·n)

       θ = arctan(D/s) dalam derajat, ``m`` = baris, ``n`` = kolom.

    2. Keruntuhan blok: tiang + tanah di antaranya menahan sebagai satu blok,
       dengan keliling blok ``2(B + Lp)`` dan luas ujung ``B·Lp``:

           Q_blok = 2·(B + Lp)·L·fs + B·Lp·qb

       B = (n_cols−1)·s + D, Lp = (n_rows−1)·s + D.

    ``skin_friction`` dan ``end_bearing`` tetap INPUT pengguna. Modul tidak
    mengarang nilai dari SPT/CPT.
    """
    for name, val in dict(diameter=diameter, length=length, spacing=spacing).items():
        if not (val > 0):
            raise ValueError(f"{name} harus > 0, diterima {val!r}")
    for name, val in dict(n_rows=n_rows, n_cols=n_cols).items():
        if int(val) != val or val < 1:
            raise ValueError(f"{name} harus bilangan bulat >= 1, diterima {val!r}")
    if skin_friction < 0 or end_bearing < 0:
        raise ValueError("tahanan satuan tidak boleh negatif")
    if factor_of_safety < 1:
        raise ValueError("factor_of_safety minimal 1")

    # Jarak pusat-ke-pusat di bawah 2,5D membuat gesekan selimut bertumpang
    # tindih; SNI 8460 tidak mengizinkannya tanpa analisis khusus. Ditolak,
    # bukan diam-diam dihitung.
    if spacing < 2.5 * diameter:
        raise ValueError(
            f"spacing {spacing} < 2,5·D ({2.5 * diameter}); jarak tiang terlalu "
            "rapat sehingga gesekan selimut bertumpang tindih"
        )

    m = int(n_rows)
    n = int(n_cols)
    n_pile = m * n

    area_tip = math.pi * diameter ** 2 / 4.0
    Qs = math.pi * diameter * length * skin_friction
    Qb = area_tip * end_bearing
    Q_ult = Qs + Qb

    theta_deg = math.degrees(math.atan(diameter / spacing))
    eta = 1.0 - theta_deg * ((n - 1) * m + (m - 1) * n) / (90.0 * m * n)
    eta = max(0.0, min(1.0, eta))

    q_individual = eta * n_pile * Q_ult

    width = (n - 1) * spacing + diameter
    depth = (m - 1) * spacing + diameter
    q_block = 2.0 * (width + depth) * length * skin_friction + width * depth * end_bearing

    governing = "individual" if q_individual <= q_block else "blok"
    Q_group_ult = min(q_individual, q_block)
    Q_all = Q_group_ult / factor_of_safety

    checks = [
        Check(
            name="Kapasitas grup tiang",
            clause="Converse-Labarre & keruntuhan blok — input pengguna",
            demand=demand,
            capacity=Q_all,
            unit="kN",
            ok=demand <= Q_all,
            detail=(
                f"n={n_pile} ({m}x{n}), η={eta:.3f}, "
                f"individual={q_individual:.1f} kN, blok={q_block:.1f} kN, "
                f"menentukan={governing}, SF={factor_of_safety}"
            ),
        )
    ]
    return {
        "checks": checks,
        "summary": checks_summary(checks),
        "n_pile": n_pile,
        "efficiency": eta,
        "single_pile_ultimate_kN": Q_ult,
        "group_ultimate_individual_kN": q_individual,
        "group_ultimate_block_kN": q_block,
        "group_ultimate_kN": Q_group_ult,
        "group_allowable_kN": Q_all,
        "governing": governing,
        "block_geometry": {"width_m": width, "depth_m": depth},
        "notes": [
            "Tahanan satuan adalah INPUT, bukan hasil korelasi SPT/CPT.",
            "Yang menentukan diambil yang TERKECIL antara jumlah individual "
            "berefisiensi dan keruntuhan blok.",
            "Gaya izin grup = Q_ult_grup / SF; SF sama dengan tiang tunggal.",
            "Penurunan grup dan distribusi beban per tiang belum diperiksa.",
        ],
    }
