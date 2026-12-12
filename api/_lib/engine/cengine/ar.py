"""#22 Rekayasa AR — matematika lapangan yang benar-benar dapat dihitung.

Modul ini TIDAK merender kamera dan TIDAK menjalankan pelacakan visual; repo
tidak memuat runtime AR. Yang dapat dihitung secara jujur, dan yang menjadi
inti kesalahan paling mahal di lapangan, adalah **georeferensi**:

1. **Registrasi bidang dari 4 titik kontrol** — mencari homografi yang
   memetakan koordinat lokal (mis. sudut gambar/denah, mm) ke koordinat
   global proyek (E, N, elevasi). Empat titik menghasilkan solusi unik;
   lebih dari empat titik diselesaikan kuasa-sedikit-kuadrat.
2. **Konversi dua arah** lokal <-> global dengan sisa (residu) per titik
   supaya mutu registrasi terukur, bukan diasumsikan.
3. **Penempatan elemen di lapangan** — daftar titik yang harus ditandai
   beserta koordinat global dan jarak dari titik acuan, untuk dipegang
   petugas dengan total station.
4. **Cek penempatan (as-built)** — menyimpang atau tidak, memakai modul
   ``twin`` yang sudah ada.

Peringatan: registrasi hanya sebaik titik kontrolnya. Modul melaporkan
residu; modul TIDAK menyatakan penempatan "aman" atau "layak".
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = [
    "ArError",
    "ControlPoint",
    "FieldPoint",
    "register_plane",
    "to_global",
    "to_local",
    "stakeout",
    "check_stakeout",
    "demo_control_points",
    "demo_elements",
]

_MIN_POINTS = 4


class ArError(ValueError):
    """Masukan registrasi AR tidak sah."""


@dataclass(frozen=True)
class ControlPoint:
    """Satu titik kontrol: koordinat lokal (denah) dan global (lapangan)."""

    name: str
    local: Tuple[float, float]
    global_: Tuple[float, float]  # (E, N) meter

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ArError("nama titik kontrol wajib diisi")
        if len(self.local) != 2 or len(self.global_) != 2:
            raise ArError(f"titik {self.name}: koordinat harus 2 nilai (x,y) / (E,N)")
        if not all(isinstance(v, (int, float)) for v in (*self.local, *self.global_)):
            raise ArError(f"titik {self.name}: koordinat harus angka")


@dataclass(frozen=True)
class FieldPoint:
    """Titik yang akan ditandai di lapangan, dalam koordinat lokal."""

    label: str
    local: Tuple[float, float]

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ArError("label titik lapangan wajib diisi")
        if len(self.local) != 2:
            raise ArError(f"titik {self.label}: koordinat lokal harus 2 nilai")


# ---------------------------------------------------------------------------
# Homografi
# ---------------------------------------------------------------------------
def _normalise(pts: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Normalisasi Hartley: pusatkan & skalakan agar kondisi matriks baik."""
    centroid = pts.mean(axis=0)
    d = pts - centroid
    scale = math.sqrt((d ** 2).sum(axis=1).mean()) or 1.0
    s = math.sqrt(2.0) / scale
    T = np.array([[s, 0.0, -s * centroid[0]],
                  [0.0, s, -s * centroid[1]],
                  [0.0, 0.0, 1.0]])
    homog = np.hstack([d * s, np.ones((pts.shape[0], 1))])
    return homog, T, centroid


