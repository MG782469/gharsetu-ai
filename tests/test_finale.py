"""Regression checks for the family journey. No provider keys or network required."""
import pytest
from app.domain.catalog import CATALOG, CORE, eligible_choice, local_options
from app.domain.cashflow import scheme_inflows
from app.domain.models import Facts
from app.domain.states import state_code
from app.ai.housing_qa import answer
from tests.test_api import make, post_text
from tests.test_graph import env, say, case, _intake, texts


@pytest.mark.parametrize("key", [k for k,d in CATALOG.items() if d["state"]!="IN"])
def test_directory_by_state(key):
    d = CATALOG[key]
    assert len({r["state"] for r in CATALOG.values()} - {"IN"}) == 28
    assert state_code(d["region"]) == state_code(d["hindi"]) == d["state"]
    assert eligible_choice(Facts(state=d["region"]),key)
    assert not eligible_choice(Facts(state="Unknown"),key)
    assert d["office"] and d["source"].startswith("https://") and d["fit"] and d["hi"]
    if key not in CORE:
        assert sum(scheme_inflows(key)) == 0


def test_exclusions():
    assert "BLC" in local_options(Facts(household_income_month_inr=25000))
    assert "BLC" not in local_options(Facts(household_income_month_inr=25001))
    assert "JANMAN" not in local_options(Facts(house_condition="pucca"))
    assert "S-UK" not in local_options(Facts(state="UK",prior_housing_benefit=True))
    assert sum(scheme_inflows("PMAY-G",high_region=True))==130000


def test_choices_and_change(env):
    svc,g=env
    _intake(g)
    assert "Abua" in texts(say(g,button="qa:compare"))
    assert "PM-JANMAN" in texts(say(g,button="qa:options"))
    say(g,button="scheme:S-KL")
    assert case(svc).scheme_choice is None
    say(g,button="scheme:JANMAN")
    assert case(svc).scheme_choice=="JANMAN"
    assert "₹2 lakh" in texts(say(g,"How much money will I avail through this yojna, and where will I get it from?"))
    say(g,"change scheme")
    say(g,button="scheme:SELF")
    assert case(svc).scheme_choice=="SELF"
    assert not svc.passport(case(svc).id).scheme_status


def test_family_own_qr(tmp_path):
    client,_,_=make(tmp_path)
    path="/api/channel/passport"
    headers={"X-Session-Id":"sess-1"}
    post_text(client,"hello")
    assert client.post(path,headers=headers).status_code==404
    client.post("/api/channel/inbound",json={"msg_id":"yes","button_id":"consent:yes"},headers=headers)
    assert client.post(path,headers={"X-Session-Id":"other"}).status_code==404
    response=client.post(path,headers=headers)
    assert response.headers["cache-control"]=="no-store"
    payload=response.json()
    assert set(payload)=={"short_url","qr_svg","case_version"}
    assert "<svg" in payload["qr_svg"]
    assert client.get(payload["short_url"]).status_code==200
    code=payload["short_url"].split("/")[-1]
    signed=client.get("/api/credential/"+code).json()
    result=client.post("/api/credential/verify",json=signed).json()
    assert result["valid"] and result["current"]


def test_list_and_payment_do_not_advance_cost(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:PMAY-G")
    for sample in (b"AADHAAR",b"LAND2",b"PANCARD"):
        say(g,image=sample)
    say(g,button="cost:start")
    before=case(svc)
    for q,needle in [
        ("What should I do if my name is not included in the PMAY-G beneficiary list?","objection"),
        ("How much money will I avail through this yojna, and where will I get it from?","direct transfer"),
        ("नाम सूची में नहीं है क्या करूँ?","Gram Panchayat"),
        ("kitna paisa milega?","₹1,20,000"),
        ("What is the deadline?","cannot confirm")]:
        response=say(g,q).replies[0]
        assert response["kind"]=="scheme_info" and needle in response["text"],response
        assert case(svc).facts_pending==before.facts_pending and case(svc).version==before.version
    assert "Abua" not in answer(before,"eligibility?",True)["draft_hi"]


def test_no_scheme_no_application(env):
    svc,g=env
    _intake(g)
    svc.update_facts(case(svc).id,Facts(savings_inr=500000,investable_inr=500000),"test")
    say(g,button="scheme:SELF")
    for sample in (b"AADHAAR",b"LAND2",b"PANCARD"):
        say(g,image=sample)
    say(g,button="cost:start")
    for value in ("Sundarpur, Ranchi","834006","gaon","250","1"):
        out=say(g,value)
    assert "No grant counted" in texts(out)
    assert any(r["kind"]=="private_ready" for r in out.replies),texts(out)
    version=case(svc).version
    assert say(g,button=f"private:{version}").replies[0]["kind"]=="private_start"
    assert say(g,button=f"private:{version}").replies[0]["kind"]=="error"
    assert not svc.done_versions(case(svc).id,"submit_scheme_application")


def test_urban_rural_gating():
    rural=Facts(build_location="Bero village, Ranchi")
    urban=Facts(build_location="Kochi city, Kerala")
    assert not eligible_choice(rural,"BLC")
    assert not eligible_choice(urban,"PMAY-G")
    assert eligible_choice(urban,"BLC")


def test_kerala_chat_and_comparison(env):
    svc,g=env
    say(g,button="consent:yes")
    say(g,"Kochi city, Ernakulam, Kerala")
    for amount in ("15000","50000","40000"):
        say(g,amount)
        out=say(g,button="confirm:yes")
    assert "LIFE Mission" in texts(out)
    assert "LIFE Mission" in texts(say(g,button="qa:compare:S-KL"))
    say(g,button="scheme:S-KL")
    assert case(svc).scheme_choice=="S-KL"
    result=say(g,"How much assistance will I get?")
    assert "LIFE Mission" in texts(result) and "1,20,000" not in texts(result)
    assert svc.passport(case(svc).id).scheme_status[0]["assistance_inr"]==0


def test_qna_shortcuts_and_abua_scope(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:AAY")
    assert len(say(g,button="qa:ask").replies[0]["buttons"])==3
    for action, expected in [("amount","₹2,00,000"),("apply","block"),("docs","passbook")]:
        result=say(g,button="qa:"+action).replies[0]
        assert expected in result["text"] and result["data"]["citations"]
        assert "₹1,20,000" not in result["text"]


def test_pending_contribution_survives_question(env):
    svc,g=env
    say(g,button="consent:yes")
    say(g,"Sundarpur, Ranchi, Jharkhand")
    say(g,"9000")
    pending=case(svc).facts_pending
    assert pending["facts"]
    assert say(g,"PMAY-G income limit?").replies[0]["kind"]=="scheme_info"
    assert case(svc).facts_pending==pending
    say(g,button="confirm:yes")
    assert case(svc).facts.household_income_month_inr==9000
