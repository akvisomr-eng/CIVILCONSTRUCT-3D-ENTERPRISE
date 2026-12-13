"""Tes pengadaan: yang murah belum tentu menang, dan tanggal ambigu ditolak.

Dua hal yang dijaga di sini menentukan uang perusahaan:

1. **Penolakan bersyarat.** Penawaran lebih murah yang tidak memenuhi syarat
   TIDAK boleh menang. Kalau logika ini salah, sistem memilih vendor yang
   belum diverifikasi atau sudah kedaluwarsa — dan itu tidak terlihat di
   laporan karena harganya justru paling rendah.
2. **Tanggal tidak ambigu.** ``12-12-2026`` adalah tiga bagian angka; tanpa
   pemeriksaan tahun 4 digit ia lolos dan bisa dibaca terbalik, membuat
   penawaran yang masih berlaku dianggap kedaluwarsa (atau sebaliknya).
"""
from __future__ import annotations

import pytest

from cengine import procurement as p


def _vendor(vid="V1", registered="2026-10-01"):
    return p.Vendor(id=vid, name=f"Vendor {vid}", source="tender", registered=registered)


def test_cheapest_unregistered_vendor_loses():
    """Harga terendah dari vendor belum terverifikasi TIDAK boleh menang."""
    vendors = [_vendor("V1"), p.Vendor(id="V3", name="Murah", source="", registered="")]
    offers = [
        p.Offer("V3", "BJ-01", 11_000_000, 20, "2026-12-31"),   # termurah
        p.Offer("V1", "BJ-01", 12_500_000, 20, "2026-12-15"),
    ]
    r = p.evaluate_offers(vendors, offers, as_of="2026-12-12")
    assert r["winners"]["BJ-01"]["vendor_id"] == "V1"
    assert r["winners"]["BJ-01"]["unit_price"] == 12_500_000
    assert any("diverifikasi" in x["reason"] for x in r["rejected"])


def test_expired_offer_loses_even_if_cheaper():
    vendors = [_vendor("V1"), _vendor("V2")]
    offers = [
        p.Offer("V2", "BJ-01", 12_000_000, 20, "2026-11-30"),   # kedaluwarsa
        p.Offer("V1", "BJ-01", 12_500_000, 20, "2026-12-15"),
    ]
    r = p.evaluate_offers(vendors, offers, as_of="2026-12-12")
    assert r["winners"]["BJ-01"]["vendor_id"] == "V1"
    assert any("kedaluwarsa" in x["reason"] for x in r["rejected"])


def test_offer_short_of_required_quantity_loses():
    vendors = [_vendor("V1"), _vendor("V2")]
    offers = [
        p.Offer("V2", "BT-01", 820_000, 60, "2026-12-20"),
        p.Offer("V1", "BT-01", 850_000, 100, "2026-12-20"),
    ]
    r = p.evaluate_offers(vendors, offers, as_of="2026-12-12",
                          required={"BT-01": 100})
    assert r["winners"]["BT-01"]["vendor_id"] == "V1"
    assert any("kurang dari kebutuhan" in x["reason"] for x in r["rejected"])


def test_item_without_valid_offer_is_reported_not_invented():
    r = p.evaluate_offers([_vendor("V1")], [], as_of="2026-12-12")
    assert r["winners"] == {}
    assert r["items_without_valid_offer"] == []  # tidak ada penawaran sama sekali
    r2 = p.evaluate_offers([p.Vendor(id="V9", name="x")],
                           [p.Offer("V9", "X", 1000, 1, "2026-12-31")],
                           as_of="2026-12-12")
    assert r2["winners"] == {}
    assert r2["items_without_valid_offer"] == ["X"]


@pytest.mark.parametrize("buruk", ["12-12-2026", "2026-13-01", "2026-12-32", "20261212"])
def test_ambiguous_or_invalid_dates_rejected(buruk):
    with pytest.raises(p.ProcurementError):
        p.evaluate_offers([], [], as_of=buruk)


def test_po_arithmetic_matches_hand_calculation():
    """subtotal 335jt, overhead 3%, PPN 11% -> 383.005.500 (dihitung tangan)."""
    lines = [
        p.PoLine("BJ-01", "Baja", "kg", 20, 12_500_000, "V1"),
        p.PoLine("BT-01", "Beton", "m3", 100, 850_000, "V1"),
    ]
    po = p.build_po(lines, tax_percent=11, overhead_percent=3)
    assert po["subtotal"] == 335_000_000
    assert po["overhead"] == 10_050_000
    assert po["before_tax"] == 345_050_000
    assert po["tax"] == 37_955_500
    assert po["total"] == 383_005_500


def test_receipt_shortfall_is_not_treated_as_complete():
    lines = [p.PoLine("BT-01", "Beton", "m3", 100, 850_000, "V1")]
    rec = p.reconcile_receipt(lines, [p.Receipt("BT-01", "V1", 70, "2026-12-05")])
    assert rec["complete"] is False
    assert rec["short_lines"] == 1
    assert rec["received_value"] == 59_500_000
    assert rec["outstanding"] == 25_500_000


def test_terms_must_total_exactly_100_percent():
    with pytest.raises(p.ProcurementError):
        p.payment_schedule(1e8, [p.Term("A", 50), p.Term("B", 40)])
    ok = p.payment_schedule(1e8, [p.Term("A", 50), p.Term("B", 50)])
    assert ok["scheduled"] == 1e8
    assert ok["rounding_residual"] == 0


def test_cashflow_rejects_future_receipt_as_realisation():
    with pytest.raises(p.ProcurementError):
        p.cashflow(1e6, [("2027-01-05", 1e5)], as_of="2026-12-12")


def test_agent_procurement_reports_rejections():
    """Agen membaca penolakan mesin; angka tidak dikarang."""
    from cengine import agent_modules  # noqa: F401 - daftarkan agen
    from cengine.agents import get_agent

    engine = {"evaluated": 5, "accepted": 2, "rejected_count": 3,
              "items_without_valid_offer": [], "winners": {}}
    rep = get_agent("procurement").run({"engine": engine})
    kunci = {f.key: f.value for f in rep.findings}
    assert kunci["rejected"] == 3
    assert kunci["evaluated"] == 5
