"""#20 Digital twin — bagian yang dapat dihitung tanpa sensor.

Digital twin sejati memerlukan aliran data sensor yang berkelanjutan. Modul ini
**tidak** berpura-pura memilikinya. Yang benar-benar dapat dihitung dari data
yang ada:

1. **Banding as-built vs desain** — deviasi posisi/ketinggian/dimensi elemen
   hasil survei terhadap model BIM.
2. **Ambang batas & alarm** — evaluasi pembacaan sensor terhadap ambang yang
   ditetapkan pengguna (masukan berupa deret angka; modul tidak menyediakan
   sensor).
3. **Rekomendasi pemantauan** — dari deviasi terukur, dengan skala prioritas.

Semua status di sini bersifat **informasional**: tidak ada pernyataan bahwa
struktur aman.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = [
    "TwinError",
    "SurveyPoint",
    "ThresholdRule",
    "compare_as_built",
    "evaluate_readings",
    "monitoring_plan",
    "demo_as_built",
]

# Tingkat deviasi (mm). Dinyatakan terbuka sebagai kebijakan modul, dapat
# diganti pengguna lewat parameter ``tolerance``/``warning_factor``.
_SEVERITY = ("sesuai", "perhatian", "menyimpang")


class TwinError(ValueError):
    """Masukan digital twin tidak sah."""


@dataclass(frozen=True)
class SurveyPoint:
    """Satu titik survei: posisi rancangan vs posisi terukur (as-built)."""

    element_id: str
    design: Tuple[float, float, float]
    as_built: Tuple[float, float, float]
    point_label: str = ""

    def __post_init__(self) -> None:
        if not self.element_id.strip():
            raise TwinError("element_id wajib diisi")
        for name, v in (("design", self.design), ("as_built", self.as_built)):
            if len(v) != 3:
                raise TwinError(f"{name} harus berisi 3 koordinat (x, y, z)")
            if not all(isinstance(c, (int, float)) for c in v):
                raise TwinError(f"{name} harus berisi angka")

    def deviation(self) -> Dict[str, float]:
        d = [float(a) - float(b) for a, b in zip(self.as_built, self.design)]
        planar = (d[0] ** 2 + d[1] ** 2) ** 0.5
        total = (planar ** 2 + d[2] ** 2) ** 0.5
        return {
            "dx": round(d[0], 2),
            "dy": round(d[1], 2),
            "dz": round(d[2], 2),
            "planar": round(planar, 2),
            "total": round(total, 2),
        }


@dataclass(frozen=True)
class ThresholdRule:
    """Ambang batas untuk satu kanal sensor. Pengguna yang menetapkan."""

    channel: str
    unit: str
    warning: float
    alarm: float
    direction: str = "above"  # "above" atau "below"

    def __post_init__(self) -> None:
        if not self.channel.strip():
            raise TwinError("channel wajib diisi")
        if not self.unit.strip():
            raise TwinError(f"kanal {self.channel}: satuan wajib diisi")
        if self.direction not in ("above", "below"):
            raise TwinError(f"kanal {self.channel}: direction harus 'above' atau 'below'")
        if self.direction == "above" and not self.alarm >= self.warning:
            raise TwinError(f"kanal {self.channel}: alarm harus >= warning untuk arah 'above'")
        if self.direction == "below" and not self.alarm <= self.warning:
            raise TwinError(f"kanal {self.channel}: alarm harus <= warning untuk arah 'below'")


# ---------------------------------------------------------------------------
# 1. As-built vs desain
# ---------------------------------------------------------------------------
def compare_as_built(
    points: Sequence[SurveyPoint],
    *,
    tolerance: float = 10.0,
    warning_factor: float = 0.5,
) -> Dict[str, object]:
    """Bandingkan as-built terhadap desain.

    ``tolerance`` (mm) adalah batas penyimpangan yang masih "sesuai".
    ``warning_factor`` menentukan batas "perhatian" = tolerance x faktor.
    Keduanya masukan pengguna; nilai bawaan dinyatakan terbuka.
    """
    if not points:
        raise TwinError("daftar titik survei kosong")
    if tolerance <= 0:
        raise TwinError("toleransi harus > 0")
    if not 0.0 < warning_factor < 1.0:
        raise TwinError("warning_factor harus dalam (0, 1)")

    warn_limit = tolerance * warning_factor
    rows: List[Dict[str, object]] = []
    counts = {s: 0 for s in _SEVERITY}

    for p in points:
        dev = p.deviation()
        total = dev["total"]
        if total <= warn_limit:
            sev = "sesuai"
        elif total <= tolerance:
            sev = "perhatian"
        else:
            sev = "menyimpang"
        counts[sev] += 1
        rows.append({
            "element_id": p.element_id,
            "point": p.point_label or p.element_id,
            "deviation_mm": dev,
            "severity": sev,
        })

    worst = max(rows, key=lambda r: r["deviation_mm"]["total"])  # type: ignore[index]
    by_element: Dict[str, float] = {}
    for r in rows:
        eid = str(r["element_id"])
        t = float(r["deviation_mm"]["total"])  # type: ignore[index]
        by_element[eid] = max(by_element.get(eid, 0.0), t)

    return {
        "points": rows,
        "count": len(rows),
        "by_severity": counts,
        "worst": worst,
        "max_deviation_mm": round(max(by_element.values()), 2),
        "by_element": {k: round(v, 2) for k, v in sorted(by_element.items())},
        "criteria": {
            "tolerance_mm": tolerance,
            "warning_at_mm": round(warn_limit, 2),
            "source": "masukan pengguna; nilai bawaan adalah kebijakan modul",
        },
        "notes": [
            "Deviasi dihitung dari titik survei yang diberikan pengguna.",
            "Status 'sesuai' berarti cocok dengan toleransi, BUKAN pernyataan aman.",
            "Modul tidak menyediakan data survei; tidak ada data live yang terhubung.",
        ],
    }


# ---------------------------------------------------------------------------
# 2. Evaluasi ambang sensor
# ---------------------------------------------------------------------------
def evaluate_readings(
    readings: Dict[str, Sequence[float]],
    rules: Sequence[ThresholdRule],
) -> Dict[str, object]:
    """Evaluasi deret pembacaan terhadap ambang yang ditetapkan pengguna.

    ``readings`` adalah masukan (mis. dari logger pengguna). Modul tidak
    menghubungi perangkat apa pun.
    """
    if not rules:
        raise TwinError("aturan ambang kosong")
    if not readings:
        raise TwinError("pembacaan kosong")

    rule_map = {r.channel: r for r in rules}
    if len(rule_map) != len(rules):
        raise TwinError("channel ganda pada aturan ambang")

    channels: List[Dict[str, object]] = []
    total_alarm = 0
    total_warning = 0
    unmonitored = sorted(set(readings) - set(rule_map))

    for channel, values in sorted(readings.items()):
        rule = rule_map.get(channel)
        if rule is None:
            continue
        vals = [float(v) for v in values]
        if not vals:
            continue
        alarms = sum(1 for v in vals if _exceeds(v, rule.alarm, rule.direction))
        warnings = sum(
            1 for v in vals
            if _exceeds(v, rule.warning, rule.direction) and not _exceeds(v, rule.alarm, rule.direction)
        )
        total_alarm += alarms
        total_warning += warnings
        extreme = max(vals) if rule.direction == "above" else min(vals)
        channels.append({
            "channel": channel,
            "unit": rule.unit,
            "samples": len(vals),
            "min": round(min(vals), 3),
            "max": round(max(vals), 3),
            "extreme": round(extreme, 3),
            "warning_limit": rule.warning,
            "alarm_limit": rule.alarm,
            "direction": rule.direction,
            "warning_count": warnings,
            "alarm_count": alarms,
            "status": "alarm" if alarms else ("perhatian" if warnings else "dalam ambang"),
        })

    return {
        "channels": channels,
        "channel_count": len(channels),
        "alarm_total": total_alarm,
        "warning_total": total_warning,
        "alarm_raised": total_alarm > 0,
        "unmonitored_channels": unmonitored,
        "notes": [
            "Ambang batas berasal dari pengguna, bukan dari modul.",
            "Pembacaan adalah data yang dikirim pengguna; tidak ada sensor terhubung.",
            "Status 'dalam ambang' berarti nilai di bawah ambang, BUKAN jaminan aman.",
        ],
    }


def _exceeds(value: float, limit: float, direction: str) -> bool:
    return value > limit if direction == "above" else value < limit


# ---------------------------------------------------------------------------
# 3. Rencana pemantauan
# ---------------------------------------------------------------------------
def monitoring_plan(comparison: Dict[str, object], *, min_severity: str = "perhatian") -> Dict[str, object]:
    """Susun daftar titik yang perlu ditinjau dari hasil perbandingan."""
    if min_severity not in _SEVERITY:
        raise TwinError(f"min_severity harus salah satu dari {_SEVERITY}")
    order = {s: i for i, s in enumerate(_SEVERITY)}
    threshold = order[min_severity]

    points: Iterable[Dict[str, object]] = comparison["points"]  # type: ignore[assignment]
    flagged = [
        {
            "element_id": p["element_id"],
            "point": p["point"],
            "deviation_mm": p["deviation_mm"],
            "severity": p["severity"],
            "action": (
                "tinjau ulang segera & catat" if p["severity"] == "menyimpang"
                else "jadwalkan pemeriksaan"
            ),
        }
        for p in points
        if order[str(p["severity"])] >= threshold
    ]
    flagged.sort(key=lambda r: r["deviation_mm"]["total"], reverse=True)  # type: ignore[index]

    return {
        "items": flagged,
        "count": len(flagged),
        "notes": [
            "Daftar tindak lanjut bersifat saran pemeriksaan.",
            "Keputusan penerimaan as-built tetap pada pengawas/ahli.",
        ],
    }


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
def demo_as_built() -> List[SurveyPoint]:
    return [
        SurveyPoint("K1", (0.0, 0.0, 0.0), (2.0, -1.0, 3.0), "as kolom K1"),
        SurveyPoint("K2", (6000.0, 0.0, 0.0), (6009.0, 2.0, 4.0), "as kolom K2"),
        SurveyPoint("K3", (0.0, 6000.0, 0.0), (0.0, 6000.0, 38.0), "as kolom K3"),
        SurveyPoint("SL1", (3000.0, 3000.0, 4000.0), (3000.0, 3000.0, 4002.0), "tengah pelat"),
    ]
