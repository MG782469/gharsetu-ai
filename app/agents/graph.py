"""One conversation turn as a LangGraph graph.

load_case -> understand -> route -> <agent node> -> recover -> passport -> respond -> END

The LLM only reads the message and rephrases drafts. Every decision (what to store, which scheme status,
how much money, whether an action may run) is made by CaseService and the tested domain code.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
from app.ai import dialogue
from dataclasses import asdict, dataclass, field
from typing import Callable, TypedDict

from langgraph.graph import END, StateGraph

from app.ai import fallbacks, housing_qa, estimate_input
from app.domain.catalog import CATALOG, CORE, NAMES, local_options, eligible_choice, mention, housing_cards
from app.agents import journey as J
from app.agents.roster import agent_name
from app.domain.places import parcel_request
from app.domain.scan_review import ScanReviews, quality_issue
from app.domain.photo_check import check_stage_photo
from app.ai import script as scriptmod
from app.ai.llm import Intent, Understanding
from app.channel.whatsapp import Inbound
from app.domain.amounts import format_inr
from app.domain.approval import ACTION_TITLES_HI, AlreadyExecuted, StaleApproval
from app.domain.models import BlockerType, Facts, TaskStatus
from app.service import REPEATABLE, REVIEW, NotReady
from app.domain.passport import STATUS_HI, render_tts_hi, render_whatsapp, render_whatsapp_en
from app.domain.plan import open_blockers
from app.domain.rules.engine import AUTHORITY_NOTE, RULESETS
from app.storage.repo import dumps

log = logging.getLogger("gharsetu.graph")

APPLY = "submit_scheme_application"
READBACK_FIELDS = ("monthly_expenses_inr", "savings_inr", "household_income_month_inr", "investable_inr", "land_acres_irrigated",
                   "land_acres_unirrigated", "rooms")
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
# Land first (both kinds together), then where the family lives, then the rest of the rule questions.
ASK_ORDER = ["land_acres_irrigated", "land_acres_unirrigated", "state"] + [
    f for f in QUESTIONS if f not in ("land_acres_irrigated", "land_acres_unirrigated", "state")]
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
            rf"factset:[0-9]{{1,12}}:[0-9.,]{{1,100}}|(consent|confirm|erase):(yes|no)|fact:({facts}):(yes|no)|scheme:(PMAY-G|AAY|SELF|JANMAN|BLC|S-[A-Z]{{2}})|private:[0-9]{{1,12}}|qa:(continue|editplace|editmoney|accept-[0-9a-f]{{12}}|cancel-[0-9a-f]{{12}}|options|compare|back|amount|apply|docs|compare:(JANMAN|BLC|S-[A-Z]{{2}}))"
            rf"|scan:(yes|no):[a-f0-9]{{16}}|house:({houses})(:[1-9])?|funding:plan|fund:({funds}|shg_loan_12|terms)(:v[0-9]{{1,12}})?|(approve|reject):({actions}):\d{{1,6}}"
            rf"|progress:instalment:[1-5]:(yes|no)|status(:\w+)?|script:(deva|latn)|lang:(en|hi)|cost:(start|skip|village|town|city|250|400|600)|qa:ask")
    return bool(bid) and bool(_BUTTON_PATTERNS.fullmatch(bid))


LAND_HI = {"land_acres_irrigated": "sinchit (irrigated)", "land_acres_unirrigated": "asinchit (barani)"}
LAND_OTHER = {"land_acres_irrigated": "land_acres_unirrigated", "land_acres_unirrigated": "land_acres_irrigated"}
DOC_HI = {"aadhaar": "Aadhaar", "land_record": "Zameen ka kagaz", "bank_passbook": "Bank passbook",
          "stage_photo": "Kaam ki photo"}
HOUSE_HI = {"2_room_basic": "Do kamre ka basic ghar", "aay_3_room_kitchen": "3 kamre + rasoi (Abua Awas size)",
            "multi_floor": "Kai manzil ka ghar"}
UNVERIFIED_HI = {"instalment_schedule": "kisht ka schedule", "income_criteria": "aay (income) ki seema",
                 "selection_priority": "chayan ka kram"}
FUND_BUTTON_TITLE = {"reschedule_stage": "Kaam rok kar jodein", "shg_loan": "SHG loan", "own_labour": "Apni mazdoori"}


VOICE_HI = {
    "filter": "Shor kam karne ka option band karke dobara bolein.",
    "silent": "Awaaz sunai nahi di. Phone munh ke paas rakh kar dobara bolein, ya likh kar bhejein.",
    "too_long": "Voice note 30 second se chhota bhejein — ek baar mein ek baat.",
    "too_short": "Voice note bahut chhota tha. Thoda ruk kar poori baat bolein, ya likh kar bhejein.",
    "unsupported": "Ye audio khul nahi paaya. Dobara record karein ya likh kar bhejein.",
    "mock": "Voice abhi demo mein band hai — kripya likh kar bhejein.",
    "service": "Voice service abhi jawab nahi de rahi. Thodi der mein dobara bolein, ya likh kar bhejein.",
}


VOICE_EN = {
    "filter": "Noise reduction is unavailable. Turn it off and retry.",
    "silent": "I could not hear any voice. Hold the phone near your mouth and speak again, or type.",
    "too_long": "Please send a voice note shorter than 30 seconds — one thing at a time.",
    "too_short": "The voice note was too short. Pause a moment and say the whole thing, or type.",
    "unsupported": "This audio could not be opened. Please record again or type.",
    "mock": "Voice is off in this demo — please type your message.",
    "service": "The voice service is not answering right now. Try again in a little while, or type.",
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
        if r.get("kind") in ("scan_review","scheme_info","scheme_options"):
            continue  # Never rewrite names or parcel numbers during transliteration.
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


def chosen_scheme_text(key: str, en: bool) -> str:
    """A chosen local scheme: its name, then short bullet points that describe it."""
    if key == "SELF":
        return ("No scheme\n• No subsidy is counted in your budget.\n• You can still ask about any scheme here."
                if en else "No scheme\n• Budget mein koi subsidy nahi jodi hai.\n• Kisi bhi yojana ke baare mein yahin poochh sakte hain.")
    d = CATALOG[key]
    title = d["name"] + ("" if d["state"] == "IN" else f" ({d['region']})")
    if en:
        about = (d.get("evidence", {}).get("eligibility") or {}).get("en") or d["fit"]
        points = [f"What it is: {d['benefit']}.",
                  f"Who it is for: {about}",
                  f"Where to apply: {d['office']}. Confirm eligibility and current intake there.",
                  "Your budget: No subsidy is counted until the scheme is approved.",
                  "Ask any question about this scheme here.",
                  "The document list below is for your home budget, not the official application."]
    else:
        points = [f"Yojana kya hai: {d['hiBenefit']}.",
                  f"Kiske liye: {d['hi']}.",
                  f"Kahan aavedan karein: {d['office']}. Wahin paatrata aur abhi ki bharti jaanchein.",
                  "Aapka budget: Manzoori tak koi subsidy nahi jodi gayi hai.",
                  "Is yojana ke baare mein yahin sawaal poochhein.",
                  "Neeche ke kagaz ghar ke budget ke liye hain, sarkari aavedan ke liye nahi."]
    return title + "".join("\n• " + p.replace("..", ".") for p in points)


def build_graph(service, llm, transcribe: Callable | None = None, tts: Callable | None = None, *, demo_samples=False, review_scans=False, voice_reader=None):
    svc = service
    reviews = ScanReviews()

    # ---------- helpers ----------
    def case(state):
        return svc.repo.get_case(state["case_id"])

    def asked_is_yn(c) -> bool:
        """Was the open question a Haan / Nahi one? The second land question is, once one kind of land is known."""
        f = c.facts_pending.get("_ask") or ""
        if f in LAND_HI:
            return getattr(c.facts, LAND_OTHER[f]) is not None
        return QUESTIONS.get(f, ("",))[0] == "yn"

    def approval_request(c, note: str = "", action: str = APPLY) -> dict:
        L = J.lang_of(c)
        svc.set_pending(c.id, _await={"action": action, "version": c.version})
        if action == "share_readiness_pack":
            from app.roles import BANK_SEES_EN, BANK_SEES_HI
            note += ("\nBank will see " + BANK_SEES_EN if L == J.EN else "\nBank ko dikhega " + BANK_SEES_HI)
        text = (f"{note}\n" if note else "") + J.t(L, "appr_ask", what=J.ACTION_ASK[L].get(action, action), v=c.version)
        yes = J.ACTION_YES[L].get(action, "Yes")
        if action == REVIEW:
            text = (note + " " if note else "") + (f"Request a simulated eligibility review for {c.scheme_choice} (v{c.version})? No application goes to a government portal."
                    if L == J.EN else f"{c.scheme_choice} ki demo jaanch maangein (v{c.version})? Sarkari aavedan nahi jaayega.")
            yes = "Request review" if L == J.EN else "Jaanch maangein"
        return _r("approval_request", text, [{"id": f"approve:{action}:{c.version}", "title": yes},
                                             {"id": f"reject:{action}:{c.version}", "title": J.t(L, "appr_not_now")}],
                  action=action, version=c.version)

    def scheme_summary(results) -> dict:
        lines = []
        for r in results:
            line = f"📋 {r.scheme}: {STATUS_HI[r.status]}"
            if r.assistance_inr:
                line += f" — sahayata {format_inr(r.assistance_inr)} ({r.assistance_label})"
            lines.append(line)
            if not r.hits:
                d = CATALOG[r.scheme]
                lines.append("   • " + d["region"] + " · " + d["hi"])
            for h in r.hits[:2]:
                lines.append(f"   • {h.text_hi}")
            if r.unverified_items:
                lines.append("   • Abhi unverified: " + ", ".join(UNVERIFIED_HI.get(x, x) for x in r.unverified_items))
        lines.append(AUTHORITY_NOTE)
        return _r("scheme", "\n".join(lines), statuses={r.scheme: r.status for r in results})

    def docs_required(c) -> list[str]:
        """Land papers, Aadhaar and PAN for everyone; a caste certificate when the chosen scheme asks for one."""
        need = ["land_record", "aadhaar", "pan_card"]
        rs = RULESETS.get(c.scheme_choice or "")
        if rs and "caste_certificate" in rs.required_documents:
            need.append("caste_certificate")
        return need

    def ask(c, field: str) -> dict:
        svc.set_pending(c.id, _ask=field)
        en = J.lang_of(c)==J.EN
        message = J.t(J.lang_of(c), "q_" + field)
        extras = {}
        buttons = []
        if field in J.COST_FIELDS and field!="site_address":
            missing=[k for k in J.COST_FIELDS if not valid_cost_input(c.facts,k)]
            extras["estimate_missing"]=missing
            if field=="pincode" and c.facts.site_address:
                message=(f"Using {c.facts.site_address}. What is the 6-digit PIN?" if en else
                         f"{c.facts.site_address} ka 6 ankon ka PIN bataiye.")
            if len(missing)>1 and c.channel=="web":
                message+=(" You can fill the remaining details together or reply by voice." if en else
                          " Baaki jaankari saath bhar sakte hain ya bol sakte hain.")
        if field in ("place_kind","floor_sqft"):
            keys = ("village","town","city") if field=="place_kind" else ("250","400","600")
            names = ("Village","Town","City") if en else ("Gaon","Kasba","Shehar")
            titles = names if field=="place_kind" else [k+" sq ft" for k in keys]
            buttons=[{"id":"cost:"+k,"title":title} for k,title in zip(keys,titles)]
        return _r("question", message, buttons, field=field, **extras)

    def directory(c, L):
        en = L == J.EN
        choices = list(local_options(c.facts))
        cards = []
        for key in choices:
            d = CATALOG[key]
            state = d["region"]
            title = d["name"]
            if key=="BLC" and c.facts.household_income_month_inr is not None:
                annual=format_inr(c.facts.household_income_month_inr * 12)
                title+=(" · Estimated yearly income " if en else " · Saalana aay ka andaaza ")+annual
            reason = d["fit" if en else "hi"]
            benefit = d["benefit" if en else "hiBenefit"]
            label = "Check only if" if en else "Tabhi dekhein jab"
            if d["kind"] == "legacy":
                label = "Historical listing, check current availability" if en else "Purani listing, abhi khuli hai ya nahi jaanchein"
            cards.append(f"{title} · {state}\n{label} — {reason}.\n{benefit}.\n{d['office']}")
        out = []
        for i,card in enumerate(cards):
            k = choices[i]
            out.append(_r("scheme_options", card, [{"id":"scheme:"+k,"title":"Select" if en else "Chunein"},
                                                    {"id":"qa:compare:"+k,"title":"Compare" if en else "Tulna"}]))
        out.append(_r("resume", "These are leads for local verification. No grant is counted." if en else
                      "In vikalpon ko daftar mein jaanchein. Budget mein madad ₹0 hai.",
                      [{"id":"qa:back","title":"All choices" if en else "Sab vikalp"}]))
        return out

    def scheme_recommendation(c, results) -> list[dict]:
        L = J.lang_of(c)
        lines = [J.t(L, "schemes_intro")]
        for r in results:
            line = f"📋 {J.SCHEME_NAME.get(r.scheme, r.scheme)}: {J.STATUS[L][r.status]}"
            if r.assistance_inr and r.status != "LIKELY_EXCLUDED":
                line += " — " + J.t(L, "assist", v=format_inr(r.assistance_inr), label=r.assistance_label)
            lines.append(line)
            if not r.hits:
                d = CATALOG[r.scheme]
                lines.append("   • " + d["region"] + " · " + d["fit" if L == J.EN else "hi"])
            for h in r.hits[:2]:
                lines.append(f"   • {h.text_en if L == J.EN else h.text_hi}")
            pending = [J.FIELD_LABEL[L].get(f, f.replace("_", " ")) for f in r.unknown_fields][:4]
            if pending and r.status != "LIKELY_EXCLUDED":
                lines.append("   • " + J.t(L, "to_verify", items=", ".join(pending) + ("…" if len(r.unknown_fields) > 4 else "")))
        lines.append(J.t(L, "authority"))
        out = [_r("scheme", "\n".join(lines), statuses={r.scheme: r.status for r in results},
                  citations=[dict(title=r.scheme, source_url=r.citation.split(" — ")[-1].split(",")[0]) for r in results])]
        if c.channel == "web":
            cards = housing_cards(c.facts, results, L == J.EN)
            for card in cards:
                match = next((r for r in results if r.scheme == card["key"]), None)
                if match and card["selectable"]:
                    card["pending"] = ", ".join(J.FIELD_LABEL[L].get(f, f.replace("_", " ")) for f in match.unknown_fields)
            buttons = [{"id":"scheme:"+d["key"], "title":d["name"]} for d in cards if d["selectable"]]
            buttons.append({"id":"scheme:SELF", "title":"No Yojna Selected" if L==J.EN else "Bina yojana"})
            svc.set_pending(c.id, _ask="scheme")
            out.append(_r("choose_scheme", J.t(L, "choose_scheme")+"\n"+" / ".join(d["name"] for d in cards),
                          buttons, cards=cards, current=c.scheme_choice, authority=J.t(L, "authority")))
            return out
        options = [r for r in results if r.status != "LIKELY_EXCLUDED"]
        if options:
            out.append(_r("choose_scheme", J.t(L, "choose_scheme"),
                          [{"id": f"scheme:{r.scheme}", "title": r.scheme} for r in options[:3]]))
        else:
            out.append(_r("none_fit", J.t(L, "none_fit"), [{"id": "cost:start", "title": J.t(L, "btn_cost")}]))
        svc.set_pending(c.id, _ask="scheme")
        buttons = [{"id":"scheme:SELF","title":"No scheme" if L == J.EN else "Bina yojana"}]
        if options:
            buttons.append({"id":"qa:compare","title":"Compare" if L == J.EN else "Tulna karein"})
        extra = list(local_options(c.facts))
        if extra:
            buttons.append({"id":"qa:options","title":"More options" if L == J.EN else "Aur vikalp"})
        names = [NAMES[k] for k in extra]
        out.append(_r("scheme_options", ("Also check if relevant · " if L == J.EN else "Laagu ho toh dekhein · ") +
                      " / ".join(names) if names else NAMES["SELF"],buttons))
        return out

    def correction_needed(c) -> list[dict]:
        """While any name does not match, every turn ends here: nothing moves until a corrected document arrives."""
        L = J.lang_of(c)
        problems = svc.name_problems(c)
        if not problems:
            return []
        lines = []
        for p in problems:
            doc = J.DOC_SHORT[L].get(p["doc"], p["doc"])
            key = "fix_owner" if p["kind"] == "owner" else "fix_name"
            if p.get("review"):
                key = "review_name"
            lines.append(J.t(L, key, doc=doc, other=p.get("other") or "?", aadhaar=p.get("aadhaar") or "?"))
        lines.append(J.t(L, "review_gate" if all(p.get("review") for p in problems) else "gate"))
        return [_r("blocker", "\n".join(lines), docs=[p["doc"] for p in problems])]

    def process_reply(c) -> list[dict]:
        L = J.lang_of(c)
        steps = J.PROCESS.get(c.scheme_choice or "")
        out = [_r("verified", J.t(L, "verified"))]
        if c.scheme_choice == "SELF":
            out.append(_r("process","Self-funded plan. No government assistance or application." if L == J.EN else "Apne paise ka plan. Koi sarkari madad ya aavedan nahi."))
        elif not steps and c.scheme_choice in CATALOG:
            out.append(housing_qa.answer(c,"how to apply?",L == J.EN))
        if steps:
            body = [J.t(L, "process_intro", s=J.SCHEME_NAME.get(c.scheme_choice, c.scheme_choice))]
            body += [f"{i}. {x}" for i, x in enumerate(steps[L], 1)]
            out.append(_r("process", "\n".join(body), scheme=c.scheme_choice, source=steps["source"]))
        out.append(_r("process_next", J.t(L, "process_ask"),
                      [{"id": "cost:start", "title": J.t(L, "btn_cost")}, {"id": "qa:ask", "title": J.t(L, "btn_question")}]))
        svc.set_pending(c.id, _process=True, _ask=None)
        return out

    def cost_reply(c) -> list[dict]:
        """The estimate for the exact place, with the reasons behind the number, then an invitation to ask."""
        from app.domain.cost import building_quote, explain_quote
        L = J.lang_of(c)
        f = c.facts
        floors = f.desired_floors
        q = building_quote(f,floors)
        est = svc.plan_cost(c.id, "g_plus", floors=floors)
        c = svc.repo.get_case(c.id)
        lines = [J.t(L,"cost_title",total=format_inr(est.total_inr),floors=floors,place=f.site_address,pin=f.pincode),
                 J.t(L,"cost_why"),explain_quote(q,L==J.EN)]
        lines.append(J.t(L, "cost_stages", stages=", ".join(f"{st.index}) {format_inr(st.cost_inr)}" for st in est.stages)))
        own = f.investable_inr if f.investable_inr is not None else (f.savings_inr or 0)
        sel = next((r for r in svc.screening(c.id) if r.scheme == c.scheme_choice and r.status != "LIKELY_EXCLUDED"), None)
        help_inr = sel.assistance_inr if sel else 0
        have = own + help_inr
        gap = est.total_inr - have
        lines.append(J.t(L, "cost_funds", own=format_inr(own),
                         assist=J.t(L, "cost_assist", v=format_inr(help_inr), s=sel.scheme) if sel else "",
                         have=format_inr(have),
                         gap=J.t(L, "cost_gap", v=format_inr(gap)) if gap > 0 else J.t(L, "cost_ok")))
        svc.set_pending(c.id, _stage="cost_done", _ask=None)
        try:
            plan = svc.plan_funding(c.id)  # same numbers on the dashboard and passport (stage-wise money plan)
        except ValueError:
            plan = None
        if plan and plan.first_shortfall_stage:
            first = plan.first_shortfall_stage
            amounts = (format_inr(plan.rows[first - 1].shortfall_inr), format_inr(plan.max_shortfall_inr))
            lines.append((f"First shortfall at stage {first} · {amounts[0]}. Largest gap at stage {plan.max_shortfall_stage} · {amounts[1]}."
                          if L == J.EN else f"Pehli kami stage {first} par {amounts[0]}. Sabse badi kami stage {plan.max_shortfall_stage} par {amounts[1]}."))
        if sel:
            lines.append("Scheme amounts and payment dates are assumptions. Official approval is pending."
                         if L == J.EN else "Yojana ki rakam aur kisht ka samay andaaza hai. Sarkari manzoori baaki hai.")
        if c.scheme_choice not in CORE and c.scheme_choice:
            lines.append(("No grant counted. This is a standalone house budget." if L == J.EN else "Is budget mein sarkari madad ₹0 maani hai."))
        return [_r("cost", "\n".join(lines), total_inr=est.total_inr, floors=floors, pincode=f.pincode,
                   region_factor=q.factor, region=q.state, rate_inr=q.rate, place_kind=q.place, area_sqft=est.area_sqft,
                   low_inr=q.low, high_inr=q.high, rate_source=q.source, gap_inr=max(0, gap)),
                *money_prompts(svc.repo.get_case(c.id)), _r("any_query", J.t(L, "any_query"))]

    def remaining_checks(c):
        screen=next((r for r in svc.screening(c.id) if r.scheme==c.scheme_choice),None)
        if not screen or not c.facts_pending.get("_checking"):
            return []
        return [k for k in ASK_ORDER if k in screen.unknown_fields and getattr(c.facts,k) is None]

    def check_question(c, field):
        en = J.lang_of(c) == J.EN
        prompts = {
            "land_acres_irrigated": "How many irrigated acres do you own? Enter 0 if none.",
            "land_acres_unirrigated": "How many unirrigated acres do you own? Enter 0 if none.",
            "house_condition": "What home do you live in now? Type kutcha, pucca roof or pucca walls.",
            "rooms": "How many rooms are in your current home?",
            "has_motor_vehicle": "Does the family own a motorised three or four wheeler?",
            "has_mech_farm_equipment": "Does the family own mechanised three or four wheeler farm equipment?",
            "kcc_limit_inr": "Is your Kisan Credit Card limit at least ₹50,000?",
            "govt_employee_in_family": "Does a family member work for the government?",
            "govt_registered_nonfarm_enterprise": "Does the family have a government-registered non-farm business?",
            "max_member_income_month_inr": "Does any member earn more than ₹15,000 a month?",
            "pays_income_tax": "Does any family member pay income tax?",
            "pays_professional_tax": "Does any member pay professional tax?",
            "prior_housing_benefit": "Has the family already received government housing help?",
        }
        q = QUESTIONS[field]
        svc.set_pending(c.id, _ask=field, _await=None)
        message = prompts.get(field, q[1]) if en else q[1]
        if field in LAND_HI and not en:
            message = f"{LAND_HI[field]} zameen kitne acre hai? Nahi hai toh 0 likhein."
        buttons = [{"id": f"fact:{field}:yes", "title": "Yes" if en else "Haan"},
                   {"id": f"fact:{field}:no", "title": "No" if en else "Nahi"}] if q[0] == "yn" else []
        fields=remaining_checks(c) if c.channel=="web" else []
        if len(fields)>1 and "state" not in fields:
            questions=[]
            for k in fields:
                label=prompts[k] if en else QUESTIONS[k][1]
                if k in LAND_HI and not en:
                    label=f"{LAND_HI[k]} zameen kitne acre hai? Nahi hai toh 0 likhein."
                questions.append(dict(label=label,kind="yn" if QUESTIONS[k][0]=="yn" else
                                      "land" if k in LAND_HI else k))
            return _r("question", message, buttons, field=field, checks=questions, check_version=c.version)
        return _r("question", message, buttons, field=field)

    def money_prompts(c):
        if svc.done_versions(c.id, APPLY):
            return []
        money = svc.funding_state(c)
        if money["gap_inr"]:
            options = funding_options_reply(c)
            return [options] if options else [_r("funding_wait", "Update savings to review this gap." if J.lang_of(c) == J.EN
                                                else "Bachat badalne par paise ka plan dobara dekhein.")]
        if money["loan_inr"] and not money["loan_sanctioned"]:
            from app.roles import bank_reference
            ref = bank_reference(c)
            plan = svc.cash(c)
            budget = [_r("budget", budget_note(c, plan.loan_inr))] if plan else []
            return budget + [_r("loan_pending", f"Request {ref} · Loan pending. Open Bank / SHG to request the summary. Approve sharing on the family phone, then simulate sanction at the bank. Check My status afterwards."
                       if J.lang_of(c) == J.EN else f"Request {ref} · Loan ki manzoori baaki hai. Bank / SHG se summary maangein, family phone par Haan dein. Bank mein simulated manzoori ke baad Mera status dekhein.")]
        if svc.review_ready(c) and not (c.facts_pending.get("_await") or {}).get("action") == "share_readiness_pack":
            if c.scheme_choice == "SELF":
                return [_r("private_ready", "Budget covered. Start tracking your own build without an application?" if J.lang_of(c)==J.EN else "Budget taiyaar hai. Bina aavedan kaam track karein?",
                           [{"id":f"private:{c.version}", "title":"Track build" if J.lang_of(c)==J.EN else "Kaam dekhein"}])]
            if c.scheme_choice not in CORE:
                d = CATALOG[c.scheme_choice]
                return [_r("review_pending",d["name"] + " · " + ("Verify current rules and payments with " if J.lang_of(c)==J.EN else "Niyam aur kisht yahan jaanchein — ")+d["office"], source=d["source"])]
            result = next((r for r in svc.screening(c.id) if r.scheme == c.scheme_choice), None)
            if not svc._apply_ready(c) and result:
                field = next((f for f in ASK_ORDER if f in result.unknown_fields and getattr(c.facts, f) is None), None)
                if c.facts_pending.get("_checking") and field:
                    return [check_question(c, field)]
                options = [{"id": "status:checks", "title": "Answer checks" if J.lang_of(c) == J.EN else "Jaanch karein"}] if field else []
                if c.version in svc.done_versions(c.id, REVIEW):
                    return [_r("review_pending", "Review requested. Eligibility pending. No application submitted." if J.lang_of(c) == J.EN else "Jaanch baaki hai. Aavedan jama nahi hua.", options)]
                fields = ", ".join(J.FIELD_LABEL[J.lang_of(c)].get(k, k.replace("_", " ")) for k in result.unknown_fields)
                return [_r("checks_pending", (f"{result.scheme} • Eligibility still needs verification. Missing checks: {fields}. A complete housing plan does not establish eligibility. The demo can only record a request for review."
                        if J.lang_of(c) == J.EN else f"{result.scheme} • Paatrata jaanch baaki hai. Jaanch: {fields}. Sirf demo review ki request bhej sakte hain."), options),
                        approval_request(c, action=REVIEW)]
            svc.set_pending(c.id, _ask=None, _checking=None)
            return [approval_request(c)]
        return []

    def valid_cost_input(facts, field):
        value = getattr(facts, field)
        if field == "pincode":
            return isinstance(value, str) and len(value) == 6 and value.isascii() and value.isdigit() and not value.startswith("0")
        if field=="place_kind":
            return value in ("village","town","city")
        if field=="floor_sqft":
            return type(value) is int and 100 <= value <= 10000
        if field == "desired_floors":
            return type(value) is int and 1 <= value <= 5
        return bool(value and value.strip(" -"))

    def next_prompts(c, emitted: set[str]) -> list[dict]:
        """The next step of the guided journey; every reply ends with exactly one thing to do."""
        L = J.lang_of(c)
        pend = c.facts_pending
        # 1. where, and the family's money
        if pend.get("_redo_budget"):
            return [ask(c,pend["_redo_budget"])]
        for f in J.INTAKE:
            if f == "state" and (c.facts.state or not c.facts.build_location):
                continue
            if getattr(c.facts, f) is None:
                return [ask(c, f)]
        # Even a family with no matching scheme can ask for a standalone estimate.
        if not c.scheme_choice and pend.get("_stage") == "cost_asked" and not any(
                r.status != "LIKELY_EXCLUDED" for r in svc.screening(c.id)):
            for field in J.COST_FIELDS:
                if not valid_cost_input(c.facts, field):
                    return [ask(c, field)]
            return cost_reply(c)
        # 2. scheme suggestions, then the family's choice
        if c.scheme_choice and svc._status(c,"scheme_screening")==TaskStatus.TODO and not pend.get("_process"):
            svc.run_screening(c.id,final=True)
            c=svc.repo.get_case(c.id)
        if not c.scheme_choice or pend.get("_ask")=="scheme":
            if pend.get("_ask") == "scheme" and "scheme_shown" in emitted:
                return []
            results = svc.run_screening(c.id, final=True)
            return scheme_recommendation(svc.repo.get_case(c.id), results)
        # 3. documents: all of them, then every name must match the Aadhaar
        types = {d.doc_type for d in c.documents}
        missing = [d for d in docs_required(c) if d not in types]
        fix = [] if "blocker" in emitted else correction_needed(c)  # told at once, right after the scan
        if missing:
            svc.set_pending(c.id, _ask=None)
            text = J.t(L, "ask_docs", docs=", ".join(J.doc_name(L, d) for d in missing))
            if "caste_certificate" in missing:
                text += "\n" + J.t(L, "caste_why", s=c.scheme_choice)
            return fix + [_r("ask_document", text, missing=missing)]
        if svc.name_problems(c):
            return fix
        # 4. how to apply (once), questions welcome
        if not pend.get("_process"):
            return process_reply(c)
        # 5. the house cost for the exact place
        stage = pend.get("_stage")
        if stage == "cost_asked":
            for f in J.COST_FIELDS:
                if not valid_cost_input(c.facts, f):
                    return [ask(c, f)]
            return cost_reply(c)
        if stage != "cost_done":
            return [_r("offer_cost", J.t(L, "offer_cost"),
                       [{"id": "cost:start", "title": J.t(L, "btn_cost")}, {"id": "qa:ask", "title": J.t(L, "btn_question")}])]
        return money_prompts(c) or [_r("any_query", J.t(L, "any_query"))]

    def gap_note(plan) -> str:
        """Where construction stops is the first stage without money, not the stage with the biggest gap."""
        first = plan.first_shortfall_stage
        if first and plan.max_shortfall_stage and first < plan.max_shortfall_stage:
            return f"Dhyan dein: paise stage {first} par hi khatam ho jaate hain — kaam wahin rukega."
        if first and first > 1:
            return f"Stage {first - 1} tak paise kaafi hain."
        return ""

    def budget_note(c, loan):
        from app.domain.cashflow import SHG_RATE_PER_YEAR
        en = J.lang_of(c) == J.EN
        income = c.facts.household_income_month_inr
        expenses = c.facts.monthly_expenses_inr
        emi = round((loan + round(loan * SHG_RATE_PER_YEAR / 2)) / 6)
        alt = round((loan + round(loan * SHG_RATE_PER_YEAR)) / 12)
        note = (f"12-month demo option: ~{format_inr(alt)}/month, total interest {format_inr(round(loan * SHG_RATE_PER_YEAR))}. "
                if en else f"Demo: 12 mahine ki EMI ~{format_inr(alt)}, kul byaaj {format_inr(round(loan * SHG_RATE_PER_YEAR))}. ")
        if income is None:
            return note + ("Household income unknown." if en else "Kul kamai pata nahi.")
        if expenses is None:
            return note + (f"After the 6-month EMI, before expenses: {format_inr(income-emi)}. Type 'expenses 6000' with your monthly costs including existing EMIs."
                           if en else f"6 mahine ki EMI ke baad, kharche se pehle: {format_inr(income-emi)}. Purani EMI samet 'mahine ka kharcha 6000' jaise likhein.")
        left = income - expenses
        return note + (("After expenses and EMI" if en else "Kharche aur EMI ke baad") +
                       f" (6 / 12 months): {format_inr(left-emi)} / {format_inr(left-alt)}." +
                       ((" ⚠ Monthly deficit for both terms." if en else " ⚠ Mahine ka budget kam hai.") if left < alt else (" ⚠ Monthly deficit for 6 months." if en else " ⚠ 6 mahine mein budget kam hai.") if left < emi else ""))

    def pending_money(plan, lang):
        gap, projected, loan, emi = map(format_inr, (plan.pending_gap_inr, plan.max_shortfall_inr, plan.loan_inr, plan.loan_emi_inr))
        return (f"Gap without this loan: {gap}. SHG request {loan} for {plan.loan_months} months pending. Only if sanctioned: projected gap {projected}, EMI about {emi}/month."
                if lang == J.EN else f"Loan ke bina kami {gap}. SHG {loan} ({plan.loan_months} mahine) ki manzoori baaki. Manzoori mile tab kami {projected}, EMI lagbhag {emi}/mahina.")

    def funding_options_reply(c) -> dict | None:
        opts = svc.funding_options(c.id)
        if not opts:
            return None
        if J.lang_of(c) == J.EN:
            titles = {"own_labour": "Family labour", "shg_loan": "Request SHG loan", "reschedule_stage": "Pause and save"}
            lines = ["Estimated options. No loan has been sanctioned by choosing an option."]
            for o in opts:
                detail = " · gap reduced by " + format_inr(o["effect_inr"]) if o["key"]=="own_labour" else ""
                if o["key"] == "shg_loan":
                    detail = f" {format_inr(o['loan_inr'])}, about {format_inr(o['emi_inr'])}/month for 6 months at 12% per year (flat)"
                    if o.get("emi_hard"):
                        detail += " ⚠ over 40% of monthly income"
                    elif "emi_hard" not in o:
                        detail += " · income unknown"
                lines.append(f"• {titles[o['key']]}{detail} → remaining gap {format_inr(o['remaining_gap_inr'])}")
            for o in opts:
                if o["key"] == "shg_loan":
                    lines.append(budget_note(c, o["loan_inr"]))
            return _r("funding_options", "\n".join(lines), [{"id": "fund:terms" if o["key"] == "shg_loan" else "fund:" + o["key"], "title": titles[o["key"]]} for o in opts])
        lines = ["Paise kam padne par ye raaste hain (sab andaaza / assumption). Har raaste ke baad kitni kami bachegi:"]
        for o in opts:
            after = ("kami poori ho jaayegi" if o["resolves"] else
                     f"phir bhi {format_inr(o['remaining_gap_inr'])} kam" if o["effect_inr"] else "paisa nahi aata, sirf samay milta hai")
            warn = " ⚠️ EMI aamdani ke hisaab se bhaari" if o.get("emi_hard") else ""
            if o["key"]=="own_labour":
                after = f"kami {format_inr(o['effect_inr'])} ghategi, {after}"
            lines.append(f"• {o['title_hi']} — {after}{warn}")
            if o["key"] == "shg_loan":
                lines.append(budget_note(c, o["loan_inr"]))
        if c.funding_choice:
            lines.append("Pehle chune raaste ke saath jod kar hisaab hoga.")
        return _r("funding_options", "\n".join(lines),
                  [{"id": "fund:terms" if o["key"] == "shg_loan" else f"fund:{o['key']}", "title": FUND_BUTTON_TITLE[o["key"]]} for o in opts])

    def valid_budget(c, values):
        savings=values.get("savings_inr",c.facts.savings_inr)
        amount=values.get("investable_inr")
        if any(type(n) is not int or not 0 <= n <= 10**8 for n in (savings,amount) if n is not None):
            return False
        return amount is None or (savings is not None and (amount<savings or amount==savings==0))

    def retry_budget(c):
        svc.set_pending(c.id, facts=None, _redo_budget="savings_inr")
        text=("Invalid input. Investment must be less than savings. Use whole rupees, no negatives. Enter savings again, then investment. Zero savings means no contribution."
              if J.lang_of(c)==J.EN else "Galat rakam. Nivesh bachat se kam ho. Poore rupaye likhein, minus nahi. Pehle bachat phir nivesh dobara bataayein. Bachat 0 toh yogdaan 0.")
        return [_r("invalid_budget",text),ask(c,"savings_inr")]

    def store_facts(c, facts: dict, source: str) -> list[dict]:
        L = J.lang_of(c)
        if not valid_budget(c, facts):
            return retry_budget(c)
        if facts.get("savings_inr")==0:
            # No amount can be withdrawn. Confirm zero alongside savings instead of asking twice.
            facts={**facts,"investable_inr":0}
        immediate = {k: v for k, v in facts.items() if k not in READBACK_FIELDS}
        pending = {k: v for k, v in facts.items() if k in READBACK_FIELDS and (getattr(c.facts, k) != v or c.facts_pending.get("_redo_budget")==k or (k=="investable_inr" and facts.get("savings_inr")==0))}
        from app.domain.places import possible_typo
        prior = c.facts.build_location
        check_spelling = possible_typo(prior, immediate.get("build_location"))
        if (pending or check_spelling) and immediate.get("build_location"):
            pending.update(immediate)
        elif immediate:
            svc.update_facts(c.id, Facts.from_dict(immediate), source)
        if pending:
            svc.set_pending(c.id, facts=pending)
            parts = []
            for k in J.MONEY_FIELDS:
                if pending.get(k) is not None:
                    parts.append(J.t(L, "rb_" + k, v=format_inr(pending[k])))
            if immediate.get("build_location"):
                place = immediate["build_location"]
                if check_spelling:
                    place = (f"New spelling: {place} (previously {prior})" if L == J.EN
                             else f"Nayi spelling: {place} (pehle {prior})")
                parts.insert(0, place)
                if immediate.get("house_condition"):
                    parts.append(immediate["house_condition"].replace("_", " "))
            if pending.get("monthly_expenses_inr") is not None:
                parts.append(format_inr(pending["monthly_expenses_inr"]) + (" monthly expenses including existing EMIs" if L == J.EN else " mahine ka kharcha, purani EMI samet"))
            for key, label, hindi in (("land_acres_irrigated", "irrigated", "sinchit"),
                                      ("land_acres_unirrigated", "unirrigated", "asinchit")):
                acres = pending.get(key)
                if acres is not None:
                    unit = "acre" if acres == 1 else "acres"
                    parts.append(f"{acres:g} {label} {unit}" if L == J.EN else f"{acres:g} acre {hindi} zameen")
            if pending.get("rooms") is not None:
                parts.append(str(pending["rooms"]) + (" room today" if pending["rooms"] == 1 else " rooms today") if L == J.EN else f"abhi {pending['rooms']} kamra")
            return [_r("readback", J.t(L, "readback", parts=", ".join(parts)),
                       [{"id": "confirm:yes", "title": J.t(L, "yes_right")}, {"id": "confirm:no", "title": J.t(L, "no_wrong")}])]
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
                if ib.preview_voice and ib.channel == "web" and voice_reader:
                    text = voice_reader(ib.media, ib.mime or "audio/ogg", ib.voice_profile,
                                        ib.denoise, J.lang_of(c) == J.EN)
                else:
                    text = transcribe(ib.media, ib.mime or "audio/ogg")
            except Exception as exc:
                reason = getattr(exc, "reason", "service")
                return {"route": "voice_failed", "understanding": None, "voice_reason": reason,
                        "events": events + [f"voice: {reason}"]}
            if ib.preview_voice and isinstance(text, tuple):
                text, ib.hindi_alternative = text
            ib.text = text
            if ib.preview_voice and ib.channel == "web":
                return {"route": "voice_preview", "voice_reason": "preview", "understanding": None,
                        "events": events + ["voice: awaiting text review"]}
            events.append(f"voice → text ({len(text or '')} chars)")
        if ib.kind in ("button", "image") or c.consent_at is None:
            # Before consent nothing leaves the server: only the local parser looks at the text.
            u = fallbacks.understand(text or "") if ib.kind == "text" or ib.kind == "audio" else None
            return {"understanding": u, "events": events + ["understand: local"]}
        # A land query cannot authorize any action or supply an income.
        # Keep its numbers out of the general purpose language model.
        if parcel_request(text) is not None:
            return {"understanding": None, "events": events + ["understand: local parcel question"]}
        if c.facts_pending.get("_stage")=="cost_asked" and c.facts_pending.get("_ask") in J.COST_FIELDS and not c.facts_pending.get("_editing") and not dialogue.intercept(text,c):
            return {"understanding":None,"events":events+["estimate: explicit input"]}
        if dialogue.intercept(text,c) or c.facts_pending.get("_editing"):
            return {"understanding":None, "events":events+["scheme question: local retrieval"]}
        # Skip remote interpretation only for commands or unambiguous guided answers.
        raw = (text or "").strip()
        if len(re.findall(r"\d",raw))>50:
            return {"understanding":None,"events":events+["excess digits"]}
        asked = c.facts_pending.get("_ask")
        number = raw.replace(",", "").isascii() and raw.replace(",", "").isdigit()
        if asked in ("place_kind","floor_sqft"):
            return {"understanding":None,"events":events+["cost input"]}
        if (raw.lower() in {"my status", "mera status", "status"} or
                (number and len(raw) <= 12 and asked in (*J.MONEY_FIELDS, "pincode", "desired_floors", "rooms",
                                                         "land_acres_irrigated", "land_acres_unirrigated")) or
                (asked in {"build_location", "site_address"} and raw.count(",") in (1, 2)
                 and len(raw) < 95 and not any(x.isdigit() for x in raw) and "?" not in raw
                 and fallbacks.answer_for(asked, raw))):
            return {"understanding": fallbacks.understand(raw), "events": events + ["understand: guided"]}
        known = {k: v for k, v in c.facts.to_dict().items() if v is not None}
        summary = f"known={known}; asked={c.facts_pending.get('_ask')}"
        u = llm.understand(text or "", summary)
        if u.fallback:
            last = svc.repo.events(c.id, 1)
            if not last or last[0].type != "LLM_FALLBACK":  # one line per outage, not one per message
                svc.log(c.id, "LLM_FALLBACK", {"step": "understand"})
        return {"understanding": u, "events": events + [f"understand: {u.intent.value}{' (fallback)' if u.fallback else ''}"]}

    def route(state: TurnState):
        if state.get("route") in ("voice_off", "voice_failed", "voice_preview"):
            return {}
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if ib.kind == "button" and ib.button_id in ("lang:en", "lang:hi"):
            r = "lang"  # a display choice, not personal data: allowed before consent
        elif c.consent_at is None and ib.kind == "button" and ib.button_id in ("script:deva", "script:latn"):
            r = "script"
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
            r = {"private":"scheme", "scan": "document", "consent": "consent", "confirm": "confirm", "fact": "facts", "factset":"facts", "scheme": "scheme",
                 "house": "cost", "funding": "funding", "fund": "funding", "approve": "approval",
                 "reject": "approval", "status": "status", "progress": "progress", "script": "script",
                 "cost": "cost", "qa": "qa", "lang": "lang"}.get(prefix, "help")
        elif ib.kind == "image":
            r = "document"
        elif len(re.findall(r"\d",ib.text or ""))>50:
            r="facts"
        elif parcel_request(ib.text) is not None:
            r = "facts"
        elif dialogue.intercept(ib.text,c) or c.facts_pending.get("_editing"):
            r = "qa"
        elif c.facts_pending.get("_ask")=="scheme" and ((ib.text or "").lower().strip() in {"self funded","self-funded","no scheme","no yojna selected","no yojana selected","bina yojana","बिना योजना"} or mention(ib.text or "")):
            r = "scheme"
        else:
            pend = c.facts_pending
            i = u.intent if u else Intent.OTHER
            if i in (Intent.APPROVE_YES, Intent.APPROVE_NO, Intent.CONSENT_YES, Intent.CONSENT_NO) and (
                    pend.get("facts") or pend.get("_await") or asked_is_yn(c)):
                r = "confirm" if pend.get("facts") else "approval" if pend.get("_await") else "facts"
            elif not pend.get("facts") and (fallbacks.answer_for(pend.get("_ask"), ib.text) or fallbacks.labelled_intake(ib.text)):
                r = "facts"  # a plain answer to the question just asked ("2 kamre", "Jharkhand", "1")
            elif pend.get("_ask") == "scheme" and (u and (u.scheme or i == Intent.CHOOSE_SCHEME)):
                r = "scheme"
            elif pend.get("_ask") in J.INTAKE + J.COST_FIELDS and i == Intent.ASK_SCHEME:
                r = "qa"  # answered from the official texts, then the open question is asked again
            elif pend.get("_ask") in J.INTAKE + J.COST_FIELDS and i not in (Intent.ASK_STATUS, Intent.ASK_HELP):
                r = "facts"  # the open question still waits: never skip it for a guess
            elif i == Intent.GIVE_FACTS or (u and any(v is not None for v in u.facts.to_dict().values())):
                r = "facts"
            elif i == Intent.CHOOSE_SCHEME:
                r = "scheme"
            elif i == Intent.ASK_SCHEME:
                r = "qa"
            elif i in (Intent.CHOOSE_HOUSE, Intent.ASK_COST):
                r = "cost"
            elif i == Intent.ASK_FUNDING:
                r = "funding"
            elif i == Intent.ASK_STATUS:
                r = "status"
            elif i in (Intent.SEND_DOCUMENT, Intent.REPORT_PROGRESS):
                r = "document"
            elif c.facts_pending.get("_process") and i not in (Intent.GREETING, Intent.ASK_HELP):
                r = "qa"  # after the guidance, free text is a question about the scheme or the cost
            else:
                r = "help"
        return {"route": r, "events": state["events"] + [f"route: {r} → {agent_name(r)}"]}

    def consent_reply(c) -> dict:
        L = J.lang_of(c)
        return _r("consent", J.t(L, "consent"), [{"id": "consent:yes", "title": J.t(L, "consent_yes")},
                                                {"id": "consent:no", "title": J.t(L, "consent_no")}])

    def consent(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        L = J.lang_of(c)
        said_yes = ib.button_id == "consent:yes" or (
            u is not None and u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES) and c.facts_pending.get("_ask") == "consent")
        said_no = ib.button_id == "consent:no" or (
            u is not None and u.intent in (Intent.APPROVE_NO, Intent.CONSENT_NO) and c.facts_pending.get("_ask") == "consent")
        if c.consent_at is None and said_yes:
            svc.record_consent(c.id, "family")
            return {"results": [_r("welcome", J.t(L, "welcome"))] + next_prompts(case(state), set())}
        if said_no:
            svc.set_pending(c.id, _ask=None)
            return {"results": [_r("consent_declined", J.t(L, "consent_declined"))]}
        if c.consent_at is not None:
            return {"results": next_prompts(c, set())}
        svc.set_pending(c.id, _ask="consent")
        return {"results": [consent_reply(c)]}

    def erase(state: TurnState):
        ib, c = state["inbound"], case(state)
        L = J.lang_of(c)
        if ib.button_id == "erase:yes":
            reviews.discard(c.id)
            r = svc.erase_case(c.id, by="family")
            return {"erased": True, "replies": [{"type": "text", "text": J.t(L, "erased", ref=r["reference"]),
                                                  "kind": "erased"}],
                    "events": state["events"] + [f"erased {r['reference']}"]}
        if ib.button_id == "erase:no":
            return {"results": [_r("erase_kept", J.t(L, "erase_kept"))] + next_prompts(c, set())}
        return {"results": [_r("erase_ask", J.t(L, "erase_ask"), [{"id": "erase:yes", "title": J.t(L, "erase_yes")},
                                                                   {"id": "erase:no", "title": J.t(L, "erase_no")}])]}

    def confirm(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        yes = ib.button_id == "confirm:yes" or (u is not None and u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES))
        pending = c.facts_pending.get("facts") or {}
        svc.set_pending(c.id, facts=None)
        if not pending:
            return {"results": next_prompts(c, set())}
        L = J.lang_of(c)
        if not yes:
            return {"results": [_r("readback_no", J.t(L, "readback_no"))] + next_prompts(case(state), set())}
        if not valid_budget(c,pending):
            return {"results":retry_budget(c)}
        svc.update_facts(c.id, Facts.from_dict(pending), "chat_confirmed")
        if c.facts_pending.get("_redo_budget"):
            if "investable_inr" in pending:
                svc.set_pending(c.id,_redo_budget=None,_ask=None)
            elif "savings_inr" in pending:
                svc.set_pending(c.id,_redo_budget="investable_inr")
        return {"results": [_r("stored", J.t(L, "stored"))] + next_prompts(case(state), set())}

    def review_checks(c,button):
        """Submit only the missing screen fields, in server order. Never infer unknown answers."""
        en=J.lang_of(c)==J.EN
        _,version,answers=button.split(":")
        values=answers.split(",")
        fields=remaining_checks(c)
        if (c.channel!="web" or str(c.version)!=version or len(fields)<2 or len(values)!=len(fields)
                or "state" in fields or fields[0]!=c.facts_pending.get("_ask") or
                any(c.facts_pending.get(k) for k in ("facts","_editing","_await"))):
            return [_r("error","Use the current checks." if en else "Abhi wali jaanch kholein.")]
        pending={}
        summary=[]
        for k,v in zip(fields,values):
            label=J.FIELD_LABEL[J.lang_of(c)][k]
            if k in LAND_HI and re.fullmatch(r"\d{1,3}(?:\.\d{1,3})?",v) and float(v)<=100:
                pending[k]=float(v)
                shown=v+" acres"
            elif k=="rooms" and v.isdigit() and int(v)<=20:
                pending[k]=int(v)
                shown=v
            elif k=="house_condition" and v in ("1","2","3"):
                pending[k]={"1":"kutcha","2":"pucca_roof","3":"pucca_wall"}[v]
                shown=pending[k].replace("_"," ")
            elif QUESTIONS[k][0]=="yn" and v in ("0","1"):
                pending[k]=QUESTIONS[k][2 if v=="1" else 3]
                shown=("Yes" if en else "Haan") if v=="1" else ("No" if en else "Nahi")
                if k in ("kcc_limit_inr","max_member_income_month_inr"):
                    label+=" ≥ ₹50,000" if k=="kcc_limit_inr" else " > ₹15,000"
            else:
                return [_r("error","Check the values and try again." if en else "Jawab jaanch kar phir bhejein.")]
            summary.append(label+" — "+shown)
        svc.set_pending(c.id,facts=pending)
        return [_r("readback",J.t(J.lang_of(c),"readback",parts="\n".join(summary)),
                   [{"id":"confirm:yes","title":J.t(J.lang_of(c),"yes_right")},
                    {"id":"confirm:no","title":J.t(J.lang_of(c),"no_wrong")}])]

    def facts(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if ib.kind == "button":
            if (ib.button_id or "").startswith("factset:"):
                return {"results":review_checks(c,ib.button_id)}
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
        if len(re.findall(r"\d",ib.text or ""))>50:
            return {"results":retry_budget(c) if asked in ("savings_inr","investable_inr") else [_r("error","Please enter a shorter value.")]}
        village = parcel_request(ib.text)
        if village is not None:
            L = J.lang_of(c)
            note = ("I cannot check government land records here. The parcel number has not been verified."
                    if L == J.EN else "Yahan sarkari zameen record ki jaanch nahi hoti. Number verify nahi hua.")
            if village and asked in ("build_location", "site_address"):
                fields = {"build_location": village}
                if asked == "site_address":
                    fields["site_address"] = village
                svc.set_pending(c.id, facts=fields)
                question = (f"Use {village} as the village for your home?" if L == J.EN else
                            f"Ghar ke liye gaon {village} rakhein?")
                return {"results": [_r("readback", note + " " + question, [
                    {"id": "confirm:yes", "title": J.t(L, "yes_right")},
                    {"id": "confirm:no", "title": J.t(L, "no_wrong")}])]}
            return {"results": [_r("parcel_notice", note)] + next_prompts(c, set())}
        said_type = any(w in (ib.text or "").lower() for w in ("sinchit", "irrigat", "barani", "सिंचित"))
        if asked in LAND_HI and not said_type and set(got) & set(LAND_HI) == {LAND_OTHER[asked]}:
            got[asked] = got.pop(LAND_OTHER[asked])  # bare "1 acre" answers the land question just asked
        raw=(ib.text or "").strip().lower()
        if asked=="build_location":
            split=estimate_input.plan_at_intake(ib.text)
            if split:
                place,details=split
                location=fallbacks.answer_for("build_location",place)
                if location:
                    return {"results":store_facts(c,{**location,**details},"chat")}
        if asked in J.COST_FIELDS and c.facts_pending.get("_stage")=="cost_asked" and not fallbacks.labelled_intake(raw).get("monthly_expenses_inr"):
            values=estimate_input.extract(raw,asked)
            if asked=="pincode" and not values and re.fullmatch(r"[0-9०-९ ]+",raw):
                values=fallbacks.answer_for("pincode",raw.translate(estimate_input.DIGITS))
            # Older clients can still supply a full site at the PIN prompt.
            address = asked=="site_address" or (asked=="pincode" and "," in raw and not re.search(r"\d",raw))
            if address and not {"floor_sqft","desired_floors"} & values.keys():
                loc=fallbacks.answer_for("site_address",ib.text)
                if loc and not re.fullmatch(r"(?:village|city|town|gaon|shehar|kasba)",raw):
                    values.update(loc)
                    values["build_location"]=loc["site_address"]
                    code=fallbacks.answer_for("build_location",ib.text).get("state")
                    if code:
                        values["state"]=code
            values={k:v for k,v in values.items() if getattr(c.facts,k)!=v}
            if values:
                return {"results":store_facts(c,values,"chat")}
            retry=ask(c,asked)
            retry["text_hint"]=True
            retry["draft_hi"]=estimate_input.hint(asked,J.lang_of(c)==J.EN)
            return {"results":[retry]}
        if asked in ("savings_inr","investable_inr") or re.search(r"savings?|invest|bachat|nivesh",raw):
            if re.search(r"\d(?!(?:k|lac|lakhs?|hazaar|hazar|hajar|thousand|crore|rs|inr)\b)[a-z]|\d\s*[/+%]\s*\d*",raw):
                return {"results":retry_budget(c)}
            if re.search(r"[-−–]\s*₹?\s*\d|minus|negative|\d+\.\d+(?!\d)(?!\s*(?:lakh|lac|k\b|hazaar|thousand))|\d{10,}",raw):
                return {"results":retry_budget(c)}
            if asked in ("savings_inr","investable_inr") and re.fullmatch(r"[₹\d, .]+",raw) and not re.fullmatch(r"₹?\s*(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})",raw):
                return {"results":retry_budget(c)}
        direct = fallbacks.answer_for(asked, ib.text)
        labelled = fallbacks.labelled_intake(ib.text)
        # An LLM may repeat stale context or supply a default floor and a "-" PIN.
        # Cost inputs must come from the corresponding guided answer.
        for key in J.COST_FIELDS:
            got.pop(key, None)
        if asked in J.COST_FIELDS or (direct and asked in J.INTAKE) or (asked in QUESTIONS and c.facts_pending.get("_checking")):
            got = {}
        if asked == "site_address" and direct.get("site_address") and not labelled.get("monthly_expenses_inr"):
            direct["build_location"] = direct["site_address"]
            direct.update({k: v for k, v in fallbacks.answer_for("build_location", ib.text).items() if k == "state"})
        if labelled:
            # Do not persist unrelated fields guessed from earlier turns.
            got = dict(labelled)
            condition = fallbacks.answer_for("house_condition", ib.text)
            if condition:
                got.update(condition)
            if asked != "site_address" or not labelled.get("build_location"):
                direct = {}
        if direct and not (asked in LAND_HI and said_type and LAND_OTHER[asked] in got):
            got.update(direct)  # the asked question wins: "2 kamre" here is rooms today, not a house choice
        if not got and asked_is_yn(c) and u:
            yes = u.intent in (Intent.APPROVE_YES, Intent.CONSENT_YES)
            no = u.intent in (Intent.APPROVE_NO, Intent.CONSENT_NO)
            if asked in LAND_HI:  # "Kya iske alawa ... zameen bhi hai?" answered in words
                if no:
                    svc.update_facts(c.id, Facts.from_dict({asked: 0.0}), "chat")
                    return {"results": next_prompts(case(state), set())}
                if yes:
                    return {"results": [_r("question", f"Kitni {LAND_HI[asked]} zameen hai? (acre mein likhein ya bolein)",
                                           field=asked)]}
            elif yes:
                got = {asked: QUESTIONS[asked][2]}
            elif no:
                got = {asked: QUESTIONS[asked][3]}
        if c.facts_pending.get("_checking") and asked in ("rooms","house_condition"):
            # Rooms now and floors in the future are distinct facts.
            rooms = re.search(r"(?<![\d.])([0-9०-९]{1,2}|one|two|three|four|five|ek|do|teen|एक|दो|तीन|चार)\s*(?:rooms?|kamr[ae]|कमर[ेा])",raw)
            if rooms and not re.search(r"want|build|plan|banan|चाह|बनाना",raw):
                value=rooms[1].translate(estimate_input.DIGITS)
                n=int(value) if value.isdigit() else estimate_input.NUM.get(value)
                if n is not None and n<=20:
                    got["rooms"]=n
            if asked=="rooms" and "rooms" not in got:
                return {"results":[_r("question","Count the rooms where you live today. Enter 0 to 20, for example 2." if J.lang_of(c)==J.EN else "Abhi jis ghar mein rehte hain uske kamre ginein. 0 se 20 tak sankhya likhein, jaise 2.",field="rooms",text_hint=True)]}
        if asked in ("savings_inr","investable_inr") and not got:
            return {"results":retry_budget(c)}
        if c.facts_pending.get("_redo_budget")=="savings_inr" and "investable_inr" in got and "savings_inr" not in got:
            return {"results":retry_budget(c)}
        if not got:
            return {"results": next_prompts(c, set())}
        return {"results": store_facts(c, got, "chat")}

    def document(state: TurnState):
        ib, c = state["inbound"], case(state)
        L = J.lang_of(c)
        review = review_scans and ib.channel == "web"
        sample = None
        accepted = False
        if ib.kind == "button" and (ib.button_id or "").startswith("scan:"):
            _, decision, token = ib.button_id.split(":")
            pending = reviews.take(c, token)
            if not pending:
                return {"results": [_r("retake", "This photo check expired. Please resend the photo."
                                        if L == J.EN else "Yeh jaanch purani hai. Photo dobara bhejein.")]}
            if decision == "no":
                return {"results": [_r("retake", J.t(L, "retake"))]}
            fields, ib.media, ib.mime = pending.fields, pending.image, pending.mime
            accepted = True
        else:
            if ib.kind != "image" or not ib.media:
                return {"results": next_prompts(c, set()) or [_r("ask_document", J.t(L, "retake"))]}
            if demo_samples and ib.channel == "web":
                from app.demo_samples import sample_fields
                sample = sample_fields(ib.media)
            reused = None
            if review:
                reused = reviews.replace_pending(c, ib.media, ib.mime)
                problem = None if sample or reused else quality_issue(ib.media)
                if problem:
                    tips = {"format": ("Use a JPEG, PNG or WebP photo.", "JPEG, PNG ya WebP photo bhejein."),
                            "size": ("Send a full-page photo, up to 16 megapixels.", "Poore panne ki photo bhejein, 16 MP tak."),
                            "contrast": ("Use even light without glare.", "Barabar roshni mein bina chamak ke photo lein."),
                            "blur": ("Tap to focus on the name and hold the phone steady.", "Naam par focus karein aur phone sthir rakhein.")}
                    return {"results": [_r("retake", tips[problem][0 if L == J.EN else 1], reason=problem)]}
            fields = sample or reused or llm.read_document(ib.media, ib.mime or "image/jpeg")
        if fields.doc_type == "unavailable":
            return {"results": [_r("doc_busy", J.t(L, "doc_busy"))]}
        if fields.doc_type in {"aadhaar", "pan_card", "land_record", "caste_certificate"} and not (fields.name or "").strip():
            return {"results": [_r("retake", J.t(L, "retake"))]}
        if fields.doc_type == "other" or not LOW_CONFIDENCE <= fields.confidence <= 1:
            return {"results": [_r("retake", J.t(L, "retake"))]}
        if review and not accepted and not sample and fields.doc_type in {"aadhaar", "pan_card", "land_record", "caste_certificate"}:
            if fields.confidence < 0.80 or not any(ch.isalpha() for ch in fields.name):
                return {"results": [_r("retake", J.t(L, "retake"))]}
            if fields.doc_type == "land_record":
                fields = reused or llm.complete_land(fields, ib.media, ib.mime or "image/jpeg")
                if fields.doc_type != "land_record" or not (fields.khata_no or fields.plot_no):
                    return {"results": [_r("retake", "Please show the owner name and Khata or Khasra / plot number clearly in one photo."
                                           if L == J.EN else "Naam aur Khata ya Khasra / plot number ek photo mein saaf dikhayein.")]}
            token = reviews.offer(c, fields, ib.media, ib.mime or "image/jpeg")
            doc = J.DOC_SHORT[L].get(fields.doc_type, J.doc_name(L, fields.doc_type))
            question = (f"I read {doc} • {fields.name}. Do the document type and full name match the photo? Check before saving."
                        if L == J.EN else f"Maine padha {doc} • {fields.name}. Kagaz aur poora naam photo se milte hain?")
            if fields.doc_type == "land_record":
                labels = [("Parent / spouse", "Pita / jeevansathi", fields.father_or_husband_name),
                          ("Village", "Gaon", fields.village), ("Khata", "Khata", fields.khata_no),
                          ("Khasra / plot", "Khasra / plot", fields.plot_no), ("Area", "Rakba", fields.area),
                          ("Land type", "Zameen ka prakar", fields.land_type)]
                missing = "not read" if L == J.EN else "padh nahi paaya"
                question += "".join(f"\n• {en if L == J.EN else hi} — {v or missing}" for en, hi, v in labels)
                question += ("\nCheck every value. This is a transcription only." if L == J.EN else
                             "\nSabhi jaankari jaanchein. Yeh sirf kagaz ki padhai hai.")
            return {"results": [_r("scan_review", question, [
                {"id": f"scan:yes:{token}", "title": "Yes, save" if L == J.EN else "Haan, rakhein"},
                {"id": f"scan:no:{token}", "title": "Retake" if L == J.EN else "Dobara photo"}], doc_type=fields.doc_type)]}
        check = None
        if fields.doc_type == "stage_photo":
            ctx = svc.photo_context(c.id)
            read_stage = fields.stage
            fields.stage = fields.stage or ctx["expected_stage"]  # stage not readable: count it for the stage due
            check = check_stage_photo(ib.media, read_stage=read_stage, expected_stage=ctx["expected_stage"],
                                      prior=ctx["prior"], site=ctx["site"], now=svc.clock())
        ext = {"image/webp": "webp", "image/png": "png"}.get(ib.mime, "jpg")
        name = f"{fields.doc_type}-{ib.msg_id}.{ext}"
        path = svc.files.put(c.id, name, ib.media, ib.mime or "image/jpeg")
        ch = svc.add_document(c.id, fields, path, check=check, expected_version=c.version if accepted else None)
        if check is not None and not check.accept:
            return {"results": [_r("photo_review", "📷 Photo mil gayi, dhanyavaad. Ek baat dekhni hogi:\n"
                                                    + "\n".join("• " + x for x in check.reasons_hi))]}
        c2 = case(state)
        out = [_r("document", J.t(L, "doc_got", doc=J.DOC_SHORT[L].get(fields.doc_type, J.doc_name(L, fields.doc_type)))
                  + (J.t(L, "doc_name", name=fields.name) if fields.name else "") + ".", doc_type=fields.doc_type)]
        if sample:
            text = ("Synthetic sample matched exactly. Live OCR was not used." if L == J.EN else
                    "Demo ka sample mila. Live OCR istemaal nahi hua.")
            out.insert(0, _r("sample_match", text))
            svc.log(c.id, "SAMPLE_MATCH", {"doc_type": sample.doc_type})
        if fields.doc_type == "stage_photo":
            return {"results": out}
        return {"results": out + (correction_needed(c2) or next_prompts(c2, set()))}

    def scheme(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        L = J.lang_of(c)
        chosen = (ib.button_id or "").split(":", 1)[1] if ib.kind == "button" else (u.scheme if u else None)
        if (ib.button_id or "").startswith("private:"):
            if svc.begin_private_build(c.id,int(chosen)):
                return {"results":[_r("private_start","Tracking started. Send a foundation photo." if L==J.EN else "Tracking shuru. Neev ki photo bhejein.")]}
            return {"results":[_r("error","Refresh My status to check your current plan.")]}
        if ib.kind != "button":
            if (ib.text or "").strip().lower() in {"self funded","self-funded","no scheme","no yojna selected","no yojana selected","bina yojana","बिना योजना"}:
                chosen="SELF"
            elif mention(ib.text or ""):
                chosen=mention(ib.text)[0]
        if not chosen:
            return {"results": qa_answer(c, ib.text or "")}
        if not eligible_choice(c.facts,chosen) or svc._status(c,"apply")==TaskStatus.DONE:
            return {"results": [_r("error", J.t(L, "not_available", s=chosen))] + next_prompts(c, set())}
        if (c.scheme_choice or chosen not in CORE) and c.facts_pending.get("_ask")!="scheme":
            return {"results":[_r("error","Choose from the current options.")]}
        svc.choose_scheme(c.id, chosen)
        svc.set_pending(c.id, _ask=None)
        change = [{"id":"qa:back","title":"Change scheme" if L==J.EN else "Yojana badlein"}]
        if chosen not in CORE:
            text = chosen_scheme_text(chosen, L == J.EN)
            return {"results":[_r("scheme_chosen",text,change,scheme_name=NAMES[chosen])] + next_prompts(case(state),set())}
        return {"results": [_r("scheme_chosen", J.t(L, "scheme_chosen", s=J.SCHEME_NAME.get(chosen, chosen)),change)]
                + next_prompts(case(state), set())}

    def qa_answer(c, question: str) -> list[dict]:
        """A doubt about the scheme or the process: answered from the cited official texts, never from memory."""
        L = J.lang_of(c)
        pend = c.facts_pending
        types={d.doc_type for d in c.documents}
        missing=[J.doc_name(L,d) for d in docs_required(c) if d not in types]
        info=dialogue.respond(c,svc,llm,question,L==J.EN,missing)
        if not (pend.get("_await") or pend.get("facts") or pend.get("_editing")):
            info["buttons"]=[{"id":"qa:continue","title":"Continue plan" if L==J.EN else "Aage badhein"}]
        return [info]

    def qa(state: TurnState):
        ib,c=state["inbound"],case(state)
        en=J.lang_of(c)==J.EN
        raw=(ib.text or "").strip()
        bid=ib.button_id or ""
        pend=c.facts_pending
        def reply(kind,text,buttons=None):
            return {"results":[_r(kind,text,buttons)]}
        def tr(a,b):
            return a if en else b
        def propose(kind,value,label):
            token=secrets.token_hex(6)
            svc.set_pending(c.id,_editing={"kind":kind,"value":value,"token":token,"version":c.version})
            return reply("edit_preview",label+tr("\nThis replaces pending answers and resets affected funding choices. Confirm?","\nPurane pending jawaab aur sambandhit paise ka plan reset hoga. Pushti karein?"),
                         [{"id":"qa:accept-"+token,"title":tr("Confirm change","Badlaav karein")},
                          {"id":"qa:cancel-"+token,"title":tr("Cancel","Radd karein")}])
        editing=pend.get("_editing") or {}
        change=dialogue.edit(raw,c)
        if bid=="qa:editplace":
            change=("place","")
        if bid=="qa:back":
            change=("switch",None)
        if bid=="qa:continue":
            if pend.get("facts") or pend.get("_await") or editing:
                return reply("resume",tr("Please use the pending confirmation above.","Upar ki pushti ka jawaab dein."))
            return {"results":next_prompts(c,set())}
        if editing.get("token") and not bid and raw.lower().strip(".! ") in {"yes","haan","ha","हाँ","confirm","yes confirm","no","cancel","nahi","नहीं"}:
            bid=("qa:cancel-" if raw.lower().strip(".! ") in {"no","cancel","nahi","नहीं"} else "qa:accept-")+editing["token"]
        if bid.startswith(("qa:accept-","qa:cancel-")):
            if editing.get("token")!=bid.split("-")[-1] or editing.get("version")!=c.version:
                if editing.get("version")!=c.version:
                    svc.set_pending(c.id,_editing=None)
                return reply("error",tr("That change expired. Ask again.","Purana badlaav expire hua. Phir poochhein."))
            if bid.startswith("qa:cancel-"):
                svc.set_pending(c.id,_editing=None)
                return reply("resume",tr("Original plan kept.","Purana plan rakha hai."))
            if svc._status(c,"apply")==TaskStatus.DONE:
                return reply("resume","Start a new family case for a different plan.")
            kind,value=editing["kind"],editing["value"]
            if kind=="switch" and not eligible_choice(c.facts,value):
                return reply("error",tr("This option is unavailable.","Yeh vikalp uplabdh nahi hai."))
            svc.set_pending(c.id,_editing=None,facts=None,_await=None,_ask=None,_checking=None)
            if kind=="place":
                reviews.discard(c.id)
                svc.update_facts(c.id,Facts(**value),"confirmed_move")
            else:
                svc.choose_scheme(c.id,value)
            return {"results":[_r("plan_changed",tr("Updated · ","Badlaav hua · ")+(value["build_location"] if kind=="place" else NAMES[value]))]+next_prompts(case(state),set())}
        if editing.get("kind")=="location_input" and raw.lower().strip() in {"cancel","stop","nahi","no"}:
            svc.set_pending(c.id,_editing=None)
            return reply("resume",tr("Original plan kept.","Purana plan rakha hai."))
        if editing.get("kind")=="location_input" and not change and not dialogue.intercept(raw,c) and raw:
            change=("place",raw)
        if change or bid=="qa:editmoney":
            if svc._status(c,"apply")==TaskStatus.DONE:
                return reply("resume",tr("This submitted case is locked. Use More options → New family case for another plan. You can still compare schemes here.","Jama case lock hai. Doosre plan ke liye More options → New family case chunein. Tulna yahin kar sakte hain."))
            if bid=="qa:editmoney":
                svc.set_pending(c.id,_redo_budget="savings_inr",facts=None,_await=None,_editing=None)
                return {"results":[ask(c,"savings_inr")]}
            kind,value=change
            if kind=="place":
                fields=fallbacks.answer_for("build_location",value) if value else {}
                if not fields.get("state"):
                    svc.set_pending(c.id,_editing={"kind":"location_input"})
                    return reply("location_input",tr("Enter the new village or town, district and state together.","Naya gaon ya shehar, zila aur rajya ek saath bataayein."))
                return propose("place",fields,tr("New location · ","Nayi jagah · ")+fields["build_location"]+
                               tr("\nRecheck schemes, land papers and cost for the new site.","\nNayi jagah ke liye yojana, zameen ke kagaz aur lagat dobara jaanchein."))
            if value:
                if not eligible_choice(c.facts,value):
                    return reply("error",tr("This route does not match the current location or known criteria. ","Maujooda jagah ya shartein match nahi karti. ")+CATALOG[value]["fit" if en else "hi"])
                if value==c.scheme_choice:
                    return reply("resume",NAMES[value]+tr(" is already selected."," pehle se chuni hai."))
                return propose("switch",value,tr("Switch to ","Nayi yojana ")+NAMES[value])
            if not all(getattr(c.facts,f) is not None for f in J.INTAKE) or pend.get("facts") or pend.get("_await"):
                choices=[r.scheme for r in svc.screening(c.id) if r.status!="LIKELY_EXCLUDED"]+list(local_options(c.facts))+["SELF"]
                return reply("scheme_options",tr("Type switch to followed by the scheme name. ","Switch to likhkar yojana ka naam dein. ")+" / ".join(NAMES[k] for k in choices))
            svc.set_pending(c.id,_editing=None)
            return {"results":scheme_recommendation(c,svc.screening(c.id))}
        if ib.button_id == "qa:options" and c.channel=="web" and c.facts_pending.get("_ask")=="scheme":
            return {"results":scheme_recommendation(c,svc.screening(c.id))}
        if ib.button_id == "qa:options":
            return {"results": directory(c,J.lang_of(c)) if c.facts_pending.get("_ask")=="scheme" else next_prompts(c,set())}
        if (ib.button_id or "").startswith("qa:compare:"):
            key=ib.button_id.split(":")[-1]
            if key in local_options(c.facts):
                other=c.scheme_choice if c.scheme_choice in CATALOG and c.scheme_choice!=key else "PMAY-G"
                return {"results":qa_answer(c, "compare "+NAMES[other]+" vs "+NAMES[key])}
            return {"results":[_r("error","Refresh the scheme options.")]}
        if ib.button_id == "qa:compare":
            return {"results":qa_answer(c,"compare")}
        shortcuts = {
            "qa:amount": ("How much money and who pays?", "Amount & payment", "Rakam aur kisht"),
            "qa:apply": ("Where to apply?", "Where to apply", "Kahan jaayein"),
            "qa:docs": ("Documents required?", "Documents", "Kagaz"),
        }
        if ib.button_id in shortcuts:
            return {"results":qa_answer(c,shortcuts[ib.button_id][0])}
        if ib.button_id == "qa:ask":
            L = J.lang_of(c)
            buttons = [{"id":key,"title":item[1 if L==J.EN else 2]} for key,item in shortcuts.items()]
            return {"results": [_r("ask_question", J.t(L, "ask_question"), buttons if c.scheme_choice in CATALOG else [])]}
        return {"results": qa_answer(c, ib.text or "")}

    def lang(state: TurnState):
        ib, c = state["inbound"], case(state)
        want = (ib.button_id or "lang:en").split(":")[1]
        svc.set_pending(c.id, _lang=want, _script=None)
        c = case(state)
        out = [_r("lang", J.t(want, "lang_set"))]
        if c.consent_at is None:
            svc.set_pending(c.id, _ask="consent")
            return {"results": out + [consent_reply(c)]}
        return {"results": out + next_prompts(c, set())}

    def cost(state: TurnState):
        ib, c, u = state["inbound"], case(state), state.get("understanding")
        if (ib.button_id or "").startswith("house:"):
            # Old clients may still send a fixed-price house shortcut.
            svc.set_pending(c.id, _stage="cost_asked")
            return {"results":next_prompts(case(state),set())}
        if ib.kind != "button" or (ib.button_id or "").startswith("cost:"):
            if ib.button_id and ib.button_id not in ("cost:start","cost:skip"):
                field=c.facts_pending.get("_ask")
                value=ib.button_id.split(":")[-1]
                direct=fallbacks.answer_for(field,value) if field in ("place_kind","floor_sqft") else {}
                if not direct or c.facts_pending.get("_stage")!="cost_asked":
                    return {"results":[_r("error","Use the latest estimate question. / Naya sawaal dekhein.")]}
                return {"results":store_facts(c,direct,"chat")}
            if ib.button_id == "cost:skip":
                return {"results": [_r("any_query", J.t(J.lang_of(c), "any_query"))]}
            stage = c.facts_pending.get("_stage")
            if stage != "cost_done" or ib.button_id == "cost:start":
                known=estimate_input.known_site(c.facts)
                if known and not c.facts.site_address and not c.facts_pending.get("facts"):
                    svc.update_facts(c.id,Facts.from_dict(known),"saved_location")
                svc.set_pending(c.id, _stage="cost_asked")
                return {"results": next_prompts(case(state), set())}
            return {"results": qa_answer(c, ib.text or "cost")}
        return {"results":next_prompts(c,set())}

    def funding(state: TurnState):
        ib, c = state["inbound"], case(state)
        if (ib.button_id or "").startswith("fund:"):
            key, _, version = ib.button_id.split(":", 1)[1].partition(":v")
            try:
                if (ib.channel == "web" or version) and version != str(c.version):
                    raise ValueError("Offer expired")
                if key == "terms":
                    offer = next((o for o in svc.funding_options(c.id) if o["key"] == "shg_loan"), None)
                    if not offer:
                        raise ValueError("Offer expired")
                    en = J.lang_of(c) == J.EN
                    loan = offer["loan_inr"]
                    from app.domain.cashflow import SHG_RATE_PER_YEAR
                    labels = []
                    rows = [("Choose a term for " if en else "Avadhi chunein ") + format_inr(loan) +
                            (" (demo, 12% flat annual rate)" if en else " (demo, 12% saalana flat byaaj)")]
                    for months in (6, 12):
                        interest = round(loan * SHG_RATE_PER_YEAR * months / 12)
                        emi = round((loan + interest) / months)
                        title = f"{months} " + ("months" if en else "mahine")
                        rows.append(f"{title} · EMI ~{format_inr(emi)} · " + ("total repayment " if en else "kul vaapsi ") + format_inr(loan + interest))
                        labels.append({"id": "fund:shg_loan" if months == 6 else "fund:shg_loan_12", "title": title})
                    rows.append(budget_note(c, loan))
                    return {"results": [_r("loan_terms", "\n".join(rows), labels)]}
                months = 12 if key == "shg_loan_12" else 6
                if months == 12:
                    key = "shg_loan"
                prior = svc.funding_state(c)
                ch = svc.choose_funding(c.id, key, months=months, expected_version=c.version)
            except ValueError:
                return {"results": [_r("need_cost", "This option is no longer available. Check the current plan." if J.lang_of(c) == J.EN
                                         else "Yeh raasta ab uplabdh nahi hai. Naya plan dekhein.")]
                        + next_prompts(c, set())}
            c2 = case(state)
            note = f"✅ Chuna: {FUND_BUTTON_TITLE.get(key, key)} (assumption)." + (f" {ch.diff_hi}" if ch.diff_hi else "")
            plan = svc.cash(c2)
            if plan and J.lang_of(c2) == J.EN:
                note = f"Revised plan · estimated gap {format_inr(plan.max_shortfall_inr)}."
                if plan.loan_inr and plan.pending_gap_inr is None:
                    note += f" SHG request {format_inr(plan.loan_inr)} · about {format_inr(plan.loan_emi_inr)}/month."
            if plan and plan.pending_gap_inr is not None:
                note = pending_money(plan, J.lang_of(c2))
            if key=="own_labour" and plan:
                from app.domain.cashflow import labour_saving
                saving = sum(labour_saving(st.cost_inr) for st in svc.cost(c2).stages)
                before = prior["pending_gap_inr"] if prior["pending_gap_inr"] is not None else prior["gap_inr"]
                after = plan.pending_gap_inr if plan.pending_gap_inr is not None else plan.max_shortfall_inr
                equation = f"{format_inr(before)} − {format_inr(before-after)} = {format_inr(after)}"
                if J.lang_of(c2)==J.EN:
                    note = f"Family labour · assumed 50% of labour at each stage.\nEstimated labour saving {format_inr(saving)}\nPrevious gap − reduction = remaining gap\n{equation}"
                    if saving != before-after:
                        note += "\nOnly savings up to the peak shortfall reduce that gap. Later savings reduce total cost."
                else:
                    note = f"Parivaar har stage ki aadhi mazdoori karega (andaaza).\nKul mazdoori ki bachat {format_inr(saving)}\nPehle ki kami − kami mein ghatav = baaki kami\n{equation}"
                    if saving != before-after:
                        note += "\nBaad ki bachat pehle ki kami nahi ghataati."
                if plan.pending_gap_inr is not None:
                    note += "\n" + pending_money(plan,J.lang_of(c2))
            if plan and plan.max_shortfall_inr:
                more = funding_options_reply(c2)
                return {"results": [_r("funding_chosen", note)] + ([more] if more else next_prompts(c2, set()))}
            return {"results": [_r("funding_chosen", note)] + next_prompts(c2, set())}
        try:
            plan = svc.plan_funding(c.id)
        except ValueError as exc:
            msg = ("Pehle yojana chunein (PMAY-G ya Abua Awas) — kisht usi ke hisaab se aati hai, tab paise ka plan banega."
                   if "scheme" in str(exc) else "Pehle bataayein kaisa ghar banana hai, tab paise ka plan banega.")
            return {"results": [_r("need_cost", msg)] + next_prompts(c, set())}
        c2 = case(state)
        lines = ["💰 Har stage par paise (yojana kisht = assumption):"]
        for row in plan.rows:
            mark = "⚠️" if row.shortfall_inr else "✅"
            lines.append(f"{mark} Stage {row.stage}: kharcha {format_inr(row.cost_inr)}, aaya {format_inr(row.inflow_inr)}, "
                         f"bacha {format_inr(row.balance_inr)}")
        if plan.max_shortfall_stage:
            lines.append(f"Sabse bada gap: *{format_inr(plan.max_shortfall_inr)}* stage {plan.max_shortfall_stage} par. "
                         + gap_note(plan))
            rows = [asdict(r) for r in plan.rows]
            return {"results": [_r("funding", "\n".join(lines), max_gap_inr=plan.max_shortfall_inr, rows=rows,
                                   stage=plan.max_shortfall_stage, first_stage=plan.first_shortfall_stage, note=gap_note(plan)),
                                ] + [x for x in [funding_options_reply(c2)] if x]}
        if plan.pending_gap_inr is not None:
            return {"results": [_r("loan_pending", pending_money(plan, J.lang_of(c2)))] + next_prompts(c2, set())}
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
            if ai_yes and (not word_yes or ib.kind == "audio"):
                L = J.lang_of(c)
                return {"results": [approval_request(c, J.t(L, "appr_typed", yes=J.ACTION_YES[L].get(action, "Yes")),
                                                     action)]}
            verb = "approve" if ai_yes else "reject"
        done_now = c.version in svc.done_versions(c.id, action) if action in REPEATABLE else bool(
            svc.done_versions(c.id, action))
        if done_now:
            svc.set_pending(c.id, _await=None)
            return {"results": [_r("already_done", J.t(J.lang_of(c), "already_done"))]}
        if verb == "reject":
            svc.set_pending(c.id, _await=None)
            return {"results": [_r("rejected", J.t(J.lang_of(c), "rejected"))]}
        if action not in ACTION_TITLES_HI:
            return {"results": next_prompts(c, set())}
        if action == APPLY and not svc._apply_ready(c):
            svc.set_pending(c.id, _await=None)
            lang = J.lang_of(c)
            changed = ("Your case has changed. " if lang == J.EN else "Case badla hai. ") if version != c.version else ""
            return {"results": [_r("not_ready", changed + J.t(lang, "not_ready") + " " + svc.passport(c.id).next_step_hi)]
                    + next_prompts(c, set())}
        if version != c.version:
            return {"results": [approval_request(c, J.t(J.lang_of(c), "appr_changed"), action)]}
        try:
            svc.approve(c.id, action, "family")
            receipt = svc.execute(c.id, action)
        except NotReady:
            return {"results": [_r("not_ready", J.t(J.lang_of(c), "not_ready"))] + next_prompts(case(state), set())}
        except (StaleApproval, AlreadyExecuted):
            return {"results": [approval_request(case(state), J.t(J.lang_of(c), "appr_changed"), action)]}
        svc.set_pending(c.id, _await=None)
        L = J.lang_of(c)
        text = (f"🧾 {J.ACTION_DONE[L].get(action, action)}.\nReference: {receipt.reference}\n*{receipt.label}*\n"
                + J.RECEIPT_NOTE[L].get(action, ""))
        if action == REVIEW:
            text = (("Eligibility review requested. No application submitted." if L == J.EN else "Paatrata ki jaanch maangi. Aavedan jama nahi hua.")
                    + f"\nReference: {receipt.reference}\n{receipt.label}")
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
                          max_gap_inr=plan.max_shortfall_inr, stage=plan.max_shortfall_stage, note=gap_note(plan)))
            if plan.max_shortfall_stage:
                out += [x for x in [funding_options_reply(c2)] if x]
        return {"results": out}

    def status(state: TurnState):
        if state["inbound"].button_id == "status:checks":
            svc.set_pending(state["case_id"], _checking=True, _await=None)
        p = svc.passport(state["case_id"])
        L = J.lang_of(case(state))
        text = render_whatsapp(p) if L == J.HI else render_whatsapp_en(p)
        card=_r("passport", text, passport=json.loads(dumps(asdict(p))), tts_hi=render_tts_hi(p))
        pending=case(state).facts_pending
        if state["inbound"].button_id!="status:checks" and (pending.get("_ask") in J.INTAKE+J.COST_FIELDS or pending.get("facts")):
            return {"results":[card]}
        return {"results":[card]+next_prompts(case(state), {"blocker", "scheme_shown"})}

    def help_(state: TurnState):
        c = case(state)
        ib = state["inbound"]
        L = J.lang_of(c)
        if ib.kind == "button" and not valid_button(ib.button_id):
            return {"results": [_r("unknown_button", J.t(L, "unknown_button"))] + next_prompts(c, set())}
        nxt = next_prompts(c, set())
        if nxt and nxt[0]["kind"] in ("blocker", "ask_document", "question"):
            return {"results": nxt}  # the step that waits is the answer: no long introduction in between
        return {"results": [_r("help", J.t(L, "help"))] + nxt}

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
        if state.get("voice_reason") == "preview":
            return {"results": [_r("voice_preview", "Check the words below. Edit and send to continue."
                                   if J.lang_of(case(state)) == J.EN else "Neeche likhe shabd jaanch kar bhejein.")]}
        texts = VOICE_HI if J.lang_of(case(state)) == J.HI else VOICE_EN
        if state.get("route") == "voice_off":
            return {"results": [_r("voice_off", texts["mock"])]}
        reason = state.get("voice_reason", "service")
        return {"results": [_r("voice_failed", texts.get(reason, texts["service"]),
                                   voice_reason=reason if reason in texts else "service")]}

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
                reply["buttons"] = [
                    dict(b, id=f"{b['id']}:v{c.version}") if b["id"].startswith("fund:") else b
                    for b in res["buttons"]]
            data = {k: v for k, v in res.items() if k not in ("kind", "draft_hi", "polish", "buttons")}
            if data:
                reply["data"] = data
            replies.append(reply)
        if deva:
            replies = _apply_script(llm, replies)
        inbound = state["inbound"]
        if replies and inbound.kind == "audio" and c.consent_at and inbound.text and inbound.channel == "web":
            replies[0].setdefault("data", {})["heard"] = inbound.text[:500]
            if inbound.hindi_alternative and inbound.preview_voice:
                from app.voice.review import location_hint, village_readings
                replies[0]["data"]["location_hint"] = location_hint(inbound.text, inbound.hindi_alternative)
                replies[0]["data"]["hindi_alternative"] = inbound.hindi_alternative[:500]
                replies[0]["data"]["villages"] = village_readings(inbound.text[:500], inbound.hindi_alternative[:500])
        from app.voice.readout import spoken_turn
        from app.voice.money import verbalize_rupees
        hi = J.lang_of(c)==J.HI
        spoken = verbalize_rupees(spoken_turn(replies, hi), hi) if inbound.channel=="web" else ""
        if spoken and replies:
            replies[0]["readout"] = spoken
            replies[0]["readout_lang"] = "hi" if hi else "en"
        speak_reply = (inbound.kind == "audio" and not inbound.preview_voice) or (
            inbound.reviewed_voice and c.consent_at and not any(r["kind"] == "erased" for r in replies))
        if tts and speak_reply and replies:
            try:
                content = spoken or " ".join(r["text"] for r in replies)
                url = None if spoken and len(content)>900 else tts(c.id, content[:900])
                if url:
                    replies.append({"type": "audio", "url": url, "kind": "voice_reply"})
            except Exception as exc:  # voice out is a nice-to-have; text already answers
                log.warning("tts failed: %s", type(exc).__name__)
        return {"replies": replies}

    g = StateGraph(TurnState)
    agents = {"consent": consent, "confirm": confirm, "facts": facts, "document": document, "scheme": scheme,
              "cost": cost, "funding": funding, "approval": approval, "status": status, "help": help_, "progress": progress,
              "voice_off": voice_issue, "voice_failed": voice_issue, "script": script, "erase": erase,
              "qa": qa, "lang": lang}
    for name, fn in [("load_case", load_case), ("understand", understand), ("route", route),
                     ("recover", recover), ("passport", passport), ("respond", respond)]:
        g.add_node(name, fn)
    for name, fn in agents.items():
        if name != "voice_failed":
            g.add_node(name, fn)
    g.set_entry_point("load_case")
    g.add_edge("load_case", "understand")
    g.add_edge("understand", "route")
    g.add_conditional_edges("route", lambda s: "voice_off" if s.get("route") in ("voice_off", "voice_failed", "voice_preview") else s["route"],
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
