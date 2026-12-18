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
    q = text.lower()
    aliases = {"PMAY-G":r"\bpmay[\s-]*(?:g|gramin)\b|पीएमएवाई ग्रामीण",
               "AAY":r"\babua\b|^aay$|\baay (?:yojana|scheme)|अबुआ", "BLC":r"\bpmay[- ]?u(?:rban)?\b|\bblc\b|शहरी आवास",
               "JANMAN":r"jan[- ]?man|जनमन"}
    return [k for k,d in CATALOG.items() if d["name"].lower() in q or
            (k in aliases and re.search(aliases[k],q))]
