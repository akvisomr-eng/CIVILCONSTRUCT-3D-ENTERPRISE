"""Uji modul EPM (#1): kejujuran identitas, keanggotaan, patroli tenant.

Yang diuji di sini bukan "apakah fungsinya mengembalikan angka", melainkan
apakah modul **menolak** mengklaim keamanan yang tidak dimilikinya. Header
`X-Role: owner` tanpa token harus dilaporkan sebagai belum terverifikasi —
bila tes ini gagal, layar akan menampilkan jaminan palsu.
"""
from __future__ import annotations

import pytest

from cengine import epm, rbac

OWNER_HEADER = {
    "X-User-Id": "rina",
    "X-Organization-Id": "org-A",
    "X-Role": "owner",
}


# ---------------------------------------------------------------------------
# Tingkat kepercayaan identitas
# ---------------------------------------------------------------------------
def test_header_only_identity_is_not_verified():
    """Header lengkap tanpa token TIDAK boleh dianggap terverifikasi."""
    c = epm.identity_trust(OWNER_HEADER)
    assert c.verified is False
    assert c.trust == epm.TRUST_HEADER
    assert c.role == "owner"  # peran dibaca, tetapi jaminannya dinyatakan


def test_header_only_identity_detail_states_the_risk():
    """Keterangan harus menyebut bahwa header dapat dipalsukan."""
    c = epm.identity_trust(OWNER_HEADER)
    assert "dipalsukan" in c.detail or "BUKAN jaminan" in c.detail


def test_bearer_token_raises_trust_level():
    c = epm.identity_trust({**OWNER_HEADER, "Authorization": "Bearer abc.def.ghi"})
    assert c.verified is True
    assert c.trust == epm.TRUST_VERIFIED


def test_anonymous_when_headers_missing():
    c = epm.identity_trust({})
    assert c.user_id is None
    assert c.trust == "anonim"
    assert c.verified is False
    assert c.permissions == []


def test_partial_headers_name_what_is_missing():
    c = epm.identity_trust({"X-User-Id": "rina"})
    assert c.user_id is None
    assert "X-Organization-Id" in c.detail
    assert "X-Role" in c.detail


def test_unknown_role_is_rejected_not_shrunk_to_viewer():
    """Peran asing harus ditolak, bukan diam-diam diturunkan jadi viewer."""
    c = epm.identity_trust({
        "X-User-Id": "rina", "X-Organization-Id": "org-A", "X-Role": "superadmin",
    })
    assert c.user_id is None
    assert "peran sah" in c.detail
    for role in rbac.ROLE_ORDER:
        assert role in c.detail


def test_permissions_mirror_rbac_and_deny_by_default():
    c = epm.identity_trust({**OWNER_HEADER, "X-Role": "viewer"})
    assert "proyek:read" in c.permissions
    assert "proyek:delete" not in c.permissions


def test_identity_check_serialises_all_fields():
    d = epm.identity_trust(OWNER_HEADER).as_dict()
    assert set(d) == {
        "user_id", "organization_id", "role", "trust",
        "verified", "permissions", "detail",
    }
    assert d["verified"] is False


# ---------------------------------------------------------------------------
# Validasi masukan anggota
# ---------------------------------------------------------------------------
def test_validate_member_accepts_and_normalises():
    out = epm.validate_member_input(
        user_id="  budi  ", role="  ENGINEER ", organization_id=" org-A ")
    assert out == {"user_id": "budi", "role": "engineer", "organization_id": "org-A"}


def test_validate_member_rejects_short_id():
    with pytest.raises(ValueError, match="minimal 3 karakter"):
        epm.validate_member_input(user_id="ab", role="viewer", organization_id="org-A")


def test_validate_member_rejects_spaces_in_id():
    with pytest.raises(ValueError, match="spasi"):
        epm.validate_member_input(user_id="ri na", role="viewer", organization_id="org-A")


def test_validate_member_rejects_unknown_role():
    with pytest.raises(ValueError, match="role tidak dikenal"):
        epm.validate_member_input(user_id="rina", role="root", organization_id="org-A")


def test_validate_member_rejects_duplicate():
    with pytest.raises(ValueError, match="sudah menjadi anggota"):
        epm.validate_member_input(
            user_id="rina", role="viewer", organization_id="org-A",
            existing=["rina", "budi"],
        )


def test_validate_member_requires_organization():
    with pytest.raises(ValueError, match="organization_id wajib"):
        epm.validate_member_input(user_id="rina", role="viewer", organization_id="   ")


# ---------------------------------------------------------------------------
# Keanggotaan efektif
# ---------------------------------------------------------------------------
def test_membership_returns_own_organization():
    assert epm.resolve_membership("rina", "org-A", {"rina": "org-A"}) == "org-A"


def test_membership_ignores_requested_organization_for_stranger():
    """Pengguna tak dikenal tidak boleh mendapat organisasi yang diminta."""
    assert epm.resolve_membership("maling", "org-A", {"rina": "org-A"}) is None


def test_membership_refuses_switching_organization_by_parameter():
    """Berpindah tenant harus lewat keanggotaan, bukan parameter permintaan."""
    assert epm.resolve_membership("rina", "org-B", {"rina": "org-A"}) is None


def test_membership_without_registry_is_none():
    assert epm.resolve_membership("rina", "org-A", None) is None


# ---------------------------------------------------------------------------
# Patroli isolasi tenant
# ---------------------------------------------------------------------------
def test_tenant_audit_passes_when_all_belong_to_org():
    rows = [{"id": "p1", "organization_id": "org-A"}, {"id": "p2", "organization_id": "org-A"}]
    r = epm.tenant_audit(rows, "org-A")
    assert r["checked"] == 2
    assert r["violation_count"] == 0
    assert r["isolated"] is True


def test_tenant_audit_flags_other_organization():
    rows = [{"id": "p1", "organization_id": "org-A"}, {"id": "p2", "organization_id": "org-B"}]
    r = epm.tenant_audit(rows, "org-A")
    assert r["checked"] == 2
    assert r["isolated"] is False
    assert r["violations"][0]["id"] == "p2"
    assert "org-B" in r["violations"][0]["reason"]


def test_tenant_audit_treats_missing_org_as_violation():
    """Entitas tanpa tenant TIDAK dianggap milik bersama."""
    r = epm.tenant_audit([{"id": "p1"}, {"id": "p2", "organization_id": ""}], "org-A")
    assert r["violation_count"] == 2
    assert all(v["found_organization_id"] is None for v in r["violations"])
    assert all("tanpa organization_id" in v["reason"] for v in r["violations"])


def test_tenant_audit_requires_organization():
    with pytest.raises(ValueError, match="organization_id wajib"):
        epm.tenant_audit([], "")


def test_tenant_audit_reports_that_it_is_not_a_full_scan():
    r = epm.tenant_audit([], "org-A")
    joined = " ".join(r["notes"]).lower()
    assert "bukan pemindaian" in joined
