"""Deterministic understanding used when Gemini is unavailable. Keeps every turn working."""
from __future__ import annotations

import re

from app.domain.amounts import parse_inr
from app.domain.models import Facts

_YES = {"haan", "haa", "ha", "han", "ji", "yes", "ok", "theek", "thik", "हाँ", "हां", "जी", "ठीक", "sahi", "सही"}
_NO = {"nahi", "nahin", "na", "no", "नहीं", "नही", "galat", "गलत"}
_KEYWORDS = [
    ("ASK_STATUS", ["status", "sthiti", "passport", "kahan tak", "kab tak", "स्थिति", "कहाँ तक", "mera ghar kab"]),
    ("ASK_SCHEME", ["yojana", "scheme", "pmay", "awas", "आवास", "योजना", "sarkari madad"]),
    ("ASK_COST", ["kharcha", "kitna lagega", "cost", "lagat", "खर्च", "लागत"]),
    ("ASK_FUNDING", ["loan", "kisht", "paise kam", "gap", "कर्ज", "किस्त", "funding"]),
    ("SEND_DOCUMENT", ["document", "kagaz", "aadhaar", "aadhar", "कागज", "दस्तावेज"]),
    ("ASK_HELP", ["madad", "help", "kya kar sakte", "मदद"]),
    ("GREETING", ["namaste", "namaskar", "hello", "hi ", "नमस्ते", "pranam"]),
]
_NUMWORDS = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "एक": 1, "दो": 2, "तीन": 3, "चार": 4}


def _first_amount(t: str) -> int | None:
    """First rupee-sized amount (>= ₹100) anywhere in the text, skipping small numbers like acres."""
    words = t.split()
    for i in range(len(words)):
        amt = parse_inr(" ".join(words[i:]))
        if amt and amt >= 100:
            return amt
    return None


def _num(tok: str) -> int | None:
    return int(tok) if tok.isdigit() else _NUMWORDS.get(tok)


def understand(text: str):
    from app.ai.llm import Intent, Understanding
    t = (text or "").strip().lower()
    words = set(re.findall(r"[\wऀ-ॿ]+", t))
    facts = Facts()
    house_type, floors, scheme = None, None, None

    m = re.search(r"(\d+(?:\.\d+)?)\s*(acre|एकड़|ekad|ekar)", t)
    if m:
        acres = float(m.group(1))
        if any(w in t for w in ("asinchit", "barani", "unirrigated", "असिंचित")):
            facts.land_acres_unirrigated = acres
        elif any(w in t for w in ("sinchit", "irrigated", "सिंचित")):
            facts.land_acres_irrigated = acres
        else:
            facts.land_acres_unirrigated = acres
    if any(w in t for w in ("bachat", "paas", "jama", "savings", "बचत", "पास")):
        facts.savings_inr = _first_amount(t)
    if any(w in t for w in ("kachcha", "kachha", "कच्चा")):
        facts.house_condition = "kutcha"

    m = re.search(r"(\d|ek|do|teen|char|chaar|एक|दो|तीन|चार)\s*(manzil|manjil|floor|मंजिल|मंज़िल)", t)
    if m:
        floors = _num(m.group(1))
        house_type = "multi_floor" if floors and floors > 1 else "2_room_basic"
    elif re.search(r"(2|do|दो)\s*(kamre|kamra|room|कमरे)", t):
        house_type = "2_room_basic"
    elif re.search(r"(3|teen|तीन)\s*(kamre|room|कमरे)", t) or "abua" in t:
        house_type = "aay_3_room_kitchen"
    if "abua" in t or "अबुआ" in t:
        scheme = "AAY"
    elif "pmay" in t or "pradhan mantri" in t:
        scheme = "PMAY-G"

    if any(v is not None for v in facts.to_dict().values()):
        intent = Intent.GIVE_FACTS
    elif house_type:
        intent = Intent.CHOOSE_HOUSE
    elif words & _NO:
        intent = Intent.APPROVE_NO
    elif words & _YES:
        intent = Intent.APPROVE_YES
    else:
        intent = Intent.OTHER
        for name, keys in _KEYWORDS:
            if any(k in t for k in keys):
                intent = Intent[name]
                break
    if scheme and intent in (Intent.OTHER, Intent.ASK_SCHEME) and any(w in t for w in ("chun", "wali", "chahiye", "lena")):
        intent = Intent.CHOOSE_SCHEME
    return Understanding(intent=intent, facts=facts, scheme=scheme, house_type=house_type, floors=floors,
                         amounts={}, language="hi", confidence=0.5, fallback=True)
