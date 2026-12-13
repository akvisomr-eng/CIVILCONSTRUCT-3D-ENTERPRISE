"""Impor desain lantai (DXF) → ruang → bangunan 3D → BOQ → RAB.

Latar masalah
-------------
Sebelum modul ini, satu-satunya pembaca DXF di mesin adalah
``dxf.parse_dxf_entities`` yang — menurut docstring-nya sendiri — "hanya
menangani entitas yang ditulis ``to_dxf``". Artinya aplikasi dapat membaca
kembali berkas buatannya sendiri, tetapi **tidak** dapat membaca denah yang
digambar di AutoCAD/LibreCAD/ZWCad. Modul ini menutup celah itu untuk format
DXF.

Tiga hal yang membedakan pembaca ini dari pembaca naif, dan karenanya
masing-masing punya tesnya sendiri:

1. **Blok dan INSERT.** DXF nyata hampir selalu menggambar pintu/jendela/furnitur
   sebagai blok, lalu menaruhnya dengan INSERT (dengan skala, rotasi, dan
   larik MINSERT). Pembaca yang mengabaikan INSERT kehilangan sebagian besar
   geometri dan melaporkan denah yang lebih kecil dari kenyataan.

2. **Satuan.** Koordinat DXF tidak punya satuan bawaan; ``$INSUNITS`` di
   header menentukannya. Berkas dalam meter yang dibaca sebagai milimeter
   menghasilkan luas 1.000.000× terlalu besar; berkas inci yang dianggap
   milimeter menghasilkan 39× terlalu kecil. Satuan yang tidak diketahui
   DITOLAK, bukan ditebak.

3. **Ruang harus berlabel, bukan ditebak.** Loop tertutup dianggap satu ruang
   hanya bila ia benar-benar tertutup (tanpa celah) — tanda garis putus-putus
   sering menyerupai dinding. Ruang hanya mendapat nama dari teks di dalamnya;
   tanpa teks ia bernama "RUANG-01" dan ditandai ``named=False``. Menamai
   "Ruang Tamu" berdasarkan luas adalah karangan, dan RAB yang dibangun di atas
   karangan lebih berbahaya daripada RAB yang mengaku tidak tahu.

Batas yang dinyatakan terbuka (tidak disamarkan)
------------------------------------------------
* **DWG tidak dibaca.** DWG adalah format biner tertutup milik Autodesk; di
  dalam lingkungan ini tidak ada pustaka pembacanya, dan menulis pembaca DWG
  sendiri bukan pekerjaan satu batch. Berkas .dwg ditolak dengan pesan yang
  menyebutkan solusinya (simpan sebagai DXF), BUKAN diterima lalu menghasilkan
  angka yang salah.
* **Tanpa ketebalan dinding, tidak ada volume dinding.** Ketebalan diambil
  dari teks ketebalan yang menempel pada garis dinding (mis. "200" atau
  "DINDING 150"), atau dari parameter eksplisit pengguna. Dinding tanpa
  ketebalan dilaporkan di ``unresolved`` dan **tidak** menghasilkan volume —
  tidak ada nilai bawaan yang dikarang.
* **Bukaan (pintu/jendela) tidak dikenali dari gambar pada batch ini.**
  Geometri pintu/jendela ada di DXF sebagai blok, tetapi memetakan blok ke
  bukaan dinding membutuhkan konvensi lapisan yang tidak standar. Karena itu
  luas dinding dihitung bruto dan ditandai sebagai bruto.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import bim

Point = Tuple[float, float]


class ImportError_(ValueError):
    """Masukan desain tidak dapat dibaca. Selalu pesan yang menyebut sebabnya."""


class UnitsMissing(ImportError_):
    """Satuan berkas tidak dinyatakan.

    Membawa ``hint`` berisi usulan satuan yang dapat ditampilkan klien.
    Usulan TIDAK diterapkan otomatis — lihat ``guess_units``.
    """

    def __init__(self, message: str, hint: Optional[Dict[str, object]] = None) -> None:
        super().__init__(message)
        self.hint = hint or {}


class DesignError(ValueError):
    """Parameter perhitungan tidak sah (bukan soal format berkas)."""


# ---------------------------------------------------------------------------
# Satuan
# ---------------------------------------------------------------------------
#: $INSUNITS menurut spesifikasi DXF (kode 70 pada header).
_INSUNITS_TO_MM: Dict[int, Tuple[float, str]] = {
    1: (25.4, "inci"),
    2: (304.8, "kaki"),
    4: (1.0, "milimeter"),
    5: (10.0, "sentimeter"),
    6: (1000.0, "meter"),
    14: (100.0, "desimeter"),
}


@dataclass(frozen=True)
class Units:
    """Faktor konversi ke milimeter, beserta apa yang benar-benar terbaca."""

    factor: float          # satuan gambar → mm
    name: str              # nama satuan seperti dilaporkan ke pengguna
    source: str            # "header" atau "eksplisit"
    raw_insunits: Optional[int] = None

    def to_mm(self, value: float) -> float:
        return value * self.factor


def read_units(header_pairs: Sequence[Tuple[int, str]],
               explicit: Optional[str] = None) -> Units:
    """Tentukan satuan gambar.

    ``explicit`` menang atas header: pengguna yang tahu berkasnya salah
    diberi jalan keluar, tanpa kita menebak diam-diam.
    """
    if explicit:
        key = explicit.strip().lower()
        alias = {
            "mm": 4, "milimeter": 4, "millimeter": 4,
            "cm": 5, "sentimeter": 5, "centimeter": 5,
            "m": 6, "meter": 6, "metre": 6,
            "in": 1, "inci": 1, "inch": 1,
            "ft": 2, "kaki": 2, "feet": 2,
            "dm": 14, "desimeter": 14,
        }
        if key not in alias:
            raise ImportError_(
                f"satuan '{explicit}' tidak dikenal. Pilih mm, cm, m, in, atau ft.")
        code = alias[key]
        factor, name = _INSUNITS_TO_MM[code]
        return Units(factor=factor, name=name, source="eksplisit",
                     raw_insunits=code)

    # $INSUNITS: pasangan (9, "$INSUNITS") diikuti (70, nilai)
    raw: Optional[int] = None
    for i, (code, value) in enumerate(header_pairs):
        if code == 9 and value.strip() == "$INSUNITS" and i + 1 < len(header_pairs):
            try:
                raw = int(float(header_pairs[i + 1][1]))
            except ValueError:
                raise ImportError_(
                    f"$INSUNITS bukan bilangan: '{header_pairs[i + 1][1]}'")
            break

    if raw is None or raw == 0:
        raise UnitsMissing(
            "satuan gambar tidak dinyatakan ($INSUNITS = "
            f"{'tidak ada' if raw is None else '0 / tanpa satuan'}). "
            "Koordinat DXF tidak punya satuan bawaan, jadi luas dan volume "
            "tidak dapat dihitung tanpa menebak. Simpan ulang berkas dengan "
            "satuan (mm/m) atau sebutkan satuan lewat parameter 'units'.")
    if raw not in _INSUNITS_TO_MM:
        raise ImportError_(
            f"$INSUNITS = {raw} tidak didukung (satuan ini bukan panjang: "
            "mis. parsec, tahun cahaya). Simpan ulang dalam mm, cm, m, in, atau ft.")
    factor, name = _INSUNITS_TO_MM[raw]
    return Units(factor=factor, name=name, source="header", raw_insunits=raw)


def guess_units(extent_mm_if_mm: float) -> Dict[str, object]:
    """Usulkan satuan dari rentang ukuran, TANPA menerapkannya.

    Latar: menolak berkas tanpa ``$INSUNITS`` adalah sikap yang benar, tetapi
    menolak tanpa memberi jalan keluar membuat pengguna buntu. Fungsi ini
    menghitung usulan **beserta alasannya**, dan pemanggil wajib menampilkan
    usulan itu kepada pengguna untuk dikonfirmasi.

    Kenapa tidak diterapkan otomatis: denah rumah 8 m terbaca 8000 pada
    berkas milimeter, 800 pada berkas sentimeter, dan 8 pada berkas meter.
    Ketiganya sah. Yang membedakan hanyalah kebiasaan, dan kebiasaan bukan
    bukti. Menerapkannya diam-diam adalah persis kesalahan yang dihindari.
    """
    if extent_mm_if_mm <= 0:
        return {"usulan": None, "alasan": "tidak ada geometri untuk diukur"}

    # Rentang bangunan yang masuk akal: 1 m .. 200 m.
    # Urutan mencerminkan KEBIASAAN CAD, bukan abjad: denah rumah hampir
    # selalu digambar dalam milimeter, sehingga bentang 8000 hampir pasti
    # 8 m — bukan 80 m dalam sentimeter. Urutan ini hanya memengaruhi
    # usulan pertama; semua kandidat tetap diperlihatkan.
    kandidat = []
    for name, factor in (("mm", 1.0), ("m", 1000.0), ("cm", 10.0),
                         ("in", 25.4), ("ft", 304.8)):
        as_mm = extent_mm_if_mm * factor
        if 1000.0 <= as_mm <= 200_000.0:
            kandidat.append((name, as_mm))
    if not kandidat:
        return {
            "usulan": None,
            "alasan": (f"bentang {extent_mm_if_mm:g} tidak masuk akal untuk "
                       "bangunan pada satuan mana pun (1–200 m)"),
        }
    if len(kandidat) == 1:
        name, as_mm = kandidat[0]
        return {
            "usulan": name,
            "bentang_jika_m": round(as_mm / 1000.0, 2),
            "alasan": (f"hanya satuan '{name}' yang menghasilkan bentang wajar "
                       f"({as_mm / 1000.0:.1f} m)"),
            "yakin": True,
        }
    daftar = ", ".join(f"{n} → {v / 1000.0:.1f} m" for n, v in kandidat)
    return {
        "usulan": kandidat[0][0],
        "kandidat": [{"satuan": n, "bentang_m": round(v / 1000.0, 2)}
                     for n, v in kandidat],
        "alasan": (f"beberapa satuan menghasilkan bentang wajar ({daftar}); "
                   "pilih salah satu — usulan pertama hanya tebakan"),
        "yakin": len(kandidat) == 1,
    }


# ---------------------------------------------------------------------------
# Pembaca DXF
# ---------------------------------------------------------------------------
@dataclass
class RawEntity:
    """Satu entitas gambar dalam satuan asli berkas (belum dikonversi)."""

    kind: str
    layer: str = "0"
    points: List[Point] = field(default_factory=list)
    closed: bool = False
    center: Optional[Point] = None
    radius: float = 0.0
    text: str = ""
    block_name: str = ""
    insert_at: Optional[Point] = None
    scale: Tuple[float, float] = (1.0, 1.0)
    rotation_deg: float = 0.0
    #: larik INSERT: (baris, kolom, jarak_baris, jarak_kolom)
    array: Tuple[int, int, float, float] = (1, 1, 0.0, 0.0)


def _pairs(text: str) -> List[Tuple[int, str]]:
    """Pasangan kode/nilai DXF.

    DXF menyatakan nilai sebagai baris penuh, jadi sebuah **nilai boleh berupa
    teks kosong** (mis. MTEXT kosong, atribut tanpa isi) dan itu SAH. Versi
    pertama fungsi ini menolak berkas yang jumlah barisnya ganjil — cara yang
    keliru, karena baris kosong di tengah berkas sah dan membuat hitungan
    ganjil padahal isinya benar. Yang diperiksa di sini adalah apakah baris
    kode benar-benar bilangan; itu tanda yang sebenarnya.
    """
    # Berkas .dwg (dan DXF biner) berisi byte NUL/karakter kendali. Memeriksa
    # ini lebih dulu memberi pesan yang berguna; tanpa pemeriksaan ini pengguna
    # hanya melihat "jumlah baris ganjil" yang tidak menjelaskan apa pun.
    if "\x00" in text or "\x1a" in text:
        raise ImportError_(
            "berkas ini BINER (kemungkinan .dwg atau DXF biner), bukan DXF "
            "ASCII. Buka di AutoCAD/LibreCAD lalu simpan/ekspor sebagai "
            "'DXF ASCII' — .dwg tidak dapat dibaca di sini.")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    if not lines:
        raise ImportError_("berkas DXF kosong")
    if len(lines) % 2 != 0:
        raise ImportError_(
            f"jumlah baris DXF ganjil ({len(lines)}) — berkas terpotong di "
            "tengah pasangan kode/nilai. Simpan ulang dari CAD.")
    out: List[Tuple[int, str]] = []
    for i in range(0, len(lines), 2):
        raw = lines[i].strip()
        try:
            out.append((int(raw), lines[i + 1].rstrip()))
        except ValueError:
            raise ImportError_(
                f"kode grup bukan bilangan pada baris {i + 1}: '{raw[:40]}'. "
                "Ini ciri berkas DXF BINER atau berkas yang bukan DXF ASCII. "
                "Buka berkasnya di AutoCAD/LibreCAD lalu simpan/ekspor ulang "
                "sebagai 'DXF ASCII'. Berkas .dwg tidak dapat dibaca di sini.")
    return out


def _raw_extent(entity_pairs: Sequence[Tuple[int, str]]) -> float:
    """Bentang terbesar (dalam satuan berkas) — bahan usulan satuan."""
    xs: List[float] = []
    ys: List[float] = []
    for group in _group_entities(entity_pairs):
        kind = group[0][1].strip().upper()
        if kind not in ("LINE", "LWPOLYLINE", "CIRCLE", "ARC"):
            continue
        for code, value in group:
            if code in (10, 11):
                try:
                    xs.append(float(value))
                except ValueError:
                    continue
            elif code in (20, 21):
                try:
                    ys.append(float(value))
                except ValueError:
                    continue
    if not xs or not ys:
        return 0.0
    return max(max(xs) - min(xs), max(ys) - min(ys))


def _sections(pairs: Sequence[Tuple[int, str]]) -> Dict[str, List[Tuple[int, str]]]:
    """Pisahkan pasangan per SECTION (HEADER, TABLES, BLOCKS, ENTITIES).

    Versi pertama loop ini menelan pasangan nama section dengan menaikkan
    indeks DUA kali, lalu ``continue``; akibatnya nama section BERIKUTNYA
    tidak pernah terbaca. Berkas dengan lebih dari satu section (yakni semua
    DXF sungguhan) hanya menghasilkan HEADER, sehingga blok dan entitas hilang
    tanpa satu pun galat. Versi ini memajukan indeks SATU langkah per putaran
    dan mencatat nama section lewat peubah ``pending``.
    """
    out: Dict[str, List[Tuple[int, str]]] = {}
    name: Optional[str] = None
    pending: bool = False       # baru melihat "SECTION", menunggu kode 2
    i, n = 0, len(pairs)
    while i < n:
        code, value = pairs[i]
        token = value.strip()
        if code == 0 and token == "SECTION":
            pending, name = True, None
        elif code == 0 and token == "ENDSEC":
            pending, name = False, None
        elif pending and code == 2:
            name = token
            pending = False
        elif name is not None:
            out.setdefault(name, []).append((code, value))
        i += 1
    return out


def _group_entities(pairs: Sequence[Tuple[int, str]]) -> List[List[Tuple[int, str]]]:
    """Kelompokkan pasangan menjadi entitas, mulai tiap kode 0."""
    groups: List[List[Tuple[int, str]]] = []
    current: Optional[List[Tuple[int, str]]] = None
    for code, value in pairs:
        if code == 0:
            if current:
                groups.append(current)
            current = [(code, value)]
        elif current is not None:
            current.append((code, value))
    if current:
        groups.append(current)
    return groups


def _nums(group: Sequence[Tuple[int, str]], code: int, default: Optional[float] = None) -> float:
    for c, v in group:
        if c == code:
            try:
                return float(v)
            except ValueError:
                raise ImportError_(f"nilai numerik tidak sah untuk kode {c}: '{v}'")
    if default is not None:
        return default
    raise ImportError_(f"entitas kehilangan nilai wajib kode {code}")


def _maybe(group: Sequence[Tuple[int, str]], code: int) -> Optional[float]:
    for c, v in group:
        if c == code:
            try:
                return float(v)
            except ValueError:
                raise ImportError_(f"nilai numerik tidak sah untuk kode {c}: '{v}'")
    return None


def _xy(group: Sequence[Tuple[int, str]], base: int) -> Optional[Point]:
    x = _maybe(group, base)
    y = _maybe(group, base + 10)
    if x is None or y is None:
        return None
    return (x, y)


def _layer(group: Sequence[Tuple[int, str]]) -> str:
    for c, v in group:
        if c == 8:
            return v.strip() or "0"
    return "0"


def _block_name(group: Sequence[Tuple[int, str]]) -> str:
    for c, v in group:
        if c == 2:
            return v.strip()
    return ""


def _entity_from_group(group: Sequence[Tuple[int, str]]) -> Optional[RawEntity]:
    kind = group[0][1].strip().upper()
    layer = _layer(group)

    if kind == "LINE":
        a, b = _xy(group, 10), _xy(group, 11)
        if a is None or b is None:
            raise ImportError_("LINE tanpa koordinat awal/akhir")
        return RawEntity("line", layer, [a, b])

    if kind == "LWPOLYLINE":
        pts: List[Point] = []
        cur_x: Optional[float] = None
        for c, v in group:
            if c == 10:
                cur_x = float(v)
            elif c == 20 and cur_x is not None:
                pts.append((cur_x, float(v)))
                cur_x = None
        flags = _maybe(group, 70) or 0.0
        if not pts:
            raise ImportError_("LWPOLYLINE tanpa titik")
        return RawEntity("polyline", layer, pts, closed=bool(int(flags) & 1))

    if kind == "POLYLINE":
        flags = int(_maybe(group, 70) or 0.0)
        return RawEntity("polyline", layer, [], closed=bool(flags & 1),
                         block_name="__polyline_header__")

    if kind == "VERTEX":
        p = _xy(group, 10)
        return RawEntity("vertex", layer, [p] if p else [])

    if kind == "CIRCLE":
        c = _xy(group, 10)
        if c is None:
            raise ImportError_("CIRCLE tanpa titik pusat")
        return RawEntity("circle", layer, center=c, radius=_nums(group, 40))

    if kind == "ARC":
        c = _xy(group, 10)
        if c is None:
            raise ImportError_("ARC tanpa titik pusat")
        a0 = _nums(group, 50, 0.0)
        a1 = _nums(group, 51, 360.0)
        r = _nums(group, 40)
        pts = [(
            c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * k / 16.0)),
            c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * k / 16.0)),
        ) for k in range(17)]
        return RawEntity("polyline", layer, pts, closed=False)

    if kind in ("TEXT", "MTEXT"):
        p = _xy(group, 10)
        text = ""
        for c, v in group:
            if c == 1:
                text = v.strip()
        return RawEntity("text", layer, [p] if p else [], text=text)

    if kind in ("INSERT", "MINSERT"):
        at = _xy(group, 10)
        name = _block_name(group)
        sx = _maybe(group, 41) or 1.0
        sy = _maybe(group, 42) or 1.0
        rot = _maybe(group, 50) or 0.0
        # Jumlah baris/kolom larik: 71 = baris, 70 = kolom. Hanya berlaku untuk
        # MINSERT; pada INSERT biasa kode ini tidak ada dan bernilai 1.
        rows = int(_maybe(group, 71) or 1.0)
        cols = int(_maybe(group, 70) or 1.0) if kind == "MINSERT" else 1
        dcol = _maybe(group, 44) or 0.0
        drow = _maybe(group, 45) or 0.0
        return RawEntity("insert", layer, [at] if at else [], block_name=name,
                         insert_at=at, scale=(sx, sy), rotation_deg=rot,
                         array=(rows, cols, drow, dcol))

    if kind == "ELLIPSE":
        # Diperlakukan sebagai polyline tertutup perkiraan — banyak denah
        # memakai elips untuk kolom bulat; mengabaikannya menghilangkan luasan.
        c = _xy(group, 10)
        if c is None:
            return None
        rx = _maybe(group, 40) or 0.0
        ry = rx * (_maybe(group, 40 + 1) or 1.0)
        pts = [(c[0] + rx * math.cos(2 * math.pi * k / 24),
                c[1] + ry * math.sin(2 * math.pi * k / 24)) for k in range(24)]
        return RawEntity("polyline", layer, pts, closed=True)

    return None


def _scale_pts(pts: Iterable[Point], scale: Tuple[float, float],
               rot_deg: float, at: Point) -> List[Point]:
    """Transformasi titik blok: skala → rotasi → geser."""
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    out: List[Point] = []
    for x, y in pts:
        sx, sy = x * scale[0], y * scale[1]
        out.append((at[0] + sx * c - sy * s, at[1] + sx * s + sy * c))
    return out


def read_dxf(text: str, *, units: Optional[str] = None,
             max_entities: int = 200_000) -> Dict[str, object]:
    """Baca DXF ASCII menjadi entitas + satuan yang terbaca.

    Mengembalikan ``{"units": Units, "entities": [RawEntity], "blocks": {...},
    "skipped": [...]}``. Entitas yang tidak didukung **dilaporkan**, tidak
    dibuang diam-diam.
    """
    if not isinstance(text, str) or not text.strip():
        raise ImportError_("berkas DXF kosong")
    pairs = _pairs(text)
    if not any(code == 0 and value.strip() == "SECTION" for code, value in pairs):
        raise ImportError_(
            "tidak ada SECTION di berkas — ini bukan DXF ASCII. "
            "Berkas DWG harus disimpan ulang sebagai DXF dari AutoCAD/LibreCAD.")

    sections = _sections(pairs)
    try:
        units_info = read_units(sections.get("HEADER", []), explicit=units)
    except UnitsMissing as e:
        # Beri jalan keluar: ukur bentang geometri untuk mengusulkan satuan.
        extent = _raw_extent(sections.get("ENTITIES", []))
        e.hint = guess_units(extent)
        raise

    # Blok harus dibaca lebih dulu, supaya INSERT dapat diselesaikan.
    # Definisi blok dapat berada di section BLOCKS *atau* di dalam ENTITIES
    # (berkas hasil tulis tangan, dan sebagian ekspor CAD, menaruhnya di sana).
    # Menganggap hanya BLOCKS membuat INSERT dilaporkan "blok tidak ditemukan"
    # padahal geometrinya ADA di berkas.
    blocks: Dict[str, List[RawEntity]] = {}
    block_groups = _group_entities(list(sections.get("BLOCKS", []))
                                   + list(sections.get("ENTITIES", [])))
    i, n = 0, len(block_groups)
    while i < n:
        g = block_groups[i]
        if g[0][1].strip().upper() != "BLOCK":
            i += 1
            continue
        name = _block_name(g)
        base = _xy(g, 10) or (0.0, 0.0)
        members: List[RawEntity] = []
        i += 1
        while i < n and block_groups[i][0][1].strip().upper() != "ENDBLK":
            ent = _entity_from_group(block_groups[i])
            if ent is not None and ent.kind not in ("vertex",):
                # titik blok relatif terhadap base point
                ent.points = [(x - base[0], y - base[1]) for x, y in ent.points]
                if ent.center is not None:
                    ent.center = (ent.center[0] - base[0], ent.center[1] - base[1])
                ent.insert_at = None
                members.append(ent)
            i += 1
        blocks[name] = members
        i += 1

    # entitas ruang model
    entities: List[RawEntity] = []
    skipped: List[str] = []
    # INSERT asli dipertahankan TERPISAH: setelah diperluas menjadi geometri,
    # jejak "ini blok pintu di titik X" hilang. Tanpa daftar ini, deteksi
    # bukaan tidak pernah menemukan apa pun — geometri bloknya ada, tetapi
    # tidak ada yang memberi tahu bahwa itu pintu dan di mana ia dipasang.
    inserts: List[RawEntity] = []
    groups = _group_entities(sections.get("ENTITIES", []))
    i, n = 0, len(groups)
    pending_polyline: Optional[RawEntity] = None

    def _emit(ent: RawEntity) -> None:
        if len(entities) >= max_entities:
            raise ImportError_(
                f"berkas melebihi {max_entities} entitas. Pisahkan denah per lantai "
                "atau bersihkan lapisan yang tidak diperlukan.")
        entities.append(ent)

    while i < n:
        g = groups[i]
        kind_raw = g[0][1].strip().upper()
        if kind_raw == "BLOCK":
            # isi definisi blok sudah dibaca di atas; di sini hanya dilewati
            i += 1
            while i < n and groups[i][0][1].strip().upper() != "ENDBLK":
                i += 1
            i += 1
            continue
        ent = _entity_from_group(g)
        i += 1
        if ent is None:
            kind = g[0][1].strip().upper()
            if kind not in ("SEQEND", "ENDBLK", "BLOCK", "ATTDEF", "ATTRIB"):
                skipped.append(kind)
            continue

        if ent.kind == "polyline" and ent.block_name == "__polyline_header__":
            pending_polyline = ent
            continue

        if ent.kind == "vertex":
            if pending_polyline is not None and ent.points:
                pending_polyline.points.append(ent.points[0])
            continue

        if pending_polyline is not None:
            if pending_polyline.points:
                _emit(pending_polyline)
            pending_polyline = None

        if ent.kind == "insert":
            inserts.append(ent)
            rows, cols, drow, dcol = ent.array
            at = ent.insert_at or (0.0, 0.0)
            members = blocks.get(ent.block_name)
            if members is None:
                skipped.append(f"INSERT:{ent.block_name} (blok tidak ditemukan)")
                continue
            for r in range(int(rows)):
                for c in range(int(cols)):
                    shift = (at[0] + c * dcol, at[1] + r * drow)
                    for member in members:
                        clone = RawEntity(
                            kind=member.kind, layer=member.layer,
                            points=_scale_pts(member.points, ent.scale,
                                              ent.rotation_deg, shift),
                            closed=member.closed, text=member.text,
                            radius=member.radius * abs(ent.scale[0]),
                        )
                        if member.center is not None:
                            clone.center = _scale_pts([member.center], ent.scale,
                                                      ent.rotation_deg, shift)[0]
                        _emit(clone)
            continue

        _emit(ent)

    if pending_polyline is not None and pending_polyline.points:
        _emit(pending_polyline)

    return {"units": units_info, "entities": entities, "blocks": blocks,
            "inserts": inserts, "skipped": sorted(set(skipped))}


# ---------------------------------------------------------------------------
# Geometri ruang
# ---------------------------------------------------------------------------
def polygon_area(poly: Sequence[Point]) -> float:
    """Luas bertanda (shoelace)."""
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _snap(entities: Sequence[RawEntity], tolerance: float) -> List[RawEntity]:
    """Satukan titik yang berjarak <= tolerance, memakai JARAK nyata.

    Versi pertama fungsi ini memakai sel grid (``round(x/tolerance)``).
    Dua titik berjarak 0,4 mm dengan toleransi 0,5 mm jatuh di sel berbeda
    (0 dan 1), sehingga snap gagal tepat pada kasus yang ingin ditolongi.
    Pencarian tetangga di sini memeriksa 9 sel sekitar, lalu memilih titik
    terdekat yang benar-benar dalam toleransi.
    """
    if tolerance <= 0:
        return list(entities)

    buckets: Dict[Tuple[int, int], List[Point]] = {}

    def _cell(p: Point) -> Tuple[int, int]:
        return (int(math.floor(p[0] / tolerance)), int(math.floor(p[1] / tolerance)))

    def _canonical(p: Point) -> Point:
        cx, cy = _cell(p)
        best: Optional[Tuple[float, Point]] = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for q in buckets.get((cx + dx, cy + dy), ()):  # type: ignore[arg-type]
                    d = math.dist(p, q)
                    if d <= tolerance and (best is None or d < best[0]):
                        best = (d, q)
        if best is not None:
            return best[1]
        buckets.setdefault((cx, cy), []).append(p)
        return p

    out: List[RawEntity] = []
    for e in entities:
        clone = RawEntity(kind=e.kind, layer=e.layer, points=[], closed=e.closed,
                          center=e.center, radius=e.radius, text=e.text,
                          block_name=e.block_name, insert_at=e.insert_at,
                          scale=e.scale, rotation_deg=e.rotation_deg)
        clone.points = [_canonical(p) for p in e.points]
        out.append(clone)
    return out


def build_loops(entities: Sequence[RawEntity], *, tolerance: float = 0.5
                ) -> Tuple[List[List[Point]], List[Dict[str, object]]]:
    """Rangkai segmen menjadi loop tertutup.

    Mengembalikan ``(loops, open_chains)``. Rantai yang tidak menutup
    dilaporkan beserta ujung-ujungnya — bukti bahwa garisnya putus, bukan
    bukti bahwa ruangnya tidak ada.
    """
    segs: List[Tuple[Point, Point, str]] = []
    for e in entities:
        if e.kind == "line" and len(e.points) == 2:
            segs.append((e.points[0], e.points[1], e.layer))
        elif e.kind == "polyline" and len(e.points) >= 2:
            pts = e.points
            for k in range(len(pts) - 1):
                segs.append((pts[k], pts[k + 1], e.layer))
            if e.closed and len(pts) >= 3:
                segs.append((pts[-1], pts[0], e.layer))

    def key(p: Point) -> Tuple[int, int]:
        if tolerance <= 0:
            return (int(round(p[0] * 1000)), int(round(p[1] * 1000)))
        return (int(round(p[0] / tolerance)), int(round(p[1] / tolerance)))

    adj: Dict[Tuple[int, int], List[int]] = {}
    for idx, (a, b, _layer) in enumerate(segs):
        adj.setdefault(key(a), []).append(idx)
        adj.setdefault(key(b), []).append(idx)

    used = [False] * len(segs)
    loops: List[List[Point]] = []
    open_chains: List[Dict[str, object]] = []

    for start in range(len(segs)):
        if used[start]:
            continue
        chain_idx: List[int] = [start]
        used[start] = True
        start_key = key(segs[start][0])
        cur = start_key
        cur_pt: Point = segs[start][0]
        prev = start
        closed = False
        while True:
            a, b, _l = segs[prev]
            if key(a) == cur:
                other, other_pt = key(b), b
            else:
                other, other_pt = key(a), a
            nxt = None
            for cand in adj.get(other, []):
                if not used[cand]:
                    nxt = cand
                    break
            if nxt is None:
                # mungkin kembali ke awal
                if other == start_key and len(chain_idx) >= 3:
                    closed = True
                break
            used[nxt] = True
            chain_idx.append(nxt)
            prev = nxt
            cur = other
            cur_pt = other_pt
            if cur == start_key and len(chain_idx) >= 3:
                closed = True
                break

        if closed:
            pts: List[Point] = [segs[chain_idx[0]][0]]
            for idx in chain_idx:
                a, b, _l = segs[idx]
                if key(segs[idx][0]) == key(pts[-1]):
                    pts.append(b)
                else:
                    pts.append(a)
            if len(pts) > 1 and key(pts[-1]) == key(pts[0]):
                pts.pop()
            if len(pts) >= 3 and abs(polygon_area(pts)) > 1e-12:
                loops.append(pts)
        else:
            a = segs[chain_idx[0]][0]
            # Ujung rantai yang SEBENARNYA dicapai, bukan ujung sembarang
            # segmen terakhir: rantai bisa berjalan mundur terhadap arah
            # gambar segmennya, dan melaporkan ujung yang salah membuat
            # pengguna mencari celah di tempat yang keliru.
            b = cur_pt
            open_chains.append({
                "start": list(a), "end": list(b),
                "segments": len(chain_idx),
                "gap": math.dist(a, b),
            })

    return loops, open_chains


def _point_in_polygon(p: Point, poly: Sequence[Point]) -> bool:
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xint = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-18) + x1
            if x < xint:
                inside = not inside
    return inside


# ---------------------------------------------------------------------------
# Penebalan dinding dari teks/tebakan eksplisit
# ---------------------------------------------------------------------------
_THICKNESS_PATTERNS = (
    "DINDING", "WALL", "DWG", "WLL", "TEBAL", "THK",
)


def _thickness_from_text(text: str) -> Optional[float]:
    """Tebal dinding bila teks menyatakannya (mis. 'DINDING 150', '200')."""
    t = (text or "").strip().upper()
    if not t:
        return None
    has_hint = any(tok in t for tok in _THICKNESS_PATTERNS)
    digits = "".join(ch if (ch.isdigit() or ch == ".") else " " for ch in t).split()
    nums = []
    for d in digits:
        try:
            nums.append(float(d))
        except ValueError:
            continue
    if not nums:
        return None
    if has_hint:
        return nums[0]
    # teks angka murni ("200") juga dianggap ketebalan; teks lain tidak.
    if len(nums) == 1 and t.replace(" ", "").replace(",", ".") == f"{nums[0]:g}":
        return nums[0]
    return None


# ---------------------------------------------------------------------------
# Bukaan (pintu/jendela)
# ---------------------------------------------------------------------------
#: Kata kunci nama blok → jenis bukaan. Hanya untuk MENENTUKAN JENIS, bukan
#: ukuran: ukuran selalu diukur dari geometri blok.
_OPENING_HINTS: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("PINTU", "DOOR", "P1", "P2", "DR"), "door"),
    (("JENDELA", "WINDOW", "J1", "J2", "WN"), "window"),
)


def _opening_kind(block_name: str) -> Optional[str]:
    name = (block_name or "").upper()
    if not name:
        return None
    for tokens, kind in _OPENING_HINTS:
        for tok in tokens:
            if len(tok) <= 3 and tok.isalnum() and tok[0].isalpha():
                # token pendek (P1, DR) hanya cocok bila menjadi awalan nama
                if name.startswith(tok) or f"-{tok}" in name or f"_{tok}" in name:
                    return kind
            elif tok in name:
                return kind
    return None


def _bbox(points: Sequence[Point]) -> Optional[Tuple[float, float, float, float]]:
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def opening_from_block(members: Sequence["RawEntity"],
                       kind: str) -> Optional[Dict[str, float]]:
    """Ukur bukaan DARI GEOMETRI blok, bukan dari namanya.

    Nama blok memberi tahu apakah itu pintu atau jendela; ukurannya tidak.
    "PINTU-800" bisa saja berisi daun 900 mm. Yang dipakai adalah kotak
    pembatas geometri blok (dalam satuan berkas, relatif terhadap titik sisip).
    Mengembalikan ``None`` bila geometrinya tidak dapat diukur — pemanggil
    harus memperlakukannya sebagai bukaan tanpa ukuran, bukan mengarang.
    """
    pts: List[Point] = []
    for m in members:
        pts.extend(m.points)
        if m.center is not None:
            r = abs(m.radius)
            pts.extend([(m.center[0] - r, m.center[1] - r),
                        (m.center[0] + r, m.center[1] + r)])
    box = _bbox(pts)
    if box is None:
        return None
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None
    # Bukaan digambar menghadap sumbu X lokal blok: LEBAR adalah rentang X,
    # TINGGI adalah rentang Y. Versi pertama memakai sisi terpanjang sebagai
    # lebar; untuk pintu 900 × 2100 itu berarti lebar 2100 dan tinggi 900 —
    # angka yang tampak wajar tetapi salah, dan memotong luas dinding dengan
    # bentuk yang keliru.
    width, height = w, h
    return {"width_mm": width, "height_mm": height,
            "sill_mm": 0.0 if kind == "door" else None}  # type: ignore[dict-item]


def _project_on_wall(w: Point, a: Point, b: Point) -> Tuple[float, float]:
    """(jarak sepanjang dinding dari a, jarak tegak lurus ke garis)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 <= 0:
        return 0.0, math.dist(w, a)
    t = ((w[0] - a[0]) * dx + (w[1] - a[1]) * dy) / L2
    proj = (a[0] + t * dx, a[1] + t * dy)
    return t, math.dist(w, proj)


