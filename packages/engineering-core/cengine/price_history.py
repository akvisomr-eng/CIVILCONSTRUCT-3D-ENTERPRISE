"""Master data harga BER-VERSI — riwayat perubahan yang dapat diaudit.

Masalah yang dijawab modul ini: RAB yang dihitung enam bulan lalu memakai
harga yang berbeda dari hari ini. Tanpa riwayat, pertanyaan "kenapa RAB ini
Rp 1,4 M padahal sekarang Rp 1,6 M" tidak punya jawaban.

Model:

    versi 1  { harga A = 1.450 }
    versi 2  { harga A = 1.520 }   <- perubahan dicatat sebagai diff
    ...

Aturan:
    * Versi bernomor naik dan TIDAK PERNAH ditimpa.
    * Setiap versi menyimpan snapshot penuh (bisa dibaca tanpa memutar ulang
      semua diff) DAN diff terhadap versi sebelumnya (untuk cepat dibaca).
    * Menghapus entri harga juga terlihat sebagai perubahan (``removed``).
    * Perubahan yang tidak mengubah apa pun ditolak — versi kosong bukan
      riwayat, ia hanya derau.

Modul ini murni (tanpa I/O). Penyimpanan ada di lapisan ``store``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .ahsp import PriceError, PriceMaster

__all__ = [
    "VersionError",
    "Change",
    "diff_masters",
    "PriceVersion",
    "next_version",
    "summarize_history",
]


class VersionError(ValueError):
    """Operasi versi tidak sah."""


@dataclass(frozen=True)
class Change:
    kind: str            # ditambah | diubah | dihapus
    entity: str          # material | upah | alat | angkutan
    code: str
    field: str
    before: Any = None
    after: Any = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind, "entity": self.entity, "code": self.code,
            "field": self.field, "before": self.before, "after": self.after,
        }


# Field yang dibandingkan per jenis entri. `source`/`date` ikut dibandingkan:
# harga yang sama tetapi sumbernya dicabut tetap perubahan yang berarti.
_FIELDS = {
    "material": ("name", "unit", "unit_price", "source", "date",
                 "density_kg_m3", "loss_pct"),
    "upah": ("name", "daily_rate", "source", "date"),
    "alat": ("name", "hourly_rate", "source", "date"),
    "angkutan": ("name", "rate_ton_km", "load_unload_per_ton", "source", "date"),
}

_STORES = {
    "material": "materials", "upah": "wages",
    "alat": "tools", "angkutan": "transports",
}


def _as_maps(master: PriceMaster) -> Dict[str, Dict[str, Any]]:
    return {
        "material": {c: m.as_dict() for c, m in master.materials.items()},
        "upah": {c: w.as_dict() for c, w in master.wages.items()},
        "alat": {c: t.as_dict() for c, t in master.tools.items()},
        "angkutan": {c: t.as_dict() for c, t in master.transports.items()},
    }


def diff_masters(before: Optional[PriceMaster], after: PriceMaster) -> List[Change]:
    """Daftar perubahan dari `before` ke `after`. `before` None = versi pertama."""
    now = _as_maps(after)
    if before is None:
        return [
            Change("ditambah", entity, code, "entri")
            for entity, store in now.items() for code in store
        ]

    old = _as_maps(before)
    out: List[Change] = []
    for entity, store_after in now.items():
        store_before = old.get(entity, {})
        for code, row in store_after.items():
            if code not in store_before:
                out.append(Change("ditambah", entity, code, "entri"))
                continue
            prev = store_before[code]
            for fname in _FIELDS[entity]:
                a, b = prev.get(fname), row.get(fname)
                if a != b:
                    out.append(Change("diubah", entity, code, fname, a, b))
        for code in store_before:
            if code not in store_after:
                out.append(Change("dihapus", entity, code, "entri"))
    # urutan stabil agar diff bisa dibandingkan antar pemanggilan
    out.sort(key=lambda c: (c.entity, c.code, c.kind, c.field))
    return out


@dataclass
class PriceVersion:
    """Satu versi master data.

    `changes` dihitung OTOMATIS bila tidak diberikan. Sebelumnya perubahan
    hanya diisi lewat `next_version`, sehingga versi pertama yang dibuat
    langsung (mis. dari penyimpanan) punya `changes: []` — ringkasan lalu
    melaporkan "0 perubahan" padahal seluruh entri baru ditambahkan. Riwayat
    harga yang diam-diam kosong lebih buruk daripada tidak ada riwayat.
    """

    version: int
    created_at: str
    created_by: str
    note: str
    master: PriceMaster
    changes: Optional[List[Change]] = None
    previous: Optional[PriceMaster] = None

    def __post_init__(self) -> None:
        if self.version < 1:
            raise VersionError("nomor versi harus >= 1")
        if not self.created_by.strip():
            raise VersionError("versi harus menyebut pembuatnya")
        if self.changes is None:
            self.changes = diff_masters(self.previous, self.master)

    def as_dict(self, include_master: bool = False) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "version": self.version, "created_at": self.created_at,
            "created_by": self.created_by, "note": self.note,
            "counts": self.master.as_dict()["counts"],
            "changes": [c.as_dict() for c in self.changes],
            "change_count": len(self.changes),
        }
        if include_master:
            d["master"] = self.master.as_dict()
        return d


def next_version(history: Sequence[PriceVersion], master: PriceMaster,
                 created_by: str, created_at: str, note: str = "") -> PriceVersion:
    """Buat versi berikutnya, menolak versi tanpa perubahan."""
    if not history:
        return PriceVersion(1, created_at, created_by, note or "versi awal",
                            master, diff_masters(None, master))
    last = max(history, key=lambda v: v.version)
    changes = diff_masters(last.master, master)
    if not changes:
        raise VersionError(
            f"tidak ada perubahan dibanding versi {last.version} — "
            "versi kosong tidak dicatat")
    return PriceVersion(last.version + 1, created_at, created_by,
                        note or f"perubahan dari versi {last.version}",
                        master, changes)


def summarize_history(history: Sequence[PriceVersion]) -> Dict[str, Any]:
    """Ringkasan riwayat: jumlah versi, rentang tanggal, perubahan termahal."""
    if not history:
        return {"versions": 0, "latest": None, "message": "belum ada versi tersimpan"}
    ordered = sorted(history, key=lambda v: v.version)
    latest = ordered[-1]
    # perubahan harga terbesar (hanya field harga yang relevan)
    price_fields = {"unit_price", "daily_rate", "hourly_rate",
                    "rate_ton_km", "load_unload_per_ton"}
    biggest = None
    biggest_delta = 0.0
    for v in ordered:
        for c in v.changes:
            if c.field in price_fields and isinstance(c.before, (int, float)) \
                    and isinstance(c.after, (int, float)):
                delta = float(c.after) - float(c.before)
                if abs(delta) > abs(biggest_delta):
                    biggest_delta, biggest = delta, (v.version, c)
    return {
        "versions": len(ordered),
        "latest": latest.as_dict(),
        "first_at": ordered[0].created_at,
        "last_at": latest.created_at,
        "total_changes": sum(len(v.changes) for v in ordered),
        "biggest_price_change": None if biggest is None else {
            "version": biggest[0],
            "entity": biggest[1].entity,
            "code": biggest[1].code,
            "field": biggest[1].field,
            "before": biggest[1].before,
            "after": biggest[1].after,
            "delta": biggest_delta,
        },
        "message": (f"{len(ordered)} versi, {sum(len(v.changes) for v in ordered)} "
                    "perubahan tercatat"),
    }
