"""Model informasi bangunan (BIM): entitas ber-atribut, bukan sekadar massing.

Modul ini memberi setiap objek arsitektur identitas, geometri, level, dan
atribut — sehingga dapat dihitung, dipotong, dan diekspor. Massing visual
tanpa atribut tidak dapat menghasilkan jadwal material, denah, atau deteksi
benturan; itulah yang dilengkapi di sini.

Entitas
    Level      elevasi lantai bernama
    GridLine   garis as (x atau y) bernama
    Wall       dinding dengan ketebalan, material, bukaan
    Opening    pintu/jendela: lebar, tinggi, ambang, tuan rumah (host)
    Slab       pelat lantai/atap dengan poligon
    Roof       atap: datar atau pelana (gable)
    Stair      tangga: jumlah tanjakan, riser, tread, lebar

Keluaran
    quantity_takeoff   jadwal material: volume beton, luas dinding/plester,
                       jumlah pintu/jendela per tipe
    storey_plan        denah potongan datar pada elevasi tertentu
    section            potongan vertikal memanjang
    clash_report       benturan antar-elemen (dinding vs dinding, MEP vs struktur)
    to_ifc             peta entitas ke kelas IFC (IfcWall, IfcDoor, ...)

Yang TIDAK dicakup dan dinyatakan terbuka:
    * penulisan berkas IFC STEP (.ifc) — di sini hanya pemetaan kelas dan
      entitas, bukan serialisasi berkas lengkap;
    * boolean/solid modeling yang presisi (bukaan mengurangi volume dinding
      dihitung sebagai luas bersih, bukan cut solid);
    * join otomatis antar-dinding pada sudut;
    * penulangan pelat dan detail arsitektur akhir.

Satuan: mm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# Entitas dasar
# ---------------------------------------------------------------------------
@dataclass
class Level:
    name: str
    elevation: float

    def as_dict(self) -> Dict[str, object]:
        return {"kind": "level", "name": self.name, "elevation": self.elevation,
                "ifc_class": "IfcBuildingStorey"}


@dataclass
class GridLine:
    name: str
    axis: str          # "x" (garis tegak pada denah) atau "y"
    offset: float
    extent: Tuple[float, float] = (0.0, 0.0)

    def as_dict(self) -> Dict[str, object]:
        return {"kind": "grid", "name": self.name, "axis": self.axis,
                "offset": self.offset, "extent": list(self.extent),
                "ifc_class": "IfcGridAxis"}


@dataclass
class Opening:
    kind: str          # "door" | "window"
    width: float
    height: float
    offset: float      # jarak dari ujung awal dinding ke tepi bukaan
    sill: float = 0.0  # ambang bawah
    family: str = ""   # tipe: "P1", "J2", dst.

    def area(self) -> float:
        return self.width * self.height

    def as_dict(self) -> Dict[str, object]:
        return {"kind": self.kind, "width": self.width, "height": self.height,
                "offset": self.offset, "sill": self.sill, "family": self.family,
                "ifc_class": "IfcDoor" if self.kind == "door" else "IfcWindow"}


@dataclass
class Wall:
    name: str
    start: Point
    end: Point
    thickness: float
    level: str
    height: float
    material: str = "beton"
    openings: List[Opening] = field(default_factory=list)
    exterior: bool = False

    def length(self) -> float:
        return math.dist(self.start, self.end)

    def gross_area(self) -> float:
        return self.length() * self.height

    def opening_area(self) -> float:
        return sum(o.area() for o in self.openings)

    def net_area(self) -> float:
        """Luas bersih: luas bruto dikurangi bukaan, tidak pernah negatif."""
        return max(0.0, self.gross_area() - self.opening_area())

    def volume(self) -> float:
        return self.net_area() * self.thickness

    def direction(self) -> Point:
        dx, dy = self.end[0] - self.start[0], self.end[1] - self.start[1]
        L = self.length()
        return (dx / L, dy / L) if L else (0.0, 0.0)

    def is_horizontal(self, tol: float = 1e-6) -> bool:
        dx, dy = self.direction()
        return abs(dy) <= tol and abs(dx) > tol

    def is_vertical(self, tol: float = 1e-6) -> bool:
        dx, dy = self.direction()
        return abs(dx) <= tol and abs(dy) > tol

    def as_dict(self) -> Dict[str, object]:
        return {
            "kind": "wall", "name": self.name, "start": list(self.start),
            "end": list(self.end), "thickness": self.thickness,
            "level": self.level, "height": self.height,
            "material": self.material, "exterior": self.exterior,
            "length": self.length(), "net_area": self.net_area(),
            "volume": self.volume(),
            "openings": [o.as_dict() for o in self.openings],
            "ifc_class": "IfcWall",
        }


@dataclass
class Slab:
    name: str
    level: str
    polygon: List[Point]
    thickness: float
    material: str = "beton"

    def area(self) -> float:
        """Luas poligon dengan rumus shoelace; selimut nilai mutlak."""
        return abs(polygon_area(self.polygon))

    def volume(self) -> float:
        return self.area() * self.thickness

    def as_dict(self) -> Dict[str, object]:
        return {"kind": "slab", "name": self.name, "level": self.level,
                "polygon": [list(p) for p in self.polygon],
                "thickness": self.thickness, "material": self.material,
                "area": self.area(), "volume": self.volume(),
                "ifc_class": "IfcSlab"}


@dataclass
class Roof:
    name: str
    level: str
    width: float
    length: float
    pitch_deg: float = 0.0
    overhang: float = 0.0
    kind: str = "flat"   # "flat" | "gable"

    def plan_area(self) -> float:
        w = self.width + 2 * self.overhang
        L = self.length + 2 * self.overhang
        return w * L

    def slope_area(self) -> float:
        """Luas permukaan miring. Pelana: dua bidang dengan panjang lereng."""
        if self.kind == "flat" or self.pitch_deg <= 0:
            return self.plan_area()
        half = (self.width + 2 * self.overhang) / 2.0
        slope_len = half / math.cos(math.radians(self.pitch_deg))
        L = self.length + 2 * self.overhang
        return 2.0 * slope_len * L

    def ridge_height(self) -> float:
        if self.kind != "gable" or self.pitch_deg <= 0:
            return 0.0
        return (self.width / 2.0) * math.tan(math.radians(self.pitch_deg))

    def as_dict(self) -> Dict[str, object]:
        return {"kind": "roof", "name": self.name, "level": self.level,
                "type": self.kind, "pitch_deg": self.pitch_deg,
                "plan_area": self.plan_area(), "slope_area": self.slope_area(),
                "ridge_height": self.ridge_height(),
                "ifc_class": "IfcRoof"}


@dataclass
class Stair:
    name: str
    level: str
    total_rise: float
    total_run: float
    width: float
    risers: int

    def riser_height(self) -> float:
        return self.total_rise / self.risers if self.risers else 0.0

    def tread_depth(self) -> float:
        """Satu tanjakan lebih sedikit daripada jumlah riser (rumus tangga)."""
        treads = max(1, self.risers - 1)
        return self.total_run / treads

    def plan_area(self) -> float:
        return self.total_run * self.width

    def comfort_rule(self) -> Dict[str, object]:
        """Aturan kenyamanan 2R + T ≈ 600–650 mm.

        Ini pedoman praktik, bukan angka wajib pada SNI; dilaporkan sebagai
        peringatan, bukan vonis.
        """
        r, t = self.riser_height(), self.tread_depth()
        value = 2 * r + t
        return {"value": value, "ok": 550.0 <= value <= 700.0,
                "note": "2R+T = 600–650 mm adalah pedoman umum kenyamanan."}

    def as_dict(self) -> Dict[str, object]:
        return {"kind": "stair", "name": self.name, "level": self.level,
                "total_rise": self.total_rise, "total_run": self.total_run,
                "width": self.width, "risers": self.risers,
                "riser_height": self.riser_height(),
                "tread_depth": self.tread_depth(),
                "plan_area": self.plan_area(),
                "comfort": self.comfort_rule(),
                "ifc_class": "IfcStair"}


# ---------------------------------------------------------------------------
# Geometri bantu
# ---------------------------------------------------------------------------
def polygon_area(poly: Sequence[Point]) -> float:
    """Rumus shoelace bertanda. Tanda menunjukkan arah lilit (winding)."""
    if len(poly) < 3:
        return 0.0
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def point_in_polygon(pt: Point, poly: Sequence[Point]) -> bool:
    """Ray casting; titik tepat di tepi hasilnya tidak dijamin."""
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < xin:
                inside = not inside
    return inside


def segment_distance(p1: Point, p2: Point, q1: Point, q2: Point) -> float:
    """Jarak terpendek antara dua segmen garis (2D)."""
    if _segments_intersect(p1, p2, q1, q2):
        return 0.0
    return min(
        _point_segment_distance(p1, q1, q2),
        _point_segment_distance(p2, q1, q2),
        _point_segment_distance(q1, p1, p2),
        _point_segment_distance(q2, p1, p2),
    )


def _point_segment_distance(p: Point, a: Point, b: Point) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def _segments_intersect(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    def cross(o: Point, a: Point, b: Point) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    d1 = cross(q1, q2, p1)
    d2 = cross(q1, q2, p2)
    d3 = cross(p1, p2, q1)
    d4 = cross(p1, p2, q2)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return True
    return False


# ---------------------------------------------------------------------------
# Bangunan
# ---------------------------------------------------------------------------
class BuildingModel:
    """Wadah entitas BIM dengan level, grid, dan elemen."""

    def __init__(self, name: str = "Bangunan"):
        self.name = name
        self.levels: Dict[str, Level] = {}
        self.grids: Dict[str, GridLine] = {}
        self.walls: Dict[str, Wall] = {}
        self.slabs: Dict[str, Slab] = {}
        self.roofs: Dict[str, Roof] = {}
        self.stairs: Dict[str, Stair] = {}

    # -- penambahan ---------------------------------------------------------
    def add_level(self, name: str, elevation: float) -> Level:
        lv = Level(name=name, elevation=elevation)
        self.levels[name] = lv
        return lv

    def add_grid(self, name: str, axis: str, offset: float,
                 extent: Tuple[float, float] = (0.0, 0.0)) -> GridLine:
        if axis not in ("x", "y"):
            raise ValueError("axis grid harus 'x' atau 'y'")
        g = GridLine(name=name, axis=axis, offset=offset, extent=extent)
        self.grids[name] = g
        return g

    def add_wall(self, wall: Wall) -> Wall:
        if wall.level not in self.levels:
            raise ValueError(f"Level '{wall.level}' tidak terdaftar")
        if wall.thickness <= 0 or wall.height <= 0:
            raise ValueError("Ketebalan dan tinggi dinding harus > 0")
        if wall.length() <= 0:
            raise ValueError(f"Dinding '{wall.name}' panjangnya nol")
        # Setiap bukaan harus berada DI DALAM panjang dinding. Yang penting
        # adalah ujung terjauh tiap bukaan, bukan jumlah semua lebar.
        for o in wall.openings:
            if o.offset < 0:
                raise ValueError(f"Bukaan pada '{wall.name}' punya offset negatif")
            if o.offset + o.width > wall.length() + 1e-9:
                raise ValueError(
                    f"Bukaan pada '{wall.name}' keluar dari dinding: "
                    f"offset {o.offset:.0f} + lebar {o.width:.0f} = "
                    f"{o.offset + o.width:.0f} > panjang {wall.length():.0f} mm")
            if o.sill + o.height > wall.height + 1e-9:
                raise ValueError(
                    f"Bukaan pada '{wall.name}' lebih tinggi dari dinding: "
                    f"ambang {o.sill:.0f} + tinggi {o.height:.0f} = "
                    f"{o.sill + o.height:.0f} > {wall.height:.0f} mm")
        # Bukaan juga tidak boleh saling menimpa.
        ordered = sorted(wall.openings, key=lambda x: x.offset)
        for prev, nxt in zip(ordered, ordered[1:]):
            if prev.offset + prev.width > nxt.offset and not nxt.kind == "door":
                # Pintu di atas jendela bukan kasus 2D; abaikan bila ambangnya berbeda
                if prev.sill == nxt.sill:
                    raise ValueError(
                        f"Bukaan pada '{wall.name}' saling menimpa di "
                        f"{nxt.offset:.0f} mm")
        self.walls[wall.name] = wall
        return wall

    def add_slab(self, slab: Slab) -> Slab:
        if slab.level not in self.levels:
            raise ValueError(f"Level '{slab.level}' tidak terdaftar")
        if len(slab.polygon) < 3:
            raise ValueError("Poligon pelat butuh minimal 3 titik")
        self.slabs[slab.name] = slab
        return slab

    def add_roof(self, roof: Roof) -> Roof:
        if roof.level not in self.levels:
            raise ValueError(f"Level '{roof.level}' tidak terdaftar")
        self.roofs[roof.name] = roof
        return roof

    def add_stair(self, stair: Stair) -> Stair:
        if stair.level not in self.levels:
            raise ValueError(f"Level '{stair.level}' tidak terdaftar")
        if stair.risers < 2:
            raise ValueError("Tangga butuh minimal 2 riser")
        self.stairs[stair.name] = stair
        return stair

    # -- ringkasan ----------------------------------------------------------
    def storey_height(self, level: str) -> Optional[float]:
        """Tinggi antar-lantai ke level berikutnya di atasnya."""
        ordered = sorted(self.levels.values(), key=lambda l: l.elevation)
        for i, lv in enumerate(ordered):
            if lv.name == level and i + 1 < len(ordered):
                return ordered[i + 1].elevation - lv.elevation
        return None

    def counts(self) -> Dict[str, int]:
        doors = sum(1 for w in self.walls.values() for o in w.openings if o.kind == "door")
        windows = sum(1 for w in self.walls.values() for o in w.openings if o.kind == "window")
        return {
            "levels": len(self.levels),
            "grids": len(self.grids),
            "walls": len(self.walls),
            "slabs": len(self.slabs),
            "roofs": len(self.roofs),
            "stairs": len(self.stairs),
            "doors": doors,
            "windows": windows,
            "total": (len(self.levels) + len(self.grids) + len(self.walls)
                      + len(self.slabs) + len(self.roofs) + len(self.stairs)),
        }

    def as_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "levels": [l.as_dict() for l in sorted(self.levels.values(), key=lambda x: x.elevation)],
            "grids": [g.as_dict() for g in self.grids.values()],
            "walls": [w.as_dict() for w in self.walls.values()],
            "slabs": [s.as_dict() for s in self.slabs.values()],
            "roofs": [r.as_dict() for r in self.roofs.values()],
            "stairs": [s.as_dict() for s in self.stairs.values()],
            "counts": self.counts(),
        }


# ---------------------------------------------------------------------------
# Quantity take-off
# ---------------------------------------------------------------------------
def quantity_takeoff(model: BuildingModel) -> Dict[str, object]:
    """Jadwal material dari geometri nyata.

    Dihitung terpisah per level dan per material, karena itulah bentuk yang
    dipakai untuk pengadaan.
    """
    by_level: Dict[str, Dict[str, float]] = {}
    for lv in model.levels:
        by_level[lv] = {"wall_volume_m3": 0.0, "wall_net_area_m2": 0.0,
                        "slab_volume_m3": 0.0, "slab_area_m2": 0.0,
                        "roof_area_m2": 0.0, "doors": 0.0, "windows": 0.0}

    by_material: Dict[str, float] = {}
    door_types: Dict[str, int] = {}
    window_types: Dict[str, int] = {}

    for w in model.walls.values():
        b = by_level[w.level]
        b["wall_volume_m3"] += w.volume() / 1e9
        b["wall_net_area_m2"] += w.net_area() / 1e6
        by_material[w.material] = by_material.get(w.material, 0.0) + w.volume() / 1e9
        for o in w.openings:
            key = f"{o.kind}:{o.family or 'tak-bernama'}:{o.width:.0f}x{o.height:.0f}"
            if o.kind == "door":
                b["doors"] += 1
                door_types[key] = door_types.get(key, 0) + 1
            else:
                b["windows"] += 1
                window_types[key] = window_types.get(key, 0) + 1

    for s in model.slabs.values():
        b = by_level[s.level]
        b["slab_volume_m3"] += s.volume() / 1e9
        b["slab_area_m2"] += s.area() / 1e6
        by_material[s.material] = by_material.get(s.material, 0.0) + s.volume() / 1e9

    for r in model.roofs.values():
        by_level[r.level]["roof_area_m2"] += r.slope_area() / 1e6

    # Nilai TIDAK dibulatkan di sini: pembulatan 3 desimal pada volume m³
    # menghilangkan ketelitian yang dibutuhkan rekonsiliasi BOQ. Klien boleh
    # membulatkan untuk tampilan.
    return {
        "by_level": by_level,
        "by_material_m3": by_material,
        "door_types": door_types,
        "window_types": window_types,
        "counts": model.counts(),
        "unit": {"volume": "m³", "area": "m²", "count": "buah"},
        "notes": [
            "Volume dinding = luas bersih × ketebalan; bukaan dikurangkan sebagai "
            "luas, bukan potongan solid.",
            "Belum termasuk pembesian, kusen, kaca, dan bahan penutup atap.",
        ],
    }


# ---------------------------------------------------------------------------
# Denah & potongan
# ---------------------------------------------------------------------------
def storey_plan(model: BuildingModel, level: str, *,
                cut_height: float = 1000.0) -> Dict[str, object]:
    """Denah pada satu level: elemen yang terpotong di ketinggian tertentu.

    ``cut_height`` di atas elevasi lantai (1000 mm = ketinggian lazim potongan
    denah arsitektur, di atas ambang jendela sehingga jendela ikut terbaca).
    """
    if level not in model.levels:
        raise ValueError(f"Level '{level}' tidak dikenal")
    lv = model.levels[level]

    walls = []
    for w in model.walls.values():
        if w.level != level:
            continue
        cut = [
            {"family": o.family, "kind": o.kind,
             "from": o.offset, "to": o.offset + o.width}
            for o in w.openings
            if o.sill <= cut_height <= o.sill + o.height
        ]
        walls.append({
            "name": w.name, "start": list(w.start), "end": list(w.end),
            "thickness": w.thickness, "length": w.length(),
            "openings_cut": cut,
        })

    slabs = [{"name": s.name, "polygon": [list(p) for p in s.polygon],
              "area": s.area()} for s in model.slabs.values() if s.level == level]

    stairs = [{"name": s.name, "total_run": s.total_run, "width": s.width}
              for s in model.stairs.values() if s.level == level]

    return {
        "level": level,
        "elevation": lv.elevation,
        "cut_height": cut_height,
        "walls": walls,
        "slabs": slabs,
        "stairs": stairs,
        "grids": [g.as_dict() for g in model.grids.values()],
        "notes": [
            "Bukaan hanya ditandai bila terpotong pada ketinggian potong.",
            "Join sudut antar-dinding belum dirapikan (garis bertemu apa adanya).",
        ],
    }


def section(model: BuildingModel, axis: str = "x", position: float = 0.0) -> Dict[str, object]:
    """Potongan vertikal: dinding yang terpotong garis, dengan elevasinya.

    ``axis="x"`` berarti garis potong sejajar sumbu X pada y = position.
    """
    if axis not in ("x", "y"):
        raise ValueError("axis harus 'x' atau 'y'")

    hit_walls = []
    for w in model.walls.values():
        coord_a = w.start[1] if axis == "x" else w.start[0]
        coord_b = w.end[1] if axis == "x" else w.end[0]
        lo, hi = min(coord_a, coord_b), max(coord_a, coord_b)
        if lo - 1e-9 <= position <= hi + 1e-9 and abs(hi - lo) > 1e-9:
            lv = model.levels[w.level]
            hit_walls.append({
                "name": w.name, "level": w.level, "thickness": w.thickness,
                "base": lv.elevation, "top": lv.elevation + w.height,
            })

    return {
        "axis": axis,
        "position": position,
        "walls_cut": hit_walls,
        "levels": [l.as_dict() for l in sorted(model.levels.values(), key=lambda x: x.elevation)],
        "notes": [
            "Hanya dinding yang berpotongan dengan garis potong yang dilaporkan.",
            "Pelat dan atap belum digambar pada potongan ini.",
        ],
    }


# ---------------------------------------------------------------------------
# Clash detection
# ---------------------------------------------------------------------------
def clash_report(model: BuildingModel, *, tolerance: float = 20.0) -> Dict[str, object]:
    """Deteksi benturan antar-dinding berdasarkan jarak segmen.

    TIGA kasus yang dibedakan, karena konsekuensi desainnya berbeda:

    * **sambungan** — berbagi titik ujung, atau berpotongan tepat di ujung
      salah satu dinding. Ini normal dan TIDAK dilaporkan sebagai bentrok.
    * **tembus** — berpotongan di tengah kedua dinding. Ini cacat model
      (dinding menembus dinding) dan dilaporkan sebagai bentrok.
    * **berdekatan** — tidak berpotongan tetapi lebih rapat dari tolerance,
      sehingga volume bisa bertumpuk. Dilaporkan untuk diperiksa.

    Dinding pada level berbeda tidak dibandingkan.
    """
    walls = list(model.walls.values())
    clashes = []
    for i in range(len(walls)):
        for j in range(i + 1, len(walls)):
            a, b = walls[i], walls[j]
            if a.level != b.level:
                continue
            # Sambungan sejati: ujung-ujung bertemu PERSIS (toleransi kecil).
            # Memakai `tolerance` bentrok di sini akan salah — dua dinding
            # sejajar yang berjarak 15 mm bukan sambungan, melainkan volume
            # yang bertumpuk.
            join_tol = 1e-6
            sharing_endpoint = (
                math.dist(a.start, b.start) < join_tol
                or math.dist(a.start, b.end) < join_tol
                or math.dist(a.end, b.start) < join_tol
                or math.dist(a.end, b.end) < join_tol
            )
            d = segment_distance(a.start, a.end, b.start, b.end)
            if sharing_endpoint:
                continue

            # Berpotongan tetapi bukan di titik ujung: apakah "T" (ujung salah
            # satu dinding menyentuh sisi dinding lain = sambungan) atau "X"
            # (tembus di tengah-tengah = cacat)?
            if d == 0.0:
                ends_of_b_on_a = (_point_segment_distance(b.start, a.start, a.end) < join_tol
                                  or _point_segment_distance(b.end, a.start, a.end) < join_tol)
                ends_of_a_on_b = (_point_segment_distance(a.start, b.start, b.end) < join_tol
                                  or _point_segment_distance(a.end, b.start, b.end) < join_tol)
                if ends_of_b_on_a or ends_of_a_on_b:
                    continue  # sambungan T — bukan bentrok
                clashes.append({
                    "a": a.name, "b": b.name, "level": a.level,
                    "distance": 0.0, "type": "tembus",
                })
            elif d < tolerance:
                clashes.append({
                    "a": a.name, "b": b.name, "level": a.level,
                    "distance": round(d, 3), "type": "berdekatan",
                })

    level_issues = []
    for w in walls:
        if w.level not in model.levels:
            level_issues.append({"wall": w.name, "issue": f"level '{w.level}' tidak ada"})

    return {
        "clashes": clashes,
        "level_issues": level_issues,
        "count": len(clashes),
        "tolerance": tolerance,
        "ok": not clashes and not level_issues,
        "notes": [
            "Hanya dinding-vs-dinding; MEP, struktur, dan arsitektur belum dicampur.",
            "Pertemuan pada satu titik ujung adalah sambungan, bukan bentrok.",
        ],
    }


# ---------------------------------------------------------------------------
# IFC
# ---------------------------------------------------------------------------
IFC_CLASSES = {
    "building": "IfcBuilding",
    "level": "IfcBuildingStorey",
    "grid": "IfcGridAxis",
    "wall": "IfcWall",
    "door": "IfcDoor",
    "window": "IfcWindow",
    "slab": "IfcSlab",
    "roof": "IfcRoof",
    "stair": "IfcStair",
}


def to_ifc(model: BuildingModel) -> Dict[str, object]:
    """Peta entitas ke kelas IFC beserta atribut yang dipetakan.

    Ini BUKAN berkas .ifc; ini struktur data yang siap diserialisasi menjadi
    IFC STEP. Batasan dinyatakan terbuka agar tidak menyesatkan.
    """
    entities = []
    entities.append({"ifc_class": "IfcBuilding", "name": model.name, "attributes": {}})
    for lv in model.levels.values():
        entities.append({"ifc_class": "IfcBuildingStorey", "name": lv.name,
                         "attributes": {"Elevation": lv.elevation}})
    for g in model.grids.values():
        entities.append({"ifc_class": "IfcGridAxis", "name": g.name,
                         "attributes": {"AxisTag": g.name, "Offset": g.offset}})
    for w in model.walls.values():
        entities.append({"ifc_class": "IfcWall", "name": w.name,
                         "attributes": {
                             "Length": w.length(), "Thickness": w.thickness,
                             "Height": w.height, "Material": w.material,
                             "Level": w.level, "IsExternal": w.exterior,
                         }})
        for k, o in enumerate(w.openings):
            entities.append({
                "ifc_class": "IfcDoor" if o.kind == "door" else "IfcWindow",
                "name": f"{w.name}-{o.family or o.kind}-{k + 1}",
                "attributes": {"Width": o.width, "Height": o.height,
                               "Sill": o.sill, "Host": w.name},
            })
    for s in model.slabs.values():
        entities.append({"ifc_class": "IfcSlab", "name": s.name,
                         "attributes": {"Thickness": s.thickness,
                                        "Area": s.area(), "Level": s.level}})
    for r in model.roofs.values():
        entities.append({"ifc_class": "IfcRoof", "name": r.name,
                         "attributes": {"Pitch": r.pitch_deg, "Type": r.kind}})
    for st in model.stairs.values():
        entities.append({"ifc_class": "IfcStair", "name": st.name,
                         "attributes": {"Risers": st.risers, "Width": st.width}})

    by_class: Dict[str, int] = {}
    for e in entities:
        by_class[e["ifc_class"]] = by_class.get(e["ifc_class"], 0) + 1

    return {
        "schema": "IFC4",
        "entities": entities,
        "by_class": by_class,
        "count": len(entities),
        "notes": [
            "Pemetaan kelas dan atribut, BUKAN serialisasi berkas .ifc.",
            "Relasi spasial (IfcRelContainedInSpatialStructure) belum ditulis.",
        ],
    }


# ---------------------------------------------------------------------------
# Contoh bangunan
# ---------------------------------------------------------------------------
def demo_house() -> BuildingModel:
    """Rumah dua lantai sederhana: 8×10 m, empat dinding per lantai.

    Data SINTETIS untuk demonstrasi — bukan bangunan nyata, bukan hasil survei.
    """
    m = BuildingModel("Rumah Tipe 80 (SINTETIS)")
    m.add_level("Lantai 1", 0.0)
    m.add_level("Lantai 2", 3500.0)
    m.add_level("Atap", 7000.0)

    for name, off in (("A", 0.0), ("B", 5000.0), ("C", 10000.0)):
        m.add_grid(name, "x", off, (0.0, 8000.0))
    for name, off in (("1", 0.0), ("2", 4000.0), ("3", 8000.0)):
        m.add_grid(name, "y", off, (0.0, 10000.0))

    for lvl, h in (("Lantai 1", 3500.0), ("Lantai 2", 3500.0)):
        # Dinding luar
        m.add_wall(Wall("W-S-" + lvl, (0, 0), (8000, 0), 200, lvl, h,
                        material="bata", exterior=True,
                        openings=[Opening("door", 900, 2100, 3000, 0, "P1"),
                                  Opening("window", 1200, 1500, 600, 900, "J1")]))
        m.add_wall(Wall("W-E-" + lvl, (0, 8000), (8000, 8000), 200, lvl, h,
                        material="bata", exterior=True,
                        openings=[Opening("window", 1200, 1500, 1200, 900, "J1"),
                                  Opening("window", 1200, 1500, 4600, 900, "J1")]))
        m.add_wall(Wall("W-W-" + lvl, (0, 0), (0, 8000), 200, lvl, h,
                        material="bata", exterior=True,
                        openings=[Opening("window", 1000, 1500, 3200, 900, "J2")]))
        m.add_wall(Wall("W-N-" + lvl, (8000, 0), (8000, 8000), 200, lvl, h,
                        material="bata", exterior=True,
                        openings=[Opening("window", 1000, 1500, 3200, 900, "J2")]))
        # Dinding dalam
        m.add_wall(Wall("W-I-" + lvl, (0, 4000), (8000, 4000), 120, lvl, h,
                        material="bata",
                        openings=[Opening("door", 800, 2100, 2000, 0, "P2")]))
        m.add_slab(Slab("S-" + lvl, lvl,
                        [(0, 0), (8000, 0), (8000, 8000), (0, 8000)], 120))

    m.add_roof(Roof("R-Atap", "Atap", 8000, 8000, pitch_deg=30, overhang=600, kind="gable"))
    m.add_stair(Stair("T-Utama", "Lantai 1", 3500, 4000, 1200, risers=20))
    return m
