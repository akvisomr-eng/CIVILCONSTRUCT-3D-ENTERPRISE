"""Uji HTTP nyata untuk RBAC dan jejak audit (#1 Manajemen Proyek Perusahaan).

Penegasan penting di sini adalah **urutan**: penolakan otorisasi (401/403)
harus terjadi sebelum pemeriksaan ketersediaan penyimpanan (503). Bila
terbalik, deployment tanpa basis data akan menyamar sebagai "penyimpanan
belum dikonfigurasi" untuk setiap permintaan tak berizin — cacat yang pernah
benar-benar ada dan ditangkap oleh tes ini.
"""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api


def _req(port: int, method: str, path: str, payload=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        conn.request(method, path,
                     body=json.dumps(payload) if payload is not None else None,
                     headers=h)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)
    finally:
        conn.close()


ENGINEER = {"X-User-Id": "rina", "X-Organization-Id": "org-A", "X-Role": "engineer"}
VIEWER = {"X-User-Id": "budi", "X-Organization-Id": "org-A", "X-Role": "viewer"}
ADMIN = {"X-User-Id": "sari", "X-Organization-Id": "org-A", "X-Role": "admin"}


@pytest.fixture(scope="module")
def port():
    with running_api() as p:
        yield p


# ---------------------------------------------------------------------------
# Register peran
# ---------------------------------------------------------------------------
def test_roles_route_lists_all_four_roles(port):
    status, data = _req(port, "GET", "/api/epm/roles")
    assert status == 200
    assert [r["role"] for r in data["roles"]] == ["viewer", "engineer", "admin", "owner"]
    # Jumlah izin boleh bertambah (mis. harga:read/harga:write). Yang penting:
    # daftar izin lengkap dan memuat izin inti proyek.
    assert len(data["permissions"]) >= 8
    assert {"proyek:read", "proyek:write", "proyek:version", "proyek:delete",
            "audit:read", "anggota:read", "anggota:write", "organisasi:write"
            } <= set(data["permissions"])


def test_roles_route_states_deny_by_default(port):
    _, data = _req(port, "GET", "/api/epm/roles")
    assert any("deny by default" in n.lower() for n in data["notes"])


# ---------------------------------------------------------------------------
# Identitas
# ---------------------------------------------------------------------------
def test_whoami_without_identity_is_401(port):
    status, data = _req(port, "GET", "/api/epm/whoami")
    assert status == 401
    assert "X-User-Id" in data["detail"]


def test_whoami_returns_effective_permissions(port):
    status, data = _req(port, "GET", "/api/epm/whoami", headers=ENGINEER)
    assert status == 200
    assert data["principal"]["role"] == "engineer"
    # Engineer: proyek penuh, harga HANYA baca (pemisahan tugas).
    assert set(data["permissions"]) == {
        "proyek:read", "proyek:version", "proyek:write", "harga:read"}
    assert "harga:write" not in data["permissions"], (
        "engineer tidak boleh mengubah harga lalu menyetujui RAB-nya sendiri")


def test_unknown_role_is_rejected_not_defaulted(port):
    status, data = _req(port, "GET", "/api/epm/whoami",
                        headers={"X-User-Id": "x", "X-Organization-Id": "y",
                                 "X-Role": "root"})
    assert status == 401, "Peran tak dikenal tidak boleh diperlakukan sebagai anonim yang sah"


# ---------------------------------------------------------------------------
# Audit: akses ditolak berdasarkan peran
# ---------------------------------------------------------------------------
def test_engineer_cannot_read_audit(port):
    status, data = _req(port, "GET", "/api/epm/audit", headers=ENGINEER)
    assert status == 403
    assert "audit:read" in data["detail"]


def test_admin_may_read_audit_but_storage_is_unconfigured(port):
    """Admin lolos otorisasi; kegagalan yang tersisa hanyalah penyimpanan."""
    status, data = _req(port, "GET", "/api/epm/audit", headers=ADMIN)
    assert status == 503, "Admin seharusnya lolos izin, bukan 403"


