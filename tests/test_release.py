"""Cross-feature tests for financial decisions, browser isolation and reply delivery."""
import pytest
from fastapi.testclient import TestClient

from app.domain.models import DocFields, Facts
from app.service import APPLY, NotReady
from tests.test_api import make
from tests.test_roles import login, web_case_with_mismatch


def pending(tmp_path, months=6):
    client, _, app = make(tmp_path)
    svc = app.state.service
    cid = web_case_with_mismatch(client, app)
    svc.add_document(cid, DocFields("land_record", name="Ramesh Lal", village="Sundarpur",
                                  owner_status="self", confidence=0.95), "corrected.png")
    svc.update_facts(cid, Facts(savings_inr=40000, state="JH"), "family")
    svc.run_screening(cid, final=True)
    svc.choose_scheme(cid, "PMAY-G")
    svc.plan_cost(cid, "2_room_basic")
    svc.plan_funding(cid)
    svc.choose_funding(cid, "shg_loan", months=months)
    return svc, cid, client


def test_no_application_while_loan_is_pending(tmp_path):
    svc, cid, c = pending(tmp_path)
    for fn in [lambda: svc.approve(cid, APPLY, "family"), lambda: svc.execute(cid, APPLY)]:
        with pytest.raises(NotReady):
            fn()
    assert c.post(f"/api/cases/{cid}/approve", json={"action": APPLY, "assisted_consent": True}).status_code == 409
    assert svc.passport(cid).readiness_pct == 80
    assert not svc.repo.executed(cid)
    svc.sanction_loan(cid)
    d = c.get(f"/api/cases/{cid}").json()
    assert not d["can_apply"] and d["money"]["arranged"] and d["passport"]["readiness_pct"] == 100
    assert "baaki" not in d["cash"]["assumptions"][-1]
    assert "Manzoor" in svc.pack(cid).cash["loan_state"]


def test_savings_change_invalidates_pending_quote(tmp_path):
    svc, cid, _ = pending(tmp_path)
    svc.update_facts(cid, Facts(savings_inr=20000), "family")
    with pytest.raises(ValueError):
        svc.sanction_loan(cid)
    assert svc.funding_state(svc.repo.get_case(cid))["gap_inr"] == 55000
    assert svc.passport(cid).readiness_pct == 80
    svc.choose_funding(cid, "shg_loan")
    assert svc.cash(svc.repo.get_case(cid)).loan_inr == 55000


def test_sanctioned_amount_is_fixed_and_new_shortfall_blocks_apply(tmp_path):
    svc, cid, _ = pending(tmp_path)
    svc.sanction_loan(cid)
    svc.update_facts(cid, Facts(savings_inr=20000), "family")
    state = svc.funding_state(svc.repo.get_case(cid))
    assert state["loan_inr"] == 35000 and state["gap_inr"] == 20000 and not state["arranged"]
    assert svc.passport(cid).readiness_pct == 80
    with pytest.raises(NotReady):
        svc.approve(cid, APPLY, "family")
    with pytest.raises(ValueError):
        svc.choose_funding(cid, "shg_loan")


def test_changed_instalment_cannot_trigger_incorrect_sanction(tmp_path):
    svc, cid, _ = pending(tmp_path)
    svc.report_instalment(cid, 3, received=False)
    with pytest.raises(ValueError):
        svc.sanction_loan(cid)
    assert svc.passport(cid).readiness_pct < 100


def test_replies_survive_reopen_and_ack_only_deletes_seen_prefix(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    headers = {"X-Session-Id": "fam-1"}
    app.state.service.repo.enqueue_reply(cid, {"text": "one"})
    oid = c.get("/api/channel/poll?after=0", headers=headers).json()["replies"][0]["oid"]
    c2, _, app2 = make(tmp_path)
    assert c2.get("/api/channel/poll?after=0", headers=headers).json()["replies"][0]["oid"] == oid
    app2.state.service.repo.enqueue_reply(cid, {"text": "two"})
    left = c2.get(f"/api/channel/poll?after={oid}", headers=headers).json()["replies"]
    assert [x["text"] for x in left] == ["two"]
    assert c2.get("/api/channel/poll?after=invalid", headers=headers).status_code == 400
    app2.state.service.erase_case(cid)
    assert app2.state.service.repo.read_replies(cid, 0) == []


def test_two_browsers_have_independent_roles_cases_and_reset(tmp_path):
    a, _, app = make(tmp_path, DEMO_PUBLIC=True)
    b = TestClient(app)
    def ids(c):
        return {x["id"] for x in c.get("/api/cases").json()["cases"]}
    for c in [a, b]:
        c.get("/chat")
        c.post("/api/channel/inbound", headers={"X-Session-Id": "same-session"},
               json={"msg_id": "same-message", "button_id": "consent:yes"})
    ia, ib = ids(a), ids(b)
    assert len(ia) == len(ib) == 3 and ia.isdisjoint(ib)
    code = a.post("/api/role/login", json={"role": "bank"}).json()["demo_code"]
    login(b, "bank")
    assert a.post("/api/role/verify", json={"role": "bank", "code": code}).status_code == 200
    for cid in ib:
        assert a.get(f"/api/cases/{cid}").status_code == 404
        assert a.get(f"/pack/{cid}").status_code == 404
    assert a.post("/api/demo/reset-all", headers={"X-Session-Id": "same-session"}).status_code == 200
    assert ids(b) == ib and len(ids(a)) == 2
    assert b.post("/api/demo/reset-all").status_code == 200


def test_bank_summary_includes_loan_disclosure(tmp_path):
    _, cid, c = pending(tmp_path)
    c.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=login(c, "bank"))
    replies = c.get("/api/channel/poll?after=0", headers={"X-Session-Id": "fam-1"}).json()["replies"]
    assert "SHG amount and sanction status" in replies[-1]["text"]


