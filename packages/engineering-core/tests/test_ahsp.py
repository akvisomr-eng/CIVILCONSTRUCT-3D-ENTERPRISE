"""Tes master data harga, AHSP, angkutan, dan RAB.

Yang diuji bukan hanya "fungsi berjalan", tetapi aturan produk:
    * tidak ada harga tanpa sumber & tanggal,
    * tidak ada koefisien tanpa AHSP bersumber,
    * tidak ada baris tanpa harga yang dianggap nol,
    * berat angkutan dihitung, tidak ditebak.
"""
from __future__ import annotations

import pytest

from cengine import ahsp


SRC = "AHSP uji — dokumen internal"
DAY = "2026-03-01"


def _master(**kw) -> ahsp.PriceMaster:
    base = dict(
        materials=[ahsp.Material("SMN", "Semen", "kg", 1500.0, SRC, DAY)],
        wages=[ahsp.Wage("PKK", "Pekerja", 100000.0, SRC, DAY)],
        tools=[ahsp.Tool("MXR", "Mixer", 50000.0, SRC, DAY)],
        transports=[ahsp.Transport("TRK", "Truk", 1000.0, 10000.0, SRC, DAY)],
    )
    base.update(kw)
    return ahsp.PriceMaster(**base)


# ---- penegakan sumber & tanggal -------------------------------------------

def test_material_without_source_is_rejected():
    with pytest.raises(ahsp.PriceError, match="sumber"):
        ahsp.Material("SMN", "Semen", "kg", 1500.0, "  ", DAY)


def test_material_without_date_is_rejected():
    with pytest.raises(ahsp.PriceError, match="ISO"):
        ahsp.Material("SMN", "Semen", "kg", 1500.0, SRC, "01-03-2026")


def test_material_zero_price_is_rejected():
    with pytest.raises(ahsp.PriceError, match="positif"):
        ahsp.Material("SMN", "Semen", "kg", 0.0, SRC, DAY)


def test_wage_zero_rate_is_rejected():
    with pytest.raises(ahsp.PriceError):
        ahsp.Wage("PKK", "Pekerja", 0.0, SRC, DAY)


def test_transport_all_zero_rates_is_rejected():
    """Tarif nol bukan tarif — angkutan gratis akan menyembunyikan biaya."""
    with pytest.raises(ahsp.PriceError, match="tarif"):
        ahsp.Transport("TRK", "Truk", 0.0, 0.0, SRC, DAY)


def test_duplicate_code_is_rejected():
    with pytest.raises(ahsp.PriceError, match="ganda"):
        ahsp.PriceMaster(materials=[
            ahsp.Material("SMN", "Semen", "kg", 1500.0, SRC, DAY),
            ahsp.Material("SMN", "Semen lain", "kg", 1600.0, SRC, DAY),
        ])


# ---- AHSP: komponen wajib --------------------------------------------------

def test_ahsp_without_components_is_rejected():
    with pytest.raises(ahsp.PriceError, match="koefisien kosong"):
        ahsp.AhspItem("A", "Kosong", "m3", [], SRC, DAY)


def test_ahsp_without_source_is_rejected():
    with pytest.raises(ahsp.PriceError, match="sumber AHSP"):
        ahsp.AhspItem("A", "X", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], "", DAY)


def test_ahsp_transport_without_distance_is_rejected():
    """Ada angkutan tetapi jarak 0 km = biaya angkut nol yang menyesatkan."""
    with pytest.raises(ahsp.PriceError, match="jarak"):
        ahsp.AhspItem("A", "X", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)],
                      SRC, DAY, transport_code="TRK", haul_km=0.0)


def test_component_unknown_kind_rejected():
    with pytest.raises(ahsp.PriceError, match="tidak dikenal"):
        ahsp.ResourceUse("mesin", "SMN", 1.0)


# ---- HSP: aritmetika -------------------------------------------------------

def test_hsp_sums_material_wage_tool():
    item = ahsp.AhspItem("A", "Pekerjaan", "m3", [
        ahsp.ResourceUse("bahan", "SMN", 2.0),     # 2 × 1500 = 3000
        ahsp.ResourceUse("upah", "PKK", 0.5),      # 0.5 × 100000 = 50000
        ahsp.ResourceUse("alat", "MXR", 0.1),      # 0.1 × 50000 = 5000
    ], SRC, DAY)
    h = ahsp.compute_hsp(item, _master())
    assert h.subtotal_material == pytest.approx(3000.0)
    assert h.subtotal_wage == pytest.approx(50000.0)
    assert h.subtotal_tool == pytest.approx(5000.0)
    assert h.total == pytest.approx(58000.0)


