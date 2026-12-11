"""PMAY-G national screening, FY 2024-25 to 2028-29 (PIB release on revised exclusion criteria, 2024)."""
from app.domain.rules.engine import Rule, RuleSet

SRC = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2080091"


def _r(id_, hi, en, field, test):
    return Rule(id_, hi, en, field, test, SRC)


PMAYG = RuleSet(
    scheme="PMAY-G",
    jurisdiction="IN",
    fy_from="2024-25",
    fy_to="2028-29",
    source_title="PIB: PMAY-G revised exclusion criteria (2024)",
    source_url=SRC,
    retrieved_on="2026-12-11",
    assistance_inr=120000,
    assistance_label="official",
    name_hi="Pradhan Mantri Awas Yojana – Gramin (PMAY-G)",
    extra_benefit_hi="Maidani ilaake mein ₹1.20 lakh unit sahayata (official).",
    required_documents=["aadhaar", "bank_passbook", "job_card"],
    apply_where_hi="Gram Panchayat / Awaas+ survey ke zariye; Gram Sabha list mein naam zaroori.",
    deprivation=[
        _r("pucca_house", "Ghar ki chhat ya deewar pakki hai", "House has pucca roof and/or pucca wall",
           "house_condition", lambda v: v in ("pucca_roof", "pucca_wall", "pucca")),
        _r("more_than_two_rooms", "Ghar mein do se zyada kamre hain", "More than two rooms", "rooms", lambda v: v > 2),
    ],
    exclusions=[
        _r("motor_vehicle", "Motor wala teen/chaar pahiya vaahan hai", "Motorised 3/4-wheeler",
           "has_motor_vehicle", lambda v: v is True),
        _r("mech_farm_equipment", "Mashini teen/chaar pahiya kheti upkaran hai", "Mechanised 3/4-wheeler farm equipment",
           "has_mech_farm_equipment", lambda v: v is True),
        _r("kcc_50k", "Kisan Credit Card ki seema ₹50,000 ya zyada", "KCC limit ₹50,000 or above",
           "kcc_limit_inr", lambda v: v >= 50000),
        _r("govt_employee", "Parivaar mein koi sarkari karmachari hai", "Any member is a government employee",
           "govt_employee_in_family", lambda v: v is True),
        _r("nonfarm_enterprise", "Sarkar mein registered gair-kheti udyog hai", "Government-registered non-agricultural enterprise",
           "govt_registered_nonfarm_enterprise", lambda v: v is True),
        _r("income_15k", "Kisi sadasya ki aay ₹15,000 mahina se zyada", "Any member earns more than ₹15,000 per month",
           "max_member_income_month_inr", lambda v: v > 15000),
        _r("income_tax", "Income tax bharte hain", "Pays income tax", "pays_income_tax", lambda v: v is True),
        _r("professional_tax", "Professional tax bharte hain", "Pays professional tax",
           "pays_professional_tax", lambda v: v is True),
        _r("irrigated_2_5", "2.5 acre ya zyada sinchit zameen", "Owns 2.5 acres or more irrigated land",
           "land_acres_irrigated", lambda v: v >= 2.5),
        _r("unirrigated_5", "5 acre ya zyada asinchit zameen", "Owns 5 acres or more unirrigated land",
           "land_acres_unirrigated", lambda v: v >= 5),
    ],
)
