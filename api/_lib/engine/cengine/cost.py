"""#24 Manajemen biaya (#24) — basis data harga MILIK PENGGUNA.

Aturan produk yang ditegakkan modul ini:

    Modul ini TIDAK PERNAH mengarang harga pasar.

Setiap item harga wajib menyebut ``source`` (dokumen asal: AHSP daerah, kontrak,
penawaran vendor) dan ``effective_date``. Item tanpa keduanya ditolak. Yang
dihitung modul adalah aritmetika: volume x harga, rekapitulasi, dan analisis
varians (earned value) terhadap baseline.

Istilah:
    rencana      = anggaran (budget)         -> BAC
    realisasi    = biaya aktual (actual)     -> AC
    progres fisik= persen selesai terukur    -> EV / PV

Rumus earned-value yang dipakai (standar, deterministik):
    PV (BCWS) = BAC x progres_rencana
    EV (BCWP) = BAC x progres_aktual
    CV = EV - AC            (positif = hemat)
    SV = EV - PV            (positif = lebih cepat)
    CPI = EV / AC
    SPI = EV / PV
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence

__all__ = [
    "CostError",
    "PriceItem",
    "BQLine",
    "price_book",
    "bill_of_quantities",
    "earned_value",
    "cost_forecast",
    "demo_price_book",
    "demo_bq",
]

# Urutan pembulatan uang: rupiah utuh.
_ROUND = 2


class CostError(ValueError):
    """Masukan biaya tidak sah."""


@dataclass(frozen=True)
class PriceItem:
    """Satu harga satuan dari dokumen pengguna. Tidak ada nilai bawaan."""

    code: str
    description: str
    unit: str
    unit_price: float
    source: str
    effective_date: str  # ISO YYYY-MM-DD

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise CostError("kode item harga wajib diisi")
        if not self.description.strip():
            raise CostError(f"item {self.code}: deskripsi wajib diisi")
        if not self.unit.strip():
            raise CostError(f"item {self.code}: satuan wajib diisi (m3, m2, kg, ls, ...)")
        if self.unit_price < 0:
            raise CostError(f"item {self.code}: harga satuan tidak boleh negatif")
        # Aturan inti: sumber wajib. Tanpa sumber, angka harga tidak dapat diaudit.
        if not self.source.strip():
            raise CostError(
                f"item {self.code}: 'source' wajib — harga harus berasal dari dokumen "
                "pengguna (AHSP/kontrak/penawaran), bukan dari modul ini"
            )
        if not _valid_date(self.effective_date):
            raise CostError(
                f"item {self.code}: 'effective_date' wajib berformat YYYY-MM-DD"
            )


@dataclass(frozen=True)
class BQLine:
    """Satu baris bill of quantities."""

    code: str
    description: str
    unit: str
    quantity: float
    price_code: str

    def __post_init__(self) -> None:
        if self.quantity < 0:
            raise CostError(f"baris {self.code}: volume tidak boleh negatif")


def _valid_date(value: str) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    parts = value.split("-")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return False
    y, m, d = (int(p) for p in parts)
    return 1900 <= y <= 2200 and 1 <= m <= 12 and 1 <= d <= 31


# ---------------------------------------------------------------------------
# Basis data harga
# ---------------------------------------------------------------------------
def price_book(items: Iterable[PriceItem]) -> Dict[str, object]:
    """Validasi & indeks basis data harga. Menolak kode ganda.

    Modul tidak menambahkan, menebak, atau menginterpolasi harga apa pun.
    """
    out: Dict[str, PriceItem] = {}
    for it in items:
        if not isinstance(it, PriceItem):
            raise CostError("basis data harga hanya menerima PriceItem")
        if it.code in out:
            raise CostError(f"kode harga ganda: {it.code}")
        out[it.code] = it

    if not out:
        raise CostError("basis data harga kosong")

    dates = sorted({i.effective_date for i in out.values()})
    sources = sorted({i.source for i in out.values()})
    return {
        "items": {code: _item_dict(it) for code, it in sorted(out.items())},
        "count": len(out),
        "units": sorted({i.unit for i in out.values()}),
        "sources": sources,
        "date_range": {"earliest": dates[0], "latest": dates[-1]},
        "notes": [
            "Seluruh harga berasal dari dokumen yang disebut pada 'source'.",
            "Modul tidak menyediakan maupun menebak harga pasar.",
            "Harga usang: periksa 'effective_date' sebelum dipakai untuk penawaran.",
        ],
    }


def _item_dict(it: PriceItem) -> Dict[str, object]:
    return {
        "code": it.code,
        "description": it.description,
        "unit": it.unit,
        "unit_price": it.unit_price,
        "source": it.source,
        "effective_date": it.effective_date,
    }


# ---------------------------------------------------------------------------
# Bill of quantities
# ---------------------------------------------------------------------------
def bill_of_quantities(
    lines: Sequence[BQLine],
    book: Dict[str, object],
    *,
    overhead_percent: float = 0.0,
    tax_percent: float = 0.0,
) -> Dict[str, object]:
    """Hitung BOQ: volume x harga satuan, lalu overhead dan pajak.

    ``overhead_percent`` dan ``tax_percent`` adalah masukan pengguna; modul
    tidak menetapkan nilai bawaan selain nol.
    """
    if not lines:
        raise CostError("BOQ kosong")
    if overhead_percent < 0 or tax_percent < 0:
        raise CostError("persentase overhead/pajak tidak boleh negatif")

    prices: Dict[str, Dict[str, object]] = book["items"]  # type: ignore[assignment]

    rows: List[Dict[str, object]] = []
    missing: List[str] = []
    subtotal = 0.0
    by_unit: Dict[str, float] = {}

    for ln in lines:
        price = prices.get(ln.price_code)
        if price is None:
            missing.append(ln.price_code)
            continue
        amount = round(ln.quantity * float(price["unit_price"]), _ROUND)
        subtotal += amount
        by_unit[ln.unit] = by_unit.get(ln.unit, 0.0) + amount
        rows.append({
            "code": ln.code,
            "description": ln.description or str(price["description"]),
            "unit": ln.unit,
            "quantity": ln.quantity,
            "price_code": ln.price_code,
            "unit_price": price["unit_price"],
            "amount": amount,
            "source": price["source"],
            "effective_date": price["effective_date"],
        })

    if missing:
        # Gagal keras: baris tanpa harga tidak boleh dianggap nol.
        raise CostError(
            "harga tidak ditemukan untuk kode: " + ", ".join(sorted(set(missing)))
            + " — modul tidak mengisi harga sendiri"
        )

    overhead = round(subtotal * overhead_percent / 100.0, _ROUND)
    before_tax = subtotal + overhead
    tax = round(before_tax * tax_percent / 100.0, _ROUND)

    return {
        "rows": rows,
        "line_count": len(rows),
        "subtotal": round(subtotal, _ROUND),
        "overhead_percent": overhead_percent,
        "overhead": overhead,
        "before_tax": round(before_tax, _ROUND),
        "tax_percent": tax_percent,
        "tax": tax,
        "total": round(before_tax + tax, _ROUND),
        "by_unit": {k: round(v, _ROUND) for k, v in sorted(by_unit.items())},
        "notes": [
            "Aritmetika volume x harga satuan; tidak ada harga yang dikarang modul.",
            "Setiap baris membawa 'source' dan 'effective_date' untuk audit.",
        ],
    }


# ---------------------------------------------------------------------------
# Earned value
# ---------------------------------------------------------------------------
def earned_value(
    *,
    bac: float,
    planned_progress: float,
    actual_progress: float,
    actual_cost: float,
) -> Dict[str, object]:
    """Analisis varians (earned value) terhadap baseline anggaran.

    Progres dalam **persen** 0..100.
    """
    if bac <= 0:
        raise CostError("BAC (anggaran total) harus > 0")
    for name, v in (("planned_progress", planned_progress),
                    ("actual_progress", actual_progress)):
        if not 0.0 <= v <= 100.0:
            raise CostError(f"{name} harus dalam persen 0..100, diterima {v}")
    if actual_cost < 0:
        raise CostError("biaya aktual tidak boleh negatif")

    pv = round(bac * planned_progress / 100.0, _ROUND)
    ev = round(bac * actual_progress / 100.0, _ROUND)
    cv = round(ev - actual_cost, _ROUND)
    sv = round(ev - pv, _ROUND)

    cpi = round(ev / actual_cost, 4) if actual_cost > 0 else None
    spi = round(ev / pv, 4) if pv > 0 else None

    if cpi is None:
        cost_status = "belum ada biaya aktual"
    elif cpi > 1.0:
        cost_status = "hemat terhadap anggaran"
    elif cpi == 1.0:
        cost_status = "sesuai anggaran"
    else:
        cost_status = "melebihi anggaran"

    if spi is None:
        schedule_status = "belum ada rencana progres"
    elif spi > 1.0:
        schedule_status = "lebih cepat dari rencana"
    elif spi == 1.0:
        schedule_status = "sesuai rencana"
    else:
        schedule_status = "terlambat dari rencana"

    return {
        "bac": round(bac, _ROUND),
        "pv": pv,
        "ev": ev,
        "ac": round(actual_cost, _ROUND),
        "cv": cv,
        "sv": sv,
        "cpi": cpi,
        "spi": spi,
        "cost_status": cost_status,
        "schedule_status": schedule_status,
        "notes": [
            "PV = BAC x progres rencana; EV = BAC x progres aktual.",
            "CPI & SPI bernilai null bila pembagi nol — bukan dianggap 1.",
            "Progres fisik adalah masukan pengukuran, bukan taksiran modul.",
        ],
    }


def cost_forecast(*, bac: float, actual_cost: float, actual_progress: float) -> Dict[str, object]:
    """Prakiraan biaya akhir (EAC) dengan indeks CPI berjalan.

    EAC = BAC / CPI = AC / progres_aktual. Dua bentuk setara secara aljabar.
    """
    if bac <= 0:
        raise CostError("BAC harus > 0")
    if not 0.0 < actual_progress <= 100.0:
        raise CostError("progres aktual harus > 0 dan <= 100 untuk memprakirakan biaya akhir")

    ev = bac * actual_progress / 100.0
    eac = round(bac * bac / ev, _ROUND) if ev > 0 else None
    etc = round(eac - actual_cost, _ROUND) if eac is not None else None
    vac = round(bac - eac, _ROUND) if eac is not None else None

    return {
        "bac": round(bac, _ROUND),
        "ev": round(ev, _ROUND),
        "ac": round(actual_cost, _ROUND),
        "eac": eac,
        "etc": etc,
        "vac": vac,
        "overrun": vac is not None and vac < 0,
        "notes": [
            "EAC memakai asumsi efisiensi biaya berlanjut seperti CPI saat ini.",
            "Prakiraan, bukan jaminan; asumsi dinyatakan terbuka.",
        ],
    }


# ---------------------------------------------------------------------------
# Demo sintetis yang DITANDAI sebagai contoh
# ---------------------------------------------------------------------------
def demo_price_book() -> List[PriceItem]:
    """Contoh harga **sintetis** untuk demonstrasi alur, bukan harga pasar."""
    return [
        PriceItem("A.01", "Galian tanah biasa", "m3", 85000,
                  "CONTOH SINTETIS — bukan harga pasar", "2026-01-01"),
        PriceItem("A.02", "Beton mutu fc' 25 MPa", "m3", 1150000,
                  "CONTOH SINTETIS — bukan harga pasar", "2026-01-01"),
        PriceItem("A.03", "Bekisting balok & pelat", "m2", 185000,
                  "CONTOH SINTETIS — bukan harga pasar", "2026-01-01"),
        PriceItem("A.04", "Baja tulangan polos/polos ulir", "kg", 14500,
                  "CONTOH SINTETIS — bukan harga pasar", "2026-01-01"),
        PriceItem("A.05", "Pasangan dinding bata ringan", "m2", 165000,
                  "CONTOH SINTETIS — bukan harga pasar", "2026-01-01"),
    ]


def demo_bq() -> List[BQLine]:
    return [
        BQLine("1.1", "Galian pondasi", "m3", 48.0, "A.01"),
        BQLine("1.2", "Beton struktur", "m3", 62.5, "A.02"),
        BQLine("1.3", "Bekisting", "m2", 310.0, "A.03"),
        BQLine("1.4", "Pembesian", "kg", 5400.0, "A.04"),
        BQLine("1.5", "Dinding", "m2", 420.0, "A.05"),
    ]
