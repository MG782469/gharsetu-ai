import pytest
from app.ai import dialogue
from app.ai.llm import GeminiPool
from app.domain.cost import site_price, WAGE_INDEX
from app.domain.catalog import CATALOG
from app.domain.models import Facts
from tests.test_graph import env, say, case, _intake, texts


def test_readiness_during_scheme(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:BLC")
    assert case(svc).scheme_choice=="BLC"
    out=say(g,"what should I do in order to increase the housing readiness")
    assert len(out.replies)==1 and out.replies[0]["kind"]=="case_answer"
    assert "Housing readiness" in texts(out) and "Aadhaar" in texts(out)
    assert "cannot confirm" not in texts(out)


@pytest.mark.parametrize("bad",["50000","51000","-10","10.25","1,00","abc","1e5","40000abc","savings 50000 investment 60000","₹-10","35%"])
def test_money_reset_and_resume(env,bad):
    svc,g=env
    say(g,button="consent:yes")
    say(g,"Sundarpur, Ranchi, Jharkhand")
    for n in ("9000","50000"):
        say(g,n)
        say(g,button="confirm:yes")
    out=say(g,bad)
    assert out.replies[0]["kind"]=="invalid_budget"
    assert case(svc).facts.investable_inr is None
    say(g,"60000")
    before=case(svc)
    say(g,"How much money will I get under PMAY-G and where from?")
    assert case(svc).facts_pending==before.facts_pending and case(svc).version==before.version
    say(g,button="confirm:yes")
    say(g,"30000")
    say(g,button="confirm:yes")
    f=case(svc).facts
    assert (f.savings_inr,f.investable_inr)==(60000,30000)


def test_conversation_change_and_cancel(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:PMAY-G")
    say(g,"How much assistance does Abua Awas provide?")
    assert "Abua" in texts(say(g,"and where do I apply for it?"))
    assert case(svc).scheme_choice=="PMAY-G"
    out=say(g,"switch to Abua Awas")
    token=out.replies[0]["buttons"][0]["id"]
    assert token.startswith("qa:accept-")
    say(g,"how do I improve readiness?")
    say(g,"cancel")
    say(g,button=token)
    assert case(svc).scheme_choice=="PMAY-G"
    say(g,"switch to Abua Awas")
    say(g,"yes")
    assert case(svc).scheme_choice=="AAY"
    say(g,"change location to Kochi city, Ernakulam, Kerala")
    say(g,"yes")
    c=case(svc)
    assert "Kochi" in c.facts.build_location and not c.scheme_choice


def test_state_index():
    assert len(WAGE_INDEX)==28
    for code in WAGE_INDEX:
        d=next(d for d in CATALOG.values() if d["state"]==code)
        name,rate,factor=site_price(Facts(state=d["region"]))
        assert name==d["region"] and rate>0 and factor==1
    assert site_price(Facts(state="Kerala"))[1]>site_price(Facts(state="Jharkhand"))[1]


def test_llm_only_routes(env,monkeypatch):
    svc,g=env
    _intake(g)
    pool=GeminiPool(["test"],"m","e")
    monkeypatch.setattr(pool,"_call",lambda *a,**kw:{"topic":"readiness","amount":999999})
    result=dialogue.respond(case(svc),svc,pool,"What is holding me back?",True,[])
    assert "Housing readiness" in result["draft_hi"] and "999999" not in result["draft_hi"]


def test_labour_and_new_site(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:PMAY-G")
    for sample in [b"AADHAAR",b"LAND2",b"PANCARD"]:
        say(g,image=sample)
    say(g,button="cost:start")
    say(g,"Sundarpur, Ranchi")
    say(g,"834006")
    say(g,button="cost:village")
    say(g,button="cost:250")
    out=say(g,"1")
    token=next(b["id"] for r in out.replies for b in r.get("buttons",[]) if b["id"].startswith("fund:own_labour:v"))
    c=case(svc)
    from app.domain.cashflow import labour_saving
    from app.domain.amounts import format_inr
    before=svc.cash(c).max_shortfall_inr
    saved=sum(labour_saving(s.cost_inr) for s in svc.cost(c).stages)
    out=say(g,button=token)
    after=svc.cash(case(svc)).max_shortfall_inr
    assert before>after
    assert "Estimated labour saving "+format_inr(saved) in texts(out)
    assert f"{format_inr(before)} − {format_inr(before-after)} = {format_inr(after)}" in texts(out)
    say(g,"change location to Kochi city, Ernakulam, Kerala")
    say(g,"yes")
    c=case(svc)
    assert not c.scheme_choice and not svc.cost(c) and not c.funding_choice
    assert not c.facts.pincode
    assert {d.doc_type for d in c.documents}=={"aadhaar","pan_card"}


def test_zero_does_not_request_impossible_amount(env):
    svc,g=env
    say(g,button="consent:yes")
    say(g,"Sundarpur, Ranchi, Jharkhand")
    for amount in ["9000","0"]:
        say(g,amount)
        say(g,button="confirm:yes")
    assert case(svc).facts.investable_inr==0


def test_switch_hinglish_and_context(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:PMAY-G")
    say(g,"How much grant can PMAY-G provide?")
    out=say(g,"And for Abua Awas?")
    assert "Abua" in texts(out) and "₹" in texts(out)
    assert case(svc).scheme_choice=="PMAY-G"
    say(g,"mujhe PMAY-G se Abua Awas mein switch karna hai")
    say(g,"haan")
    assert case(svc).scheme_choice=="AAY"


@pytest.mark.parametrize("question,needle", [
    ("Meri savings kitni hain?", "₹50,000"),
    ("मेरी बचत कितनी है", "₹50,000"),
    ("What scheme am I on?", "PMAY-G"),
    ("Why did you recommend PMAY-G for me?", "Rural household"),
    ("I want to know more about PMAY-G", "₹1,20,000"),
    ("Is this a loan or grant?", "repayable SHG loan"),
    ("How do I change location?", "Change location"),
    ("What if I don't want any scheme?", "₹0"),
    ("Can I build without a scheme?", "₹0"),
    ("Mere paas kya kami hai?", "Housing readiness"),
    ("Is this guaranteed?", "cannot guarantee"),
    ("mera ghar ka budget kaise kam hoga?", "local itemised quotes"),
    ("Mera naam list mein nahi hai, kya karun?", "objection"),
])
def test_information_does_not_edit(env,question,needle):
    svc,g=env
    _intake(g)
    say(g,button="scheme:PMAY-G")
    before=case(svc)
    out=say(g,question)
    assert needle in texts(out)
    assert case(svc).facts_pending==before.facts_pending
    assert case(svc).version==before.version


def test_follow_up_and_explicit_selection(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:PMAY-G")
    say(g,"How much assistance does Abua Awas offer?")
    for q in ["Where should I apply?", "Documents?", "Is this a loan or grant?"]:
        assert "Abua Awas" in texts(say(g,q))
    assert "PMAY-G" in texts(say(g,"What scheme am I on?"))
    out=say(g,"How can I improve my housing readiness and how much money will I get?")
    assert "Housing readiness" in texts(out) and "₹1,20,000" in texts(out)
    assert out.replies[0]["data"]["citations"]


def test_missing_evidence_does_not_guess(env):
    from app.ai.housing_qa import answer
    svc,g=env
    _intake(g)
    doc=answer(case(svc),"Documents required for LIFE Mission?",True)["draft_hi"]
    assert "Local self-government office" in doc and "checklist" in doc
    assert "Aadhaar" not in doc
