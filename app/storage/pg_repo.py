"""Supabase Postgres repository (pgvector for rule-chunk search)."""
from __future__ import annotations

import json
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import psycopg

from app.domain.followups import Followup
from app.domain.models import Approval, Case, Event
from app.storage.repo import (ReplyStore, VersionConflict, approval_from, case_from_row, dumps, event_from, followup_from,
                              case_to_row, keyword_rank)

SCHEMA = (Path(__file__).parent / "schema_pg.sql").read_text(encoding="utf-8")


def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


class PgRepository(ReplyStore):
    placeholder = "%s"

    def __init__(self, url: str, schema: str = "public"):
        self._schema = schema
        self._conn = psycopg.connect(url, autocommit=True, prepare_threshold=None)
        self._lock = threading.Lock()
        with self._conn.cursor() as cur:
            cur.execute("create extension if not exists vector")
            if schema != "public":
                cur.execute(f'create schema if not exists "{schema}"')
            cur.execute(f'set search_path to "{schema}", public')
            cur.execute(SCHEMA)

    def _q(self, sql: str, args=(), fetch=True):
        with self._lock, self._conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall() if fetch and cur.description else []

    def drop_schema(self):
        if self._schema != "public":
            self._q(f'drop schema "{self._schema}" cascade', fetch=False)

    def get_case(self, case_id):
        rows = self._q("select id, channel, phone_hash, version, data from cases where id=%s", (case_id,))
        return case_from_row(*rows[0]) if rows else None

    def get_case_by_phone(self, phone_hash):
        rows = self._q("select id, channel, phone_hash, version, data from cases where phone_hash=%s", (phone_hash,))
        return case_from_row(*rows[0]) if rows else None

    def save_case(self, case: Case, expected_version: int) -> None:
        row = case_to_row(case)
        with self._lock, self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute("select version from cases where id=%s for update", (case.id,))
            got = cur.fetchone()
            stored = got[0] if got else 0
            if stored != expected_version:
                raise VersionConflict(f"stored v{stored}, expected v{expected_version}")
            cur.execute(
                "insert into cases(id, channel, phone_hash, version, data, updated_at) values(%s,%s,%s,%s,%s::jsonb, now()) "
                "on conflict(id) do update set channel=excluded.channel, phone_hash=excluded.phone_hash, "
                "version=excluded.version, data=excluded.data, updated_at=now()",
                (row["id"], row["channel"], row["phone_hash"], row["version"], row["data"]))

    def append_event(self, e: Event) -> None:
        self._q("insert into events(case_id, ts, actor, type, payload) values(%s,%s,%s,%s,%s::jsonb)",
                (e.case_id, e.ts, e.actor, e.type, dumps(e.payload)), fetch=False)

    def add_consent_entry(self, case_id, ts, action, data):
        self._q("insert into consent_ledger(case_id, ts, action, data) values(%s,%s,%s,%s::jsonb)",
                (case_id, ts, action, dumps(data)), fetch=False)

    def consent_entries(self, case_id):
        rows = self._q("select ts, action, data from consent_ledger where case_id=%s order by id", (case_id,))
        return [{"ts": (t if isinstance(t, str) else t.isoformat()), "action": a,
                 **(json.loads(d) if isinstance(d, str) else d)} for t, a, d in rows]

    def save_credential(self, code, case_id, jws):
        self._q("insert into credentials(id, case_id, jws) values(%s,%s,%s)", (code, case_id, jws), fetch=False)

    def get_credential(self, code):
        rows = self._q("select jws from credentials where id=%s", (code,))
        return rows[0][0] if rows else None

    def events_in_order(self, case_id, last_only=False):
        """A case's events oldest first by insert order (the audit chain order); last_only: just the newest."""
        tail = " order by id desc limit 1" if last_only else " order by id"
        rows = self._q("select case_id, ts, actor, type, payload from events where case_id=%s" + tail, (case_id,))
        return [event_from(*r) for r in rows]

    def events(self, case_id, limit=50):
        rows = self._q("select case_id, ts, actor, type, payload from events where case_id=%s order by ts desc, id desc limit %s",
                       (case_id, limit))
        return [event_from(*r) for r in rows]

    def approvals(self, case_id):
        return [approval_from(r[0]) for r in self._q("select data from approvals where case_id=%s order by id", (case_id,))]

    def save_approvals(self, case_id, approvals: list[Approval]):
        with self._lock, self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute("delete from approvals where case_id=%s", (case_id,))
            for a in approvals:
                cur.execute("insert into approvals(case_id, data) values(%s,%s::jsonb)", (case_id, dumps(asdict(a))))

    def executed(self, case_id):
        return {(a, v) for a, v in self._q("select action, version from executed where case_id=%s", (case_id,))}

    def mark_executed(self, case_id, action, version):
        with self._lock, self._conn.cursor() as cur:
            cur.execute("insert into executed(case_id, action, version) values(%s,%s,%s) on conflict do nothing",
                        (case_id, action, version))
            return cur.rowcount == 1

    def followups(self, case_id):
        return [followup_from(r[0]) for r in self._q("select data from followups where case_id=%s order by id", (case_id,))]

    def save_followups(self, case_id, followups: list[Followup]):
        with self._lock, self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute("delete from followups where case_id=%s", (case_id,))
            for f in followups:
                cur.execute("insert into followups(case_id, due_at, sent, data) values(%s,%s,%s,%s::jsonb)",
                            (case_id, f.due_at, f.sent_at is not None, dumps(asdict(f))))

    def all_due_followups(self, now: datetime):
        return [followup_from(r[0]) for r in self._q("select data from followups where not sent and due_at<=%s order by id", (now,))]

    def list_cases(self, space=None):
        sql = "select id, channel, phone_hash, version, data from cases"
        if space is not None:
            sql += f" where coalesce(data->>'demo_space', '')={self.placeholder}"
        rows = self._q(sql + " order by updated_at desc, id", (space,) if space is not None else ())
        return [case_from_row(*r) for r in rows]

    def seen_message(self, msg_id):
        rows = self._q("insert into seen_messages(id) values(%s) on conflict do nothing returning id", (msg_id,))
        return not rows

    def indexed_rules(self):
        return {r[0]: (r[1], r[2]) for r in self._q(
            "select id, data, embedding is not null from rule_chunks")}

    def upsert_rule_chunks(self, chunks):
        with self._lock, self._conn.transaction(), self._conn.cursor() as cur:
            for c in chunks:
                emb = c.get("embedding")
                meta = dumps({k: v for k, v in c.items() if k != "embedding"})
                cur.execute(
                    "insert into rule_chunks(id, data, text, embedding) values(%s,%s::jsonb,%s,%s::vector) "
                    "on conflict(id) do update set data=excluded.data, text=excluded.text, embedding=excluded.embedding",
                    (c["id"], meta, c["text"], _vec(emb) if emb else None))

    def rule_chunks_search(self, query_embedding, query_text, k):
        if query_embedding:
            rows = self._q("select data from rule_chunks where embedding is not null order by embedding <=> %s::vector limit %s",
                           (_vec(query_embedding), k))
            if rows:
                return [r[0] for r in rows]
        chunks = [r[0] for r in self._q("select data from rule_chunks")]
        return keyword_rank(chunks, query_text, k)

    def delete_case(self, case_id):
        with self._lock, self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute("delete from cases where id=%s", (case_id,))
            for t in ("events", "approvals", "executed", "followups", "credentials", "web_replies"):
                cur.execute(f"delete from {t} where case_id=%s", (case_id,))