def test_hsp_applies_overhead_after_base():
    item = ahsp.AhspItem("A", "Pekerjaan", "m3",
                         [ahsp.ResourceUse("bahan", "SMN", 1.0)],
                         SRC, DAY, overhead_pct=10.0)
    h = ahsp.compute_hsp(item, _master())
    assert h.overhead == pytest.approx(150.0)
    assert h.total == pytest.approx(1650.0)


def test_hsp_applies_material_loss_but_not_to_price():
    """Susut menambah KUANTITAS yang dibeli, bukan harga satuan bahan."""
    m = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen", "kg", 1000.0, SRC, DAY, loss_pct=5.0)])
    item = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 10.0)], SRC, DAY)
    h = ahsp.compute_hsp(item, m)
    assert h.lines[0]["quantity"] == pytest.approx(10.5)
    assert h.lines[0]["unit_price"] == pytest.approx(1000.0)
    assert h.total == pytest.approx(10500.0)


def test_missing_price_fails_loudly_not_as_zero():
    """Aturan inti: komponen tanpa harga = GAGAL, bukan dianggap nol."""
    item = ahsp.AhspItem("A", "P", "m3", [
        ahsp.ResourceUse("bahan", "SMN", 1.0),
        ahsp.ResourceUse("bahan", "TIDAK-ADA", 3.0),
    ], SRC, DAY)
    with pytest.raises(ahsp.PriceError, match="TIDAK-ADA"):
        ahsp.compute_hsp(item, _master())


# ---- angkutan --------------------------------------------------------------

def test_litre_is_converted_to_cubic_metre():
    """Regresi: 215 liter air pernah dihitung 215 ton (30× terlalu berat)."""
    m = ahsp.PriceMaster(materials=[
        ahsp.Material("AIR", "Air", "ltr", 25.0, SRC, DAY, density_kg_m3=1000.0)])
    assert ahsp.material_tonnes(m.materials["AIR"], 215.0) == pytest.approx(0.215)
    assert ahsp.material_tonnes(m.materials["AIR"], 1000.0) == pytest.approx(1.0)


def test_cubic_metre_uses_density():
    m = ahsp.Material("PSR", "Pasir", "m3", 285000.0, SRC, DAY, density_kg_m3=1600.0)
    assert ahsp.material_tonnes(m, 2.0) == pytest.approx(3.2)


def test_kg_material_tonnes():
    m = ahsp.Material("SMN", "Semen", "kg", 1500.0, SRC, DAY)
    assert ahsp.material_tonnes(m, 2500.0) == pytest.approx(2.5)


def test_transport_cost_formula_is_visible():
    """biaya = ton × km × tarif + ton × bongkar/muat."""
    item = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 1000.0)],
                         SRC, DAY, transport_code="TRK", haul_km=10.0)
    h = ahsp.compute_hsp(item, _master())
    # 1000 kg = 1 ton; 1 × 10 × 1000 + 1 × 10000 = 20000
    assert h.tonnage == pytest.approx(1.0)
    assert h.transport_cost == pytest.approx(20000.0)
    assert any(l["kind"] == "angkutan" for l in h.lines)


def test_transport_without_known_weight_is_rejected():
    """Berat tidak ditebak: bahan m2 tanpa massa jenis tidak bisa diangkut."""
    m = ahsp.PriceMaster(
        materials=[ahsp.Material("BKR", "Bekisting", "m2", 90000.0, SRC, DAY)],
        transports=[ahsp.Transport("TRK", "Truk", 1000.0, 0.0, SRC, DAY)])
    item = ahsp.AhspItem("A", "P", "m2", [ahsp.ResourceUse("bahan", "BKR", 1.0)],
                         SRC, DAY, transport_code="TRK", haul_km=5.0)
    with pytest.raises(ahsp.PriceError, match="Berat tidak ditebak"):
        ahsp.compute_hsp(item, m)


def test_transport_cost_share_is_plausible_for_demo_concrete():
    """Penjaga regresi: angkutan beton tidak boleh mendominasi HSP.

    Sebelum bug liter→ton diperbaiki, angkutan mencapai 78% dari HSP.
    """
    m = ahsp.demo_master()
    h = ahsp.compute_hsp(ahsp.demo_ahsp()[0], m)
    share = h.transport_cost / h.total
    assert 0.0 < share < 0.20, f"porsi angkutan {share:.1%} tidak wajar"
    assert 2.0 < h.tonnage < 3.0, f"massa beton {h.tonnage:.2f} ton/m³ tidak wajar"


# ---- RAB -------------------------------------------------------------------

def test_rab_multiplies_volume_by_hsp():
    m = _master()
    item = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 2.0)], SRC, DAY)
    rab = ahsp.rab_from_ahsp([item], m, {"A": 3.0})
    assert rab["subtotal"] == pytest.approx(3.0 * 3000.0)
    assert rab["complete"] is True


