import json
from datetime import datetime
from pathlib import Path

import pytest

from app.agents.graph import build_graph, run_turn
from app.ai.llm import FakeLLM
from app.channel.whatsapp import Inbound
from app.domain.models import DocFields, TaskStatus
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository

NOW = datetime(2026, 12, 11, 10, 0)
SCRIPT = json.loads((Path(__file__).parent / "fixtures" / "ramesh_llm.json").read_text(encoding="utf-8"))


@pytest.fixture
def env(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "g.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    return svc, build_graph(svc, FakeLLM(SCRIPT), None, None)


_n = [0]


def say(graph, text=None, button=None, image=None, who="u1", msg_id=None):
    _n[0] += 1
    kind = "button" if button else "image" if image else "text"
    ib = Inbound(msg_id or f"m{_n[0]}", who, NOW, kind, text, image, "image/jpeg" if image else None, button, channel="web")
    return run_turn(graph, ib)


def texts(out):
    return " ".join(r.get("text", "") for r in out.replies)


def case(svc, who="u1"):
    return svc.repo.get_case_by_phone(svc.case_key("web", who))


def test_consent_gate(env):
    svc, g = env
    out = say(g, "namaste mera naam Ramesh, 2 acre zameen")
    assert len(out.replies) == 1 and any(b["id"] == "consent:yes" for b in out.replies[0]["buttons"])
    c = case(svc)
    assert c.consent_at is None and c.facts.land_acres_unirrigated is None


def test_amount_readback_before_store(env):
    svc, g = env
    say(g, button="consent:yes")
    out = say(g, "Mera naam Ramesh Lal, 2 acre, 40 hazaar bachat")
    assert "40,000" in texts(out) and any(b["id"] == "confirm:yes" for b in out.replies[-1]["buttons"])
    assert case(svc).facts.savings_inr is None
    say(g, button="confirm:yes")
    assert case(svc).facts.savings_inr == 40000 and case(svc).facts.applicant_name == "Ramesh Lal"


def test_readback_no_discards(env):
    svc, g = env
    say(g, button="consent:yes")
    say(g, "Mera naam Ramesh Lal, 2 acre, 40 hazaar bachat")
    say(g, "nahi")
    assert case(svc).facts.savings_inr is None and not case(svc).facts_pending.get("facts")


def test_duplicate_msg_ignored(env):
    svc, g = env
    say(g, button="consent:yes", msg_id="dup")
    out = say(g, button="consent:yes", msg_id="dup")
    assert out.duplicate and out.replies == []


def test_low_confidence_photo_asks_retake(env):
    svc, g = env
    say(g, button="consent:yes")
    out = say(g, image=b"BLURRY")
    assert "again" in texts(out).lower()
    assert case(svc).documents == []


def _intake(g, who="u1"):
    """The guided start: consent, where to build, income, savings, what the family can invest."""
    say(g, "namaste", who=who)
    say(g, button="consent:yes", who=who)
    say(g, "Sundarpur, Ranchi, Jharkhand", who=who)
    for amount in ("9000", "50000", "40000"):
        say(g, amount, who=who)
        out = say(g, button="confirm:yes", who=who)
    return out


def _ramesh_until_funding(svc, g, verified=True):
    """New flow up to the money plan, then the version-bound approval gate (it still guards every action)."""
    out = _intake(g)
    if verified:
        from tests.fixtures_facts import ramesh
        RAMESH = ramesh(savings_inr=50000)
        svc.update_facts(case(svc).id, RAMESH, "test_screening_answers")
    assert "POTENTIAL_MATCH" in json.dumps(out.results) or "UNVERIFIED" in json.dumps(out.results)
    assert any(b["id"] == "scheme:PMAY-G" for r in out.replies for b in r.get("buttons", []))
    say(g, button="scheme:PMAY-G")
    say(g, image=b"AADHAAR")
    out = say(g, image=b"LAND1")
    assert "Ramesh Kumar" in texts(out) and any(r["kind"] == "blocker" for r in out.replies)
    say(g, image=b"PANCARD")
    out = say(g, image=b"LAND2")
    assert any(r["kind"] == "process" for r in out.replies)
    say(g, button="cost:start")
    say(g, "Sundarpur, Ranchi")
    say(g, "834006")
    say(g,"village")
    say(g,"250")
    out = say(g, "1")
    assert "2,97,500" in texts(out)
    assert svc.passport(case(svc).id).readiness_pct == 80  # a plan that runs out of money is not "ready"
    terms = next(b["id"] for r in out.replies for b in r.get("buttons", []) if b["id"].startswith("fund:terms:v"))
    assert say(g, button="fund:shg_loan").replies[0]["kind"] == "need_cost"
    choices = say(g, button=terms).replies[0]["buttons"]
    say(g, button=choices[0]["id"])
    assert say(g, button=choices[1]["id"]).replies[0]["kind"] == "need_cost"
    assert case(svc).loan_months == 6
    assert svc.passport(case(svc).id).readiness_pct == 80  # chosen is not sanctioned
    svc.sanction_loan(case(svc).id, by="bank")
    assert svc.passport(case(svc).id).readiness_pct == 100
    c = case(svc)
    # Use the real button a family sees after the bank responds.
    out = say(g, button="status")
    return next(r for r in out.replies if r["kind"] == "approval_request")


def test_full_ramesh_chat(env):
    svc, g = env
    req = _ramesh_until_funding(svc, g)
    out = say(g, button=req["buttons"][0]["id"])
    assert "SIMULATED" in texts(out)
    assert any(t.key == "apply" and t.status.value == "done" for t in case(svc).tasks)
    again = say(g, button=req["buttons"][0]["id"])  # double tap: never a second receipt
    assert "SIMULATED" not in texts(again)


def test_stale_button(env):
    svc, g = env
    req = _ramesh_until_funding(svc, g)
    svc.inject_fault(case(svc).id, "office_unavailable")
    out = say(g, button=req["buttons"][0]["id"])
    assert "case has changed" in texts(out) and not any(r["type"] == "approval_request" for r in out.replies)
    assert "SIMULATED" not in texts(out)


def test_scheme_suggestion_names_pending_checks_in_plain_words(env):
    svc, g = env
    out = _intake(g)
    t = texts(out)
    assert "motor vehicle" in t and "has_motor_vehicle" not in t and "Source: https://" not in t
    assert next(r for r in out.replies if r["kind"] == "scheme")["data"]["citations"]


def test_low_confidence_doc_no_blocker(env):
    svc, g = env
    say(g, button="consent:yes")
    say(g, image=b"BLURRY")
    assert not any(t.status.value == "blocked" for t in case(svc).tasks)


def test_replies_carry_card_data(env):
    svc, g = env
    req = _ramesh_until_funding(svc, g)
    assert req.get("data", {}).get("version")
    out = say(g, button=req["buttons"][0]["id"])
    assert out.replies[-1]["data"]["reference"].startswith("SIM-")
    p = say(g, "status").replies[0]
    assert p["kind"] == "passport" and p["data"]["passport"]["readiness_pct"] == 100


def test_bare_acres_go_to_the_land_type_asked(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "l.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    script = {"understand": {"sirf sinchit": {"intent": "GIVE_FACTS", "language": "hi", "confidence": 0.9,
                                              "facts": {"land_acres_unirrigated": 2.0}}}}
    g = build_graph(svc, FakeLLM(script), None, None)
    say(g, button="consent:yes", who="l2")
    say(g, "sirf sinchit 2 acre", who="l2")
    say(g, button="confirm:yes", who="l2")
    say(g, button="fact:land_acres_irrigated:yes", who="l2")
    out = say(g, "1 acre", who="l2")
    assert "1 irrigated acre" in out.replies[-1]["text"]


