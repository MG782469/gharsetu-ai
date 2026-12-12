"""One conversation turn as a LangGraph graph.

load_case -> understand -> route -> <agent node> -> recover -> passport -> respond -> END

The LLM only reads the message and rephrases drafts. Every decision (what to store, which scheme status,
how much money, whether an action may run) is made by CaseService and the tested domain code.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from typing import Callable, TypedDict

from langgraph.graph import END, StateGraph

from app.ai import fallbacks, rag
from app.agents.roster import agent_name
from app.domain.photo_check import check_stage_photo
from app.ai import script as scriptmod
from app.ai.llm import Intent, Understanding
from app.channel.whatsapp import Inbound
from app.domain.amounts import format_inr
from app.domain.approval import ACTION_TITLES_HI, AlreadyExecuted, StaleApproval
from app.domain.models import BlockerType, Facts, TaskStatus
from app.service import NotReady
from app.domain.passport import STATUS_HI, render_tts_hi, render_whatsapp
from app.domain.plan import open_blockers
from app.domain.rules.engine import AUTHORITY_NOTE
from app.storage.repo import dumps

log = logging.getLogger("gharsetu.graph")

APPLY = "submit_scheme_application"
READBACK_FIELDS = ("savings_inr", "land_acres_irrigated", "land_acres_unirrigated", "rooms")
LOW_CONFIDENCE = 0.6
YES_NO = [{"id": "confirm:yes", "title": "Haan, sahi hai"}, {"id": "confirm:no", "title": "Nahi, galat"}]

CONSENT_TEXT = ("Namaste 🙏 Main GharSetu hoon — zameen se pakka ghar tak har kadam mein saath dene wala sahayak.\n"
                "Aapki jaankari sirf aapke ghar ke case ke liye rakhi jaayegi. Koi bhi aavedan aapki 'Haan' ke bina "
                "nahi hoga. (Demo: koi sarkari ya bank system se baat nahi hoti.)\n"
                "Kabhi bhi 'mera data mitao' likhein — sab kuch mita diya jaayega.\n"
                "Kya aap sahmati dete hain?")
CONSENT_BUTTONS = [{"id": "consent:yes", "title": "Haan, sahmati"}, {"id": "consent:no", "title": "Nahi"}]
ERASE_BUTTONS = [{"id": "erase:yes", "title": "Haan, sab mitao"}, {"id": "erase:no", "title": "Nahi, rehne do"}]
_ERASE_WORDS = ("data mita", "data hata", "data delete", "delete my data", "erase my data", "sahmati wapas",
                "consent wapas", "mera data", "sab mita", "डेटा मिटा", "डाटा मिटा", "सहमति वापस", "सब मिटा")


def is_erase_request(text: str | None) -> bool:
    t = " ".join((text or "").lower().split())
    return any(w in t for w in _ERASE_WORDS)

# Question for each fact the scheme rules need. ("text", question) or ("yn", question, yes_value, no_value)
QUESTIONS: dict[str, tuple] = {
    "state": ("text", "Aap kis rajya mein rehte hain? (jaise Jharkhand)"),
    "land_acres_irrigated": ("text", "Aapke paas kitni zameen hai? Sinchit (irrigated) hai ya asinchit?"),
    "land_acres_unirrigated": ("text", "Aapke paas kitni zameen hai? Sinchit (irrigated) hai ya asinchit?"),
    "house_condition": ("text", "Abhi ghar kaisa hai — kachcha, ya pakki chhat / pakki deewar?"),
    "rooms": ("text", "Abhi ghar mein kitne kamre hain?"),
    "has_motor_vehicle": ("yn", "Kya parivaar ke paas motor wali teen ya chaar pahiya gaadi hai?", True, False),
    "has_mech_farm_equipment": ("yn", "Kya tractor jaisi mashini kheti gaadi (3/4 pahiya) hai?", True, False),
    "kcc_limit_inr": ("yn", "Kya Kisan Credit Card hai jiski limit ₹50,000 ya zyada hai?", 50000, 0),
    "govt_employee_in_family": ("yn", "Kya parivaar mein koi sarkari naukri mein hai?", True, False),
    "govt_registered_nonfarm_enterprise": ("yn", "Kya parivaar ka koi sarkari register wala (kheti ke alawa) dhandha hai?", True, False),
    "max_member_income_month_inr": ("yn", "Kya parivaar mein kisi ki kamai ₹15,000 mahina se zyada hai?", 15001, 0),
    "pays_income_tax": ("yn", "Kya parivaar mein koi income tax bharta hai?", True, False),
    "pays_professional_tax": ("yn", "Kya koi professional tax bharta hai?", True, False),
    "prior_housing_benefit": ("yn", "Kya pehle kabhi PMAY / Indira Awas / Birsa Awas se ghar ka paisa mila hai?", True, False),
}
ASK_ORDER = list(QUESTIONS)
_BUTTON_PATTERNS = None


def valid_button(bid: str | None) -> bool:
    """Only button ids this agent itself sends are accepted."""
    global _BUTTON_PATTERNS
    import re
    if _BUTTON_PATTERNS is None:
        facts = "|".join(map(re.escape, QUESTIONS))
        actions = "|".join(map(re.escape, ACTION_TITLES_HI))
        houses = "|".join(map(re.escape, HOUSE_HI))
        funds = "|".join(map(re.escape, FUND_BUTTON_TITLE))
        _BUTTON_PATTERNS = re.compile(
            rf"(consent|confirm|erase):(yes|no)|fact:({facts}):(yes|no)|scheme:(PMAY-G|AAY)"
            rf"|house:({houses})(:[1-9])?|funding:plan|fund:({funds})|(approve|reject):({actions}):\d{{1,6}}"
            rf"|progress:instalment:[1-5]:(yes|no)|status(:\w+)?|script:(deva|latn)")
    return bool(bid) and bool(_BUTTON_PATTERNS.fullmatch(bid))


LAND_HI = {"land_acres_irrigated": "sinchit (irrigated)", "land_acres_unirrigated": "asinchit (barani)"}
LAND_OTHER = {"land_acres_irrigated": "land_acres_unirrigated", "land_acres_unirrigated": "land_acres_irrigated"}
DOC_HI = {"aadhaar": "Aadhaar", "land_record": "Zameen ka kagaz", "bank_passbook": "Bank passbook",
          "stage_photo": "Kaam ki photo"}
HOUSE_HI = {"2_room_basic": "Do kamre ka basic ghar", "aay_3_room_kitchen": "3 kamre + rasoi (Abua Awas size)",
            "multi_floor": "Kai manzil ka ghar"}
ACTION_ASK_HI = {"submit_scheme_application": "yojana ka aavedan jama karoon",
                 "share_readiness_pack": "Bank / SHG ko taiyaari summary bhejoon",
                 "book_office_or_janai_cafe_slot": "Panchayat / JanAI Café ka samay book karoon"}
ACTION_DONE_HI = {"submit_scheme_application": "Yojana ka aavedan jama ho gaya",
                  "share_readiness_pack": "Taiyaari summary bhej di gayi",
                  "book_office_or_janai_cafe_slot": "Samay book ho gaya"}
UNVERIFIED_HI = {"instalment_schedule": "kisht ka schedule", "income_criteria": "aay (income) ki seema",
                 "selection_priority": "chayan ka kram"}
FUND_BUTTON_TITLE = {"reschedule_stage": "Kaam aage karein", "shg_loan": "SHG loan", "own_labour": "Apni mazdoori"}


VOICE_HI = {
    "silent": "Awaaz sunai nahi di. Phone munh ke paas rakh kar dobara bolein, ya likh kar bhejein.",
    "too_long": "Voice note 30 second se chhota bhejein — ek baar mein ek baat.",
    "too_short": "Voice note bahut chhota tha. Thoda ruk kar poori baat bolein, ya likh kar bhejein.",
    "unsupported": "Ye audio khul nahi paaya. Dobara record karein ya likh kar bhejein.",
    "mock": "Voice abhi demo mein band hai — kripya likh kar bhejein.",
    "service": "Voice service abhi jawab nahi de rahi. Thodi der mein dobara bolein, ya likh kar bhejein.",
}


class TurnState(TypedDict, total=False):
    voice_reason: str
    erased: bool
    case_id: str
    inbound: Inbound
    understanding: Understanding | None
    route: str
    results: list[dict]
    replies: list[dict]
    events: list[str]


@dataclass
class TurnOutcome:
    case_id: str | None
    replies: list[dict] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    duplicate: bool = False


SCRIPT_BUTTON = {scriptmod.DEVA: {"id": "script:deva", "title": "हिंदी लिपि में"},
                 scriptmod.LATN: {"id": "script:latn", "title": "English letters"}}


def _apply_script(llm, replies: list[dict]) -> list[dict]:
    """Turn every reply text and button title into Devanagari in one call; ids and audio never change."""
    slots = []
    for r in replies:
        if r.get("text"):
            slots.append((r, None))
        for b in r.get("buttons", []) or []:
            if b.get("id") != "script:latn":  # the way back must stay readable in English letters
                slots.append((r, b))
    texts = [b["title"] if b is not None else r["text"] for r, b in slots]
    out = scriptmod.convert(llm, texts)
    for (r, b), new in zip(slots, out):
        if b is None:
            r["text"] = new
        elif len(new) <= 20:  # WhatsApp button limit
            b["title"] = new
    return replies


def _r(kind: str, text: str, buttons: list[dict] | None = None, polish: bool = False, **extra) -> dict:
    d = {"kind": kind, "draft_hi": text, "polish": polish, **extra}
    if buttons:
        d["buttons"] = buttons
    return d


def build_graph(service, llm, transcribe: Callable | None = None, tts: Callable | None = None):
    svc = service

    # ---------- helpers ----------
    def case(state):
        return svc.repo.get_case(state["case_id"])

    def approval_request(c, note: str = "") -> dict:
        svc.set_pending(c.id, _await={"action": APPLY, "version": c.version})
        text = (f"{note}\n" if note else "") + (
            f"Kya main aapki taraf se *{ACTION_ASK_HI[APPLY]}*? (case v{c.version})\n"
            "Ye simulated hai — koi sarkari portal se baat nahi hogi.")
        return _r("approval_request", text, [{"id": f"approve:{APPLY}:{c.version}", "title": "Haan, jama karein"},
                                             {"id": f"reject:{APPLY}:{c.version}", "title": "Abhi nahi"}],
                  action=APPLY, version=c.version)

    def scheme_summary(results) -> dict:
        lines = []
        for r in results:
            line = f"📋 {r.scheme}: {STATUS_HI[r.status]}"
            if r.assistance_inr:
                line += f" — sahayata {format_inr(r.assistance_inr)} ({r.assistance_label})"
            lines.append(line)
            for h in r.hits[:2]:
                lines.append(f"   • {h.text_hi}")
            if r.unverified_items:
                lines.append("   • Abhi unverified: " + ", ".join(UNVERIFIED_HI.get(x, x) for x in r.unverified_items))
        lines.append(AUTHORITY_NOTE)
        return _r("scheme", "\n".join(lines), statuses={r.scheme: r.status for r in results})

    def next_prompts(c, emitted: set[str]) -> list[dict]:
        out: list[dict] = []
        status = {t.key: t.status for t in c.tasks}
        unknown: list[str] = []
        for r in svc.screening(c.id):
            unknown += [f for f in r.unknown_fields if f not in unknown]
        for f in ASK_ORDER:
            if f in unknown:
                q = QUESTIONS[f]
                svc.set_pending(c.id, _ask=f)
                if f in LAND_HI and getattr(c.facts, LAND_OTHER[f]) is not None:
                    return out + [_r("question", f"Kya iske alawa {LAND_HI[f]} zameen bhi hai?",
                                     [{"id": f"fact:{f}:yes", "title": "Haan, hai"},
                                      {"id": f"fact:{f}:no", "title": "Nahi"}], field=f)]
                if q[0] == "yn":
                    return out + [_r("question", q[1], [{"id": f"fact:{f}:yes", "title": "Haan"},
                                                         {"id": f"fact:{f}:no", "title": "Nahi"}], field=f)]
                return out + [_r("question", q[1], field=f)]
        svc.set_pending(c.id, _ask=None)
        if status.get("scheme_screening") != TaskStatus.DONE:
            out.append(scheme_summary(svc.run_screening(c.id)))
            c = svc.repo.get_case(c.id)
            status = {t.key: t.status for t in c.tasks}
        types = {d.doc_type for d in c.documents}
        if not {"aadhaar", "land_record"} <= types:
            missing = [{"aadhaar": "Aadhaar", "land_record": "zameen ke kagaz"}[t] for t in ("aadhaar", "land_record")
                       if t not in types]
            out.append(_r("ask_document", f"📷 Ab {' aur '.join(missing)} ki saaf photo bhejein "
                                          "(zameen ka kagaz: khatiyan / jamabandi / rasid)."))
            return out
        blockers = open_blockers(c.tasks)
        if blockers and "blocker" not in emitted:
            b = blockers[0].blocker
            if b.type not in (BlockerType.FUNDING_GAP, BlockerType.PAYMENT_DELAY):
                out.append(_r("blocker", f"⚠️ {b.reason_hi}\n👉 {b.fix_hi}"))
                return out
        if not c.scheme_choice:
            options = [r for r in svc.screening(c.id) if r.status != "LIKELY_EXCLUDED"]
            if options:
                out.append(_r("choose_scheme", "Kaunsi yojana ke liye taiyaari karein? (Dono ek saath nahi mil sakti)",
                              [{"id": f"scheme:{r.scheme}", "title": r.scheme} for r in options[:3]]))
                return out
        if not c.house_type:
            out.append(_r("choose_house", "Kaisa ghar banana chahte hain?",
                          [{"id": "house:2_room_basic", "title": "2 kamre ka ghar"},
                           {"id": "house:aay_3_room_kitchen", "title": "3 kamre + rasoi"},
                           {"id": "house:multi_floor:3", "title": "3 manzil"}]))
            return out
        if status.get("funding_plan") != TaskStatus.DONE:
            out.append(_r("ask_funding", "Ab dekhein ki har stage par paise kaafi honge ya nahi?",
                          [{"id": "funding:plan", "title": "Paise ka plan"}]))
            return out
        gap = any(t.blocker and t.blocker.type == BlockerType.FUNDING_GAP for t in blockers)
        if gap and not c.funding_choice:
            return out + [funding_options_reply(c)]
        if status.get("apply") != TaskStatus.DONE and "approval_request" not in emitted:
            out.append(approval_request(c))
        return out

    def funding_options_reply(c) -> dict:
        opts = svc.funding_options(c.id)
        lines = ["Paise kam padne par ye raaste hain (sab andaaza / assumption):"]
        for o in opts:
            lines.append(f"• {o['title_hi']} — asar ~{format_inr(o['effect_inr'])}")
        return _r("funding_options", "\n".join(lines),
                  [{"id": f"fund:{o['key']}", "title": FUND_BUTTON_TITLE[o["key"]]} for o in opts])

    def store_facts(c, facts: dict, source: str) -> list[dict]:
        immediate = {k: v for k, v in facts.items() if k not in READBACK_FIELDS}
        pending = {k: v for k, v in facts.items() if k in READBACK_FIELDS and getattr(c.facts, k) != v}
        if immediate:
            svc.update_facts(c.id, Facts.from_dict(immediate), source)
        if pending:
            svc.set_pending(c.id, facts=pending)
            parts = []
            if pending.get("savings_inr") is not None:
                parts.append(f"{format_inr(pending['savings_inr'])} bachat")
            if pending.get("land_acres_irrigated") is not None:
                parts.append(f"{pending['land_acres_irrigated']:g} acre sinchit zameen")
            if pending.get("land_acres_unirrigated") is not None:
                parts.append(f"{pending['land_acres_unirrigated']:g} acre asinchit zameen")
            if pending.get("rooms") is not None:
                parts.append(f"abhi {pending['rooms']} kamra")
            text = "Maine likha: " + ", ".join(parts) + " — sahi hai?"
            return [_r("readback", text, YES_NO)]
        return next_prompts(svc.repo.get_case(c.id), set())

    # ---------- nodes ----------
    def load_case(state: TurnState):
        ib = state["inbound"]
        c = svc.get_or_create(ib.channel, svc.case_key(ib.channel, ib.from_id))
        return {"case_id": c.id, "results": [], "replies": [], "events": [f"case {c.id} v{c.version}"]}

    def understand(state: TurnState):
        ib, c = state["inbound"], case(state)
        events = list(state["events"])
        text = ib.text
        if ib.kind == "audio" and c.consent_at is None:
            # Before consent the voice note is not sent anywhere, not even to speech-to-text.
            return {"understanding": None, "events": events + ["voice: held until consent"]}
        if ib.kind == "audio":
            if transcribe is None or ib.media is None:
                return {"route": "voice_off", "understanding": None, "events": events + ["voice: off"]}
            try:
                text = transcribe(ib.media, ib.mime or "audio/ogg")
            except Exception as exc:
                reason = getattr(exc, "reason", "service")
                return {"route": "voice_failed", "understanding": None, "voice_reason": reason,
                        "events": events + [f"voice: {reason}"]}
            ib.text = text
            events.append(f"voice → text ({len(text or '')} chars)")
        if ib.kind in ("button", "image") or c.consent_at is None:
            # Before consent nothing leaves the server: only the local parser looks at the text.
            u = fallbacks.understand(text or "") if ib.kind == "text" or ib.kind == "audio" else None
            return {"understanding": u, "events": events + ["understand: local"]}
        known = {k: v for k, v in c.facts.to_dict().items() if v is not None}
        summary = f"known={known}; asked={c.facts_pending.get('_ask')}"
        u = llm.understand(text or "", summary)
        if u.fallback:
            svc.log(c.id, "LLM_FALLBACK", {"step": "understand"})
        return {"understanding": u, "events": events + [f"understand: {u.intent.value}{' (fallback)' if u.fallback else ''}"]}

    def route(state: TurnState):
        if state.get("route") in ("voice_off", "voice_failed"):
            return {}
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if c.consent_at is None and ib.kind == "button" and ib.button_id in ("script:deva", "script:latn"):
            r = "script"  # a display choice, not personal data: allowed before consent
        elif ib.button_id in ("erase:yes", "erase:no") or (ib.kind != "button" and is_erase_request(ib.text)):
            r = "erase"  # the right to erasure works at any point, before or after consent
        elif c.consent_at is None:
            r = "consent"
        elif ib.kind != "button" and scriptmod.requested_script(ib.text):
            r = "script"
        elif ib.kind == "button" and not valid_button(ib.button_id):
            r = "help"
        elif ib.kind == "button":
            prefix = (ib.button_id or "").split(":")[0]
            r = {"consent": "consent", "confirm": "confirm", "fact": "facts", "scheme": "scheme",
                 "house": "cost", "funding": "funding", "fund": "funding", "approve": "approval",
                 "reject": "approval", "status": "status", "progress": "progress", "script": "script"}.get(prefix, "help")
        elif ib.kind == "image":
            r = "document"
        else:
            pend = c.facts_pending
            i = u.intent if u else Intent.OTHER
            if i in (Intent.APPROVE_YES, Intent.APPROVE_NO, Intent.CONSENT_YES, Intent.CONSENT_NO) and (
                    pend.get("facts") or pend.get("_await") or
                    QUESTIONS.get(pend.get("_ask") or "", ("",))[0] == "yn"):
                r = "confirm" if pend.get("facts") else "approval" if pend.get("_await") else "facts"
            elif i == Intent.GIVE_FACTS or (u and any(v is not None for v in u.facts.to_dict().values())):
                r = "facts"
            elif i == Intent.CHOOSE_SCHEME or i == Intent.ASK_SCHEME:
                r = "scheme"
            elif i in (Intent.CHOOSE_HOUSE, Intent.ASK_COST):
                r = "cost"
            elif i == Intent.ASK_FUNDING:
                r = "funding"
            elif i == Intent.ASK_STATUS:
                r = "status"
            elif i in (Intent.SEND_DOCUMENT, Intent.REPORT_PROGRESS):
                r = "document"
            else:
                r = "help"
        return {"route": r, "events": state["events"] + [f"route: {r} → {agent_name(r)}"]}

    def consent(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        said_yes = ib.button_id == "consent:yes" or (
            u is not None and u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES) and c.facts_pending.get("_ask") == "consent")
        said_no = ib.button_id == "consent:no" or (
            u is not None and u.intent in (Intent.APPROVE_NO, Intent.CONSENT_NO) and c.facts_pending.get("_ask") == "consent")
        if c.consent_at is None and said_yes:
            svc.record_consent(c.id, "family")
            welcome = _r("welcome", "Dhanyavaad! Ab hum milkar aapke ghar ka plan banayenge. "
                                    "Aap likh kar ya bol kar (voice note) jawab de sakte hain. "
                                    "Hindi lipi mein padhna ho to neeche dabayein.",
                         [SCRIPT_BUTTON[scriptmod.DEVA]], polish=True)
            return {"results": [welcome] + next_prompts(case(state), set())}
        if said_no:
            svc.set_pending(c.id, _ask=None)
            return {"results": [_r("consent_declined", "Theek hai. Aapki koi jaankari nahi rakhi gayi. "
                                                       "Jab chahein 'namaste' likh kar dobara shuru karein.")]}
        if c.consent_at is not None:
            return {"results": next_prompts(c, set())}
        svc.set_pending(c.id, _ask="consent")
        return {"results": [_r("consent", CONSENT_TEXT, CONSENT_BUTTONS)]}

    def erase(state: TurnState):
        ib, c = state["inbound"], case(state)
        if ib.button_id == "erase:yes":
            r = svc.erase_case(c.id, by="family")
            text = (f"✅ Aapka sara data mita diya gaya — jaankari, kagaz, photo, plan aur passport. "
                    f"Reference: {r['reference']}. Sirf yeh reference rakha gaya hai ki mitaane ki maang poori hui. "
                    "Dobara shuru karna ho to 'namaste' likhein.")
            return {"erased": True, "replies": [{"type": "text", "text": text, "kind": "erased"}],
                    "events": state["events"] + [f"erased {r['reference']}"]}
        if ib.button_id == "erase:no":
            return {"results": [_r("erase_kept", "Theek hai, kuch nahi mitaya.")] + next_prompts(c, set())}
        return {"results": [_r("erase_ask", "Kya aap chahte hain ki GharSetu aapki saari jaankari, kagaz ki photo, plan aur "
                                            "passport hamesha ke liye mita de? Yeh wapas nahi hoga.", ERASE_BUTTONS)]}

    def confirm(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        yes = ib.button_id == "confirm:yes" or (u is not None and u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES))
        pending = c.facts_pending.get("facts") or {}
        svc.set_pending(c.id, facts=None)
        if not pending:
            return {"results": next_prompts(c, set())}
        if not yes:
            return {"results": [_r("readback_no", "Theek hai, kuch store nahi kiya. Sahi sankhya dobara likhein ya bolein "
                                                  "(jaise: 'bachat 40 hazaar', '2 acre asinchit').")]}
        svc.update_facts(c.id, Facts.from_dict(pending), "chat_confirmed")
        return {"results": [_r("stored", "✅ Note kar liya.")] + next_prompts(case(state), set())}

    def facts(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if ib.kind == "button":
            _, f, ans = (ib.button_id or "::").split(":")
            if f in LAND_HI:
                if ans == "no":
                    svc.update_facts(c.id, Facts.from_dict({f: 0.0}), "button")
                    return {"results": next_prompts(case(state), set())}
                svc.set_pending(c.id, _ask=f)
                return {"results": [_r("question", f"Kitni {LAND_HI[f]} zameen hai? (acre mein likhein ya bolein)",
                                       field=f)]}
            q = QUESTIONS.get(f)
            if not q or q[0] != "yn":
                return {"results": next_prompts(c, set())}
            return {"results": store_facts(c, {f: q[2] if ans == "yes" else q[3]}, "button")}
        got = {k: v for k, v in (u.facts.to_dict() if u else {}).items() if v is not None}
        asked = c.facts_pending.get("_ask")
        said_type = any(w in (ib.text or "").lower() for w in ("sinchit", "irrigat", "barani", "सिंचित"))
        if asked in LAND_HI and not said_type and set(got) & set(LAND_HI) == {LAND_OTHER[asked]}:
            got[asked] = got.pop(LAND_OTHER[asked])  # bare "1 acre" answers the land question just asked
        if not got and asked in QUESTIONS and QUESTIONS[asked][0] == "yn" and u:
            if u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES):
                got = {asked: QUESTIONS[asked][2]}
            elif u.intent in (Intent.APPROVE_NO, Intent.CONSENT_NO):
                got = {asked: QUESTIONS[asked][3]}
        if not got:
            return {"results": next_prompts(c, set())}
        return {"results": store_facts(c, got, "chat")}

    def document(state: TurnState):
        ib, c = state["inbound"], case(state)
        if ib.kind != "image" or not ib.media:
            return {"results": [_r("ask_document", "📷 Document ya kaam ki photo yahin bhejein.")]}
        fields = llm.read_document(ib.media, ib.mime or "image/jpeg")
        if fields.doc_type == "unavailable":
            return {"results": [_r("doc_busy", "Abhi photo padhne wali seva vyast hai — aapki photo mein koi kami nahi. "
                                               "1–2 minute baad wahi photo dobara bhejein.")]}
        if fields.doc_type == "other" or fields.confidence < LOW_CONFIDENCE:
            return {"results": [_r("retake", "Photo saaf nahi padh paaya. Kripya roshni mein, poora kagaz seedha "
                                             "rakh kar dobara photo bhejein.")]}
        check = None
        if fields.doc_type == "stage_photo":
            ctx = svc.photo_context(c.id)
            check = check_stage_photo(ib.media, read_stage=fields.stage, expected_stage=ctx["expected_stage"],
                                      prior=ctx["prior"],
                                      site=ctx["site"], now=svc.clock())
        name = f"{fields.doc_type}-{ib.msg_id}.jpg"
        path = svc.files.put(c.id, name, ib.media, ib.mime or "image/jpeg")
        ch = svc.add_document(c.id, fields, path, check=check)
        if check is not None and not check.accept:
            return {"results": [_r("photo_review", "📷 Photo mil gayi, dhanyavaad. Ek baat dekhni hogi:\n"
                                                    + "\n".join("• " + x for x in check.reasons_hi))]}
        c2 = case(state)
        what = DOC_HI.get(fields.doc_type, fields.doc_type)
        out = [_r("document", f"✅ {what} mila" + (f": naam '{fields.name}'" if fields.name else "") + ".")]
        emitted = set()
        if "fix_document_mismatch" in ch.created:
            aad = next((d.name for d in c2.documents if d.doc_type == "aadhaar"), "?")
            land = next((d.name for d in c2.documents if d.doc_type == "land_record"), "?")
            t = next(t for t in c2.tasks if t.key == "verify_names")
            out.append(_r("blocker", f"⚠️ Aadhaar par naam '{aad}', zameen ke kagaz par '{land}'. "
                                     f"{t.blocker.reason_hi}\n👉 {t.blocker.fix_hi}\n"
                                     "Tab tak baaki kaam (kharcha, paise ka plan) chalta rahega."))
            emitted.add("blocker")
        elif "fix_owner_not_applicant" in ch.created:
            t = next(t for t in c2.tasks if t.key == "verify_names")
            out.append(_r("blocker", f"⚠️ {t.blocker.reason_hi}\n👉 {t.blocker.fix_hi}"))
            emitted.add("blocker")
        elif ch.diff_hi:
            out.append(_r("replanned", f"✅ Rukawat hat gayi. {ch.diff_hi}"))
        return {"results": out + next_prompts(c2, emitted)}

    def scheme(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        chosen = (ib.button_id or "").split(":", 1)[1] if ib.kind == "button" else (u.scheme if u else None)
        if chosen and (ib.kind == "button" or u.intent == Intent.CHOOSE_SCHEME):
            try:
                svc.choose_scheme(c.id, chosen)
            except ValueError:
                return {"results": [_r("error", f"{chosen} is case ke liye uplabdh nahi hai.")]}
            return {"results": [_r("scheme_chosen", f"✅ {chosen} ke liye taiyaari karenge.")]
                    + next_prompts(case(state), set())}
        cites = rag.search(svc.repo, llm, ib.text or "", 2)
        info = rag.scheme_answer(ib.text or "", cites)
        # not rephrased: the AI could drop the source line or the Gram Sabha note
        return {"results": [scheme_summary(svc.screening(c.id)), info]}

    def cost(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if ib.kind == "button":
            parts = (ib.button_id or "").split(":")
            house, floors = parts[1], int(parts[2]) if len(parts) > 2 else 1
        else:
            house = (u.house_type if u else None) or c.house_type or (
                "aay_3_room_kitchen" if c.scheme_choice == "AAY" else "2_room_basic")
            floors = (u.floors if u and u.floors else 1) if house == "multi_floor" else 1
        est = svc.plan_cost(c.id, house, floors=floors)
        title = HOUSE_HI[house] + (f" ({floors} manzil)" if house == "multi_floor" else "")
        lines = [f"🧱 {title}: kul kharcha lagbhag *{format_inr(est.total_inr)}* "
                 f"({est.label}, quotation nahi)."]
        lines += [f"{s.index}. {s.name_hi}: {format_inr(s.cost_inr)}" for s in est.stages]
        if house == "multi_floor":
            lines.append("Yojana ki madad ek basic ghar ke liye hai. Kai log pehle 2 kamre ka ghar banaakar "
                         "baad mein upar badhaate hain — 'do kamre ka ghar' likh kar dekhein.")
            return {"results": [_r("cost", "\n".join(lines), total_inr=est.total_inr)]}
        return {"results": [_r("cost", "\n".join(lines), total_inr=est.total_inr)] + next_prompts(case(state), set())}

    def funding(state: TurnState):
        ib, c = state["inbound"], case(state)
        if (ib.button_id or "").startswith("fund:"):
            key = ib.button_id.split(":", 1)[1]
            ch = svc.choose_funding(c.id, key)
            c2 = case(state)
            note = f"✅ Chuna: {FUND_BUTTON_TITLE.get(key, key)} (assumption)." + (f" {ch.diff_hi}" if ch.diff_hi else "")
            return {"results": [_r("funding_chosen", note)] + next_prompts(c2, set())}
        try:
            plan = svc.plan_funding(c.id)
        except ValueError:
            return {"results": [_r("need_cost", "Pehle bataayein kaisa ghar banana hai, tab paise ka plan banega.")]
                    + next_prompts(c, set())}
        c2 = case(state)
        lines = ["💰 Har stage par paise (yojana kisht = assumption):"]
        for row in plan.rows:
            mark = "⚠️" if row.shortfall_inr else "✅"
            lines.append(f"{mark} Stage {row.stage}: kharcha {format_inr(row.cost_inr)}, aaya {format_inr(row.inflow_inr)}, "
                         f"bacha {format_inr(row.balance_inr)}")
        if plan.max_shortfall_stage:
            lines.append(f"Sabse bada gap: *{format_inr(plan.max_shortfall_inr)}* stage {plan.max_shortfall_stage} par. "
                         "Pehle ke stage chalte rahenge.")
            rows = [asdict(r) for r in plan.rows]
            return {"results": [_r("funding", "\n".join(lines), max_gap_inr=plan.max_shortfall_inr, rows=rows,
                                   stage=plan.max_shortfall_stage),
                                funding_options_reply(c2)]}
        lines.append("Kisi stage par paise kam nahi pad rahe.")
        return {"results": [_r("funding", "\n".join(lines), max_gap_inr=0, rows=[asdict(r) for r in plan.rows])]
                + next_prompts(c2, set())}

    def approval(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if ib.kind == "button":
            verb, action, ver = (ib.button_id or "::").split(":")
            version = int(ver) if ver.isdigit() else -1
        else:
            aw = c.facts_pending.get("_await") or {}
            action, version = aw.get("action", APPLY), aw.get("version", -1)
            ai_yes = u is not None and u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES)
            # A typed yes submits only if the fixed word list agrees with the AI; otherwise ask for the button.
            word_yes = fallbacks.understand(ib.text or "").intent == Intent.APPROVE_YES
            if ai_yes and not word_yes:
                return {"results": [approval_request(c, "Pakka karne ke liye neeche 'Haan, jama karein' dabayein "
                                                        "ya sirf 'haan' likhein.")]}
            verb = "approve" if ai_yes else "reject"
        done = {a for a, _ in svc.repo.executed(c.id)}
        if action in done:
            svc.set_pending(c.id, _await=None)
            return {"results": [_r("already_done", "Ye kaam pehle hi ho chuka hai — dobara nahi hoga. "
                                                   "'status' likh kar passport dekhein.")]}
        if verb == "reject":
            svc.set_pending(c.id, _await=None)
            return {"results": [_r("rejected", "Theek hai, abhi kuch jama nahi kiya. Jab taiyaar hon, 'status' likhein.")]}
        if version != c.version:
            return {"results": [approval_request(c, "🔄 Case badal gaya hai, naya plan dekh kar phir se Haan bolein.")]}
        try:
            svc.approve(c.id, action, "family")
            receipt = svc.execute(c.id, action)
        except NotReady:
            return {"results": [_r("not_ready", "⏳ Abhi aavedan jama nahi ho sakta — pehle ye kaam poora karna hai:")]
                    + next_prompts(case(state), set())}
        except (StaleApproval, AlreadyExecuted) as exc:
            return {"results": [approval_request(case(state), f"🔄 Case badal gaya hai ({type(exc).__name__}).")]}
        svc.set_pending(c.id, _await=None)
        text = (f"🧾 {ACTION_DONE_HI.get(action, ACTION_TITLES_HI[action])}.\nReference: {receipt.reference}\n*{receipt.label}*\n"
                "Asli aavedan Panchayat / Block office ya JanAI Café par hi hoga.")
        return {"results": [_r("receipt", text, reference=receipt.reference, label=receipt.label, action=action)]}

    def progress(state: TurnState):
        ib, c = state["inbound"], case(state)
        parts = (ib.button_id or "").split(":")
        if len(parts) != 4 or parts[1] != "instalment" or not parts[2].isdigit():
            return {"results": next_prompts(c, set())}
        stage, received = int(parts[2]), parts[3] == "yes"
        svc.report_instalment(c.id, stage, received)
        if received:
            return {"results": [_r("progress", f"✅ Badhiya! Stage {stage} ki kisht note kar li. Kaam aage badhaiye — "
                                               "stage poora ho to photo bhejein.")]}
        c2 = case(state)
        plan = svc.cash(c2)
        out = [_r("blocker", f"⚠️ Kisht (stage {stage}) abhi nahi aayi. Paise ka plan dobara bana diya — "
                             "Block office se kisht ki sthiti JanAI Café pata karega.")]
        if plan:
            lines = ["💰 Naya plan (kisht der se — assumption):"]
            lines += [f"Stage {r.stage}: bacha {format_inr(r.balance_inr)}" for r in plan.rows]
            out.append(_r("funding", "\n".join(lines), rows=[asdict(r) for r in plan.rows],
                          max_gap_inr=plan.max_shortfall_inr, stage=plan.max_shortfall_stage))
            if plan.max_shortfall_stage:
                out.append(funding_options_reply(c2))
        return {"results": out}

    def status(state: TurnState):
        p = svc.passport(state["case_id"])
        return {"results": [_r("passport", render_whatsapp(p), passport=json.loads(dumps(asdict(p))),
                               tts_hi=render_tts_hi(p))]}

    def help_(state: TurnState):
        c = case(state)
        ib = state["inbound"]
        if ib.kind == "button" and not valid_button(ib.button_id):
            return {"results": [_r("unknown_button", "🤔 Ye button ab kaam nahi karta. Neeche diye vikalp se aage "
                                                     "badhein, ya 'status' likhein.")] + next_prompts(c, set())}
        intro = _r("help", "Main ghar ke har kadam mein madad karta hoon: yojana jaanch, documents, kharcha, "
                           "paise ka plan aur aavedan. 'status' likh kar apna passport dekhein.", polish=True)
        return {"results": [intro] + next_prompts(c, set())}

    def script(state: TurnState):
        ib, c = state["inbound"], case(state)
        want = (ib.button_id or "").split(":")[-1] if ib.kind == "button" else scriptmod.requested_script(ib.text)
        svc.set_pending(c.id, _script=want)
        if want == scriptmod.DEVA:
            r = _r("script", "Theek hai, ab main Hindi lipi mein likhunga. Wapas badalne ke liye neeche dabayein.",
                   [SCRIPT_BUTTON[scriptmod.LATN]])
        else:
            r = _r("script", "Theek hai, ab main English letters mein likhunga.", [SCRIPT_BUTTON[scriptmod.DEVA]])
        if c.consent_at is None:
            svc.set_pending(c.id, _ask="consent")
            return {"results": [r, _r("consent", CONSENT_TEXT, CONSENT_BUTTONS)]}
        return {"results": [r] + next_prompts(case(state), set())}

    def voice_issue(state: TurnState):
        if state.get("route") == "voice_off":
            return {"results": [_r("voice_off", VOICE_HI["mock"])]}
        reason = state.get("voice_reason", "service")
        return {"results": [_r("voice_failed", VOICE_HI.get(reason, VOICE_HI["service"]))]}

    def recover(state: TurnState):
        c = case(state)
        blocked = [t.key for t in c.tasks if t.status == TaskStatus.BLOCKED]
        check = f"{agent_name('recover')}: " + (f"blocked: {', '.join(blocked)}" if blocked else "no blocker")
        return {"events": state["events"] + [check]}

    def passport(state: TurnState):
        p = svc.passport(state["case_id"])
        return {"events": state["events"] + [f"passport {p.readiness_pct}%"]}

    def respond(state: TurnState):
        c = case(state)
        deva = c.facts_pending.get("_script") == scriptmod.DEVA
        replies = []
        for res in state["results"]:
            text = res["draft_hi"]
            if res.get("polish") and not deva:  # in Hindi script the one AI call transliterates instead
                text = llm.write_reply(res, c.language, c.literacy_mode)
            reply = {"type": "approval_request" if res["kind"] == "approval_request" else
                     "buttons" if res.get("buttons") else "text", "text": text, "kind": res["kind"]}
            if res.get("buttons"):
                reply["buttons"] = res["buttons"]
            data = {k: v for k, v in res.items() if k not in ("kind", "draft_hi", "polish", "buttons")}
            if data:
                reply["data"] = data
            replies.append(reply)
        if deva:
            replies = _apply_script(llm, replies)
        if tts and state["inbound"].kind == "audio" and replies:
            try:
                url = tts(c.id, " ".join(r["text"] for r in replies)[:900])
                if url:
                    replies.append({"type": "audio", "url": url, "kind": "voice_reply"})
            except Exception as exc:  # voice out is a nice-to-have; text already answers
                log.warning("tts failed: %s", type(exc).__name__)
        return {"replies": replies}

    g = StateGraph(TurnState)
    agents = {"consent": consent, "confirm": confirm, "facts": facts, "document": document, "scheme": scheme,
              "cost": cost, "funding": funding, "approval": approval, "status": status, "help": help_, "progress": progress,
              "voice_off": voice_issue, "voice_failed": voice_issue, "script": script, "erase": erase}
    for name, fn in [("load_case", load_case), ("understand", understand), ("route", route),
                     ("recover", recover), ("passport", passport), ("respond", respond)]:
        g.add_node(name, fn)
    for name, fn in agents.items():
        if name != "voice_failed":
            g.add_node(name, fn)
    g.set_entry_point("load_case")
    g.add_edge("load_case", "understand")
    g.add_edge("understand", "route")
    g.add_conditional_edges("route", lambda s: "voice_off" if s.get("route") in ("voice_off", "voice_failed") else s["route"],
                            {k: k for k in agents if k != "voice_failed"})
    for name in agents:
        if name not in ("voice_failed", "erase"):
            g.add_edge(name, "recover")
    g.add_conditional_edges("erase", lambda s: END if s.get("erased") else "recover", {END: END, "recover": "recover"})
    g.add_edge("recover", "passport")
    g.add_edge("passport", "respond")
    g.add_edge("respond", END)
    compiled = g.compile()
    compiled.service = svc  # run_turn needs the repository for de-duplication
    return compiled


def run_turn(graph, inbound: Inbound) -> TurnOutcome:
    svc = graph.service
    if inbound.msg_id and svc.repo.seen_message(f"{inbound.channel}:{inbound.from_id}:{inbound.msg_id}"):
        return TurnOutcome(None, duplicate=True)
    try:
        state = graph.invoke({"inbound": inbound})
    except Exception:
        log.exception("turn failed")
        return TurnOutcome(None, replies=[{"type": "text", "kind": "error",
                                           "text": "Maaf kijiye, abhi kuch gadbad hui. Thodi der baad dobara likhein."}])
    return TurnOutcome(state.get("case_id"), state.get("replies", []), state.get("results", []), state.get("events", []))
