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
             district: str = "JH_rural", floors: int = 1, factor: float = 1.0) -> CostEstimate:
    row = RATE_TABLE[house_type]
    area = area_sqft or row["default_area"]
    if row["per_floor"]:
        area = area * max(1, floors)
    total = round(area * row["rate"] * MATERIAL_FACTOR[material] * factor / 100) * 100
    costs = [round(total * s / sum(STAGE_SHARES) / 100) * 100 for s in STAGE_SHARES[:-1]]
    costs.append(total - sum(costs))
    stages = [Stage(i + 1, STAGE_INFO[i][0], c, max(1, round(c * LABOUR_SHARE / WAGE_PER_DAY_INR)), STAGE_INFO[i][1])
              for i, c in enumerate(costs)]
    return CostEstimate(house_type, area, material, total, stages, row["label"])
