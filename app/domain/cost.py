"""Indicative construction cost, split into the five building stages. Not a quotation."""
from __future__ import annotations

from dataclasses import dataclass

LABOUR_SHARE = 0.35          # assumption: share of stage cost that is labour
WAGE_PER_DAY_INR = 350       # assumption: rural unskilled wage per day

RATE_TABLE = {
    "2_room_basic": {"default_area": 250, "rate": 620, "per_floor": False, "label": "indicative"},
    "aay_3_room_kitchen": {"default_area": 334, "rate": 650, "per_floor": False, "label": "indicative"},
    "multi_floor": {"default_area": 500, "rate": 1000, "per_floor": True, "label": "indicative"},
    # the guided chat's estimate: two rooms + kitchen space on every floor, priced for the site's PIN code
    "g_plus": {"default_area": 250, "rate": 620, "per_floor": True, "label": "indicative"},
}
EXTRA_FLOOR_STRUCTURE = 0.08  # assumption: each floor above ground adds ~8% for columns, beams and the staircase

# Demo regional price levels by the first two digits of the PIN code (not a market survey).
REGION_FACTORS = [
    ("11", 1.45, "Delhi NCR: higher labour and material prices"),
    ("40", 1.35, "Mumbai / Maharashtra metro area: higher labour and land-transport costs"),
    ("41", 1.20, "Maharashtra: above the rural base rate"),
    ("56", 1.30, "Bengaluru area: higher labour prices"),
    ("60", 1.25, "Chennai area: higher labour prices"),
    ("70", 1.20, "Kolkata area: above the rural base rate"),
    ("81", 1.00, "rural Bihar / Jharkhand: the base rate"),
    ("82", 1.00, "rural Jharkhand: the base rate"),
    ("83", 1.00, "rural Jharkhand: the base rate"),
    ("84", 1.00, "rural Bihar: the base rate"),
    ("85", 1.00, "rural Bihar: the base rate"),
]
DEFAULT_REGION = (1.10, "outside the demo's base region: 10% above the rural Jharkhand rate")


def region_factor(pincode: str | None) -> tuple[float, str]:
    pin = (pincode or "").strip()
    if len(pin) != 6 or not pin.isascii() or not pin.isdigit() or pin.startswith("0"):
        return 1.0, "PIN unavailable. Provisional base rate only, no location surcharge"
    for prefix, factor, why in REGION_FACTORS:
        if pin.startswith(prefix):
            return factor, why
    return DEFAULT_REGION


def site_factor(pincode: str | None, floors: int) -> float:
    return region_factor(pincode)[0] * (1 + EXTRA_FLOOR_STRUCTURE * (max(1, floors) - 1))
MATERIAL_FACTOR = {"brick_cement": 1.0, "fly_ash": 0.93, "local": 0.88}
STAGE_SHARES = [30, 35, 30, 25, 35]  # of 155 — the Ramesh reference split

STAGE_INFO = [
    ("Neev (foundation)", ["eent", "cement", "ret", "gitti"]),
    ("Plinth", ["eent", "cement", "sariya"]),
    ("Deewar (walls)", ["eent", "cement", "ret"]),
    ("Chhat (roof)", ["sariya", "cement", "gitti", "shuttering"]),
    ("Finishing (plaster, darwaza, farsh)", ["cement", "darwaza-khidki", "rang"]),
]


@dataclass
class Stage:
    index: int
    name_hi: str
    cost_inr: int
    labour_days: int
    materials_hi: list[str]


@dataclass
class CostEstimate:
    house_type: str
    area_sqft: int
    material: str
    total_inr: int
    stages: list[Stage]
    label: str = "indicative"


def estimate(house_type: str, area_sqft: int | None = None, material: str = "brick_cement",
             district: str = "JH_rural", floors: int = 1, factor: float = 1.0, *, planned_total: int | None = None) -> CostEstimate:
    row = RATE_TABLE[house_type]
    area = area_sqft or row["default_area"]
    if row["per_floor"]:
        area = area * max(1, floors)
    total = planned_total if planned_total is not None else round(area * row["rate"] * MATERIAL_FACTOR[material] * factor / 100) * 100
    costs = [round(total * s / sum(STAGE_SHARES) / 100) * 100 for s in STAGE_SHARES[:-1]]
    costs.append(total - sum(costs))
    stages = [Stage(i + 1, STAGE_INFO[i][0], c, max(1, round(c * LABOUR_SHARE / WAGE_PER_DAY_INR)), STAGE_INFO[i][1])
              for i, c in enumerate(costs)]
    return CostEstimate(house_type, area, material, total, stages, row["label"])


# FY 2024-25 state ratios from Ministry of Rural Development, Annexure II.
# Public employment wages are only a relative labour proxy, never contractor prices.
# HP and Sikkim use ordinary rather than special-area values.
INDEX_SOURCE = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2146874"
WAGE_INDEX = dict(AP=300, AR=234, AS=249, BR=245, CG=243, GA=356, GJ=280,
                  HR=374, HP=236, JH=245, KA=349, KL=346, MP=243, MH=297,
                  MN=272, ML=254, MZ=266, NL=234, OD=254, PB=322, RJ=266,
                  SK=249, TN=319, TS=300, TR=242, UP=237, UK=237, WB=250)