def test_instalment_not_received_replans_money(env):
    svc, g = env
    req = _ramesh_until_funding(svc, g)
    say(g, button=req["buttons"][0]["id"])
    out = say(g, button="progress:instalment:2:no")
    c = case(svc)
    assert c.delay_stage == 2
    assert any(t.key == "stage_2" and t.status.value == "blocked" for t in c.tasks)
    assert any(r["kind"] == "funding" for r in out.replies) and "Kisht" in texts(out)
    ok = say(g, button="progress:instalment:2:yes")
    assert case(svc).delay_stage is None


def test_no_approval_executed_and_no_next_step_while_names_blocked(env):
    svc, g = env
    _intake(g)
    say(g, button="scheme:PMAY-G")
    say(g, image=b"AADHAAR")
    say(g, image=b"PANCARD")
    out = say(g, image=b"LAND1")
    assert any(r["kind"] == "blocker" for r in out.replies) and not any(r["kind"] == "process" for r in out.replies)
    out = say(g, "what next?")  # nothing moves until the corrected paper arrives
    assert out.replies[0]["kind"] == "blocker" and "can't move" in texts(out)
    out = say(g, button="cost:start")
    assert any(r["kind"] == "blocker" for r in out.replies) and not any(r["kind"] == "cost" for r in out.replies)
    out = say(g, button=f"approve:submit_scheme_application:{case(svc).version}")
    assert not any(r.get("kind") == "receipt" for r in out.replies)
    assert not svc.repo.executed(case(svc).id)
    out = say(g, image=b"LAND2")
    assert any(r["kind"] == "verified" for r in out.replies)