def test_reconfirm_contribution_after_savings_change(tmp_path):
    svc, cid, _ = pending(tmp_path)
    svc.update_facts(cid, Facts(investable_inr=40000), "family")
    svc.update_facts(cid, Facts(savings_inr=20000), "family")
    assert svc.cash(svc.repo.get_case(cid)) is None
    assert svc.passport(cid).readiness_pct < 100
    svc.update_facts(cid, Facts(investable_inr=20000), "family")
    assert svc.cash(svc.repo.get_case(cid)).max_shortfall_inr == 55000


def test_document_missing_name_does_not_pass(tmp_path):
    svc, cid, _ = pending(tmp_path)
    svc.add_document(cid, DocFields("aadhaar", confidence=0.99), "missing.png")
    assert svc.name_problems(svc.repo.get_case(cid))
    assert not svc.passport(cid).checks[2][1]


def test_old_worker_screen_needs_new_review(tmp_path):
    svc, cid, c = pending(tmp_path)
    old = svc.repo.get_case(cid).version
    svc.sanction_loan(cid)
    response = c.post(f"/api/cases/{cid}/approve", json={"action": APPLY, "assisted_consent": True, "version": old})
    assert response.status_code == 409


def test_synthetic_reader_only_accepts_exact_bundled_files():
    from pathlib import Path
    from app.demo_samples import sample_fields
    image = (Path(__file__).resolve().parents[1] / "demo_assets" / "land_record_corrected.png").read_bytes()
    assert sample_fields(image).name == "Ramesh Lal"
    assert sample_fields(image[:-1]) is None
    assert sample_fields(b"unknown") is None


def test_ineligible_selection_cannot_keep_old_inflows(tmp_path):
    svc, cid, _ = pending(tmp_path)
    svc.update_facts(cid, Facts(govt_employee_in_family=True), "family")
    assert svc.cash(svc.repo.get_case(cid)) is None
    with pytest.raises(ValueError):
        svc.choose_scheme(cid, "PMAY-G")


@pytest.mark.parametrize("pin", [None, "", "-", "834", "000000", "badpin", "834006"])
def test_no_false_location_markup(pin):
    from app.domain.cost import site_factor, estimate
    assert estimate("g_plus", floors=1, factor=site_factor(pin, 1)).total_inr == 155000


def test_pending_gap_preserves_labour_and_excludes_unsanctioned_funds():
    from app.domain.cashflow import plan_with, scheme_inflows
    from app.domain.cost import estimate
    costs = [s.cost_inr for s in estimate("g_plus", floors=1).stages]
    args = (40000, costs, scheme_inflows("PMAY-G"), {"own_labour": 0, "shg_loan": 19000})
    p = plan_with(*args)
    assert (p.pending_gap_inr, p.max_shortfall_inr, p.loan_emi_inr) == (18500, 0, 3357)
    assert plan_with(*args, sanctioned=True).pending_gap_inr is None


def test_english_bank_card_and_server_gate(tmp_path):
    svc, cid, client = pending(tmp_path)
    card = next(k for k in client.get("/api/role/inbox?lang=en", headers=login(client, "bank")).json()["cards"]
                if k["case_id"] == cid)
    assert card["status"]["label"] == "Waiting for consent"
    assert card["actions"][0]["label"] == "Request readiness summary"
    assert len(card["rows"]) == 1
    svc.sanction_loan(cid)
    for fn in (lambda: svc.approve(cid, APPLY, "family"), lambda: svc.execute(cid, APPLY)):
        with pytest.raises(NotReady):
            fn()


def test_term_survives_reload_and_sanction(tmp_path):
    svc, cid, _ = pending(tmp_path, months=12)
    before = svc.cash(svc.repo.get_case(cid))
    assert before.loan_months == 12 and before.pending_gap_inr
    assert before.loan_emi_inr == round(before.loan_inr * 1.12 / 12)
    svc.sanction_loan(cid)
    after = svc.cash(svc.repo.get_case(cid))
    assert after.loan_months == 12 and after.pending_gap_inr is None
    assert after.loan_emi_inr == before.loan_emi_inr


def test_bank_pending_explains_approval_in_both_languages(tmp_path):
    svc, cid, client = pending(tmp_path, months=12)
    bank = login(client, "bank")
    family = {"X-Session-Id": "fam-1"}
    assert client.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=bank).is_success
    asks = client.get("/api/channel/poll", headers=family).json()["replies"]
    button = next(b["id"] for r in asks for b in r.get("buttons", []) if b["id"].startswith("approve:share_readiness_pack"))
    client.post("/api/channel/inbound", json={"button_id": button}, headers=family).raise_for_status()
    for lang, label, hidden in [("en", "Pending decision", "Open problems"), ("hi", "Faisla baaki", "Rukawat")]:
        cards = client.get(f"/api/role/inbox?lang={lang}", headers=bank).json()["cards"]
        fields = dict(next(c["rows"] for c in cards if c["case_id"] == cid))
        assert "SHG" in fields[label] and hidden not in fields


def test_home_head_probe(tmp_path):
    client, _, _ = make(tmp_path)
    assert client.head("/").status_code == 200
