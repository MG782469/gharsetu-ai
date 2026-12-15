"""SQLite repository for local development and tests."""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from app.domain.followups import Followup
from app.domain.models import Approval, Case, Event
from app.storage.repo import (ReplyStore, VersionConflict, approval_from, case_from_row, case_to_row, dumps, event_from,
                              followup_from, keyword_rank)

SCHEMA = (Path(__file__).parent / "schema_sqlite.sql").read_text(encoding="utf-8")


class SqliteRepository(ReplyStore):
    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.executescript(SCHEMA)

    def _q(self, sql: str, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            rows = cur.fetchall()
            self._db.commit()
            return rows

    def get_case(self, case_id):
        rows = self._q("select id, channel, phone_hash, version, data from cases where id=?", (case_id,))
        return case_from_row(*rows[0]) if rows else None

    def get_case_by_phone(self, phone_hash):
        rows = self._q("select id, channel, phone_hash, version, data from cases where phone_hash=?", (phone_hash,))
        return case_from_row(*rows[0]) if rows else None

    def save_case(self, case: Case, expected_version: int) -> None:
        row = case_to_row(case)
        with self._lock:
            cur = self._db.execute("select version from cases where id=?", (case.id,)).fetchone()
            stored = cur[0] if cur else 0
            if stored != expected_version:
                raise VersionConflict(f"stored v{stored}, expected v{expected_version}")
            self._db.execute(
                "insert into cases(id, channel, phone_hash, version, data, updated_at) values(?,?,?,?,?,datetime('now')) "
                "on conflict(id) do update set channel=excluded.channel, phone_hash=excluded.phone_hash, "
                "version=excluded.version, data=excluded.data, updated_at=excluded.updated_at",
                (row["id"], row["channel"], row["phone_hash"], row["version"], row["data"]))
            self._db.commit()

    def append_event(self, e: Event) -> None:
        self._q("insert into events(case_id, ts, actor, type, payload) values(?,?,?,?,?)",
                (e.case_id, e.ts.isoformat(), e.actor, e.type, dumps(e.payload)))

    def add_consent_entry(self, case_id, ts, action, data):
        self._q("insert into consent_ledger(case_id, ts, action, data) values(?,?,?,?)",
                (case_id, ts.isoformat(), action, dumps(data)))

    def consent_entries(self, case_id):
        rows = self._q("select ts, action, data from consent_ledger where case_id=? order by id", (case_id,))
        return [{"ts": (t if isinstance(t, str) else t.isoformat()), "action": a,
                 **(json.loads(d) if isinstance(d, str) else d)} for t, a, d in rows]

    def save_credential(self, code, case_id, jws):
        self._q("insert into credentials(id, case_id, jws) values(?,?,?)", (code, case_id, jws))

    def get_credential(self, code):
        rows = self._q("select jws from credentials where id=?", (code,))
        return rows[0][0] if rows else None

    def events_in_order(self, case_id, last_only=False):
        """A case's events oldest first by insert order (the audit chain order); last_only: just the newest."""
        tail = " order by id desc limit 1" if last_only else " order by id"
        rows = self._q("select case_id, ts, actor, type, payload from events where case_id=?" + tail, (case_id,))
        return [event_from(*r) for r in rows]

    def events(self, case_id, limit=50):
        rows = self._q("select case_id, ts, actor, type, payload from events where case_id=? order by ts desc, id desc limit ?",
                       (case_id, limit))
        return [event_from(*r) for r in rows]

    def approvals(self, case_id):
        rows = self._q("select data from approvals where case_id=?", (case_id,))
        return [approval_from(json.loads(r[0])) for r in rows]

    def save_approvals(self, case_id, approvals: list[Approval]):
        with self._lock:
            self._db.execute("delete from approvals where case_id=?", (case_id,))
            self._db.executemany("insert into approvals(case_id, data) values(?,?)",
                                 [(case_id, dumps(asdict(a))) for a in approvals])
            self._db.commit()

    def executed(self, case_id):
        return {(a, v) for a, v in self._q("select action, version from executed where case_id=?", (case_id,))}

    def mark_executed(self, case_id, action, version):
        with self._lock:
            cur = self._db.execute("insert or ignore into executed(case_id, action, version) values(?,?,?)",
                                   (case_id, action, version))
            self._db.commit()
            return cur.rowcount == 1

    def followups(self, case_id):
        rows = self._q("select data from followups where case_id=?", (case_id,))
        return [followup_from(json.loads(r[0])) for r in rows]

    def save_followups(self, case_id, followups: list[Followup]):
        with self._lock:
            self._db.execute("delete from followups where case_id=?", (case_id,))
            self._db.executemany("insert into followups(case_id, due_at, sent, data) values(?,?,?,?)",
                                 [(case_id, f.due_at.isoformat(), 1 if f.sent_at else 0, dumps(asdict(f))) for f in followups])
            self._db.commit()

    def all_due_followups(self, now: datetime):
        rows = self._q("select data from followups where sent=0 and due_at<=?", (now.isoformat(),))
        return [followup_from(json.loads(r[0])) for r in rows]

    def list_cases(self, space=None):
        sql = "select id, channel, phone_hash, version, data from cases"
        if space is not None:
            sql += f" where coalesce(json_extract(data, '$.demo_space'), '')={self.placeholder}"
        rows = self._q(sql + " order by updated_at desc, id", (space,) if space is not None else ())
        return [case_from_row(*r) for r in rows]

    def seen_message(self, msg_id):
        with self._lock:
            cur = self._db.execute("insert or ignore into seen_messages(id) values(?)", (msg_id,))
            self._db.commit()
            return cur.rowcount == 0

    def indexed_rules(self):
        result = {}
        for row in self._q("select data from rule_chunks"):
            item = json.loads(row[0])
            result[item["id"]] = (item, bool(item.pop("embedding", None)))
        return result

    def upsert_rule_chunks(self, chunks):
        with self._lock:
            self._db.executemany(
                "insert or replace into rule_chunks(id, data) values(?,?)",
                [(c["id"], dumps(c)) for c in chunks])
            self._db.commit()

    def rule_chunks_search(self, query_embedding, query_text, k):
        chunks = [json.loads(r[0]) for r in self._q("select data from rule_chunks")]
        if query_embedding and chunks and all(c.get("embedding") for c in chunks):
            def cos(v):
                dot = sum(a * b for a, b in zip(v, query_embedding))
                na = sum(a * a for a in v) ** 0.5
                nb = sum(b * b for b in query_embedding) ** 0.5
                return dot / (na * nb or 1.0)
            chunks = sorted(chunks, key=lambda c: -cos(c["embedding"]))[:k]
        else:
            chunks = keyword_rank(chunks, query_text, k)
        return [{key: v for key, v in c.items() if key != "embedding"} for c in chunks]

    def delete_case(self, case_id):
        with self._lock:
            for t in ("cases", "events", "approvals", "executed", "followups", "credentials", "web_replies"):
                col = "id" if t == "cases" else "case_id"
                self._db.execute(f"delete from {t} where {col}=?", (case_id,))
            self._db.commit()