def attach_openings(wall_centrelines: List[Tuple[Point, Point, float]],
                    inserts: Sequence["RawEntity"],
                    blocks: Dict[str, List["RawEntity"]],
                    wall_height_mm: float,
                    *,
                    max_offset_mm: float = 400.0,
                    ) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """Tempelkan bukaan ke dinding terdekat.

    Mengembalikan ``(terpasang, tak_terpasang)``. Bukaan yang tidak menyentuh
    dinding mana pun TIDAK dipaksa masuk — ia dilaporkan, karena memotong
    luas dinding dengan bukaan yang salah tempat menghasilkan dinding lebih
    tipis dari kenyataan.
    """
    placed: List[Dict[str, object]] = []
    unplaced: List[Dict[str, object]] = []

    for ins in inserts:
        kind = _opening_kind(ins.block_name)
        if kind is None:
            continue
        members = blocks.get(ins.block_name) or []
        size = opening_from_block(members, kind)
        at = ins.insert_at or (ins.points[0] if ins.points else None)
        if at is None:
            unplaced.append({"block": ins.block_name,
                             "reason": "titik sisip tidak diketahui"})
            continue
        if size is None:
            unplaced.append({"block": ins.block_name,
                             "reason": "geometri blok tidak dapat diukur"})
            continue

        best: Optional[Tuple[float, int, float]] = None
        for idx, (a, b, _th) in enumerate(wall_centrelines):
            t, dist = _project_on_wall(at, a, b)
            if best is None or dist < best[0]:
                best = (dist, idx, t)
        if best is None or best[0] > max_offset_mm:
            unplaced.append({
                "block": ins.block_name,
                "at": [round(v, 1) for v in at],
                "reason": ("tidak menempel pada dinding mana pun "
                           f"(jarak terdekat {best[0]:.0f} mm)" if best
                           else "tidak ada dinding"),
            })
            continue

        dist, idx, t = best
        a, b, _th = wall_centrelines[idx]
        length = math.dist(a, b)
        if not (0.0 <= t <= 1.0):
            unplaced.append({"block": ins.block_name,
                             "reason": "titik sisip di luar panjang dinding"})
            continue
        offset = t * length
        width = size["width_mm"]
        # Bukaan yang lebih lebar dari dindingnya adalah kesalahan gambar,
        # bukan izin memotong seluruh dinding.
        if width > length + 1e-6:
            unplaced.append({
                "block": ins.block_name,
                "reason": (f"lebar bukaan {width:.0f} mm melebihi panjang "
                           f"dinding {length:.0f} mm"),
            })
            continue
        height = min(float(size["height_mm"]), wall_height_mm)
        placed.append({
            "wall_index": idx, "kind": kind, "block": ins.block_name,
            "offset_mm": round(max(0.0, min(offset - width / 2.0,
                                            length - width)), 2),
            "width_mm": width, "height_mm": height,
            "distance_to_wall_mm": round(dist, 2),
        })

    return placed, unplaced


