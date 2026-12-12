-- ===========================================================================
-- Org/tenant + jejak audit yang dapat diisolasi
--
-- Latar: tabel `projects` semula hanya punya kolom `owner` berupa teks bebas,
-- dan `audit_log` tidak pernah diisi kode mana pun. Tanpa organisasi eksplisit
-- tidak ada cara membatasi data antar-tenant, dan tanpa penulisan audit tidak
-- ada jejak siapa mengubah apa.
--
-- Migrasi ini ADITIF dan idempoten: aman dijalankan berulang, dan baris lama
-- tetap sah dengan nilai default 'demo'.
-- ===========================================================================

-- ---------------------------------------------------------------------------
-- Proyek: organisasi pemilik data
-- ---------------------------------------------------------------------------
alter table public.projects
    add column if not exists organization_id text not null default 'demo';

create index if not exists projects_org_updated_idx
    on public.projects (organization_id, updated_at desc);

comment on column public.projects.organization_id is
    'Tenant pemilik proyek. Isolasi data antar-organisasi dilakukan di lapisan API.';

-- ---------------------------------------------------------------------------
-- Audit: organisasi + identitas pelaku yang dapat ditelusuri
-- ---------------------------------------------------------------------------
alter table public.audit_log
    add column if not exists organization_id text not null default '';

alter table public.audit_log
    add column if not exists actor_id text;

create index if not exists audit_log_org_created_idx
    on public.audit_log (organization_id, created_at desc);

comment on column public.audit_log.organization_id is
    'Tenant asal kejadian. Kosong berarti kejadian tak teridentifikasi (anon).';
comment on column public.audit_log.actor_id is
    'ID pengguna pelaku, bila teridentifikasi.';

-- Kebijakan lama mengizinkan insert ke anon; pertahankan agar audit tetap
-- dapat ditulis dari server yang memakai kunci publishable. Bila aplikasi
-- nanti memakai auth.uid(), ganti pemeriksaan di sini.
drop policy if exists "audit insert only" on public.audit_log;
create policy "audit insert only" on public.audit_log
    for insert
    to anon, authenticated
    with check (true);

-- Blokir ubah dan hapus: jejak audit bersifat append-only.
drop policy if exists "audit no update" on public.audit_log;
create policy "audit no update" on public.audit_log
    for update
    to anon, authenticated
    using (false)
    with check (false);

drop policy if exists "audit no delete" on public.audit_log;
create policy "audit no delete" on public.audit_log
    for delete
    to anon, authenticated
    using (false);
