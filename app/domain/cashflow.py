"""Stage-wise cash simulation: where does the family run out of money?"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.cost import LABOUR_SHARE

SHG_RATE_PER_YEAR = 0.12   # assumption
SHG_MONTHS = 6             # assumption
OWN_LABOUR_FRACTION = 0.5  # assumption: family does half the labour of every stage

_INFLOWS = {
    "PMAY-G": [0, 0, 20000, 40000, 60000],     # assumption: synthetic stage-linked release of ₹1.20 lakh
    "AAY": [0, 50000, 50000, 50000, 50000],    # assumption: schedule unverified, ₹2 lakh total
}
EMI_INCOME_LIMIT = 0.4     # assumption: an EMI above 40% of monthly household income is flagged as hard to repay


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
    first_shortfall_stage: int | None = None   # where the money first runs out: construction stops here
    loan_inr: int = 0                          # SHG loan the family chose, counted as money in (assumption)
    pending_gap_inr: int | None = None  # shortfall without the unapproved SHG loan
    loan_cost_inr: int = 0
    loan_emi_inr: int = 0
    loan_months: int = SHG_MONTHS
    choices: list[str] = field(default_factory=list)


def scheme_inflows(scheme: str, n_stages: int = 5, delay_stage: int | None = None, *, high_region=False) -> list[int]:
    flows = list(_INFLOWS.get(scheme, [0] * n_stages))[:n_stages]
    if high_region and scheme == "PMAY-G" and len(flows) == 5:
        flows[-1] += 10000  # illustrative timing only
    if delay_stage and 1 <= delay_stage <= n_stages:
        k = delay_stage - 1
        if k + 1 < n_stages:
            flows[k + 1] += flows[k]
        flows[k] = 0  # the last instalment late: it is simply not there before the house is finished
    return flows


def simulate(savings_inr: int, stage_costs: list[int], inflows: list[int], extra: list[int] | None = None) -> CashPlan:
    rows, balance = [], savings_inr
    for i, cost in enumerate(stage_costs):
        inflow = (inflows[i] if i < len(inflows) else 0) + (extra[i] if extra and i < len(extra) else 0)
        balance = balance + inflow - cost
        rows.append(StageRow(i + 1, cost, inflow, balance, max(0, -balance)))
    worst = max(rows, key=lambda r: r.shortfall_inr) if rows else None
    max_short = worst.shortfall_inr if worst else 0
    first = next((r.stage for r in rows if r.shortfall_inr), None)
    return CashPlan(rows, max_short, worst.stage if worst and max_short > 0 else None, balance,
                    ["Kisht ki tarikh aur rakam: assumption (sarkari release schedule nahi)",
                     "Kharcha: indicative estimate, quotation nahi"], first_shortfall_stage=first)


# ---------- the family's money choices, and what each really does to the plan ----------
FUNDING_KEYS = ("own_labour", "shg_loan", "reschedule_stage")


def parse_choices(raw: str | None) -> dict[str, int]:
    """Stored as "own_labour,shg_loan:35000[:ok]": the loan keeps the amount agreed when it was chosen;
    ":ok" once the SHG has sanctioned it."""
    out: dict[str, int] = {}
    for tok in (raw or "").split(","):
        key, _, rest = tok.strip().partition(":")
        amt = rest.split(":")[0]
        if key in FUNDING_KEYS:
            out[key] = int(amt) if amt.isdigit() else 0
    return out


def loan_sanctioned(raw: str | None) -> bool:
    """Choosing an SHG loan is a plan; the SHG saying yes is a separate, later step."""
    return any(t.strip().startswith("shg_loan:") and t.strip().endswith(":ok") for t in (raw or "").split(","))


def money_arranged(plan: CashPlan | None, raw: str | None) -> bool:
    """One rule for the passport, bank and submission, independent of stale task flags."""
    return bool(plan and not plan.max_shortfall_inr and
                (not plan.loan_inr or loan_sanctioned(raw)))


def format_choices(choices: dict[str, int], sanctioned: bool = False) -> str:
    return ",".join((f"{k}:{v}" + (":ok" if sanctioned else "")) if k == "shg_loan" else k for k, v in choices.items())


def labour_saving(cost: int) -> int:
    return round(cost * LABOUR_SHARE * OWN_LABOUR_FRACTION / 100) * 100


def _round_up(n: int, step: int = 1000) -> int:
    return -(-n // step) * step


def plan_with(savings_inr: int, stage_costs: list[int], inflows: list[int], choices: dict[str, int], *, sanctioned: bool = False, months: int = SHG_MONTHS) -> CashPlan:
    """The cash plan after the family's choices. Waiting to save ("reschedule_stage") brings no money by itself."""
    costs = [c - labour_saving(c) for c in stage_costs] if "own_labour" in choices else list(stage_costs)
    plan = simulate(savings_inr, costs, inflows)
    loan = choices.get("shg_loan", 0)
    if loan:
        base_first = plan.first_shortfall_stage or 1
        extra = [0] * len(costs)
        extra[base_first - 1] = loan  # the SHG pays out when the money first runs out
        unfunded = plan.max_shortfall_inr
        plan = simulate(savings_inr, costs, inflows, extra)
        if not sanctioned:
            plan.pending_gap_inr = unfunded
        plan.loan_inr = loan
        if months not in (6, 12):
            raise ValueError("Unsupported repayment term")
        plan.loan_months = months
        plan.loan_cost_inr = round(loan * SHG_RATE_PER_YEAR * months / 12)
        plan.loan_emi_inr = round((loan + plan.loan_cost_inr) / months)
        status = "manzoor (SIMULATED)" if sanctioned else "SHG se pakka hona baaki (assumption)"
        plan.assumptions.append(f"SHG loan ₹{loan:,} · {months} months · {status}")
    plan.choices = list(choices)
    return plan