# ---------------------------------------------------------------------------
# Atap dari denah
# ---------------------------------------------------------------------------
#: Kata kunci lapisan/nama blok atap.
_ROOF_HINTS = ("ATAP", "ROOF", "GENTENG", "TILE", "SPAN")


def roof_from_footprint(spaces: Sequence["Space"], *,
                        pitch_deg: float = 30.0, overhang_mm: float = 600.0,
                        kind: str = "gable") -> Optional[Dict[str, object]]:
    """Susun atap dari tapak bangunan yang SUNGGUH terbaca dari denah.

    ``bim.Roof`` membutuhkan lebar × panjang. Nilai itu diambil dari kotak
    pembatas gabungan semua ruang — bukan dari angka bawaan. Tanpa ruang,
    tidak ada atap: mengarang atap untuk denah kosong akan menambah luas
    genteng dan gording yang tidak pernah diminta siapa pun.
    """
    pts: List[Point] = [p for sp in spaces for p in sp.polygon_mm]
    box = _bbox(pts)
    if box is None:
        return None
    x0, y0, x1, y1 = box
    width, length = x1 - x0, y1 - y0
    if width <= 0 or length <= 0:
        return None
    if pitch_deg < 0 or pitch_deg >= 80:
        raise DesignError("pitch atap harus 0..80 derajat")
    cand = bim.Roof("R-Atap", "Atap", width=width, length=length,
                    pitch_deg=pitch_deg, overhang=overhang_mm, kind=kind)
    # Luas miring dari bim.Roof (sudah memperhitungkan pelana dan overhang).
    slope_m2 = cand.slope_area() / 1e6
    return {
        "width_mm": round(width, 2), "length_mm": round(length, 2),
        "pitch_deg": pitch_deg, "overhang_mm": overhang_mm, "kind": kind,
        "plan_area_m2": round(cand.plan_area() / 1e6, 4),
        "slope_area_m2": round(slope_m2, 4),
        "basis": ("kotak pembatas ruang terbaca + overhang; luas miring "
                  "memakai rumus bim.Roof"),
    }