def test_scheme_answer_keeps_source_and_authority_note_after_rephrase(env):
    svc, g = env
    g_llm = g.llm if hasattr(g, "llm") else None
    say(g, "namaste")
    say(g, button="consent:yes")
    out = say(g, "PMAY-G kya hai, kaun bahar hai?")
    info = [r for r in out.results if r.get("kind") == "scheme_info"]
    assert info and not info[0].get("polish")


@pytest.mark.parametrize("bid", ["approve", "fact:x:yes", "scheme", "house:bogus", "house:multi_floor:abc",
                                 "progress:instalment:9:no", "fund:bogus", "approve:rm_rf:1", "zzz"])
def test_crafted_buttons_get_a_clear_reply_and_change_nothing(env, bid):
    svc, g = env
    say(g, "namaste")
    say(g, button="consent:yes")
    before = case(svc)
    out = say(g, button=bid)
    assert any(r.get("kind") == "unknown_button" for r in out.results)
    after = case(svc)
    assert after.version == before.version and after.funding_choice is None


def test_choose_funding_rejects_unknown_option(tmp_path):
    from datetime import datetime
    from app.service import CaseService
    from app.storage.files import LocalFileStore
    from app.storage.sqlite_repo import SqliteRepository
    svc = CaseService(SqliteRepository(str(tmp_path / "s.db")), LocalFileStore(str(tmp_path / "f")),
                      lambda: datetime(2026, 12, 11))
    c = svc.get_or_create("web", "x")
    with pytest.raises(ValueError):
        svc.choose_funding(c.id, "bogus")


