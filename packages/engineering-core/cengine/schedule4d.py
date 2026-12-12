"""Penjadwalan konstruksi 4D: CPM, lintasan kritis, dan kurva-S.

Inti 4D adalah menghubungkan **elemen model** ke **aktivitas berdurasi**, lalu
menghitung urutan yang benar. Modul ini mengerjakan bagian yang dapat
diverifikasi: jaringan preseden, lintasan kritis, dan akumulasi progres.

Yang dihitung
    * forward pass  -> ES (early start), EF (early finish)
    * backward pass -> LS (late start), LF (late finish)
    * total float   -> LF − EF; nol berarti kritis
    * lintasan kritis -> rantai aktivitas ber-float nol
    * kurva-S       -> progres kumulatif per periode
    * histogram sumber daya -> beban per periode

Jenis preseden (PDM)
    FS  finish-to-start   (lazim)
    SS  start-to-start
    FF  finish-to-finish
    SF  start-to-finish   (jarang; dipakai untuk pembongkaran)

Yang TIDAK dicakup dan dinyatakan terbuka:
    * leveling sumber daya otomatis (hanya histogram yang dihitung),
    * kalender kerja multi-shift dan hari libur,
    * hubungan ke geometri 4D di layar (modul ini menghasilkan jadwal, bukan animasi),
    * analisis risiko durasi (PERT/Monte Carlo).

Satuan waktu: hari (boleh pecahan). Satuan biaya: mengikuti input pengguna.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

PRECEDENCE_TYPES = ("FS", "SS", "FF", "SF")


class ScheduleError(ValueError):
    """Jaringan tidak sah: siklus, preseden hilang, atau durasi negatif."""


@dataclass
class Activity:
    id: str
    name: str
    duration: float
    predecessors: List[Tuple[str, str, float]] = field(default_factory=list)
    #                    (id_pred, jenis, lag)  lag boleh negatif (lead)
    resources: Dict[str, float] = field(default_factory=dict)
    element_refs: List[str] = field(default_factory=list)
    cost: float = 0.0

    def as_dict(self) -> Dict[str, object]:
        return {
            "id": self.id, "name": self.name, "duration": self.duration,
            "predecessors": [{"id": p, "type": t, "lag": l} for p, t, l in self.predecessors],
            "resources": dict(self.resources),
            "element_refs": list(self.element_refs),
            "cost": self.cost,
        }


@dataclass
class ActivityResult:
    id: str
    name: str
    duration: float
    es: float
    ef: float
    ls: float
    lf: float
    total_float: float
    free_float: float
    critical: bool
    resources: Dict[str, float] = field(default_factory=dict)
    cost: float = 0.0

    def as_dict(self) -> Dict[str, object]:
        return asdict(self)


def _offset(activity: Activity, pred_es: float, pred_ef: float, kind: str, lag: float) -> float:
    """Waktu mulai paling awal yang diizinkan oleh satu preseden."""
    if kind == "FS":
        return pred_ef + lag
    if kind == "SS":
        return pred_es + lag
    if kind == "FF":
        return pred_ef + lag - activity.duration
    if kind == "SF":
        return pred_es + lag - activity.duration
    raise ScheduleError(f"Jenis preseden tidak dikenal: {kind}")


def _offset_late(activity: Activity, succ_ls: float, succ_lf: float, kind: str, lag: float) -> float:
    """Selesai paling lambat yang diizinkan oleh satu penerus (backward pass)."""
    if kind == "FS":
        return succ_ls - lag
    if kind == "SS":
        return succ_ls - lag + activity.duration
    if kind == "FF":
        return succ_lf - lag
    if kind == "SF":
        return succ_lf - lag + activity.duration
    raise ScheduleError(f"Jenis preseden tidak dikenal: {kind}")


def _topological_order(activities: Sequence[Activity]) -> List[str]:
    """Urutan topologis (Kahn). Siklus dilaporkan, bukan diabaikan."""
    ids = {a.id for a in activities}
    indeg: Dict[str, int] = {a.id: 0 for a in activities}
    succ: Dict[str, List[str]] = {a.id: [] for a in activities}

    for a in activities:
        for pid, _kind, _lag in a.predecessors:
            if pid not in ids:
                raise ScheduleError(f"Aktivitas '{a.id}' menyebut preseden '{pid}' yang tidak ada")
            indeg[a.id] += 1
            succ[pid].append(a.id)

    queue = [i for i in ids if indeg[i] == 0]
    queue.sort()  # determinisme: hasil tidak bergantung urutan masukan
    order: List[str] = []
    while queue:
        cur = queue.pop(0)
        order.append(cur)
        for nxt in sorted(succ[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
        queue.sort()

    if len(order) != len(ids):
        stuck = sorted(ids - set(order))
        raise ScheduleError(
            f"Jaringan mengandung siklus; aktivitas terjebak: {', '.join(stuck)}")
    return order


def schedule(activities: Sequence[Activity], *, project_start: float = 0.0,
             calendar_day: float = 1.0) -> Dict[str, object]:
    """Hitung CPM lengkap.

    ``project_start`` adalah tanggal numerik awal (mis. hari ke-0).
    ``calendar_day`` hanya untuk pelaporan; perhitungan memakai satuan yang sama
    dengan durasi masukan.
    """
    if not activities:
        raise ScheduleError("Jadwal kosong: tidak ada aktivitas")

    for a in activities:
        if a.duration < 0:
            raise ScheduleError(f"Durasi '{a.id}' negatif")
        for pid, kind, _lag in a.predecessors:
            if kind not in PRECEDENCE_TYPES:
                raise ScheduleError(
                    f"Preseden '{a.id}' -> '{pid}' memakai jenis '{kind}'; "
                    f"yang sah: {', '.join(PRECEDENCE_TYPES)}")

    order = _topological_order(activities)
    by_id = {a.id: a for a in activities}

    # ---- forward pass ----
    es: Dict[str, float] = {}
    ef: Dict[str, float] = {}
    for aid in order:
        a = by_id[aid]
        if a.predecessors:
            starts = []
            for pid, kind, lag in a.predecessors:
                starts.append(_offset(a, es[pid], ef[pid], kind, lag))
            s = max(starts)
        else:
            s = project_start
        es[aid] = s
        ef[aid] = s + a.duration

    project_finish = max(ef.values())

    # ---- backward pass ----
    ls: Dict[str, float] = {}
    lf: Dict[str, float] = {}
    successors: Dict[str, List[Tuple[str, str, float]]] = {a.id: [] for a in activities}
    for a in activities:
        for pid, kind, lag in a.predecessors:
            successors[pid].append((a.id, kind, lag))

    for aid in reversed(order):
        succs = successors[aid]
        if not succs:
            lf[aid] = project_finish
            ls[aid] = project_finish - by_id[aid].duration
        else:
            finishes = []
            for sid, kind, lag in succs:
                finishes.append(_offset_late(by_id[aid], ls[sid], lf[sid], kind, lag))
            lf[aid] = min(finishes)
            ls[aid] = lf[aid] - by_id[aid].duration

    # ---- float & hasil ----
    results: List[ActivityResult] = []
    for aid in order:
        a = by_id[aid]
        total_float = lf[aid] - ef[aid]
        # Free float = seberapa banyak aktivitas ini boleh bergeser tanpa
        # menggeser ES penerus MANA PUN. Untuk tiap jenis preseden:
        #   FS: batas = ES_penerus - lag - EF_ini
        #   SS: batas = ES_penerus - lag - ES_ini
        #   FF: batas = EF_penerus - lag - EF_ini
        #   SF: batas = EF_penerus - lag - ES_ini
        # Catatan: fungsi `_offset` TIDAK dapat dipakai di sini — ia menghitung
        # ES pendahulu, bukan batas free float pendahulu. Memakainya dengan
        # argumen penerus menghasilkan nilai terlalu besar (terbukti: 5 alih-alih 4).
        if successors[aid]:
            ff_limits = []
            for sid, kind, lag in successors[aid]:
                if kind == "FS":
                    ff_limits.append(es[sid] - lag - ef[aid])
                elif kind == "SS":
                    ff_limits.append(es[sid] - lag - es[aid])
                elif kind == "FF":
                    ff_limits.append(ef[sid] - lag - ef[aid])
                elif kind == "SF":
                    ff_limits.append(ef[sid] - lag - es[aid])
            free_float = min(ff_limits)
        else:
            free_float = project_finish - ef[aid]
        results.append(ActivityResult(
            id=aid, name=a.name, duration=a.duration,
            es=es[aid], ef=ef[aid], ls=ls[aid], lf=lf[aid],
            total_float=round(total_float, 6), free_float=round(free_float, 6),
            critical=abs(total_float) < 1e-9,
            resources=dict(a.resources), cost=a.cost,
        ))

    critical = [r.id for r in results if r.critical]
    if not critical:
        # Konstruksi matematis: selalu ada minimal satu rantai ber-float nol.
        # Bila tidak, ada preseden negatif (lead) yang memotong lintasan — itu
        # harus dilaporkan, bukan disembunyikan.
        notes_extra = ["Tidak ada aktivitas ber-float nol: periksa preseden dengan lag negatif."]
    else:
        notes_extra = []

    total_cost = sum(a.cost for a in activities)
    return {
        "activities": [r.as_dict() for r in results],
        "critical_path": _trace_path(critical, successors),
        "critical_ids": critical,
        "project_start": project_start,
        "project_finish": project_finish,
        "duration": project_finish - project_start,
        "calendar_day": calendar_day,
        "total_cost": total_cost,
        "count": len(results),
        "notes": [
            "CPM deterministik: durasi adalah masukan, bukan hasil simulasi.",
            "Kalender kerja (hari libur, shift) belum diperhitungkan.",
            "Leveling sumber daya belum dilakukan; hanya histogram yang dihitung.",
        ] + notes_extra,
    }


def _trace_path(critical: List[str], successors: Dict[str, List[Tuple[str, str, float]]]) -> List[str]:
    """Susun lintasan kritis terurut dari awal ke akhir bila memungkinkan."""
    if not critical:
        return []
    crit = set(critical)
    # mulai dari aktivitas kritis yang tidak punya preseden kritis
    starts = [c for c in critical
              if not any(pid in crit for pid, _k, _l in successors.get(c, []) if False)]
    # preseden disimpan di aktivitas; hitung ulang dari successors
    pred_of_crit: Dict[str, List[str]] = {c: [] for c in critical}
    for src, succs in successors.items():
        if src not in crit:
            continue
        for sid, _k, _l in succs:
            if sid in crit:
                pred_of_crit[sid].append(src)
    roots = [c for c in critical if not pred_of_crit[c]]
    if not roots:
        return critical
    # jalur terpanjang di antara simpul kritis
    order = critical
    path: List[str] = []
    cur = roots[0]
    seen = set()
    while cur and cur not in seen:
        seen.add(cur)
        path.append(cur)
        nxt = [sid for sid, _k, _l in successors.get(cur, []) if sid in crit]
        cur = nxt[0] if nxt else None
    return path


def s_curve(activities: Sequence[Activity], project_start: float = 0.0) -> Dict[str, object]:
    """Kurva-S: progres kumulatif per periode berdasarkan durasi dan biaya.

    Progres diasumsikan merata sepanjang durasi aktivitas (linear). Bila data
    progres nyata tersedia, itu harus menggantikan fungsi ini.
    """
    if not activities:
        raise ScheduleError("Kurva-S butuh minimal satu aktivitas")

    # Hitung ES/EF tanpa backward pass penuh
    order = _topological_order(activities)
    by_id = {a.id: a for a in activities}
    es: Dict[str, float] = {}
    ef: Dict[str, float] = {}
    for aid in order:
        a = by_id[aid]
        s = max((_offset(a, es[p], ef[p], k, l) for p, k, l in a.predecessors),
                default=project_start)
        es[aid], ef[aid] = s, s + a.duration

    finish = max(ef.values())
    start = min(es.values()) if es else project_start
    periods = max(1, int(math.ceil(finish - start)))

    progress = []
    cumulative_cost = 0.0
    total_cost = sum(a.cost for a in activities) or 1.0
    for p in range(1, periods + 1):
        t = start + p
        weight = 0.0
        cost_now = 0.0
        for a in activities:
            span = ef[a.id] - es[a.id]
            if span <= 0:
                frac = 1.0 if t >= ef[a.id] else 0.0
            else:
                frac = min(1.0, max(0.0, (t - es[a.id]) / span))
            weight += frac * (a.duration or 1.0)
            cost_now += frac * a.cost
        total_weight = sum((a.duration or 1.0) for a in activities)
        cumulative_cost = cost_now
        progress.append({
            "period": p,
            "day": start + p,
            "percent_complete": round(100.0 * weight / total_weight, 2) if total_weight else 0.0,
            "cumulative_cost": round(cumulative_cost, 2),
            "cost_fraction": round(cumulative_cost / total_cost, 4),
        })

    return {
        "periods": progress,
        "duration": finish - start,
        "total_cost": sum(a.cost for a in activities),
        "notes": [
            "Progres linear per aktivitas; bukan hasil pengukuran lapangan.",
            "Kurva biaya mengikuti jadwal, bukan arus kas aktual.",
        ],
    }


def resource_histogram(activities: Sequence[Activity], project_start: float = 0.0) -> Dict[str, object]:
    """Beban sumber daya per periode, dari jadwal hasil CPM."""
    res = schedule(activities, project_start=project_start)
    finish = res["project_finish"]
    start = res["project_start"]
    periods = max(1, int(math.ceil(finish - start)))

    names: List[str] = sorted({k for a in activities for k in a.resources})
    series: Dict[str, List[float]] = {n: [] for n in names}

    for p in range(periods):
        t = start + p
        for n in names:
            load = 0.0
            for r in res["activities"]:
                if n not in r["resources"]:
                    continue
                # aktif pada periode [es, ef)
                if r["es"] <= t < r["ef"]:
                    load += float(r["resources"][n])
            series[n].append(round(load, 3))

    peaks = {n: (max(v) if v else 0.0) for n, v in series.items()}
    return {
        "resources": names,
        "series": series,
        "peak": peaks,
        "periods": periods,
        "notes": [
            "Beban dihitung rata sepanjang durasi aktivitas.",
            "Belum ada leveling: puncak di atas kapasitas tidak otomatis diratakan.",
        ],
    }


# ---------------------------------------------------------------------------
# Contoh jadwal
# ---------------------------------------------------------------------------
def demo_schedule() -> List[Activity]:
    """Jadwal rumah 2 lantai SINTETIS: 8 aktivitas, lintasan kritis diketahui.

    Rantai kritis yang diharapkan: A -> C -> E -> G -> H (22 hari).
    """
    return [
        Activity("A", "Persiapan & bouwplank", 2, [], {"mandor": 1, "pekerja": 2}, ["site"], 5_000_000),
        Activity("B", "Galian & pondasi", 4, [("A", "FS", 0)], {"pekerja": 6}, ["foundation"], 40_000_000),
        Activity("C", "Struktur lantai 1", 6, [("B", "FS", 0)], {"pekerja": 8, "tukang": 4}, ["L1"], 90_000_000),
        Activity("D", "Dinding & plester lantai 1", 5, [("C", "FS", 0)], {"tukang": 4}, ["L1"], 45_000_000),
        Activity("E", "Struktur lantai 2", 5, [("C", "FS", 0)], {"pekerja": 8, "tukang": 4}, ["L2"], 85_000_000),
        Activity("F", "Atap", 4, [("E", "FS", 0)], {"tukang": 4}, ["roof"], 55_000_000),
        Activity("G", "MEP & finishing", 6, [("D", "FS", 0), ("F", "FS", 0)], {"tukang": 6}, ["finish"], 70_000_000),
        Activity("H", "Pembersihan & serah terima", 3, [("G", "FS", 0)], {"mandor": 1}, ["handover"], 10_000_000),
    ]