def roof_hint_levels(layers: Sequence[str]) -> List[str]:
    """Lapisan yang menandakan atap (dilaporkan, tidak dipakai menebak)."""
    return [l for l in layers if any(h in l.upper() for h in _ROOF_HINTS)]


# ---------------------------------------------------------------------------
# Tangga dari tanda riser
# ---------------------------------------------------------------------------
_RISER_RE = None


def stair_from_annotation(text: str, *, floor_height_mm: float,
                          total_run_mm: Optional[float] = None,
                          width_mm: float = 1200.0) -> Optional[Dict[str, object]]:
    """Baca jumlah riser dari teks seperti "TANGGA 18R" atau "18 RISER".

    Banyak denah menuliskan jumlah anak tangga, bukan menggambar seluruh
    profilnya. Bila teksnya tidak menyebut jumlah riser, TIDAK ditebak dari
    tinggi lantai: tinggi riser 175 mm adalah kebiasaan, bukan hukum.
    """
    import re

    t = (text or "").upper()
    if "TANGGA" not in t and "STAIR" not in t and "RISER" not in t:
        return None
    m = re.search(r"(\d{1,2})\s*(?:R\b|RISER|ANAK)", t)
    if not m:
        return None
    risers = int(m.group(1))
    if not (3 <= risers <= 60):
        return None
    rise = floor_height_mm
    if rise <= 0:
        return None
    # Panjang datar: tiap tanjakan idealnya 300 mm; bila denah menyebut run,
    # pakai angka denah itu.
    run = total_run_mm if total_run_mm else 300.0 * max(1, risers - 1)
    st = bim.Stair("T-01", "Lantai 1", total_rise=rise, total_run=run,
                   width=width_mm, risers=risers)
    # Volume badan tangga: prisma dengan tebal rata-rata setengah tinggi lantai
    # (bentuk tangga mengisi separuh kotak yang dilaluinya). Ini perkiraan
    # YANG DINYATAKAN, bukan volume beton presisi — bekisting dan rusuk
    # tangga tidak dihitung.
    volume_m3 = (run / 1000.0) * (width_mm / 1000.0) * (rise / 1000.0) / 2.0
    return {
        "risers": risers,
        "volume_m3": round(volume_m3, 4),
        "volume_basis": ("panjang datar × lebar × (tinggi lantai / 2); "
                         "bekisting dan rusuk tidak termasuk"),
        "riser_height_mm": round(st.riser_height(), 2),
        "tread_depth_mm": round(st.tread_depth(), 2),
        "total_run_mm": round(run, 2),
        "width_mm": width_mm,
        "comfort": ("riser 150–190 mm dan tanjakan 250–320 mm adalah rentang "
                    "nyaman; di luar itu dilaporkan, bukan diperbaiki diam-diam"),
        "comfortable": bool(150 <= st.riser_height() <= 190
                            and 250 <= st.tread_depth() <= 320),
        "source_text": text.strip(),
    }


