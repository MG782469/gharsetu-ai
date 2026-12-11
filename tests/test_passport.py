import json

from app.domain.cashflow import scheme_inflows, simulate
from app.domain.cost import estimate
from app.domain.followups import due, message_hi, schedule_for, stalled_stage
from app.domain.models import DocFields, Event
from app.domain.passport import FOOTNOTE, build_passport, render_tts_hi, render_whatsapp
from app.domain.readiness_pack import build_pack
from app.domain.rules.engine import screen_all
from tests.fixtures_case import NOW, ramesh_case

CASH = simulate(40000, [30000, 35000, 30000, 25000, 35000], scheme_inflows("PMAY-G"))


def test_ramesh_after_mismatch_is_60pct():
    c = ramesh_case("mismatch")
    p = build_passport(c, screen_all(c.facts), None, [])
    assert p.readiness_pct == 60
    assert [ok for _, ok in p.checks] == [True, True, False, True, False]
    assert "Panchayat" in p.next_step_hi
    assert p.open_blockers[0]["type"] == "DOCUMENT_MISMATCH"


def test_after_correction_is_80pct():
    c = ramesh_case("fixed")
    assert build_passport(c, screen_all(c.facts), None, []).readiness_pct == 80


def test_footnote_exact():
    assert FOOTNOTE == "Readiness is a checklist, not eligibility or approval."


def test_whatsapp_render_under_1024():
    c = ramesh_case("mismatch")
    ev = [Event("ramesh", NOW, "agent", "BLOCKER_RAISED", {"type": "DOCUMENT_MISMATCH"})] * 8
    text = render_whatsapp(build_passport(c, screen_all(c.facts), CASH, ev))
    assert len(text) <= 1024 and "60%" in text and "⚠️" in text and FOOTNOTE in text


def test_tts_under_900():
    c = ramesh_case("mismatch")
    assert 0 < len(render_tts_hi(build_passport(c, screen_all(c.facts), CASH, []))) <= 900


def test_pack_excludes_sensitive():
    c = ramesh_case("fixed")
    c.documents.append(DocFields("bank_passbook", name="Ramesh Lal", account_no_last4="4321", confidence=0.9))
    pack = build_pack(c, screen_all(c.facts), estimate("2_room_basic"), CASH)
    blob = json.dumps(pack.__dict__, default=str)
    import re
    assert not re.search(r"\d{12}", blob)
    assert "4321" in blob and "phone" not in pack.__dict__
    assert {d["doc_type"] for d in pack.documents} == {"aadhaar", "land_record", "bank_passbook"}
    assert "repayment_sources" in pack.__dict__ and pack.fields_shared


def test_time_skip_makes_followup_due():
    c = ramesh_case("mismatch")
    fus = schedule_for(c, NOW)
    assert fus and not due(fus, NOW, 0)
    fired = due(fus, NOW, 30)
    assert fired and all(message_hi(f) for f in fired)


def test_stalled_stage_detected():
    c = ramesh_case("fixed")
    for t in c.tasks:
        if t.key in ("apply", "stage_1", "stage_2"):
            t.status = t.status.__class__.DONE
    fus = schedule_for(c, NOW)
    assert any(f.kind == "stage_photo" for f in fus)
    assert stalled_stage(c, fus, NOW, 0) is None
    assert stalled_stage(c, fus, NOW, 30) == 3