def test_rab_reports_items_without_volume_instead_of_dropping():
    m = _master()
    a = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    b = ahsp.AhspItem("B", "Q", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    rab = ahsp.rab_from_ahsp([a, b], m, {"A": 1.0})
    assert rab["items_without_volume"] == ["B"]
    assert rab["complete"] is False
    row = [r for r in rab["rows"] if r["code"] == "B"][0]
    assert row["amount"] is None and row["status"] == "volume belum diisi"


def test_rab_negative_volume_rejected():
    m = _master()
    item = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    with pytest.raises(ahsp.PriceError, match="negatif"):
        ahsp.rab_from_ahsp([item], m, {"A": -2.0})


# ---- master data & demo ----------------------------------------------------

def test_master_roundtrip_dict():
    m = _master()
    back = ahsp.PriceMaster.from_dict(m.as_dict())
    assert set(back.materials) == set(m.materials)
    assert back.transports["TRK"].rate_ton_km == pytest.approx(1000.0)


def test_master_reports_no_missing_sources_when_valid():
    assert _master().missing_sources() == []


def test_demo_data_is_labelled_synthetic():
    m = ahsp.demo_master()
    for item in list(m.materials.values()) + list(m.wages.values()):
        assert "SINTETIS" in item.source.upper()
    for it in ahsp.demo_ahsp():
        assert "SINTETIS" in it.source.upper()


def test_date_error_explains_what_was_read():
    """'01-03-2026' terbaca tahun 1 — pesan harus menyebut itu, bukan diam."""
    with pytest.raises(ahsp.PriceError, match="terbaca tahun 1"):
        ahsp.Material("S", "X", "kg", 1.0, SRC, "01-03-2026")


def test_wbs_groups_sum_to_subtotal():
    m = _master()
    a = ahsp.AhspItem("A", "Galian", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    b = ahsp.AhspItem("B", "Beton", "m3", [ahsp.ResourceUse("bahan", "SMN", 2.0)], SRC, DAY)
    out = ahsp.rab_with_wbs([a, b], m, {"A": 2.0, "B": 1.0}, wbs={"A": "1", "B": "2"})
    total_groups = sum(g["subtotal"] for g in out["wbs_groups"])
    assert total_groups == pytest.approx(out["subtotal"])
    assert [g["wbs"] for g in out["wbs_groups"]] == ["1", "2"]


def test_wbs_unassigned_items_are_reported():
    m = _master()
    a = ahsp.AhspItem("A", "Galian", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    b = ahsp.AhspItem("B", "Beton", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    out = ahsp.rab_with_wbs([a, b], m, {"A": 1.0, "B": 1.0}, wbs={"A": "1"})
    assert out["unassigned_wbs"] == ["B"]
    assert out["wbs_groups"][-1]["wbs"] == "BELUM-DIKELOMPOKKAN"


def test_ppn_applied_on_subtotal():
    m = _master()
    a = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    out = ahsp.rab_with_wbs([a], m, {"A": 10.0}, ppn_pct=11.0)
    assert out["ppn"] == pytest.approx(out["subtotal"] * 0.11)
    assert out["grand_total"] == pytest.approx(out["subtotal"] * 1.11)


def test_ppn_states_it_only_covers_known_volumes():
    m = _master()
    a = ahsp.AhspItem("A", "P", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    b = ahsp.AhspItem("B", "Q", "m3", [ahsp.ResourceUse("bahan", "SMN", 1.0)], SRC, DAY)
    out = ahsp.rab_with_wbs([a, b], m, {"A": 1.0}, ppn_pct=11.0)
    assert "sudah diisi" in out["tax_note"]


# ---- kesegaran harga -------------------------------------------------------

def test_fresh_prices_pass():
    m = _master()
    out = ahsp.price_freshness(m, "2026-03-15", max_age_days=90)
    assert out["ok"] is True
    assert out["stale_count"] == 0


def test_stale_price_is_reported_with_age():
    m = _master()
    out = ahsp.price_freshness(m, "2026-09-01", max_age_days=90)
    assert out["ok"] is False
    assert out["stale_count"] == 4
    assert out["stale"][0]["age_days"] == 184
    assert "perlu diperbarui" in out["message"]


def test_future_dated_price_is_rejected_not_silently_accepted():
    """Harga bertanggal masa depan = belum berlaku; harus ditolak."""
    m = _master()
    with pytest.raises(ahsp.PriceError, match="masa depan"):
        ahsp.price_freshness(m, "2026-01-01")


def test_freshness_message_counts_entries():
    m = _master()
    out = ahsp.price_freshness(m, "2027-03-01", max_age_days=30)
    assert out["total_entries"] == 4
    assert f"{out['stale_count']} dari 4" in out["message"]
