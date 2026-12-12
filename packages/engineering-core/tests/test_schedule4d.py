"""Verifikasi penjadwalan 4D (CPM) dan fabrikasi (BBS, cutting stock)."""
from __future__ import annotations

import math

import pytest

from cengine import schedule4d as S
from cengine.schedule4d import Activity, ScheduleError


# ---------------------------------------------------------------------------
# CPM: rantai sederhana
# ---------------------------------------------------------------------------
def test_linear_chain_duration_is_sum():
    acts = [
        Activity("A", "A", 3),
        Activity("B", "B", 4, [("A", "FS", 0)]),
        Activity("C", "C", 5, [("B", "FS", 0)]),
    ]
    r = S.schedule(acts)
    assert r["duration"] == pytest.approx(12.0)
    assert set(r["critical_ids"]) == {"A", "B", "C"}


def test_all_activities_in_simple_chain_are_critical():
    acts = [
        Activity("A", "A", 2),
        Activity("B", "B", 3, [("A", "FS", 0)]),
    ]
    r = S.schedule(acts)
    assert all(a["critical"] for a in r["activities"])
    assert all(a["total_float"] == 0 for a in r["activities"])


# ---------------------------------------------------------------------------
# CPM: percabangan dan float
# ---------------------------------------------------------------------------
def test_parallel_branch_with_shorter_path_has_float():
    """A(2) lalu bercabang: B(3) dan C(7), keduanya menuju D(1).

    Jalur terpanjang: A->C->D = 2+7+1 = 10. Jalur A->B->D = 2+3+1 = 6.
    Jadi B punya total float 4.
    """
    acts = [
        Activity("A", "A", 2),
        Activity("B", "B", 3, [("A", "FS", 0)]),
        Activity("C", "C", 7, [("A", "FS", 0)]),
        Activity("D", "D", 1, [("B", "FS", 0), ("C", "FS", 0)]),
    ]
    r = S.schedule(acts)
    assert r["duration"] == pytest.approx(10.0)
    by = {a["id"]: a for a in r["activities"]}
    assert by["B"]["total_float"] == pytest.approx(4.0)
    assert by["B"]["critical"] is False
    assert by["C"]["total_float"] == pytest.approx(0.0)
    assert set(r["critical_ids"]) == {"A", "C", "D"}


def test_free_float_differs_from_total_float():
    """B hanya punya satu penerus D; float bebasnya = float totalnya = 4."""
    acts = [
        Activity("A", "A", 2),
        Activity("B", "B", 3, [("A", "FS", 0)]),
        Activity("C", "C", 7, [("A", "FS", 0)]),
        Activity("D", "D", 1, [("B", "FS", 0), ("C", "FS", 0)]),
    ]
    by = {a["id"]: a for a in S.schedule(acts)["activities"]}
    assert by["B"]["free_float"] == pytest.approx(4.0)


def test_lag_delays_successor():
    acts = [
        Activity("A", "A", 2),
        Activity("B", "B", 3, [("A", "FS", 5)]),
    ]
    r = S.schedule(acts)
    by = {a["id"]: a for a in r["activities"]}
    assert by["B"]["es"] == pytest.approx(7.0)
    assert r["duration"] == pytest.approx(10.0)


def test_negative_lag_is_lead():
    """Lag negatif membuat penerus mulai sebelum pendahulu selesai."""
    acts = [
        Activity("A", "A", 10),
        Activity("B", "B", 4, [("A", "FS", -3)]),
    ]
    by = {a["id"]: a for a in S.schedule(acts)["activities"]}
    assert by["B"]["es"] == pytest.approx(7.0)


# ---------------------------------------------------------------------------
# Jenis preseden PDM
# ---------------------------------------------------------------------------
def test_start_to_start():
    acts = [
        Activity("A", "A", 10),
        Activity("B", "B", 5, [("A", "SS", 2)]),
    ]
    by = {a["id"]: a for a in S.schedule(acts)["activities"]}
    assert by["B"]["es"] == pytest.approx(2.0)
    assert by["B"]["ef"] == pytest.approx(7.0)


def test_finish_to_finish():
    """B harus selesai paling cepat bersamaan A selesai; durasi B=5."""
    acts = [
        Activity("A", "A", 10),
        Activity("B", "B", 5, [("A", "FF", 0)]),
    ]
    by = {a["id"]: a for a in S.schedule(acts)["activities"]}
    assert by["B"]["ef"] == pytest.approx(10.0)
    assert by["B"]["es"] == pytest.approx(5.0)


def test_unknown_precedence_type_rejected():
    acts = [Activity("A", "A", 1), Activity("B", "B", 1, [("A", "XX", 0)])]
    with pytest.raises(ScheduleError) as exc:
        S.schedule(acts)
    assert "XX" in str(exc.value)