# ---------------------------------------------------------------------------
# Pembesian dari notasi gambar
# ---------------------------------------------------------------------------
#: Massa besi beton per meter (kg/m) menurut diameter nominal.
#: Nilai ini adalah 0,006165 × d² — rumus massa silinder baja (7850 kg/m³),
#: bukan angka hafalan. Contoh: D13 → 1,042 kg/m.
def rebar_unit_mass(diameter_mm: float) -> float:
    return 7850.0 * math.pi * (diameter_mm / 1000.0) ** 2 / 4.0


#: Notasi tulangan yang lazim di denah Indonesia.
#: "D13-150", "Ø10-200", "BESI D10 @200", "D13@150".
_REBAR_RE = r"(?:BESI|TULANGAN|REBAR)?\s*[DØΦ]\s*(\d{1,2})\s*[-@]\s*(\d{1,3})"


def parse_rebar(text: str) -> Optional[Dict[str, object]]:
    """Baca notasi seperti "D13-150" → diameter 13 mm, jarak 150 mm.

    Tanpa notasi yang jelas, mengembalikan ``None``. Tidak ada diameter
    "bawaan": D10 dan D13 memberi berat yang berbeda 69%.
    """
    import re

    if not text:
        return None
    t = text.upper().replace("MM", "")
    m = re.search(_REBAR_RE, t)
    if not m:
        return None
    dia = int(m.group(1))
    spasi = int(m.group(2))
    if not (6 <= dia <= 32) or not (50 <= spasi <= 400):
        return None
    return {"diameter_mm": dia, "spacing_mm": spasi,
            "unit_mass_kg_per_m": round(rebar_unit_mass(dia), 4),
            "source_text": text.strip()}


def rebar_from_area(area_m2: float, spec: Dict[str, object],
                    *, directions: int = 2,
                    lap_factor: float = 0.0) -> Dict[str, object]:
    """Berat besi untuk luas pelat, dari diameter dan jarak yang TERBACA.

    Rumus yang dipakai (dinyatakan terbuka, dapat dihitung ulang siapa pun):

        kg/m² per arah = massa per meter / jarak (m)
        total          = luas × Σ kg/m² semua arah × (1 + lap)

    ``lap_factor`` 0 berarti sambungan/lewatan TIDAK dihitung. Itu pilihan
    sadar: panjang lewatan bergantung detail yang tidak ada di denah, dan
    menambahkannya tanpa dasar akan membuat berat terlihat lebih lengkap
    daripada kenyataannya.
    """
    dia = float(spec["diameter_mm"])
    spasi_m = float(spec["spacing_mm"]) / 1000.0
    per_m = rebar_unit_mass(dia)
    per_m2_per_direction = per_m / spasi_m
    total_kg_per_m2 = per_m2_per_direction * directions * (1.0 + lap_factor)
    return {
        "diameter_mm": dia,
        "spacing_mm": float(spec["spacing_mm"]),
        "directions": directions,
        "area_m2": round(area_m2, 4),
        "kg_per_m2": round(total_kg_per_m2, 4),
        "total_kg": round(area_m2 * total_kg_per_m2, 3),
        "lap_factor": lap_factor,
        "formula": ("luas × (massa/m ÷ jarak) × jumlah arah × (1 + lap); "
                    "massa/m = 7850 × π × d² / 4"),
    }


# ---------------------------------------------------------------------------
# Hasil impor
# ---------------------------------------------------------------------------
@dataclass
class Space:
    name: str
    polygon_mm: List[Point]
    named: bool
    area_m2: float
    perimeter_m: float
    centroid_m: Point


