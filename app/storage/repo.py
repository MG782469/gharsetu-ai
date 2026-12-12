"""Repository interface and (de)serialisation shared by the SQLite and Postgres implementations."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from enum import Enum
from typing import Protocol

from app.domain.followups import Followup
from app.domain.models import Approval, Blocker, BlockerType, Case, DocFields, Event, Facts, Task, TaskStatus


class VersionConflict(Exception):
    pass


def _default(o):
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, Enum):
        return o.value
    raise TypeError(type(o))


def dumps(obj) -> str:
    return json.dumps(obj, default=_default, ensure_ascii=False)


def _dt(v):
    return datetime.fromisoformat(v) if v else None


def case_to_row(c: Case) -> dict:
    return {
        "id": c.id, "channel": c.channel, "phone_hash": c.phone_hash, "version": c.version,
        "data": dumps({k: v for k, v in asdict(c).items() if k not in ("id", "channel", "phone_hash", "version")}),
    }


def _task(d: dict) -> Task:
    b = d.get("blocker")
    blocker = Blocker(BlockerType(b["type"]), b["reason_hi"], b["evidence"], b["fix_hi"], b["owner"]) if b else None
    return Task(d["key"], d["title_hi"], TaskStatus(d["status"]), d["owner"], d["depends_on"], blocker,
                _dt(d.get("due_at")), d.get("corrective_for"))


def case_from_row(id_: str, channel: str, phone_hash: str | None, version: int, data: str | dict) -> Case:
    d = json.loads(data) if isinstance(data, str) else data
    return Case(id=id_, channel=channel, phone_hash=phone_hash, language=d["language"],
                literacy_mode=d["literacy_mode"], consent_at=_dt(d.get("consent_at")), version=version,
                facts=Facts.from_dict(d.get("facts")), scheme_choice=d.get("scheme_choice"), status=d["status"],
                demo_clock_days=d.get("demo_clock_days", 0), tasks=[_task(t) for t in d.get("tasks", [])],
                documents=[DocFields(**x) for x in d.get("documents", [])], facts_pending=d.get("facts_pending", {}),
                house_type=d.get("house_type"), floors=d.get("floors", 1),
                delay_stage=d.get("delay_stage"), funding_choice=d.get("funding_choice"))


def approval_from(d: dict) -> Approval:
    return Approval(d["case_id"], d["action"], d["case_version"], d["by"], _dt(d["at"]), _dt(d.get("voided_at")))


def followup_from(d: dict) -> Followup:
    return Followup(d["case_id"], _dt(d["due_at"]), d["kind"], d.get("payload", {}), _dt(d.get("sent_at")))


def event_from(case_id: str, ts, actor: str, type_: str, payload) -> Event:
    ts = ts if isinstance(ts, datetime) else datetime.fromisoformat(ts)
    return Event(case_id, ts.replace(tzinfo=None), actor, type_, json.loads(payload) if isinstance(payload, str) else payload)


class Repository(Protocol):
    def get_case(self, case_id: str) -> Case | None: ...
    def get_case_by_phone(self, phone_hash: str) -> Case | None: ...
    def save_case(self, case: Case, expected_version: int) -> None: ...
    def append_event(self, e: Event) -> None: ...
    def events(self, case_id: str, limit: int = 50) -> list[Event]: ...
    def approvals(self, case_id: str) -> list[Approval]: ...
    def save_approvals(self, case_id: str, approvals: list[Approval]) -> None: ...
    def executed(self, case_id: str) -> set[tuple[str, int]]: ...
    def mark_executed(self, case_id: str, action: str, version: int) -> bool: ...  # False: already executed
    def followups(self, case_id: str) -> list[Followup]: ...
    def save_followups(self, case_id: str, followups: list[Followup]) -> None: ...
    def all_due_followups(self, now: datetime) -> list[Followup]: ...
    def list_cases(self) -> list[Case]: ...
    def events_in_order(self, case_id: str, last_only: bool = False) -> list[Event]: ...
    def save_credential(self, code: str, case_id: str, jws: str) -> None: ...
    def add_consent_entry(self, case_id: str, ts, action: str, data: dict) -> None: ...
    def consent_entries(self, case_id: str) -> list[dict]: ...
    def get_credential(self, code: str) -> str | None: ...
    def seen_message(self, msg_id: str) -> bool: ...
    def rule_chunks_search(self, query_embedding: list[float] | None, query_text: str, k: int) -> list[dict]: ...
    def upsert_rule_chunks(self, chunks: list[dict]) -> None: ...
    def delete_case(self, case_id: str) -> None: ...


def keyword_rank(chunks: list[dict], query_text: str, k: int) -> list[dict]:
    words = [w for w in query_text.lower().split() if len(w) > 2]
    scored = [(sum(c["text"].lower().count(w) for w in words), c) for c in chunks]
    return [c for s, c in sorted(scored, key=lambda x: -x[0]) if s > 0][:k]


def make_repo(settings) -> Repository:
    if settings.storage_backend == "pg":
        from app.storage.pg_repo import PgRepository
        return PgRepository(settings.DATABASE_URL)
    from app.storage.sqlite_repo import SqliteRepository
    return SqliteRepository(settings.CASE_DB_PATH)
