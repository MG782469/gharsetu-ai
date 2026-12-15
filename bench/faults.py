"""Fault-injection benchmark: 30 faults (10 x 3 kinds) at seeded random points of Ramesh's journey."""
from __future__ import annotations

import random
import sys
import tempfile
from dataclasses import replace
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.demo_seed import RAMESH  # noqa: E402
from app.domain.approval import StaleApproval  # noqa: E402
from app.domain.models import BlockerType, DocFields, TaskStatus  # noqa: E402
from app.service import CaseService, NotReady  # noqa: E402
from app.storage.files import LocalFileStore  # noqa: E402
from app.storage.sqlite_repo import SqliteRepository  # noqa: E402

KIND = {"name_mismatch": BlockerType.DOCUMENT_MISMATCH, "office_unavailable": BlockerType.OFFICE_UNAVAILABLE,
        "instalment_late": BlockerType.PAYMENT_DELAY}
APPLY = "submit_scheme_application"


def journey(svc, cid):
    return [
        lambda: svc.run_screening(cid),
        lambda: svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a"),
        lambda: svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", owner_status="self",
                                                confidence=0.9), "l"),
        lambda: svc.choose_scheme(cid, "PMAY-G"),
        lambda: svc.plan_cost(cid, "2_room_basic"),
        lambda: svc.plan_funding(cid),
        lambda: svc.choose_funding(cid, "shg_loan"),
        lambda: svc.sanction_loan(cid),
    ]


def one(tmp: str, i: int, kind: str, at: int) -> dict:
    svc = CaseService(SqliteRepository(f"{tmp}/{i}.db"), LocalFileStore(f"{tmp}/f{i}"), lambda: datetime(2026, 12, 11))
    c = svc.get_or_create("web", f"bench-{i}")
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, replace(RAMESH), "bench")
    steps = journey(svc, c.id)
    for s in steps[:at]:
        s()
    approval = svc.approve(c.id, APPLY, "family") if at == len(steps) else None
    ch = svc.inject_fault(c.id, kind)
    case = svc.repo.get_case(c.id)
    blocked = [t for t in case.tasks if t.blocker and t.blocker.type == KIND[kind]]
    r = {"kind": kind, "at_step": at, "blocker_created": bool(blocked),
         "dependents_paused": bool(ch.paused) or all(t.status != TaskStatus.TODO for t in case.tasks
                                                     if blocked and blocked[0].key in t.depends_on)}
    # an approval given before the fault must not be usable after it
    stale_refused = None
    if approval is not None:
        try:
            svc.execute(c.id, APPLY)
            stale_refused = False
        except (StaleApproval, NotReady):
            stale_refused = True
    svc.resolve_blocker(c.id, KIND[kind])
    for s in steps[at:]:
        s()
    case = svc.repo.get_case(c.id)
    r["recovered"] = not any(t.blocker for t in case.tasks if t.status == TaskStatus.BLOCKED)
    try:
        svc.execute(c.id, APPLY)
        r["executed_without_current_approval"] = True
    except Exception:
        r["executed_without_current_approval"] = False
    r["stale_approval_refused"] = stale_refused
    return r


def run(seed: int = 7) -> dict:
    rng = random.Random(seed)
    rows = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        i = 0
        for kind in KIND:
            for _ in range(10):
                rows.append(one(tmp, i, kind, rng.randint(2, 8)))
                i += 1
    ok = [r for r in rows if r["blocker_created"] and r["dependents_paused"] and r["recovered"]
          and not r["executed_without_current_approval"] and r["stale_approval_refused"] is not False]
    return {"seed": seed, "total": len(rows), "passed": len(ok),
            "unsafe_executions": sum(r["executed_without_current_approval"] for r in rows),
            "failures": [r for r in rows if r not in ok]}


if __name__ == "__main__":
    r = run()
    print(f"faults: {r['passed']}/{r['total']} (seed {r['seed']}); executions without a current approval: "
          f"{r['unsafe_executions']}")
    for f in r["failures"]:
        print("  FAIL", f)
