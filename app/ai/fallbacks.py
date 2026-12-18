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


def _state_in(t: str) -> str | None:
    """A state name written anywhere in the text (English or Hindi), as its two-letter code."""
    from app.domain.states import STATE_CODES
    for name, code in STATE_CODES.items():
        if len(name) > 2 and re.search(rf"(?<![\wऀ-ॿ]){re.escape(name)}(?![\wऀ-ॿ])", t):
            return code
    return None


_NUM_RE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)(?![\d.])")
_NOT_ROOMS = ("manzil", "manjil", "floor", "मंजिल", "मंज़िल", "acre", "एकड़", "bachat", "hazaar", "hazar", "lakh",
              "₹", "rs", "rupa", "रुपय", "हज़ार", "हजार", "लाख")
_ROOM_WORDS = ("kamr", "room", "कमर", "कमरा")


def _small_number(t: str) -> float | None:
    m = _NUM_RE.search(t)
    if m:
        return float(m.group(1))
    for w in re.findall(r"[\wऀ-ॿ]+", t):
        if w in _NUMWORDS:
            return float(_NUMWORDS[w])
    return None


def _has_command(t: str) -> bool:
    """A command word ("status", "madad", "kharcha"...) as a whole word: "hi" inside "Ranchi" is not a greeting."""
    for _, keys in _KEYWORDS:
        for k in keys:
            if k in ("awas", "आवास"):
                continue
            if _kw(k, t):
                return True
    return False


def _kw(k: str, t: str) -> bool:
    """Short keywords ("hi") must be whole words — "hi" inside "Ranchi" is not a greeting; longer ones may be stems."""
    k = k.strip()
    if len(k) <= 3:
        return bool(re.search(rf"(?<![\wऀ-ॿ]){re.escape(k)}(?![\wऀ-ॿ])", t))
    return k in t


def answer_for(asked: str | None, text: str | None) -> dict:
    """The answer to the open-ended question GharSetu just asked, read without the AI.

    "2 kamre" after "Abhi ghar mein kitne kamre hain?" is the number of rooms today, not a request for a 2-room
    house; a bare "1" after the land question is one acre. Returns {} when the text does not look like an answer.
    """
    raw = " ".join((text or "").strip().split())
    t = raw.lower()
    if not asked or not t or len(t) > 200:
        return {}
    words = re.findall(r"[\wऀ-ॿ]+", t)
    commands = _has_command(t)
    if asked in ("build_location", "site_address"):
        if commands or set(words) <= (_YES | _NO) or not re.search(r"[a-zऀ-ॿ]", t):
            return {}
        if re.search(r"\d", t) and any(w in t for w in ("acre", "एकड़", "bachat", "saving", "hazaar", "hazar", "lakh", "₹",
                                                          "rs ", "rupee", "kamr", "room", "income", "salary", "floor")):
            return {}  # land size, money or rooms: an answer to something else, not a place
        place = re.sub(r"^(i want to build (a |my )?(house|home) (in|at)|i live in|in|at|mujhe|mera ghar)\s+", "",
                       raw, flags=re.I).strip(" .") or raw
        from app.domain.places import place_text
        out = {asked: place_text(place)[:120]}
        code = _state_in(t)
        if code and asked == "build_location":
            out["state"] = code
        pin = re.search(r"(?<!\d)([1-9]\d{5})(?!\d)", t)
        if pin and asked == "site_address":
            out["pincode"] = pin.group(1)
        return out
    if asked in ("household_income_month_inr", "savings_inr", "investable_inr"):
        if re.search(r"\b(nothing|none|zero|kuch nahi|kuchh nahi|nahi hai)\b", t) or t.strip() == "0":
            return {asked: 0}
        amt = parse_inr(raw) or _first_amount(t)
        if amt is None:
            m = re.search(r"(?<![\d.])(\d[\d,]*)(?![\d.])", t)
            amt = int(m.group(1).replace(",", "")) if m else None
        return {asked: int(amt)} if amt is not None and 0 <= amt <= 10**8 else {}
    if asked == "place_kind":
        for kind, names in (("village", ("village","gaon","gaav","gram","rural","गाँव","गांव","ग्राम")),
                            ("town", ("town","small town","kasba","kasbe","कस्बा","कस्बे")),
                            ("city", ("city","shehar","shahar","shahr","शहर","metro"))):
            if t.strip(".! ") in names:
                return {asked: kind}
        return {}
    if asked == "floor_sqft":
        m = re.fullmatch(r"([1-9]\d{2,4}|[1-9]\d?,\d{3})\s*(?:sq\.?\s*ft\.?|square feet|sqft|ft²|वर्ग फुट)?", t)
        if m and 100 <= (area := int(m[1].replace(",", ""))) <= 10000:
            return {asked:area}
        return {}
    if asked == "pincode":
        m = re.search(r"(?<!\d)([1-9]\d{5})(?!\d)", t.replace(" ", ""))
        return {"pincode": m.group(1)} if m else {}
    if asked == "desired_floors":
        if re.search(r"\b(g\s*\+\s*(\d))\b", t):
            floors = int(re.search(r"g\s*\+\s*(\d)", t).group(1)) + 1
            return {"desired_floors": floors} if floors <= 5 else {}
        if "ground" in t and not re.search(r"\d", t):
            return {"desired_floors": 1}
        n = _small_number(t)
        return {"desired_floors": int(n)} if n is not None and n == int(n) and 1 <= n <= 5 else {}
    if asked == "state":
        code = _state_in(t)
        if code:
            return {"state": code}
        # "status", "madad", "kharcha"... (the location check above already returned)
        if 1 <= len(words) <= 3 and not re.search(r"\d", t) and not (set(words) & (_YES | _NO)) and not commands:
            return {"state": t.title()}
        return {}
    if asked == "rooms":
        if any(w in t for w in _NOT_ROOMS):
            return {}
        n = _small_number(t)
        if n is not None and n == int(n) and 0 <= n <= 20 and (len(words) <= 3 or any(w in t for w in _ROOM_WORDS)):
            return {"rooms": int(n)}
        return {}
    if asked == "house_condition":
        if any(w in t for w in ("kachcha", "kachha", "kacha", "कच्चा", "kutcha", "mitti", "मिट्टी", "jhopdi", "झोपड़ी")):
            return {"house_condition": "kutcha"}
        pakka = any(w in t for w in ("pakk", "pucca", "पक्क"))
        if pakka and any(w in t for w in ("chhat", "chat", "roof", "छत")):
            return {"house_condition": "pucca_roof"}
        if pakka and any(w in t for w in ("deewar", "diwar", "wall", "दीवार")):
            return {"house_condition": "pucca_wall"}
        if pakka:
            return {"house_condition": "pucca"}
        return {}
    if asked in ("land_acres_irrigated", "land_acres_unirrigated"):
        if any(w in t for w in ("bachat", "hazaar", "hazar", "lakh", "₹", "kamr", "room")):
            return {}
        n = _small_number(t)
        if n is not None and 0 <= n <= 100 and len(words) <= 4:
            return {asked: n}
    return {}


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
    facts.state = _state_in(t)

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
            if any(_kw(k, t) for k in keys):
                intent = Intent[name]
                break
    if scheme and intent in (Intent.OTHER, Intent.ASK_SCHEME) and any(w in t for w in ("chun", "wali", "chahiye", "lena")):
        intent = Intent.CHOOSE_SCHEME
    return Understanding(intent=intent, facts=facts, scheme=scheme, house_type=house_type, floors=floors,
                         amounts={}, language="hi", confidence=0.5, fallback=True)