# ---------------------------------------------------------------------------
# Urutan otorisasi vs ketersediaan penyimpanan
# ---------------------------------------------------------------------------
def test_viewer_write_is_403_not_503(port):
    """Regresi: dulu `_need_store()` dipanggil lebih dulu sehingga 503 menutupi 403."""
    status, data = _req(port, "POST", "/api/projects",
                        {"name": "X", "data": {}}, VIEWER)
    assert status == 403
    assert "proyek:write" in data["detail"]


def test_incomplete_identity_is_401_not_503(port):
    status, data = _req(port, "POST", "/api/projects", {"name": "X", "data": {}},
                        {"X-User-Id": "solo"})
    assert status == 401


def test_cross_tenant_write_is_403(port):
    status, data = _req(port, "POST", "/api/projects",
                        {"name": "X", "data": {}, "organization_id": "org-B"}, ENGINEER)
    assert status == 403
    assert "organisasi" in data["detail"]


def test_authorized_write_reaches_storage_layer(port):
    """Setelah izin lolos, kegagalan penyimpanan dilaporkan sebagai 503 apa adanya."""
    status, _ = _req(port, "POST", "/api/projects", {"name": "X", "data": {}}, ENGINEER)
    assert status == 503


def test_unauthenticated_demo_mode_still_works(port):
    """Tanpa header identitas, mode demonstrasi tetap berjalan (503 penyimpanan)."""
    status, _ = _req(port, "POST", "/api/projects", {"name": "X", "data": {}})
    assert status == 503


def test_missing_body_is_400_even_without_identity(port):
    status, data = _req(port, "POST", "/api/projects", None)
    assert status == 400
    assert "wajib" in data["detail"]


# ---------------------------------------------------------------------------
# Audit ditulis untuk penolakan
# ---------------------------------------------------------------------------
def test_audit_write_is_attempted_for_denials(port):
    """Penolakan harus tetap menghasilkan entri audit.

    Penyimpanan tidak tersedia di lingkungan tes, jadi yang dapat diperiksa
    adalah bahwa permintaan tetap dilayani (tidak melempar) — penulisan audit
    bersifat best-effort dan tidak boleh menggagalkan respons 403.
    """
    status, _ = _req(port, "POST", "/api/projects",
                     {"name": "X", "data": {}}, VIEWER)
    assert status == 403


# ---------------------------------------------------------------------------
# Isolasi tenant pada rute proyek
# ---------------------------------------------------------------------------
def test_list_projects_rejects_invalid_identity(port):
    """Header identitas tidak sah tidak boleh turun ke mode demonstrasi."""
    status, data = _req(port, "GET", "/api/projects",
                        headers={"X-User-Id": "saja"})
    assert status == 401


def test_list_projects_demo_mode_still_works(port):
    """Tanpa identitas, mode demonstrasi tetap berjalan (503 penyimpanan)."""
    status, _ = _req(port, "GET", "/api/projects")
    assert status == 503


def test_read_project_rejects_invalid_identity(port):
    status, _ = _req(port, "GET", "/api/projects/abc",
                     headers={"X-User-Id": "x", "X-Organization-Id": "y"})
    assert status == 401


def test_update_project_requires_write_permission(port):
    """Viewer tidak boleh mengubah proyek, walau penyimpanan tidak tersedia."""
    status, data = _req(port, "PUT", "/api/projects/abc",
                        {"name": "X", "data": {}}, VIEWER)
    assert status == 403
    assert "proyek:write" in data["detail"]


def test_new_version_requires_version_permission(port):
    status, data = _req(port, "POST", "/api/projects/abc/version",
                        {"name": "X", "data": {}}, VIEWER)
    assert status == 403
    assert "proyek:version" in data["detail"]