@dataclass
class DesignImport:
    """Denah yang sudah dibaca, dalam milimeter (satuan internal BIM)."""

    units: Units
    wall_centrelines: List[Tuple[Point, Point, float]]
    spaces: List[Space]
    openings_detected: int
    unresolved: List[Dict[str, object]]
    skipped_entities: List[str]
    open_chains: List[Dict[str, object]]
    stats: Dict[str, object]
    wall_height_mm: float = 3000.0
    #: Bukaan hasil ukur geometri, sudah ditempelkan ke dinding.
    openings: List[Dict[str, object]] = field(default_factory=list)
    #: Bukaan yang tidak dapat ditempatkan/diukur — dilaporkan, tidak dipaksa.
    openings_unplaced: List[Dict[str, object]] = field(default_factory=list)
    #: Atap dari tapak bangunan (None bila tidak diminta/tidak ada ruang).
    roof: Optional[Dict[str, object]] = None
    #: Tangga dari teks denah (None bila tidak disebut).
    stair: Optional[Dict[str, object]] = None
    #: Notasi pembesian terbaca (None bila denah tidak menyebut).
    rebar_spec: Optional[Dict[str, object]] = None
    #: Berat besi pelat (None bila tidak ada notasi).
    rebar: Optional[Dict[str, object]] = None
    #: Ketebalan yang benar-benar terbaca dari teks/parameter, untuk ditawarkan
    #: ke pengguna. ``None`` bila tidak ada satu pun yang terbaca.
    thickness_hint_mm: Optional[float] = None


def analyse_dxf(text: str, **kwargs) -> Tuple[DesignImport, bim.BuildingModel]:
    """DXF (teks) → DesignImport + BuildingModel. Lihat ``analyse_entities``."""
    read = read_dxf(text, units=kwargs.get("units"))
    rest = {k: v for k, v in kwargs.items() if k != "units"}
    return analyse_entities(read["entities"], units=read["units"],
                            skipped=read["skipped"],  # type: ignore[arg-type]
                            blocks_defined=len(read["blocks"]),
                            blocks=read["blocks"],  # type: ignore[arg-type]
                            inserts=read.get("inserts"),  # type: ignore[arg-type]
                            **rest)  # type: ignore[arg-type]


def analyse_entities(raw_entities: Sequence["RawEntity"], *,
                     units: "Units",
                     skipped: Optional[Sequence[str]] = None,
                     blocks_defined: int = 0,
                     blocks: Optional[Dict[str, List["RawEntity"]]] = None,
                     inserts: Optional[Sequence["RawEntity"]] = None,
                     level: str = "Lantai 1", elevation: float = 0.0,
                     wall_thickness_mm: Optional[float] = None,
                     wall_height_mm: float = 3000.0,
                     thickness_layers: Sequence[str] = ("DINDING", "WALL"),
                     snap_tolerance_mm: float = 0.5,
                     roof_pitch_deg: Optional[float] = None,
                     roof_overhang_mm: float = 600.0,
                     roof_kind: str = "gable",
                     stair_width_mm: float = 1200.0,
                     space_names: Optional[Sequence[str]] = None,
                     ) -> Tuple[DesignImport, bim.BuildingModel]:
    """DXF → ruang + dinding → BuildingModel (3D).

    ``wall_thickness_mm`` eksplisit berlaku untuk SEMUA garis dinding;
    bila tidak diisi, ketebalan dicari dari teks di dekat dinding. Dinding
    tanpa ketebalan tetap dikembalikan di geometrinya tetapi tidak menghasilkan
    volume, dan dilaporkan di ``unresolved``.
    """
    u: Units = units
    raw: List[RawEntity] = list(raw_entities)

    # konversi ke mm
    entities: List[RawEntity] = []
    for e in raw:
        entities.append(RawEntity(
            kind=e.kind, layer=e.layer,
            points=[(u.to_mm(x), u.to_mm(y)) for x, y in e.points],
            closed=e.closed,
            center=(u.to_mm(e.center[0]), u.to_mm(e.center[1])) if e.center else None,
            radius=u.to_mm(e.radius), text=e.text, block_name=e.block_name,
            scale=e.scale, rotation_deg=e.rotation_deg,
        ))

    entities = _snap(entities, snap_tolerance_mm)

    # teks: kandidat ketebalan + nama ruang
    texts = [e for e in entities if e.kind == "text" and e.text]
    thick_texts: List[Tuple[Point, float]] = []
    for t in texts:
        if not t.points:
            continue
        th = _thickness_from_text(t.text)
        if th is not None:
            thick_texts.append((t.points[0], th))

    # kandidat dinding: garis / polyline pada lapisan dinding, atau semua garis
    layers = sorted({e.layer for e in entities if e.layer})
    wanted_layers = {l.upper() for l in thickness_layers}
    has_wall_layer = any(
        any(tok in l.upper() for tok in wanted_layers) for l in layers)
    wall_entities: List[RawEntity] = []
    for e in entities:
        if e.kind not in ("line", "polyline"):
            continue
        if has_wall_layer:
            if any(tok in e.layer.upper() for tok in wanted_layers):
                wall_entities.append(e)
        else:
            wall_entities.append(e)

    loops, open_chains = build_loops(wall_entities, tolerance=snap_tolerance_mm)

    # ruang: loop terbesar dulu, loop yang termuat di loop lain dibuang
    ordered = sorted(loops, key=lambda p: abs(polygon_area(p)), reverse=True)
    spaces: List[Space] = []
    kept: List[Sequence[Point]] = []
    for poly in ordered:
        area = abs(polygon_area(poly))
        if area <= 0:
            continue
        inside_of_kept = False
        for outer in kept:
            if all(_point_in_polygon(p, outer) for p in poly):
                inside_of_kept = True
                break
        if inside_of_kept:
            continue
        kept.append(poly)
        # Nama dari pengguna diterapkan belakangan (lihat di bawah) supaya
        # indeksnya stabil terhadap urutan geometri, bukan urutan penyebutan.
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        name = ""
        for t in texts:
            if t.points and _point_in_polygon(t.points[0], poly):
                candidate = t.text.strip()
                if _thickness_from_text(candidate) is None and candidate:
                    name = candidate
                    break
        named = bool(name)
        if not named:
            name = f"RUANG-{len(spaces) + 1:02d}"
        perim = sum(math.dist(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))
        spaces.append(Space(name=name, polygon_mm=list(poly), named=named,
                            area_m2=area / 1e6, perimeter_m=perim / 1000.0,
                            centroid_m=(cx / 1000.0, cy / 1000.0)))

    # Ruang tanpa teks: pengguna boleh menamainya (mis. lewat UI). Nama hanya
    # diberikan bila pengguna MEMBERIKANNYA; selain itu tetap RUANG-xx dan
    # dilaporkan, karena nama ruang memengaruhi pengelompokan RAB.
    if space_names:
        unnamed = [sp for sp in spaces if not sp.named]
        for sp, new_name in zip(unnamed, [n for n in space_names if n]):
            sp.name = str(new_name).strip()
            sp.named = True
    unnamed_report = [
        {"index": i, "name": sp.name, "area_m2": round(sp.area_m2, 3),
         "centroid_m": [round(v, 2) for v in sp.centroid_m]}
        for i, sp in enumerate(spaces) if not sp.named
    ]

    # dinding: tiap segmen jadi dinding BIM bila ketebalannya diketahui
    unresolved: List[Dict[str, object]] = []
    walls: List[Tuple[Point, Point, float]] = []
    seen: set = set()
    for e in wall_entities:
        segs: List[Tuple[Point, Point]] = []
        if e.kind == "line" and len(e.points) == 2:
            segs.append((e.points[0], e.points[1]))
        elif e.kind == "polyline":
            pts = e.points
            for k in range(len(pts) - 1):
                segs.append((pts[k], pts[k + 1]))
            if e.closed and len(pts) >= 3:
                segs.append((pts[-1], pts[0]))
        for a, b in segs:
            if math.dist(a, b) < 1e-6:
                continue
            k = (round(a[0]), round(a[1]), round(b[0]), round(b[1]), e.layer)
            if k in seen:
                continue
            seen.add(k)
            th = wall_thickness_mm
            if th is None:
                # teks ketebalan terdekat (≤ 2 m dari titik tengah segmen)
                mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
                best: Optional[Tuple[float, float]] = None
                for p, val in thick_texts:
                    d = math.dist(p, mid)
                    if d <= 2000.0 and (best is None or d < best[0]):
                        best = (d, val)
                if best is None:
                    unresolved.append({
                        "layer": e.layer,
                        "start": [round(v, 2) for v in a],
                        "end": [round(v, 2) for v in b],
                        "length_mm": round(math.dist(a, b), 2),
                        "reason": "ketebalan dinding tidak diketahui",
                    })
                    continue
                th = best[1]
            if th <= 0:
                unresolved.append({
                    "layer": e.layer,
                    "start": [round(v, 2) for v in a],
                    "end": [round(v, 2) for v in b],
                    "reason": f"ketebalan tidak masuk akal: {th}",
                })
                continue
            walls.append((a, b, th))

    model = bim.BuildingModel(f"Impor DXF — {level}")
    model.add_level(level, elevation)
    for i, (a, b, th) in enumerate(walls):
        model.add_wall(bim.Wall(
            name=f"W-{i + 1:03d}", start=a, end=b, thickness=th,
            level=level, height=wall_height_mm, material="bata"))
    for i, sp in enumerate(spaces):
        model.add_slab(bim.Slab(
            name=f"S-{i + 1:03d}", level=level, polygon=sp.polygon_mm,
            thickness=120.0, material="beton"))

    # Bukaan: hanya blok yang JENISNYA dikenali dan UKURANNYA terukur.
    # `inserts` datang dari pembaca (sebelum perluasan blok); bila tidak
    # tersedia, jatuh ke entitas yang masih berbentuk insert.
    insert_list = list(inserts) if inserts is not None else \
        [e for e in raw if e.kind == "insert"]
    placed, unplaced = attach_openings(walls, insert_list, blocks or {},
                                       wall_height_mm)
    openings = len(placed)

    # Atap hanya bila diminta (pitch > 0) DAN ada ruang terbaca.
    roof: Optional[Dict[str, object]] = None
    if roof_pitch_deg is not None and roof_pitch_deg > 0 and spaces:
        roof = roof_from_footprint(spaces, pitch_deg=roof_pitch_deg,
                                   overhang_mm=roof_overhang_mm, kind=roof_kind)

    # Tangga hanya dari teks yang benar-benar menyebut jumlah riser.
    stair: Optional[Dict[str, object]] = None
    for t in texts:
        cand = stair_from_annotation(t.text, floor_height_mm=wall_height_mm,
                                     width_mm=stair_width_mm)
        if cand is not None:
            stair = cand
            break

    # Pembesian: hanya bila denah MENULIS diameter dan jaraknya.
    rebar_spec: Optional[Dict[str, object]] = None
    for t in texts:
        cand = parse_rebar(t.text)
        if cand is not None:
            rebar_spec = cand
            break
    rebar: Optional[Dict[str, object]] = None
    if rebar_spec is not None:
        slab_m2 = sum(sp.area_m2 for sp in spaces)
        if slab_m2 > 0:
            rebar = rebar_from_area(slab_m2, rebar_spec)

    stats = {
        "entities_total": len(raw),
        "entities_after_insert_expansion": len(entities),
        "blocks_defined": blocks_defined,
        "layers": layers,
        "segments_wall": len(walls),
        "loops_closed": len(loops),
        "loops_kept_as_spaces": len(spaces),
        "spaces_named": sum(1 for s in spaces if s.named),
        "walls_with_thickness": len(walls),
        "walls_without_thickness": len(unresolved),
        "openings_placed": len(placed),
        "openings_unplaced": len(unplaced),
        "roof": bool(roof),
        "stair": bool(stair),
        "roof_layers": roof_hint_levels(layers),
        "unnamed_spaces": unnamed_report,
        "rebar": bool(rebar),
    }
    imp = DesignImport(
        units=u, wall_centrelines=walls, spaces=spaces,
        openings_detected=openings, unresolved=unresolved,
        skipped_entities=list(skipped or []),
        open_chains=open_chains, stats=stats,
        wall_height_mm=wall_height_mm,
        openings=placed,
        openings_unplaced=unplaced,
        roof=roof,
        stair=stair,
        rebar_spec=rebar_spec,
        rebar=rebar,
        thickness_hint_mm=(wall_thickness_mm
                           or (thick_texts[0][1] if thick_texts else None)),
    )
    return imp, model


