"""Abua Awas Yojana, Jharkhand. Confirmed from the myScheme page on 2026-12-11; anything not stated there
is listed in unverified_fields and shown to the family as unverified."""
from app.domain.rules.engine import Rule, RuleSet

SRC = "https://www.myscheme.gov.in/schemes/aay"

AAY = RuleSet(
    scheme="AAY",
    jurisdiction="JH",
    fy_from="2023-24",
    fy_to="phase dates unverified",
    source_title="myScheme: Abua Awas Yojana, Rural Development Dept., Govt. of Jharkhand",
    source_url=SRC,
    retrieved_on="2026-12-11",
    assistance_inr=200000,
    assistance_label="official",
    name_hi="Abua Awas Yojana (Jharkhand)",
    extra_benefit_hi="₹2,00,000 sahayata + MGNREGA mein 95 din ki mazdoori; 3 kamre aur rasoi, 31 varg meter (official).",
    required_documents=["aadhaar", "bank_passbook", "job_card", "address_proof", "caste_certificate"],
    apply_where_hi="Block ya District office mein form jama karein aur receipt lein.",
    deprivation=[
        Rule("pucca_house", "Pakka ghar pehle se hai (yojana kachche ghar / beghar parivaar ke liye)",
             "Already has a permanent house", "house_condition",
             lambda v: v in ("pucca_roof", "pucca_wall", "pucca"), SRC),
    ],
    exclusions=[
        Rule("prior_housing_benefit", "PMAY-R, Indira Awas ya Birsa Awas ka laabh pehle mil chuka hai",
             "Already benefited under PMAY-R, IAY or Birsa Awas", "prior_housing_benefit",
             lambda v: v is True, SRC),
    ],
    unverified_fields=["instalment_schedule", "income_criteria", "selection_priority"],
)