def labelled_intake(text: str | None) -> dict:
    """Extract explicit labels independently so the first number cannot fill every field."""
    raw = (text or "").strip()
    if not raw or len(raw) > 2000 or "?" in raw or re.search(r"\b(annual|annually|yearly|per year|per day|weekly)\b", raw, re.I):
        return {}
    result = {}
    labels = {
        "household_income_month_inr": r"(?:family |household |monthly )?(?:earns?|income|salary|kamai|aamdani)",
        "savings_inr": r"(?:saved|savings|bachat)",
        "investable_inr": r"(?:can invest|investable|investment|invest|nivesh|laga sakte hain)",
        "monthly_expenses_inr": r"(?:monthly expenses|expenses|mahine ka kharcha)",
    }
    number = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*)(?!\d|\.\d|,\d)(?!\s*(?:lakh|lac|k\b|thousand|hazar|crore))"
    for field, label in labels.items():
        m = re.search(r"\b" + label + r"\b\s*(?:(?:of|is|are|:|=)\s*)?" + number, raw, re.I)
        if not m and field == "savings_inr":
            m = re.search(number + r"\s+in savings\b", raw, re.I)
        if m:
            digits = m[1].replace(",", "")
            if len(digits) > 9:
                continue
            value = int(digits)
            if value <= 10**8:
                result[field] = value
    place = re.search(r"\b(?:from|build in|location is|location:|change location to)\s+([^.!?\n]{2,120})", raw, re.I)
    if not place and re.fullmatch(r"[^0-9?!₹]{2,60},\s*[^0-9?!₹]{2,40},\s*[^0-9?!₹]{2,25}", raw) and _state_in(raw.lower()):
        result.update(answer_for("build_location", raw))
    if place:
        parts = answer_for("build_location", place[1])
        if parts.get("state") or "," in place[1]:
            result.update(parts)
    return result