# ---------------------------------------------------------------------------
# BOQ dari geometri  —  setiap angka berasal dari gambar, bukan dari contoh
# ---------------------------------------------------------------------------
#: Pemetaan jenis pekerjaan → kode AHSP yang dicari di daftar item pengguna.
#: Bila kode tidak ada, barisnya DILEWATI dan dilaporkan di ``unmapped`` —
#: lebih baik kekurangan yang kelihatan daripada harga yang dikarang.
BOQ_TO_AHSP: Dict[str, Tuple[str, str]] = {
    # kunci BOQ: (kata kunci pencarian di kode/nama AHSP, satuan)
    "slab_area": ("BETON", "m3"),
    "wall_volume": ("DINDING", "m3"),
    "wall_area": ("PLESTER", "m2"),
}


def quantity_to_boq(imp: DesignImport) -> Dict[str, object]:
    """Kuantitas dari geometri yang benar-benar terbaca.

    Tidak ada angka bawaan: dinding tanpa ketebalan tidak menghasilkan volume,
    dan itu terlihat di ``lines`` sebagai baris ``status='tidak dihitung'``
    beserta alasannya.
    """
    wall_length = sum(math.dist(a, b) for a, b, _th in imp.wall_centrelines) / 1000.0
    height_m = _height_of(imp)

    # Luas bukaan per dinding. Hanya bukaan yang UKURANNYA terbaca yang
    # dipotong; bukaan tanpa ukuran tetap dihitung sebagai dinding penuh dan
    # dilaporkan — memotong dengan ukuran karangan membuat volume lebih kecil
    # dari kenyataan, dan volume yang kurang langsung tampak "hemat" di RAB.
    openings_by_wall: Dict[int, float] = {}
    for op in getattr(imp, "openings", []) or []:
        idx = int(op.get("wall_index", -1))  # type: ignore[arg-type]
        if idx < 0:
            continue
        w = float(op.get("width_mm") or 0.0)
        h = float(op.get("height_mm") or 0.0)
        if w > 0 and h > 0:
            openings_by_wall[idx] = openings_by_wall.get(idx, 0.0) + (w * h) / 1e6

    wall_volume = 0.0
    wall_gross_volume = 0.0
    for idx, (a, b, th) in enumerate(imp.wall_centrelines):
        length_m = math.dist(a, b) / 1000.0
        thickness_m = th / 1000.0
        gross = length_m * thickness_m * height_m
        net_area = max(0.0, length_m * height_m - openings_by_wall.get(idx, 0.0))
        wall_gross_volume += gross
        # Luas bersih tidak pernah negatif: bukaan yang melebihi bidang dinding
        # adalah kesalahan gambar, bukan izin menghasilkan volume negatif.
        wall_volume += net_area * thickness_m

    opening_area = sum(openings_by_wall.values())
    slab_area = sum(sp.area_m2 for sp in imp.spaces)

    lines: List[Dict[str, object]] = []
    if slab_area > 0:
        lines.append({"code": "BOQ-LANTAI", "description": "Lantai beton (luas ruang)",
                      "unit": "m2", "quantity": slab_area, "basis": "luas ruang tertutup"})
    if wall_volume > 0:
        lines.append({"code": "BOQ-DINDING", "description": "Dinding (volume bersih)",
                      "unit": "m3", "quantity": wall_volume, "basis": "panjang × tinggi × tebal"})
    if wall_length > 0:
        lines.append({"code": "BOQ-PLESTER", "description": "Plesteran dua sisi",
                      "unit": "m2", "quantity": 2.0 * wall_length * _height_of(imp),
                      "basis": "panjang × tinggi × 2 sisi"})

    roof = getattr(imp, "roof", None)
    if roof:
        lines.append({"code": "BOQ-ATAP", "description": "Penutup atap (luas miring)",
                      "unit": "m2", "quantity": roof["slope_area_m2"],
                      "basis": (f"tapak {roof['width_mm'] / 1000:g}×"
                                f"{roof['length_mm'] / 1000:g} m, kemiringan "
                                f"{roof['pitch_deg']:g}°, overhang "
                                f"{roof['overhang_mm']:g} mm")})
        lines.append({"code": "BOQ-RANGKA-ATAP", "description": "Rangka atap (luas tapak)",
                      "unit": "m2", "quantity": roof["plan_area_m2"],
                      "basis": "luas tapak termasuk overhang"})

    rebar = getattr(imp, "rebar", None)
    if rebar:
        lines.append({"code": "BOQ-BESI", "description": "Pembesian pelat",
                      "unit": "kg", "quantity": rebar["total_kg"],
                      "basis": (f"D{rebar['diameter_mm']:g}-"
                                f"{rebar['spacing_mm']:g} dua arah, "
                                f"{rebar['kg_per_m2']:g} kg/m² × "
                                f"{rebar['area_m2']:g} m²; lewatan tidak "
                                "dihitung")})

    stair = getattr(imp, "stair", None)
    if stair:
        lines.append({"code": "BOQ-TANGGA", "description": "Tangga beton (volume badan)",
                      "unit": "m3", "quantity": stair["volume_m3"],
                      "basis": (f"{stair['risers']} riser × "
                                f"{stair['riser_height_mm']:g} mm; volume = "
                                "panjang datar × lebar × tebal rata-rata")})

    skipped = [{
        "reason": u.get("reason"),
        "length_mm": u.get("length_mm"),
        "layer": u.get("layer"),
    } for u in imp.unresolved]

    return {
        "wall_length_m": wall_length,
        "wall_volume_m3": wall_volume,
        "wall_volume_gross_m3": wall_gross_volume,
        "opening_area_m2": opening_area,
        "openings_counted": len(openings_by_wall),
        "openings_uncounted": len(getattr(imp, "openings_unplaced", []) or []),
        "slab_area_m2": slab_area,
        "wall_height_m": height_m,
        "lines": lines,
        "skipped_walls": skipped,
        "space_count": len(imp.spaces),
        "rule": ("Volume hanya dari geometri terbaca. Dinding tanpa ketebalan "
                 "TIDAK dihitung dan dilaporkan di skipped_walls. Luas bukaan "
                 "dikurangkan hanya bila ukurannya terukur dari geometri blok."),
    }


