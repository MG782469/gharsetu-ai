"""Deterministic scheme screening. Outputs are advisory: POTENTIAL_MATCH / UNVERIFIED / LIKELY_EXCLUDED."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.domain.models import Facts
from app.domain.states import state_code

AUTHORITY_NOTE = "Gram Sabha / official verification final hai."
CROSS_SCHEME_NOTE_HI = (
    "Ek parivaar ko ek hi awas yojana ka laabh milta hai. PMAY-G aur Abua Awas mein se kaunsi chunni hai, "
    "yeh faisla aapka hai — GharSetu sirf dono ka farq samjhata hai."
)


@dataclass
class Rule:
    id: str
    text_hi: str
    text_en: str
    field: str
    test: Callable[[Any], bool]  # True = this rule excludes the household
    source_url: str


@dataclass
class RuleSet:
    scheme: str
    jurisdiction: str
    fy_from: str
    fy_to: str
    source_title: str
    source_url: str
    retrieved_on: str
    assistance_inr: int
    assistance_label: str
    exclusions: list[Rule]
    deprivation: list[Rule]
    unverified_fields: list[str] = field(default_factory=list)
    name_hi: str = ""
    extra_benefit_hi: str = ""
    required_documents: list[str] = field(default_factory=list)
    apply_where_hi: str = ""


@dataclass
class RuleHit:
    rule_id: str
    text_hi: str
    source_url: str
    text_en: str = ""


@dataclass
class ScreeningResult:
    scheme: str
    status: str
    hits: list[RuleHit]
    unknown_fields: list[str]
    assistance_inr: int
    assistance_label: str
    citation: str
    authority_note: str
    unverified_items: list[str] = field(default_factory=list)


def screen(facts: Facts, ruleset: RuleSet) -> ScreeningResult:
    hits: list[RuleHit] = []
    unknown: list[str] = []
    for rule in ruleset.deprivation + ruleset.exclusions:
        value = getattr(facts, rule.field)
        if value is None:
            if rule.field not in unknown:
                unknown.append(rule.field)
            continue
        if rule.test(value):
            hits.append(RuleHit(rule.id, rule.text_hi, rule.source_url, rule.text_en))
    status = "LIKELY_EXCLUDED" if hits else ("UNVERIFIED" if unknown else "POTENTIAL_MATCH")
    citation = f"{ruleset.source_title} ({ruleset.fy_from} se {ruleset.fy_to}) — {ruleset.source_url}, dekha {ruleset.retrieved_on}"
    return ScreeningResult(ruleset.scheme, status, hits, unknown, ruleset.assistance_inr, ruleset.assistance_label,
                           citation, AUTHORITY_NOTE, list(ruleset.unverified_fields))


def _load() -> dict[str, RuleSet]:
    from app.domain.rules.aay_jh import AAY
    from app.domain.rules.pmayg_2024 import PMAYG
    return {"PMAY-G": PMAYG, "AAY": AAY}


RULESETS: dict[str, RuleSet] = _load()


def screen_all(facts: Facts) -> list[ScreeningResult]:
    results = [screen(facts, RULESETS["PMAY-G"])]
    from app.domain.catalog import HILLS, area
    if area(facts)=="urban":
        results[0].hits.append(RuleHit("urban","PMAY-G gramin ghar ke liye hai",RULESETS["PMAY-G"].source_url,
                                      "You specified an urban location. PMAY-G is for rural housing."))
        results[0].status="LIKELY_EXCLUDED"
    if state_code(facts.state) in HILLS:
        results[0].assistance_inr = 130000
        results[0].assistance_label = "regional estimate, confirm locally"
    if state_code(facts.state) == "JH":
        results.append(screen(facts, RULESETS["AAY"]))
    return results
