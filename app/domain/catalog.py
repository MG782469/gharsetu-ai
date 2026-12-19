"""Housing programme directory. Discovery entries do not imply sanction or cash."""
import json
from pathlib import Path
import re

CATALOG = json.loads((Path(__file__).resolve().parents[2] / "data/housing.json").read_text("utf-8"))
CORE = {"PMAY-G", "AAY"}
NAMES = {key: item["name"] for key, item in CATALOG.items()} | {"SELF": "No scheme"}
HILLS = set("AR AS HP MN ML MZ NL SK TR UK".split())


def area(f):
    """Only explicit cues. An unrecognised town or a PIN alone proves nothing."""
    s=(f.build_location or "").lower()
    rural=bool(re.search(r"\b(?:village|rural|gaon|gram)\b|गाँव|गांव|ग्रामीण",s))
    urban=bool(re.search(r"\b(?:urban|city|municipality|shehar)\b|शहरी|नगर निगम",s))
    return None if rural==urban else ("rural" if rural else "urban")


def local_options(f):
    from app.domain.states import state_code
    code = state_code(f.state)
    location = area(f)
    annual = (f.household_income_month_inr or 0) * 12
    permanent = (f.house_condition or "").startswith("pucca")
    for key, item in CATALOG.items():
        if key in CORE or item["state"] not in ("IN", code):
            continue
        if location=="rural" and item["kind"]=="urban":
            continue
        if location=="urban" and (item["kind"]=="rural" or key=="JANMAN"):
            continue
        if permanent and key in ("JANMAN", "BLC", "S-UK", "S-TS"):
            continue
        if key=="JANMAN" and f.govt_employee_in_family:
            continue
        if key == "S-AR" and f.govt_employee_in_family is False:
            continue
        if key in ("S-UK", "S-MH") and f.prior_housing_benefit:
            continue
        if annual > {"BLC": 300000, "S-MH": 300000, "S-UK": 48000, "S-GJ": 600000}.get(key, float("inf")):
            continue
        yield key


def eligible_choice(f, key):
    from app.domain.rules.engine import screen_all
    if key in CORE:
        return any(r.scheme == key and r.status != "LIKELY_EXCLUDED" for r in screen_all(f))
    return key == "SELF" or key in local_options(f)


def selected_results(c, results):
    from app.domain.rules.engine import ScreeningResult
    key = c.scheme_choice
    if key in CATALOG and key not in CORE:
        d = CATALOG[key]
        return [ScreeningResult(d["name"], "UNVERIFIED", [], ["local eligibility and current intake"],
                                0, "No confirmed subsidy", d["source"], d["office"])]
    return [] if key == "SELF" else results


def mention(text):
    q = re.sub("[‐‑–—]", "-", text.lower())
    aliases = {"S-TS":r"\bindiramma\b|इंदिरम्मा|इन्दिरम्मा", "PMAY-G":r"\bpmay[\s-]*(?:g|gramin)\b|पीएमएवाई ग्रामीण",
               "AAY":r"\babua\b|^aay$|\baay (?:yojana|scheme)|अबुआ", "BLC":r"\bpmay[- ]?u(?:rban)?\b|\bblc\b|शहरी आवास",
               "JANMAN":r"jan[- ]?man|जन[- ]?मन"}
    aliases.update({"S-AS":r"\bmmay[ -]?g\b", "S-HR":r"\bmmgay\b", "S-KA":r"\bbasava vasath?i",
                    "S-KL":r"\blife mission\b","S-MH":r"\bramai\b|रमाई","S-OD":r"antyodaya (?:gruha|griha)",
                    "S-WB":r"banglar bari","S-ML":r"\bcmhap\b","S-UP":r"mukhyamantri awas yojana (?:gramin )?(?:up|uttar pradesh)"})
    normalize=lambda value: re.sub(r"[^a-z0-9ऀ-ॿ]+"," ",value.lower().replace("awaas","awas").replace("yojna","yojana")).strip()
    normalized=" "+normalize(q)+" "
    # The Himachal name is a prefix of the longer Assam title.
    hits=[k for k,d in CATALOG.items() if " "+normalize(d["name"])+" " in normalized or
          (k in aliases and re.search(aliases[k],q))]
    if "S-AS" in hits and "S-HP" in hits and " mukhya mantri awas yojana " not in normalized.replace(" mukhya mantri awas yojana gramin "," "):
        hits.remove("S-HP")
    return hits


def housing_cards(facts, results, en=True):
    """Show the full local directory. Selection still uses the case screening rules."""
    from app.domain.states import state_code
    state = state_code(facts.state)
    screened = {r.scheme: r for r in results}
    available = set(local_options(facts))
    cards = []
    for key in ("PMAY-G", "JANMAN", "BLC", *(k for k,d in CATALOG.items() if d["state"] == state and state != "IN")):
        d = CATALOG[key]
        result = screened.get(key)
        selectable = result.status != "LIKELY_EXCLUDED" if result else key in available
        reason = d["fit" if en else "hi"]
        benefit = d["benefit" if en else "hiBenefit"]
        if not selectable:
            if result and result.hits:
                reason = " · ".join((h.text_en if en else h.text_hi) for h in result.hits[:2])
            elif key == "BLC" and area(facts) == "rural":
                reason = "Urban housing only. Your location is rural." if en else "Sirf shahri ghar ke liye. Aapki jagah gaon hai."
            elif area(facts) == "urban" and (d["kind"] == "rural" or key == "JANMAN"):
                reason = "Rural housing only. Your location is urban." if en else "Gramin ghar ke liye. Aapki jagah shehar hai."
            elif key in ("JANMAN","BLC","S-UK","S-TS") and (facts.house_condition or "").startswith("pucca"):
                reason = "You reported a pucca home." if en else "Aapne pakka ghar bataya hai."
            elif key in ("S-UK","S-MH") and facts.prior_housing_benefit:
                reason = "You reported previous housing assistance." if en else "Aapne pehle ghar ki madad li hai."
            elif key=="JANMAN" and facts.govt_employee_in_family:
                reason="Government employee in household" if en else "Parivaar mein sarkari karmchari hai"
            elif key == "S-AR":
                reason = "No government employee in the household." if en else "Parivaar mein sarkari karmchari nahi hai."
            else:
                reason = ("Estimated annual income exceeds the screening limit. " if en else
                          "Saalana aay ka andaaza seema se zyada hai. ") + reason
        if not selectable:
            status = "Does not match" if en else "Mel nahi khata"
        elif d["kind"] == "legacy":
            status = "Past listing · confirm intake" if en else "Purani yojana · pehle jaanchein"
        elif not result:
            status = "Explore only · ₹0 budgeted" if en else "Jaanch karein · budget mein ₹0"
        elif result.status == "POTENTIAL_MATCH":
            status = "Possible match" if en else "Mel ho sakta hai"
        else:
            status = "Checks pending" if en else "Jaanch baaki hai"
        cards.append(dict(key=key, name=d["name"], region=("Central" if en else "Kendra") if d["state"]=="IN" else d["region"],
                          status=status, selectable=selectable, fit=reason, benefit=benefit, office=d["office"], source=d["source"]))
    return sorted(cards, key=lambda item: not item["selectable"])
