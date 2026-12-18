"""Shared domain types. Plain dataclasses so every layer can use them without a framework."""
from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from datetime import datetime
from enum import Enum
from typing import Any


@dataclass
class Facts:
    """What the case knows about the household. None means unknown, never 'no'."""
    applicant_name: str | None = None
    state: str | None = None
    district: str | None = None
    land_acres_irrigated: float | None = None
    land_acres_unirrigated: float | None = None
    monthly_expenses_inr: int | None = None
    savings_inr: int | None = None
    house_condition: str | None = None  # kutcha | pucca_roof | pucca_wall | pucca
    rooms: int | None = None
    has_motor_vehicle: bool | None = None
    has_mech_farm_equipment: bool | None = None
    kcc_limit_inr: int | None = None
    govt_employee_in_family: bool | None = None
    govt_registered_nonfarm_enterprise: bool | None = None
    max_member_income_month_inr: int | None = None
    pays_income_tax: bool | None = None
    pays_professional_tax: bool | None = None
    prior_housing_benefit: bool | None = None
    desired_house_type: str | None = None
    desired_floors: int | None = None
    build_location: str | None = None              # where the family wants to build, as they said it
    household_income_month_inr: int | None = None  # the whole family's monthly income
    investable_inr: int | None = None              # what the family says it can put into the house
    site_address: str | None = None                # exact place for the cost estimate (village / town, district)
    pincode: str | None = None
    place_kind: str | None = None
    floor_sqft: int | None = None

    def merge(self, other: "Facts") -> "Facts":
        updates = {f.name: getattr(other, f.name) for f in fields(other) if getattr(other, f.name) is not None}
        return replace(self, **updates)

    def to_dict(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "Facts":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"
    PAUSED = "paused"


class BlockerType(str, Enum):
    DOCUMENT_MISMATCH = "DOCUMENT_MISMATCH"
    MISSING_DOCUMENT = "MISSING_DOCUMENT"
    OWNER_NOT_APPLICANT = "OWNER_NOT_APPLICANT"
    OFFICE_UNAVAILABLE = "OFFICE_UNAVAILABLE"
    PAYMENT_DELAY = "PAYMENT_DELAY"
    FUNDING_GAP = "FUNDING_GAP"
    STAGE_STALLED = "STAGE_STALLED"


@dataclass
class Blocker:
    type: BlockerType
    reason_hi: str
    evidence: dict
    fix_hi: str
    owner: str


@dataclass
class Task:
    key: str
    title_hi: str
    status: TaskStatus
    owner: str
    depends_on: list[str]
    blocker: Blocker | None = None
    due_at: datetime | None = None
    corrective_for: str | None = None


@dataclass
class Event:
    case_id: str
    ts: datetime
    actor: str
    type: str
    payload: dict


@dataclass
class Approval:
    case_id: str
    action: str
    case_version: int
    by: str
    at: datetime
    voided_at: datetime | None = None


@dataclass
class DocFields:
    doc_type: str
    name: str | None = None
    father_or_husband_name: str | None = None
    khata_no: str | None = None
    plot_no: str | None = None
    area: str | None = None
    village: str | None = None
    account_no_last4: str | None = None
    stage: int | None = None
    confidence: float = 0.0
    owner_status: str | None = None  # "self" | "deceased_relative" | "other"
    category: str | None = None      # caste certificate: SC / ST / OBC
    path: str | None = None
    check: dict | None = None  # stage photos: photo_check result (verdict, reasons, phash, gps, taken_at)
    land_type: str | None = None


@dataclass
class Case:
    id: str
    channel: str
    phone_hash: str | None
    language: str
    literacy_mode: bool
    consent_at: datetime | None
    version: int
    facts: Facts
    scheme_choice: str | None
    status: str
    demo_clock_days: int
    tasks: list[Task] = field(default_factory=list)
    documents: list[DocFields] = field(default_factory=list)
    facts_pending: dict = field(default_factory=dict)
    house_type: str | None = None
    floors: int = 1
    delay_stage: int | None = None
    funding_choice: str | None = None
    loan_months: int = 6
    demo_space: str = ""


def new_case(case_id: str, channel: str, phone_hash: str | None) -> Case:
    return Case(id=case_id, channel=channel, phone_hash=phone_hash, language="hi", literacy_mode=True,
                consent_at=None, version=1, facts=Facts(), scheme_choice=None, status="open",
                demo_clock_days=0)
