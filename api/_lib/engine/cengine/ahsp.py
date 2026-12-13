"""Master data harga & AHSP — analisa harga satuan pekerjaan (RAB).

Modul ini adalah *mesin harga*, bukan katalog harga pasar. Aturan yang
ditegakkan:

    Modul TIDAK PERNAH mengarang harga, koefisien, atau upah.

Semua angka berasal dari data pengguna:

* ``Material``  — harga bahan per satuan dasar (kg, m³, buah, ...).
* ``Wage``      — upah tenaga per hari-orang (mandor, tukang, pekerja).
* ``Tool``      — sewa alat per jam.
* ``Transport`` — tarif angkutan per ton-kilometer + biaya bongkar/muat.
* ``AhspItem``  — satu analisa harga satuan: koefisien bahan/upah/alat
  ditambah komponen angkutan. Koefisien WAJIB berasal dari AHSP daerah
  (Permen PUPR 8/2023 atau dokumen setara) dan wajib menyebut sumber.

Yang DIHITUNG modul:

    HSP = Σ (koef_bahan × harga_bahan)
        + Σ (koef_upah × upah_harian)
        + Σ (koef_alat × sewa_jam)
        + angkutan

Angkutan dihitung dari berat/volume yang benar-benar diangkut, bukan
persentase karangan:

    biaya_angkut = (berat_total_ton × jarak_km × tarif_ton_km) + bongkar_muat

Bila ada komponen yang harganya belum diisi, analisa **GAGAL** dan
menyebut komponen mana — tidak pernah dianggap nol.

Satuan: rupiah, kg, m³, m², m, buah, jam, hari-orang, ton, km.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence

__all__ = [
    "PriceError",
    "Material",
    "Wage",
    "Tool",
    "Transport",
    "ResourceUse",
    "AhspItem",
    "HspResult",
    "PriceMaster",
    "compute_hsp",
    "rab_from_ahsp",
    "demo_master",
    "demo_ahsp",
]


def _req_str(d: Dict[str, object], key: str) -> str:
    val = d.get(key)
    if not isinstance(val, str) or not val.strip():
        raise PriceError(f"field '{key}' wajib diisi")
    return val


def _req_num(d: Dict[str, object], key: str) -> float:
    val = d.get(key)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise PriceError(f"field '{key}' harus bilangan")
    return float(val)


def _opt_num(d: Dict[str, object], key: str) -> Optional[float]:
    val = d.get(key)
    if val is None:
        return None
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise PriceError(f"field '{key}' harus bilangan atau null")
    return float(val)


def _check_obj(d: object, what: str) -> Dict[str, object]:
    if not isinstance(d, dict):
        raise PriceError(f"{what} harus berupa objek, diberikan {type(d).__name__}")
    return d


class PriceError(ValueError):
    """Data harga/AHSP tidak sah atau tidak lengkap."""


def _positive(value: float, name: str) -> float:
    if not isinstance(value, (int, float)) or value != value:  # NaN
        raise PriceError(f"{name} harus angka")
    if value <= 0:
        raise PriceError(f"{name} harus positif (diberikan {value})")
    return float(value)


def _date(value: str) -> str:
    """Validasi ISO YYYY-MM-DD. Format dicek DULU, baru rentangnya.

    Urutan ini penting: memeriksa rentang lebih dulu membuat '01-03-2026'
    dilaporkan sebagai "di luar rentang wajar" — pesan yang menyesatkan,
    karena masalahnya ada pada format.
    """
    if not isinstance(value, str) or len(value) != 10:
        raise PriceError(f"tanggal '{value}' harus ISO YYYY-MM-DD")
    parts = value.split("-")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise PriceError(f"tanggal '{value}' harus ISO YYYY-MM-DD")
    y, m, d = (int(p) for p in parts)
    if not (1900 <= y <= 2200 and 1 <= m <= 12 and 1 <= d <= 31):
        # Sebutkan hasil bacaan: '01-03-2026' terbaca tahun 1, bulan 3 —
        # tanpa ini pengguna bingung karena formatnya terlihat benar.
        raise PriceError(
            f"tanggal '{value}' tidak sah: terbaca tahun {y}, bulan {m}, hari {d} "
            "(harus ISO YYYY-MM-DD; DD-MM-YYYY tidak diterima)")
    return value


# ---------------------------------------------------------------------------
# Entitas master data
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Material:
    """Harga bahan. `source` + `date` wajib — tanpa itu harganya tak terlacak."""

    code: str
    name: str
    unit: str            # kg, m3, m2, m, bh, ltr
    unit_price: float
    source: str
    date: str
    density_kg_m3: Optional[float] = None   # untuk konversi volume → berat
    loss_pct: float = 0.0                   # susut/waste yang diakui pengguna

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise PriceError("material: kode kosong")
        if not self.unit.strip():
            raise PriceError(f"material {self.code}: satuan kosong")
        _positive(self.unit_price, f"material {self.code}: harga")
        if not str(self.source).strip():
            raise PriceError(f"material {self.code}: sumber wajib (AHSP/vendor/kontrak)")
        _date(self.date)
        if not (0 <= self.loss_pct < 50):
            raise PriceError(f"material {self.code}: susut harus 0..50 %")

    def as_dict(self) -> Dict[str, object]:
        return {
            "code": self.code, "name": self.name, "unit": self.unit,
            "unit_price": self.unit_price, "source": self.source,
            "date": self.date, "density_kg_m3": self.density_kg_m3,
            "loss_pct": self.loss_pct,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "Material":
        d = _check_obj(d, "material")
        # Periksa kelengkapan lebih dulu supaya pesannya menyebut FIELD yang
        # kurang. Tanpa ini, TypeError dari dataclass bocor sebagai "missing 5
        # required positional arguments" — pesan untuk programmer, bukan
        # untuk teknisi yang mengunggah berkas.
        kode = str(d.get("code") or "(tanpa kode)")
        kurang = [k for k in ("name", "unit", "unit_price", "source", "date")
                  if d.get(k) in (None, "")]
        if kurang:
            raise PriceError(
                f"material {kode}: field wajib kosong — {', '.join(kurang)}. "
                "Harga tanpa sumber dan tanggal tidak dapat dipertanggungjawabkan.")
        return cls(code=_req_str(d, "code"), name=str(d.get("name") or ""),
                   unit=_req_str(d, "unit"), unit_price=_req_num(d, "unit_price"),
                   source=_req_str(d, "source"), date=_req_str(d, "date"),
                   density_kg_m3=_opt_num(d, "density_kg_m3"),
                   loss_pct=float(d.get("loss_pct") or 0.0))


@dataclass(frozen=True)
class Wage:
    """Upah tenaga kerja per hari-orang."""

    code: str
    name: str
    daily_rate: float
    source: str
    date: str

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise PriceError("upah: kode kosong")
        _positive(self.daily_rate, f"upah {self.code}: tarif harian")
        if not str(self.source).strip():
            raise PriceError(f"upah {self.code}: sumber wajib")
        _date(self.date)

    def as_dict(self) -> Dict[str, object]:
        return {"code": self.code, "name": self.name, "daily_rate": self.daily_rate,
                "source": self.source, "date": self.date}

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "Wage":
        d = _check_obj(d, "upah")
        return cls(code=_req_str(d, "code"), name=str(d.get("name") or ""),
                   daily_rate=_req_num(d, "daily_rate"),
                   source=_req_str(d, "source"), date=_req_str(d, "date"))


@dataclass(frozen=True)
class Tool:
    """Sewa alat per jam."""

    code: str
    name: str
    hourly_rate: float
    source: str
    date: str

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise PriceError("alat: kode kosong")
        _positive(self.hourly_rate, f"alat {self.code}: sewa per jam")
        if not str(self.source).strip():
            raise PriceError(f"alat {self.code}: sumber wajib")
        _date(self.date)

    def as_dict(self) -> Dict[str, object]:
        return {"code": self.code, "name": self.name, "hourly_rate": self.hourly_rate,
                "source": self.source, "date": self.date}

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "Tool":
        d = _check_obj(d, "alat")
        return cls(code=_req_str(d, "code"), name=str(d.get("name") or ""),
                   hourly_rate=_req_num(d, "hourly_rate"),
                   source=_req_str(d, "source"), date=_req_str(d, "date"))


@dataclass(frozen=True)
class Transport:
    """Tarif angkutan. `rate_ton_km` untuk jarak, `load_unload` per ton."""

    code: str
    name: str
    rate_ton_km: float
    load_unload_per_ton: float
    source: str
    date: str

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise PriceError("angkutan: kode kosong")
        if self.rate_ton_km < 0 or self.load_unload_per_ton < 0:
            raise PriceError(f"angkutan {self.code}: tarif tidak boleh negatif")
        if self.rate_ton_km == 0 and self.load_unload_per_ton == 0:
            raise PriceError(f"angkutan {self.code}: tarif nol bukan tarif")
        if not str(self.source).strip():
            raise PriceError(f"angkutan {self.code}: sumber wajib")
        _date(self.date)

    def as_dict(self) -> Dict[str, object]:
        return {"code": self.code, "name": self.name,
                "rate_ton_km": self.rate_ton_km,
                "load_unload_per_ton": self.load_unload_per_ton,
                "source": self.source, "date": self.date}

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "Transport":
        d = _check_obj(d, "angkutan")
        return cls(code=_req_str(d, "code"), name=str(d.get("name") or ""),
                   rate_ton_km=_req_num(d, "rate_ton_km"),
                   load_unload_per_ton=_req_num(d, "load_unload_per_ton"),
                   source=_req_str(d, "source"), date=_req_str(d, "date"))


@dataclass(frozen=True)
class ResourceUse:
    """Satu komponen AHSP: kode sumber daya + koefisien per satuan pekerjaan."""

    kind: str            # bahan | upah | alat
    code: str
    coefficient: float

    def __post_init__(self) -> None:
        if self.kind not in ("bahan", "upah", "alat"):
            raise PriceError(f"jenis komponen '{self.kind}' tidak dikenal")
        if not self.code.strip():
            raise PriceError("komponen: kode kosong")
        if self.coefficient <= 0:
            raise PriceError(f"komponen {self.code}: koefisien harus positif")

    def as_dict(self) -> Dict[str, object]:
        return {"kind": self.kind, "code": self.code, "coefficient": self.coefficient}

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "ResourceUse":
        d = _check_obj(d, "komponen AHSP")
        return cls(kind=_req_str(d, "kind"), code=_req_str(d, "code"),
                   coefficient=_req_num(d, "coefficient"))


@dataclass(frozen=True)
class AhspItem:
    """Satu analisa harga satuan pekerjaan (AHSP).

    `components` adalah koefisien; `transport_code` + `haul_km` opsional.
    Berat angkutan dihitung dari bahan yang punya `density_kg_m3` atau satuan kg.
    """

    code: str
    name: str
    unit: str
    components: Sequence[ResourceUse]
    source: str
    date: str
    transport_code: Optional[str] = None
    haul_km: float = 0.0
    overhead_pct: float = 0.0
    note: str = ""

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise PriceError("AHSP: kode kosong")
        if not self.components:
            raise PriceError(f"AHSP {self.code}: koefisien kosong — bukan analisa")
        if not str(self.source).strip():
            raise PriceError(f"AHSP {self.code}: sumber AHSP wajib")
        _date(self.date)
        if self.haul_km < 0:
            raise PriceError(f"AHSP {self.code}: jarak angkut tidak boleh negatif")
        if self.transport_code and self.haul_km <= 0 and "bongkar" not in self.note.lower():
            raise PriceError(
                f"AHSP {self.code}: ada angkutan tetapi jarak 0 km — "
                "isi haul_km atau hapus angkutannya")
        if not (0 <= self.overhead_pct < 100):
            raise PriceError(f"AHSP {self.code}: overhead harus 0..100 %")

    def as_dict(self) -> Dict[str, object]:
        return {
            "code": self.code, "name": self.name, "unit": self.unit,
            "components": [c.as_dict() for c in self.components],
            "source": self.source, "date": self.date,
            "transport_code": self.transport_code, "haul_km": self.haul_km,
            "overhead_pct": self.overhead_pct, "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "AhspItem":
        d = _check_obj(d, "AHSP")
        comps = d.get("components")
        if not isinstance(comps, list) or not comps:
            raise PriceError("AHSP: field 'components' wajib berisi koefisien")
        return cls(
            code=_req_str(d, "code"), name=str(d.get("name") or ""),
            unit=_req_str(d, "unit"),
            components=[ResourceUse.from_dict(c) for c in comps],
            source=_req_str(d, "source"), date=_req_str(d, "date"),
            transport_code=(str(d["transport_code"])
                            if d.get("transport_code") else None),
            haul_km=float(d.get("haul_km") or 0.0),
            overhead_pct=float(d.get("overhead_pct") or 0.0),
            note=str(d.get("note") or ""),
        )


# ---------------------------------------------------------------------------
# Gudang master data
# ---------------------------------------------------------------------------
class PriceMaster:
    """Kumpulan harga yang semuanya menyebut sumber & tanggal."""

    def __init__(self, materials: Iterable[Material] = (),
                 wages: Iterable[Wage] = (), tools: Iterable[Tool] = (),
                 transports: Iterable[Transport] = ()) -> None:
        self.materials: Dict[str, Material] = {}
        self.wages: Dict[str, Wage] = {}
        self.tools: Dict[str, Tool] = {}
        self.transports: Dict[str, Transport] = {}
        for m in materials:
            self._put(self.materials, m, "material")
        for w in wages:
            self._put(self.wages, w, "upah")
        for t in tools:
            self._put(self.tools, t, "alat")
        for t in transports:
            self._put(self.transports, t, "angkutan")

    @staticmethod
    def _put(store: dict, item, kind: str) -> None:
        if item.code in store:
            raise PriceError(f"{kind} '{item.code}' ganda — satu kode, satu harga")
        store[item.code] = item

    # -- validasi kelengkapan ------------------------------------------------
    def missing_sources(self) -> List[str]:
        """Daftar entri yang sumber/tanggalnya kosong (harusnya tak ada)."""
        out: List[str] = []
        for kind, store in (("material", self.materials), ("upah", self.wages),
                            ("alat", self.tools), ("angkutan", self.transports)):
            for code, item in store.items():
                if not getattr(item, "source", "").strip() or not getattr(item, "date", ""):
                    out.append(f"{kind}:{code}")
        return out

    def as_dict(self) -> Dict[str, object]:
        return {
            "materials": [m.as_dict() for m in self.materials.values()],
            "wages": [w.as_dict() for w in self.wages.values()],
            "tools": [t.as_dict() for t in self.tools.values()],
            "transports": [t.as_dict() for t in self.transports.values()],
            "counts": {
                "materials": len(self.materials), "wages": len(self.wages),
                "tools": len(self.tools), "transports": len(self.transports),
            },
            "missing_sources": self.missing_sources(),
            "rule": ("Setiap harga wajib bersumber dan bertanggal; "
                     "tidak ada harga bawaan di modul ini."),
        }

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "PriceMaster":
        """Baca kembali master dari JSON yang dihasilkan ``as_dict``.

        Memakai ``from_dict`` tiap entitas, bukan ``Material(**m)``. Versi lama
        meneruskan kamus mentah ke dataclass, sehingga kamus yang kurang satu
        field membocorkan ``TypeError: missing 5 required positional
        arguments`` — pesan untuk programmer, bukan untuk teknisi yang
        mengunggah berkas.
        """
        if not isinstance(d, dict):
            raise PriceError(
                f"master harus berupa objek, diberikan {type(d).__name__}")

        def _list(key: str) -> list:
            val = d.get(key, [])
            if val is None:
                return []
            if not isinstance(val, list):
                raise PriceError(f"field '{key}' pada master harus berupa daftar")
            return val

        return cls(
            materials=[Material.from_dict(m) for m in _list("materials")],
            wages=[Wage.from_dict(w) for w in _list("wages")],
            tools=[Tool.from_dict(t) for t in _list("tools")],
            transports=[Transport.from_dict(t) for t in _list("transports")],
        )


# ---------------------------------------------------------------------------
# Perhitungan HSP
# ---------------------------------------------------------------------------
@dataclass
class HspResult:
    code: str
    name: str
    unit: str
    lines: List[Dict[str, object]] = field(default_factory=list)
    subtotal_material: float = 0.0
    subtotal_wage: float = 0.0
    subtotal_tool: float = 0.0
    transport_cost: float = 0.0
    overhead: float = 0.0
    total: float = 0.0
    tonnage: float = 0.0
    source: str = ""
    date: str = ""
    note: str = ""

    def as_dict(self) -> Dict[str, object]:
        return {
            "code": self.code, "name": self.name, "unit": self.unit,
            "lines": self.lines,
            "subtotal_material": self.subtotal_material,
            "subtotal_wage": self.subtotal_wage,
            "subtotal_tool": self.subtotal_tool,
            "transport_cost": self.transport_cost,
            "overhead": self.overhead,
            "total": self.total,
            "tonnage": self.tonnage,
            "source": self.source, "date": self.date, "note": self.note,
        }


def material_tonnes(m: Material, qty: float) -> float:
    """Ton yang diangkut untuk `qty` satuan bahan.

    `density_kg_m3` selalu kg/m³, sedangkan satuan bahan bisa liter.
    1 liter = 0,001 m³ — mengabaikan faktor ini membuat 215 liter air
    terhitung 215 ton (bukan 0,215 ton) dan biaya angkutan meledak
    30 kali lipat tanpa terlihat mustahil.
    """
    if m.unit == "kg":
        return qty / 1000.0
    if m.unit == "ton":
        return qty
    if m.density_kg_m3 is None or m.density_kg_m3 <= 0:
        return 0.0
    if m.unit == "m3":
        return qty * m.density_kg_m3 / 1000.0
    if m.unit == "ltr":
        return qty * 0.001 * m.density_kg_m3 / 1000.0
    return 0.0


def compute_hsp(item: AhspItem, master: PriceMaster) -> HspResult:
    """Hitung harga satuan pekerjaan dari koefisien + master data.

    Gagal bila ada kode komponen yang tidak ada di master, atau bila
    angkutan diminta untuk bahan yang beratnya tidak dapat diketahui.
    """
    res = HspResult(code=item.code, name=item.name, unit=item.unit,
                    source=item.source, date=item.date, note=item.note)
    missing: List[str] = []
    tonnes = 0.0

    for c in item.components:
        if c.kind == "bahan":
            m = master.materials.get(c.code)
            if m is None:
                missing.append(f"bahan:{c.code}")
                continue
            qty = c.coefficient * (1.0 + m.loss_pct / 100.0)
            cost = qty * m.unit_price
            res.subtotal_material += cost
            tonnes += material_tonnes(m, qty)
            res.lines.append({
                "kind": "bahan", "code": m.code, "name": m.name,
                "coefficient": c.coefficient, "quantity": qty,
                "unit": m.unit, "unit_price": m.unit_price,
                "cost": cost, "loss_pct": m.loss_pct, "source": m.source,
            })
        elif c.kind == "upah":
            w = master.wages.get(c.code)
            if w is None:
                missing.append(f"upah:{c.code}")
                continue
            cost = c.coefficient * w.daily_rate
            res.subtotal_wage += cost
            res.lines.append({
                "kind": "upah", "code": w.code, "name": w.name,
                "coefficient": c.coefficient, "quantity": c.coefficient,
                "unit": "OH", "unit_price": w.daily_rate, "cost": cost,
                "source": w.source,
            })
        else:
            t = master.tools.get(c.code)
            if t is None:
                missing.append(f"alat:{c.code}")
                continue
            cost = c.coefficient * t.hourly_rate
            res.subtotal_tool += cost
            res.lines.append({
                "kind": "alat", "code": t.code, "name": t.name,
                "coefficient": c.coefficient, "quantity": c.coefficient,
                "unit": "jam", "unit_price": t.hourly_rate, "cost": cost,
                "source": t.source,
            })

    if missing:
        raise PriceError(
            "harga belum ada untuk: " + ", ".join(missing) +
            " — analisa tidak dihitung setengah, karena baris tanpa harga bukan nol")

    # angkutan
    if item.transport_code:
        tr = master.transports.get(item.transport_code)
        if tr is None:
            raise PriceError(f"angkutan '{item.transport_code}' tidak ada di master")
        if tonnes <= 0:
            raise PriceError(
                f"AHSP {item.code}: berat angkutan tidak dapat dihitung — "
                "bahan tidak punya satuan kg/ton atau massa jenis. "
                "Berat tidak ditebak")
        res.tonnage = tonnes
        res.transport_cost = (
            tonnes * item.haul_km * tr.rate_ton_km
            + tonnes * tr.load_unload_per_ton
        )
        res.lines.append({
            "kind": "angkutan", "code": tr.code, "name": tr.name,
            "coefficient": tonnes, "quantity": tonnes, "unit": "ton",
            "haul_km": item.haul_km, "unit_price": tr.rate_ton_km * item.haul_km,
            "cost": res.transport_cost, "source": tr.source,
            "detail": (f"{tonnes:.4f} ton × {item.haul_km:g} km × "
                       f"{tr.rate_ton_km:g} + {tonnes:.4f} ton × "
                       f"{tr.load_unload_per_ton:g} bongkar/muat"),
        })

    base = (res.subtotal_material + res.subtotal_wage
            + res.subtotal_tool + res.transport_cost)
    res.overhead = base * item.overhead_pct / 100.0
    res.total = base + res.overhead
    return res


# ---------------------------------------------------------------------------
# RAB dari AHSP + volume
# ---------------------------------------------------------------------------
def rab_from_ahsp(items: Sequence[AhspItem], master: PriceMaster,
                  volumes: Dict[str, float]) -> Dict[str, object]:
    """Susun RAB: volume pengguna × HSP hasil analisa.

    `volumes` memetakan kode AHSP → volume. Pekerjaan tanpa volume tidak
    dihitung (bukan dianggap nol lalu hilang diam-diam) dan dilaporkan.
    """
    harga = {it.code: compute_hsp(it, master) for it in items}
    rows: List[Dict[str, object]] = []
    tanpa_volume: List[str] = []
    total = 0.0
    for it in items:
        h = harga[it.code]
        vol = volumes.get(it.code)
        if vol is None:
            tanpa_volume.append(it.code)
            rows.append({
                "code": it.code, "name": it.name, "unit": it.unit,
                "volume": None, "hsp": h.total, "amount": None,
                "status": "volume belum diisi",
            })
            continue
        if vol < 0:
            raise PriceError(f"volume {it.code} negatif")
        amount = vol * h.total
        total += amount
        rows.append({
            "code": it.code, "name": it.name, "unit": it.unit,
            "volume": vol, "hsp": h.total, "amount": amount, "status": "dihitung",
        })
    return {
        "rows": rows,
        "hsp": {k: v.as_dict() for k, v in harga.items()},
        "subtotal": total,
        "items_without_volume": tanpa_volume,
        "complete": not tanpa_volume,
        "rule": "Total hanya menjumlahkan pekerjaan yang volumenya diisi.",
    }


def rab_with_wbs(items: Sequence[AhspItem], master: PriceMaster,
                 volumes: Dict[str, float], wbs: Optional[Dict[str, str]] = None,
                 ppn_pct: float = 0.0) -> Dict[str, object]:
    """RAB berstruktur WBS: kelompokkan pekerjaan, rekap, lalu pajak.

    `wbs` memetakan kode AHSP → kode WBS (mis. "2.1"). Pekerjaan tanpa WBS
    masuk kelompok "BELUM-DIKELOMPOKKAN" dan dilaporkan — bukan dibuang.
    Pajak hanya dihitung di atas subtotal yang lengkap; bila ada volume yang
    belum diisi, PPN dihitung pada bagian yang sudah pasti dan dinyatakan.
    """
    if not (0 <= ppn_pct < 100):
        raise PriceError("ppn harus 0..100 %")
    wbs = wbs or {}
    base = rab_from_ahsp(items, master, volumes)

    groups: Dict[str, Dict[str, object]] = {}
    for row in base["rows"]:
        key = wbs.get(row["code"], "BELUM-DIKELOMPOKKAN")
        g = groups.setdefault(key, {"wbs": key, "items": [], "subtotal": 0.0})
        g["items"].append(row)
        if row["amount"] is not None:
            g["subtotal"] += row["amount"]

    ordered = [groups[k] for k in sorted(groups) if k != "BELUM-DIKELOMPOKKAN"]
    if "BELUM-DIKELOMPOKKAN" in groups:
        ordered.append(groups["BELUM-DIKELOMPOKKAN"])

    subtotal = base["subtotal"]
    ppn = subtotal * ppn_pct / 100.0
    return {
        **base,
        "wbs_groups": ordered,
        "unassigned_wbs": [r["code"] for r in base["rows"]
                           if r["code"] not in wbs],
        "ppn_pct": ppn_pct,
        "ppn": ppn,
        "grand_total": subtotal + ppn,
        "tax_note": ("PPN dihitung atas subtotal pekerjaan yang volumenya sudah diisi."
                     if base["items_without_volume"] else
                     "PPN dihitung atas seluruh subtotal."),
    }


def _date_ordinal(value: str) -> int:
    """Hari sejak epoch untuk ISO YYYY-MM-DD (tanpa impor datetime berlebih)."""
    import datetime as _dt
    y, m, d = (int(p) for p in value.split("-"))
    return _dt.date(y, m, d).toordinal()


def price_freshness(master: PriceMaster, as_of: str,
                    max_age_days: int = 90) -> Dict[str, object]:
    """Periksa umur harga. Harga basi TIDAK diblokir, tetapi diperingatkan.

    RAB yang memakai harga dua tahun lalu akan salah, dan kesalahannya tidak
    terlihat dari angkanya. Modul ini menyebut entri mana yang basi, berapa
    hari umurnya, dan berapa persen dari HSP yang terpengaruh.
    """
    _date(as_of)
    if max_age_days <= 0:
        raise PriceError("max_age_days harus positif")
    now = _date_ordinal(as_of)
    stale: List[Dict[str, object]] = []
    newest = oldest = None
    for kind, store in (("material", master.materials), ("upah", master.wages),
                        ("alat", master.tools), ("angkutan", master.transports)):
        for code, item in store.items():
            age = now - _date_ordinal(item.date)
            if age < 0:
                raise PriceError(
                    f"{kind} {code}: tanggal {item.date} di masa depan "
                    f"(acuan {as_of}) — harga belum berlaku")
            if age > max_age_days:
                stale.append({"kind": kind, "code": code, "name": getattr(item, "name", code),
                              "date": item.date, "age_days": age})
            if newest is None or age < newest:
                newest = age
            if oldest is None or age > oldest:
                oldest = age
    total = sum(len(x) for x in (master.materials, master.wages,
                                 master.tools, master.transports))
    stale.sort(key=lambda r: -int(r["age_days"]))
    return {
        "as_of": as_of,
        "max_age_days": max_age_days,
        "total_entries": total,
        "stale_count": len(stale),
        "stale": stale,
        "newest_age_days": newest,
        "oldest_age_days": oldest,
        "ok": not stale,
        "message": ("Semua harga masih dalam batas umur." if not stale else
                    f"{len(stale)} dari {total} harga lebih tua dari {max_age_days} hari "
                    "— RAB tetap bisa dihitung, tetapi harganya perlu diperbarui."),
    }


def demo_master() -> PriceMaster:
    """Master data CONTOH — ditandai sintetis, bukan harga pasar."""
    src = "CONTOH SINTETIS — bukan harga pasar"
    return PriceMaster(
        materials=[
            Material("SMN", "Semen Portland", "kg", 1450.0, src, "2026-01-15"),
            Material("PSR", "Pasir beton", "m3", 285000.0, src, "2026-01-15",
                     density_kg_m3=1600.0),
            Material("KRL", "Kerikil/split", "m3", 340000.0, src, "2026-01-15",
                     density_kg_m3=1450.0),
            Material("AIR", "Air", "ltr", 25.0, src, "2026-01-15",
                     density_kg_m3=1000.0),
            Material("BSI", "Besi tulangan", "kg", 13500.0, src, "2026-01-15"),
            Material("KWT", "Kawat ikat", "kg", 22000.0, src, "2026-01-15"),
            Material("BKR", "Bekisting kayu", "m2", 95000.0, src, "2026-01-15"),
        ],
        wages=[
            Wage("MDR", "Mandor", 185000.0, src, "2026-01-15"),
            Wage("TKT", "Tukang batu", 145000.0, src, "2026-01-15"),
            Wage("TKB", "Tukang besi", 145000.0, src, "2026-01-15"),
            Wage("PKK", "Pekerja", 115000.0, src, "2026-01-15"),
        ],
        tools=[
            Tool("MXR", "Concrete mixer 0,5 m³", 95000.0, src, "2026-01-15"),
            Tool("VBR", "Vibrator beton", 55000.0, src, "2026-01-15"),
        ],
        transports=[
            Transport("DTON", "Dump truck (per ton-km)", 1850.0, 12000.0, src, "2026-01-15"),
            Transport("PICK", "Pick-up material (per ton-km)", 2600.0, 9000.0, src, "2026-01-15"),
        ],
    )


def demo_ahsp() -> List[AhspItem]:
    """Dua AHSP contoh dengan koefisien yang ditulis terbuka."""
    src = "CONTOH SINTETIS — koefisien bukan AHSP resmi"
    beton = AhspItem(
        code="AHSP-BETON-K250", name="Beton struktur K-250 (per m³)", unit="m3",
        components=[
            ResourceUse("bahan", "SMN", 352.0),
            ResourceUse("bahan", "PSR", 0.499),
            ResourceUse("bahan", "KRL", 0.776),
            ResourceUse("bahan", "AIR", 215.0),
            ResourceUse("upah", "MDR", 0.083),
            ResourceUse("upah", "TKT", 0.275),
            ResourceUse("upah", "PKK", 1.65),
            ResourceUse("alat", "MXR", 0.33),
            ResourceUse("alat", "VBR", 0.33),
        ],
        source=src, date="2026-01-15", transport_code="DTON", haul_km=12.0,
        overhead_pct=10.0, note="Koefisien contoh; AHSP resmi wajib dari Permen PUPR 8/2023.",
    )
    besi = AhspItem(
        code="AHSP-BESI", name="Pembesian (per kg)", unit="kg",
        components=[
            ResourceUse("bahan", "BSI", 1.05),
            ResourceUse("bahan", "KWT", 0.02),
            ResourceUse("upah", "MDR", 0.002),
            ResourceUse("upah", "TKB", 0.012),
            ResourceUse("upah", "PKK", 0.03),
        ],
        source=src, date="2026-01-15", transport_code="DTON", haul_km=12.0,
        overhead_pct=10.0, note="Waste besi diwakili koefisien 1,05.",
    )
    return [beton, besi]