def test_delete_project_requires_delete_permission(port):
    """Engineer boleh menulis tetapi TIDAK boleh menghapus."""
    status, data = _req(port, "DELETE", "/api/projects/abc", None, ENGINEER)
    assert status == 403
    assert "proyek:delete" in data["detail"]


def test_admin_may_attempt_delete(port):
    """Admin lolos izin hapus; yang tersisa hanya penyimpanan tidak tersedia."""
    status, _ = _req(port, "DELETE", "/api/projects/abc", None, ADMIN)
    assert status in (404, 503)


# ---------------------------------------------------------------------------
# Kejujuran identitas (#01)
# ---------------------------------------------------------------------------
def test_identity_route_reports_header_identity_as_unverified(port):
    """Header owner tanpa token harus dilaporkan belum terverifikasi."""
    status, body = _req(port, "GET", "/api/epm/identity", headers={
        "X-User-Id": "rina", "X-Organization-Id": "org-A", "X-Role": "owner"})
    assert status == 200
    assert body["role"] == "owner"
    assert body["verified"] is False
    assert body["trust"] == "header-belum-terverifikasi"
    assert "dipalsukan" in body["detail"].lower() or "jaminan" in body["detail"].lower()


def test_identity_route_marks_bearer_as_verified(port):
    status, body = _req(port, "GET", "/api/epm/identity", headers={
        "X-User-Id": "rina", "X-Organization-Id": "org-A", "X-Role": "engineer",
        "Authorization": "Bearer abc.def"})
    assert status == 200
    assert body["verified"] is True


def test_identity_route_anonymous_when_no_headers(port):
    status, body = _req(port, "GET", "/api/epm/identity")
    assert status == 200
    assert body["trust"] == "anonim"
    assert body["user_id"] is None


# ---------------------------------------------------------------------------
# Anggota organisasi (#01)
# ---------------------------------------------------------------------------
def test_member_add_validates_before_storage_failure(port):
    """Masukan salah harus 400 (alasan masukan), bukan 503 yang menutupinya."""
    status, body = _req(port, "POST", "/api/epm/members",
                        {"user_id": "ab", "role": "viewer"}, headers=ADMIN)
    assert status == 400
    assert "minimal 3 karakter" in json.dumps(body, ensure_ascii=False)


def test_member_add_rejects_unknown_role(port):
    status, body = _req(port, "POST", "/api/epm/members",
                        {"user_id": "rina", "role": "root"}, headers=ADMIN)
    assert status == 400
    assert "role tidak dikenal" in json.dumps(body, ensure_ascii=False)


def test_member_add_valid_input_reports_missing_storage_honestly(port):
    """Masukan sah + belum ada penyimpanan -> 503 yang mengaku tidak menyimpan."""
    status, body = _req(port, "POST", "/api/epm/members",
                        {"user_id": "rina", "role": "engineer"}, headers=ADMIN)
    assert status == 503
    assert "Tidak ada yang disimpan" in json.dumps(body, ensure_ascii=False)


def test_member_add_requires_permission(port):
    """Viewer tidak boleh menambah anggota."""
    status, _ = _req(port, "POST", "/api/epm/members",
                     {"user_id": "rina", "role": "engineer"}, headers=VIEWER)
    assert status == 403


# ---------------------------------------------------------------------------
# Patroli tenant (#01)
# ---------------------------------------------------------------------------
def test_tenant_audit_route_requires_audit_permission(port):
    status, _ = _req(port, "GET", "/api/epm/tenant-audit", headers=ENGINEER)
    assert status == 403


def test_tenant_audit_route_returns_isolation_report(port):
    status, body = _req(port, "GET", "/api/epm/tenant-audit", headers=ADMIN)
    assert status == 200
    assert body["organization_id"] == "org-A"
    assert body["isolated"] is True
    assert "bukan pemindaian" in " ".join(body["notes"]).lower()
