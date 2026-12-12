"""Verifikasi BBS & cutting stock terhadap nilai yang dapat dihitung tangan."""
from __future__ import annotations

import math

import pytest

from cengine import fabrication as F


# ---------------------------------------------------------------------------
# Sifat batang
# ---------------------------------------------------------------------------
def test_bar_area_formula():
    assert F.bar_area(10) == pytest.approx(math.pi * 100 / 4)


def test_mass_per_metre_matches_practice_formula():
    """Rumus praktik 0.006165·d² kg/m harus cocok dalam 0.1%."""
    for d in (10, 13, 16, 19, 22, 25):
        expected = 0.006165 * d ** 2
        assert F.bar_mass_per_m(d) == pytest.approx(expected, rel=2e-3), f"D{d}"


def test_mass_per_metre_d19_known_value():
    """D19 = 2.226 kg/m (nilai yang dipakai di tabel tulangan)."""
    assert F.bar_mass_per_m(19) == pytest.approx(2.2257, abs=1e-3)


def test_bar_area_rejects_zero():
    with pytest.raises(ValueError):
        F.bar_area(0)


# ---------------------------------------------------------------------------
# Panjang potong
# ---------------------------------------------------------------------------
def test_cut_length_straight_without_hooks():
    assert F.cut_length(straight=6000, diameter=19) == pytest.approx(6000.0)


def test_cut_length_two_90_degree_hooks():
    """2 kait 90° × 2d = 4d ; D19 -> +76 mm."""
    assert F.cut_length(straight=6000, hooks_start=1, hooks_end=1,
                        diameter=19) == pytest.approx(6076.0)


def test_cut_length_135_degree_hooks():
    """Kait 135° menambah 3d per kait."""
    assert F.cut_length(straight=1000, hooks_start=1, hooks_end=1,
                        diameter=10, hook_angle="135") == pytest.approx(1060.0)


def test_cut_length_180_degree_hooks():
    """Kait 180° menambah 6d per kait."""
    assert F.cut_length(straight=1000, hooks_start=1, hooks_end=1,
                        diameter=10, hook_angle="180") == pytest.approx(1120.0)


def test_cut_length_bends_deduct():
    """Setiap tekukan 90° mengurangi 2d."""
    assert F.cut_length(straight=1000, bends=3, diameter=10) == pytest.approx(940.0)


def test_cut_length_stirrup_combines_hooks_and_bends():
    """Sengkang D10: 1600 + 2·2·10 − 4·2·10 = 1600 + 40 − 80 = 1560."""
    assert F.cut_length(straight=1600, hooks_start=1, hooks_end=1, bends=4,
                        diameter=10) == pytest.approx(1560.0)


def test_cut_length_rejects_unknown_hook_angle():
    with pytest.raises(ValueError):
        F.cut_length(straight=1000, diameter=10, hook_angle="45")


def test_cut_length_rejects_negative_counts():
    with pytest.raises(ValueError):
        F.cut_length(straight=1000, diameter=10, hooks_start=-1)


# ---------------------------------------------------------------------------
# BarMark
# ---------------------------------------------------------------------------
def test_bar_mark_totals():
    b = F.BarMark("B1", "Balok", 19, 6000, 8, hooks_start=1, hooks_end=1)
    assert b.unit_cut_length() == pytest.approx(6076.0)
    assert b.total_length_mm() == pytest.approx(6076.0 * 8)
    expected_kg = F.bar_mass_per_m(19) * 6076.0 * 8 / 1000.0
    assert b.total_mass_kg() == pytest.approx(expected_kg)


def test_bar_mark_dict_is_json_ready():
    d = F.BarMark("S1", "Balok", 10, 1600, 40, 1, 1, 4, "90", "stirrup").as_dict()
    assert d["unit_cut_length"] == pytest.approx(1560.0)
    assert d["shape"] == "stirrup"
    assert isinstance(d["total_mass_kg"], float)


# ---------------------------------------------------------------------------
# Ringkasan BBS
# ---------------------------------------------------------------------------
def test_bbs_groups_by_diameter():
    r = F.bbs_summary(F.demo_bbs())
    assert set(r["by_diameter"]) == {"D10", "D19"}
    assert r["by_diameter"]["D19"]["bars"] == 14  # 8 + 6
    assert r["by_diameter"]["D10"]["bars"] == 40


def test_bbs_total_equals_sum_of_parts():
    r = F.bbs_summary(F.demo_bbs())
    total = sum(v["mass_kg"] for v in r["by_diameter"].values())
    assert total == pytest.approx(r["total_mass_kg"], rel=1e-6)


