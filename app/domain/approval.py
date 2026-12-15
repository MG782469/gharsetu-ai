"""Versioned consent. An action runs only for the exact case version the family said 'Haan' to."""
from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from datetime import datetime

from app.domain.models import Approval, Case

ACTIONS = {"request_eligibility_review", "submit_scheme_application", "share_readiness_pack", "book_office_or_janai_cafe_slot"}
ACTION_TITLES_HI = {
    "request_eligibility_review": "Paatrata ki jaanch maangna",
    "submit_scheme_application": "Yojana ka aavedan jama karna",
    "share_readiness_pack": "Bank / SHG ko taiyaari summary bhejna",
    "book_office_or_janai_cafe_slot": "Panchayat / JanAI Café ka samay book karna",
}
SIMULATED_LABEL = "SIMULATED — no government, bank or portal system contacted"


class ApprovalRequired(Exception):
    def __init__(self, action: str):
        super().__init__(f"approval required for {action}")
        self.action = action


class StaleApproval(Exception):
    def __init__(self, action: str, approved_version: int, current_version: int):
        super().__init__(f"{action} approved for v{approved_version}, case is v{current_version}")
        self.action, self.approved_version, self.current_version = action, approved_version, current_version


class ConsentMissing(Exception):
    pass


class AlreadyExecuted(Exception):
    def __init__(self, action: str, version: int):
        super().__init__(f"{action} already executed for v{version}")
        self.action, self.version = action, version


@dataclass
class Receipt:
    action: str
    case_version: int
    at: datetime
    reference: str
    label: str = SIMULATED_LABEL


def _check_action(action: str) -> None:
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action}")


def approve(case: Case, approvals: list[Approval], action: str, by: str, now: datetime,
            assisted_consent: bool = False) -> Approval:
    _check_action(action)
    if case.consent_at is None:
        raise ConsentMissing()
    if by == "worker" and not assisted_consent:
        raise ConsentMissing()
    return Approval(case.id, action, case.version, by, now)


def void_all(approvals: list[Approval], now: datetime) -> list[Approval]:
    return [replace(a, voided_at=now) if a.voided_at is None else a for a in approvals]


def execute(case: Case, approvals: list[Approval], executed: set[tuple[str, int]], action: str,
            now: datetime) -> Receipt:
    _check_action(action)
    if (action, case.version) in executed:
        raise AlreadyExecuted(action, case.version)
    mine = [a for a in approvals if a.action == action]
    current = [a for a in mine if a.voided_at is None and a.case_version == case.version]
    if not current:
        if mine:
            latest = max(mine, key=lambda a: a.case_version)
            raise StaleApproval(action, latest.case_version, case.version)
        raise ApprovalRequired(action)
    executed.add((action, case.version))
    return Receipt(action, case.version, now, "SIM-" + secrets.token_hex(4).upper())
