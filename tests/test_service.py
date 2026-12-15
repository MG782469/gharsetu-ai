from datetime import datetime

import pytest

from app.domain.approval import StaleApproval
from app.domain.models import BlockerType, DocFields, Facts, TaskStatus
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository
from tests.fixtures_facts import RAMESH

NOW = datetime(2026, 12, 11, 10, 0)


@pytest.fixture
def svc(tmp_path):
    return CaseService(SqliteRepository(str(tmp_path / "s.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)


def status(svc, cid):
    return {t.key: t.status for t in svc.repo.get_case(cid).tasks}


def start_ramesh(svc):
    c = svc.get_or_create("web", "sess-1")
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, RAMESH, "chat")
    return c.id


def test_get_or_create_is_stable(svc):
    a = svc.get_or_create("web", "sess-1")
    b = svc.get_or_create("web", "sess-1")
    assert a.id == b.id and len(a.tasks) == 14


def test_ramesh_journey_engine_only(svc):
    cid = start_ramesh(svc)
    assert status(svc, cid)["land_details"] == TaskStatus.DONE

    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "p/a.png")
    ch = svc.add_document(cid, DocFields("land_record", name="Ramesh Kumar", khata_no="112", plot_no="457",
                                         village="Sundarpur", owner_status="self", confidence=0.9), "p/l.png")
    assert status(svc, cid)["verify_names"] == TaskStatus.BLOCKED
    assert "fix_document_mismatch" in ch.created

    results = {r.scheme: r for r in svc.run_screening(cid)}
    assert results["PMAY-G"].status == "POTENTIAL_MATCH"
    p = svc.passport(cid)
    assert p.readiness_pct == 60 and "Panchayat" in p.next_step_hi

    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", khata_no="112", plot_no="457",
                                    village="Sundarpur", owner_status="self", confidence=0.9), "p/l2.png")
    s = status(svc, cid)
    assert s["verify_names"] == TaskStatus.DONE and s["fix_document_mismatch"] == TaskStatus.DONE
    assert any(e.type == "REPLANNED" for e in svc.repo.events(cid))
    assert svc.passport(cid).readiness_pct == 80

    svc.choose_scheme(cid, "PMAY-G")
    assert svc.plan_cost(cid, "multi_floor", floors=3).total_inr == 1500000
    assert svc.plan_cost(cid, "2_room_basic").total_inr == 155000
    cash = svc.plan_funding(cid)
    assert cash.max_shortfall_inr == 35000 and cash.max_shortfall_stage == 3
    s = status(svc, cid)
    assert cash.first_shortfall_stage == 2  # the money runs out at stage 2: construction stops there
    assert s["funding_plan"] == TaskStatus.DONE and s["stage_2"] == TaskStatus.BLOCKED
    assert s["stage_1"] != TaskStatus.PAUSED and s["apply"] != TaskStatus.PAUSED
    assert svc.passport(cid).readiness_pct == 80  # the money still runs out at stage 2

    svc.choose_funding(cid, "shg_loan")
    assert status(svc, cid)["stage_2"] == TaskStatus.TODO
    assert svc.passport(cid).readiness_pct == 80  # the loan is only chosen, not sanctioned
    svc.sanction_loan(cid, by="bank")
    assert svc.passport(cid).readiness_pct == 100

    v = svc.repo.get_case(cid).version
    svc.approve(cid, "submit_scheme_application", "family")
    svc.inject_fault(cid, "instalment_late")
    assert svc.repo.get_case(cid).version == v + 1
    from app.service import NotReady
    with pytest.raises(NotReady):
        svc.execute(cid, "submit_scheme_application")
    svc.report_instalment(cid, 3, received=True)
    with pytest.raises(StaleApproval):
        svc.execute(cid, "submit_scheme_application")
    svc.approve(cid, "submit_scheme_application", "family")
    r = svc.execute(cid, "submit_scheme_application")
    assert r.label.startswith("SIMULATED")
    assert status(svc, cid)["apply"] == TaskStatus.DONE


def test_sunita_owner_not_applicant(svc):
    c = svc.get_or_create("web", "sess-2")
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, Facts(applicant_name="Sunita Devi", state="JH", land_acres_unirrigated=1.0), "chat")
    svc.add_document(c.id, DocFields("aadhaar", name="Sunita Devi", confidence=0.9), "a")
    svc.add_document(c.id, DocFields("land_record", name="Late Bhola Mahto", owner_status="deceased_relative",
                                     confidence=0.9), "l")
    t = next(t for t in svc.repo.get_case(c.id).tasks if t.key == "verify_names")
    assert t.status == TaskStatus.BLOCKED and t.blocker.type == BlockerType.OWNER_NOT_APPLICANT