def test_bbs_total_mass_matches_hand_calculation():
    """D19: (8·6076 + 6·4038)·2.2257/1000 ; D10: 40·1560·0.6165/1000.

    D19 = (48608 + 24228) mm = 72.836 m × 2.2257 = 162.11 kg
    D10 = 62400 mm = 62.4 m × 0.6165 = 38.47 kg
    """
    r = F.bbs_summary(F.demo_bbs())
    d19 = (8 * 6076 + 6 * 4038) / 1000 * F.bar_mass_per_m(19)
    d10 = 40 * 1560 / 1000 * F.bar_mass_per_m(10)
    # Massa dibulatkan 3 desimal untuk pelaporan, jadi toleransinya absolut.
    assert r["by_diameter"]["D19"]["mass_kg"] == pytest.approx(d19, abs=1e-3)
    assert r["by_diameter"]["D10"]["mass_kg"] == pytest.approx(d10, abs=1e-3)
    assert r["total_mass_kg"] == pytest.approx(d19 + d10, abs=2e-3)


def test_bbs_states_bend_rule_gap():
    notes = " ".join(F.bbs_summary(F.demo_bbs())["notes"]).lower()
    assert "sni 2847" in notes
    assert "susut" in notes


def test_bbs_rejects_empty():
    with pytest.raises(ValueError):
        F.bbs_summary([])


# ---------------------------------------------------------------------------
# Cutting stock
# ---------------------------------------------------------------------------
def test_cut_stock_exact_fit_has_zero_waste():
    r = F.cut_stock([2000, 2000, 2000], 6000)
    assert r["stock_count"] == 1
    assert r["total_waste_length"] == pytest.approx(0.0)
    assert r["waste_percent"] == pytest.approx(0.0)


def test_cut_stock_ffd_does_not_overfill():
    """5000+5000+2000 ke batang 6000: TIDAK bisa 2 batang.

    5000+2000 = 7000 > 6000, jadi potongan 2000 tidak muat di sisa mana pun.
    Hasil benar adalah 3 batang. FFD "largest first" memastikan sisa terbesar
    sekalipun (1000) tetap dipertimbangkan, bukan langsung dibulatkan.
    """
    r = F.cut_stock([5000, 5000, 2000], 6000)
    assert r["stock_count"] == 3
    assert r["total_used_length"] == pytest.approx(12000.0)
    assert r["total_waste_length"] == pytest.approx(6000.0)
    # Sisa terbesar muncul di batang yang paling akhir terisi (batang 2000).
    assert max(b["remaining"] for b in r["bars"]) == pytest.approx(4000.0)


def test_cut_stock_ffd_fills_greedily():
    """FFD mengisi dari potongan terpanjang: 3000+2000+1000 = 6000 tepat."""
    r = F.cut_stock([1000, 3000, 2000], 6000)
    assert r["stock_count"] == 1
    assert r["total_waste_length"] == pytest.approx(0.0)
    assert r["bars"][0]["pieces"] == [3000, 2000, 1000]


def test_cut_stock_single_long_piece_uses_one_bar():
    r = F.cut_stock([5999], 6000)
    assert r["stock_count"] == 1
    assert r["total_waste_length"] == pytest.approx(1.0)


def test_cut_stock_rejects_piece_longer_than_stock():
    with pytest.raises(ValueError) as exc:
        F.cut_stock([7000], 6000)
    assert "tidak mungkin" in str(exc.value)


def test_cut_stock_kerf_consumes_capacity():
    """Dengan kerf, dua potongan 3000 tidak lagi muat dalam 6000."""
    tanpa = F.cut_stock([3000, 3000], 6000)
    dengan = F.cut_stock([3000, 3000], 6000, kerf=50)
    assert tanpa["stock_count"] == 1
    assert dengan["stock_count"] == 2


def test_cut_stock_waste_percent_is_consistent():
    r = F.cut_stock([6076] * 8 + [4038] * 6, 12000)
    # waste_percent dilaporkan 2 desimal; hitung ulang dengan presisi sama.
    assert r["waste_percent"] == pytest.approx(
        round(100.0 * r["total_waste_length"] / r["total_stock_length"], 2), abs=0.01)


def test_cut_stock_states_it_is_not_optimal():
    notes = " ".join(F.cut_stock([1000], 6000)["notes"]).lower()
    assert "bukan hasil optimal" in notes


def test_cut_stock_is_deterministic():
    a = F.cut_stock([1000, 2000, 3000, 4000], 6000)
    b = F.cut_stock([4000, 3000, 2000, 1000], 6000)
    assert a["stock_count"] == b["stock_count"]
    assert a["total_waste_length"] == pytest.approx(b["total_waste_length"])
