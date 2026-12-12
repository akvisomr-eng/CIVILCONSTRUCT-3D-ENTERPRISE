"""Otorisasi berbasis peran (RBAC) dan jejak audit — murni, tanpa I/O.

Modul ini sengaja tidak menyentuh jaringan atau basis data sehingga aturan
izin dapat diuji kebenarannya secara menyeluruh. Lapisan penyimpanan memanggil
fungsi di sini, bukan sebaliknya.

Peran dan izin
    viewer   proyek:read, harga:read
    engineer proyek:read, proyek:write, proyek:version, harga:read
    admin    proyek:read, proyek:write, proyek:version, proyek:delete,
             audit:read, anggota:read, anggota:write, harga:read, harga:write
    owner    semua izin, termasuk organisasi:write

Pemisahan tugas pada harga
    ``harga:write`` sengaja TIDAK diberikan kepada ``engineer``. Engineer
    menyusun RAB dari master data harga; bila ia juga boleh mengubah harga
    dasarnya, ia dapat menaikkan harga lalu menyetujui RAB-nya sendiri.
    Membaca harga terbuka untuk semua peran (viewer pun perlu melihat RAB).

Prinsip yang ditegakkan
    * Deny by default: izin yang tidak terdaftar ditolak.
    * Peran tidak dikenal ditolak, bukan diperlakukan sebagai viewer.
    * Identitas kosong tidak pernah mendapat akses.
    * Pemisahan tugas: ``admin`` tidak boleh menghapus organisasi; hanya
      ``owner`` yang boleh (lihat ``organization:write``).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, FrozenSet, Iterable, List, Optional

# Izin yang dikenal sistem. Apa pun di luar daftar ini ditolak.
PERMISSIONS: FrozenSet[str] = frozenset({
    "proyek:read",
    "proyek:write",
    "proyek:version",
    "proyek:delete",
    "audit:read",
    "anggota:read",
    "anggota:write",
    "organisasi:write",
    "harga:read",
    "harga:write",
})

ROLE_GRANTS: Dict[str, FrozenSet[str]] = {
    "viewer": frozenset({"proyek:read", "harga:read"}),
    "engineer": frozenset({"proyek:read", "proyek:write", "proyek:version", "harga:read"}),
    "admin": frozenset({
        "proyek:read", "proyek:write", "proyek:version", "proyek:delete",
        "audit:read", "anggota:read", "anggota:write", "harga:read", "harga:write",
    }),
    "owner": PERMISSIONS,
}

ROLE_ORDER: Dict[str, int] = {"viewer": 1, "engineer": 2, "admin": 3, "owner": 4}


@dataclass(frozen=True)
class Principal:
    """Pelaku yang teridentifikasi: pengguna dalam organisasi dengan satu peran."""

    user_id: str
    organization_id: str
    role: str

    def is_valid(self) -> bool:
        return bool(self.user_id) and bool(self.organization_id) and self.role in ROLE_GRANTS

    def permissions(self) -> FrozenSet[str]:
        return ROLE_GRANTS.get(self.role, frozenset())

    def as_dict(self) -> Dict[str, str]:
        return asdict(self)


class Forbidden(Exception):
    """Akses ditolak. Dibedakan dari galat validasi agar API dapat memetakan 403."""


def can(principal: Optional[Principal], permission: str) -> bool:
    """Apakah pelaku memiliki izin? Deny by default."""
    if principal is None or not principal.is_valid():
        return False
    if permission not in PERMISSIONS:
        return False
    return permission in principal.permissions()


def require(principal: Optional[Principal], permission: str) -> None:
    """Lempar Forbidden bila izin tidak ada. Pesan menyebut alasan sebenarnya."""
    if principal is None or not principal.is_valid():
        raise Forbidden("Identitas tidak valid: pengguna dan organisasi wajib diisi")
    if permission not in PERMISSIONS:
        raise Forbidden(f"Izin tidak dikenal: {permission}")
    if permission not in principal.permissions():
        raise Forbidden(
            f"Peran '{principal.role}' tidak memiliki izin '{permission}'"
        )


def role_at_least(role: str, minimum: str) -> bool:
    return ROLE_ORDER.get(role, 0) >= ROLE_ORDER.get(minimum, 99)


def same_tenant(principal: Optional[Principal], organization_id: str) -> bool:
    """Isolasi tenant: pelaku hanya boleh menyentuh data organisasinya sendiri."""
    if principal is None or not principal.is_valid():
        return False
    return principal.organization_id == organization_id


def require_tenant(principal: Optional[Principal], organization_id: str) -> None:
    if principal is None or not principal.is_valid():
        raise Forbidden("Identitas tidak valid: pengguna dan organisasi wajib diisi")
    if not organization_id:
        raise Forbidden("Data tidak memiliki organisasi; akses ditolak")
    if principal.organization_id != organization_id:
        raise Forbidden(
            "Akses lintas organisasi ditolak "
            f"(pelaku di '{principal.organization_id}', data di '{organization_id}')"
        )


def permissions_for(role: str) -> List[str]:
    """Daftar izin terurut untuk sebuah peran; kosong bila peran tak dikenal."""
    return sorted(ROLE_GRANTS.get(role, frozenset()))


# ---------------------------------------------------------------------------
# Jejak audit
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AuditEvent:
    """Satu entri jejak audit. Append-only: tidak ada operasi ubah/hapus."""

    actor: str
    organization_id: str
    action: str
    entity: str
    entity_id: Optional[str] = None
    detail: Optional[str] = None

    def as_row(self) -> Dict[str, object]:
        return {
            "actor": self.actor or "anon",
            "organization_id": self.organization_id or "",
            "action": self.action,
            "entity": self.entity,
            "entity_id": self.entity_id,
            "detail": {"note": self.detail} if self.detail else {},
        }


def audit_event(
    principal: Optional[Principal],
    action: str,
    entity: str,
    entity_id: Optional[str] = None,
    detail: Optional[str] = None,
) -> AuditEvent:
    """Susun entri audit dari pelaku.

    Pelaku tak dikenal tetap dicatat sebagai 'anon' — jejak audit tidak boleh
    bolong justru pada percobaan yang tidak teridentifikasi.
    """
    if principal is not None and principal.is_valid():
        return AuditEvent(
            actor=principal.user_id,
            organization_id=principal.organization_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            detail=detail,
        )
    return AuditEvent(
        actor="anon", organization_id="", action=action,
        entity=entity, entity_id=entity_id, detail=detail,
    )


def principal_from_headers(headers: Dict[str, str]) -> Optional[Principal]:
    """Baca identitas dari header. Kunci header tidak peka huruf besar/kecil.

    Header yang dipakai:
        X-User-Id, X-Organization-Id, X-Role

    Bila salah satu tidak ada, kembalikan None (bukan pelaku dengan peran
    default) agar pemanggil tidak diam-diam memberi akses.
    """
    lowered = {str(k).lower(): v for k, v in headers.items()}
    user = (lowered.get("x-user-id") or "").strip()
    org = (lowered.get("x-organization-id") or "").strip()
    role = (lowered.get("x-role") or "").strip()
    if not user or not org or not role:
        return None
    p = Principal(user_id=user, organization_id=org, role=role)
    return p if p.is_valid() else None