def test_fault_office_unavailable_creates_janai_task(svc):
    cid = start_ramesh(svc)
    svc.inject_fault(cid, "office_unavailable")
    fix = next(t for t in svc.repo.get_case(cid).tasks if t.key == "fix_office_unavailable")
    assert fix.owner == "janai_cafe"
    svc.resolve_blocker(cid, BlockerType.OFFICE_UNAVAILABLE)
    assert status(svc, cid)["fix_office_unavailable"] == TaskStatus.DONE


def test_name_fault_after_fix_blocks_again(svc):
    cid = start_ramesh(svc)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", owner_status="self", confidence=0.9), "l")
    assert status(svc, cid)["verify_names"] == TaskStatus.DONE
    svc.inject_fault(cid, "name_mismatch")
    assert status(svc, cid)["verify_names"] == TaskStatus.BLOCKED


def test_time_skip_30_days_fires_followups(svc):
    cid = start_ramesh(svc)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Kumar", owner_status="self", confidence=0.9), "l")
    assert svc.time_skip(cid, 0) == []
    fired = svc.time_skip(cid, 30)
    assert fired and fired[0].kind == "office_visit"
    assert svc.repo.get_case(cid).demo_clock_days == 30
    assert any(e.type == "FOLLOWUP_SENT" for e in svc.repo.events(cid))
    assert svc.time_skip(cid, 1) == []  # not sent twice


def test_impact_and_reset(svc):
    cid = start_ramesh(svc)
    svc.inject_fault(cid, "office_unavailable")
    imp = svc.impact()
    assert imp["blockers_caught"] >= 1 and imp["label"] == "demo data"
    svc.reset_demo(cid)
    assert svc.repo.get_case(cid).version == 1


def test_scheme_chosen_during_mismatch_completes_after_fix(svc):
    cid = start_ramesh(svc)
    svc.run_screening(cid)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Kumar", owner_status="self", confidence=0.9), "l")
    svc.choose_scheme(cid, "PMAY-G")
    assert status(svc, cid)["choose_scheme"] != TaskStatus.DONE
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", owner_status="self", confidence=0.9), "l2")
    assert status(svc, cid)["choose_scheme"] == TaskStatus.DONE


def test_state_name_normalised(svc):
    c = svc.get_or_create("web", "s9")
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, Facts(state="Jharkhand"), "chat")
    assert svc.repo.get_case(c.id).facts.state == "JH"
    svc.update_facts(c.id, Facts(state="झारखंड"), "chat")
    assert svc.repo.get_case(c.id).facts.state == "JH"


def test_office_fault_after_apply_blocks_next_stage_not_names(svc):
    cid = start_ramesh(svc)
    svc.run_screening(cid)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", owner_status="self", confidence=0.9), "l")
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    svc.choose_funding(cid, "shg_loan")
    svc.sanction_loan(cid, by="bank")
    svc.approve(cid, "submit_scheme_application", "family")
    svc.execute(cid, "submit_scheme_application")
    svc.inject_fault(cid, "office_unavailable")
    s = status(svc, cid)
    assert s["verify_names"] == TaskStatus.DONE and s["stage_1"] == TaskStatus.BLOCKED
    assert svc.passport(cid).readiness_pct == 100


def test_clearing_a_blocker_rechecks_names(svc):
    cid = start_ramesh(svc)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", owner_status="self", confidence=0.9), "l")
    svc.inject_fault(cid, "name_mismatch")
    assert status(svc, cid)["verify_names"] == TaskStatus.BLOCKED
    svc.resolve_blocker(cid, BlockerType.DOCUMENT_MISMATCH)
    assert status(svc, cid)["verify_names"] == TaskStatus.DONE


def _to_funding(svc, cid, land_name):
    svc.run_screening(cid)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name=land_name, owner_status="self", confidence=0.9), "l")
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    svc.choose_funding(cid, "shg_loan")


def test_apply_refused_while_name_blocker_open(svc):
    from app.service import NotReady
    cid = start_ramesh(svc)
    _to_funding(svc, cid, "Ramesh Kumar")
    with pytest.raises(NotReady):
        svc.approve(cid, "submit_scheme_application", "family")
    assert svc.repo.executed(cid) == set() or not svc.repo.executed(cid)


