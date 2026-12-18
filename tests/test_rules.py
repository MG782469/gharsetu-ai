import pytest

from app.domain.rules.engine import CROSS_SCHEME_NOTE_HI, RULESETS, screen, screen_all
from tests.fixtures_facts import ramesh

FORBIDDEN = ["eligible", "sanctioned", "approved for scheme", "पात्र हैं", "स्वीकृत"]
PMAY = RULESETS["PMAY-G"]
AAY = RULESETS["AAY"]


def test_ramesh_potential_match_pmayg():
    r = screen(ramesh(), PMAY)
    assert r.status == "POTENTIAL_MATCH"
    assert r.assistance_inr == 120000 and r.assistance_label == "official"
    assert r.hits == [] and r.unknown_fields == []
    assert r.authority_note == "Gram Sabha / official verification final hai."
    assert "pib.gov.in" in r.citation


@pytest.mark.parametrize("field,value,rule_id", [
    ("has_motor_vehicle", True, "motor_vehicle"),
    ("has_mech_farm_equipment", True, "mech_farm_equipment"),
    ("kcc_limit_inr", 50000, "kcc_50k"),
    ("govt_employee_in_family", True, "govt_employee"),
    ("govt_registered_nonfarm_enterprise", True, "nonfarm_enterprise"),
    ("max_member_income_month_inr", 15001, "income_15k"),
    ("pays_income_tax", True, "income_tax"),
    ("pays_professional_tax", True, "professional_tax"),
    ("land_acres_irrigated", 2.5, "irrigated_2_5"),
    ("land_acres_unirrigated", 5.0, "unirrigated_5"),
])
def test_each_pmayg_exclusion(field, value, rule_id):
    r = screen(ramesh(**{field: value}), PMAY)
    assert r.status == "LIKELY_EXCLUDED"
    assert [h.rule_id for h in r.hits] == [rule_id]
    assert r.hits[0].source_url


@pytest.mark.parametrize("field,value", [
    ("kcc_limit_inr", 49999), ("max_member_income_month_inr", 15000), ("land_acres_irrigated", 2.49),
    ("land_acres_unirrigated", 4.99),
])
def test_boundaries_not_excluded(field, value):
    assert screen(ramesh(**{field: value}), PMAY).status == "POTENTIAL_MATCH"


@pytest.mark.parametrize("changes", [
    {"house_condition": "pucca_roof"}, {"house_condition": "pucca_wall"}, {"house_condition": "pucca"}, {"rooms": 3},
])
def test_deprivation(changes):
    assert screen(ramesh(**changes), PMAY).status == "LIKELY_EXCLUDED"


def test_unknown_gives_unverified():
    r = screen(ramesh(kcc_limit_inr=None), PMAY)
    assert r.status == "UNVERIFIED"
    assert "kcc_limit_inr" in r.unknown_fields


def test_hit_beats_unknown():
    assert screen(ramesh(kcc_limit_inr=None, pays_income_tax=True), PMAY).status == "LIKELY_EXCLUDED"


def test_aay_for_jharkhand():
    results = {r.scheme: r for r in screen_all(ramesh())}
    assert set(results) == {"PMAY-G", "AAY"}
    assert results["AAY"].assistance_inr == 200000
    assert results["AAY"].status in ("POTENTIAL_MATCH", "UNVERIFIED")


def test_aay_prior_benefit_excluded():
    assert screen(ramesh(prior_housing_benefit=True), AAY).status == "LIKELY_EXCLUDED"


def test_no_aay_outside_jharkhand():
    assert [r.scheme for r in screen_all(ramesh(state="BR"))] == ["PMAY-G"]


def test_no_forbidden_words():
    cases = [ramesh(), ramesh(kcc_limit_inr=None), ramesh(pays_income_tax=True), ramesh(prior_housing_benefit=True)]
    texts = [CROSS_SCHEME_NOTE_HI]
    for f in cases:
        for r in screen_all(f):
            texts += [r.authority_note, r.citation] + [h.text_hi for h in r.hits]
    for rs in RULESETS.values():
        texts += [rule.text_hi for rule in rs.exclusions + rs.deprivation]
    blob = " ".join(texts).lower()
    for w in FORBIDDEN:
        assert w.lower() not in blob


@pytest.mark.parametrize("state", ["Jharkhand", "jharkhand ", "झारखंड", "JH"])
def test_jharkhand_scheme_screened_whatever_way_state_is_written(state):
    from dataclasses import replace
    got = {r.scheme for r in screen_all(replace(ramesh(), state=state))}
    assert "AAY" in got


def test_state_code_maps_names_and_keeps_unknown_text():
    from app.domain.states import state_code
    assert state_code("Bihar") == "BR" and state_code("jh") == "JH" and state_code(None) is None
    assert state_code("Kerala") == "KL"
    assert state_code("Unknown region") == "Unknown region"