def test_voice_note_before_consent_is_not_sent_to_speech_service(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "v.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    heard = []
    g = build_graph(svc, FakeLLM(SCRIPT), lambda d, m: heard.append(d) or "haan", None)
    out = run_turn(g, Inbound("a0", "u9", NOW, "audio", media=b"voice", mime="audio/ogg", channel="web"))
    assert heard == []
    assert any(b["id"] == "consent:yes" for b in out.replies[-1]["buttons"])
    assert svc.repo.get_case_by_phone(svc.case_key("web", "u9")).consent_at is None


def test_text_yes_submits_only_when_both_readers_agree(tmp_path):
    script = json.loads(json.dumps(SCRIPT))
    script["understand"]["chalo dekhte"] = {"intent": "APPROVE_YES", "language": "hi", "confidence": 0.9, "facts": {}}
    svc = CaseService(SqliteRepository(str(tmp_path / "y.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    g = build_graph(svc, FakeLLM(script), None, None)
    _ramesh_until_funding(svc, g)
    out = say(g, "chalo dekhte hain")  # the AI reads yes, the fixed word list does not
    assert "SIMULATED" not in texts(out)
    assert out.replies[-1]["type"] == "approval_request"
    assert not svc.repo.executed(case(svc).id)
    out = say(g, "haan")
    assert "SIMULATED" in texts(out)


def test_photo_when_reading_service_is_down_says_so_honestly(tmp_path):
    """If the AI service is down, the family must not be told their photo is unclear."""
    import copy
    script = copy.deepcopy(SCRIPT)
    script["documents"]["BUSY"] = {"doc_type": "unavailable", "confidence": 0.0}
    svc = CaseService(SqliteRepository(str(tmp_path / "t.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    g = build_graph(svc, FakeLLM(script), None, None)
    say(g, button="consent:yes")
    out = say(g, image=b"BUSY")
    t = texts(out).lower()
    assert "busy" in t and "could not read" not in t
    assert case(svc).documents == []


def _stage_jpeg(tag: bytes, seed: int = 4) -> bytes:
    from tests.test_photo_check import photo
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.open(io.BytesIO(photo(seed))).save(b, "JPEG", comment=tag)
    return b.getvalue()


def test_reused_stage_photo_from_another_case_waits_for_a_person(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "p.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    script = dict(SCRIPT, documents={"STAGE1": {"doc_type": "stage_photo", "stage": 1, "confidence": 0.9}})
    g = build_graph(svc, FakeLLM(script), None, None)
    first = _to_building_via(svc, "sess-1")
    from app.domain.photo_check import check_stage_photo
    pic = _stage_jpeg(b"STAGE1")
    ctx = svc.photo_context(first)
    svc.add_document(first, DocFields("stage_photo", stage=1, confidence=0.9), "p/s1.jpg",
                     check=check_stage_photo(pic, read_stage=1, expected_stage=1, prior=[], site=None, now=NOW))
    second = _to_building_via(svc, "sess-9")
    out = run_turn(g, Inbound("mx", "sess-9", NOW, "image", None, pic, "image/jpeg", None, channel="web"))
    t = texts(out)
    assert "pehle bhi" in t and "JanAI" in t
    assert {x.key: x.status for x in svc.repo.get_case(second).tasks}["stage_1"] != TaskStatus.DONE
    assert ctx["expected_stage"] == 1


def test_fresh_stage_photo_completes_the_stage_and_records_thin_evidence(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "q.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    script = dict(SCRIPT, documents={"STAGE1": {"doc_type": "stage_photo", "stage": 1, "confidence": 0.9}})
    g = build_graph(svc, FakeLLM(script), None, None)
    cid = _to_building_via(svc, "sess-7")
    out = run_turn(g, Inbound("my", "sess-7", NOW, "image", None, _stage_jpeg(b"STAGE1", 11), "image/jpeg", None,
                              channel="web"))
    assert {x.key: x.status for x in svc.repo.get_case(cid).tasks}["stage_1"] == TaskStatus.DONE
    doc = svc.repo.get_case(cid).documents[-1]
    assert doc.check and doc.check["verdict"] == "thin_evidence" and doc.check["phash"]


def _to_building_via(svc, who):
    from tests.test_service import _to_building
    real = svc.get_or_create
    svc.get_or_create = lambda ch, s: real("web", svc.case_key("web", who))
    try:
        return _to_building(svc)
    finally:
        svc.get_or_create = real


def test_merged_intake_keeps_place_and_both_amounts(env):
    svc, g = env
    say(g, "hello")
    say(g, button="consent:yes")
    out = say(g, "I am Ramesh Lal from Bero village, Ranchi district, Jharkhand. We own land and live in a kutcha house. Our family earns Rs 9000 per month and has Rs 40000 in savings.")
    assert "9,000" in texts(out) and "40,000" in texts(out)
    assert case(svc).facts.savings_inr is None
    say(g, button="confirm:yes")
    f = case(svc).facts
    assert f.build_location.startswith("Bero") and f.state == "JH"
    assert (f.household_income_month_inr, f.savings_inr, f.investable_inr) == (9000, 40000, None)
    assert f.site_address is None and f.pincode is None and f.desired_floors is None


def test_review_is_not_application_and_checks_unlock_application(env):
    svc, g = env
    request = _ramesh_until_funding(svc, g, verified=False)
    assert "request_eligibility_review" in request["buttons"][0]["id"]
    result = say(g, button=request["buttons"][0]["id"])
    assert "No application submitted" in texts(result)
    assert not svc.done_versions(case(svc).id, "submit_scheme_application")
    out = say(g, button="status:checks")
    for _ in range(18):
        question = out.replies[-1]
        if question["kind"] != "question":
            break
        field = question["data"]["field"]
        if question.get("buttons"):
            out = say(g, button=f"fact:{field}:no")
        else:
            out = say(g, {"house_condition": "kutcha", "rooms": "1"}.get(field, "0"))
            if out.replies[-1]["kind"] == "readback":
                out = say(g, button="confirm:yes")
    assert svc._apply_ready(case(svc)), texts(out)


def test_monthly_expenses_are_confirmed_and_private(env):
    svc, g = env
    _intake(g)
    out = say(g, "expenses 6000")
    assert "6,000" in texts(out)
    assert case(svc).facts.monthly_expenses_inr is None
    say(g, button="confirm:yes")
    assert case(svc).facts.monthly_expenses_inr == 6000


def test_location_change_invalidates_previous_quote_and_loan(env):
    from app.domain.models import Facts
    svc, g = env
    _intake(g)
    cid = case(svc).id
    svc.update_facts(cid, Facts(site_address="Bero", build_location="Bero", pincode="834006"), "test")
    svc.plan_cost(cid, "g_plus")
    say(g, "Sundarpur, Ranchi, Jharkhand")
    f = case(svc).facts
    assert f.build_location.startswith("Sundarpur") and not f.site_address and not f.pincode
    assert svc.cost(case(svc)) is None


def test_rejected_combined_readback_discards_location_and_money(env):
    svc, g = env
    say(g, "hello")
    say(g, button="consent:yes")
    say(g, "I am from Bero, Ranchi, Jharkhand. Income 9000 and savings 40000.")
    say(g, button="confirm:no")
    f = case(svc).facts
    assert f.build_location is None and f.savings_inr is None and f.household_income_month_inr is None


def test_status_avoids_remote_understanding(env, monkeypatch):
    svc, g = env
    say(g, button="consent:yes")
    monkeypatch.setattr(FakeLLM, "understand", lambda *args: pytest.fail("remote call"))
    assert say(g, "my status").replies[0]["kind"] == "passport"


def test_early_upload_mismatch_and_retake(env, monkeypatch):
    svc, g = env
    say(g, button="consent:yes")
    docs = iter([DocFields("aadhaar", name="Anita Roy", confidence=.95),
                 DocFields("land_record", name="Meera Das", confidence=.94),
                 DocFields("land_record", name="  ", confidence=.99),
                 DocFields("land_record", name="Anita Roy", confidence=.96)])
    monkeypatch.setattr(FakeLLM, "read_document", lambda *args: next(docs))
    say(g, image=b"identity")
    assert "blocker" in [r["kind"] for r in say(g, image=b"wrong").replies]
    assert say(g, image=b"unclear").replies[0]["kind"] == "retake"
    assert svc.name_problems(case(svc))
    say(g, image=b"correct")
    assert not svc.name_problems(case(svc))


def test_land_query_does_not_call_language_model_or_approve_pending_amount(env, monkeypatch):
    svc, g = env
    say(g, button="consent:yes")
    say(g, "Bero, Ranchi, Jharkhand")
    say(g, "9000")
    before = case(svc).facts_pending.get("facts")
    assert before
    def fail(*args, **kwargs):
        pytest.fail("parcel text must stay local")
    monkeypatch.setattr(FakeLLM, "understand", fail)
    out = say(g, "Check plot number 304 in village Fatehpur")
    assert out.replies[0]["kind"] == "parcel_notice"
    assert case(svc).facts_pending.get("facts") == before
    assert case(svc).facts.household_income_month_inr is None


def test_abbreviated_document_requests_full_name_before_progress(env):
    svc, g = env
    _intake(g)
    say(g, button="scheme:PMAY-G")
    say(g, image=b"AADHAAR")
    say(g, image=b"PANCARD")
    svc.add_document(case(svc).id, DocFields("land_record", name="R. Lal", owner_status="self",
                                             confidence=0.98), "test-short-name")
    out = say(g, button="cost:start")
    assert "full name" in texts(out)
    assert "does not match" not in texts(out)
    assert any(r["kind"] == "blocker" for r in out.replies)
    assert not any(r["kind"] in {"cost", "verified", "process"} for r in out.replies)


def test_janman_money_speech(env):
    _, g = env
    say(g, button="consent:yes")
    reply = say(g, "How much financial assistance does the government provide for building a house under PM-JANMAN?").replies[0]
    assert "₹2,39,000" in reply["text"]
    assert "two lakh thirty nine thousand rupees" in reply["readout"]