def test_action_never_executes_twice_across_versions(svc):
    from app.domain.approval import AlreadyExecuted
    cid = start_ramesh(svc)
    _to_funding(svc, cid, "Ramesh Lal")
    svc.sanction_loan(cid)
    svc.approve(cid, "submit_scheme_application", "family")
    svc.execute(cid, "submit_scheme_application")
    svc.inject_fault(cid, "office_unavailable")
    with pytest.raises(AlreadyExecuted):
        svc.approve(cid, "submit_scheme_application", "worker", assisted_consent=True)
        svc.execute(cid, "submit_scheme_application")
    assert len(svc.repo.executed(cid)) == 1


def test_clearing_funding_gap_keeps_stage_paused_while_names_blocked(svc):
    cid = start_ramesh(svc)
    svc.run_screening(cid)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Kumar", owner_status="self", confidence=0.9), "l")
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    svc.choose_funding(cid, "shg_loan")
    s = status(svc, cid)
    assert s["verify_names"] == TaskStatus.BLOCKED
    assert s["stage_3"] == TaskStatus.PAUSED


def test_two_racing_executions_give_one_receipt(svc):
    """Both requests read 'not executed yet' before either writes; the database lets only one through."""
    from app.domain.approval import AlreadyExecuted
    cid = start_ramesh(svc)
    _to_funding(svc, cid, "Ramesh Lal")
    svc.sanction_loan(cid)
    svc.approve(cid, "submit_scheme_application", "family")
    real = svc.repo.executed
    svc.execute(cid, "submit_scheme_application")
    svc.repo.executed = lambda case_id: set()  # the second request read before the first wrote
    try:
        with pytest.raises(AlreadyExecuted):
            svc.approve(cid, "submit_scheme_application", "worker", assisted_consent=True)
            svc.execute(cid, "submit_scheme_application")
    finally:
        svc.repo.executed = real
    sims = [e for e in svc.repo.events(cid, limit=500) if e.type == "ACTION_SIMULATED"]
    assert len(sims) == 1


def _to_building(svc):
    cid = start_ramesh(svc)
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "p/a.png")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", khata_no="112", plot_no="457",
                                    village="Sundarpur", owner_status="self", confidence=0.9), "p/l.png")
    svc.run_screening(cid)
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    svc.choose_funding(cid, "shg_loan")
    svc.sanction_loan(cid)
    svc.approve(cid, "submit_scheme_application", "family")
    svc.execute(cid, "submit_scheme_application")
    return cid


def test_flagged_stage_photo_does_not_complete_the_stage_until_a_person_accepts(svc):
    from app.domain.photo_check import PhotoCheck, REVIEW
    cid = _to_building(svc)
    assert svc.photo_context(cid)["expected_stage"] == 1
    chk = PhotoCheck(REVIEW, ["Yahi photo pehle bhi aa chuki hai (stage 1)."], phash="00ff00ff00ff00ff")
    svc.add_document(cid, DocFields("stage_photo", stage=1, confidence=0.9), "p/s1.jpg", check=chk)
    assert status(svc, cid)["stage_1"] != TaskStatus.DONE
    assert any(e.type == "PHOTO_FLAGGED" for e in svc.repo.events(cid))
    doc = svc.repo.get_case(cid).documents[-1]
    assert doc.check["verdict"] == REVIEW
    svc.accept_photo(cid, "00ff00ff00ff00ff", by="worker")
    assert status(svc, cid)["stage_1"] == TaskStatus.DONE
    assert any(e.type == "PHOTO_ACCEPTED" for e in svc.repo.events(cid))
    assert svc.photo_context(cid)["expected_stage"] == 2


def test_photo_context_lists_hashes_from_every_case_and_the_first_site(svc):
    from app.domain.photo_check import PhotoCheck, OK
    cid = _to_building(svc)
    svc.add_document(cid, DocFields("stage_photo", stage=1, confidence=0.9), "p/s1.jpg",
                     check=PhotoCheck(OK, phash="aaaa", gps=(23.34, 85.31)))
    other = svc.get_or_create("web", "sess-2")
    ctx = svc.photo_context(other.id)
    assert {"case_id": cid, "stage": 1, "phash": "aaaa"} in ctx["prior"]
    assert svc.photo_context(cid)["site"] == (23.34, 85.31)
