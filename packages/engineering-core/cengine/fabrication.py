"""Fabrikasi & perakitan: bar bending schedule (BBS) dan pemotongan bahan.

Dua hal yang benar-benar dapat dihitung dari gambar dan stok:

1. **BBS** — daftar batang tulangan dengan panjang potong nyata, bengkokan,
   panjang total, dan berat. Berat memakai kerapatan baja 7850 kg/m³.
2. **Cutting stock** — pemetaan batang yang diminta ke panjang standar yang
   tersedia, meminimalkan sisa dan jumlah batang.

Panjang potong tulangan tidak sama dengan panjang bentang: setiap bengkokan
menambah/mengurangi panjang. Modul ini memakai aturan yang dapat diperiksa:

    hook 90°  menambah   2·d  (d = diameter tulangan)
    hook 135° menambah   3·d
    hook 180° menambah   6·d  (kait penuh)
    bengkokan 90° pada tekukan: dikurangi 2·d per tekukan (bend deduction)

Nilai ini adalah pendekatan praktik yang lazim dipakai untuk estimasi. Untuk
gambar kerja final, aturan bengkokan **wajib** mengikuti SNI 2847 Bab 25 dan
persetujuan pengawas — modul ini menyatakannya terbuka, bukan menyembunyikan.

Yang TIDAK dicakup:
    * penulangan otomatis dari model struktur (butuh desain tulangan),
    * detail kait gempa sesuai Bab 18,
    * las, baut, sambungan baja,
    * urutan perakitan di lapangan.

Satuan: mm, gram (dilaporkan sebagai kg saat dirangkum).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

STEEL_DENSITY_KG_M3 = 7850.0

# Tambahan panjang untuk kait (kelipatan diameter tulangan d)
HOOK_ALLOWANCE_D = {"90": 2.0, "135": 3.0, "180": 6.0}
# Pengurangan per tekukan 90° (bend deduction)
BEND_DEDUCTION_D = 2.0


def bar_area(diameter: float) -> float:
    """Luas penampang batang tulangan (mm²)."""
    if diameter <= 0:
        raise ValueError("diameter harus > 0")
    return math.pi * diameter ** 2 / 4.0


def bar_mass_per_m(diameter: float) -> float:
    """Berat per meter (kg/m) = A · 7850 kg/m³, dengan A dalam m²."""
    A_mm2 = bar_area(diameter)
    A_m2 = A_mm2 / 1e6
    return A_m2 * STEEL_DENSITY_KG_M3


def cut_length(
    *,
    straight: float,
    hooks_start: int = 0,
    hooks_end: int = 0,
    bends: int = 0,
    diameter: float,
    hook_angle: str = "90",
) -> float:
    """Panjang potong batang tulangan (mm).

    ``straight`` adalah panjang lurus terukur pada gambar; kait dan bengkokan
    disesuaikan terhadap diameter.
    """
    if straight < 0:
        raise ValueError("panjang lurus tidak boleh negatif")
    if diameter <= 0:
        raise ValueError("diameter harus > 0")
    if hooks_start < 0 or hooks_end < 0 or bends < 0:
        raise ValueError("jumlah kait/bengkokan tidak boleh negatif")
    if hook_angle not in HOOK_ALLOWANCE_D:
        raise ValueError(f"hook_angle harus salah satu: {', '.join(HOOK_ALLOWANCE_D)}")

    add = (hooks_start + hooks_end) * HOOK_ALLOWANCE_D[hook_angle] * diameter
    sub = bends * BEND_DEDUCTION_D * diameter
    return straight + add - sub


@dataclass
class BarMark:
    """Satu baris BBS: satu tipe batang pada satu elemen."""
    mark: str
    element: str
    diameter: float
    straight_length: float
    count: int
    hooks_start: int = 0
    hooks_end: int = 0
    bends: int = 0
    hook_angle: str = "90"
    shape: str = "straight"   # "straight" | "stirrup" | "bent"

    def unit_cut_length(self) -> float:
        return cut_length(
            straight=self.straight_length,
            hooks_start=self.hooks_start,
            hooks_end=self.hooks_end,
            bends=self.bends,
            diameter=self.diameter,
            hook_angle=self.hook_angle,
        )

    def total_length_mm(self) -> float:
        return self.unit_cut_length() * self.count

    def total_mass_kg(self) -> float:
        return bar_mass_per_m(self.diameter) * self.total_length_mm() / 1000.0

    def as_dict(self) -> Dict[str, object]:
        return {
            "mark": self.mark, "element": self.element,
            "diameter": self.diameter,
            "straight_length": self.straight_length,
            "count": self.count,
            "hooks_start": self.hooks_start, "hooks_end": self.hooks_end,
            "bends": self.bends, "hook_angle": self.hook_angle,
            "shape": self.shape,
            "unit_cut_length": round(self.unit_cut_length(), 1),
            "total_length_m": round(self.total_length_mm() / 1000.0, 3),
            "mass_per_m_kg": round(bar_mass_per_m(self.diameter), 4),
            "total_mass_kg": round(self.total_mass_kg(), 3),
        }


def bbs_summary(bars: Sequence[BarMark]) -> Dict[str, object]:
    """Rangkum BBS per diameter: total panjang dan berat."""
    if not bars:
        raise ValueError("BBS kosong")

    per_dia: Dict[float, Dict[str, float]] = {}
    for b in bars:
        d = float(b.diameter)
        entry = per_dia.setdefault(d, {"bars": 0, "length_m": 0.0, "mass_kg": 0.0})
        entry["bars"] += b.count
        entry["length_m"] += b.total_length_mm() / 1000.0
        entry["mass_kg"] += b.total_mass_kg()

    total_mass = sum(v["mass_kg"] for v in per_dia.values())
    total_length = sum(v["length_m"] for v in per_dia.values())

    return {
        "bars": [b.as_dict() for b in bars],
        "by_diameter": {
            f"D{int(d)}": {
                "bars": int(v["bars"]),
                "length_m": round(v["length_m"], 3),
                "mass_kg": round(v["mass_kg"], 3),
                "waste_factor": None,
            }
            for d, v in sorted(per_dia.items())
        },
        "total_length_m": round(total_length, 3),
        "total_mass_kg": round(total_mass, 3),
        "total_mass_ton": round(total_mass / 1000.0, 4),
        "diameter_count": len(per_dia),
        "notes": [
            "Berat memakai kerapatan baja 7850 kg/m³ dan diameter nominal.",
            "Panjang potong memakai aturan kait/bengkokan yang dinyatakan di modul; "
            "gambar kerja final harus mengikuti SNI 2847 Bab 25.",
            "Susut dan tumpang-tindih sambungan belum ditambahkan.",
        ],
    }


# ---------------------------------------------------------------------------
# Cutting stock: memetakan potongan ke panjang standar
# ---------------------------------------------------------------------------
def cut_stock(
    demands: Sequence[float],
    stock_length: float,
    *,
    kerf: float = 0.0,
) -> Dict[str, object]:
    """Pemotongan satu dimensi (1D bin packing) dengan *first-fit decreasing*.

    FFD bukan solusi optimal, tetapi deterministik, cepat, dan cukup baik untuk
    batang tulangan. Hasilnya menyatakan sisa yang sebenarnya sehingga
    perencana dapat menilai apakah perlu optimasi lain.

    ``kerf`` adalah lebar mata potong yang hilang per potongan.
    """
    if stock_length <= 0:
        raise ValueError("stock_length harus > 0")
    if kerf < 0:
        raise ValueError("kerf tidak boleh negatif")
    for d in demands:
        if d <= 0:
            raise ValueError("setiap potongan harus > 0")
        if d + kerf > stock_length:
            raise ValueError(
                f"Potongan {d:g} mm tidak mungkin dari batang {stock_length:g} mm "
                f"(dengan kerf {kerf:g})")

    needs = sorted(demands, reverse=True)
    stock: List[Dict[str, object]] = []

    for need in needs:
        placed = False
        for s in stock:
            remaining = float(s["remaining"])
            need_with_kerf = need + (kerf if s["cuts"] else 0.0)
            if need_with_kerf <= remaining + 1e-9:
                s["pieces"].append(need)
                s["cuts"] += 1
                used = float(s["used"]) + need + (kerf if s["cuts"] > 1 else 0.0)
                s["used"] = used
                s["remaining"] = stock_length - used
                placed = True
                break
        if not placed:
            used = need
            stock.append({
                "pieces": [need],
                "cuts": 1,
                "used": used,
                "remaining": stock_length - used,
            })

    total_stock = stock_length * len(stock)
    total_used = sum(float(s["used"]) for s in stock)
    total_waste = total_stock - total_used
    waste_pct = (100.0 * total_waste / total_stock) if total_stock else 0.0

    return {
        "stock_length": stock_length,
        "kerf": kerf,
        "demand_count": len(demands),
        "stock_count": len(stock),
        "bars": [
            {
                "index": i + 1,
                "pieces": s["pieces"],
                "used": round(float(s["used"]), 1),
                "remaining": round(float(s["remaining"]), 1),
            }
            for i, s in enumerate(stock)
        ],
        "total_stock_length": round(total_stock, 1),
        "total_used_length": round(total_used, 1),
        "total_waste_length": round(total_waste, 1),
        "waste_percent": round(waste_pct, 2),
        "notes": [
            "First-fit decreasing: deterministik, bukan hasil optimal.",
            "Sisa potongan belum dihitung sebagai bahan yang dapat dipakai ulang.",
            "Kerf diterapkan sebagai kehilangan per potongan tambahan pada batang.",
        ],
    }


# ---------------------------------------------------------------------------
# Contoh BBS
# ---------------------------------------------------------------------------
def demo_bbs() -> List[BarMark]:
    """BBS balok 300×500 dua bentang SINTETIS.

    Sengaja memakai angka bulat sehingga dapat diperiksa tangan:
      B1  D19 panjang lurus 6000, kait 90° di kedua ujung
      B2  D19 panjang lurus 4000, satu kait 90°
      S1  sengkang D10 keliling 1600, 2 kait 90°, 4 bengkokan
    """
    return [
        BarMark("B1", "Balok 300x500", 19, 6000, 8, hooks_start=1, hooks_end=1,
                shape="straight"),
        BarMark("B2", "Balok 300x500", 19, 4000, 6, hooks_start=1, bends=0,
                shape="straight"),
        BarMark("S1", "Balok 300x500", 10, 1600, 40, hooks_start=1, hooks_end=1,
                bends=4, shape="stirrup"),
    ]
