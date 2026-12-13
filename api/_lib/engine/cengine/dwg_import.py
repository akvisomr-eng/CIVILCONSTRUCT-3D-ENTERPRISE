"""Impor denah dari DWG (R13–R2018).

Latar
-----
Sampai batch sebelumnya, .dwg ditolak dengan alasan "format biner tertutup,
tidak ada pustaka pembacanya". Alasan itu **sudah tidak berlaku**: ``ezdwg``
membaca DWG R13–R2018 tanpa ODA, tanpa program CAD, tanpa proses eksternal.
Modul ini menjadikannya adaptor tipis ke jalur yang SAMA dengan impor DXF
(``design_import.analyse_entities``), sehingga rantai ruang → 3D → BOQ → RAB
tidak diduplikasi dan tidak dapat menyimpang antar-format.

Prinsip yang tetap dipegang
--------------------------
* **Pustaka tidak diwajibkan.** ``ezdwg`` adalah dependensi opsional. Bila
  tidak terpasang, jawabannya 400 yang menyebutkan cara memasangnya — bukan
  ImportError yang menjadi 500, dan bukan pula diam-diam "tidak didukung".
* **Satuan tidak ditebak.** DWG menyimpan ``INSUNITS`` di header. Nilai 0
  (tanpa satuan) DITOLAK, sama seperti DXF — berkas meter yang dibaca sebagai
  milimeter menghasilkan luas sejuta kali terlalu besar tanpa galat.
* **Entitas yang tidak terbaca dilaporkan**, bukan dibuang diam-diam.
* **Blok diperluas di sisi kita.** ``ezdwg`` memberi daftar blok dan entitas
  di dalamnya; transformasi INSERT (skala/rotasi/larik) diterapkan modul ini
  supaya sama persis dengan perilaku pembaca DXF.

Batas yang dinyatakan
---------------------
* DWG **biner** hanya dapat dibaca bila ``ezdwg`` tersedia di lingkungan
  server. Di Vercel, dependensi ini harus masuk ke bundel fungsi; bila tidak,
  rute DWG memberi 503 dengan pesan yang jelas sementara DXF tetap bekerja.
* Entitas proxy/kustom (buatan aplikasi pihak ketiga) tidak didekode oleh
  ``ezdwg``; modul ini melaporkannya sebagai entitas tak terbaca.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from . import design_import as di


class DwgUnavailable(RuntimeError):
    """Pembaca DWG tidak terpasang di lingkungan ini."""


def available() -> bool:
    """Apakah pembaca DWG tersedia? Dipakai rute untuk memilih 503 vs 400."""
    try:
        import ezdwg  # noqa: F401
    except Exception:  # noqa: BLE001 - impor dapat gagal karena banyak hal
        return False
    return True


#: INSUNITS DWG → nama satuan yang dikenal ``design_import``.
_INSUNITS_NAME: Dict[int, str] = {
    1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m", 14: "dm",
}


def _units_from_insunits(raw: Optional[int], explicit: Optional[str]) -> di.Units:
    """Terjemahkan INSUNITS DWG. 0/kosong = TOLAK, jangan menebak."""
    if explicit:
        # pengguna menang; validasi lewat jalur DXF yang sudah teruji
        return di.read_units([], explicit=explicit)
    if not raw:
        # DWG tanpa satuan: tolak, tetapi beri usulan yang dapat dipilih —
        # sama seperti jalur DXF. Usulan diisi belakangan oleh read_dwg
        # setelah geometrinya terbaca.
        raise di.UnitsMissing(
            "satuan gambar tidak dinyatakan (INSUNITS = 0 / tanpa satuan). "
            "DWG menyimpan satuan di header; berkas ini tidak mengisinya, "
            "sehingga luas dan volume tidak dapat dihitung tanpa menebak. "
            "Isi satuan di CAD (Format → Units) atau sebutkan lewat "
            "parameter 'units'.")
    if raw not in _INSUNITS_NAME:
        raise di.ImportError_(
            f"INSUNITS = {raw} tidak didukung (bukan satuan panjang yang "
            "dikenal). Simpan ulang dalam mm, cm, m, in, atau ft.")
    return di.read_units([], explicit=_INSUNITS_NAME[raw])


def _dwg_extent(doc) -> float:
    """Bentang terbesar (satuan berkas) — bahan usulan satuan untuk DWG."""
    xs: List[float] = []
    ys: List[float] = []

    def _take(values) -> None:
        if isinstance(values, (tuple, list)) and len(values) >= 2:
            try:
                xs.append(float(values[0]))
                ys.append(float(values[1]))
            except (TypeError, ValueError):
                pass

    try:
        for ent in doc.modelspace().iter_entities():
            dxf = getattr(ent, "dxf", {}) or {}
            if getattr(ent, "dxftype", "") not in ("LINE", "LWPOLYLINE",
                                                   "POLYLINE", "CIRCLE", "ARC"):
                continue
            for key in ("start", "end", "center", "insert", "location"):
                _take(dxf.get(key))
            for pt in dxf.get("points") or []:
                _take(pt)
    except Exception:  # noqa: BLE001 - usulan satuan bersifat tambahan
        return 0.0
    if not xs or not ys:
        return 0.0
    return max(max(xs) - min(xs), max(ys) - min(ys))


def _layer_name(doc, ent) -> str:
    """Nama lapisan entitas; DWG menyimpan handle, bukan nama."""
    dxf = getattr(ent, "dxf", {}) or {}
    name = dxf.get("layer")
    if isinstance(name, str) and name:
        return name
    handle = dxf.get("layer_handle")
    if handle is None:
        return "0"
    try:
        rec = doc.layers.by_handle(handle)
    except Exception:  # noqa: BLE001 - tabel lapisan boleh tak lengkap
        return "0"
    if rec is None:
        return "0"
    if isinstance(rec, dict):
        return str(rec.get("name") or "0")
    return str(getattr(rec, "name", "0") or "0")


def _pts3(values: Sequence[Sequence[float]]) -> List[di.Point]:
    """Ambil (x, y) dari titik 3D DWG; z diabaikan pada denah."""
    out: List[di.Point] = []
    for p in values or []:
        if not isinstance(p, (tuple, list)) or len(p) < 2:
            continue
        out.append((float(p[0]), float(p[1])))
    return out


def read_dwg(path: str, *, units: Optional[str] = None) -> Dict[str, object]:
    """Baca DWG menjadi ``{units, entities, blocks, skipped}``.

    Bentuk hasilnya identik dengan ``design_import.read_dxf`` supaya kedua
    format menempuh jalur analisa yang sama.
    """
    try:
        import ezdwg
    except Exception as e:  # noqa: BLE001
        raise DwgUnavailable(
            "pembaca DWG (paket 'ezdwg') tidak terpasang di server ini. "
            "DXF tetap dapat dipakai; untuk DWG pasang 'ezdwg' pada "
            "lingkungan API.") from e

    try:
        doc = ezdwg.read(path)
    except Exception as e:  # noqa: BLE001 - masukan pengguna
        raise di.ImportError_(
            f"berkas DWG tidak dapat dibaca: {e}. Bila berkas berasal dari "
            "versi AutoCAD yang sangat baru atau rusak, simpan ulang sebagai "
            "DXF dari CAD.") from e

    insunits = getattr(doc, "insunits", None)
    try:
        units_info = _units_from_insunits(insunits, units)
    except di.UnitsMissing as e:
        # Beri jalan keluar: ukur bentang geometri untuk mengusulkan satuan.
        extent = _dwg_extent(doc)
        e.hint = di.guess_units(extent)
        raise

    skipped: List[str] = []
    entities: List[di.RawEntity] = []
    # INSERT asli dipertahankan sebelum diperluas: deteksi bukaan membutuhkan
    # nama blok + titik sisip, yang hilang setelah menjadi geometri.
    inserts: List[di.RawEntity] = []

    # ---- definisi blok ----------------------------------------------------
    # PENTING: dokumen hasil `ezdwg.read()` TIDAK punya `.blocks` (itu hanya
    # ada pada dokumen yang sedang ditulis). Definisi blok hanya tersedia
    # lewat graf dokumen. Tanpa geometri blok, ukuran pintu/jendela tidak
    # dapat diukur — dan bukaan yang tidak terukur tidak boleh ditebak.
    blocks: Dict[str, List[di.RawEntity]] = {}
    try:
        blocks = _blocks_from_document(doc, path, skipped)
    except Exception as e:  # noqa: BLE001 - blok opsional
        skipped.append(f"BLOCKS tidak terbaca penuh: {e}")

    # ---- model space ------------------------------------------------------
    for ent in doc.modelspace().iter_entities():
        parsed = _entity_from_dwg(doc, ent, skipped)
        if parsed is None:
            continue
        if parsed.kind == "insert":
            inserts.append(parsed)
            entities.extend(_expand_insert(parsed, blocks, skipped))
        else:
            entities.append(parsed)

    return {"units": units_info, "entities": entities, "blocks": blocks,
            "inserts": inserts, "skipped": sorted(set(skipped))}


def _entity_from_dwg(doc, ent, skipped: List[str]) -> Optional[di.RawEntity]:
    """Petakan satu entitas DWG ke ``RawEntity`` (struktur yang sama dengan DXF)."""
    kind = str(getattr(ent, "dxftype", "") or "").upper()
    dxf = getattr(ent, "dxf", {}) or {}
    layer = _layer_name(doc, ent)

    if kind == "LINE":
        a, b = dxf.get("start"), dxf.get("end")
        if not a or not b:
            skipped.append("LINE tanpa koordinat")
            return None
        return di.RawEntity("line", layer, [(float(a[0]), float(a[1])),
                                           (float(b[0]), float(b[1]))])

    if kind in ("LWPOLYLINE", "POLYLINE"):
        pts = _pts3(dxf.get("points") or [])
        if len(pts) < 2:
            skipped.append(f"{kind} tanpa titik")
            return None
        closed = bool(dxf.get("closed"))
        return di.RawEntity("polyline", layer, pts, closed=closed)

    if kind == "CIRCLE":
        c, r = dxf.get("center"), dxf.get("radius")
        if not c or r is None:
            skipped.append("CIRCLE tanpa pusat/radius")
            return None
        return di.RawEntity("circle", layer, center=(float(c[0]), float(c[1])),
                            radius=float(r))

    if kind == "ARC":
        c, r = dxf.get("center"), dxf.get("radius")
        if not c or r is None:
            skipped.append("ARC tanpa pusat/radius")
            return None
        a0 = float(dxf.get("start_angle") or 0.0)
        a1 = float(dxf.get("end_angle") or 360.0)
        cx, cy = float(c[0]), float(c[1])
        pts = [(cx + float(r) * math.cos(math.radians(a0 + (a1 - a0) * k / 16.0)),
                cy + float(r) * math.sin(math.radians(a0 + (a1 - a0) * k / 16.0)))
               for k in range(17)]
        return di.RawEntity("polyline", layer, pts, closed=False)

    if kind in ("TEXT", "MTEXT"):
        text = str(dxf.get("text") or dxf.get("text_value") or "").strip()
        at = dxf.get("insert") or dxf.get("location") or dxf.get("point")
        pts = [(float(at[0]), float(at[1]))] if at else []
        return di.RawEntity("text", layer, pts, text=text)

    if kind in ("INSERT", "MINSERT"):
        at = dxf.get("insert") or dxf.get("position")
        if not at:
            skipped.append(f"{kind} tanpa titik sisip")
            return None
        sx = float(dxf.get("xscale") or 1.0)
        sy = float(dxf.get("yscale") or 1.0)
        rot = float(dxf.get("rotation") or 0.0)
        rows = int(dxf.get("row_count") or 1)
        cols = int(dxf.get("column_count") or 1)
        drow = float(dxf.get("row_spacing") or 0.0)
        dcol = float(dxf.get("column_spacing") or 0.0)
        return di.RawEntity("insert", layer, [(float(at[0]), float(at[1]))],
                            block_name=str(dxf.get("name") or ""),
                            insert_at=(float(at[0]), float(at[1])),
                            scale=(sx, sy), rotation_deg=rot,
                            array=(rows, cols, drow, dcol))

    if kind == "ELLIPSE":
        c, rx = dxf.get("center"), dxf.get("major_radius")
        if not c or rx is None:
            skipped.append("ELLIPSE tanpa pusat/radius")
            return None
        ry = float(dxf.get("minor_radius") or rx)
        cx, cy = float(c[0]), float(c[1])
        pts = [(cx + float(rx) * math.cos(2 * math.pi * k / 24),
                cy + ry * math.sin(2 * math.pi * k / 24)) for k in range(24)]
        return di.RawEntity("polyline", layer, pts, closed=True)

    if kind:
        skipped.append(kind)
    return None


def _document_graph(doc):
    """Graf dokumen — satu-satunya sumber definisi blok pada ezdwg baca."""
    getter = getattr(doc, "graph", None)
    if callable(getter):
        return getter()
    return getter


def _block_owner_names(doc, path: str) -> Dict[int, str]:
    """Peta handle-owner → nama blok, dari header graf dokumen.

    ``ezdwg.read_graph`` adalah API publik; ``doc.graph()`` dipakai sebagai
    cadangan bila versi lain tidak menyediakannya.
    """
    graph = None
    try:
        import ezdwg

        graph = ezdwg.read_graph(path)
    except Exception:  # noqa: BLE001
        graph = _document_graph(doc)
    if graph is None:
        return {}
    names: Dict[int, str] = {}
    for h in getattr(graph, "block_headers", ()) or ():
        name = str(getattr(h, "name", "") or "")
        handle = int(getattr(h, "handle", 0) or 0)
        if name and handle and not name.startswith("*"):
            names[handle] = name
    return names


def _blocks_from_document(doc, path: str, skipped: List[str],
                          ) -> Dict[str, List[di.RawEntity]]:
    """Kumpulkan geometri per definisi blok.

    DWG tidak menyimpan entitas "di dalam" blok sebagai objek terpisah yang
    mudah diiterasi; entitas membawa ``owner_handle``. Yang dipakai di sini
    adalah ``doc.entities()`` yang menelusuri SELURUH entitas dokumen —
    termasuk isi blok — lalu mengelompokkannya menurut pemiliknya. Nama blok
    diambil dari header graf.
    """
    owner_names = _block_owner_names(doc, path)
    if not owner_names:
        # Denah tanpa blok adalah keadaan NORMAL, bukan kegagalan. Melaporkannya
        # sebagai "tidak terbaca" membuat pengguna mencari masalah yang tidak
        # ada. Yang perlu dilaporkan hanyalah bila grafnya sendiri gagal dibaca.
        if getattr(doc, "graph", None) is None:
            skipped.append("BLOCKS: graf dokumen tidak tersedia")
        return {}

    by_owner: Dict[int, List[di.RawEntity]] = {}
    for ent in doc.entities().iter_entities():
        dxf = getattr(ent, "dxf", {}) or {}
        owner = int(dxf.get("owner_handle") or 0)
        if not owner or owner not in owner_names:
            continue
        parsed = _entity_from_dwg(doc, ent, skipped)
        if parsed is not None:
            by_owner.setdefault(owner, []).append(parsed)

    blocks: Dict[str, List[di.RawEntity]] = {}
    for owner, members in by_owner.items():
        if not members:
            continue
        name = owner_names[owner]
        blocks.setdefault(name.upper(), members)
    return blocks


def _expand_insert(ent: di.RawEntity, blocks: Dict[str, List[di.RawEntity]],
                   skipped: List[str]) -> List[di.RawEntity]:
    """Perluas INSERT/MINSERT memakai definisi blok (sama seperti pembaca DXF)."""
    members = blocks.get(ent.block_name)
    if not members:
        skipped.append(f"INSERT:{ent.block_name} (blok tidak ditemukan)")
        return []
    rows, cols, drow, dcol = ent.array
    at = ent.insert_at or (0.0, 0.0)
    out: List[di.RawEntity] = []
    for r in range(max(1, rows)):
        for c in range(max(1, cols)):
            shift = (at[0] + c * dcol, at[1] + r * drow)
            for m in members:
                clone = di.RawEntity(
                    kind=m.kind, layer=m.layer,
                    points=di._scale_pts(m.points, ent.scale, ent.rotation_deg, shift),
                    closed=m.closed, text=m.text,
                    radius=m.radius * abs(ent.scale[0]),
                )
                if m.center is not None:
                    clone.center = di._scale_pts([m.center], ent.scale,
                                                 ent.rotation_deg, shift)[0]
                out.append(clone)
    return out


def analyse_dwg(path: str, *, units: Optional[str] = None,
                **kwargs) -> Tuple[di.DesignImport, "bim.BuildingModel"]:
    """DWG → DesignImport + BuildingModel, lewat jalur analisa yang sama dengan DXF."""
    read = read_dwg(path, units=units)
    return di.analyse_entities(read["entities"], units=read["units"],
                               skipped=read["skipped"],  # type: ignore[arg-type]
                               blocks_defined=len(read["blocks"]),
                               blocks=read["blocks"],  # type: ignore[arg-type]
                               inserts=read.get("inserts"),  # type: ignore[arg-type]
                               **kwargs)


# Impor tipe untuk anotasi; diletakkan di akhir agar tidak menjadi impor siklik.
from . import bim  # noqa: E402
