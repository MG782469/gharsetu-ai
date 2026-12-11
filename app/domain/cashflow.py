"""Stage-wise cash simulation: where does the family run out of money?"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.cost import LABOUR_SHARE

SHG_RATE_PER_YEAR = 0.12   # assumption
SHG_MONTHS = 6             # assumption
OWN_LABOUR_FRACTION = 0.5  # assumption: family does half the labour of the worst stage

_INFLOWS = {
    "PMAY-G": [0, 0, 20000, 40000, 60000],     # assumption: synthetic stage-linked release of ₹1.20 lakh
    "AAY": [0, 50000, 50000, 50000, 50000],    # assumption: schedule unverified, ₹2 lakh total
}


@dataclass
class StageRow:
    stage: int
    cost_inr: int
    inflow_inr: int
    balance_inr: int
    shortfall_inr: int


@dataclass
class CashPlan:
    rows: list[StageRow]
    max_shortfall_inr: int
    max_shortfall_stage: int | None
    final_balance_inr: int
    assumptions: list[str] = field(default_factory=list)


def scheme_inflows(scheme: str, n_stages: int = 5, delay_stage: int | None = None) -> list[int]:
    flows = list(_INFLOWS.get(scheme, [0] * n_stages))[:n_stages]
    if delay_stage and 1 <= delay_stage < n_stages:
        k = delay_stage - 1
        flows[k + 1] += flows[k]
        flows[k] = 0
    return flows


def simulate(savings_inr: int, stage_costs: list[int], inflows: list[int]) -> CashPlan:
    rows, balance = [], savings_inr
    for i, cost in enumerate(stage_costs):
        inflow = inflows[i] if i < len(inflows) else 0
        balance = balance + inflow - cost
        rows.append(StageRow(i + 1, cost, inflow, balance, max(0, -balance)))
    worst = max(rows, key=lambda r: r.shortfall_inr) if rows else None
    max_short = worst.shortfall_inr if worst else 0
    return CashPlan(rows, max_short, worst.stage if worst and max_short > 0 else None, balance,
                    ["Kisht ki tarikh aur rakam: assumption (sarkari release schedule nahi)",
                     "Kharcha: indicative estimate, quotation nahi"])


def funding_options(plan: CashPlan) -> list[dict]:
    if plan.max_shortfall_inr <= 0:
        return []
    worst = plan.rows[plan.max_shortfall_stage - 1]
    costs = [r.cost_inr for r in plan.rows]
    inflows = [r.inflow_inr for r in plan.rows]
    savings = plan.rows[0].balance_inr - inflows[0] + costs[0]
    options = []
    k = plan.max_shortfall_stage - 1
    if k + 1 < len(costs):
        moved = costs[:]
        moved[k + 1] += moved[k]
        moved[k] = 0
        after = simulate(savings, moved, inflows)
        gain = plan.rows[k].shortfall_inr - after.rows[k].shortfall_inr
        options.append({"key": "reschedule_stage", "title_hi": f"Stage {k + 1} ka kaam agli kisht aane tak rokein",
                        "effect_inr": gain, "label": "assumption"})
    interest = round(plan.max_shortfall_inr * SHG_RATE_PER_YEAR * SHG_MONTHS / 12)
    options.append({"key": "shg_loan", "title_hi": f"SHG se loan (andaazan byaaj ₹{interest}, {SHG_MONTHS} mahine, 12% saalana)",
                    "effect_inr": plan.max_shortfall_inr, "cost_inr": interest, "label": "assumption"})
    saved = round(worst.cost_inr * LABOUR_SHARE * OWN_LABOUR_FRACTION / 100) * 100
    options.append({"key": "own_labour", "title_hi": "Parivaar khud aadhi mazdoori kare (MGNREGA din bhi jodein)",
                    "effect_inr": saved, "label": "assumption"})
    return options
