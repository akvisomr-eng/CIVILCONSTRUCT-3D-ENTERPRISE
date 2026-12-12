-- ===========================================================================
-- CIVILCONSTRUCT 3D ENTERPRISE — skema awal Supabase
--
-- Menyimpan proyek teknik beserta model struktur dan hasil analisisnya.
-- Row Level Security diaktifkan; kebijakan awal mengizinkan akses anon
-- (publishable key) untuk mode demonstrasi. Ganti dengan kebijakan berbasis
-- auth.uid() sebelum dipakai multi-pengguna sungguhan.
-- ===========================================================================

create extension if not exists "pgcrypto";

-- ---------------------------------------------------------------------------
-- Proyek (versi bercabang lewat parent_id)
-- ---------------------------------------------------------------------------
create table if not exists public.projects (
    id           text primary key,
    name         text        not null,
    owner        text        not null default 'demo',
    dimension    text        not null default '2D',
    data         jsonb       not null default '{}'::jsonb,
    version      integer     not null default 1,
    parent_id    text        references public.projects (id) on delete set null,
    created_at   timestamptz not null default now(),
    updated_at   timestamptz not null default now()
);

create index if not exists projects_owner_updated_idx
    on public.projects (owner, updated_at desc);
create index if not exists projects_name_idx       on public.projects (name);
create index if not exists projects_parent_idx     on public.projects (parent_id);
create index if not exists projects_data_gin_idx   on public.projects using gin (data);

-- ---------------------------------------------------------------------------
-- Jejak audit sederhana (append-only)
-- ---------------------------------------------------------------------------
create table if not exists public.audit_log (
    id          bigserial primary key,
    actor       text        not null default 'anon',
    action      text        not null,
    entity      text        not null,
    entity_id   text,
    detail      jsonb       not null default '{}'::jsonb,
    created_at  timestamptz not null default now()
);

create index if not exists audit_log_created_idx on public.audit_log (created_at desc);

-- ---------------------------------------------------------------------------
-- Row Level Security
-- ---------------------------------------------------------------------------
alter table public.projects  enable row level security;
alter table public.audit_log enable row level security;

drop policy if exists "projects demo access" on public.projects;
create policy "projects demo access" on public.projects
    for all
    to anon, authenticated
    using (true)
    with check (true);

drop policy if exists "audit insert only" on public.audit_log;
create policy "audit insert only" on public.audit_log
    for insert
    to anon, authenticated
    with check (true);

drop policy if exists "audit read" on public.audit_log;
create policy "audit read" on public.audit_log
    for select
    to anon, authenticated
    using (true);

-- ---------------------------------------------------------------------------
-- Pemicu updated_at
-- ---------------------------------------------------------------------------
create or replace function public.touch_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists projects_touch_updated_at on public.projects;
create trigger projects_touch_updated_at
    before update on public.projects
    for each row execute function public.touch_updated_at();
