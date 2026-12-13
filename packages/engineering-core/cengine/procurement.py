"""#30b Pengadaan (procurement) — paket, vendor, PO, penerimaan, termin.

Aturan produk yang ditegakkan modul ini, sama dengan ``cost.py``:

    Modul ini TIDAK PERNAH mengarang harga penawaran, vendor, atau tanggal.
    Setiap angka masuk dari dokumen pengguna.

Yang dihitung modul hanyalah aritmetika pengadaan yang dapat diaudit:

* **Perbandingan penawaran** — harga terendah per item, asalkan penawaran
  memenuhi syarat (vendor terdaftar, tanggal tidak kedaluwarsa, jumlah
  sanggup). Penawaran yang lebih murah tetapi tidak sanggup BUKAN pemenang.
* **Purchase Order (PO)** — qty x harga pemenang, plus pajak.
* **Penerimaan barang** — qty diterima vs dipesan; kekurangan/kelebihan
  dilaporkan apa adanya, tidak dibulatkan menjadi "selesai".
* **Termin pembayaran** — nilai tiap termin, dan sisa yang belum tertagih.
* **Arus kas pengadaan** — komitmen (PO) dan realisasi (penerimaan) per periode.

Istilah:
    komitmen   = nilai PO yang sudah diterbitkan
    realisasi  = nilai barang yang benar-benar diterima
    sisa       = komitmen - realisasi  (masih menjadi kewajiban vendor)

Batas yang disengaja: modul TIDAK menilai kualitas vendor, TIDAK memberi skor
preferensi, dan TIDAK menyimpulkan vendor "terbaik". Ia hanya menyaring yang
tidak memenuhi syarat dan memilih harga terendah di antara yang memenuhi.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

__all__ = [
    "ProcurementError",
    "Vendor",
    "Offer",
    "PoLine",
    "Receipt",
    "Term",
    "evaluate_offers",
    "build_po",
    "reconcile_receipt",
    "payment_schedule",
    "cashflow",
]

_ROUND = 2


class ProcurementError(ValueError):
    """Masukan pengadaan tidak sah."""


@dataclass(frozen=True)
class Vendor:
    """Vendor terdaftar. Tidak ada daftar bawaan — pengguna mengisi."""

    id: str
    name: str
    source: str = ""          # dokumen asal: kontrak, SPV, undangan tender
    registered: str = ""      # ISO tanggal pendaftaran/verifikasi


@dataclass(frozen=True)
class Offer:
    """Penawaran satu item dari satu vendor."""

    vendor_id: str
    item_code: str
    unit_price: float
    quantity: float
    valid_until: str = ""     # ISO; kosong = tidak dibatasi (ditolak evaluasi)
    lead_time_days: int = 0
    note: str = ""


@dataclass(frozen=True)
class PoLine:
    item_code: str
    description: str
    unit: str
    quantity: float
    unit_price: float
    vendor_id: str


@dataclass(frozen=True)
class Receipt:
    """Penerimaan barang atas satu baris PO."""

    item_code: str
    vendor_id: str
    quantity: float
    received_date: str = ""   # ISO
    note: str = ""


@dataclass(frozen=True)
class Term:
    """Satu termin pembayaran."""

    name: str
    percent: float            # 0..100
    due_days: int = 0         # hari setelah baseline


def _iso(d: str) -> str:
    """Normalisasi tanggal ISO; TOLAK bentuk lain, termasuk DD-MM-YYYY.

    Pemeriksaan "tiga bagian angka" saja tidak cukup: ``12-12-2026`` juga tiga
    bagian dan semuanya angka, padahal ia dibaca sebagai 12 Desember 2026 di
    Indonesia dan 12 Desember di AS — dua tafsir. Karena urutan tanggal
    menentukan kedaluwarsa penawaran, bentuk yang ambigu harus ditolak, bukan
    ditebak. Bulan dan hari juga diperiksa rentangnya.
    """
    if not d:
        return ""
    s = str(d).strip()[:10]
    bagian = s.split("-")
    if len(bagian) != 3 or not all(p.isdigit() for p in bagian):
        raise ProcurementError(f"tanggal tidak sah: {d!r} (pakai YYYY-MM-DD)")
    tahun, bulan, hari = bagian
    if len(tahun) != 4:
        raise ProcurementError(
            f"tanggal ambigu: {d!r} — tahun harus 4 digit di depan (YYYY-MM-DD)")
    b, h = int(bulan), int(hari)
    if not (1 <= b <= 12) or not (1 <= h <= 31):
        raise ProcurementError(f"tanggal di luar rentang: {d!r}")
    return s


def _num(v: object, nama: str) -> float:
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ProcurementError(f"{nama} harus angka, diterima {v!r}")
    if x != x or x in (float("inf"), float("-inf")):
        raise ProcurementError(f"{nama} bukan angka hingga: {v!r}")
    return x


def evaluate_offers(
    vendors: Sequence[Vendor],
    offers: Sequence[Offer],
    *,
    as_of: str,
    required: Optional[Dict[str, float]] = None,
) -> Dict[str, object]:
    """Pilih pemenang per item: harga terendah di antara yang MEMENUHI SYARAT.

    Penyaringan (ditolak, dengan alasan yang dicatat):

    * vendor tidak terdaftar;
    * penawaran kedaluwarsa (``valid_until`` < ``as_of``) atau tanpa tanggal;
    * qty penawaran < kebutuhan (bila ``required`` diisi).

    Penawaran yang ditolak TIDAK diperbandingkan harganya — inilah bedanya
    "murah" dengan "murah dan sah".
    """
    as_of_s = _iso(as_of)
    if not as_of_s:
        raise ProcurementError("as_of wajib diisi (YYYY-MM-DD)")

    vendor_map = {v.id: v for v in vendors}
    rejected: List[Dict[str, object]] = []
    sah: List[Offer] = []

    for o in offers:
        alasan = ""
        v = vendor_map.get(o.vendor_id)
        if v is None:
            alasan = "vendor tidak terdaftar"
        elif not v.registered:
            alasan = "vendor belum diverifikasi (registered kosong)"
        elif not o.valid_until:
            alasan = "penawaran tanpa tanggal berlaku"
        elif _iso(o.valid_until) < as_of_s:
            alasan = f"penawaran kedaluwarsa ({_iso(o.valid_until)} < {as_of_s})"
        elif required is not None:
            butuh = required.get(o.item_code)
            if butuh is not None and _num(o.quantity, "quantity") < _num(butuh, "required"):
                alasan = (f"qty penawaran {o.quantity} kurang dari kebutuhan {butuh}")

        if alasan:
            rejected.append({
                "vendor_id": o.vendor_id,
                "item_code": o.item_code,
                "unit_price": _num(o.unit_price, "unit_price"),
                "reason": alasan,
            })
        else:
            sah.append(o)

    # Pemenang per item = harga terendah di antara yang sah.
    per_item: Dict[str, Dict[str, object]] = {}
    for o in sah:
        harga = _num(o.unit_price, "unit_price")
        if harga <= 0:
            rejected.append({
                "vendor_id": o.vendor_id, "item_code": o.item_code,
                "unit_price": harga, "reason": "harga satuan harus > 0",
            })
            continue
        kini = per_item.get(o.item_code)
        if kini is None or harga < float(kini["unit_price"]):
            per_item[o.item_code] = {
                "vendor_id": o.vendor_id,
                "vendor_name": vendor_map[o.vendor_id].name,
                "unit_price": round(harga, _ROUND),
                "quantity": round(_num(o.quantity, "quantity"), 3),
                "lead_time_days": int(o.lead_time_days),
            }

    # Item yang sah tetapi tidak punya pemenang = tidak ada penawaran sah.
    tanpa_pemenang = sorted({
        o.item_code for o in offers
        if o.item_code not in per_item
    })

    return {
        "as_of": as_of_s,
        "evaluated": len(offers),
        "accepted": len(sah),
        "rejected": rejected,
        "rejected_count": len(rejected),
        "winners": per_item,
        "items_without_valid_offer": tanpa_pemenang,
        "rule": ("Pemenang = harga terendah di antara penawaran yang memenuhi syarat. "
                 "Penawaran murah yang tidak memenuhi syarat tidak pernah menang."),
    }


def build_po(
    lines: Sequence[PoLine],
    *,
    tax_percent: float = 0.0,
    overhead_percent: float = 0.0,
) -> Dict[str, object]:
    """Susun PO dari baris pemenang. Aritmetika saja, tanpa pembulatan tersembunyi."""
    if not lines:
        raise ProcurementError("PO kosong: tidak ada baris pemenang")

    rows: List[Dict[str, object]] = []
    subtotal = 0.0
    per_vendor: Dict[str, float] = {}
    for ln in lines:
        qty = _num(ln.quantity, "quantity")
        harga = _num(ln.unit_price, "unit_price")
        if qty <= 0:
            raise ProcurementError(f"qty harus > 0 untuk {ln.item_code}")
        if harga <= 0:
            raise ProcurementError(f"harga harus > 0 untuk {ln.item_code}")
        jumlah = round(qty * harga, _ROUND)
        subtotal += jumlah
        per_vendor[ln.vendor_id] = per_vendor.get(ln.vendor_id, 0.0) + jumlah
        rows.append({
            "item_code": ln.item_code, "description": ln.description,
            "unit": ln.unit, "quantity": round(qty, 3),
            "unit_price": round(harga, _ROUND), "amount": jumlah,
            "vendor_id": ln.vendor_id,
        })

    overhead = round(subtotal * _num(overhead_percent, "overhead_percent") / 100.0, _ROUND)
    before_tax = round(subtotal + overhead, _ROUND)
    tax = round(before_tax * _num(tax_percent, "tax_percent") / 100.0, _ROUND)
    total = round(before_tax + tax, _ROUND)

    return {
        "rows": rows,
        "line_count": len(rows),
        "subtotal": round(subtotal, _ROUND),
        "overhead_percent": round(overhead_percent, 4),
        "overhead": overhead,
        "before_tax": before_tax,
        "tax_percent": round(tax_percent, 4),
        "tax": tax,
        "total": total,
        "per_vendor": {k: round(v, _ROUND) for k, v in sorted(per_vendor.items())},
        "notes": ["PO adalah komitmen, bukan realisasi. Realisasi muncul saat barang diterima."],
    }


def reconcile_receipt(
    po_lines: Sequence[PoLine],
    receipts: Sequence[Receipt],
) -> Dict[str, object]:
    """Penerimaan vs pesanan. Kekurangan dilaporkan, tidak dianggap selesai."""
    if not po_lines:
        raise ProcurementError("PO kosong: tidak ada yang dapat direkonsiliasi")

    pesan: Dict[Tuple[str, str], float] = {}
    harga: Dict[Tuple[str, str], float] = {}
    for ln in po_lines:
        kunci = (ln.item_code, ln.vendor_id)
        pesan[kunci] = pesan.get(kunci, 0.0) + _num(ln.quantity, "quantity")
        harga[kunci] = _num(ln.unit_price, "unit_price")

    terima: Dict[Tuple[str, str], float] = {}
    for r in receipts:
        kunci = (r.item_code, r.vendor_id)
        if kunci not in pesan:
            raise ProcurementError(
                f"penerimaan untuk {r.item_code} dari {r.vendor_id} tidak ada di PO")
        terima[kunci] = terima.get(kunci, 0.0) + _num(r.quantity, "quantity")

    rows: List[Dict[str, object]] = []
    total_pesan = 0.0
    total_terima = 0.0
    kurang = 0
    lebih = 0
    for kunci in sorted(pesan):
        item, vendor = kunci
        q_pesan = pesan[kunci]
        q_terima = terima.get(kunci, 0.0)
        selisih = round(q_terima - q_pesan, 3)
        nilai_terima = round(q_terima * harga[kunci], _ROUND)
        total_pesan += q_pesan * harga[kunci]
        total_terima += nilai_terima
        if selisih < 0:
            kurang += 1
        elif selisih > 0:
            lebih += 1
        rows.append({
            "item_code": item, "vendor_id": vendor,
            "ordered": round(q_pesan, 3), "received": round(q_terima, 3),
            "variance": selisih,
            "status": ("lengkap" if selisih == 0 else
                       "kurang" if selisih < 0 else "lebih"),
            "value_received": nilai_terima,
        })

    sisa = round(total_pesan - total_terima, _ROUND)
    return {
        "rows": rows,
        "committed": round(total_pesan, _ROUND),
        "received_value": round(total_terima, _ROUND),
        "outstanding": sisa,
        "short_lines": kurang,
        "over_lines": lebih,
        "complete": kurang == 0 and lebih == 0,
        "notes": [] if sisa == 0 else [
            "Ada penerimaan yang belum lengkap; PO tidak boleh ditutup sebelum sisa jelas."],
    }


def payment_schedule(total: float, terms: Sequence[Term]) -> Dict[str, object]:
    """Nilai tiap termin dari total PO. Jumlah termin harus 100%."""
    total_f = _num(total, "total")
    if total_f <= 0:
        raise ProcurementError("total PO harus > 0")
    if not terms:
        raise ProcurementError("tidak ada termin pembayaran")

    jumlah_persen = sum(_num(t.percent, "percent") for t in terms)
    if abs(jumlah_persen - 100.0) > 1e-9:
        raise ProcurementError(
            f"jumlah termin {jumlah_persen:g}% — harus tepat 100%")

    rows: List[Dict[str, object]] = []
    akumulasi = 0.0
    for t in terms:
        pct = _num(t.percent, "percent")
        if pct < 0:
            raise ProcurementError(f"termin {t.name}: persen tidak boleh negatif")
        nilai = round(total_f * pct / 100.0, _ROUND)
        akumulasi = round(akumulasi + nilai, _ROUND)
        rows.append({
            "name": t.name, "percent": round(pct, 4), "amount": nilai,
            "due_days": int(t.due_days),
            "cumulative": akumulasi,
        })

    return {
        "total": round(total_f, _ROUND),
        "terms": rows,
        "term_count": len(rows),
        "scheduled": akumulasi,
        # Selisih pembulatan rupiah tidak boleh hilang diam-diam.
        "rounding_residual": round(total_f - akumulasi, _ROUND),
    }


def cashflow(
    po_total: float,
    receipts: Sequence[Tuple[str, float]],
    *,
    as_of: str,
) -> Dict[str, object]:
    """Arus kas pengadaan: komitmen vs realisasi per tanggal penerimaan.

    ``receipts`` = daftar (tanggal ISO, nilai rupiah). Periode = bulan.
    """
    as_of_s = _iso(as_of)
    if not as_of_s:
        raise ProcurementError("as_of wajib diisi (YYYY-MM-DD)")
    total_f = _num(po_total, "po_total")
    if total_f < 0:
        raise ProcurementError("po_total tidak boleh negatif")

    per_bulan: Dict[str, float] = {}
    realisasi = 0.0
    for tgl, nilai in receipts:
        d = _iso(tgl)
        if not d:
            raise ProcurementError("tanggal penerimaan wajib diisi")
        if d > as_of_s:
            raise ProcurementError(
                f"penerimaan {d} melewati as_of {as_of_s} — bukan realisasi")
        v = _num(nilai, "nilai penerimaan")
        per_bulan[d[:7]] = round(per_bulan.get(d[:7], 0.0) + v, _ROUND)
        realisasi += v

    realisasi_r = round(realisasi, _ROUND)
    return {
        "po_total": round(total_f, _ROUND),
        "realized": realisasi_r,
        "outstanding": round(total_f - realisasi_r, _ROUND),
        "by_month": dict(sorted(per_bulan.items())),
        "months": len(per_bulan),
        "as_of": as_of_s,
        "notes": ([] if realisasi_r <= total_f else [
            "Realisasi melebihi nilai PO — periksa penerimaan ganda atau harga."]),
    }
