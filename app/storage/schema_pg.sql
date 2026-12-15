create table if not exists cases (id text primary key, channel text, phone_hash text, version integer not null,
  data jsonb not null, updated_at timestamptz default now());
create index if not exists cases_phone on cases(phone_hash);
create table if not exists events (id bigserial primary key, case_id text, ts timestamp, actor text, type text, payload jsonb);
create index if not exists events_case on events(case_id, ts);
create table if not exists approvals (id bigserial primary key, case_id text, data jsonb);
create table if not exists executed (case_id text, action text, version integer, primary key (case_id, action, version));
create unique index if not exists executed_once on executed (case_id, action);
create table if not exists followups (id bigserial primary key, case_id text, due_at timestamp, sent boolean, data jsonb);
create table if not exists seen_messages (id text primary key);
create table if not exists credentials (id text primary key, case_id text, jws text);
create table if not exists consent_ledger (id bigserial primary key, case_id text, ts timestamp, action text, data jsonb);
create table if not exists rule_chunks (id text primary key, data jsonb, text text, embedding vector(768));

create table if not exists web_replies (id bigserial primary key, case_id text not null, payload text not null);
create index if not exists web_replies_case on web_replies(case_id, id);
alter table web_replies enable row level security;
