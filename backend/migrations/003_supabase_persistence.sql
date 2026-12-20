-- AI Medical Assistant — Migration 003: real Supabase persistence
-- Run AFTER 001_supabase_schema.sql and 002_user_health_profile.sql,
-- in the Supabase dashboard SQL editor.
--
-- What this does:
--   * Lets the backend store the full validated analysis payload (the same
--     JSON SQLite held locally, Fernet-encrypted when ANALYSIS_ENCRYPTION_KEY
--     is set) in public.analyses, keyed by the app's own analysis id
--     (e.g. "anl_abc123") in analysis_key, plus filename/page_count for history.
--   * Adds the columns trend_service reads from extracted_fields
--     (name, report_date, created_at) — 001 did not have them.
--   * Adds reminders / notifications / push_subscriptions /
--     user_retention_settings tables mirroring the old SQLite tables, and
--     extends audit_logs with resource_id / ip_hash / audit_key.
--   * Enables RLS + owner-only policies on every new table. The backend uses
--     the service-role key (bypasses RLS) and always filters by user_id;
--     these policies protect any direct client access with anon/user keys.
--   * Creates the private "medical-documents" storage bucket. NOTE: the
--     backend does not upload original file bytes yet (documents rows are
--     metadata only, storage_path is null) — the bucket is ready for that.
--
-- Safe to re-run: every statement is idempotent.

create extension if not exists "pgcrypto";

-- ---------------------------------------------------------------- documents
-- Original file bytes are not uploaded yet, so storage_path/mime_type are
-- optional metadata for now.
alter table if exists public.documents
  alter column storage_path drop not null,
  alter column mime_type drop not null,
  add column if not exists analysis_key text,
  add column if not exists document_type text,
  add column if not exists language text;

create unique index if not exists idx_documents_user_analysis_key
  on public.documents (user_id, analysis_key);

-- ----------------------------------------------------------------- analyses
-- document_id was NOT NULL in 001; a batch analysis has several source
-- documents and a drawing analysis may have none, so it becomes optional.
alter table if exists public.analyses
  alter column document_id drop not null,
  add column if not exists analysis_key text,
  add column if not exists filename text not null default '',
  add column if not exists page_count int not null default 1,
  add column if not exists payload_json text,
  add column if not exists provider text,
  add column if not exists model text;

create unique index if not exists idx_analyses_user_analysis_key
  on public.analyses (user_id, analysis_key);

create index if not exists idx_analyses_user_created
  on public.analyses (user_id, created_at desc);

-- ----------------------------------------------------------- extracted_fields
alter table if exists public.extracted_fields
  add column if not exists name text,
  add column if not exists report_date text,
  add column if not exists critical boolean not null default false,
  add column if not exists created_at timestamptz not null default now();

create index if not exists idx_extracted_fields_user
  on public.extracted_fields (user_id, created_at desc);

-- ---------------------------------------------------------------- reminders
create table if not exists public.reminders (
  id text primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  category text not null,
  title text not null,
  details jsonb not null default '{}'::jsonb,
  analysis_id text,
  schedule jsonb not null default '{}'::jsonb,
  next_at timestamptz,
  repeat text not null default 'once',
  timezone text not null default 'UTC',
  enabled boolean not null default true,
  created_at timestamptz not null default now()
);

create index if not exists idx_reminders_user
  on public.reminders (user_id, created_at);
create index if not exists idx_reminders_due
  on public.reminders (enabled, next_at);

-- ------------------------------------------------------------ notifications
create table if not exists public.notifications (
  id text primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  category text not null,
  title text not null,
  body text not null,
  reminder_id text,
  analysis_id text,
  created_at timestamptz not null default now(),
  read_at timestamptz
);

create index if not exists idx_notifications_user
  on public.notifications (user_id, created_at desc);

-- -------------------------------------------------------- push_subscriptions
-- payload_encrypted is the Fernet-encrypted subscription JSON, base64 text.
create table if not exists public.push_subscriptions (
  id text primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  endpoint_hash text not null,
  payload_encrypted text not null,
  created_at timestamptz not null default now(),
  unique (user_id, endpoint_hash)
);

-- ---------------------------------------------------- user_retention_settings
create table if not exists public.user_retention_settings (
  user_id uuid primary key references auth.users(id) on delete cascade,
  retention_days int check (retention_days in (7, 30, 90)),
  updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------------- audit_logs
-- 001 required status_code and had no resource/ip columns; the backend
-- writes action + resource_id + salted ip_hash (never a raw IP).
alter table if exists public.audit_logs
  alter column status_code drop not null,
  add column if not exists audit_key text,
  add column if not exists resource_id text,
  add column if not exists ip_hash text;

create unique index if not exists idx_audit_logs_audit_key
  on public.audit_logs (audit_key);
create index if not exists idx_audit_logs_user_created
  on public.audit_logs (user_id, created_at desc);

-- ----------------------------------------------------------------------- RLS
alter table public.reminders enable row level security;
alter table public.notifications enable row level security;
alter table public.push_subscriptions enable row level security;
alter table public.user_retention_settings enable row level security;
alter table public.audit_logs enable row level security;

drop policy if exists "users_own_reminders" on public.reminders;
create policy "users_own_reminders" on public.reminders
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

drop policy if exists "users_own_notifications" on public.notifications;
create policy "users_own_notifications" on public.notifications
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

drop policy if exists "users_own_push_subscriptions" on public.push_subscriptions;
create policy "users_own_push_subscriptions" on public.push_subscriptions
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

drop policy if exists "users_own_retention" on public.user_retention_settings;
create policy "users_own_retention" on public.user_retention_settings
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Audit rows are written by the backend (service role) only; a signed-in
-- user may read their own entries but never insert/update/delete them.
drop policy if exists "users_read_own_audit" on public.audit_logs;
create policy "users_read_own_audit" on public.audit_logs
  for select using (auth.uid() = user_id);

-- ------------------------------------------------------------- storage bucket
-- Private bucket for future original-document uploads. Creating it here is
-- optional; the same bucket can be made in Dashboard > Storage.
insert into storage.buckets (id, name, public)
values ('medical-documents', 'medical-documents', false)
on conflict (id) do nothing;

-- Owner-only object access, keyed by a "<user_id>/..." path prefix.
drop policy if exists "users_own_medical_documents" on storage.objects;
create policy "users_own_medical_documents" on storage.objects
  for all
  using (
    bucket_id = 'medical-documents'
    and auth.uid()::text = (storage.foldername(name))[1]
  )
  with check (
    bucket_id = 'medical-documents'
    and auth.uid()::text = (storage.foldername(name))[1]
  );
