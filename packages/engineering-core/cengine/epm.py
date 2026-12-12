"""Manajemen proyek perusahaan (#1): autentikasi, keanggotaan, patroli tenant.

Modul ini menutup tiga celah yang selama ini hanya *diklaim* oleh kartu #01:

1. **Identitas lewat header bukan autentikasi.** Siapa pun yang bisa menyetel
   `X-Role: owner` menjadi owner. `identity_trust` menjawab dengan jujur:
   header tanpa bukti = `untrusted`, dan itu dinyatakan, bukan disembunyikan.

2. **Anggota organisasi tidak dapat dikelola.** `resolve_membership` dan
   `validate_member_input` memberi dasar yang dapat diuji: siapa anggota
   organisasi mana, dan masukan apa yang sah untuk menambah anggota.

3. **Isolasi tenant tidak pernah diperiksa menyeluruh.** `tenant_audit`
   memindai daftar entitas dan melaporkan yang bocor ke organisasi lain —
   laporan, bukan klaim.

Batas yang tetap terbuka dan dinyatakan di sini: modul ini **tidak**
memverifikasi token. Verifikasi tanda tangan JWT/`/auth/v1/user` adalah tugas
lapisan HTTP dengan kunci Supabase; yang disediakan di sini adalah aturan
keputusan yang dapat diuji tanpa jaringan, plus laporan kejujuran tingkat
kepercayaan.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

from . import rbac

# ---------------------------------------------------------------------------
# Tingkat kepercayaan identitas
# ---------------------------------------------------------------------------
#: Header identitas yang lengkap tetapi tanpa bukti kriptografis.
TRUST_HEADER = "header-belum-terverifikasi"
#: Identitas yang sudah diverifikasi terhadap token Supabase.
TRUST_VERIFIED = "token-terverifikasi"


@dataclass(frozen=True)
class IdentityCheck:
    """Hasil pemeriksaan identitas untuk ditampilkan apa adanya di layar."""

    user_id: Optional[str]
    organization_id: Optional[str]
    role: Optional[str]
    trust: str
    verified: bool
    permissions: List[str] = field(default_factory=list)
    detail: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "organization_id": self.organization_id,
            "role": self.role,
            "trust": self.trust,
            "verified": self.verified,
            "permissions": self.permissions,
            "detail": self.detail,
        }


def identity_trust(headers: Optional[Dict[str, str]]) -> IdentityCheck:
    """Periksa identitas dari header dan nyatakan tingkat kepercayaannya.

    Header yang tidak lengkap atau perannya tidak dikenal menghasilkan
    ``user_id`` None dengan detail sebabnya. Header yang lengkap tetapi tidak
    membawa bukti token diberi `trust=header-belum-terverifikasi` — **bukan**
    dianggap aman.

    Bukti token dikenali dari header `Authorization: Bearer …` yang
    disertakan lapisan HTTP setelah diverifikasi. Modul ini sengaja tidak
    memverifikasi tanda tangan: mengklaim dapat melakukannya tanpa kunci
    publik adalah kebohongan yang berbahaya.
    """
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    principal = rbac.principal_from_headers(h)
    has_bearer = bool(str(h.get("authorization", "")).strip().lower().startswith("bearer "))

    if principal is None:
        missing = [
            name for name, key in (
                ("X-User-Id", "x-user-id"),
                ("X-Organization-Id", "x-organization-id"),
                ("X-Role", "x-role"),
            ) if not str(h.get(key, "")).strip()
        ]
        if missing:
            detail = f"header belum lengkap: {', '.join(missing)}"
        else:
            detail = (
                "header lengkap tetapi peran tidak dikenal; peran sah: "
                + ", ".join(sorted(rbac.ROLE_ORDER))
            )
        return IdentityCheck(
            user_id=None, organization_id=None, role=None,
            trust="anonim", verified=False, permissions=[], detail=detail,
        )

    if has_bearer:
        return IdentityCheck(
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            role=principal.role,
            trust=TRUST_VERIFIED,
            verified=True,
            permissions=sorted(principal.permissions()),
            detail="identitas disertai token Bearer yang sudah diperiksa lapisan HTTP",
        )

    return IdentityCheck(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        role=principal.role,
        trust=TRUST_HEADER,
        verified=False,
        permissions=sorted(principal.permissions()),
        detail=(
            "identitas berasal dari header tanpa bukti token. Header dapat "
            "dipalsukan siapa pun yang dapat menyetelnya, sehingga peran di "
            "sini BUKAN jaminan keamanan."
        ),
    )


# ---------------------------------------------------------------------------
# Keanggotaan organisasi
# ---------------------------------------------------------------------------
def validate_member_input(
    *,
    user_id: str,
    role: str,
    organization_id: str,
    existing: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Validasi masukan penambahan anggota sebelum menyentuh penyimpanan.

    Aturan yang ditegakkan (bukan sekadar diperiksa):

    * ``user_id`` wajib, tanpa spasi, minimal 3 karakter — id kosong akan
      membuat seluruh proyek tanpa pemilik yang dapat dilacak;
    * ``role`` harus salah satu peran yang dikenal;
    * ``organization_id`` wajib;
    * id yang sudah menjadi anggota tidak ditambahkan dua kali.

    Mengembalikan ringkasan yang dinormalkan. Melempar ``ValueError`` dengan
    alasan yang dapat dibaca pengguna.
    """
    uid = (user_id or "").strip()
    if not uid or len(uid) < 3:
        raise ValueError("user_id wajib diisi, minimal 3 karakter")
    if any(c.isspace() for c in uid):
        raise ValueError("user_id tidak boleh mengandung spasi")
    role_n = (role or "").strip().lower()
    if role_n not in rbac.ROLE_ORDER:
        raise ValueError(
            f"role tidak dikenal: {role!r}; peran sah: {', '.join(sorted(rbac.ROLE_ORDER))}"
        )
    org = (organization_id or "").strip()
    if not org:
        raise ValueError("organization_id wajib diisi")
    known = {(e or "").strip() for e in (existing or [])}
    if uid in known:
        raise ValueError(f"user {uid} sudah menjadi anggota {org}")
    return {"user_id": uid, "role": role_n, "organization_id": org}


