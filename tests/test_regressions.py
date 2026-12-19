"""Regressions found by walking the live journey end to end (Dec 2026 test pass)."""
from datetime import datetime
import json
from pathlib import Path

from app.agents.graph import build_graph
from app.ai import fallbacks
from app.ai.llm import FakeLLM
from app.domain.models import DocFields, Facts, TaskStatus
from app.domain.passport import build_passport
from app.domain.photo_check import SAME_PHOTO_BITS, dhash, hamming
from app.domain.rules.engine import screen_all
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository
from tests.test_graph import case, say, texts
from tests.test_roles import login, web_case_with_mismatch
from tests.test_api import make

NOW = datetime(2026, 12, 11, 10, 0)
ASSETS = Path(__file__).resolve().parents[1] / "demo_assets"
YN = ["has_motor_vehicle", "has_mech_farm_equipment", "kcc_limit_inr", "govt_employee_in_family",
      "govt_registered_nonfarm_enterprise", "max_member_income_month_inr", "pays_income_tax",
      "pays_professional_tax", "prior_housing_benefit"]


def _graph(tmp_path, script=None):
    svc = CaseService(SqliteRepository(str(tmp_path / "r.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    return svc, build_graph(svc, FakeLLM(script or {}), None, None)


# ---------- typed answers to the question just asked (no AI needed) ----------
def test_answer_for_reads_rooms_state_condition_and_bare_acres():
    a = fallbacks.answer_for
    assert a("rooms", "2 kamre") == {"rooms": 2} and a("rooms", "ek kamra hai") == {"rooms": 1}
    assert a("rooms", "2 manzil ka ghar") == {} and a("rooms", "bachat 40 hazaar") == {}
    assert a("state", "Jharkhand") == {"state": "JH"} and a("state", "झारखंड") == {"state": "JH"}
    assert a("state", "status") == {} and a("state", "haan") == {}
    assert a("house_condition", "pakki chhat hai") == {"house_condition": "pucca_roof"}
    assert a("land_acres_unirrigated", "1.5") == {"land_acres_unirrigated": 1.5}
    assert a(None, "2") == {}


def test_typed_journey_has_no_dead_ends(tmp_path):
    """Everything typed, no AI: each answer is read against the question just asked."""
    svc, g = _graph(tmp_path)
    say(g, button="consent:yes", who="t1")
    out = say(g, "2 acre sinchit zameen hai", who="t1")  # not an answer to "where?": stored, the place asked again
    assert case(svc, "t1").facts.build_location is None
    say(g, button="confirm:yes", who="t1")
    out = say(g, "hum Sundarpur, Ranchi mein ghar banana chahte hain", who="t1")
    assert case(svc, "t1").facts.build_location and "state" in texts(out).lower()
    say(g, "Jharkhand", who="t1")
    assert case(svc, "t1").facts.state == "JH"
    for amount in ("12 hazaar", "40000", "nothing"):
        say(g, amount, who="t1")
        out = say(g, button="confirm:yes", who="t1")
    f = case(svc, "t1").facts
    assert (f.household_income_month_inr, f.savings_inr, f.investable_inr) == (12000, 40000, 0)
    assert f.max_member_income_month_inr == 12000  # under ₹15,000 for the whole family: no member can be above it
    assert any(r["kind"] == "choose_scheme" for r in out.replies) and "AAY" in texts(out)


# ---------- photos ----------
def test_demo_stage_photos_are_not_taken_for_each_other():
    hashes = [dhash((ASSETS / f"stage_{i}.png").read_bytes()) for i in range(1, 6)]
    for i in range(5):
        for j in range(i + 1, 5):
            assert hamming(hashes[i], hashes[j]) > SAME_PHOTO_BITS, (i + 1, j + 1)


def test_stage_photo_with_unread_stage_never_replaces_earlier_photos(tmp_path):
    svc, _ = _graph(tmp_path)
    c = svc.get_or_create("web", "p1")
    svc.add_document(c.id, DocFields("stage_photo", stage=1, confidence=0.9), "s1")
    svc.add_document(c.id, DocFields("stage_photo", stage=None, confidence=0.9), "s2")
    assert [d.path for d in svc.repo.get_case(c.id).documents] == ["s1", "s2"]


def test_mason_and_block_cards_name_the_thin_evidence_verdict(tmp_path):
    from app import roles
    svc, _ = _graph(tmp_path)
    c = svc.get_or_create("web", "p2")
    svc.record_consent(c.id, "family")
    c = svc.repo.get_case(c.id)
    for t in c.tasks:
        if t.key in ("consent", "land_details", "collect_documents", "verify_names", "scheme_screening",
                     "choose_scheme", "cost_plan", "funding_plan", "apply"):
            t.status = TaskStatus.DONE
    c.documents.append(DocFields("stage_photo", stage=1, confidence=0.9, check={"verdict": "thin_evidence"}))
    svc.repo.save_case(c, c.version)
    rows = dict(roles.view_mason(svc, c)["rows"])
    assert rows["Pichhli photo"] == "GPS nahi"
    assert dict(roles.view_block(svc, c)["rows"])["Photo jaanch"].startswith("GPS nahi")


# ---------- faults, approvals, wording ----------
def test_repeating_a_fault_that_changes_nothing_keeps_the_version(tmp_path):
    svc, _ = _graph(tmp_path)
    c = svc.get_or_create("web", "f1")
    svc.record_consent(c.id, "family")
    svc.inject_fault(c.id, "name_mismatch")
    v = svc.repo.get_case(c.id).version
    ch = svc.inject_fault(c.id, "name_mismatch")
    assert svc.repo.get_case(c.id).version == v and ch.diff_hi == ""


def test_bank_request_reask_stays_about_the_bank(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    bank = login(c, "bank")
    c.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=bank)
    svc = app.state.service
    svc.update_facts(cid, Facts(savings_inr=1000), "test")  # the case changes before the family answers
    v_old = svc.repo.get_case(cid).version - 1
    r = c.post("/api/channel/inbound", json={"msg_id": "b1", "button_id": f"approve:share_readiness_pack:{v_old}"},
               headers={"X-Session-Id": "fam-1"}).json()
    ask = r["replies"][-1]
    assert ask["kind"] == "approval_request" and ask["buttons"][0]["id"].startswith("approve:share_readiness_pack:")


def test_passport_timeline_hides_internal_and_raw_event_names(tmp_path):
    svc, _ = _graph(tmp_path)
    c = svc.get_or_create("web", "e1")
    for _ in range(3):
        svc.log(c.id, "LLM_FALLBACK", {"step": "understand"})
    svc.log(c.id, "PHOTO_FLAGGED", {})
    p = build_passport(svc.repo.get_case(c.id), screen_all(Facts()), None, svc.repo.events(c.id, 30))
    assert "AI fallback" not in p.recent_events and "PHOTO_FLAGGED" not in p.recent_events
    assert p.recent_events[0] == "Photo dekhi jaayegi"


def test_cost_turn_survives_an_unknown_house_type_from_the_ai(tmp_path):
    script = {"understand": {"ghar ka kharcha": {"intent": "ASK_COST", "house_type": "villa", "floors": 99,
                                                 "language": "hi", "confidence": 0.9}}}
    svc, g = _graph(tmp_path, script)
    say(g, button="consent:yes", who="k1")
    out = say(g, "ghar ka kharcha", who="k1")  # early: the open question is asked again, nothing crashes
    assert out.replies and out.replies[-1]["kind"] == "question" and case(svc, "k1").house_type is None


def test_reset_all_needs_the_worker_token_when_the_demo_is_not_public(tmp_path):
    c, _, _ = make(tmp_path, WORKER_TOKEN="w-tok")
    assert c.post("/api/demo/reset-all").status_code == 401


# ---------- round 2: money, consent, verification, reset (external review, Dec 2026) ----------
from tests.test_service import start_ramesh, status  # noqa: E402
from app.domain.models import BlockerType  # noqa: E402
from app.domain.plan import open_blockers  # noqa: E402


def _ramesh_planned(svc):
    cid = start_ramesh(svc)
    svc.run_screening(cid)
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    return cid


def _gap(svc, cid):
    return [t for t in open_blockers(svc.repo.get_case(cid).tasks) if t.blocker.type == BlockerType.FUNDING_GAP]


def test_funding_gap_blocks_where_the_money_first_runs_out(tmp_path):
    svc, _ = _graph(tmp_path)
    cid = _ramesh_planned(svc)
    plan = svc.cash(svc.repo.get_case(cid))
    assert plan.first_shortfall_stage == 2 and plan.max_shortfall_stage == 3 and plan.max_shortfall_inr == 35000
    assert [t.key for t in _gap(svc, cid)] == ["stage_2"]


def test_own_labour_alone_does_not_clear_a_35k_gap(tmp_path):
    svc, _ = _graph(tmp_path)
    cid = _ramesh_planned(svc)
    ch = svc.choose_funding(cid, "own_labour")
    left = svc.cash(svc.repo.get_case(cid)).max_shortfall_inr
    assert 0 < left < 35000 and _gap(svc, cid), "a partial fix must leave the blocker open"
    assert "Ab bhi kami" in ch.diff_hi
    assert svc.funding_options(cid) and all(o["key"] != "own_labour" for o in svc.funding_options(cid))


def test_waiting_to_save_brings_no_money_and_keeps_the_blocker(tmp_path):
    svc, _ = _graph(tmp_path)
    cid = _ramesh_planned(svc)
    opt = next(o for o in svc.funding_options(cid) if o["key"] == "reschedule_stage")
    assert opt["effect_inr"] == 0 and not opt["resolves"]
    svc.choose_funding(cid, "reschedule_stage")
    assert _gap(svc, cid)


def test_shg_loan_closes_the_gap_with_a_fixed_amount_and_an_emi_check(tmp_path):
    svc, _ = _graph(tmp_path)
    cid = _ramesh_planned(svc)
    loan = next(o for o in svc.funding_options(cid) if o["key"] == "shg_loan")
    assert loan["resolves"] and loan["loan_inr"] == 35000 and loan["emi_hard"] is True  # ₹6,183 of ₹9,000 a month
    svc.choose_funding(cid, "shg_loan")
    c = svc.repo.get_case(cid)
    assert not _gap(svc, cid) and svc.cash(c).loan_inr == 35000
    svc.report_instalment(cid, 3, received=False)  # a later delay is not hidden by a silently bigger loan
    assert svc.cash(svc.repo.get_case(cid)).loan_inr == 35000


def test_no_scheme_is_assumed_before_the_family_chooses(tmp_path):
    svc, _ = _graph(tmp_path)
    cid = start_ramesh(svc)
    svc.plan_cost(cid, "2_room_basic")
    c = svc.repo.get_case(cid)
    assert svc.cash(c) is None and svc.pack(cid).scheme["scheme"] == "Abhi chuni nahi"
    import pytest
    with pytest.raises(ValueError, match="scheme"):
        svc.plan_funding(cid)


def test_pack_lists_only_repayment_sources_the_family_gave(tmp_path):
    svc, _ = _graph(tmp_path)
    c = svc.get_or_create("web", "pk")
    svc.record_consent(c.id, "family")
    assert svc.pack(c.id).repayment_sources == []
    svc.update_facts(c.id, Facts(savings_inr=12000), "chat")
    srcs = svc.pack(c.id).repayment_sources
    assert len(srcs) == 1 and "12,000" in srcs[0] and not any("SHG" in x for x in srcs)


def test_bank_sees_no_village_before_haan_and_needs_a_new_haan_after_a_change(tmp_path):
    c, _, app = make(tmp_path)
    svc = app.state.service
    cid = web_case_with_mismatch(c, app)
    bank = login(c, "bank")

    def card():
        return next(x for x in c.get("/api/role/inbox", headers=bank).json()["cards"] if x["case_id"] == cid)
    before = card()
    assert "Sundarpur" not in json.dumps(before) and before["actions"][0]["id"] == "request_pack"
    c.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=bank)
    v = svc.repo.get_case(cid).version
    ask = c.get("/api/channel/poll", headers={"X-Session-Id": "fam-1"}).json()["replies"][-1]
    assert "Aadhaar number, phone, income" in ask["text"] and "largest money gap" in ask["text"]
    c.post("/api/channel/inbound", json={"msg_id": "h1", "button_id": f"approve:share_readiness_pack:{v}"},
           headers={"X-Session-Id": "fam-1"})
    assert card()["actions"][0]["id"] == "passport"
    svc.update_facts(cid, Facts(savings_inr=50000), "chat")  # the case changes after sharing
    after = card()
    assert after["actions"][0]["id"] == "request_pack" and "nayi Haan" in after["status"]["label"]
    c.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=bank)
    v2 = svc.repo.get_case(cid).version
    r = c.post("/api/channel/inbound", json={"msg_id": "h2", "button_id": f"approve:share_readiness_pack:{v2}"},
               headers={"X-Session-Id": "fam-1"}).json()
    assert r["replies"][-1]["kind"] == "receipt" and card()["actions"][0]["id"] == "passport"


def test_verify_explains_failures_in_hindi(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post("/api/credential/verify", json={"jws": "abc"}).json()
    assert not r["valid"] and "GharSetu passport ka code nahi" in r["reason_hi"]


def test_verify_page_accepts_short_links_codes_and_long_links():
    js = (Path(__file__).resolve().parents[1] / "app" / "static" / "verify.html").read_text(encoding="utf-8")
    assert "function checkPasted" in js and "byShortCode" in js and "\\/v\\/" in js


def test_poll_keeps_replies_until_the_phone_confirms_it_saw_them(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    c.post(f"/api/role/cases/{cid}/act", json={"action": "fix_names"}, headers=login(c, "panchayat"))
    h = {"X-Session-Id": "fam-1"}
    first = c.get("/api/channel/poll?after=0", headers=h).json()["replies"]
    assert first and first[0]["oid"]
    again = c.get("/api/channel/poll?after=0", headers=h).json()["replies"]  # the answer was lost: sent again
    assert [x["oid"] for x in again] == [x["oid"] for x in first]
    assert c.get(f"/api/channel/poll?after={first[-1]['oid']}", headers=h).json()["replies"] == []


def test_demo_families_have_their_own_land_records(tmp_path):
    from app.demo_seed import seed
    svc, _ = _graph(tmp_path)
    r, s = seed(svc)
    land = lambda cid: next(d for d in svc.repo.get_case(cid).documents if d.doc_type == "land_record")  # noqa: E731
    assert (land(r).khata_no, land(r).plot_no) != (land(s).khata_no, land(s).plot_no)


def test_offline_shell_is_served_from_the_root(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"] and "respondWith" in r.text


# ---------- round 3: the guided flow the team asked for (English default, Hindi on request) ----------
def _flow_graph(tmp_path):
    from tests.test_graph import SCRIPT
    return _graph(tmp_path, SCRIPT)


def _intake_flow(g, who):
    say(g, button="consent:yes", who=who)
    say(g, "Sundarpur, Ranchi, Jharkhand", who=who)
    for amount in ("9000", "70000", "60000"):
        say(g, amount, who=who)
        out = say(g, button="confirm:yes", who=who)
    return out


def test_flow_order_location_money_then_scheme_choice(tmp_path):
    svc, g = _flow_graph(tmp_path)
    out = say(g, button="consent:yes", who="f1")
    assert "Where do you want to build" in texts(out)
    say(g, "Sundarpur, Ranchi, Jharkhand", who="f1")
    out = say(g, "9000", who="f1")
    assert "income" in texts(out) and any(b["id"] == "confirm:yes" for b in out.replies[-1]["buttons"])
    out = _intake_flow(g, "f2")
    kinds = [r["kind"] for r in out.replies]
    assert "scheme" in kinds and "choose_scheme" in kinds


def test_caste_certificate_only_when_the_scheme_asks(tmp_path):
    svc, g = _flow_graph(tmp_path)
    _intake_flow(g, "c1")
    out = say(g, button="scheme:PMAY-G", who="c1")
    assert "PAN card" in texts(out) and "caste certificate" not in texts(out)
    _intake_flow(g, "c2")
    out = say(g, button="scheme:AAY", who="c2")
    assert "caste certificate" in texts(out)


def test_wrong_pan_name_stops_the_case_until_a_corrected_pan_arrives(tmp_path):
    svc, g = _flow_graph(tmp_path)
    _intake_flow(g, "p1")
    say(g, button="scheme:PMAY-G", who="p1")
    say(g, image=b"AADHAAR", who="p1")
    say(g, image=b"LAND2", who="p1")
    out = say(g, image=b"PANWRONG", who="p1")
    assert "PAN card ('Ramesh Kumar') does not match your Aadhaar ('Ramesh Lal')" in texts(out)
    assert not any(r["kind"] == "process" for r in out.replies)
    out = say(g, image=b"PANCARD", who="p1")
    assert [r["kind"] for r in out.replies][:3] == ["document", "verified", "process"]


def test_cost_estimate_uses_pincode_and_floors_and_explains_itself(tmp_path):
    svc, g = _flow_graph(tmp_path)
    _intake_flow(g, "e1")
    say(g, button="scheme:PMAY-G", who="e1")
    for d in (b"AADHAAR", b"LAND2", b"PANCARD"):
        say(g, image=d, who="e1")
    out = say(g, "How do I apply? Who checks the list?", who="e1")
    assert any(r["kind"] == "scheme_info" and "Source:" not in r["text"] and r["data"]["citations"] for r in out.replies)
    say(g, button="cost:start", who="e1")
    say(g, "Andheri, Mumbai, Maharashtra", who="e1")
    say(g, "400053", who="e1")
    say(g,"city",who="e1")
    say(g,"250 sq ft",who="e1")
    out = say(g, "2", who="e1")
    cost = next(r for r in out.replies if r["kind"] == "cost")
    assert cost["data"]["floors"] == 2 and cost["data"]["rate_inr"] == 1950
    t = cost["text"]
    assert "Maharashtra · city" in t and "Extra floors: +8%" in t and "not a quotation" in t
    assert out.replies[-1]["kind"] == "any_query"
    rural = svc.cost(svc.repo.get_case(case(svc, "e1").id))
    assert rural.total_inr == round(500 * 1950 * 1.08 / 100) * 100


def test_excluded_scheme_cannot_be_chosen(tmp_path):
    svc, g = _flow_graph(tmp_path)
    _intake_flow(g, "x1")
    svc.update_facts(case(svc, "x1").id, Facts(has_motor_vehicle=True), "test")  # PMAY-G excludes this family
    out = say(g, button="scheme:PMAY-G", who="x1")
    assert "not available" in texts(out) and case(svc, "x1").scheme_choice is None


def test_hindi_switch_changes_the_bot_language_and_back(tmp_path):
    svc, g = _flow_graph(tmp_path)
    out = say(g, button="lang:hi", who="h1")  # allowed before consent: a display choice
    assert "Hindi mein" in texts(out) and "sahmati" in texts(out)
    out = say(g, button="consent:yes", who="h1")
    assert "Ghar kahan banana" in texts(out)
    out = say(g, button="lang:en", who="h1")
    assert "Where do you want to build" in texts(out)


# ---------- round 4: questions from the second review ----------
def test_choosing_an_shg_loan_is_not_the_same_as_the_shg_sanctioning_it(tmp_path):
    c, _, app = make(tmp_path)
    svc = app.state.service
    cid = _ramesh_planned(svc)
    svc.choose_funding(cid, "shg_loan")
    state = svc.funding_state(svc.repo.get_case(cid))
    assert state["gap_inr"] == 0 and state["loan_inr"] == 35000 and not state["loan_sanctioned"]
    assert not state["arranged"] and svc.passport(cid).readiness_pct < 100
    import pytest
    with pytest.raises(ValueError):
        svc.sanction_loan(start_ramesh_other(svc), by="bank")  # no loan chosen: nothing to sanction
    svc.sanction_loan(cid, by="bank")
    assert svc.funding_state(svc.repo.get_case(cid))["arranged"]


def start_ramesh_other(svc):
    c = svc.get_or_create("web", "other-family")
    svc.record_consent(c.id, "family")
    return c.id


def test_emi_is_checked_against_the_whole_familys_income(tmp_path):
    svc, _ = _graph(tmp_path)
    cid = _ramesh_planned(svc)  # Ramesh: top earner ₹9,000 a month
    loan = next(o for o in svc.funding_options(cid) if o["key"] == "shg_loan")
    assert loan["emi_hard"] is True  # ₹6,183 is more than 40% of ₹9,000
    svc.update_facts(cid, Facts(household_income_month_inr=20000), "chat")
    loan = next(o for o in svc.funding_options(cid) if o["key"] == "shg_loan")
    assert loan["emi_hard"] is False  # the family as a whole earns ₹20,000: the EMI is 31%


def test_loan_is_rounded_up_to_the_next_thousand_never_down(tmp_path):
    from app.domain.cashflow import loan_needed, scheme_inflows
    costs = [30000, 35000, 30000, 25000, 35000]
    assert loan_needed(40000, costs, scheme_inflows("PMAY-G"), {"own_labour": 0}) == 19000  # gap ₹18,500
    assert loan_needed(40000, costs, scheme_inflows("PMAY-G"), {}) == 35000  # exact thousand: unchanged


def test_bank_phone_sanctions_the_loan_only_after_the_familys_share(tmp_path):
    c, _, app = make(tmp_path)
    svc = app.state.service
    cid = web_case_with_mismatch(c, app)
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", village="Sundarpur", owner_status="self",
                                    confidence=0.9), "l2.png")
    svc.update_facts(cid, Facts(savings_inr=40000, state="JH"), "test")
    svc.run_screening(cid, final=True)
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    svc.choose_funding(cid, "shg_loan")
    bank = login(c, "bank")
    r = c.post(f"/api/role/cases/{cid}/act", json={"action": "sanction_loan"}, headers=bank)
    assert r.status_code == 403  # nothing shared yet: the bank cannot act on the case
    c.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=bank)
    v = svc.repo.get_case(cid).version
    c.post("/api/channel/inbound", json={"msg_id": "s1", "button_id": f"approve:share_readiness_pack:{v}"},
           headers={"X-Session-Id": "fam-1"})
    assert c.post(f"/api/role/cases/{cid}/act", json={"action": "sanction_loan"}, headers=bank).json()["ok"]
    assert svc.funding_state(svc.repo.get_case(cid))["arranged"]
    told = c.get("/api/channel/poll", headers={"X-Session-Id": "fam-1"}).json()["replies"]
    assert any("sanctioned your loan" in x["text"] for x in told)
