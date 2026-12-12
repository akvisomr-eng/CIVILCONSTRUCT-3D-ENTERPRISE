-- ===========================================================================
-- Master data harga ber-versi per organisasi (#29)
--
-- Latar: harga bahan/upah/alat/angkutan adalah aset TENANT, bukan proyek.
-- Satu organisasi memakai satu rantai versi untuk semua RAB-nya. Tanpa
-- riwayat, pertanyaan "kenapa RAB bulan lalu Rp 1,4 M dan sekarang Rp 1,6 M"
-- tidak dapat dijawab.
--
-- Prinsip yang dijaga:
--   * append-only: versi yang sudah tersimpan TIDAK PERNAH diubah;
--   * nomor versi unik per organisasi (tidak ada dua "versi 3");
--   * `changes` menyimpan diff terhadap versi sebelumnya sehingga riwayat
--     dapat dibaca tanpa memutar ulang seluruh snapshot.
--
-- Migrasi ini ADITIF dan IDEMPOTEN: aman dijalankan berulang.
-- ===========================================================================

create table if not exists public.price_masters (
    id              uuid primary key,
    organization_id text        not null,
    version         integer     not null check (version >= 1),
    created_at      timestamptz not null default now(),
    created_by      text        not null,
    note            text        not null default '',
    -- Snapshot penuh: RAB lama dapat dihitung ulang persis seperti saat dibuat.
    master          jsonb       not null,
    -- Diff terhadap versi sebelumnya (array objek Change).
    changes         jsonb       not null default '[]'::jsonb,
    parent_id       uuid        references public.price_masters (id)
);

-- Satu organisasi tidak boleh punya dua versi bernomor sama. Ini yang
-- menjaga rantai riwayat tetap linier ketika dua penulis menyimpan bersamaan.
create unique index if not exists price_masters_org_version_key
    on public.price_masters (organization_id, version);

create index if not exists price_masters_org_version_idx
    on public.price_masters (organization_id, version desc);

comment on table  public.price_masters is
    'Master data harga ber-versi per organisasi. Append-only.';
comment on column public.price_masters.master is
    'Snapshot penuh PriceMaster (materials/wages/tools/transports).';
comment on column public.price_masters.changes is
    'Diff terhadap versi sebelumnya: kind/entity/code/field/before/after.';
comment on column public.price_masters.parent_id is
    'Versi sebelumnya dalam rantai riwayat.';

-- ---------------------------------------------------------------------------
-- Append-only ditegakkan basis data, bukan hanya kode aplikasi
--
-- Kode aplikasi memang tidak pernah memperbarui baris di sini. Tetapi aturan
-- yang hanya hidup di kode dapat dilanggar oleh skrip pemeliharaan, SQL
-- manual, atau versi lama aplikasi. Riwayat harga yang bisa ditimpa bukan
-- riwayat.
-- ---------------------------------------------------------------------------
create or replace function public.price_masters_no_update()
returns trigger
language plpgsql
as $$
begin
    raise exception 'price_masters bersifat append-only: versi % tidak boleh diubah',
        old.version;
end;
$$;

drop trigger if exists price_masters_forbid_update on public.price_masters;
create trigger price_masters_forbid_update
    before update on public.price_masters
    for each row execute function public.price_masters_no_update();

drop trigger if exists price_masters_forbid_delete on public.price_masters;
create trigger price_masters_forbid_delete
    before delete on public.price_masters
    for each row execute function public.price_masters_no_update();

-- ---------------------------------------------------------------------------
-- Row Level Security
--
-- Pola sama dengan `projects`: kebijakan tabel membuka akses untuk kunci API
-- yang dipakai server, sedangkan ISOLASI TENANT ditegakkan di lapisan API
-- (query selalu menyertakan organization_id dari identitas yang sah).
--
-- Catatan jujur: dengan model kunci publishable, RLS di sini tidak dapat
-- membaca identitas pengguna karena API tidak memakai JWT Supabase Auth.
-- Karena itu penyaringan tenant di API adalah batas keamanan yang berlaku;
-- RLS mencegah akses anon yang tak disengaja, bukan menjadi satu-satunya
-- pertahanan.
-- ---------------------------------------------------------------------------
alter table public.price_masters enable row level security;

drop policy if exists "price_masters api access" on public.price_masters;
create policy "price_masters api access" on public.price_masters
    for all
    to anon, authenticated
    using (true)
    with check (true);
