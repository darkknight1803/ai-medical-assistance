-- AI Medical Assistant — Migration 002: User Allergy & Health Condition Profile
-- Extends public.users with user-entered safety profile fields.

alter table if exists public.users
  add column if not exists allergies jsonb not null default '[]'::jsonb,
  add column if not exists pregnant boolean not null default false,
  add column if not exists kidney_issue boolean not null default false,
  add column if not exists liver_issue boolean not null default false,
  add column if not exists age int;
