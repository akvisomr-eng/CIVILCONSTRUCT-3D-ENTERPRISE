"""#21 Integrasi drone & point cloud — pengolahan data, bukan penerbangan.

Modul ini TIDAK mengendalikan drone dan TIDAK men-decode LAS/LAZ biner (itu
memerlukan pustaka pihak ketiga). Yang dapat dihitung secara jujur dari data
yang diberikan pengguna:

1. **Kualitas data point cloud** — kepadatan (titik/m²), cakupan, dan
   klasifikasi titik. Dasar untuk menilai apakah hasilnya layak dipakai.
2. **Grid DTM dari titik (x, y, z)** — interpolasi *inverse distance
   weighting* untuk membentuk permukaan tanah dan volume galian/timbunan.
3. **Rencana terbang** — hitung jumlah jalur, panjang terbang, dan luas
   cakupan dari spesifikasi kamera. Aritmetika murni; tidak ada telemetri.

Pembacaan file mentah (LAS/LAZ/PCD) tetap tugas pengguna atau pustaka khusus —
dinyatakan terbuka, bukan disembunyikan.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

__all__ = [
    "CloudError",
    "CloudPoints",
    "FlightPlan",
    "cloud_quality",
    "dtm_grid",
    "point_to_cloud_distance",
    "flight_plan",
    "demo_cloud",
]

# Bounding box kecil memakai grid 2D; ini bukan rekonstruksi mesh penuh.
_TOL = 1e-9


class CloudError(ValueError):
    """Masukan point cloud tidak sah."""


@dataclass(frozen=True)
class CloudPoints:
    """Titik 3D dengan label klasifikasi opsional (0 = belum diklasifikasi)."""

    points: Tuple[Tuple[float, float, float], ...]
    classification: Tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not self.points:
            raise CloudError("point cloud kosong")
        if self.classification:
            if len(self.classification) != len(self.points):
                raise CloudError(
                    "jumlah label klasifikasi harus sama dengan jumlah titik"
                )
            if any(c < 0 for c in self.classification):
                raise CloudError("label klasifikasi tidak boleh negatif")

    def __len__(self) -> int:
        return len(self.points)

    def bbox(self) -> Dict[str, Tuple[float, float]]:
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        zs = [p[2] for p in self.points]
        return {
            "x": (min(xs), max(xs)),
            "y": (min(ys), max(ys)),
            "z": (min(zs), max(zs)),
        }


# ---------------------------------------------------------------------------
# 1. Kualitas data
# ---------------------------------------------------------------------------
def cloud_quality(
    cloud: CloudPoints,
    *,
    min_density: float = 50.0,
    ground_class: int = 2,
) -> Dict[str, object]:
    """Nilai kepadatan & komposisi point cloud.

    ``min_density`` (titik/m²) adalah ambang pengguna. Bila luas cakupan nol
    (semua titik segaris) kepadatan tidak dapat dihitung dan dinyatakan null.
    """
    if min_density <= 0:
        raise CloudError("min_density harus > 0")

    bbox = cloud.bbox()
    area = (bbox["x"][1] - bbox["x"][0]) * (bbox["y"][1] - bbox["y"][0])
    area = round(area, 3)
    density: Optional[float] = round(len(cloud) / area, 4) if area > _TOL else None

    labels: Dict[int, int] = {}
    if cloud.classification:
        for c in cloud.classification:
            labels[c] = labels.get(c, 0) + 1
    ground = labels.get(ground_class, 0)
    unclassified = labels.get(0, 0) if labels else len(cloud)

    if density is None:
        verdict = "kepadatan tidak dapat dihitung (cakupan nol)"
        adequate = False
    elif density < min_density:
        verdict = "kepadatan di bawah ambang"
        adequate = False
    else:
        verdict = "kepadatan memenuhi ambang"
        adequate = True

    return {
        "point_count": len(cloud),
        "bbox": {k: [round(v[0], 3), round(v[1], 3)] for k, v in bbox.items()},
        "footprint_area_m2": area,
        "density_per_m2": density,
        "min_density": min_density,
        "adequate_density": adequate,
        "verdict": verdict,
        "classification_counts": {str(k): v for k, v in sorted(labels.items())},
        "ground_class": ground_class,
        "ground_points": ground,
        "unclassified_points": unclassified,
        "notes": [
            "Kepadatan = jumlah titik / luas tapak bounding box (bukan luas permukaan).",
            "Kualitas geometri (RMSE GCP, akurasi) tidak dapat dihitung tanpa titik kontrol.",
            "Modul tidak men-decode LAS/LAZ; titIK harus diberikan sebagai masukan.",
        ],
    }


# ---------------------------------------------------------------------------
# 2. Grid DTM (inverse distance weighting)
# ---------------------------------------------------------------------------
def dtm_grid(
    points: Sequence[Tuple[float, float, float]],
    *,
    cell_size: float,
    power: float = 2.0,
    neighbours: int = 4,
    reference_z: Optional[float] = None,
) -> Dict[str, object]:
    """Bentuk grid DTM dari titik tanah dengan IDW, lalu volume bersih.

    Volume dihitung relatif terhadap ``reference_z`` (mis. elevasi rencana).
    Tanpa ``reference_z`` hanya statistik elevasi yang dilaporkan.
    """
    if not points:
        raise CloudError("titik DTM kosong")
    if cell_size <= 0:
        raise CloudError("cell_size harus > 0")
    if power <= 0:
        raise CloudError("power IDW harus > 0")
    if neighbours < 1:
        raise CloudError("neighbours minimal 1")

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    zs = [p[2] for p in points]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    nx = max(1, int(math.ceil((x1 - x0) / cell_size)))
    ny = max(1, int(math.ceil((y1 - y0) / cell_size)))

    # Batasi ukuran grid agar tidak meledak pada masukan keliru.
    if nx * ny > 250_000:
        raise CloudError(
            f"grid terlalu besar ({nx}x{ny} sel); perkecil cakupan atau besarkan cell_size"
        )

    k = min(neighbours, len(points))
    grid: List[List[Optional[float]]] = []
    z_cells: List[float] = []

    for j in range(ny):
        row: List[Optional[float]] = []
        cy = y0 + (j + 0.5) * cell_size
        for i in range(nx):
            cx = x0 + (i + 0.5) * cell_size
            dists = sorted(
                ((math.hypot(cx - p[0], cy - p[1]), p[2]) for p in points),
                key=lambda t: t[0],
            )[:k]
            wsum = 0.0
            zsum = 0.0
            exact = None
            for d, z in dists:
                if d <= _TOL:
                    exact = z
                    break
                w = 1.0 / (d ** power)
                wsum += w
                zsum += w * z
            value = exact if exact is not None else (zsum / wsum if wsum else None)
            row.append(round(value, 4) if value is not None else None)
            if value is not None:
                z_cells.append(value)
        grid.append(row)

    cell_area = cell_size * cell_size
    result: Dict[str, object] = {
        "grid": {
            "nx": nx,
            "ny": ny,
            "cell_size": cell_size,
            "origin": [round(x0, 3), round(y0, 3)],
            "extent": [round(nx * cell_size, 3), round(ny * cell_size, 3)],
            "z": grid,
        },
        "cell_count": nx * ny,
        "cell_area_m2": round(cell_area, 4),
        "elevation": {
            "min": round(min(z_cells), 4) if z_cells else None,
            "max": round(max(z_cells), 4) if z_cells else None,
        },
        "method": f"IDW power={power}, {k} tetangga terdekat",
        "notes": [
            "Interpolasi IDW deterministik dari titik yang diberikan.",
            "Grid mencakup bounding box titik, termasuk sel kosong di tepi.",
            "Bukan rekonstruksi mesh/triangulasi — hanya permukaan raster.",
        ],
    }

    if reference_z is not None:
        cut = 0.0
        fill = 0.0
        for z in z_cells:
            dz = z - reference_z
            if dz < 0:
                cut += -dz
            else:
                fill += dz
        result["earthwork"] = {
            "reference_z": reference_z,
            "cut_volume_m3": round(cut * cell_area, 3),
            "fill_volume_m3": round(fill * cell_area, 3),
            "net_volume_m3": round((fill - cut) * cell_area, 3),
            "note": "volume = jumlah (z - reference_z) x luas sel",
        }
    return result


# ---------------------------------------------------------------------------
# 3. Rencana terbang drone
# ---------------------------------------------------------------------------
def flight_plan(
    *,
    area_width_m: float,
    area_length_m: float,
    altitude_m: float,
    camera_hfov_deg: float,
    overlap_percent: float = 70.0,
    sidelap_percent: float = 60.0,
) -> Dict[str, object]:
    """Hitung jarak antar-jalur & jumlah jalur terbang dari spesifikasi kamera.

    Model kamera pinhole sederhana dengan sensor tegak lurus arah terbang.
    Asumsi dinyatakan di ``notes`` agar dapat diaudit.
    """
    if area_width_m <= 0 or area_length_m <= 0:
        raise CloudError("dimensi area harus > 0")
    if altitude_m <= 0:
        raise CloudError("ketinggian terbang harus > 0")
    if not 0 < camera_hfov_deg < 180:
        raise CloudError("camera_hfov_deg harus dalam (0, 180)")
    if not 0 <= overlap_percent < 100:
        raise CloudError("overlap harus dalam [0, 100)")
    if not 0 <= sidelap_percent < 100:
        raise CloudError("sidelap harus dalam [0, 100)")

    half_fov = math.radians(camera_hfov_deg / 2.0)
    footprint_width = 2.0 * altitude_m * math.tan(half_fov)
    # sambungan antar-jalur memakai sidelap (arah melintang)
    line_spacing = footprint_width * (1.0 - sidelap_percent / 100.0)
    lines = max(1, int(math.ceil(area_width_m / line_spacing)))
    flight_length = lines * area_length_m + (lines - 1) * line_spacing

    # jarak antar-foto memakai overlap memanjang
    photo_spacing = footprint_width * (1.0 - overlap_percent / 100.0)
    photos_per_line = max(1, int(math.ceil(area_length_m / photo_spacing)))
    total_photos = photos_per_line * lines

    return {
        "footprint_width_m": round(footprint_width, 3),
        "line_spacing_m": round(line_spacing, 3),
        "line_count": lines,
        "flight_length_m": round(flight_length, 2),
        "photo_spacing_m": round(photo_spacing, 3),
        "photos_per_line": photos_per_line,
        "total_photos": total_photos,
        "area_m2": round(area_width_m * area_length_m, 2),
        "area_hectare": round(area_width_m * area_length_m / 10000.0, 4),
        "notes": [
            "Model kamera pinhole tegak lurus arah terbang; tidak ada koreksi distorsi lensa.",
            "Side overlap mengatur jarak jalur; forward overlap mengatur jarak foto.",
            "Belum termasuk waktu balik/transit, baterai, dan kecepatan angin.",
        ],
    }


# ---------------------------------------------------------------------------
# 4. Jarak titik-ke-cloud (untuk deviasi as-built)
# ---------------------------------------------------------------------------
def point_to_cloud_distance(
    query: Sequence[Tuple[float, float, float]],
    cloud: CloudPoints,
) -> Dict[str, object]:
    """Jarak terdekat tiap titik kueri ke cloud. Berguna untuk cek deviasi."""
    if not query:
        raise CloudError("titik kueri kosong")
    rows: List[Dict[str, object]] = []
    for p in query:
        best = None
        for q in cloud.points:
            d = math.dist(p, q)
            if best is None or d < best:
                best = d
        rows.append({
            "point": [round(c, 3) for c in p],
            "nearest_distance": round(best, 4) if best is not None else None,
        })
    dists = [r["nearest_distance"] for r in rows if r["nearest_distance"] is not None]
    return {
        "queries": rows,
        "count": len(rows),
        "max_distance": round(max(dists), 4) if dists else None,
        "mean_distance": round(sum(dists) / len(dists), 4) if dists else None,
        "notes": [
            "Jarak Euclidean ke titik cloud terdekat (brute force).",
            "Untuk cloud besar, saring area sebelum memanggil fungsi ini.",
        ],
    }


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
def demo_cloud() -> CloudPoints:
    """Grid tanah sintetis 20x20 m dengan sedikit kemiringan + 2 titik rendah."""
    pts: List[Tuple[float, float, float]] = []
    labels: List[int] = []
    for i in range(0, 21, 2):          # 11 kolom
        for j in range(0, 21, 2):      # 11 baris
            z = 100.0 + 0.02 * i + 0.01 * j
            pts.append((float(i), float(j), round(z, 3)))
            labels.append(2)           # kelas 2 = tanah
    pts.append((10.0, 10.0, 95.5))     # cekungan sintetis
    labels.append(2)
    return CloudPoints(tuple(pts), tuple(labels))
