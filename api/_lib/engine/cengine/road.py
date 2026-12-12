"""Rekayasa jalan: alinyemen horizontal, vertikal, dan superelevasi.

Rumus yang dipakai adalah geometri jalan raya klasik yang dapat diverifikasi
tangan (AASHTO Green Book; tata cara Bina Marga):

* Tikungan busur lingkaran sederhana: Tc = R·tan(Δ/2),
  Lc = R·Δ(rad), Ec = R·(sec(Δ/2) − 1), M = R·(1 − cos(Δ/2)).
* Tikungan S–C–S (spiral–circle–spiral): panjang spiral minimum dari laju
  perubahan gaya sentrifugal, p = Ls²/(24R), k = Ls/2 − Ls³/(240R²),
  Ts = (R + p)·tan(Δ/2) + k, Ltotal = 2·Ls + R·(Δ − 2θs).
* Kemiringan melintang (superelevasi): e = V²/(127R) − f, dengan f dari
  AASHTO 2011 (tabel berdiameter), dibatasi e maksimum.
* Alinyemen vertikal: kelandaian g1/g2 (persen), A = |g2 − g1|,
  panjang lengkung cembung L = A·S²/(658) bila S ≤ L, dan
  L = 2S − 658/A bila S > L  (S = jarak pandang henti, m; A dalam persen).
  Lengkung cekung memakai 120 + 3,5·S.
* Jarak pandang henti: S = 0,278·V·t + V²/(254·(f ± g)),
  t = 2,5 s (waktu reaksi), f dari kecepatan.

Yang TIDAK dicakup dan dinyatakan terbuka:
    * lapis perkerasan dan tebal struktur (butuh lalu lintas & CBR),
    * drainase jalan dan gorong-gorong (ada di modul `hydraulics`),
    * penampang melintang lengkap (bahu, median, saluran),
    * keselarasan (coordination) alinyemen horizontal–vertikal 3D,
    * volume pekerjaan dari koridor lengkung (kini koridor lurus di `terrain`).

Satuan: m, derajat, persen. Kecepatan km/jam. Sudut defleksi dalam derajat.
Navigasi arah: 0° = utara, searah jarum jam (azimut survei).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from .steel import Check, checks_summary

# AASHTO 2011 — DUA tabel gesek berbeda, jangan pernah ditukar:
#
#  * gesek SAMPING (lateral), Tabel 3-3, dipakai untuk superelevasi:
#    e + f = V²/(127R). Nilainya kecil (0,09–0,28).
#  * gesek PENGEREMAN (longitudinal), Tabel 3-1, dipakai untuk jarak
#    pandang henti. Nilainya besar (0,28–0,40).
#
# Memakai f lateral untuk pengereman membuat jarak henti terlalu panjang
# dan lengkung vertikal terlalu landai — galat lebih dari tiga kali pada
# K lengkung vertikal (84 m/% vs 26 m/% untuk 80 km/jam).
_F_LATERAL = [
    (30, 0.280), (40, 0.230), (50, 0.190), (60, 0.170),
    (70, 0.150), (80, 0.140), (90, 0.130), (100, 0.120),
    (110, 0.110), (120, 0.090), (130, 0.080),
]
_F_BRAKE = [
    (30, 0.400), (40, 0.380), (50, 0.350), (60, 0.330),
    (70, 0.320), (80, 0.310), (90, 0.300), (100, 0.290),
    (110, 0.280), (120, 0.280),
]


# Jarak pandang henti AASHTO 2011 Tabel 3-1 (metrik, kelandaian datar).
# Dipakai sebagai LANTAI, bukan pengganti rumus: rumus dengan friksi
# pengereman pada kecepatan rendah memberi hasil lebih pendek dari tabel
# (40 km/jam → 44,4 m vs tabel 50 m), dan jarak pandang yang lebih pendek
# dari standar berarti tidak aman. Yang dipakai selalu nilai terbesar.
_SSD_TABLE = [
    (20, 20.0), (30, 35.0), (40, 50.0), (50, 65.0), (60, 85.0),
    (70, 105.0), (80, 130.0), (90, 160.0), (100, 185.0),
    (110, 220.0), (120, 250.0),
]


def ssd_table_value(speed_kmh: float) -> float:
    """Jarak pandang henti minimum menurut tabel AASHTO 2011 (m)."""
    return _interp(_SSD_TABLE, speed_kmh)


def _interp(table, speed_kmh: float) -> float:
    if speed_kmh <= table[0][0]:
        return table[0][1]
    if speed_kmh >= table[-1][0]:
        return table[-1][1]
    for (v0, f0), (v1, f1) in zip(table, table[1:]):
        if v0 <= speed_kmh <= v1:
            t = (speed_kmh - v0) / (v1 - v0)
            return f0 + t * (f1 - f0)
    return table[-1][1]


def design_friction(speed_kmh: float) -> float:
    """Koefisien gesek SAMPING desain (AASHTO 2011 Tabel 3-3) — untuk e."""
    if not (20 <= speed_kmh <= 140):
        raise ValueError("kecepatan harus dalam 20..140 km/jam")
    return _interp(_F_LATERAL, speed_kmh)


def braking_friction(speed_kmh: float) -> float:
    """Koefisien gesek PENGEREMAN (AASHTO 2011 Tabel 3-1) — untuk jarak henti."""
    if not (20 <= speed_kmh <= 140):
        raise ValueError("kecepatan harus dalam 20..140 km/jam")
    return _interp(_F_BRAKE, speed_kmh)


def min_radius(speed_kmh: float, e_max: float = 0.08,
               friction: Optional[float] = None) -> Dict[str, float]:
    """Jari-jari minimum dari e + f = V²/(127·R).

    R_min = V² / (127·(e_max + f)).  Contoh AASHTO: V = 80 km/jam,
    e = 8 %, f = 0,14 → R = 6400/(127·0,22) = 229,1 m.
    """
    if e_max <= 0:
        raise ValueError("e_max harus positif")
    f = design_friction(speed_kmh) if friction is None else friction
    if e_max + f <= 0:
        raise ValueError("e_max + f harus positif")
    r = speed_kmh ** 2 / (127.0 * (e_max + f))
    return {
        "speed_kmh": speed_kmh, "e_max": e_max, "friction": f,
        "radius_min": r,
        "note": "R_min = V²/(127(e+f)); e dari tabel AASHTO 2011, f desain.",
    }


def required_superelevation(radius: float, speed_kmh: float,
                            e_max: float = 0.08) -> Dict[str, float]:
    """Superelevasi yang dibutuhkan: e = V²/(127R) − f, dibatasi e_max.

    Bila hasilnya negatif, tikungan dapat dilalui tanpa superelevasi
    (cukup kemiringan normal) — dilaporkan sebagai 0, bukan angka negatif.
    """
    if radius <= 0:
        raise ValueError("radius harus positif")
    f = design_friction(speed_kmh)
    e_req = speed_kmh ** 2 / (127.0 * radius) - f
    e = max(0.0, min(e_req, e_max))
    return {
        "radius": radius, "speed_kmh": speed_kmh, "friction": f,
        "e_required": e_req, "e_used": e,
        "limited_by_e_max": e_req > e_max,
        "no_superelevation_needed": e_req <= 0,
        "note": "e = V²/(127R) − f; negatif berarti kemiringan normal cukup.",
    }


def horizontal_curve_simple(radius: float, delta_deg: float) -> Dict[str, float]:
    """Tikungan busur lingkaran sederhana (tanpa spiral).

    Tc = R·tan(Δ/2)
    Lc = R·Δ, Δ dalam radian
    Ec = R·(sec(Δ/2) − 1)
    M  = R·(1 − cos(Δ/2))
    """
    if radius <= 0:
        raise ValueError("radius harus positif")
    if not (0 < delta_deg < 180):
        raise ValueError("sudut defleksi harus dalam 0..180 derajat")
    half = math.radians(delta_deg) / 2.0
    tc = radius * math.tan(half)
    lc = radius * math.radians(delta_deg)
    ec = radius * (1.0 / math.cos(half) - 1.0)
    m = radius * (1.0 - math.cos(half))
    return {
        "type": "simple", "radius": radius, "delta_deg": delta_deg,
        "tangent": tc, "length_curve": lc, "external": ec,
        "middle_ordinate": m,
        "length_total": 2.0 * tc,
        "note": "Busur lingkaran sederhana: Tc=R·tan(Δ/2), Lc=R·Δ(rad).",
    }


def horizontal_curve_scs(radius: float, delta_deg: float,
                         speed_kmh: float, e_max: float = 0.08,
                         max_spiral_ratio: float = 0.4) -> Dict[str, float]:
    """Tikungan S–C–S: spiral minimum dari laju gaya sentrifugal.

    Ls,min = 0,022·V³/(R·C), C = perubahan percepatan radial (m/s³),
    diambil 1,2 m/s³ (nilai lazim untuk kenyamanan jalan raya).
    Ls dibatasi agar θs = Ls/(2R) ≤ max_spiral_ratio (supaya spiral
    tidak melebihi sebagian besar busur).

    p  = Ls²/(24R) − Ls⁴/(2688R³)
    k  = Ls/2 − Ls³/(240R²)
    θs = Ls/(2R)   (radian)
    Ts = (R + p)·tan(Δ/2) + k
    Lc = R·(Δ − 2θs),  Ltotal = 2Ls + Lc
    """
    if radius <= 0:
        raise ValueError("radius harus positif")
    if not (0 < delta_deg < 180):
        raise ValueError("sudut defleksi harus dalam 0..180 derajat")
    if speed_kmh <= 0:
        raise ValueError("kecepatan harus positif")

    C = 1.2  # m/s^3, kenyamanan lateral
    ls_min = 0.022 * speed_kmh ** 3 / (radius * C)
    # batas geometri: total sudut spiral tidak melebihi delta
    ls_geom_max = 2.0 * radius * math.radians(delta_deg) * max_spiral_ratio
    ls = min(ls_min, ls_geom_max) if ls_geom_max > 0 else ls_min
    ls = max(ls, 1e-9)

    delta = math.radians(delta_deg)
    theta_s = ls / (2.0 * radius)
    p = ls ** 2 / (24.0 * radius) - ls ** 4 / (2688.0 * radius ** 3)
    k = ls / 2.0 - ls ** 3 / (240.0 * radius ** 2)
    ts = (radius + p) * math.tan(delta / 2.0) + k
    lc = max(0.0, radius * (delta - 2.0 * theta_s))
    return {
        "type": "scs", "radius": radius, "delta_deg": delta_deg,
        "speed_kmh": speed_kmh,
        "spiral_length": ls, "spiral_min": ls_min,
        "spiral_limited_by_geometry": ls < ls_min - 1e-9,
        "theta_s_deg": math.degrees(theta_s),
        "shift_p": p, "tangent_offset_k": k,
        "tangent": ts, "length_circle": lc,
        "length_total": 2.0 * ls + lc,
        "note": "Ls,min = 0,022·V³/(R·C), C = 1,2 m/s³.",
    }


def stopping_sight_distance(speed_kmh: float, grade_pct: float = 0.0,
                            friction: Optional[float] = None,
                            reaction_s: float = 2.5) -> Dict[str, float]:
    """Jarak pandang henti AASHTO.

    S = 0,278·V·t + V²/(254·(f ± g))
    Tanda g: menanjak mengurangi jarak pengereman (g positif menambah
    perlambatan) → dipakai f + g saat menanjak. Nilai g dibatasi agar
    penyebut tidak mendekati nol (lereng curam).
    """
    if not (0 < speed_kmh <= 140):
        raise ValueError("kecepatan harus dalam 0..140 km/jam")
    f = braking_friction(speed_kmh) if friction is None else friction
    g = grade_pct / 100.0
    denom = f + g
    if denom <= 0.02:
        raise ValueError("kelandaian terlalu curam untuk jarak henti (f+g terlalu kecil)")
    d_perception = 0.278 * speed_kmh * reaction_s
    d_brake = speed_kmh ** 2 / (254.0 * denom)
    computed = d_perception + d_brake
    floor = ssd_table_value(speed_kmh)
    ssd = max(computed, floor)
    return {
        "speed_kmh": speed_kmh, "grade_pct": grade_pct,
        "friction": f, "reaction_s": reaction_s,
        "distance_perception": d_perception,
        "distance_braking": d_brake,
        "ssd_computed": computed,
        "ssd_table": floor,
        "ssd": ssd,
        "governed_by": "tabel AASHTO" if floor > computed else "rumus",
        "friction_kind": "longitudinal (pengereman, AASHTO Tabel 3-1)",
        "note": ("S = 0,278·V·t + V²/(254(f+g)); f pengereman, bukan f samping. "
                 "Nilai akhir tidak pernah lebih pendek dari tabel AASHTO."),
    }


def vertical_curve(g1_pct: float, g2_pct: float, ssd: float,
                   curve_type: Optional[str] = None) -> Dict[str, float]:
    """Panjang lengkung vertikal dari jarak pandang henti.

    A = |g2 − g1| dalam persen.
    Cembung (crest): L = A·S²/658 bila S ≤ L, selain itu L = 2S − 658/A.
    Cekung (sag):    L = A·S²/(120 + 3,5·S) bila S ≤ L,
                     selain itu L = 2S − (120 + 3,5·S)/A.
    Bentuk ditentukan otomatis bila `curve_type` kosong: g1 > g2 → cembung.
    """
    if ssd <= 0:
        raise ValueError("jarak pandang harus positif")
    A = abs(g2_pct - g1_pct)
    if curve_type is None:
        curve_type = "crest" if g1_pct > g2_pct else "sag"
    if curve_type not in ("crest", "sag"):
        raise ValueError("curve_type harus 'crest' atau 'sag'")

    if A == 0:
        return {
            "type": curve_type, "A": 0.0, "ssd": ssd, "K": float("inf"),
            "length": 0.0, "length_raw": 0.0, "equation": "lurus (A = 0)",
            "satisfied_by_grades": True,
            "note": "Kelandaian sama: tidak perlu lengkung vertikal.",
        }

    if curve_type == "crest":
        length_sight = A * ssd ** 2 / 658.0
        if ssd <= length_sight:
            eq = "L = A·S²/658 (S ≤ L)"
        else:
            # S > L: garis pandang melewati luar lengkung. Bila hasilnya
            # negatif, kelandaian itu sendiri SUDAH memenuhi jarak pandang —
            # panjang untuk jarak pandang adalah nol, bukan angka negatif.
            length_sight = 2.0 * ssd - 658.0 / A
            eq = "L = 2S − 658/A (S > L)"
    else:
        length_sight = A * ssd ** 2 / (120.0 + 3.5 * ssd)
        if ssd <= length_sight:
            eq = "L = A·S²/(120+3,5S) (S ≤ L)"
        else:
            length_sight = 2.0 * ssd - (120.0 + 3.5 * ssd) / A
            eq = "L = 2S − (120+3,5S)/A (S > L)"

    governed_by_grades = length_sight <= 0
    length = max(0.0, length_sight)
    # K = L/A hanya bermakna bila ada lengkung; panjang nol karena kelandaian
    # sudah memenuhi jarak pandang BUKAN berarti K = 0 (itu akan menyesatkan
    # pembaca menjadi "lengkung sangat tajam").
    K = (length / A) if (A and not governed_by_grades) else None

    return {
        "type": curve_type, "A": A, "ssd": ssd, "K": K,
        "length": length, "length_raw": length_sight, "equation": eq,
        "satisfied_by_grades": governed_by_grades,
        "note": ("A dalam persen; K = L/A (m per % kelandaian). "
                 if not governed_by_grades else
                 "Kelandaian sudah memenuhi jarak pandang: panjang untuk jarak "
                 "pandang nol. Panjang lengkung untuk kenyamanan ditetapkan "
                 "perencana, bukan dikarang modul ini."),
    }


def horizontal_alignment(points_csv: str) -> Dict[str, object]:
    """Poligon alinyemen dari titik-titik (x,y) — azimut, jarak, tikungan.

    Titik dipisah titik koma, koordinat dipisah koma:
    `"0,0; 120,0; 120,90"`. Azimut 0° = utara (+y), searah jarum jam.
    Sudut defleksi dihitung sebagai perubahan azimut (0..180), dengan
    arah kiri/kanan dilaporkan — bukan ditebak.
    """
    pts: List[tuple] = []
    for chunk in points_csv.replace("\n", ";").split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = [p.strip() for p in chunk.split(",")]
        if len(parts) != 2:
            raise ValueError(f"titik '{chunk}' harus berbentuk x,y")
        pts.append((float(parts[0]), float(parts[1])))
    if len(pts) < 2:
        raise ValueError("perlu minimal 2 titik")

    legs = []
    total = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist == 0:
            raise ValueError("ada segmen dengan panjang nol")
        az = math.degrees(math.atan2(dx, dy)) % 360.0
        legs.append({"from": [x0, y0], "to": [x1, y1],
                     "length": dist, "azimuth_deg": az})
        total += dist

    curves = []
    for a, b in zip(legs, legs[1:]):
        turn = (b["azimuth_deg"] - a["azimuth_deg"] + 180.0) % 360.0 - 180.0
        curves.append({
            "at": b["from"],
            "azimuth_in": a["azimuth_deg"],
            "azimuth_out": b["azimuth_deg"],
            "deflection_deg": abs(turn),
            "side": "kanan" if turn > 0 else ("kiri" if turn < 0 else "lurus"),
            "signed_turn_deg": turn,
        })

    return {
        "points": [list(p) for p in pts],
        "legs": legs,
        "curves": curves,
        "total_length": total,
        "chord": math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]),
        "note": "Azimut 0° = utara, searah jarum jam. Defleksi = perubahan azimut.",
    }


def road_checks(curve: Dict[str, float], speed_kmh: float,
                e_max: float = 0.08) -> List[Check]:
    """Pemeriksaan kelayakan tikungan terhadap kecepatan rencana."""
    checks: List[Check] = []
    r = float(curve["radius"])
    rmin = min_radius(speed_kmh, e_max)["radius_min"]
    checks.append(Check(
        name="Jari-jari minimum", clause="AASHTO 2011 3.2.3",
        demand=rmin, capacity=r, unit="m", ok=r >= rmin,
        detail=f"R = {r:.1f} m vs R_min = {rmin:.1f} m pada e_max {e_max*100:.0f}%",
    ))
    sup = required_superelevation(r, speed_kmh, e_max)
    checks.append(Check(
        name="Superelevasi", clause="AASHTO 2011 3.3",
        demand=sup["e_used"], capacity=e_max, unit="m/m",
        ok=not sup["limited_by_e_max"],
        detail=f"e dibutuhkan {sup['e_required']*100:.2f}% (maks {e_max*100:.0f}%)",
    ))
    return checks


def alignment_bundle(points_csv: str, radius: float, speed_kmh: float,
                     e_max: float = 0.08,
                     g1_pct: Optional[float] = None,
                     g2_pct: Optional[float] = None) -> Dict[str, object]:
    """Paket lengkap alinyemen: poligon + tikungan + kelayakan + lengkung vertikal."""
    horiz = horizontal_alignment(points_csv)
    curve = horizontal_curve_simple(radius, max(
        [c["deflection_deg"] for c in horiz["curves"]] or [0.0]
    ) or 0.001)
    checks = road_checks(curve, speed_kmh, e_max)
    ssd = stopping_sight_distance(speed_kmh)
    vert = None
    if g1_pct is not None and g2_pct is not None:
        vert = vertical_curve(g1_pct, g2_pct, ssd["ssd"])
    return {
        "horizontal": horiz,
        "design_curve": curve,
        "superelevation": required_superelevation(radius, speed_kmh, e_max),
        "min_radius": min_radius(speed_kmh, e_max),
        "sight_distance": ssd,
        "vertical": vert,
        "checks": [c.as_dict() for c in checks],
        "summary": checks_summary(checks),
        "notes": [
            "Alinyemen dihitung dari koordinat titik yang Anda masukkan.",
            "Perkerasan, drainase, dan penampang melintang belum ada.",
        ],
    }