def site_price(f):
    from app.domain.catalog import CATALOG
    from app.domain.states import state_code
    code = state_code(f.state)
    region = next((d["region"] for d in CATALOG.values() if d["state"] == code and code in WAGE_INDEX), None)
    base = RATE_TABLE["g_plus"]["rate"]
    ratio = WAGE_INDEX.get(code, WAGE_INDEX["JH"]) / WAGE_INDEX["JH"]
    rate = round(base * ((1 - LABOUR_SHARE) + LABOUR_SHARE * ratio))
    prefix = (f.pincode or "")[:2]
    # Only model an extra local premium for a supported, matching region.
    metro = {"MH":{"40":1.35,"41":1.20},"KA":{"56":1.30},"TN":{"60":1.25},
             "WB":{"70":1.20},"DL":{"11":1.45}}
    factor = metro.get(code, {}).get(prefix, 1.0)
    return region or "Provisional India baseline", rate, factor


def guided_estimate(f, floors):
    if f.place_kind is not None or f.floor_sqft is not None:
        q = building_quote(f, floors)
        return estimate("g_plus", area_sqft=q.per_floor, floors=floors, planned_total=q.total)
    # Preserve old persisted budget values until the family requests a new estimate.
    _, rate, factor = site_price(f)
    structure = 1 + EXTRA_FLOOR_STRUCTURE * (max(1, floors) - 1)
    return estimate("g_plus", floors=floors, factor=rate / RATE_TABLE["g_plus"]["rate"] * factor * structure)


# Habitat for Humanity, Deepening Access to Low-Income Housing Finance (2025),
# Annexure 1. Source intervals are shared by villages and small towns.
# The centre within each interval is a planning choice, not a published mean.
HOUSING_SOURCE = "https://www.habitat.org/sites/default/files/documents/Deepening_Access_to_Low_Income_Housing_Finance%20_Nov_2025.pdf#page=16"
RBI_SOURCE = "https://www.rbi.org.in/scripts/PublicationsView.aspx?id=23561"
BANDS = {"village": (1000, 1200, 1500), "town": (1000, 1400, 1500), "city": (1500, 2000, 2500)}
# RBI Table 112, FY 2024-25, rupees/day for male rural construction workers.
CONSTRUCTION_WAGE = dict(AP=553.9, AS=420.7, BR=388.6, GJ=355.3, HR=534.9, HP=557.9,
                         KA=484.8, KL=922.6, MP=307.8, MH=407.9, MN=350.4, ML=407,
                         OD=393, PB=437.8, RJ=469.7, TN=583.2, TR=378.5, UP=389.9, WB=373.6)


@dataclass(frozen=True)
class BuildingQuote:
    state: str
    place: str
    per_floor: int
    floors: int
    source: str
    factor: float
    rate: int
    low: int
    total: int
    high: int


def building_quote(f, floors):
    from statistics import median
    from app.domain.catalog import CATALOG
    from app.domain.states import state_code
    code = state_code(f.state)
    area, place = f.floor_sqft, f.place_kind
    if type(area) is not int or not 100 <= area <= 10000 or type(floors) is not int or not 1 <= floors <= 5 or place not in BANDS:
        raise ValueError("Choose village, town or city, 100–10,000 sq ft per floor and 1–5 floors.")
    region = next((d["region"] for d in CATALOG.values() if d["state"] == code and code in WAGE_INDEX), "India (provisional)")
    if code in CONSTRUCTION_WAGE:
        ratio, source = CONSTRUCTION_WAGE[code] / 441.1, "RBI Table 112"
    elif code in WAGE_INDEX:
        ratio, source = WAGE_INDEX[code] / median(WAGE_INDEX.values()), "MGNREGS proxy"
    else:
        ratio, source = 1., "India baseline"
    # Transferring a rural wage to house construction is uncertain. Limit its
    # influence and apply it only to the assumed labour fraction of the price.
    factor = 1 + LABOUR_SHARE * (min(1.5, max(.75, ratio)) - 1)
    low, rate, high = (round(x * factor / 10) * 10 for x in BANDS[place])
    def total(r):
        return round(area * floors * r * (1 + EXTRA_FLOOR_STRUCTURE * (floors - 1)) / 100) * 100
    return BuildingQuote(region, place, area, floors, source, factor, rate, total(low), total(rate), total(high))


def explain_quote(q, en=True):
    from app.domain.amounts import format_inr as money
    local = {"village":"gaon","town":"kasba","city":"shehar"}[q.place]
    base = BANDS[q.place][1]
    pct = round(EXTRA_FLOOR_STRUCTURE * 100 * (q.floors - 1))
    lines = [f"{q.state} · {q.place if en else local} · {q.per_floor} sq ft × {q.floors} = {q.per_floor*q.floors} sq ft",
             ("Planning range " if en else "Andaazan seema ") + money(q.low) + " – " + money(q.high),
             ("Base " if en else "Mool dar ") + f"{money(base)} × {q.factor:.4f} ≈ {money(q.rate)}/sq ft",
             f"{q.per_floor*q.floors} sq ft × {money(q.rate)}" + (f" × {1+pct/100:.2f}" if pct else "") + " ≈ " + money(q.total)]
    if pct:
        lines.append((f"Extra floors: +{pct}% for structure (assumption)." if en else f"Upar ki manzil ke liye +{pct}% ka andaaza."))
    lines.append(("Basic build only. Land, approvals and special site work excluded. Get a local quote." if en else
                  "Sirf basic ghar. Zameen, permission aur khaas site kaam alag. Local quotation lein."))
    lines.append(("Basis: Habitat 2025 · 35% labour assumption · " if en else "Aadhaar: Habitat 2025 · 35% mazdoori ka andaaza · ") + q.source)
    return "\n".join(lines)
