"""Housing Readiness Passport: one living card of done / blocked / next step."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.amounts import format_inr
from app.domain.cashflow import CashPlan
from app.domain.models import Case, Event, TaskStatus
from app.domain.plan import next_task, open_blockers
from app.domain.rules.engine import ScreeningResult

FOOTNOTE = "Readiness is a checklist, not eligibility or approval."
CHECK_LABELS = ["Zameen ki jaankari", "Documents (Aadhaar + zameen ke kagaz)", "Naam milaan",
                "Yojana jaanch", "Kharcha aur paise ka plan"]
STATUS_HI = {"POTENTIAL_MATCH": "sambhavit match", "UNVERIFIED": "jaankari adhoori (unverified)",
             "LIKELY_EXCLUDED": "shayad bahar (niyam dekhein)"}
EVENT_HI = {
    "CONSENT": "Sahmati mili", "FACTS_UPDATED": "Jaankari update hui", "DOCUMENT_ADDED": "Document mila",
    "BLOCKER_RAISED": "Rukawat mili", "REPLANNED": "Plan dobara bana", "SCREENED": "Yojana jaanch hui",
    "SCHEME_CHOSEN": "Yojana chuni gayi", "COST_PLANNED": "Kharcha nikala", "FUNDING_PLANNED": "Paise ka plan bana",
    "APPROVED": "Haan mili", "APPROVALS_VOIDED": "Purani Haan radd (case badla)", "ACTION_SIMULATED": "Kaam hua (simulated)",
    "FAULT_INJECTED": "Demo: rukawat daali gayi", "FOLLOWUP_SENT": "Yaad dilaaya", "TIME_SKIP": "Demo: samay aage",
    "LLM_FALLBACK": "AI fallback",
}


@dataclass
class Passport:
    readiness_pct: int
    checks: list[tuple[str, bool]]
    next_step_hi: str
    open_blockers: list[dict]
    scheme_status: list[dict]
    max_gap_inr: int | None
    recent_events: list[str] = field(default_factory=list)
    footnote: str = FOOTNOTE


def _done(case: Case, key: str) -> bool:
    return any(t.key == key and t.status == TaskStatus.DONE for t in case.tasks)


def build_passport(case: Case, screening: list[ScreeningResult], cash: CashPlan | None,
                   events: list[Event]) -> Passport:
    f = case.facts
    doc_types = {d.doc_type for d in case.documents}
    checks = [
        (CHECK_LABELS[0], f.land_acres_irrigated is not None or f.land_acres_unirrigated is not None),
        (CHECK_LABELS[1], {"aadhaar", "land_record"} <= doc_types),
        (CHECK_LABELS[2], _done(case, "verify_names")),
        (CHECK_LABELS[3], _done(case, "scheme_screening")),
        (CHECK_LABELS[4], _done(case, "funding_plan")),
    ]
    pct = round(100 * sum(ok for _, ok in checks) / len(checks))
    nt = next_task(case.tasks)
    if nt is None:
        next_step = "Sab kaam poore. Badhai!"
    elif nt.corrective_for and nt.key.startswith("fix_"):
        blocked = next((t for t in case.tasks if t.key == nt.corrective_for), None)
        fix = blocked.blocker.fix_hi if blocked and blocked.blocker else ""
        next_step = f"{nt.title_hi}: {fix}".strip()
    else:
        next_step = nt.title_hi
    blockers = [{"type": t.blocker.type.value, "reason_hi": t.blocker.reason_hi, "owner": t.blocker.owner}
                for t in open_blockers(case.tasks) if t.blocker]
    schemes = [{"scheme": r.scheme, "status": r.status, "status_hi": STATUS_HI[r.status],
                "assistance_inr": r.assistance_inr} for r in screening]
    recent = [EVENT_HI.get(e.type, e.type) for e in events[:5]]
    return Passport(pct, checks, next_step, blockers, schemes,
                    cash.max_shortfall_inr if cash else None, recent)


def render_whatsapp(p: Passport) -> str:
    lines = ["🏠 *Housing Readiness Passport*", f"Taiyaari: *{p.readiness_pct}%*"]
    for label, ok in p.checks:
        lines.append(f"{'✅' if ok else '⏳'} {label}")
    for b in p.open_blockers:
        lines.append(f"⚠️ {b['reason_hi']}")
    for s in p.scheme_status:
        lines.append(f"📋 {s['scheme']}: {s['status_hi']}")
    if p.max_gap_inr:
        lines.append(f"💰 Sabse bada paise ka gap: {format_inr(p.max_gap_inr)} (assumption)")
    lines.append(f"👉 Agla kadam: {p.next_step_hi}")
    if p.recent_events:
        lines.append("🕘 " + " · ".join(p.recent_events[:3]))
    lines.append(f"_{p.footnote}_")
    text = "\n".join(lines)
    return text if len(text) <= 1024 else text[:1000] + "…\n_" + p.footnote + "_"


def render_tts_hi(p: Passport) -> str:
    parts = [f"Aapki ghar ki taiyaari {p.readiness_pct} pratishat hai."]
    if p.open_blockers:
        parts.append("Rukawat: " + " ".join(b["reason_hi"] for b in p.open_blockers))
    parts.append(f"Agla kadam: {p.next_step_hi}")
    text = " ".join(parts)
    return text[:900]
