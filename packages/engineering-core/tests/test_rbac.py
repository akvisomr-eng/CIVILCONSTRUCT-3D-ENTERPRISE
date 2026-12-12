"""Verifikasi aturan otorisasi — termasuk kasus yang HARUS ditolak.

Tes penolakan sama pentingnya dengan tes izin: sistem yang mengizinkan
segalanya akan lulus semua tes "boleh", jadi setiap peran diuji terhadap
izin yang tidak dimilikinya.
"""
from __future__ import annotations

import pytest

from cengine import rbac
from cengine.rbac import Forbidden, Principal


def _p(role: str = "engineer", org: str = "org-1", user: str = "u-1") -> Principal:
    return Principal(user_id=user, organization_id=org, role=role)


# ---------------------------------------------------------------------------
# Izin dasar
# ---------------------------------------------------------------------------
def test_viewer_can_read_but_not_write():
    v = _p("viewer")
    assert rbac.can(v, "proyek:read") is True
    assert rbac.can(v, "proyek:write") is False
    assert rbac.can(v, "proyek:delete") is False


def test_engineer_can_write_but_not_delete():
    e = _p("engineer")
    assert rbac.can(e, "proyek:write") is True
    assert rbac.can(e, "proyek:version") is True
    assert rbac.can(e, "proyek:delete") is False
    assert rbac.can(e, "audit:read") is False


def test_admin_can_delete_and_read_audit_but_not_own_organization():
    a = _p("admin")
    assert rbac.can(a, "proyek:delete") is True
    assert rbac.can(a, "audit:read") is True
    assert rbac.can(a, "anggota:write") is True
    # Pemisahan tugas: hanya owner yang boleh mengubah organisasi.
    assert rbac.can(a, "organisasi:write") is False


def test_owner_has_every_registered_permission():
    o = _p("owner")
    for perm in rbac.PERMISSIONS:
        assert rbac.can(o, perm) is True, perm


# ---------------------------------------------------------------------------
# Deny by default
# ---------------------------------------------------------------------------
def test_unknown_role_is_denied_everything():
    x = _p("superuser")
    assert x.is_valid() is False
    for perm in rbac.PERMISSIONS:
        assert rbac.can(x, perm) is False


def test_unknown_permission_is_denied_even_for_owner():
    """Izin di luar daftar tidak pernah diberikan, sekalipun oleh owner.

    Ini mencegah salah ketik seperti 'proyek:delet' menjadi izin liar.
    """
    o = _p("owner")
    assert rbac.can(o, "proyek:delet") is False
    assert rbac.can(o, "billing:write") is False


def test_none_principal_is_denied():
    assert rbac.can(None, "proyek:read") is False


def test_empty_identity_is_invalid():
    assert _p(user="").is_valid() is False
    assert _p(org="").is_valid() is False
    assert rbac.can(_p(user=""), "proyek:read") is False


# ---------------------------------------------------------------------------
# require(): galat yang menjelaskan sebabnya
# ---------------------------------------------------------------------------
def test_require_raises_with_reason_for_missing_permission():
    with pytest.raises(Forbidden) as exc:
        rbac.require(_p("viewer"), "proyek:write")
    assert "viewer" in str(exc.value)
    assert "proyek:write" in str(exc.value)


def test_require_raises_for_unknown_permission():
    with pytest.raises(Forbidden) as exc:
        rbac.require(_p("owner"), "tidak:ada")
    assert "tidak dikenal" in str(exc.value)


def test_require_raises_for_invalid_identity():
    with pytest.raises(Forbidden) as exc:
        rbac.require(None, "proyek:read")
    assert "Identitas" in str(exc.value)


def test_require_passes_for_granted_permission():
    rbac.require(_p("owner"), "proyek:delete")  # tidak melempar


# ---------------------------------------------------------------------------
# Isolasi tenant
# ---------------------------------------------------------------------------
def test_same_tenant_allows_own_organization():
    assert rbac.same_tenant(_p(org="org-1"), "org-1") is True
    assert rbac.same_tenant(_p(org="org-1"), "org-2") is False


def test_cross_tenant_is_forbidden_even_for_owner():
    """Owner tetap tidak boleh menyentuh organisasi lain."""
    with pytest.raises(Forbidden) as exc:
        rbac.require_tenant(_p("owner", org="org-1"), "org-2")
    assert "lintas organisasi" in str(exc.value)


def test_missing_organization_is_forbidden():
    with pytest.raises(Forbidden):
        rbac.require_tenant(_p(org="org-1"), "")


def test_tenant_check_rejects_anonymous():
    assert rbac.same_tenant(None, "org-1") is False


# ---------------------------------------------------------------------------
# Hierarki peran
# ---------------------------------------------------------------------------
def test_role_hierarchy():
    assert rbac.role_at_least("admin", "engineer") is True
    assert rbac.role_at_least("engineer", "admin") is False
    assert rbac.role_at_least("owner", "owner") is True
    assert rbac.role_at_least("viewer", "viewer") is True


def test_unknown_role_is_not_at_least_anything():
    assert rbac.role_at_least("ghost", "viewer") is False


def test_permissions_for_is_sorted_and_empty_for_unknown():
    perms = rbac.permissions_for("engineer")
    assert perms == sorted(perms)
    assert rbac.permissions_for("ghost") == []


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
def test_audit_event_records_actor_and_tenant():
    ev = rbac.audit_event(_p("engineer", org="org-7", user="rina"), "proyek:create", "proyek", "p-9")
    row = ev.as_row()
    assert row["actor"] == "rina"
    assert row["organization_id"] == "org-7"
    assert row["action"] == "proyek:create"
    assert row["entity_id"] == "p-9"


def test_audit_event_for_anonymous_still_recorded():
    """Percobaan tak teridentifikasi tetap meninggalkan jejak."""
    row = rbac.audit_event(None, "proyek:delete", "proyek", "p-1").as_row()
    assert row["actor"] == "anon"
    assert row["organization_id"] == ""


def test_audit_detail_wrapped_as_json_object():
    """Kolom `detail` bertipe jsonb, jadi tidak boleh string telanjang."""
    row = rbac.audit_event(_p(), "proyek:update", "proyek", detail="nama diubah").as_row()
    assert isinstance(row["detail"], dict)
    assert row["detail"]["note"] == "nama diubah"


def test_audit_without_detail_is_empty_object():
    row = rbac.audit_event(_p(), "proyek:read", "proyek").as_row()
    assert row["detail"] == {}


# ---------------------------------------------------------------------------
# Identitas dari header
# ---------------------------------------------------------------------------
def test_headers_are_case_insensitive():
    p = rbac.principal_from_headers({
        "X-User-Id": "u-5", "x-organization-id": "org-3", "X-ROLE": "admin",
    })
    assert p is not None
    assert p.role == "admin"
    assert p.organization_id == "org-3"


def test_incomplete_headers_yield_no_principal():
    """Tanpa peran, jangan diam-diam memberi peran default."""
    assert rbac.principal_from_headers({"X-User-Id": "u", "X-Organization-Id": "o"}) is None
    assert rbac.principal_from_headers({}) is None


def test_unknown_role_in_header_yields_no_principal():
    assert rbac.principal_from_headers({
        "X-User-Id": "u", "X-Organization-Id": "o", "X-Role": "root",
    }) is None


def test_whitespace_in_headers_is_trimmed():
    p = rbac.principal_from_headers({
        "X-User-Id": "  u-1  ", "X-Organization-Id": " org-1 ", "X-Role": " viewer ",
    })
    assert p is not None
    assert p.user_id == "u-1"
    assert p.organization_id == "org-1"
    assert p.role == "viewer"
