"""Proactive follow-ups for a case that runs for months. demo_clock_days lets the demo jump ahead in time."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.domain.models import Case, TaskStatus

STAGE_PHOTO_AFTER_DAYS = 14
INSTALMENT_CHECK_AFTER_DAYS = 21
STALL_GRACE_DAYS = 7
_OFFICE_OWNERS = {"panchayat", "circle_office", "janai_cafe"}


@dataclass
class Followup:
    case_id: str
    due_at: datetime
    kind: str  # office_visit | stage_photo | instalment_check
    payload: dict = field(default_factory=dict)
    sent_at: datetime | None = None


def schedule_for(case: Case, now: datetime) -> list[Followup]:
    out: list[Followup] = []
    for t in case.tasks:
        if t.corrective_for and t.status == TaskStatus.TODO and t.owner in _OFFICE_OWNERS:
            out.append(Followup(case.id, t.due_at or now + timedelta(days=3), "office_visit",
                                {"task": t.key, "title_hi": t.title_hi, "owner": t.owner}))
    status = {t.key: t.status for t in case.tasks}
    if status.get("apply") == TaskStatus.DONE:
        nxt = next((i for i in range(1, 6) if status.get(f"stage_{i}") != TaskStatus.DONE), None)
        if nxt:
            out.append(Followup(case.id, now + timedelta(days=STAGE_PHOTO_AFTER_DAYS), "stage_photo", {"stage": nxt}))
            if case.scheme_choice == "SELF":
                return out
            out.append(Followup(case.id, now + timedelta(days=INSTALMENT_CHECK_AFTER_DAYS), "instalment_check",
                                {"stage": nxt}))
    return out


def _effective(now: datetime, demo_clock_days: int) -> datetime:
    return now + timedelta(days=demo_clock_days)


def due(followups: list[Followup], now: datetime, demo_clock_days: int) -> list[Followup]:
    eff = _effective(now, demo_clock_days)
    return [f for f in followups if f.sent_at is None and f.due_at <= eff]


def message_hi(f: Followup) -> str:
    if f.kind == "office_visit":
        return f"Yaad dilaana: '{f.payload.get('title_hi', 'office visit')}' ka kaam baaki hai. Ho gaya to batayein, ya JanAI Café se madad lein."
    if f.kind == "stage_photo":
        return f"Stage {f.payload.get('stage')} ka kaam kaisa chal raha hai? Ek photo bhejein taaki agla kadam tay ho."
    if f.kind == "instalment_check":
        return f"Kya stage {f.payload.get('stage')} ki kisht aa gayi? 'Haan' ya 'Nahi' likhein — der ho to plan badal denge."
    return "GharSetu: aapke case mein agla kadam baaki hai."


def stalled_stage(case: Case, followups: list[Followup], now: datetime, demo_clock_days: int) -> int | None:
    eff = _effective(now, demo_clock_days)
    status = {t.key: t.status for t in case.tasks}
    for f in followups:
        stage = f.payload.get("stage")
        if f.kind == "stage_photo" and stage and status.get(f"stage_{stage}") != TaskStatus.DONE:
            if eff > f.due_at + timedelta(days=STALL_GRACE_DAYS):
                return stage
    return None
