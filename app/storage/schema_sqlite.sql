create table if not exists cases (id text primary key, channel text, phone_hash text, version integer not null,
  data text not null, updated_at text);
create index if not exists cases_phone on cases(phone_hash);
create table if not exists events (id integer primary key autoincrement, case_id text, ts text, actor text, type text, payload text);
create index if not exists events_case on events(case_id, ts);
create table if not exists approvals (case_id text, data text);
create table if not exists executed (case_id text, action text, version integer, primary key (case_id, action, version));
create unique index if not exists executed_once on executed (case_id, action);
create table if not exists followups (case_id text, due_at text, sent integer, data text);
create table if not exists seen_messages (id text primary key);
create table if not exists credentials (id text primary key, case_id text, jws text);
create table if not exists consent_ledger (id integer primary key autoincrement, case_id text, ts text, action text, data text);
create table if not exists rule_chunks (id text primary key, data text);

create table if not exists web_replies (id integer primary key autoincrement, case_id text not null, payload text not null);
create index if not exists web_replies_case on web_replies(case_id, id);