def resolve_membership(
    user_id: str,
    requested_org: str,
    memberships: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """Tentukan organisasi efektif seorang pengguna.

    ``memberships`` memetakan ``user_id -> organization_id``. Bila pengguna
    tidak dikenal, kembalikan None — **bukan** organisasi yang diminta.
    Diam-diam menerima organisasi yang diminta adalah cara paling mudah
    membocorkan tenant lain.

    Bila pengguna dikenal dan organisasi yang diminta berbeda, kembalikan
    None juga: berpindah organisasi harus lewat keanggotaan, bukan parameter.
    """
    if not memberships:
        return None
    known_org = memberships.get((user_id or "").strip())
    if known_org is None:
        return None
    want = (requested_org or "").strip()
    if not want or want == known_org:
        return known_org
    return None


# ---------------------------------------------------------------------------
# Patroli isolasi tenant
# ---------------------------------------------------------------------------
def tenant_audit(
    entities: Sequence[Dict[str, Any]],
    organization_id: str,
    *,
    id_key: str = "id",
    org_key: str = "organization_id",
) -> Dict[str, Any]:
    """Periksa daftar entitas terhadap organisasi yang berhak.

    Entitas tanpa ``organization_id`` dianggap **bocor**: data tanpa tenant
    tidak dapat dibatasi cakupannya, dan memperlakukannya sebagai "milik
    semua orang" persis kebalikan dari deny-by-default.
    """
    org = (organization_id or "").strip()
    if not org:
        raise ValueError("organization_id wajib diisi untuk audit tenant")

    violations: List[Dict[str, Any]] = []
    checked = 0
    for row in entities or []:
        checked += 1
        row_org = str(row.get(org_key) or "").strip()
        if row_org == org:
            continue
        violations.append({
            "id": row.get(id_key),
            "found_organization_id": row_org or None,
            "reason": (
                "entitas tanpa organization_id"
                if not row_org
                else f"milik organisasi lain ({row_org})"
            ),
        })

    return {
        "organization_id": org,
        "checked": checked,
        "violation_count": len(violations),
        "isolated": not violations,
        "violations": violations,
        "notes": [
            "Patroli memeriksa daftar yang diberikan; ini bukan pemindaian seluruh basis data.",
            "Entitas tanpa organization_id dihitung sebagai pelanggaran, bukan sebagai milik bersama.",
        ],
    }