def loan_needed(savings_inr: int, stage_costs: list[int], inflows: list[int], choices: dict[str, int]) -> int:
    """The SHG loan that closes the deepest gap left after the family's other choices (rounded up to ₹1,000)."""
    others = {k: v for k, v in choices.items() if k != "shg_loan"}
    return _round_up(plan_with(savings_inr, stage_costs, inflows, others).max_shortfall_inr)


def _inputs(plan: CashPlan) -> tuple[int, list[int], list[int]]:
    costs = [r.cost_inr for r in plan.rows]
    inflows = [r.inflow_inr for r in plan.rows]
    savings = plan.rows[0].balance_inr - inflows[0] + costs[0]
    return savings, costs, inflows


def funding_options(plan: CashPlan, savings_inr: int | None = None, stage_costs: list[int] | None = None,
                    inflows: list[int] | None = None, choices: dict[str, int] | None = None,
                    income_month_inr: int | None = None) -> list[dict]:
    """Each option with the gap it would leave. Only an option that leaves no gap "resolves" the shortfall."""
    if plan.max_shortfall_inr <= 0:
        return []
    if savings_inr is None or stage_costs is None or inflows is None:
        savings_inr, stage_costs, inflows = _inputs(plan)
    choices = dict(choices or {})
    first = plan.first_shortfall_stage or plan.max_shortfall_stage
    options = []
    if "own_labour" not in choices:
        after = plan_with(savings_inr, stage_costs, inflows, {**choices, "own_labour": 0})
        options.append({"key": "own_labour", "title_hi": "Parivaar khud aadhi mazdoori kare (MGNREGA din bhi jodein)",
                        "effect_inr": plan.max_shortfall_inr - after.max_shortfall_inr,
                        "remaining_gap_inr": after.max_shortfall_inr, "resolves": after.max_shortfall_inr == 0,
                        "label": "assumption"})
    if "shg_loan" not in choices:
        loan = loan_needed(savings_inr, stage_costs, inflows, choices)
        after = plan_with(savings_inr, stage_costs, inflows, {**choices, "shg_loan": loan})
        opt = {"key": "shg_loan", "loan_inr": loan, "cost_inr": after.loan_cost_inr, "emi_inr": after.loan_emi_inr,
               "title_hi": (f"SHG se ₹{loan:,} loan, stage {first} par (andaazan byaaj ₹{after.loan_cost_inr:,}, "
                            f"{SHG_MONTHS} mahine mein ~₹{after.loan_emi_inr:,}/mahina)"),
               "effect_inr": loan, "remaining_gap_inr": after.max_shortfall_inr,
               "resolves": after.max_shortfall_inr == 0, "label": "assumption"}
        if income_month_inr is not None:
            opt["emi_hard"] = after.loan_emi_inr > EMI_INCOME_LIMIT * income_month_inr
        options.append(opt)
    if "reschedule_stage" not in choices:
        options.append({"key": "reschedule_stage",
                        "title_hi": f"Stage {first} se pehle kaam rokein, jab tak ₹{plan.max_shortfall_inr:,} na jud jaayein",
                        "effect_inr": 0, "remaining_gap_inr": plan.max_shortfall_inr, "resolves": False,
                        "label": "assumption"})
    return options
