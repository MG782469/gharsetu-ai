"""Bank / SHG readiness pack: what a lender needs from a family with no salary slip. Minimal fields only."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.cashflow import CashPlan
from app.domain.cost import CostEstimate
from app.domain.models import Case, TaskStatus
from app.domain.rules.engine import ScreeningResult

FIELDS_SHARED = ["documents (type + verified)", "land (area, village, khata/plot)", "scheme status",
                 "cost plan by stage", "cash-flow and gap", "repayment sources", "consent time"]


@dataclass
class ReadinessPack:
    case_id: str
    version: int
    documents: list[dict]
    land: dict
    scheme: dict
    cost: dict
    cash: dict
    repayment_sources: list[str]
    consent_at: datetime | None
    fields_shared: list[str] = field(default_factory=lambda: list(FIELDS_SHARED))
    label: str = "Taiyaari summary — loan ki manzoori nahi. Synthetic demo data."


def build_pack(case: Case, screening: list[ScreeningResult], cost: CostEstimate | None,
               cash: CashPlan | None) -> ReadinessPack:
    names_ok = any(t.key == "verify_names" and t.status == TaskStatus.DONE for t in case.tasks)
    docs = []
    for d in case.documents:
        item = {"doc_type": d.doc_type, "verified": names_ok and d.confidence >= 0.6}
        if d.doc_type == "bank_passbook" and d.account_no_last4:
            item["account_last4"] = d.account_no_last4[-4:]
        docs.append(item)
    land_doc = next((d for d in case.documents if d.doc_type == "land_record"), None)
    f = case.facts
    land = {"irrigated_acres": f.land_acres_irrigated, "unirrigated_acres": f.land_acres_unirrigated,
            "village": land_doc.village if land_doc else None, "khata_no": land_doc.khata_no if land_doc else None,
            "plot_no": land_doc.plot_no if land_doc else None}
    chosen = case.scheme_choice
    sel = next((r for r in screening if r.scheme == chosen), screening[0] if screening else None)
    scheme = {"scheme": sel.scheme, "status": sel.status, "assistance_inr": sel.assistance_inr,
              "note": sel.authority_note} if sel else {}
    cost_d = {"total_inr": cost.total_inr, "stages": [s.cost_inr for s in cost.stages], "label": cost.label} if cost else {}
    cash_d = ({"max_shortfall_inr": cash.max_shortfall_inr, "stage": cash.max_shortfall_stage,
               "final_balance_inr": cash.final_balance_inr, "label": "assumption"} if cash else {})
    repayment = ["Kheti ki aamdani (mausami)", "Mazdoori ke din (MGNREGA sahit)", "SHG bachat"]
    return ReadinessPack(case.id, case.version, docs, land, scheme, cost_d, cash_d, repayment, case.consent_at)
