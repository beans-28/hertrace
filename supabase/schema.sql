-- HERtrace schema v2 (accounts + per-user data).
-- Paste in Supabase: SQL Editor -> New query -> Run.
-- WARNING: drops the old tables (sample data is lost).

create extension if not exists pgcrypto;
drop table if exists trips, contacts, users cascade;

create table users (
  id            uuid primary key default gen_random_uuid(),
  name          text not null,
  phone         text not null unique,
  password_hash text not null,
  verified      boolean not null default false,
  otp           text,
  otp_expires   bigint,
  created_at    timestamptz not null default now()
);

create table contacts (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references users(id) on delete cascade,
  name       text not null,
  rel        text not null default 'Friend',
  phone      text not null,
  priority   int  not null default 1,      -- priority 1 is called first
  created_at timestamptz not null default now()
);

create table trips (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references users(id) on delete cascade,
  type       text not null check (type in ('safe','dev','sos')),
  title      text not null,
  sub        text,
  msg        text,
  trig       text,
  esc        text,
  created_at timestamptz not null default now()
);

-- Row Level Security on; only the backend's service key can access.
alter table users    enable row level security;
alter table contacts enable row level security;
alter table trips    enable row level security;

grant usage on schema public to service_role;
grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;
alter default privileges in schema public grant all on tables to service_role;