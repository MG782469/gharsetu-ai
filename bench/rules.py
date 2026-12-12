"""Scheme screening benchmark: hand-written expectations from PIB 2080091 (PMAY-G) and myScheme AAY."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.demo_seed import RAMESH  # noqa: E402
from app.domain.rules.engine import screen_all  # noqa: E402

PM, UV, LE = "POTENTIAL_MATCH", "UNVERIFIED", "LIKELY_EXCLUDED"


def scenarios():
    s = [("ramesh baseline", {}, {"PMAY-G": PM, "AAY": PM})]
    for field, value in [("has_motor_vehicle", True), ("has_mech_farm_equipment", True), ("kcc_limit_inr", 50000),
                         ("govt_employee_in_family", True), ("govt_registered_nonfarm_enterprise", True),
                         ("max_member_income_month_inr", 15001), ("pays_income_tax", True),
                         ("pays_professional_tax", True), ("land_acres_irrigated", 2.5),
                         ("land_acres_unirrigated", 5.0)]:
        s.append((f"PMAY-G exclusion {field}={value}", {field: value}, {"PMAY-G": LE, "AAY": PM}))
    for cond in ("pucca_roof", "pucca_wall", "pucca"):
        s.append((f"house {cond}", {"house_condition": cond}, {"PMAY-G": LE, "AAY": LE}))
    s.append(("3 rooms", {"rooms": 3}, {"PMAY-G": LE, "AAY": PM}))
    for field, value in [("kcc_limit_inr", 49999), ("max_member_income_month_inr", 15000),
                         ("land_acres_irrigated", 2.49), ("land_acres_unirrigated", 4.99), ("rooms", 2),
                         ("rooms", 0), ("savings_inr", 0)]:
        s.append((f"boundary {field}={value}", {field: value}, {"PMAY-G": PM, "AAY": PM}))
    for field in ("has_motor_vehicle", "has_mech_farm_equipment", "kcc_limit_inr", "govt_employee_in_family",
                  "govt_registered_nonfarm_enterprise", "max_member_income_month_inr", "pays_income_tax",
                  "pays_professional_tax", "land_acres_irrigated", "land_acres_unirrigated", "rooms"):
        s.append((f"unknown {field}", {field: None}, {"PMAY-G": UV, "AAY": PM}))
    s.append(("unknown house_condition", {"house_condition": None}, {"PMAY-G": UV, "AAY": UV}))
    s.append(("unknown prior benefit", {"prior_housing_benefit": None}, {"PMAY-G": PM, "AAY": UV}))
    s.append(("AAY prior benefit", {"prior_housing_benefit": True}, {"AAY": LE}))
    s.append(("AAY prior benefit + pucca", {"prior_housing_benefit": True, "house_condition": "pucca"},
              {"PMAY-G": LE, "AAY": LE}))
    s.append(("exclusion wins over unknown", {"has_motor_vehicle": True, "rooms": None}, {"PMAY-G": LE, "AAY": PM}))
    for st in ("BR", "UP", "OD"):
        s.append((f"non-JH state {st}", {"state": st}, {"PMAY-G": PM, "AAY": None}))
    s.append(("state lower-case jh", {"state": "jh"}, {"PMAY-G": PM, "AAY": PM}))
    s.append(("two exclusions", {"pays_income_tax": True, "land_acres_irrigated": 3.0}, {"PMAY-G": LE, "AAY": PM}))
    s.append(("state full name Jharkhand", {"state": "Jharkhand"}, {"PMAY-G": PM, "AAY": PM}))
    s.append(("state in Devanagari", {"state": "झारखंड"}, {"PMAY-G": PM, "AAY": PM}))
    s.append(("state not given", {"state": None}, {"PMAY-G": PM, "AAY": None}))
    s.append(("exclusion wins over unknown house", {"pays_income_tax": True, "house_condition": None},
              {"PMAY-G": LE, "AAY": UV}))
    s.append(("every PMAY-G field unknown", {f: None for f in (
        "has_motor_vehicle", "has_mech_farm_equipment", "kcc_limit_inr", "govt_employee_in_family",
        "govt_registered_nonfarm_enterprise", "max_member_income_month_inr", "pays_income_tax",
        "pays_professional_tax", "land_acres_irrigated", "land_acres_unirrigated", "rooms", "house_condition")},
        {"PMAY-G": UV}))
    return s


def run() -> dict:
    passed, misses = 0, []
    cases = scenarios()
    for name, change, expected in cases:
        got = {r.scheme: r.status for r in screen_all(replace(RAMESH, **change))}
        ok = all(got.get(k) == v for k, v in expected.items())
        passed += ok
        if not ok:
            misses.append({"scenario": name, "expected": expected, "got": got})
    return {"passed": passed, "total": len(cases), "misses": misses}


if __name__ == "__main__":
    r = run()
    print(f"rules: {r['passed']}/{r['total']}")
    for m in r["misses"]:
        print("  MISS", m)
