"""Serialisasi DXF R12 — berkas gambar CAD yang dapat dibuka aplikasi lain.

Modul ini menulis DXF **R12 ASCII**, format teks berpasangan kode/nilai yang
paling luas diterima aplikasi CAD (AutoCAD, LibreCAD, QCAD, DWG TrueView).

Cakupan yang ditulis:

    LINE, LWPOLYLINE-setara (POLYLINE/VERTEX/SEQEND), CIRCLE, ARC,
    TEXT, DIMENSION (sebagai LINE + TEXT pembentuk, bukan objek DIMENSION
    asosiatif), dan tabel LAYER.

Batas yang dinyatakan terbuka:

* Hanya entitas 2D satuan gambar (mm) pada bidang XY.
* Tidak ada blok, hatch, xref, dimensi asosiatif, atau DWG biner.
* Warna layer ditulis dalam ACI (palet AutoCAD) hasil pemetaan dari warna
  heksadesimal terdekat — bukan warna sembarang.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .cad2d import Arc, Circle, Drawing, Line, Point, Polyline, Text

__all__ = ["DxfError", "to_dxf", "aci_from_hex", "parse_dxf_entities", "dxf_summary"]

# Palet ACI minimum yang lazim dipakai gambar teknik (indeks ACI -> RGB).
# Bukan palet penuh 256 warna; cukup untuk warna layer yang dipakai aplikasi.
_ACI: Dict[int, Tuple[int, int, int]] = {
    1: (255, 0, 0),        # merah
    2: (255, 255, 0),      # kuning
    3: (0, 255, 0),        # hijau
    4: (0, 255, 255),      # cyan
    5: (0, 0, 255),        # biru
    6: (255, 0, 255),      # magenta
    7: (255, 255, 255),    # hitam/putih
    8: (128, 128, 128),    # abu gelap
    9: (192, 192, 192),    # abu terang
    30: (255, 127, 0),     # oranye
    40: (255, 191, 0),     # kuning tua
    140: (0, 128, 255),    # biru terang
    150: (0, 64, 128),     # biru tua
}

_DIM_LAYER = "DIM"


class DxfError(ValueError):
    """Entitas tidak dapat ditulis sebagai DXF."""


def aci_from_hex(color: str) -> int:
    """Peta warna heksadesimal ke indeks ACI terdekat (jarak Euclidean)."""
    hexs = color.strip().lstrip("#")
    if len(hexs) != 6:
        raise DxfError(f"warna harus heksadesimal 6 digit, diterima '{color}'")
    try:
        rgb = tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        raise DxfError(f"warna bukan heksadesimal sah: '{color}'")

    best, best_dist = 7, float("inf")
    for idx, ref in _ACI.items():
        d = sum((a - b) ** 2 for a, b in zip(rgb, ref))
        if d < best_dist:
            best, best_dist = idx, d
    return best


def _pair(code: int, value: object) -> str:
    return f"{code}\n{value}\n"


def _fmt(v: float) -> str:
    # DXF R12 menerima notasi desimal biasa; hindari 'e' eksponen.
    text = f"{float(v):.6f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _header() -> str:
    out = [_pair(0, "SECTION"), _pair(2, "HEADER"),
           _pair(9, "$ACADVER"), _pair(1, "AC1009"),     # R12
           _pair(9, "$INSUNITS"), _pair(70, 4),          # 4 = milimeter
           _pair(0, "ENDSEC")]
    return "".join(out)


def _tables(drawing: Drawing) -> str:
    out = [_pair(0, "SECTION"), _pair(2, "TABLES"),
           _pair(0, "TABLE"), _pair(2, "LAYER"), _pair(70, len(drawing.layers.layers))]
    for name in sorted(drawing.layers.layers):
        layer = drawing.layers.layers[name]
        out += [
            _pair(0, "LAYER"),
            _pair(2, name),
            _pair(70, 1 if layer.frozen else 0),
            _pair(62, aci_from_hex(layer.color)),
            _pair(6, "CONTINUOUS"),
        ]
    out += [_pair(0, "ENDTAB"), _pair(0, "ENDSEC")]
    return "".join(out)


def _line(e: Line) -> str:
    return "".join([
        _pair(0, "LINE"), _pair(8, e.layer),
        _pair(10, _fmt(e.start[0])), _pair(20, _fmt(e.start[1])), _pair(30, "0"),
        _pair(11, _fmt(e.end[0])), _pair(21, _fmt(e.end[1])), _pair(31, "0"),
    ])


def _polyline(e: Polyline) -> str:
    out = [_pair(0, "POLYLINE"), _pair(8, e.layer), _pair(66, 1),
           _pair(70, 1 if e.closed else 0)]
    for x, y in e.points:
        out += [_pair(0, "VERTEX"), _pair(8, e.layer),
                _pair(10, _fmt(x)), _pair(20, _fmt(y)), _pair(30, "0")]
    out.append(_pair(0, "SEQEND"))
    return "".join(out)


def _circle(e: Circle) -> str:
    return "".join([
        _pair(0, "CIRCLE"), _pair(8, e.layer),
        _pair(10, _fmt(e.center[0])), _pair(20, _fmt(e.center[1])), _pair(30, "0"),
        _pair(40, _fmt(e.radius)),
    ])


def _arc(e: Arc) -> str:
    return "".join([
        _pair(0, "ARC"), _pair(8, e.layer),
        _pair(10, _fmt(e.center[0])), _pair(20, _fmt(e.center[1])), _pair(30, "0"),
        _pair(40, _fmt(e.radius)),
        _pair(50, _fmt(e.start_deg)), _pair(51, _fmt(e.end_deg)),
    ])


def _text(p: Point, height: float, value: str, layer: str) -> str:
    return "".join([
        _pair(0, "TEXT"), _pair(8, layer),
        _pair(10, _fmt(p[0])), _pair(20, _fmt(p[1])), _pair(30, "0"),
        _pair(40, _fmt(height)), _pair(1, value),
    ])


def _dimension(dim: object) -> str:
    """Dimensi digambar sebagai LINE + TEXT (bukan DIMENSION asosiatif)."""
    out: List[str] = []
    for entity in dim.to_entities():  # type: ignore[attr-defined]
        out.append(_entity(entity, override_layer=_DIM_LAYER))
    return "".join(out)


def _entity(e: object, override_layer: Optional[str] = None) -> str:
    if isinstance(e, Line):
        if override_layer:
            e = Line(e.start, e.end, override_layer)
        return _line(e)
    if isinstance(e, Polyline):
        if override_layer:
            e = Polyline(e.points, e.closed, override_layer)
        return _polyline(e)
    if isinstance(e, Circle):
        if override_layer:
            e = Circle(e.center, e.radius, override_layer)
        return _circle(e)
    if isinstance(e, Arc):
        if override_layer:
            e = Arc(e.center, e.radius, e.start_deg, e.end_deg, override_layer)
        return _arc(e)
    if isinstance(e, Text):
        return _text(e.point, e.height, e.value, override_layer or e.layer)
    if hasattr(e, "to_entities") and hasattr(e, "offset"):
        return _dimension(e)
    raise DxfError(f"entitas tidak didukung untuk DXF: {type(e).__name__}")


def to_dxf(drawing: Drawing) -> str:
    """Serialisasi :class:`Drawing` menjadi teks DXF R12 lengkap."""
    if not isinstance(drawing, Drawing):
        raise DxfError("to_dxf hanya menerima objek Drawing")

    out = [_header(), _tables(drawing), _pair(0, "SECTION"), _pair(2, "ENTITIES")]
    for e in drawing.entities:
        out.append(_entity(e))
    out += [_pair(0, "ENDSEC"), _pair(0, "EOF")]
    return "".join(out)


def dxf_summary(text: str) -> Dict[str, object]:
    """Rekap isi DXF: jumlah entitas per jenis dan layer."""
    entities = parse_dxf_entities(text)
    by_type: Dict[str, int] = {}
    by_layer: Dict[str, int] = {}
    for e in entities:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
        by_layer[e["layer"]] = by_layer.get(e["layer"], 0) + 1
    return {
        "entity_count": len(entities),
        "by_type": by_type,
        "by_layer": by_layer,
        "bytes": len(text.encode("utf-8")),
        "format": "DXF R12 (AC1009)",
        "notes": [
            "Dimensi ditulis sebagai LINE+TEXT, bukan DIMENSION asosiatif.",
            "Hanya entitas 2D; blok/hatch/xref tidak ditulis.",
        ],
    }


# ---------------------------------------------------------------------------
# Pembaca minimal — dipakai pengujian bolak-balik & pemeriksaan mandiri
# ---------------------------------------------------------------------------
def _pairs(text: str) -> List[Tuple[int, str]]:
    lines = text.splitlines()
    if len(lines) % 2 != 0:
        raise DxfError("jumlah baris DXF ganjil — berkas rusak")
    out: List[Tuple[int, str]] = []
    for i in range(0, len(lines), 2):
        code_raw = lines[i].strip()
        try:
            code = int(code_raw)
        except ValueError:
            raise DxfError(f"kode grup bukan bilangan pada baris {i + 1}: '{code_raw}'")
        out.append((code, lines[i + 1].rstrip("\r")))
    return out


def parse_dxf_entities(text: str) -> List[Dict[str, object]]:
    """Baca kembali entitas dari teks DXF yang ditulis modul ini.

    Bukan pembaca DXF umum: hanya menangani entitas yang ditulis ``to_dxf``.
    """
    pairs = _pairs(text)
    entities: List[Dict[str, object]] = []
    in_entities = False
    i = 0
    n = len(pairs)

    while i < n:
        code, value = pairs[i]
        if code == 2 and value == "ENTITIES":
            in_entities = True
            i += 1
            continue
        if code == 0 and value == "ENDSEC":
            in_entities = False
        if in_entities and code == 0:
            kind = value
            if kind in ("SECTION", "ENDSEC", "EOF"):
                i += 1
                continue
            # kumpulkan pasangan sampai kode 0 berikutnya
            fields: List[Tuple[int, str]] = []
            j = i + 1
            while j < n and pairs[j][0] != 0:
                fields.append(pairs[j])
                j += 1
            if kind == "POLYLINE":
                pts: List[List[float]] = []
                closed = False
                layer = ""
                for c, v in fields:
                    if c == 8:
                        layer = v
                    if c == 70:
                        closed = v.strip() == "1"
                # vertex mengikuti sampai SEQEND
                while j < n and pairs[j][1] == "VERTEX":
                    j += 1
                    vfields: List[Tuple[int, str]] = []
                    while j < n and pairs[j][0] != 0:
                        vfields.append(pairs[j])
                        j += 1
                    x = y = None
                    for c, v in vfields:
                        if c == 10:
                            x = float(v)
                        if c == 20:
                            y = float(v)
                    if x is None or y is None:
                        raise DxfError("VERTEX tanpa koordinat 10/20")
                    pts.append([x, y])
                if j < n and pairs[j][0] == 0 and pairs[j][1] == "SEQEND":
                    j += 1
                    while j < n and pairs[j][0] != 0:
                        j += 1
                entities.append({"type": "polyline", "layer": layer,
                                 "points": pts, "closed": closed})
                i = j
                continue
            entities.append(_decode(kind, fields))
            i = j
            continue
        i += 1
    return entities


def _decode(kind: str, fields: Sequence[Tuple[int, str]]) -> Dict[str, object]:
    d: Dict[str, object] = {"type": kind.lower()}
    numbers: Dict[int, float] = {}
    for code, value in fields:
        if code == 8:
            d["layer"] = value
        elif code == 1:
            d["text"] = value
        elif code in (10, 20, 11, 21, 40, 50, 51):
            try:
                numbers[code] = float(value)
            except ValueError:
                raise DxfError(f"nilai numerik tidak sah untuk kode {code}: '{value}'")
    if kind == "LINE":
        d["start"] = [numbers[10], numbers[20]]
        d["end"] = [numbers[11], numbers[21]]
    elif kind == "CIRCLE":
        d["center"] = [numbers[10], numbers[20]]
        d["radius"] = numbers[40]
    elif kind == "ARC":
        d["center"] = [numbers[10], numbers[20]]
        d["radius"] = numbers[40]
        d["start_deg"] = numbers[50]
        d["end_deg"] = numbers[51]
    elif kind == "TEXT":
        d["point"] = [numbers[10], numbers[20]]
        d["height"] = numbers[40]
    return d