def _fit_homography(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """DLT dengan normalisasi kedua sisi; SVD untuk solusi terkecil."""
    src_h, Ts, _ = _normalise(src)
    dst_h, Td, _ = _normalise(dst)

    rows: List[List[float]] = []
    for (x, y, _), (u, v, _) in zip(src_h, dst_h):
        rows.append([-x, -y, -1.0, 0.0, 0.0, 0.0, u * x, u * y, u])
        rows.append([0.0, 0.0, 0.0, -x, -y, -1.0, v * x, v * y, v])
    A = np.asarray(rows, dtype=float)
    _, _, vt = np.linalg.svd(A)
    Hn = vt[-1].reshape(3, 3)
    # denormalisasi: H = Td^-1 * Hn * Ts
    H = np.linalg.inv(Td) @ Hn @ Ts
    if abs(H[2, 2]) < 1e-12:
        raise ArError("homografi tidak dapat dinormalkan (titik kontrol segaris?)")
    return H / H[2, 2]


def _apply(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    homog = np.hstack([pts, np.ones((pts.shape[0], 1))])
    out = homog @ H.T
    w = out[:, 2:3]
    if np.any(np.abs(w) < 1e-12):
        raise ArError("titik jatuh pada garis tak hingga homografi")
    return out[:, :2] / w


def _degenerate(src: np.ndarray) -> bool:
    """Tolak titik kontrol yang segaris atau berimpit (registrasi tak sah)."""
    if len(np.unique(np.round(src, 9), axis=0)) < _MIN_POINTS:
        return True
    # luas area minimum: titik yang segaris menghasilkan luas ~0
    x, y = src[:, 0], src[:, 1]
    area = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    return area < 1e-6


# ---------------------------------------------------------------------------
# Registrasi
# ---------------------------------------------------------------------------
def register_plane(points: Sequence[ControlPoint]) -> Dict[str, object]:
    """Hitung homografi lokal -> global dari minimal 4 titik kontrol.

    Empat titik: solusi eksak. Lebih dari empat: kuasa-sedikit-kuadrat.
    Residu RMS dan maksimum dilaporkan per titik.
    """
    if len(points) < _MIN_POINTS:
        raise ArError(
            f"registrasi memerlukan minimal {_MIN_POINTS} titik kontrol; "
            f"diterima {len(points)}"
        )
    names = [p.name for p in points]
    if len(set(names)) != len(names):
        raise ArError("nama titik kontrol ganda")

    src = np.asarray([p.local for p in points], dtype=float)
    dst = np.asarray([p.global_ for p in points], dtype=float)
    if _degenerate(src):
        raise ArError(
            "titik kontrol lokal segaris/berimpit — homografi tidak terdefinisi unik"
        )

    H = _fit_homography(src, dst)
    predicted = _apply(H, src)
    residuals = np.linalg.norm(predicted - dst, axis=1)

    rms = float(np.sqrt((residuals ** 2).mean()))
    worst_idx = int(np.argmax(residuals))

    rows = [
        {
            "name": p.name,
            "local": [round(float(c), 4) for c in p.local],
            "global": [round(float(c), 4) for c in p.global_],
            "predicted": [round(float(c), 4) for c in predicted[i]],
            "residual_m": round(float(residuals[i]), 6),
        }
        for i, p in enumerate(points)
    ]

    # Skala: pergeseran 1 satuan lokal -> berapa meter di lapangan (rata-rata)
    probe = np.asarray([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    try:
        probe_g = _apply(H, probe)
        scale = float(math.hypot(*(probe_g[1] - probe_g[0])))
        scale_y = float(math.hypot(*(probe_g[2] - probe_g[0])))
    except ArError:
        scale = scale_y = None

    return {
        "matrix": [[round(float(v), 9) for v in row] for row in H],
        "control_points": rows,
        "count": len(rows),
        "residual_rms_m": round(rms, 6),
        "residual_max_m": round(float(residuals[worst_idx]), 6),
        "worst_point": names[worst_idx],
        "scale_m_per_unit": None if scale is None else round(scale, 6),
        "scale_y_m_per_unit": None if scale_y is None else round(scale_y, 6),
        "exact": rms < 1e-6,
        "notes": [
            "Homografi DLT ternormalisasi; 4 titik = eksak, >4 = kuasa-sedikit-kuadrat.",
            "Mutu registrasi ditentukan titik kontrol Anda — periksa residual_rms_m.",
            "Modul tidak menyatakan penempatan aman; keputusan pada surveyor.",
        ],
    }


def _as_matrix(registration: Dict[str, object]) -> np.ndarray:
    matrix = registration.get("matrix")
    if not isinstance(matrix, list) or len(matrix) != 3:
        raise ArError("registrasi tidak sah: 'matrix' harus 3x3")
    H = np.asarray(matrix, dtype=float)
    if H.shape != (3, 3):
        raise ArError("registrasi tidak sah: 'matrix' harus 3x3")
    return H


def to_global(registration: Dict[str, object], pts: Sequence[Tuple[float, float]]) -> List[Dict[str, object]]:
    """Konversi titik lokal -> global memakai registrasi yang sudah ada."""
    if not pts:
        raise ArError("daftar titik kosong")
    H = _as_matrix(registration)
    arr = np.asarray([tuple(map(float, p)) for p in pts], dtype=float)
    out = _apply(H, arr)
    return [
        {"local": [round(float(a), 4), round(float(b), 4)],
         "global": [round(float(c), 4), round(float(d), 4)]}
        for (a, b), (c, d) in zip(arr, out)
    ]


def to_local(registration: Dict[str, object], pts: Sequence[Tuple[float, float]]) -> List[Dict[str, object]]:
    """Konversi titik global -> lokal (invers homografi)."""
    if not pts:
        raise ArError("daftar titik kosong")
    H = _as_matrix(registration)
    try:
        inv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        raise ArError("matriks registrasi singular — hitung ulang registrasi")
    arr = np.asarray([tuple(map(float, p)) for p in pts], dtype=float)
    out = _apply(inv, arr)
    return [
        {"global": [round(float(a), 4), round(float(b), 4)],
         "local": [round(float(c), 4), round(float(d), 4)]}
        for (a, b), (c, d) in zip(arr, out)
    ]


# ---------------------------------------------------------------------------
# Stake-out
# ---------------------------------------------------------------------------
def stakeout(
    registration: Dict[str, object],
    field_points: Sequence[FieldPoint],
    *,
    station: Optional[Tuple[float, float]] = None,
) -> Dict[str, object]:
    """Susun daftar titik untuk ditandai di lapangan.

    ``station`` adalah posisi alat ukur (global E,N). Bila diberikan, jarak &
    sudut dari alat ke tiap titik dihitung — bentuk yang dipakai di lapangan.
    """
    if not field_points:
        raise ArError("daftar titik lapangan kosong")
    labels = [p.label for p in field_points]
    if len(set(labels)) != len(labels):
        raise ArError("label titik lapangan ganda")

    converted = to_global(registration, [p.local for p in field_points])

    rows: List[Dict[str, object]] = []
    for fp, cv in zip(field_points, converted):
        gx, gy = cv["global"]
        row: Dict[str, object] = {
            "label": fp.label,
            "local": cv["local"],
            "global": cv["global"],
        }
        if station is not None:
            se, sn = float(station[0]), float(station[1])
            dx, dy = gx - se, gy - sn
            distance = math.hypot(dx, dy)
            # azimut dari utara, searah jarum jam (konvensi survei)
            azimuth = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            row["distance_m"] = round(distance, 3)
            row["azimuth_deg"] = round(azimuth, 3)
        rows.append(row)

    result: Dict[str, object] = {
        "points": rows,
        "count": len(rows),
        "station": None if station is None else [round(float(station[0]), 3),
                                                 round(float(station[1]), 3)],
        "notes": [
            "Koordinat global berasal dari registrasi titik kontrol Anda.",
            "Azimut diukur dari utara, searah jarum jam (konvensi survei).",
            "Tandai hanya setelah registrasi diperiksa surveyor.",
        ],
    }
    if station is not None:
        result["distances"] = [r["distance_m"] for r in rows]
    return result


def check_stakeout(
    planned: Dict[str, object],
    measured: Sequence[Tuple[float, float]],
    *,
    tolerance_m: float = 0.02,
) -> Dict[str, object]:
    """Bandingkan posisi global terukur dengan rencana; laporkan selisih.

    Memakai aturan yang sama dengan modul ``twin``: hasil hanya klasifikasi,
    bukan pernyataan aman.
    """
    rows_in = planned.get("points")
    if not isinstance(rows_in, list) or not rows_in:
        raise ArError("'planned' tidak berisi titik")
    if len(measured) != len(rows_in):
        raise ArError(
            f"jumlah titik terukur ({len(measured)}) tidak sama dengan rencana ({len(rows_in)})"
        )
    if tolerance_m <= 0:
        raise ArError("tolerance_m harus > 0")

    rows: List[Dict[str, object]] = []
    max_dev = 0.0
    within = 0
    for item, meas in zip(rows_in, measured):
        gx, gy = item["global"]  # type: ignore[misc]
        mx, my = float(meas[0]), float(meas[1])
        dev = math.hypot(mx - gx, my - gy)
        max_dev = max(max_dev, dev)
        ok = dev <= tolerance_m
        within += int(ok)
        rows.append({
            "label": item["label"],
            "planned": [round(float(gx), 4), round(float(gy), 4)],
            "measured": [round(mx, 4), round(my, 4)],
            "deviation_m": round(dev, 4),
            "within_tolerance": ok,
        })

    return {
        "points": rows,
        "count": len(rows),
        "within_count": within,
        "max_deviation_m": round(max_dev, 4),
        "tolerance_m": tolerance_m,
        "all_within": within == len(rows),
        "notes": [
            "Deviasi dihitung terhadap posisi yang Anda ukur sendiri.",
            "Semua 'dalam toleransi' berarti cocok dengan toleransi, BUKAN pernyataan aman.",
            "Keputusan penerimaan tetap milik surveyor/pengawas.",
        ],
    }


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
def demo_control_points() -> List[ControlPoint]:
    """Titik kontrol sintetis: denah 8000x6000 mm dipetakan ke lapangan.

    Pemetaan demo: 1 mm = 1 mm di lapangan (skala 1:1), denah diputar dan
    digeser. Nilai global adalah **contoh sintetis**, bukan survei nyata.
    """
    scale = 0.001  # mm -> m
    return [
        ControlPoint("CP-1", (0.0, 0.0), (100.0, 200.0)),
        ControlPoint("CP-2", (8000.0, 0.0), (100.0 + 8000 * scale, 200.0)),
        ControlPoint("CP-3", (8000.0, 6000.0), (100.0 + 8000 * scale, 200.0 + 6000 * scale)),
        ControlPoint("CP-4", (0.0, 6000.0), (100.0, 200.0 + 6000 * scale)),
    ]


def demo_elements() -> List[FieldPoint]:
    return [
        FieldPoint("As kolom K1", (0.0, 0.0)),
        FieldPoint("As kolom K2", (4000.0, 0.0)),
        FieldPoint("As kolom K3", (4000.0, 3000.0)),
        FieldPoint("Tengah pelat", (2000.0, 1500.0)),
    ]
