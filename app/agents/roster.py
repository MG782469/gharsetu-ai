"""The five Round 1 agents plus the supervisor that routes between them.

Each agent owns graph nodes (what runs in a chat turn) and event types (what it wrote to the case record).
The LLM inside any agent only reads and phrases; decisions stay in the tested CaseService code.
"""
from __future__ import annotations

AGENTS: dict[str, dict] = {
    "supervisor": {"name": "Case Supervisor", "name_hi": "Case Supervisor", "icon": "🧭",
                   "does": "Consent, understanding, routing to the right agent, approval gate, reply"},
    "document": {"name": "Document Verification Agent", "name_hi": "Document jaanch", "icon": "📄",
                 "does": "Reads Aadhaar, khatiyan, passbook and stage photos; matches names across documents"},
    "scheme": {"name": "Scheme Discovery Agent", "name_hi": "Yojana khoj", "icon": "🏛️",
               "does": "Collects the facts the rules need; screens PMAY-G and state schemes with cited sources"},
    "cost": {"name": "Cost Estimation Agent", "name_hi": "Kharcha anumaan", "icon": "🧱",
             "does": "Costs the house stage by stage (indicative rates)"},
    "finance": {"name": "Financial Planning Agent", "name_hi": "Paisa yojana", "icon": "💰",
                "does": "Cash flow per stage, the gap, SHG / labour / timing options, instalment tracking"},
    "recovery": {"name": "Blocker & Recovery Agent", "name_hi": "Rukawat aur hal", "icon": "🛠️",
                 "does": "Raises blockers, pauses dependent tasks, re-plans when they clear, follows up over time"},
}

NODE_AGENT: dict[str, str] = {
    "load_case": "supervisor", "understand": "supervisor", "route": "supervisor", "consent": "supervisor",
    "confirm": "supervisor", "approval": "supervisor", "status": "supervisor", "help": "supervisor",
    "script": "supervisor", "voice_off": "supervisor", "passport": "supervisor", "respond": "supervisor",
    "document": "document", "facts": "scheme", "scheme": "scheme", "cost": "cost",
    "funding": "finance", "progress": "finance", "recover": "recovery", "erase": "supervisor",
    "qa": "scheme", "lang": "supervisor",
}

EVENT_AGENT: dict[str, str] = {
    "CASE_OPENED": "supervisor", "CONSENT": "supervisor", "APPROVED": "supervisor", "APPROVALS_VOIDED": "supervisor",
    "ACTION_SIMULATED": "supervisor", "FAULT_INJECTED": "supervisor", "TIME_SKIP": "supervisor",
    "CHAT_TOPIC": "supervisor", "DOCUMENT_ADDED": "document", "FACTS_UPDATED": "scheme", "SCREENED": "scheme", "SCHEME_CHOSEN": "scheme",
    "COST_PLANNED": "cost", "FUNDING_PLANNED": "finance", "FUNDING_CHOSEN": "finance",
    "INSTALMENT_REPORTED": "finance", "BLOCKER_RAISED": "recovery", "REPLANNED": "recovery",
    "FOLLOWUP_SENT": "recovery", "PHOTO_FLAGGED": "document", "PHOTO_ACCEPTED": "document",
    "PRIVATE_BUILD_STARTED": "supervisor", "PASSPORT_SIGNED": "supervisor", "LOAN_SANCTIONED": "finance",
}


def agent_name(node: str) -> str:
    return AGENTS[NODE_AGENT.get(node, "supervisor")]["name"]


def agent_activity(events) -> list[dict]:
    """Per agent: how many case events it wrote and when it last acted (for the worker dashboard)."""
    out = {k: {"key": k, **v, "count": 0, "last": None, "last_type": None} for k, v in AGENTS.items()}
    for e in events:
        a = out[EVENT_AGENT.get(e.type, "supervisor")]
        a["count"] += 1
        if a["last"] is None or e.ts >= a["last"]:
            a["last"], a["last_type"] = e.ts, e.type
    for a in out.values():
        a["last"] = a["last"].isoformat() if a["last"] else None
    return list(out.values())
