"""The case plan as a dependency graph. Blockers pause what depends on them; clearing them replans."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.domain.models import Blocker, BlockerType, Task, TaskStatus

TASK_KEYS = ["consent", "land_details", "collect_documents", "verify_names", "scheme_screening", "choose_scheme",
             "cost_plan", "funding_plan", "apply", "stage_1", "stage_2", "stage_3", "stage_4", "stage_5"]

_DEPS = {
    "consent": [], "land_details": ["consent"], "collect_documents": ["land_details"],
    "verify_names": ["collect_documents"], "scheme_screening": ["land_details"],
    "choose_scheme": ["scheme_screening", "verify_names"], "cost_plan": ["land_details"],
    "funding_plan": ["cost_plan", "choose_scheme"], "apply": ["funding_plan"], "stage_1": ["apply"],
    "stage_2": ["stage_1"], "stage_3": ["stage_2"], "stage_4": ["stage_3"], "stage_5": ["stage_4"],
}
_TITLES = {
    "consent": "Sahmati (consent)", "land_details": "Zameen ki jaankari", "collect_documents": "Documents jama karna",
    "verify_names": "Naam milaan (documents mein)", "scheme_screening": "Yojana jaanch",
    "choose_scheme": "Yojana chunna", "cost_plan": "Kharche ka andaaza", "funding_plan": "Paise ka plan",
    "apply": "Aavedan (simulated)", "stage_1": "Neev", "stage_2": "Plinth", "stage_3": "Deewar",
    "stage_4": "Chhat", "stage_5": "Finishing",
}
_OWNERS = {"apply": "janai_cafe", **{f"stage_{i}": "mason" for i in range(1, 6)}}

BLOCKER_TEMPLATES: dict[BlockerType, dict] = {
    BlockerType.DOCUMENT_MISMATCH: {
        "reason_hi": "Documents mein naam alag-alag hai.",
        "fix_hi": "Panchayat / circle office mein naam sudhaar karwaayein, phir nayi photo bhejein.",
        "owner": "panchayat", "title_hi": "Naam sudhaar karwaana"},
    BlockerType.MISSING_DOCUMENT: {
        "reason_hi": "Zaroori document abhi nahi mila.",
        "fix_hi": "Document ki saaf photo bhejein; na ho to JanAI Café se banwaayein.",
        "owner": "family", "title_hi": "Kami wala document bhejna"},
    BlockerType.OWNER_NOT_APPLICANT: {
        "reason_hi": "Zameen abhi kisi aur (jaise swargiya rishtedaar) ke naam par darj hai.",
        "fix_hi": "Circle office mein mutation / varasat ki prakriya — GharSetu malikana tay nahi karta.",
        "owner": "circle_office", "title_hi": "Mutation / varasat"},
    BlockerType.OFFICE_UNAVAILABLE: {
        "reason_hi": "Tay din par office band tha / adhikari nahi mile.",
        "fix_hi": "JanAI Café nayi tarikh book karega; tab tak baaki kaam chalta rahega.",
        "owner": "janai_cafe", "title_hi": "Office visit dobara tay karna"},
    BlockerType.PAYMENT_DELAY: {
        "reason_hi": "Kisht samay par nahi aayi.",
        "fix_hi": "Paise ka plan dobara banayein: kaam aage-peeche karein ya SHG se madad lein.",
        "owner": "family", "title_hi": "Paise ka plan dobara banana"},
    BlockerType.FUNDING_GAP: {
        "reason_hi": "Kisi stage par paise kam pad rahe hain.",
        "fix_hi": "Bachat, SHG loan ya apni mazdoori ka asar dekhein. Sirf kaam rokne se paise nahi badhte.",
        "owner": "family", "title_hi": "Funding option chunna"},
    BlockerType.STAGE_STALLED: {
        "reason_hi": "Is stage ki photo/update der se nahi aayi.",
        "fix_hi": "Mistri se baat karein aur stage ki photo bhejein; dikkat ho to batayein.",
        "owner": "mason", "title_hi": "Ruke kaam ko dekhna"},
}


@dataclass
class PlanChange:
    tasks: list[Task]
    created: list[str] = field(default_factory=list)
    paused: list[str] = field(default_factory=list)
    unpaused: list[str] = field(default_factory=list)
    closed: list[str] = field(default_factory=list)
    diff_hi: str = ""


def make_blocker(kind: BlockerType, evidence: dict) -> Blocker:
    t = BLOCKER_TEMPLATES[kind]
    return Blocker(kind, t["reason_hi"], evidence, t["fix_hi"], t["owner"])


def initial_plan() -> list[Task]:
    return [Task(k, _TITLES[k], TaskStatus.TODO, _OWNERS.get(k, "family"), list(_DEPS[k])) for k in TASK_KEYS]


def _index(tasks: list[Task]) -> dict[str, Task]:
    return {t.key: t for t in tasks}


def _dependents(tasks: list[Task], key: str) -> list[str]:
    out, frontier = [], [key]
    while frontier:
        cur = frontier.pop()
        for t in tasks:
            if cur in t.depends_on and t.key not in out:
                out.append(t.key)
                frontier.append(t.key)
    return [t.key for t in tasks if t.key in out]


def _ancestors(tasks: list[Task], key: str) -> set[str]:
    idx, seen, frontier = _index(tasks), set(), [key]
    while frontier:
        for d in idx[frontier.pop()].depends_on:
            if d not in seen and d in idx:
                seen.add(d)
                frontier.append(d)
    return seen


def complete(tasks: list[Task], key: str) -> PlanChange:
    tasks = deepcopy(tasks)
    t = _index(tasks)[key]
    t.status, t.blocker = TaskStatus.DONE, None
    return PlanChange(tasks, closed=[key])


def raise_blocker(tasks: list[Task], task_key: str, blocker: Blocker, now: datetime) -> PlanChange:
    tasks = deepcopy(tasks)
    idx = _index(tasks)
    fix_key = f"fix_{blocker.type.value.lower()}"
    target = idx[task_key]
    if target.status == TaskStatus.BLOCKED and target.blocker and target.blocker.type == blocker.type:
        return PlanChange(tasks)
    target.status, target.blocker = TaskStatus.BLOCKED, blocker
    created = []
    if fix_key in idx:
        fix = idx[fix_key]
        fix.status, fix.corrective_for, fix.due_at = TaskStatus.TODO, task_key, now + timedelta(days=3)
    else:
        title = BLOCKER_TEMPLATES[blocker.type]["title_hi"]
        fix = Task(fix_key, title, TaskStatus.TODO, blocker.owner, [], due_at=now + timedelta(days=3),
                   corrective_for=task_key)
        tasks.insert(tasks.index(target), fix)
        created.append(fix_key)
    paused = []
    for key in _dependents(tasks, task_key):
        t = _index(tasks)[key]
        if t.status not in (TaskStatus.DONE, TaskStatus.PAUSED):
            t.status = TaskStatus.PAUSED
            paused.append(key)
    diff = f"Rukawat: {blocker.reason_hi} Naya kaam: '{fix.title_hi}' ({fix.owner})." + (
        f" {len(paused)} aage ke kaam roke gaye." if paused else "")
    return PlanChange(tasks, created=created, paused=paused, diff_hi=diff)


def clear_blocker(tasks: list[Task], blocker_type: BlockerType, now: datetime) -> PlanChange:
    tasks = deepcopy(tasks)
    idx = _index(tasks)
    closed, reasons = [], []
    for t in tasks:
        if t.status == TaskStatus.BLOCKED and t.blocker and t.blocker.type == blocker_type:
            reasons.append(t.blocker.reason_hi)
            t.blocker = None
            t.status = TaskStatus.TODO
            closed.append(t.key)
    for key in closed:  # a task freed from this blocker still waits if something above it is blocked
        if any(idx[a].status == TaskStatus.BLOCKED for a in _ancestors(tasks, key)):
            idx[key].status = TaskStatus.PAUSED
    fix_key = f"fix_{blocker_type.value.lower()}"
    if fix_key in idx and idx[fix_key].status != TaskStatus.DONE:
        idx[fix_key].status = TaskStatus.DONE
        closed.append(fix_key)
    unpaused = []
    for t in tasks:
        if t.status == TaskStatus.PAUSED:
            blocked_above = any(idx[a].status == TaskStatus.BLOCKED for a in _ancestors(tasks, t.key))
            if not blocked_above:
                t.status = TaskStatus.TODO
                unpaused.append(t.key)
    if not closed:
        return PlanChange(tasks)
    before = reasons[0] if reasons else "rukawat"
    diff = f"Pehle: {before} → Ab: rukawat hat gayi" + (f"; {len(unpaused)} kaam phir se chalu." if unpaused else ".")
    return PlanChange(tasks, unpaused=unpaused, closed=closed, diff_hi=diff)


def next_task(tasks: list[Task]) -> Task | None:
    idx = _index(tasks)
    for t in tasks:
        if t.corrective_for and t.status in (TaskStatus.TODO, TaskStatus.IN_PROGRESS):
            return t
    for t in tasks:
        if t.status in (TaskStatus.TODO, TaskStatus.IN_PROGRESS) and not t.corrective_for:
            if all(idx[d].status == TaskStatus.DONE for d in t.depends_on if d in idx):
                return t
    return next((t for t in tasks if t.status == TaskStatus.BLOCKED), None)


def open_blockers(tasks: list[Task]) -> list[Task]:
    return [t for t in tasks if t.status == TaskStatus.BLOCKED]
