from datetime import datetime

import pytest

from app.domain.approval import (SIMULATED_LABEL, AlreadyExecuted, ApprovalRequired, ConsentMissing, StaleApproval,
                                 approve, execute, void_all)
from app.domain.models import new_case

NOW = datetime(2026, 12, 11, 10, 0)


def consented(version=3):
    c = new_case("c1", "web", None)
    c.consent_at, c.version = NOW, version
    return c


def test_happy_path_receipt():
    c = consented()
    approvals = [approve(c, [], "submit_scheme_application", "family", NOW)]
    r = execute(c, approvals, set(), "submit_scheme_application", NOW)
    assert r.label == SIMULATED_LABEL == "SIMULATED — no government, bank or portal system contacted"
    assert r.case_version == 3 and r.reference.startswith("SIM-") and len(r.reference) == 12


def test_edit_voids():
    c = consented(3)
    approvals = [approve(c, [], "share_readiness_pack", "family", NOW)]
    c.version = 4
    approvals = void_all(approvals, NOW)
    with pytest.raises(StaleApproval):
        execute(c, approvals, set(), "share_readiness_pack", NOW)


def test_stale_without_void_still_rejected():
    c = consented(3)
    approvals = [approve(c, [], "share_readiness_pack", "family", NOW)]
    c.version = 5
    with pytest.raises(StaleApproval):
        execute(c, approvals, set(), "share_readiness_pack", NOW)


def test_no_approval():
    with pytest.raises(ApprovalRequired):
        execute(consented(), [], set(), "submit_scheme_application", NOW)


def test_worker_needs_assisted_consent():
    c = consented()
    with pytest.raises(ConsentMissing):
        approve(c, [], "book_office_or_janai_cafe_slot", "worker", NOW)
    assert approve(c, [], "book_office_or_janai_cafe_slot", "worker", NOW, assisted_consent=True).by == "worker"


def test_no_consent_no_approval():
    with pytest.raises(ConsentMissing):
        approve(new_case("c2", "web", None), [], "submit_scheme_application", "family", NOW)


def test_double_execute_rejected():
    c = consented()
    approvals = [approve(c, [], "submit_scheme_application", "family", NOW)]
    executed = set()
    execute(c, approvals, executed, "submit_scheme_application", NOW)
    with pytest.raises(AlreadyExecuted):
        execute(c, approvals, executed, "submit_scheme_application", NOW)


def test_unknown_action_rejected():
    with pytest.raises(ValueError):
        approve(consented(), [], "transfer_money", "family", NOW)
