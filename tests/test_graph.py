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
    assert "dobara" in texts(out).lower()
    assert case(svc).documents == []


def _ramesh_until_funding(svc, g):
    say(g, "namaste")
    say(g, button="consent:yes")
    say(g, "Mera naam Ramesh Lal, Jharkhand. 2 acre sinchit zameen, 40 hazaar bachat")
    say(g, button="confirm:yes")
    out = say(g, "koi gaadi nahi, koi tax nahi, sarkari naukri nahi")
    assert "POTENTIAL_MATCH" in json.dumps(out.results) or "Sambhavit" in texts(out)
    say(g, image=b"AADHAAR")
    out = say(g, image=b"LAND1")
    assert "Ramesh Kumar" in texts(out)
    assert svc.passport(case(svc).id).readiness_pct == 60
    out = say(g, image=b"LAND2")
    assert "Pehle" in texts(out)
    assert svc.passport(case(svc).id).readiness_pct == 80
    say(g, "PMAY wali chunni hai")
    assert "15,00,000" in texts(say(g, "teen manzil ka ghar"))
    assert "1,55,000" in texts(say(g, "do kamre ka ghar"))
    out = say(g, "paise kaafi honge?")
    assert "35,000" in texts(out)
    assert svc.passport(case(svc).id).readiness_pct == 100
    out = say(g, button="fund:shg_loan")
    req = out.replies[-1]
    assert req["type"] == "approval_request"
    return req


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
    assert "Case badal gaya" in texts(out) and out.replies[-1]["type"] == "approval_request"
    assert "SIMULATED" not in texts(out)


def test_unverified_items_in_hindi(env):
    svc, g = env
    say(g, button="consent:yes")
    say(g, "Mera naam Ramesh Lal")
    say(g, button="confirm:yes")
    out = say(g, "koi gaadi nahi")
    assert "instalment_schedule" not in texts(out) and "kisht" in texts(out)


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


def test_one_land_type_asks_about_the_other_once(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "l.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    script = {"understand": {"sirf sinchit": {"intent": "GIVE_FACTS", "language": "hi", "confidence": 0.9,
                                              "facts": {"land_acres_irrigated": 2.0}}}}
    g = build_graph(svc, FakeLLM(script), None, None)
    say(g, button="consent:yes", who="l1")
    say(g, "sirf sinchit 2 acre", who="l1")
    out = say(g, button="confirm:yes", who="l1")
    q = out.replies[-1]
    assert "asinchit" in q["text"] and any(b["id"] == "fact:land_acres_unirrigated:no" for b in q["buttons"])
    out = say(g, button="fact:land_acres_unirrigated:no", who="l1")
    assert case(svc, "l1").facts.land_acres_unirrigated == 0.0
    assert "zameen" not in out.replies[-1]["text"].lower()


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
    assert "1 acre sinchit" in out.replies[-1]["text"]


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


def test_no_approval_offered_or_executed_while_names_blocked(env):
    svc, g = env
    say(g, "namaste")
    say(g, button="consent:yes")
    say(g, "Mera naam Ramesh Lal, Jharkhand. 2 acre sinchit zameen, 40 hazaar bachat")
    say(g, button="confirm:yes")
    say(g, "koi gaadi nahi, koi tax nahi, sarkari naukri nahi")
    say(g, image=b"AADHAAR")
    say(g, image=b"LAND1")
    say(g, "PMAY wali chunni hai")
    say(g, "do kamre ka ghar")
    say(g, "paise kaafi honge?")
    out = say(g, button="fund:shg_loan")
    assert not any(r["type"] == "approval_request" for r in out.replies)
    out = say(g, button=f"approve:submit_scheme_application:{case(svc).version}")
    assert not any(r.get("kind") == "receipt" for r in out.replies)
    assert not svc.repo.executed(case(svc).id)
    # names fixed → approval offered → executes and apply completes
    say(g, image=b"LAND2")
    out = say(g, button="fund:shg_loan")
    req = [r for r in out.replies if r["type"] == "approval_request"]
    assert req
    say(g, button=req[0]["buttons"][0]["id"])
    assert any(t.key == "apply" and t.status.value == "done" for t in case(svc).tasks)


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
    assert "vyast" in t and "saaf nahi" not in t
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
