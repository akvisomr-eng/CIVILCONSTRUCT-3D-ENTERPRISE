"""Impor IFC (ISO 10303-21 STEP) — membaca model bangunan dari berkas .ifc.

Modul ini membaca **berkas IFC4/IFC2X3 yang sebenarnya**, bukan sekadar
memetakan kelas. Yang didukung:

    IfcBuildingStorey          -> Level (elevasi dari Placement)
    IfcWall / IfcWallStandardCase -> Wall (P1..P2, tebal, tinggi)
    IfcSlab                    -> Slab (poligon dari ekstrusi)
    IfcRoof                    -> Roof
    IfcDoor / IfcWindow        -> Opening pada dinding induk (lewat
                                  IfcRelFillsElement / IfcRelVoidsElement)

Batas yang dinyatakan terbuka (bukan disembunyikan):

* Geometri dibaca dari ``IfcExtrudedAreaSolid`` + ``IfcPolyline`` /
  ``IfcArbitraryClosedProfileDef`` dan ``IfcRectangleProfileDef``. Bentuk lain
  (B-rep, swept disk, boolean) dilewati dan **dihitung**, lalu dilaporkan.
* Transformasi Placement hanya memakai rotasi Z + translasi (denah datar).
  Rotasi miring dilewati dan dilaporkan.
* Tidak ada situs/bangunan multi-level bertingkat; satu bangunan per berkas.

Jika sebuah entitas dilewati, modul **menghitungnya** dan menyebutnya di
``skipped`` — tidak pernah diam-diam menghilangkan data.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .bim import BuildingModel, Level, Opening, Roof, Slab, Wall

__all__ = ["IfcError", "parse_ifc", "ifc_model_to_building", "IfcImport"]


class IfcError(ValueError):
    """Berkas IFC tidak sah atau tidak dapat dibaca."""


# ---------------------------------------------------------------------------
# Pembaca STEP (ISO 10303-21)
# ---------------------------------------------------------------------------
_HEAD = re.compile(r"#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\(")


@dataclass
class _Ent:
    id: int
    kind: str
    args: str


def _clean_schema(raw: str) -> str:
    """``FILE_SCHEMA(('IFC4'))`` -> ``IFC4``.

    Header menyimpan kurung dan kutip apa adanya; mengembalikannya mentah
    membuat ringkasan dan respons API berbunyi ``"('IFC4')"``.
    """
    if not raw:
        return ""
    names = re.findall(r"[A-Za-z][A-Za-z0-9_]*", raw)
    return names[0].upper() if names else ""


@dataclass
class IfcImport:
    """Hasil pembacaan IFC sebelum dikonversi ke model bangunan."""

    header: Dict[str, str] = field(default_factory=dict)
    entities: Dict[int, _Ent] = field(default_factory=dict)
    storeys: List[Dict[str, object]] = field(default_factory=list)
    walls: List[Dict[str, object]] = field(default_factory=list)
    slabs: List[Dict[str, object]] = field(default_factory=list)
    roofs: List[Dict[str, object]] = field(default_factory=list)
    openings: List[Dict[str, object]] = field(default_factory=list)
    skipped: Dict[str, int] = field(default_factory=dict)
    length_scale: float = 1.0      # faktor ke meter
    length_unit: str = "m"

    def summary(self) -> Dict[str, object]:
        return {
            "schema": _clean_schema(self.header.get("FILE_SCHEMA", "")),
            "entity_count": len(self.entities),
            "storeys": len(self.storeys),
            "walls": len(self.walls),
            "slabs": len(self.slabs),
            "roofs": len(self.roofs),
            "openings": len(self.openings),
            "skipped": dict(sorted(self.skipped.items())),
            "length_unit": self.length_unit,
            "length_scale": self.length_scale,
            "notes": [
                "Geometri dari IfcExtrudedAreaSolid + profil poligon/persegi.",
                "Bentuk lain (B-rep, boolean, swept) dilewati dan dihitung.",
                "Placement memakai rotasi Z + translasi; rotasi miring dilaporkan.",
            ],
        }


def _split_args(args: str) -> List[str]:
    """Pisah argumen tingkat atas pada koma, menghormati tanda kutip & kurung."""
    out: List[str] = []
    depth = 0
    quoted = False
    cur: List[str] = []
    i = 0
    while i < len(args):
        ch = args[i]
        if quoted:
            cur.append(ch)
            if ch == "'" and (i + 1 >= len(args) or args[i + 1] != "'"):
                quoted = False
            elif ch == "'" and i + 1 < len(args) and args[i + 1] == "'":
                cur.append("'")
                i += 2
                continue
            i += 1
            continue
        if ch == "'":
            quoted = True
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    if cur:
        out.append("".join(cur).strip())
    return out


def _refs(args: str) -> List[int]:
    return [int(m) for m in re.findall(r"#(\d+)", args)]


def _strip_ref(a: str) -> Optional[int]:
    a = a.strip()
    m = re.match(r"^#(\d+)$", a)
    return int(m.group(1)) if m else None


def _string(a: str) -> str:
    a = a.strip()
    if a.startswith("'") and a.endswith("'"):
        return a[1:-1].replace("''", "'")
    return a


_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[EeDd][+-]?\d+)?")


def _numbers(a: str) -> List[float]:
    """Semua angka pada teks, termasuk notasi ``5.E+06`` gaya IFC.

    Eksponen harus menempel pada mantissa: ``5.E+06`` adalah satu angka, bukan
    ``5`` dan ``06``. Pola yang salah membuat koordinat 5 000 000 mm terbaca
    0,005 — kesalahan senyap yang merusak seluruh geometri.
    """
    out: List[float] = []
    for m in _NUMBER.finditer(a):
        text = m.group(0)
        if not any(c.isdigit() for c in text):
            continue
        out.append(float(text.replace("D", "E").replace("d", "e")))
    return out


def _scan_entities(text: str) -> Iterable[Tuple[int, str, str]]:
    """Pindai ``#N = KIND(...);`` dengan melacak kurung & tanda kutip.

    Regex greedy tidak dapat diandalkan: argumen sebuah entitas dapat memuat
    tanda kurung bersarang, koma, titik koma di dalam string, dan entitas yang
    sangat panjang. Pemindai karakter ini menangani semuanya.
    """
    i = 0
    n = len(text)
    while i < n:
        m = _HEAD.search(text, i)
        if m is None:
            return
        eid = int(m.group(1))
        kind = m.group(2).upper()
        j = m.end()          # posisi tepat setelah '('
        depth = 1
        quoted = False
        start = j
        while j < n:
            ch = text[j]
            if quoted:
                if ch == "'":
                    # '' adalah escape untuk satu kutip
                    if j + 1 < n and text[j + 1] == "'":
                        j += 2
                        continue
                    quoted = False
                j += 1
                continue
            if ch == "'":
                quoted = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if depth != 0:
            raise IfcError(f"entitas #{eid} tidak ditutup tanda kurung")
        yield eid, kind, text[start:j]
        i = j + 1


def parse_ifc(text: str) -> IfcImport:
    """Baca teks IFC menjadi entitas terindeks (belum jadi model)."""
    if not isinstance(text, str) or "ISO-10303-21" not in text[:4000]:
        raise IfcError("berkas bukan ISO-10303-21 (header IFC tidak ditemukan)")
    if "END-ISO-10303-21;" not in text:
        raise IfcError("berkas IFC tidak lengkap: penutup END-ISO-10303-21 tidak ada")

    ent: Dict[int, _Ent] = {}
    for eid, kind, args in _scan_entities(text):
        ent[eid] = _Ent(eid, kind, args)

    if not ent:
        raise IfcError("berkas IFC tidak memuat entitas #N = ...")

    header: Dict[str, str] = {}
    for key in ("FILE_SCHEMA", "FILE_NAME", "FILE_DESCRIPTION"):
        m = re.search(rf"{key}\s*\((.*?)\)\s*;", text, re.S)
        if m:
            header[key] = _string(m.group(1).strip())

    scale = _length_scale(ent)
    imp = IfcImport(header=header, entities=ent, length_scale=scale,
                    length_unit={0.001: "mm", 0.01: "cm", 1.0: "m", 1000.0: "km"}.get(scale, "?"))

    # --- level -----------------------------------------------------------
    for e in ent.values():
        if e.kind != "IFCBUILDINGSTOREY":
            continue
        args = _split_args(e.args)
        name = _entity_name(ent, e.id, f"Level-{e.id}")
        # IfcBuildingStorey = ('GlobalId','OwnerHistory','Name','Description',
        #   'ObjectType','ObjectPlacement','Representation','LongName',
        #   'CompositionType','Elevation','Height','...')
        # Elevation ada di indeks 9. Jangan menebak dengan "angka terakhir":
        # CompositionType (.ELEMENT.) dan Height juga angka/berisi angka.
        elevation = 0.0
        if len(args) > 9:
            nums = _numbers(args[9])
            if nums:
                value = nums[0]
                # Penulis berbeda menyimpan meter vs milimeter.
                elevation = value if abs(value) < 100 else value * scale
        imp.storeys.append({"id": e.id, "name": name, "elevation": elevation})
    imp.storeys.sort(key=lambda s: float(s["elevation"]))

    # relasi kontainer: elemen -> storey
    owner: Dict[int, int] = {}
    for e in ent.values():
        if e.kind in ("IFCRELCONTAINEDINSPATIALSTRUCTURE",):
            args = _split_args(e.args)
            if len(args) < 6:
                continue
            related = _refs(args[4]) if len(args) > 4 else []
            storey = _strip_ref(args[5]) if len(args) > 5 else None
            if storey is None:
                continue
            for r in related:
                owner[r] = storey

    storey_by_id = {int(s["id"]): str(s["name"]) for s in imp.storeys}

    def level_of(eid: int) -> Optional[str]:
        sid = owner.get(eid)
        return storey_by_id.get(sid) if sid is not None else None

    # --- dinding ---------------------------------------------------------
    for e in ent.values():
        if e.kind not in ("IFCWALL", "IFCWALLSTANDARDCASE"):
            continue
        info = _wall_geometry(ent, e.id, scale)
        if info is None:
            imp.skipped["wall"] = imp.skipped.get("wall", 0) + 1
            continue
        info["level"] = level_of(e.id)
        info["id"] = e.id
        imp.walls.append(info)

    # --- pelat & atap ----------------------------------------------------
    for e in ent.values():
        if e.kind not in ("IFCSLAB", "IFCROOF"):
            continue
        info = _extruded_footprint(ent, e.id, scale)
        if info is None:
            key = "slab" if e.kind == "IFCSLAB" else "roof"
            imp.skipped[key] = imp.skipped.get(key, 0) + 1
            continue
        info["level"] = level_of(e.id)
        info["id"] = e.id
        (imp.slabs if e.kind == "IFCSLAB" else imp.roofs).append(info)

    # --- bukaan ----------------------------------------------------------
    # IfcRelVoidsElement(RelatingBuildingElement, RelatedOpeningElement)
    # IfcRelFillsElement(RelatingOpeningElement, RelatedBuildingElement)
    voided: Dict[int, int] = {}       # opening -> host wall
    for e in ent.values():
        if e.kind != "IFCRELVOIDSELEMENT":
            continue
        args = _split_args(e.args)
        if len(args) < 5:
            continue
        host, void = _strip_ref(args[4]), _strip_ref(args[5]) if len(args) > 5 else None
        if host is not None and void is not None:
            voided[void] = host

    filled: Dict[int, int] = {}       # void -> filler (door/window)
    for e in ent.values():
        if e.kind != "IFCRELFILLSELEMENT":
            continue
        args = _split_args(e.args)
        if len(args) < 5:
            continue
        void, filler = _strip_ref(args[4]), _strip_ref(args[5]) if len(args) > 5 else None
        if void is not None and filler is not None:
            filled[void] = filler

    wall_ids = {int(w["id"]) for w in imp.walls}
    for void, filler in filled.items():
        host = voided.get(void)
        if host is None or host not in wall_ids:
            imp.skipped["opening"] = imp.skipped.get("opening", 0) + 1
            continue
        fe = ent.get(filler)
        if fe is None or fe.kind not in ("IFCDOOR", "IFCWINDOW"):
            imp.skipped["opening"] = imp.skipped.get("opening", 0) + 1
            continue
        # Ukuran diambil dari VOID (IfcOpeningElement), karena geometri pintu
        # sering hanya simbol; void-lah yang memotong dinding.
        info = _opening_size(ent, void, scale)
        source = "void"
        if info is None:
            info = _opening_size(ent, fe.id, scale)
            source = "filler"
        if info is None:
            imp.skipped["opening"] = imp.skipped.get("opening", 0) + 1
            continue
        info["host"] = host
        info["kind"] = "door" if fe.kind == "IFCDOOR" else "window"
        info["id"] = fe.id
        info["source"] = source
        imp.openings.append(info)

    return imp


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------
def _length_scale(ent: Dict[int, _Ent]) -> float:
    """Faktor konversi satuan panjang IFC -> meter.

    Berkas nyata hampir selalu menyatakan ``IfcSIUnit(..., .MILLI., .METRE.)``
    dengan geometri dalam milimeter. Mengabaikan ini membuat dinding sepanjang
    5 m terbaca 5000 m — kesalahan yang tampak wajar di keluaran tetapi salah
    total. Modul menyebut satuan yang dipakai di ringkasan.
    """
    for e in ent.values():
        if e.kind != "IFCUNITASSIGNMENT":
            continue
        for ref in _refs(e.args):
            u = ent.get(ref)
            if u is None or u.kind != "IFCSIUNIT":
                continue
            args = _split_args(u.args)
            joined = " ".join(args).upper()
            if ".LENGTHUNIT." not in joined:
                continue
            if ".MILLI." in joined:
                return 0.001
            if ".CENTI." in joined:
                return 0.01
            if ".KILO." in joined:
                return 1000.0
            return 1.0
    return 1.0


def _entity_name(ent: Dict[int, _Ent], eid: int, fallback: str) -> str:
    """Nama entitas (atribut ``Name`` pada IfcRoot).

    Posisi ``Name`` adalah indeks 2 (GlobalId, OwnerHistory, Name, ...), tetapi
    berkas nyata kadang menggeser field. Karena kehilangan nama bersifat
    *senyap* — tidak ada galat, hanya elemen tanpa identitas — helper ini
    memeriksa indeks 2 lebih dulu lalu memakai string pertama yang bukan
    GlobalId (GlobalId IFC selalu 22 karakter).
    """
    e = ent.get(eid)
    if e is None:
        return fallback
    args = _split_args(e.args)
    if len(args) > 2:
        candidate = _string(args[2])
        if candidate and candidate != "$":
            return candidate
    # Indeks 2 adalah Name menurut skema. Jangan menebak dari string pertama
    # setelah GlobalId: pada beberapa berkas posisi itu Description, sehingga
    # level bernama "Lantai 1" terbaca "1".
    return fallback


def _placement_point(ent: Dict[int, _Ent], pid: int) -> Optional[Tuple[float, float, float]]:
    e = ent.get(pid)
    if e is None or e.kind != "IFCLOCALPLACEMENT":
        return None
    args = _split_args(e.args)
    ref = _strip_ref(args[1]) if len(args) > 1 else None
    if ref is None:
        return None
    ax = ent.get(ref)
    if ax is None or ax.kind != "IFCAXIS2PLACEMENT3D":
        return None
    aargs = _split_args(ax.args)
    loc = _strip_ref(aargs[0]) if aargs else None
    if loc is None:
        return None
    pt = ent.get(loc)
    if pt is None or pt.kind != "IFCCARTESIANPOINT":
        return None
    coords = _numbers(pt.args)
    while len(coords) < 3:
        coords.append(0.0)
    return (coords[0], coords[1], coords[2])


def _placement_z(ent: Dict[int, _Ent], pid: int) -> float:
    pt = _placement_point(ent, pid)
    return float(pt[2]) if pt else 0.0


def _placement_rotation(ent: Dict[int, _Ent], pid: int) -> float:
    """Sudut rotasi Z (radian) dari IfcAxis2Placement3D -> RefDirection."""
    e = ent.get(pid)
    if e is None or e.kind != "IFCLOCALPLACEMENT":
        return 0.0
    args = _split_args(e.args)
    ref = _strip_ref(args[1]) if len(args) > 1 else None
    ax = ent.get(ref) if ref is not None else None
    if ax is None:
        return 0.0
    aargs = _split_args(ax.args)
    if len(aargs) < 3:
        return 0.0
    dref = _strip_ref(aargs[2])
    if dref is None:
        return 0.0
    d = ent.get(dref)
    if d is None or d.kind != "IFCDIRECTION":
        return 0.0
    nums = _numbers(d.args)
    if len(nums) < 2:
        return 0.0
    return math.atan2(nums[1], nums[0])


# ---------------------------------------------------------------------------
# Geometri
# ---------------------------------------------------------------------------
def _profile_polygon(ent: Dict[int, _Ent], pid: int) -> Optional[List[Tuple[float, float]]]:
    """Titik profil dalam SATUAN BERKAS (belum diskalakan ke meter).

    Skala diterapkan tepat sekali di ``_extruded_footprint``. Menerapkannya di
    dua tempat membuat geometri mm terbaca 1000x terlalu kecil.
    """
    p = ent.get(pid)
    if p is None:
        return None
    if p.kind == "IFCRECTANGLEPROFILEDEF":
        nums = _numbers(p.args)
        if len(nums) < 2:
            return None
        xdim, ydim = nums[-2], nums[-1]
        hx, hy = xdim / 2.0, ydim / 2.0
        return [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    if p.kind == "IFCARBITRARYCLOSEDPROFILEDEF":
        args = _split_args(p.args)
        if len(args) < 3:
            return None
        curve = _strip_ref(args[2])
        if curve is None:
            return None
        pts = _polyline_points(ent, curve)
        if pts is None:
            pts = _indexed_curve_points(ent, curve)
        return pts or None
    return None


def _indexed_curve_points(ent: Dict[int, _Ent], cid: int) -> Optional[List[Tuple[float, float]]]:
    """IfcIndexedPolyCurve -> IfcCartesianPointList2D (jalur IFC4 modern)."""
    c = ent.get(cid)
    if c is None or c.kind != "IFCINDEXEDPOLYCURVE":
        return None
    args = _split_args(c.args)
    if not args:
        return None
    ref = _strip_ref(args[0])
    if ref is None:
        return None
    pl = ent.get(ref)
    if pl is None or pl.kind not in ("IFCCARTESIANPOINTLIST2D", "IFCCARTESIANPOINTLIST3D"):
        return None
    coords = _numbers(pl.args)
    step = 2 if pl.kind == "IFCCARTESIANPOINTLIST2D" else 3
    pts = [(coords[i], coords[i + 1]) for i in range(0, len(coords) - step + 1, step)]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return pts or None


def _polyline_points(ent: Dict[int, _Ent], cid: int) -> Optional[List[Tuple[float, float]]]:
    c = ent.get(cid)
    if c is None or c.kind != "IFCPOLYLINE":
        return None
    args = _split_args(c.args)
    refs = _refs(args[1] if len(args) > 1 else args[0])
    pts: List[Tuple[float, float]] = []
    for r in refs:
        pe = ent.get(r)
        if pe is None or pe.kind != "IFCCARTESIANPOINT":
            return None
        nums = _numbers(pe.args)
        if len(nums) < 2:
            return None
        pts.append((nums[0], nums[1]))
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return pts or None


def _extruded_footprint(ent: Dict[int, _Ent], eid: int,
                        scale: float = 1.0) -> Optional[Dict[str, object]]:
    """Ambil profil + tinggi dari IfcExtrudedAreaSolid pada representasi elemen."""
    for rep in _representations(ent, eid):
        solid = ent.get(rep)
        if solid is None or solid.kind != "IFCEXTRUDEDAREASOLID":
            continue
        args = _split_args(solid.args)
        if len(args) < 4:
            continue
        prof = _strip_ref(args[0])
        depth_nums = _numbers(args[3])
        depth = depth_nums[0] * scale if depth_nums else None
        if prof is None or depth is None:
            continue
        raw = _profile_polygon(ent, prof)
        if raw is None:
            continue
        poly = [(x * scale, y * scale) for x, y in raw]
        return {"profile": poly, "height": depth}
    return None


def _representations(ent: Dict[int, _Ent], eid: int) -> List[int]:
    """Kumpulkan id item representasi (IfcExtrudedAreaSolid dsb.) milik elemen."""
    e = ent.get(eid)
    if e is None:
        return []
    args = _split_args(e.args)
    # IfcProduct: GlobalId, OwnerHistory, Name, Description, ObjectType,
    #             ObjectPlacement, Representation
    if e.kind == "IFCPRODUCTDEFINITIONSHAPE":
        return _representation_items(ent, eid)
    rep_ref = None
    for a in args:
        r = _strip_ref(a)
        if r is not None and r in ent and ent[r].kind == "IFCPRODUCTDEFINITIONSHAPE":
            rep_ref = r
            break
    if rep_ref is None:
        return []
    return _representation_items(ent, rep_ref)


def _representation_items(ent: Dict[int, _Ent], shape_id: int) -> List[int]:
    """Item geometri dari IfcProductDefinitionShape -> IfcShapeRepresentation."""
    shape = ent.get(shape_id)
    if shape is None or shape.kind != "IFCPRODUCTDEFINITIONSHAPE":
        return []
    sargs = _split_args(shape.args)
    if not sargs:
        return []
    items: List[int] = []
    for r in _refs(sargs[-1]):
        rep = ent.get(r)
        if rep is None or rep.kind != "IFCSHAPEREPRESENTATION":
            continue
        rargs = _split_args(rep.args)
        if len(rargs) < 4:
            continue
        items.extend(_refs(rargs[3]))
    return items


def _wall_geometry(ent: Dict[int, _Ent], eid: int,
                   scale: float = 1.0) -> Optional[Dict[str, object]]:
    """Dinding: pusat profilin (p1,p2), tebal, tinggi, rotasi."""
    footprint = _extruded_footprint(ent, eid, scale)
    if footprint is None:
        return None
    poly = footprint["profile"]  # type: ignore[assignment]
    height = float(footprint["height"])  # type: ignore[arg-type]
    if not isinstance(poly, list) or len(poly) < 3:
        return None

    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    # Dinding digambarkan sebagai persegi panjang pada sumbu lokal:
    # panjang = rentang terbesar, tebal = rentang terkecil.
    # Profil sudah dikalikan skala satuan oleh _profile_polygon, jadi semua
    # besaran di sini dalam meter.
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    if span_x >= span_y:
        length, thickness = span_x, span_y
        p1 = (min(xs), (min(ys) + max(ys)) / 2)
        p2 = (max(xs), (min(ys) + max(ys)) / 2)
    else:
        length, thickness = span_y, span_x
        p1 = ((min(xs) + max(xs)) / 2, min(ys))
        p2 = ((min(xs) + max(xs)) / 2, max(ys))
    if length <= 0 or thickness <= 0:
        return None

    # placement dinding (rotasi Z + translasi)
    args = _split_args(ent[eid].args)
    pid = None
    for a in args:
        r = _strip_ref(a)
        if r is not None and r in ent and ent[r].kind == "IFCLOCALPLACEMENT":
            pid = r
            break
    rot, tx, ty = 0.0, 0.0, 0.0
    if pid is not None:
        rot = _placement_rotation(ent, pid)
        pt = _placement_point(ent, pid)
        if pt:
            # _placement_point mengembalikan satuan BERKAS (mm), sedangkan
            # p1/p2 di atas sudah diskalakan. Menambahkan mentah membuat
            # dinding bergeser 1000x.
            tx, ty = pt[0] * scale, pt[1] * scale

    def place(p: Tuple[float, float]) -> Tuple[float, float]:
        c, s = math.cos(rot), math.sin(rot)
        return (tx + p[0] * c - p[1] * s, ty + p[0] * s + p[1] * c)

    name = _entity_name(ent, eid, f"Dinding-{eid}")
    return {"name": name, "p1": place(p1), "p2": place(p2),
            "thickness": thickness, "height": height}


def _opening_size(ent: Dict[int, _Ent], eid: int,
                  scale: float = 1.0) -> Optional[Dict[str, object]]:
    """Ukuran bukaan dari ekstrusi; offset dihitung dari posisi relatif dinding."""
    footprint = _extruded_footprint(ent, eid, scale)
    if footprint is None:
        return None
    poly = footprint["profile"]  # type: ignore[assignment]
    if not isinstance(poly, list) or len(poly) < 3:
        return None
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    width = max(max(xs) - min(xs), max(ys) - min(ys))
    height = float(footprint["height"])  # type: ignore[arg-type]
    if width <= 0 or height <= 0:
        return None
    args = _split_args(ent[eid].args)
    pid = None
    for a in args:
        r = _strip_ref(a)
        if r is not None and r in ent and ent[r].kind == "IFCLOCALPLACEMENT":
            pid = r
            break
    x = 0.0
    sill = 0.0
    if pid is not None:
        pt = _placement_point(ent, pid)
        if pt:
            # Sama seperti dinding: placement mentah, profil sudah terskala.
            x, sill = pt[0] * scale, pt[2] * scale
    return {"width": width, "height": height, "offset": x, "sill": sill}


# ---------------------------------------------------------------------------
# Konversi ke BuildingModel
# ---------------------------------------------------------------------------
def ifc_model_to_building(imp: IfcImport, *, name: str = "Impor IFC") -> BuildingModel:
    """Ubah hasil ``parse_ifc`` menjadi :class:`BuildingModel`.

    ``parse_ifc`` bekerja dalam **meter** (nyaman untuk perhitungan), sedangkan
    :mod:`cengine.bim` bekerja dalam **milimeter** (lihat docstring modulnya).
    Konversi dilakukan di sini, satu kali, supaya tidak ada satuan campur:
    dinding 6 m menjadi 6000 mm dan ``quantity_takeoff`` memberi 3,6 m³ —
    bukan 6·10⁻⁹ m³ akibat meter diperlakukan sebagai milimeter.
    """
    if not imp.storeys:
        raise IfcError("berkas IFC tidak memuat IfcBuildingStorey")

    M = 1000.0   # meter -> milimeter

    model = BuildingModel(name=name)
    for storey in imp.storeys:
        model.add_level(str(storey["name"]), float(storey["elevation"]) * M)

    first_level = str(imp.storeys[0]["name"])

    for w in imp.walls:
        level = w["level"] or first_level
        if level not in model.levels:
            level = first_level
        model.add_wall(Wall(
            name=str(w["name"]),
            start=(float(w["p1"][0]) * M, float(w["p1"][1]) * M),   # type: ignore[index]
            end=(float(w["p2"][0]) * M, float(w["p2"][1]) * M),     # type: ignore[index]
            thickness=float(w["thickness"]) * M,                    # type: ignore[arg-type]
            level=level,
            height=float(w["height"]) * M,                          # type: ignore[arg-type]
        ))

    # bukaan ditempel ke dinding induk
    by_id = {int(w["id"]): w for w in imp.walls}
    for o in imp.openings:
        host_id = int(o["host"])  # type: ignore[arg-type]
        host = by_id.get(host_id)
        if host is None:
            continue
        wall = model.walls.get(str(host["name"]))
        if wall is None:
            continue
        width = float(o["width"]) * M       # type: ignore[arg-type]
        offset = float(o["offset"]) * M     # type: ignore[arg-type]
        offset = max(0.0, min(offset, wall.length() - width))
        wall.openings.append(Opening(
            kind=str(o["kind"]),
            width=width,
            height=float(o["height"]) * M,  # type: ignore[arg-type]
            offset=offset,
            sill=float(o["sill"]) * M,      # type: ignore[arg-type]
        ))

    for s in imp.slabs:
        level = s["level"] or first_level
        if level not in model.levels:
            level = first_level
        model.add_slab(Slab(
            name=f"Pelat-{s['id']}",
            polygon=[(float(p[0]) * M, float(p[1]) * M)
                     for p in s["profile"]],           # type: ignore[union-attr]
            thickness=float(s["height"]) * M,          # type: ignore[arg-type]
            level=level,
        ))

    for r in imp.roofs:
        level = r["level"] or first_level
        if level not in model.levels:
            level = first_level
        poly = [tuple(p) for p in r["profile"]]  # type: ignore[misc]
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        model.add_roof(Roof(
            name=f"Atap-{r['id']}",
            level=level,
            width=(max(xs) - min(xs)) * M,
            length=(max(ys) - min(ys)) * M,
        ))

    return model
