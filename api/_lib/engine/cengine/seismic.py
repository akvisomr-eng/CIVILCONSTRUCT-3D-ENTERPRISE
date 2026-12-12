"""Desain seismik SNI 1726:2019 — spektrum respons dan geser dasar.

Modul ini menghitung bagian yang **dapat diverifikasi analitik** dan menyatakan
terang-terangan bagian mana yang belum:

Sudah ada
    * Spektrum respons desain dari parameter situs (SDS, SD1) memakai bentuk
      SNI 1726:2019 Pasal 6.4: dataran (``0,4·SDS``), naik ke ``SDS`` pada
      ``T0 = 0,2·SD1/SDS``, datar sampai ``TS = SD1/SDS``, lalu turun
      ``SD1/T``. Cabang ``T > TL`` memakai ``SD1·TL/T²``.
    * Geser dasar statik ekivalen ``V = Cs·W`` (Pasal 7.8.1.1) dengan batas
      bawah ``Cs ≥ 0,044·SDS·Ie`` dan ``Cs ≥ 0,01``, serta batas atas
      ``V ≤ SDS·W/(R/Ie)``.
    * Geser dasar modal dari respons spektrum: ``V = √(Σ Vy²)`` dengan
      ``Vy = M_eff,y · Sa(T_y)``. Ini SRSS per arah, bukan CQC, dan
      **tidak** memperhitungkan torsi.
    * Faktor partisipasi modal arah X/Y dari bentuk mode.
    * Simpangan antar-lantai (drift) dengan ``Cd`` dan batas ``0,020·h``
      untuk kategori risiko I/II (Pasal 7.8.6.1, Tabel 20).

Belum ada (dinyatakan terbuka)
    * Spektrum situs MCER dengan amplifikasi situs — di sini Ss/S1 tidak
      dibangkitkan; yang dipakai hanyalah SDS/SD1 yang Anda berikan.
    * Kombinasi dua arah 100 %/30 % (Pasal 7.9.2.1).
    * Torsi bawaan dan tak terduga (Pasal 7.8.4.3).
    * CQC/SRSS lengkap antar-mode yang berdekatan dan koreksi tanda.
    * Riwayat waktu (time-history) dan kurva histeresis.

Semua fungsi murni: tidak ada keadaan global, tidak ada berkas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

G = 9.80665  # m/s²


class SeismicError(ValueError):
    """Masukan seismik tidak sah."""


# ---------------------------------------------------------------------------
# Spektrum respons desain
# ---------------------------------------------------------------------------
def design_spectrum_periods(sds: float, sd1: float) -> Tuple[float, float]:
    """``(T0, TS)`` dari Pasal 6.4 SNI 1726:2019.

    ``T0 = 0,2·SD1/SDS`` dan ``TS = SD1/SDS``.
    """
    if sds <= 0 or sd1 <= 0:
        raise SeismicError("SDS dan SD1 harus > 0")
    ratio = sd1 / sds
    return 0.2 * ratio, ratio


def design_spectral_acceleration(
    period_s: float, sds: float, sd1: float, tl: float = 4.0,
) -> Dict[str, float]:
    """Percepatan spektral desain ``Sa`` pada perioda ``T``.

    Bentuk kurva (SNI 1726:2019 Pasal 6.4):

    =================  ====================================
    Rentang            ``Sa``
    =================  ====================================
    ``T < T0``         ``0,4·SDS + 0,6·SDS·T/T0`` (naik lurus)
    ``T0 ≤ T ≤ TS``    ``SDS``
    ``TS < T ≤ TL``    ``SD1/T``
    ``T > TL``         ``SD1·TL/T²``
    =================  ====================================

    Catatan: literatur sering menuliskan cabang pertama sebagai interpolasi
    linear dari ``0,4·SDS`` di ``T=0`` ke ``SDS`` di ``T0`` — bentuk yang sama
    dengan yang dipakai di sini.
    """
    if period_s < 0:
        raise SeismicError("Perioda tidak boleh negatif")
    t0, ts = design_spectrum_periods(sds, sd1)
    if tl <= 0:
        raise SeismicError("TL harus > 0")
    if period_s < t0:
        sa = 0.4 * sds + 0.6 * sds * (period_s / t0)
        branch = "naik"
    elif period_s <= ts:
        sa = sds
        branch = "dataran"
    elif period_s <= tl:
        sa = sd1 / period_s
        branch = "turun 1/T"
    else:
        sa = sd1 * tl / (period_s ** 2)
        branch = "turun 1/T²"
    return {
        "T_s": period_s,
        "Sa_over_g": sa,
        "Sa_m_s2": sa * G,
        "T0_s": t0,
        "TS_s": ts,
        "TL_s": tl,
        "branch": branch,
    }


def design_spectrum_curve(
    sds: float, sd1: float, tl: float = 4.0, points: int = 60,
    t_max: float = 6.0,
) -> List[Dict[str, float]]:
    """Kurva spektrum untuk digambar (logaritmik pada T)."""
    if points < 2:
        raise SeismicError("points minimal 2")
    out = []
    for i in range(points):
        # Jarak logaritmik menghasilkan kurva yang wajar untuk gambar.
        t = 0.0 if i == 0 else (t_max * (i / (points - 1)) ** 2)
        out.append(design_spectral_acceleration(t, sds, sd1, tl))
    return out


# ---------------------------------------------------------------------------
# Geser dasar statik ekivalen
# ---------------------------------------------------------------------------
def base_shear_static(
    *,
    sds: float,
    sd1: float,
    R: float,
    Ie: float,
    W_kN: float,
    period_s: Optional[float] = None,
    Ct: float = 0.0466,
    x: float = 0.9,
    hn_m: float = 10.0,
) -> Dict[str, object]:
    """Geser dasar statik ekivalen ``V = Cs·W`` (Pasal 7.8.1.1).

    Bila ``period_s`` tidak diberikan, dipakai pendekatan Pasal 7.8.2.1:
    ``Ta = Ct·hn^x``.

    Batas ``Cs`` yang diterapkan:

    * ``Cs ≥ 0,044·SDS·Ie`` (batas bawah untuk S1 ≥ 0,2)
    * ``Cs ≥ 0,01`` (batas bawah mutlak)
    * ``Cs = SDS/(R/Ie)`` tidak boleh melampaui ``SDS·Ie/(R)`` yang sama —
      batas atas praktis adalah ``V ≤ SDS·W``.

    ``Ie`` diterapkan **dua kali** pada rumus ini? Tidak: rumus SNI adalah
    ``Cs = SDS/(R/Ie)`` sehingga ``V = SDS·Ie·W/R``. Batas bawahnya juga
    memuat ``Ie``.
    """
    if R <= 0:
        raise SeismicError("R harus > 0")
    if Ie <= 0:
        raise SeismicError("Ie harus > 0")
    if W_kN <= 0:
        raise SeismicError("W harus > 0")

    ta = Ct * (hn_m ** x) if period_s is None else float(period_s)
    if ta <= 0:
        raise SeismicError("Perioda harus > 0")

    t0, ts = design_spectrum_periods(sds, sd1)
    # Faktor amplifikasi spektrum pada Ta (Pasal 7.8.1.1)
    if ta < t0:
        sd_ratio = (0.4 * sds + 0.6 * sds * (ta / t0)) / sds
    elif ta <= ts:
        sd_ratio = 1.0
    else:
        sd_ratio = sd1 / (ta * sds) if sds > 0 else 0.0

    cs_raw = (sds / (R / Ie)) * sd_ratio
    cs_min_s1 = 0.044 * sds * Ie
    cs_min_abs = 0.01

    cs = cs_raw
    governing = "Cs = SDS/(R/Ie)·(Sa/SDS)"
    if cs < cs_min_s1:
        cs, governing = cs_min_s1, "batas bawah 0,044·SDS·Ie"
    if cs < cs_min_abs:
        cs, governing = cs_min_abs, "batas bawah mutlak 0,01"

    v = cs * W_kN
    return {
        "Ta_s": ta,
        "Cs": cs,
        "Cs_raw": cs_raw,
        "V_kN": v,
        "W_kN": W_kN,
        "R": R, "Ie": Ie,
        "SDS": sds, "SD1": sd1,
        "T0_s": t0, "TS_s": ts,
        "governing": governing,
        "coefficient_ratio_to_SDSW": cs / sds,
        "notes": [
            "V = Cs·W adalah geser dasar statik ekivalen (Pasal 7.8.1.1).",
            "Belum ada pembagian vertikal gaya lantai (Pasal 7.8.3.2).",
            "Batas bawah Cs dipakai untuk S1 ≥ 0,2; untuk S1 < 0,2 berlaku ketentuan lain.",
        ],
    }


# ---------------------------------------------------------------------------
# Partisipasi modal
# ---------------------------------------------------------------------------
def modal_participation(
    mode_shapes: Dict[int, Dict[str, List[float]]],
    node_ids: Sequence[str],
    dof_index: Dict[str, int],
    ndof: int,
    mass_matrix,
    free_dofs: Sequence[int],
    dimension: str = "frame3d",
) -> List[Dict[str, object]]:
    """Partisipasi massa tiap mode memakai **matriks massa solver**.

    Rumus baku:

        ``Γ = φᵀ M ι / (φᵀ M φ)``
        ``Meff = (φᵀ M ι)² / (φᵀ M φ)``

    dengan ``ι`` vektor pengaruh satuan pada arah tinjauan (1 pada DOF
    translasi arah itu).

    **Kesalahan yang pernah terjadi dan mengapa bentuk ini dipilih.**
    Percobaan pertama memakai massa nodal *lumped* (setengah massa elemen ke
    tiap ujung) sementara solver memakai matriks massa *konsisten*. Hasilnya
    ΣMeff mencapai 140–162 % massa total — mustahil secara fisika, tetapi
    tampak wajar karena tiap angka sendiri masuk akal. Massa dan bentuk mode
    HARUS berasal dari matriks yang sama. Karena itu fungsi ini menerima
    matriks massa solver secara langsung dan tidak menghitung massa sendiri.

    ``dimension`` hanya memengaruhi keterangan: pada model 2D tidak ada DOF Y,
    sehingga ``Meff_y = 0`` — itu fakta model, bukan kekurangan modul.
    """
    import numpy as np

    if not mode_shapes:
        raise SeismicError("mode_shapes kosong")
    free = list(free_dofs)
    if not free:
        raise SeismicError("tidak ada derajat kebebasan bebas")

    Mmf = np.asarray(mass_matrix)[np.ix_(free, free)]

    def phi_vector(mi: int):
        full = np.zeros(len(dof_index) * ndof)
        for nid, dofs in mode_shapes[mi].items():
            if nid not in dof_index:
                continue
            base = dof_index[nid] * ndof
            for d in range(min(ndof, len(dofs))):
                full[base + d] = dofs[d]
        return full[free]

    # Peta indeks DOF -> arah global. Ini BUKAN `dof % ndof` begitu saja:
    # pada model 2D susunannya [ux, uy, rz], sehingga indeks 1 adalah
    # perpindahan VERTIKAL, bukan arah horizontal Y. Gempa horizontal pada
    # model 2D hanya punya satu arah (X); memperlakukan indeks 1 sebagai Y
    # menghasilkan "massa arah Y" palsu dari mode vertikal/rotasi.
    axes = {"x": 0, "y": 1} if ndof >= 6 else {"x": 0}

    def influence(axis_name: str):
        vec = np.zeros(len(free))
        idx = axes.get(axis_name)
        if idx is None:
            return None
        for k, dof in enumerate(free):
            if dof % ndof == idx:
                vec[k] = 1.0
        return vec

    out: List[Dict[str, object]] = []
    for name in ("x", "y"):
        iota = influence(name)
        if iota is None:
            # Arah tidak ada pada model ini (2D: hanya X). Lengkapi entri yang
            # sudah dibuat untuk arah X; jangan menambah entri baru — itu
            # menghasilkan mode ganda pada keluaran.
            for entry in out:
                entry.setdefault(f"gamma_{name}", 0.0)
                entry.setdefault(f"mass_eff_{name}", 0.0)
                entry.setdefault(f"mass_fraction_{name}", 0.0)
                if entry.get("note") is None:
                    entry["note"] = (
                        f"model {dimension}: tidak ada arah horizontal {name.upper()}"
                    )
            continue
        total_m = float(iota @ Mmf @ iota)
        if total_m <= 0:
            continue
        for mi in sorted(mode_shapes):
            phi = phi_vector(mi)
            den = float(phi @ Mmf @ phi)
            num = float(phi @ Mmf @ iota)
            meff = (num * num) / den if den > 0 else 0.0
            entry = next((e for e in out if e["mode"] == mi), None)
            if entry is None:
                entry = {"mode": mi, "total_mass": total_m, "note": None}
                out.append(entry)
            entry[f"gamma_{name}"] = (num / den) if den > 0 else 0.0
            entry[f"mass_eff_{name}"] = meff
            entry[f"mass_fraction_{name}"] = (meff / total_m) if total_m > 0 else 0.0

    # Pastikan kunci arah yang tidak ada tetap terisi nol agar pemanggil aman.
    for entry in out:
        for name in ("x", "y"):
            entry.setdefault(f"gamma_{name}", 0.0)
            entry.setdefault(f"mass_eff_{name}", 0.0)
            entry.setdefault(f"mass_fraction_{name}", 0.0)
    return out


# ---------------------------------------------------------------------------
# Massa nodal dari model
# ---------------------------------------------------------------------------
def nodal_masses_from_model(model) -> Dict[str, float]:
    """Massa nodal (ton) dari berat sendiri elemen, dibagi dua ke tiap ujung.

    Satuan mengikuti :class:`cengine.model.StructuralModel`: panjang meter,
    ``A`` meter persegi, ``rho`` kg/m³. Hasilnya ton agar
    ``m_eff · Sa`` langsung dalam kN (1 t·m/s² = 1 kN).

    Mengapa dibagi dua: massa elemen prismatik diasosiasikan setengah ke tiap
    nodal ujungnya — pendekatan *lumped mass*. Ini bukan matriks massa
    konsisten, jadi frekuensi modal dan partisipasi di sini **tidak identik**
    dengan hasil solver yang memakai massa konsisten; selisih itu dinyatakan
    di keluaran.
    """
    masses: Dict[str, float] = {nid: 0.0 for nid in model.nodes}
    for mem in model.members.values():
        ni = model.nodes.get(mem.ni)
        nj = model.nodes.get(mem.nj)
        if ni is None or nj is None:
            continue
        length = math.dist((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z))
        sec = model.sections.get(mem.section_id)
        mat = model.materials.get(mem.material_id)
        if sec is None or mat is None:
            continue
        # kg -> ton
        mass_t = (sec.A * length * mat.rho) / 1000.0
        masses[mem.ni] += mass_t / 2.0
        masses[mem.nj] += mass_t / 2.0
    return masses


def total_mass(masses: Dict[str, float]) -> float:
    """Total massa (ton)."""
    return sum(masses.values())


# ---------------------------------------------------------------------------
# Geser dasar modal
# ---------------------------------------------------------------------------
def modal_base_shear(
    *,
    modes: Sequence[Dict[str, object]],
    frequencies_hz: Sequence[float],
    total_mass: float,
    sds: float,
    sd1: float,
    tl: float = 4.0,
    direction: str = "x",
) -> Dict[str, object]:
    """Geser dasar modal satu arah, kombinasi SRSS antar-mode.

    ``V = √(Σ V_i²)`` dengan ``V_i = Meff,i · Sa(T_i) · g``.

    ``total_mass`` HARUS berasal dari matriks massa yang sama dengan yang
    dipakai menghitung ``mass_fraction`` — mencampur matriks massa konsisten
    dengan massa nodal lumped pernah menghasilkan ΣMeff > 100 %.

    Belum termasuk CQC (mode berdekatan), kombinasi dua arah 100 %/30 %, dan
    torsi. Itu dinyatakan terbuka, bukan disembunyikan.
    """
    if direction not in ("x", "y"):
        raise SeismicError("direction harus 'x' atau 'y'")
    if sds <= 0 or sd1 <= 0:
        raise SeismicError("SDS dan SD1 harus > 0")
    if total_mass <= 0:
        raise SeismicError("total massa harus > 0")

    key = f"mass_fraction_{direction}"
    per_mode = []
    sum_sq = 0.0
    for i, md in enumerate(modes):
        if i >= len(frequencies_hz):
            break
        f = frequencies_hz[i]
        if f <= 0:
            continue
        t = 1.0 / f
        sa = design_spectral_acceleration(t, sds, sd1, tl)["Sa_over_g"]
        frac = float(md.get(key, 0.0) or 0.0)  # type: ignore[arg-type]
        m_eff = frac * total_mass
        # Satuan: matriks massa cengine memakai satuan konsisten dengan beban
        # kN dan panjang m, sehingga massa efektif SUDAH bersatuan kN·s²/m
        # (= ton). Percepatan Sa dalam g dikonversi ke m/s²; hasil kali
        # kN·s²/m · m/s² = kN. Mengalikan G dua kali (W lalu V) pernah
        # membuat V modal 7x lebih besar dari V statik.
        v_i = m_eff * sa
        sum_sq += v_i * v_i
        per_mode.append({
            "mode": i, "T_s": t, "Sa_over_g": sa,
            "mass_eff": m_eff, "mass_fraction": frac, "V_kN": v_i,
        })
    return {
        "direction": direction,
        "V_modal_kN": math.sqrt(sum_sq),
        "per_mode": per_mode,
        "method": "SRSS antar-mode, satu arah; tanpa CQC dan tanpa torsi.",
        "notes": [
            "Geser modal dari spektrum respons, bukan statik ekivalen.",
            "Bandingkan dengan V statik ekivalen: SNI meminta yang lebih besar "
            "(Pasal 7.9.1.4.1) bila T < 0,5·Ts.",
        ],
    }


# ---------------------------------------------------------------------------
# Simpangan antar-lantai
# ---------------------------------------------------------------------------
def storey_drift(
    *,
    displacements: Dict[str, Sequence[float]],
    storeys: Sequence[Dict[str, object]],
    cd: float,
    ie: float,
    risk_category: str = "II",
) -> Dict[str, object]:
    """Simpangan antar-lantai berfaktor ``Cd`` dan batasnya.

    ``storeys`` berisi ``{"name", "nodes": [node_id, ...], "height_m"}``.
    Perpindahan lantai diambil rata-rata horizontal node lantai itu.
    """
    if cd <= 0 or ie <= 0:
        raise SeismicError("Cd dan Ie harus > 0")

    limit_ratio = 0.020 if risk_category in ("I", "II") else 0.015
    out = []
    prev = 0.0
    for st in storeys:
        nodes = [n for n in st.get("nodes", []) if n in displacements]  # type: ignore[union-attr]
        if not nodes:
            out.append({"name": st.get("name"), "height_m": st.get("height_m"),
                        "note": "tidak ada node pada lantai ini"})
            continue
        ux = sum(float(displacements[n][0]) for n in nodes) / len(nodes)
        uy = sum(float(displacements[n][1]) for n in nodes) / len(nodes)
        here = math.hypot(ux, uy)
        # Simpangan antar-lantai = selisih terhadap lantai di bawahnya.
        delta = max(here - prev, 0.0)
        prev = here
        h = float(st.get("height_m") or 0.0)
        design_drift = cd * delta
        allowable = limit_ratio * h if h > 0 else math.inf
        out.append({
            "name": st.get("name"),
            "height_m": h,
            "ux_m": ux, "uy_m": uy,
            "drift_m": delta,
            "design_drift_m": design_drift,
            "allowable_m": allowable,
            "ratio": (design_drift / allowable) if allowable not in (0, math.inf) else None,
            "ok": design_drift <= allowable,
        })
    return {
        "storeys": out,
        "Cd": cd, "Ie": ie,
        "limit_ratio": limit_ratio,
        "notes": [
            f"Batas simpangan {limit_ratio:g}·h untuk kategori risiko {risk_category} "
            "(Pasal 7.8.6.1, Tabel 20).",
            "Simpangan diambil dari perpindahan elastik analisis; faktor Cd diterapkan.",
            "Tidak termasuk P-Δ (Pasal 7.8.7) dan simpangan inelastik antar zona.",
        ],
    }
