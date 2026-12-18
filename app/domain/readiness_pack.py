"""Bank / SHG readiness pack: what a lender needs from a family with no salary slip. Minimal fields only."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.cashflow import CashPlan, loan_sanctioned, money_arranged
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


def repayment_sources(f) -> list[str]:
    """Only what the family itself told GharSetu. Nothing is filled in for them."""
    out = []
    if f.land_acres_irrigated or f.land_acres_unirrigated:
        acres = (f.land_acres_irrigated or 0) + (f.land_acres_unirrigated or 0)
        out.append(f"Kheti: {acres:g} acre zameen (family ne bataya; aamdani ki rakam nahi poochhi gayi)")
    if f.savings_inr:
        out.append(f"Bachat: ₹{f.savings_inr:,} (family ne bataya)")
    return out


def build_pack(case: Case, screening: list[ScreeningResult], cost: CostEstimate | None,
               cash: CashPlan | None) -> ReadinessPack:
    names_ok = any(t.key == "verify_names" and t.status == TaskStatus.DONE for t in case.tasks)
    docs = []
    latest = {d.doc_type: d for d in case.documents}
    for d in latest.values():
        if d.doc_type == "stage_photo":
            continue  # construction evidence, not a readiness document
        item = {"doc_type": d.doc_type, "verified": names_ok and d.confidence >= 0.6, "received": True}
        if d.doc_type == "bank_passbook" and d.account_no_last4:
            item["account_last4"] = d.account_no_last4[-4:]
        docs.append(item)
    land_doc = latest.get("land_record")
    f = case.facts
    land = {"irrigated_acres": f.land_acres_irrigated, "unirrigated_acres": f.land_acres_unirrigated,
            "village": land_doc.village if land_doc else None, "khata_no": land_doc.khata_no if land_doc else None,
            "plot_no": land_doc.plot_no if land_doc else None}
    from app.domain.catalog import NAMES
    sel = next((r for r in screening if r.scheme in (case.scheme_choice, NAMES.get(case.scheme_choice))), None)
    if case.scheme_choice == "SELF":
        scheme = {"scheme":"Self-funded", "status":"No scheme", "assistance_inr":0}
    elif sel:
        scheme = {"scheme": sel.scheme, "status": sel.status, "assistance_inr": sel.assistance_inr,
                  "note": sel.authority_note}
    else:  # a possible match is not a choice: nothing is assumed until the family picks
        scheme = {"scheme": "Abhi chuni nahi", "matches": ", ".join(f"{r.scheme}: {r.status}" for r in screening)}
    cost_d = {"total_inr": cost.total_inr, "stages": [s.cost_inr for s in cost.stages], "label": cost.label} if cost else {}
    cash_d = ({"max_shortfall_inr": cash.max_shortfall_inr, "gap_without_pending_loan": cash.pending_gap_inr, "stage": cash.max_shortfall_stage,
               "first_shortfall_stage": cash.first_shortfall_stage, "loan_inr": cash.loan_inr,
               "loan_months": cash.loan_months if cash.loan_inr else None, "loan_emi_inr": cash.loan_emi_inr,
               "loan_state": ("Manzoor (SIMULATED)" if loan_sanctioned(case.funding_choice) else "Manzoori baaki") if cash.loan_inr else "Nahi",
               "money_ready": "Haan" if money_arranged(cash, case.funding_choice) else "Nahi",
               "final_balance_inr": cash.final_balance_inr, "label": "assumption"} if cash else {})
    return ReadinessPack(case.id, case.version, docs, land, scheme, cost_d, cash_d, repayment_sources(f),
                         case.consent_at)
