"""Tes riwayat versi master data harga.

Fokus: riwayat harus benar-benar mencatat PERUBAHAN NYATA — bukan sekadar
menyimpan snapshot. Versi kosong ditolak, penghapusan entri terlihat, dan
perubahan sumber/tanggal ikut tercatat meski harganya sama.
"""
from __future__ import annotations

import pytest

from cengine import ahsp, price_history as ph

SRC = "kontrak uji"
DAY = "2026-02-01"


def _materials(**prices) -> ahsp.PriceMaster:
    return ahsp.PriceMaster(materials=[
        ahsp.Material(code, code.title(), "kg", price, SRC, DAY)
        for code, price in prices.items()
    ])


def _v(master, version=None) -> ph.PriceVersion:
    return ph.PriceVersion(version or 1, "2026-02-01T00:00:00Z", "budi", "uji", master)


# ---- diff -----------------------------------------------------------------

def test_first_version_records_every_entry_as_added():
    m = _materials(SMN=1450, PSR=285000)
    changes = ph.diff_masters(None, m)
    assert len(changes) == 2
    assert all(c.kind == "ditambah" for c in changes)


def test_price_change_is_detected_with_before_after():
    before = _materials(SMN=1450)
    after = _materials(SMN=1520)
    changes = ph.diff_masters(before, after)
    assert len(changes) == 1
    c = changes[0]
    assert (c.kind, c.entity, c.code, c.field) == ("diubah", "material", "SMN", "unit_price")
    assert c.before == 1450 and c.after == 1520


def test_unrelated_entries_are_not_reported():
    before = _materials(SMN=1450, PSR=285000)
    after = _materials(SMN=1520, PSR=285000)
    changes = ph.diff_masters(before, after)
    assert [c.code for c in changes] == ["SMN"]


def test_removed_entry_is_visible():
    before = _materials(SMN=1450, PSR=285000)
    after = _materials(SMN=1450)
    changes = ph.diff_masters(before, after)
    assert len(changes) == 1
    assert changes[0].kind == "dihapus" and changes[0].code == "PSR"


def test_source_change_counts_even_when_price_same():
    """Harga sama tetapi sumber dicabut tetap perubahan yang berarti."""
    before = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen", "kg", 1450, "kontrak A", DAY)])
    after = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen", "kg", 1450, "vendor B", DAY)])
    changes = ph.diff_masters(before, after)
    assert len(changes) == 1
    assert changes[0].field == "source"


def test_loss_pct_change_detected():
    before = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen", "kg", 1450, SRC, DAY, loss_pct=0)])
    after = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen", "kg", 1450, SRC, DAY, loss_pct=5)])
    assert [c.field for c in ph.diff_masters(before, after)] == ["loss_pct"]


def test_no_change_gives_empty_diff():
    m = _materials(SMN=1450)
    assert ph.diff_masters(_materials(SMN=1450), m) == []


def test_diff_covers_all_four_entities():
    before = ahsp.PriceMaster()
    after = ahsp.PriceMaster(
        materials=[ahsp.Material("SMN", "Semen", "kg", 1450, SRC, DAY)],
        wages=[ahsp.Wage("PKK", "Pekerja", 115000, SRC, DAY)],
        tools=[ahsp.Tool("MXR", "Mixer", 95000, SRC, DAY)],
        transports=[ahsp.Transport("TRK", "Truk", 1850, 12000, SRC, DAY)],
    )
    entities = {c.entity for c in ph.diff_masters(before, after)}
    assert entities == {"material", "upah", "alat", "angkutan"}


# ---- versi ----------------------------------------------------------------

def test_next_version_increments():
    h = [_v(_materials(SMN=1450))]
    nxt = ph.next_version(h, _materials(SMN=1520), "sari", "2026-03-01T00:00:00Z")
    assert nxt.version == 2
    assert len(nxt.changes) == 1


def test_identical_master_is_rejected():
    m = _materials(SMN=1450)
    with pytest.raises(ph.VersionError, match="tidak ada perubahan"):
        ph.next_version([_v(m)], _materials(SMN=1450), "sari", "2026-03-01T00:00:00Z")


def test_version_requires_author():
    with pytest.raises(ph.VersionError, match="pembuat"):
        ph.PriceVersion(1, "2026-02-01T00:00:00Z", "  ", "", _materials(SMN=1))


def test_version_number_must_be_positive():
    with pytest.raises(ph.VersionError):
        ph.PriceVersion(0, "2026-02-01T00:00:00Z", "budi", "", _materials(SMN=1))


def test_versions_are_never_overwritten():
    """Riwayat lama tetap utuh setelah versi baru ditambahkan."""
    v1 = _v(_materials(SMN=1450))
    h = [v1]
    v2 = ph.next_version(h, _materials(SMN=1520), "sari", "2026-03-01T00:00:00Z")
    h.append(v2)
    assert h[0].master.materials["SMN"].unit_price == 1450
    assert h[1].master.materials["SMN"].unit_price == 1520
    assert h[0].version == 1 and h[1].version == 2


def test_version_does_not_include_master_by_default():
    d = _v(_materials(SMN=1450)).as_dict()
    assert "master" not in d
    assert d["counts"]["materials"] == 1
    assert "master" in _v(_materials(SMN=1450)).as_dict(include_master=True)


# ---- ringkasan ------------------------------------------------------------

def test_summary_of_empty_history_is_honest():
    s = ph.summarize_history([])
    assert s["versions"] == 0
    assert "belum ada" in s["message"]


def test_summary_counts_versions_and_changes():
    h = [_v(_materials(SMN=1450))]
    h.append(ph.next_version(h, _materials(SMN=1520), "sari", "2026-03-01T00:00:00Z"))
    s = ph.summarize_history(h)
    assert s["versions"] == 2
    assert s["total_changes"] == 2      # 1 ditambah + 1 diubah
    assert s["latest"]["version"] == 2


def test_summary_finds_biggest_price_change_by_absolute_delta():
    """Yang dicari perubahan TERBESAR, bukan yang terakhir.

    v2: 1450 → 1520 (Δ +70). v3: 1520 → 1180 (Δ −340). Yang menentukan
    adalah v3 — penurunan tajam lebih penting bagi pembaca RAB daripada
    kenaikan kecil sebelumnya.
    """
    h = [_v(_materials(SMN=1450))]
    h.append(ph.next_version(h, _materials(SMN=1520), "sari", "2026-03-01T00:00:00Z"))
    h.append(ph.next_version(h, _materials(SMN=1180), "sari", "2026-04-01T00:00:00Z"))
    s = ph.summarize_history(h)
    assert s["biggest_price_change"]["delta"] == pytest.approx(-340.0)
    assert s["biggest_price_change"]["version"] == 3
    assert s["biggest_price_change"]["after"] == 1180


def test_summary_ignores_non_price_changes_for_biggest():
    before = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen", "kg", 1450, "kontrak A", DAY)])
    after = ahsp.PriceMaster(materials=[
        ahsp.Material("SMN", "Semen lain", "kg", 1450, "kontrak A", DAY)])
    h = [_v(before), ph.next_version([_v(before)], after, "sari", "2026-03-01T00:00:00Z")]
    s = ph.summarize_history(h)
    assert s["biggest_price_change"] is None


def test_demo_master_roundtrip_through_version():
    m = ahsp.demo_master()
    v = ph.PriceVersion(1, "2026-02-01T00:00:00Z", "budi", "awal", m)
    assert v.as_dict()["counts"]["materials"] == len(m.materials)
    assert len(v.changes) == sum(len(x) for x in (
        m.materials, m.wages, m.tools, m.transports))
