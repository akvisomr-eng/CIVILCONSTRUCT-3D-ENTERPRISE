"""Drafting CAD 2D: primitif, transformasi, layer, dimensi, snap, undo/redo.

Ini adalah mesin geometri gambar — bukan sekadar penampil. Setiap operasi
mengembalikan entitas baru atau data yang dapat digambar; tidak ada keadaan
tersembunyi.

Primitif
    Line       dua titik
    Polyline   rantai titik, boleh tertutup
    Arc        pusat, radius, sudut awal & akhir (derajat, berlawanan jarum jam)
    Circle     pusat, radius

Operasi
    offset     garis sejajar pada jarak tertentu (kedua sisi)
    trim       potong segmen di antara dua titik potong
    fillet     busur transisi antara dua segmen lurus
    extend     perpanjang segmen sampai garis lain
    measure    panjang, luas, sudut

Organisasi
    Layer      nama, warna, status kunci/beku
    Dimension  dimensi linier dengan panah & teks terukur
    Snap       titik akhir, tengah, pusat, persilangan, grid — dengan toleransi
    Drawing    wadah entitas + riwayat undo/redo yang dapat dibatasi

Yang TIDAK dicakup dan dinyatakan terbuka:
    * editor grafis interaktif (modul ini mesin, bukan UI);
    * spline, ellips, blok/atribut, xref;
    * output DXF/DWG — belum diserialisasi;
    * toleransi gambar & skala cetak.

Satuan: mm. Sudut: derajat.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# Primitif
# ---------------------------------------------------------------------------
@dataclass
class Line:
    start: Point
    end: Point
    layer: str = "0"

    def length(self) -> float:
        return math.dist(self.start, self.end)

    def direction(self) -> Point:
        L = self.length()
        if L == 0:
            return (0.0, 0.0)
        return ((self.end[0] - self.start[0]) / L, (self.end[1] - self.start[1]) / L)

    def midpoint(self) -> Point:
        return ((self.start[0] + self.end[0]) / 2, (self.start[1] + self.end[1]) / 2)

    def angle_deg(self) -> float:
        dx, dy = self.end[0] - self.start[0], self.end[1] - self.start[1]
        return math.degrees(math.atan2(dy, dx)) % 360.0

    def as_dict(self) -> Dict[str, object]:
        return {"type": "line", "start": list(self.start), "end": list(self.end),
                "layer": self.layer, "length": self.length()}


@dataclass
class Polyline:
    points: List[Point]
    closed: bool = False
    layer: str = "0"

    def segments(self) -> List[Line]:
        pts = self.points + ([self.points[0]] if self.closed and len(self.points) > 2 else [])
        return [Line(a, b, self.layer) for a, b in zip(pts, pts[1:])]

    def length(self) -> float:
        return sum(s.length() for s in self.segments())

    def area(self) -> float:
        """Luas tertutup (shoelace); 0 bila terbuka."""
        if not self.closed or len(self.points) < 3:
            return 0.0
        n = len(self.points)
        s = 0.0
        for i in range(n):
            x1, y1 = self.points[i]
            x2, y2 = self.points[(i + 1) % n]
            s += x1 * y2 - x2 * y1
        return abs(s) / 2.0

    def as_dict(self) -> Dict[str, object]:
        return {"type": "polyline", "points": [list(p) for p in self.points],
                "closed": self.closed, "layer": self.layer,
                "length": self.length(), "area": self.area()}


@dataclass
class Arc:
    center: Point
    radius: float
    start_deg: float
    end_deg: float
    layer: str = "0"

    def sweep_deg(self) -> float:
        """Bukaan sudut berlawanan jarum jam dari awal ke akhir."""
        d = (self.end_deg - self.start_deg) % 360.0
        return d if d != 0 else 360.0

    def length(self) -> float:
        return math.radians(self.sweep_deg()) * self.radius

    def point_at(self, t: float) -> Point:
        """Titik pada busur, t dalam 0..1."""
        a = math.radians(self.start_deg + t * self.sweep_deg())
        return (self.center[0] + self.radius * math.cos(a),
                self.center[1] + self.radius * math.sin(a))

    def as_dict(self) -> Dict[str, object]:
        return {"type": "arc", "center": list(self.center), "radius": self.radius,
                "start_deg": self.start_deg, "end_deg": self.end_deg,
                "sweep_deg": self.sweep_deg(), "length": self.length(),
                "layer": self.layer}


@dataclass
class Circle:
    center: Point
    radius: float
    layer: str = "0"

    def length(self) -> float:
        return 2 * math.pi * self.radius

    def area(self) -> float:
        return math.pi * self.radius ** 2

    def as_dict(self) -> Dict[str, object]:
        return {"type": "circle", "center": list(self.center),
                "radius": self.radius, "length": self.length(),
                "area": self.area(), "layer": self.layer}


@dataclass
class Text:
    """Teks satu baris pada gambar (label, catatan, keterangan)."""

    point: Point
    value: str
    height: float = 250.0
    layer: str = "0"

    def __post_init__(self) -> None:
        if not self.value.strip():
            raise ValueError("nilai teks tidak boleh kosong")
        if self.height <= 0:
            raise ValueError("tinggi teks harus > 0")

    def as_dict(self) -> Dict[str, object]:
        return {"type": "text", "point": list(self.point), "value": self.value,
                "height": self.height, "layer": self.layer}


# ---------------------------------------------------------------------------
# Operasi geometri
# ---------------------------------------------------------------------------
def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def line_intersection(a: Line, b: Line) -> Optional[Point]:
    """Titik potong dua garis TAK TERBATAS; None bila sejajar."""
    x1, y1 = a.start
    x2, y2 = a.end
    x3, y3 = b.start
    x4, y4 = b.end
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-12:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def offset_line(line: Line, distance: float, side: str = "left") -> Line:
    """Garis sejajar pada jarak tertentu.

    ``side="left"`` menggeser ke kiri arah garis (arah start->end), sehingga
    untuk garis mendatar (0,0)->(L,0) hasilnya bergeser ke +y.
    """
    if distance <= 0:
        raise ValueError("distance harus > 0")
    dx, dy = line.direction()
    nx, ny = -dy, dx  # normal kiri
    if side == "right":
        nx, ny = -nx, -ny
    elif side != "left":
        raise ValueError("side harus 'left' atau 'right'")
    shift = (nx * distance, ny * distance)
    return Line(
        (line.start[0] + shift[0], line.start[1] + shift[1]),
        (line.end[0] + shift[0], line.end[1] + shift[1]),
        line.layer,
    )


def trim_line(line: Line, cut_a: Optional[Point], cut_b: Optional[Point]) -> Optional[Line]:
    """Potong `line` sehingga hanya bagian di antara dua titik potong tersisa.

    ``cut_a``/``cut_b`` adalah titik potong dengan objek lain. Bila salah satu
    None, ujung garis asal dipertahankan di sisi itu — perilaku yang sama
    dengan CAD ketika memotong terhadap satu batas saja.
    """
    if cut_a is None and cut_b is None:
        return None

    a = _closest_on_line(line, cut_a) if cut_a is not None else line.start
    b = _closest_on_line(line, cut_b) if cut_b is not None else line.end
    if a is None or b is None or math.dist(a, b) < 1e-9:
        return None
    return Line(a, b, line.layer)


def _closest_on_line(line: Line, p: Point) -> Point:
    """Proyeksi titik ke garis tak terbatas (untuk trim di luar segmen)."""
    ax, ay = line.start
    bx, by = line.end
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return line.start
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2
    return (ax + t * dx, ay + t * dy)


def fillet_lines(a: Line, b: Line, radius: float) -> Dict[str, object]:
    """Busur transisi antara dua segmen lurus.

    Mengembalikan pusat busur, titik singgung pada masing-masing garis, dan
    sudut-sudut busur. Bila garis sejajar, tidak ada fillet — dilaporkan,
    bukan diam-diam mengembalikan nilai palsu.
    """
    if radius <= 0:
        raise ValueError("radius harus > 0")

    inter = line_intersection(a, b)
    if inter is None:
        return {"ok": False, "reason": "Garis sejajar: fillet tidak mungkin"}

    # Arah dari titik potong menuju tiap ujung yang lebih jauh
    def far_dir(line: Line) -> Tuple[float, float]:
        d1 = math.dist(line.start, inter)
        d2 = math.dist(line.end, inter)
        p = line.end if d2 >= d1 else line.start
        vx, vy = p[0] - inter[0], p[1] - inter[1]
        L = math.hypot(vx, vy)
        return (vx / L, vy / L) if L else (0.0, 0.0)

    u, v = far_dir(a), far_dir(b)
    dot = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
    theta = math.acos(dot)  # sudut antara kedua arah
    if theta < 1e-9 or abs(theta - math.pi) < 1e-9:
        return {"ok": False, "reason": "Segmen segaris: fillet tidak terdefinisi"}

    # Jarak dari titik potong ke titik singgung
    t_dist = radius / math.tan(theta / 2.0)
    if t_dist > math.dist(a.start, a.end) or t_dist > math.dist(b.start, b.end):
        return {"ok": False, "reason": "Radius terlalu besar untuk panjang segmen"}

    tan_a = (inter[0] + u[0] * t_dist, inter[1] + u[1] * t_dist)
    tan_b = (inter[0] + v[0] * t_dist, inter[1] + v[1] * t_dist)

    # Pusat busur: sepanjang garis bagi, sejauh r/sin(theta/2)
    bis = (u[0] + v[0], u[1] + v[1])
    bl = math.hypot(*bis)
    if bl < 1e-12:
        return {"ok": False, "reason": "Tidak dapat menentukan garis bagi"}
    centre_dist = radius / math.sin(theta / 2.0)
    centre = (inter[0] + bis[0] / bl * centre_dist,
              inter[1] + bis[1] / bl * centre_dist)

    ang_a = math.degrees(math.atan2(tan_a[1] - centre[1], tan_a[0] - centre[0])) % 360
    ang_b = math.degrees(math.atan2(tan_b[1] - centre[1], tan_b[0] - centre[0])) % 360

    return {
        "ok": True,
        "centre": centre,
        "tangent_a": tan_a,
        "tangent_b": tan_b,
        "radius": radius,
        "start_deg": ang_a,
        "end_deg": ang_b,
        "angle_between_deg": math.degrees(theta),
        "arc": Arc(centre, radius, ang_a, ang_b),
    }


def extend_line(line: Line, boundary: Line, end: str = "end") -> Optional[Line]:
    """Perpanjang salah satu ujung `line` sampai memotong `boundary`."""
    if end not in ("start", "end"):
        raise ValueError("end harus 'start' atau 'end'")
    inter = line_intersection(line, boundary)
    if inter is None:
        return None
    if end == "end":
        return Line(line.start, inter, line.layer)
    return Line(inter, line.end, line.layer)


# ---------------------------------------------------------------------------
# Layer
# ---------------------------------------------------------------------------
@dataclass
class Layer:
    name: str
    color: str = "#ffffff"
    locked: bool = False
    frozen: bool = False

    def editable(self) -> bool:
        return not (self.locked or self.frozen)


class LayerTable:
    def __init__(self):
        self.layers: Dict[str, Layer] = {"0": Layer("0")}

    def add(self, layer: Layer) -> Layer:
        if layer.name in self.layers:
            raise ValueError(f"Layer '{layer.name}' sudah ada")
        self.layers[layer.name] = layer
        return layer

    def get(self, name: str) -> Optional[Layer]:
        return self.layers.get(name)

    def require_editable(self, name: str) -> Layer:
        lv = self.layers.get(name)
        if lv is None:
            raise ValueError(f"Layer '{name}' tidak terdaftar")
        if not lv.editable():
            raise ValueError(f"Layer '{name}' terkunci atau beku")
        return lv

    def visible(self) -> List[str]:
        return [n for n, l in self.layers.items() if not l.frozen]


# ---------------------------------------------------------------------------
# Dimensi
# ---------------------------------------------------------------------------
@dataclass
class Dimension:
    p1: Point
    p2: Point
    offset: float = 10.0
    text: Optional[str] = None
    layer: str = "0"

    def measured(self) -> float:
        return math.dist(self.p1, self.p2)

    def label(self) -> str:
        """Teks terukur; presisi 1 desimal seperti praktik gambar kerja."""
        if self.text:
            return self.text
        return f"{self.measured():.1f}"

    def to_entities(self) -> List[object]:
        """Pecah dimensi menjadi garis + teks yang dapat digambar/diekspor.

        Dimensi lurus sejajar sumbu: garis ukur di antara dua garis bantu,
        garis bantu dari titik ukur ke garis ukur, dan teks label terpusat.
        Offset diberikan tegak lurus arah ukur.
        """
        p1 = (float(self.p1[0]), float(self.p1[1]))
        p2 = (float(self.p2[0]), float(self.p2[1]))
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length = math.hypot(dx, dy)
        if length == 0:
            raise ValueError("dimensi dengan dua titik berimpit tidak dapat digambar")
        # vektor normal satuan (tegak lurus arah ukur)
        nx, ny = -dy / length, dx / length
        a = (p1[0] + nx * self.offset, p1[1] + ny * self.offset)
        b = (p2[0] + nx * self.offset, p2[1] + ny * self.offset)

        height = max(abs(self.offset) * 0.25, 1.0)
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        label_point = (mid[0] + nx * height * 0.6, mid[1] + ny * height * 0.6)

        return [
            Line(a, b, self.layer),        # garis ukur
            Line(p1, a, self.layer),       # garis bantu 1
            Line(p2, b, self.layer),       # garis bantu 2
            Text(label_point, self.label(), height, self.layer),
        ]

    def as_dict(self) -> Dict[str, object]:
        return {"type": "dimension", "p1": list(self.p1), "p2": list(self.p2),
                "offset": self.offset, "measured": self.measured(),
                "label": self.label(), "layer": self.layer}


# ---------------------------------------------------------------------------
# Snap
# ---------------------------------------------------------------------------
SNAP_KINDS = ("endpoint", "midpoint", "center", "intersection", "grid")


def snap_point(
    cursor: Point,
    entities: Sequence[object],
    *,
    tolerance: float = 50.0,
    grid: Optional[float] = None,
    kinds: Sequence[str] = SNAP_KINDS,
) -> Optional[Dict[str, object]]:
    """Cari titik snap terdekat dalam toleransi.

    Prioritas: endpoint > intersection > midpoint > center > grid.

    Persilangan sengaja didahulukan di atas titik tengah. Ketika dua garis
    bersilangan tepat di titik tengahnya (kasus yang sangat lazim pada denah),
    keduanya berada pada koordinat yang sama dan berjarak sama dari kursor;
    tanpa urutan tetap, hasilnya bergantung pada urutan pemeriksaan internal.
    Persilangan dipilih karena ia menyatakan pertemuan dua objek.

    Mengembalikan None bila tidak ada yang dalam toleransi — bukan titik
    karangan.
    """
    if tolerance <= 0:
        raise ValueError("tolerance harus > 0")

    candidates: List[Tuple[int, float, str, Point]] = []

    def add(kind: str, pt: Point) -> None:
        if kind not in kinds:
            return
        d = math.dist(cursor, pt)
        if d <= tolerance:
            priority = {"endpoint": 0, "intersection": 1, "midpoint": 2,
                        "center": 3, "grid": 4}.get(kind, 9)
            candidates.append((priority, d, kind, pt))

    lines: List[Line] = []
    for e in entities:
        if isinstance(e, Line):
            add("endpoint", e.start)
            add("endpoint", e.end)
            add("midpoint", e.midpoint())
            lines.append(e)
        elif isinstance(e, Polyline):
            for s in e.segments():
                add("endpoint", s.start)
                add("endpoint", s.end)
                add("midpoint", s.midpoint())
                lines.append(s)
        elif isinstance(e, (Arc, Circle)):
            c = e.center
            add("center", c)
            if isinstance(e, Arc):
                add("endpoint", e.point_at(0.0))
                add("endpoint", e.point_at(1.0))
                add("midpoint", e.point_at(0.5))

    # Persilangan antar-garis
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            p = line_intersection(lines[i], lines[j])
            if p is not None:
                add("intersection", p)

    if grid and grid > 0:
        gx = round(cursor[0] / grid) * grid
        gy = round(cursor[1] / grid) * grid
        add("grid", (gx, gy))

    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1]))
    priority, dist, kind, pt = candidates[0]
    return {"kind": kind, "point": pt, "distance": dist}


# ---------------------------------------------------------------------------
# Gambar + undo/redo
# ---------------------------------------------------------------------------
class Drawing:
    """Wadah entitas dengan riwayat undo/redo berbasis snapshot.

    Snapshot dipakai, bukan daftar perintah, karena operasi seperti trim dan
    fillet mengubah entitas di tempat; snapshot menjamin undo selalu benar
    apa pun operasinya.
    """

    def __init__(self, max_history: int = 50):
        if max_history < 1:
            raise ValueError("max_history minimal 1")
        self.entities: List[object] = []
        self.layers = LayerTable()
        self.max_history = max_history
        self._undo: List[List[object]] = []
        self._redo: List[List[object]] = []

    # -- riwayat ------------------------------------------------------------
    def _snapshot(self) -> None:
        self._undo.append(copy.deepcopy(self.entities))
        if len(self._undo) > self.max_history:
            self._undo.pop(0)
        self._redo.clear()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(copy.deepcopy(self.entities))
        self.entities = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(copy.deepcopy(self.entities))
        self.entities = self._redo.pop()
        return True

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    # -- operasi ------------------------------------------------------------
    def add(self, entity) -> object:
        layer = getattr(entity, "layer", "0")
        self.layers.require_editable(layer)
        self._snapshot()
        self.entities.append(entity)
        return entity

    def remove(self, entity) -> bool:
        layer = getattr(entity, "layer", "0")
        self.layers.require_editable(layer)
        if entity not in self.entities:
            return False
        self._snapshot()
        self.entities.remove(entity)
        return True

    def replace(self, old, new) -> bool:
        layer = getattr(old, "layer", "0")
        self.layers.require_editable(layer)
        if old not in self.entities:
            return False
        self._snapshot()
        idx = self.entities.index(old)
        self.entities[idx] = new
        return True

    def visible_entities(self) -> List[object]:
        frozen = {n for n, l in self.layers.layers.items() if l.frozen}
        return [e for e in self.entities if getattr(e, "layer", "0") not in frozen]

    # -- pengukuran ---------------------------------------------------------
    def total_length(self) -> float:
        total = 0.0
        for e in self.entities:
            if hasattr(e, "length"):
                total += e.length()
            elif isinstance(e, Dimension):
                total += e.measured()
        return total

    def bbox(self) -> Optional[Dict[str, float]]:
        pts: List[Point] = []
        for e in self.entities:
            if isinstance(e, Line):
                pts += [e.start, e.end]
            elif isinstance(e, Polyline):
                pts += e.points
            elif isinstance(e, Circle):
                pts += [(e.center[0] - e.radius, e.center[1] - e.radius),
                        (e.center[0] + e.radius, e.center[1] + e.radius)]
            elif isinstance(e, Arc):
                # Hanya busur yang NYATA, bukan lingkaran penuh. Memakai
                # bbox lingkaran membuat extent gambar terlalu besar dan
                # zoom-ke-gambar jadi meleset.
                pts += [e.point_at(0.0), e.point_at(1.0)]
                for card in (0.0, 90.0, 180.0, 270.0):
                    swept = (card - e.start_deg) % 360.0
                    if swept <= e.sweep_deg():
                        a = math.radians(card)
                        pts.append((e.center[0] + e.radius * math.cos(a),
                                    e.center[1] + e.radius * math.sin(a)))
            elif isinstance(e, Dimension):
                pts += [e.p1, e.p2]
        if not pts:
            return None
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return {"min_x": min(xs), "min_y": min(ys), "max_x": max(xs), "max_y": max(ys)}

    def as_dict(self) -> Dict[str, object]:
        return {
            "entities": [e.as_dict() for e in self.entities],
            "layers": [{"name": l.name, "color": l.color, "locked": l.locked,
                        "frozen": l.frozen} for l in self.layers.layers.values()],
            "count": len(self.entities),
            "can_undo": self.can_undo(),
            "can_redo": self.can_redo(),
            "notes": [
                "Mesin geometri; gambar interaktif belum ada.",
                "Ekspor DXF/DWG belum diimplementasikan.",
            ],
        }


# ---------------------------------------------------------------------------
# Contoh gambar
# ---------------------------------------------------------------------------
def demo_drawing() -> Drawing:
    """Denah sederhana SINTETIS: dinding, pintu sebagai busur, dimensi."""
    d = Drawing()
    d.layers.add(Layer("DINDING", color="#e8e8e8"))
    d.layers.add(Layer("DIMENSI", color="#00b0ff"))
    d.layers.add(Layer("PINTU", color="#ffb300"))

    d.add(Polyline([(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
                   closed=True, layer="DINDING"))
    d.add(Line((0, 3000), (8000, 3000), layer="DINDING"))
    d.add(Arc((3000, 0), 900, 0, 90, layer="PINTU"))
    d.add(Dimension((0, 0), (8000, 0), offset=-500, layer="DIMENSI"))
    d.add(Dimension((0, 0), (0, 6000), offset=500, layer="DIMENSI"))
    return d