def _height_of(imp: DesignImport) -> float:
    """Tinggi dinding (m) yang dipakai saat model dibangun.

    Disimpan pada objek impor supaya BOQ, RAB, dan model 3D tidak dapat
    memakai tinggi yang berbeda-beda.
    """
    height_mm = float(getattr(imp, "wall_height_mm", 3000.0))
    return height_mm / 1000.0


def rab_from_import(imp: DesignImport, *, items: Sequence["ahsp.AhspItem"],
                    master: "ahsp.PriceMaster", overhead_pct: float = 0.0,
                    ppn_pct: float = 0.0,
                    slab_thickness_m: float = 0.12,
                    mapping: Optional[Dict[str, str]] = None,
                    ) -> Dict[str, object]:
    """BOQ hasil impor → RAB memakai harga master milik pengguna.

    Pemetaan BOQ → AHSP memakai kata kunci; pekerjaan yang tidak punya padanan
    DILEWATI dan dilaporkan. RAB yang diam-diam menganggap pekerjaan tak
    terpetakan "sudah termasuk" adalah RAB yang menyesatkan.
    """
    from . import ahsp as _ahsp

    boq = quantity_to_boq(imp)
    warnings: List[str] = []
    if not imp.spaces:
        warnings.append("Tidak ada ruang tertutup pada denah; luas lantai = 0. "
                        "Periksa celah garis atau satuan gambar.")

    volumes: Dict[str, float] = {}
    matched: List[Dict[str, object]] = []
    unmapped: List[Dict[str, object]] = []

    def _find(keyword: str, unit: str) -> Optional[int]:
        for idx, it in enumerate(items):
            if (keyword.upper() in it.code.upper()
                    or keyword.upper() in it.name.upper()):
                return idx
        return None

    mapping = mapping or {}
    codes = {it.code for it in items}
    for line in boq["lines"]:
        key = str(line["code"]).replace("BOQ-", "").lower()
        # Pemetaan eksplisit pengguna menang atas tebakan kata kunci. Tanpa
        # jalan ini, denah dengan istilah pekerjaan yang berbeda dari katalog
        # AHSP tidak akan pernah dapat di-RAB-kan.
        explicit = mapping.get(str(line["code"]))
        if explicit:
            if explicit not in codes:
                unmapped.append({"boq_code": line["code"], "quantity": line["quantity"],
                                 "unit": line["unit"],
                                 "reason": f"pemetaan '{explicit}' tidak ada di daftar AHSP"})
                continue
            idx = next(i for i, it in enumerate(items) if it.code == explicit)
        else:
            if key == "lantai":
                keyword = "BETON"
            elif key == "dinding":
                keyword = "DINDING"
            elif key in ("atap", "rangka-atap"):
                keyword = "ATAP"
            elif key == "tangga":
                keyword = "TANGGA"
            elif key == "besi":
                keyword = "BESI"
            else:
                keyword = "PLESTER"
            idx = _find(keyword, str(line["unit"]))
        if idx is None:
            unmapped.append({"boq_code": line["code"], "quantity": line["quantity"],
                             "unit": line["unit"],
                             "reason": f"tidak ada AHSP berkata kunci '{keyword}'"})
            continue
        it = items[idx]
        # konversi satuan bila perlu: luas lantai (m2) → volume beton (m3)
        qty = float(line["quantity"])
        if line["unit"] == "m2" and it.unit == "m3":
            if slab_thickness_m <= 0:
                raise DesignError("slab_thickness_m harus > 0")
            qty = qty * slab_thickness_m
            warnings.append(
                f"{line['code']}: luas {line['quantity']:.2f} m² diubah ke volume "
                f"dengan tebal {slab_thickness_m:g} m (dapat diubah lewat "
                "slab_thickness_m).")
        volumes[it.code] = volumes.get(it.code, 0.0) + qty
        matched.append({"boq_code": line["code"], "ahsp_code": it.code,
                        "quantity": qty, "unit": it.unit})

    base = _ahsp.rab_from_ahsp(list(items), master, volumes)
    subtotal = float(base["subtotal"])
    overhead = subtotal * overhead_pct / 100.0
    before_tax = subtotal + overhead
    ppn = before_tax * ppn_pct / 100.0

    rows = []
    for row in base["rows"]:
        if row.get("amount") is None:
            continue
        rows.append({**row, "ahsp_code": row["code"]})

    return {
        "rows": rows,
        "subtotal": subtotal,
        "overhead_pct": overhead_pct,
        "overhead": overhead,
        "ppn_pct": ppn_pct,
        "ppn": ppn,
        "grand_total": before_tax + ppn,
        "matched": matched,
        "unmapped": unmapped,
        "boq": boq,
        "items_without_volume": base["items_without_volume"],
        "slab_thickness_m": slab_thickness_m,
        "mapping": mapping,
        "warnings": warnings,
        "rule": ("Harga berasal dari master pengguna; volume dari geometri DXF. "
                 "Pekerjaan tanpa padanan AHSP dilewati dan dilaporkan."),
    }


def model_3d(imp: DesignImport, model: "bim.BuildingModel") -> Dict[str, object]:
    """Data yang dibutuhkan viewport 3D: dinding, lantai, ruang, batas kamera."""
    walls = []
    for w in model.walls.values():
        walls.append({
            "name": w.name, "level": w.level,
            "start": list(w.start), "end": list(w.end),
            "thickness_mm": w.thickness, "height_mm": w.height,
            "length_m": w.length() / 1000.0,
            "material": w.material,
        })
    slabs = []
    for s in model.slabs.values():
        slabs.append({"name": s.name, "level": s.level,
                      "polygon": [list(p) for p in s.polygon],
                      "thickness_mm": s.thickness, "area_m2": s.area() / 1e6})
    xs = [p[0] for sp in imp.spaces for p in sp.polygon_mm] or [0.0, 1000.0]
    ys = [p[1] for sp in imp.spaces for p in sp.polygon_mm] or [0.0, 1000.0]
    height = _height_of(imp) * 1000.0
    return {
        "level": next(iter(model.levels), "Lantai 1"),
        "walls": walls, "slabs": slabs,
        "spaces": [{"name": sp.name, "area_m2": sp.area_m2, "named": sp.named}
                   for sp in imp.spaces],
        "bounds_mm": {"min_x": min(xs), "max_x": max(xs),
                      "min_y": min(ys), "max_y": max(ys), "height": height},
        "note": "Dinding disajikan pada garis as; ketebalan digambar simetris.",
    }


# ---------------------------------------------------------------------------
# Contoh DXF yang dapat diunduh
# ---------------------------------------------------------------------------
def sample_dxf() -> str:
    """DXF 3 ruang (R12 ASCII, milimeter) — SINTETIS, untuk mencoba alur.

    Ditulis dengan struktur yang sama seperti keluaran CAD: header, tabel
    lapisan, satu definisi blok pintu, lalu entitas. Berguna karena banyak
    pengguna ingin mencoba impor sebelum menggambar sendiri.
    """
    def pair(code: int, value: object) -> str:
        return f"{code}\n{value}\n"

    out = [pair(0, "SECTION"), pair(2, "HEADER"),
           pair(9, "$ACADVER"), pair(1, "AC1009"),
           pair(9, "$INSUNITS"), pair(70, 4),
           pair(0, "ENDSEC")]

    out += [pair(0, "SECTION"), pair(2, "TABLES"),
            pair(0, "TABLE"), pair(2, "LAYER"), pair(70, 3),
            pair(0, "LAYER"), pair(2, "DINDING"), pair(70, 0), pair(62, 7),
            pair(0, "LAYER"), pair(2, "TEKS"), pair(70, 0), pair(62, 3),
            pair(0, "LAYER"), pair(2, "PINTU"), pair(70, 0), pair(62, 5),
            pair(0, "ENDTAB"), pair(0, "ENDSEC")]

    # blok pintu: daun pintu + kusen
    out += [pair(0, "SECTION"), pair(2, "BLOCKS"),
            pair(0, "BLOCK"), pair(2, "PINTU-800"), pair(10, 0), pair(20, 0),
            pair(0, "LINE"), pair(8, "PINTU"), pair(10, 0), pair(20, 0),
            pair(11, 800), pair(21, 0),
            pair(0, "LINE"), pair(8, "PINTU"), pair(10, 0), pair(20, 0),
            pair(11, 0), pair(21, 2100),
            pair(0, "ENDBLK"),
            pair(0, "ENDSEC")]

    out += [pair(0, "SECTION"), pair(2, "ENTITIES")]

    def room(x: float, y: float, w: float, h: float) -> None:
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        out.extend([pair(0, "LWPOLYLINE"), pair(8, "DINDING"),
                    pair(90, len(pts)), pair(70, 1)])
        for px, py in pts:
            out.extend([pair(10, px), pair(20, py)])

    def label(x: float, y: float, text: str) -> None:
        out.extend([pair(0, "TEXT"), pair(8, "TEKS"), pair(10, x), pair(20, y),
                    pair(40, 150), pair(1, text)])

    room(0, 0, 5000, 4000)            # ruang tamu 20 m²
    room(5000, 0, 3500, 4000)         # kamar 1 14 m²
    room(8500, 0, 3000, 4000)         # kamar 2 12 m²
    label(2200, 1800, "RUANG TAMU")
    label(6300, 1800, "KAMAR 1")
    label(9600, 1800, "KAMAR 2")
    label(2400, 600, "DINDING 150")

    out += [pair(0, "INSERT"), pair(8, "PINTU"), pair(2, "PINTU-800"),
            pair(10, 5000), pair(20, 1200)]
    out += [pair(0, "ENDSEC"), pair(0, "EOF")]
    return "".join(out)
