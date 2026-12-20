-- AI Medical Assistant — PostgreSQL + Supabase RLS Schema Migration
-- Run in Supabase SQL Editor when enabling persistent cloud storage and Auth.

create extension if not exists "pgcrypto";

create table if not exists public.users (
  id uuid primary key references auth.users(id) on delete cascade,
  preferred_language text not null default 'en',
  created_at timestamptz not null default now()
);

create table if not exists public.consent_records (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  synthetic_acknowledged boolean not null default false,
  retention_opt_in boolean not null default false,
  consented_at timestamptz not null default now()
);

create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  storage_path text not null,
  filename text not null,
  mime_type text not null,
  page_count int not null default 1,
  quality_metrics jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.analyses (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.documents(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  document_type text not null,
  language text not null default 'en',
  summary text not null default '',
  warnings jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.extracted_fields (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references public.analyses(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  field_type text not null,
  label text,
  value text,
  unit text,
  ref_low numeric,
  ref_high numeric,
  range_status text,
  reliability text,
  source_text text,
  page_number int not null default 1,
  bbox jsonb
);

create table if not exists public.diagrams (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references public.analyses(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  diagram_type text not null,
  title text,
  labels_json jsonb not null default '[]'::jsonb,
  description text not null default '',
  page_number int not null default 1,
  bbox jsonb
);

create table if not exists public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references public.analyses(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  message text not null,
  created_at timestamptz not null default now()
);

create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid,
  action text not null,
  status_code int not null,
  created_at timestamptz not null default now()
);

-- Enable Row Level Security (RLS) across all user-owned tables
alter table public.users enable row level security;
alter table public.consent_records enable row level security;
alter table public.documents enable row level security;
alter table public.analyses enable row level security;
alter table public.extracted_fields enable row level security;
alter table public.diagrams enable row level security;
alter table public.chat_messages enable row level security;

create policy "users_own_profile" on public.users
  for all using (auth.uid() = id) with check (auth.uid() = id);

create policy "users_own_consent" on public.consent_records
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "users_own_documents" on public.documents
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "users_own_analyses" on public.analyses
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "users_own_fields" on public.extracted_fields
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "users_own_diagrams" on public.diagrams
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "users_own_chats" on public.chat_messages
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
