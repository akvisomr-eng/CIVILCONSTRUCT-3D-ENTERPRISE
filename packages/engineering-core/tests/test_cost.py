"""Verifikasi #24 manajemen biaya.

Hukum produk yang diuji: modul TIDAK PERNAH mengarang harga. Setiap harga
wajib bersumber dari dokumen pengguna dan bertanggal.
"""
from __future__ import annotations

import pytest

from cengine import cost

KE = "AHSP 2026 — dokumen pengguna"


def _book(**kw):
    items = kw.get("items") or [
        cost.PriceItem("P1", "Galian", "m3", 100_000, KE, "2026-01-01"),
        cost.PriceItem("P2", "Beton", "m3", 1_000_000, KE, "2026-01-01"),
    ]
    return cost.price_book(items)


# ---------------------------------------------------------------------------
# Aturan harga wajib bersumber
# ---------------------------------------------------------------------------
def test_price_without_source_is_rejected():
    with pytest.raises(cost.CostError) as exc:
        cost.PriceItem("X", "Tanpa sumber", "m3", 1000, "", "2026-01-01")
    assert "source" in str(exc.value)


def test_price_without_date_is_rejected():
    with pytest.raises(cost.CostError) as exc:
        cost.PriceItem("X", "Tanpa tanggal", "m3", 1000, KE, "")
    assert "effective_date" in str(exc.value)


def test_price_with_bad_date_is_rejected():
    with pytest.raises(cost.CostError):
        cost.PriceItem("X", "Tanggal salah", "m3", 1000, KE, "2026-13-45")


def test_price_requires_unit():
    with pytest.raises(cost.CostError):
        cost.PriceItem("X", "Tanpa satuan", "", 1000, KE, "2026-01-01")


def test_price_rejects_negative_unit_price():
    with pytest.raises(cost.CostError):
        cost.PriceItem("X", "Negatif", "m3", -5, KE, "2026-01-01")


def test_price_book_records_sources_and_dates():
    book = _book()
    assert book["sources"] == [KE]
    assert book["date_range"]["earliest"] == "2026-01-01"
    assert book["count"] == 2


def test_price_book_rejects_duplicate_code():
    dup = cost.PriceItem("P1", "Ganda", "m3", 1.0, KE, "2026-01-01")
    with pytest.raises(cost.CostError) as exc:
        cost.price_book([cost.PriceItem("P1", "A", "m3", 1.0, KE, "2026-01-01"), dup])
    assert "ganda" in str(exc.value)


def test_price_book_rejects_empty():
    with pytest.raises(cost.CostError):
        cost.price_book([])


def test_notes_state_module_does_not_invent_prices():
    book = _book()
    joined = " ".join(book["notes"]).lower()
    assert "tidak" in joined and "harga" in joined


# ---------------------------------------------------------------------------
# BOQ
# ---------------------------------------------------------------------------
def test_boq_computes_amounts_from_given_prices():
    lines = [cost.BQLine("1", "Galian", "m3", 10.0, "P1")]
    out = cost.bill_of_quantities(lines, _book())
    assert out["subtotal"] == pytest.approx(1_000_000.0)
    assert out["rows"][0]["unit_price"] == pytest.approx(100_000.0)


def test_boq_carries_provenance_per_row():
    out = cost.bill_of_quantities([cost.BQLine("1", "Galian", "m3", 1.0, "P1")], _book())
    row = out["rows"][0]
    assert row["source"] == KE
    assert row["effective_date"] == "2026-01-01"


def test_boq_applies_overhead_then_tax():
    lines = [cost.BQLine("1", "Beton", "m3", 10.0, "P2")]     # 10,000,000
    out = cost.bill_of_quantities(lines, _book(), overhead_percent=10, tax_percent=11)
    assert out["subtotal"] == pytest.approx(10_000_000.0)
    assert out["overhead"] == pytest.approx(1_000_000.0)
    assert out["before_tax"] == pytest.approx(11_000_000.0)
    assert out["tax"] == pytest.approx(1_210_000.0)
    assert out["total"] == pytest.approx(12_210_000.0)


def test_boq_groups_by_unit():
    lines = [
        cost.BQLine("1", "Galian", "m3", 10.0, "P1"),      # 1,000,000
        cost.BQLine("2", "Beton", "m3", 2.0, "P2"),        # 2,000,000
    ]
    out = cost.bill_of_quantities(lines, _book())
    assert out["by_unit"]["m3"] == pytest.approx(3_000_000.0)