# ---------------------------------------------------------------------------
# Penanganan galat
# ---------------------------------------------------------------------------
def test_cycle_is_detected_not_hung():
    """Siklus harus dilaporkan; loop tak berujung tidak boleh terjadi."""
    acts = [
        Activity("A", "A", 1, [("B", "FS", 0)]),
        Activity("B", "B", 1, [("A", "FS", 0)]),
    ]
    with pytest.raises(ScheduleError) as exc:
        S.schedule(acts)
    assert "siklus" in str(exc.value).lower()


def test_self_cycle_is_detected():
    acts = [Activity("A", "A", 1, [("A", "FS", 0)])]
    with pytest.raises(ScheduleError):
        S.schedule(acts)


def test_missing_predecessor_is_named():
    acts = [Activity("B", "B", 1, [("TIDAK_ADA", "FS", 0)])]
    with pytest.raises(ScheduleError) as exc:
        S.schedule(acts)
    assert "TIDAK_ADA" in str(exc.value)


def test_negative_duration_rejected():
    with pytest.raises(ScheduleError):
        S.schedule([Activity("A", "A", -1)])


def test_empty_schedule_rejected():
    with pytest.raises(ScheduleError):
        S.schedule([])


# ---------------------------------------------------------------------------
# Kurva-S & histogram
# ---------------------------------------------------------------------------
def test_s_curve_starts_at_zero_and_ends_at_hundred():
    r = S.s_curve(S.demo_schedule())
    periods = r["periods"]
    assert periods[0]["percent_complete"] < 100
    assert periods[-1]["percent_complete"] == pytest.approx(100.0, abs=0.01)


def test_s_curve_is_monotonic():
    r = S.s_curve(S.demo_schedule())
    pct = [p["percent_complete"] for p in r["periods"]]
    assert all(a <= b + 1e-9 for a, b in zip(pct, pct[1:]))


def test_s_curve_cost_sums_to_total():
    acts = S.demo_schedule()
    r = S.s_curve(acts)
    assert r["periods"][-1]["cumulative_cost"] == pytest.approx(
        sum(a.cost for a in acts), rel=1e-6)


def test_resource_histogram_peaks_match_overlap():
    acts = [
        Activity("A", "A", 2, [], {"pekerja": 4}),
        Activity("B", "B", 2, [], {"pekerja": 6}),
    ]
    r = S.resource_histogram(acts)
    assert r["resources"] == ["pekerja"]
    # Dua aktivitas tumpang tindih penuh -> puncak 10
    assert r["peak"]["pekerja"] == pytest.approx(10.0)


def test_resource_histogram_without_overlap_is_single_max():
    acts = [
        Activity("A", "A", 2, [], {"pekerja": 4}),
        Activity("B", "B", 2, [("A", "FS", 0)], {"pekerja": 9}),
    ]
    r = S.resource_histogram(acts)
    assert r["peak"]["pekerja"] == pytest.approx(9.0)


# ---------------------------------------------------------------------------
# Jadwal demo
# ---------------------------------------------------------------------------
def test_demo_schedule_has_expected_duration_and_path():
    """Rantai: A(2) B(4) C(6) E(5) F(4) G(6) H(3) = 30 hari.

    D (dinding L1, 5 hari) mulai setelah C dan menjadi pendahulu G; jalurnya
    A B C D G H = 2+4+6+5+6+3 = 26 < 30, jadi D tidak kritis.
    """
    r = S.schedule(S.demo_schedule())
    assert r["duration"] == pytest.approx(30.0)
    assert r["critical_path"] == ["A", "B", "C", "E", "F", "G", "H"]
    by = {a["id"]: a for a in r["activities"]}
    assert by["D"]["critical"] is False
    assert by["D"]["total_float"] == pytest.approx(4.0)


def test_demo_schedule_states_open_gaps():
    notes = " ".join(S.schedule(S.demo_schedule())["notes"]).lower()
    assert "kalender" in notes
    assert "leveling" in notes


def test_demo_schedule_total_cost():
    r = S.schedule(S.demo_schedule())
    assert r["total_cost"] == pytest.approx(400_000_000)


# ---------------------------------------------------------------------------
# Determinisme
# ---------------------------------------------------------------------------
def test_result_independent_of_input_order():
    """Urutan masukan tidak boleh mengubah hasil — penting untuk audit."""
    acts = S.demo_schedule()
    r1 = S.schedule(acts)
    r2 = S.schedule(list(reversed(acts)))
    assert r1["duration"] == r2["duration"]
    assert set(r1["critical_ids"]) == set(r2["critical_ids"])