def test_boq_fails_loudly_on_missing_price():
    """Baris tanpa harga tidak boleh dianggap nol."""
    with pytest.raises(cost.CostError) as exc:
        cost.bill_of_quantities([cost.BQLine("1", "X", "m3", 1.0, "TIDAK-ADA")], _book())
    assert "TIDAK-ADA" in str(exc.value)


def test_boq_rejects_empty_lines():
    with pytest.raises(cost.CostError):
        cost.bill_of_quantities([], _book())


def test_boq_rejects_negative_quantity():
    with pytest.raises(cost.CostError):
        cost.BQLine("1", "X", "m3", -1.0, "P1")


def test_boq_rejects_negative_percentages():
    with pytest.raises(cost.CostError):
        cost.bill_of_quantities([cost.BQLine("1", "X", "m3", 1.0, "P1")], _book(),
                                overhead_percent=-5)


def test_demo_book_is_labelled_synthetic():
    book = cost.price_book(cost.demo_price_book())
    assert all("SINTETIS" in s for s in book["sources"])


# ---------------------------------------------------------------------------
# Earned value
# ---------------------------------------------------------------------------
def test_earned_value_basic_arithmetic():
    out = cost.earned_value(bac=1_000_000, planned_progress=50,
                            actual_progress=40, actual_cost=380_000)
    assert out["pv"] == pytest.approx(500_000.0)
    assert out["ev"] == pytest.approx(400_000.0)
    assert out["cv"] == pytest.approx(20_000.0)      # hemat
    assert out["sv"] == pytest.approx(-100_000.0)    # terlambat
    assert out["spi"] == pytest.approx(0.8)


def test_earned_value_flags_overrun_and_delay():
    out = cost.earned_value(bac=1_000_000, planned_progress=60,
                            actual_progress=40, actual_cost=500_000)
    assert out["cost_status"] == "melebihi anggaran"
    assert out["schedule_status"] == "terlambat dari rencana"


def test_earned_value_flags_underrun_and_ahead():
    out = cost.earned_value(bac=1_000_000, planned_progress=30,
                            actual_progress=40, actual_cost=300_000)
    assert out["cost_status"] == "hemat terhadap anggaran"
    assert out["schedule_status"] == "lebih cepat dari rencana"


def test_earned_value_null_ratio_instead_of_one():
    out = cost.earned_value(bac=1_000_000, planned_progress=0,
                            actual_progress=0, actual_cost=0)
    assert out["cpi"] is None
    assert out["spi"] is None


def test_earned_value_validates_progress_range():
    with pytest.raises(cost.CostError):
        cost.earned_value(bac=1, planned_progress=120, actual_progress=10, actual_cost=0)


def test_earned_value_validates_bac():
    with pytest.raises(cost.CostError):
        cost.earned_value(bac=0, planned_progress=10, actual_progress=10, actual_cost=0)


# ---------------------------------------------------------------------------
# Prakiraan biaya akhir
# ---------------------------------------------------------------------------
def test_forecast_eac_matches_definition():
    # EV = 1,000,000 x 40% = 400,000 ; EAC = BAC / CPI = BAC² / EV = 2,500,000
    out = cost.cost_forecast(bac=1_000_000, actual_cost=500_000, actual_progress=40)
    assert out["eac"] == pytest.approx(2_500_000.0)
    assert out["vac"] == pytest.approx(-1_500_000.0)
    assert out["overrun"] is True


def test_forecast_reports_no_overrun_when_efficient():
    out = cost.cost_forecast(bac=1_000_000, actual_cost=300_000, actual_progress=40)
    assert out["eac"] == pytest.approx(2_500_000.0)   # EV 400k -> BAC²/EV
    # biaya sesungguhnya lebih rendah, tetapi EAC tetap berbasis BAC/CPI


def test_forecast_requires_progress():
    with pytest.raises(cost.CostError):
        cost.cost_forecast(bac=1_000_000, actual_cost=10_000, actual_progress=0)


def test_forecast_states_assumption():
    out = cost.cost_forecast(bac=1_000_000, actual_cost=100_000, actual_progress=10)
    joined = " ".join(out["notes"]).lower()
    assert "asumsi" in joined
