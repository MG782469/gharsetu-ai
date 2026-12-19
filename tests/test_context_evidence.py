import pytest
from tests.test_graph import env, say, case, texts
from app.ai.housing_qa import answer
from app.ai.llm import GeminiPool
from app.ai.dialogue import retrieve_exact
from app.domain.catalog import CATALOG


def select(svc, g):
    say(g,button="consent:yes")
    say(g,"Mulugu village, Mulugu, Telangana")
    for n in ("9000","50000","40000"):
        say(g,n)
        say(g,button="confirm:yes")
    say(g,button="scheme:S-TS")
    assert case(svc).scheme_choice=="S-TS"


def test_screenshot(env):
    svc,g=env
    select(svc,g)
    before=case(svc)
    for q,need in [
        ("Can I apply if I live in a rented house?", "Yes. Families"),
        ("Can I apply if I don’t have a mobile phone?", "contact number"),
        ("How do I check it?", "Search By"),
        ("How to check my application status without mobile?", "Search By"),
        ("And if I have no land?", "L2"),
        ("Who approves it?", "District Collector"),
        ("What is the minimum house size?", "400 square feet"),
        ("How much in the first instalment?", "basement"),
        ("How many installments?", "four stages"),
        ("Which documents are required?", "Food Security Card"),
        ("Can I apply without a ration card?", "substitute"),
        ("Can I apply if I am a single woman?", "widowers"),
        ("Who pays the money?", "bank account"),
        ("Can I apply if I rent and have no phone?", "contact number"),
    ]:
        row=say(g,q).replies[0]
        assert need in row["text"],(q,row)
        assert row["data"]["citations"] and "http" not in row["text"]+row["readout"]
        if "rent and" in q:
            assert "Yes. Families" in row["text"]
    assert before.facts_pending==case(svc).facts_pending
    assert before.scheme_choice==case(svc).scheme_choice


def test_hindi_followups(env):
    svc,g=env
    say(g,button="consent:yes")
    say(g,button="lang:hi")
    for q,t in [("क्या इंदिरम्मा में किराए पर रहने वाला पात्र है?", "किराए"),
                ("mere pas mobile nhi hai", "संपर्क नंबर"),
                ("kiraye pe rehta hu kya apply kar sakta hu", "किराए"),
                ("मेरे पास जमीन नहीं है?", "एल 2")]:
        out=texts(say(g,q))
        assert t in out and "http" not in out,out


def test_scope(env):
    svc,g=env
    say(g,button="consent:yes")
    for key in CATALOG:
        for question in ["Can I apply if I live in a rented house?", "Can I apply if I don't have a mobile phone?"]:
            result=answer(case(svc),question,True,scope=key)
            if key!="S-TS":
                assert "Food Security Card" not in result["draft_hi"]
                if key in ("PMAY-G","S-PB") and "mobile" in question:
                    assert CATALOG[key]["evidence"]["mobile"]["en"] in result["draft_hi"]
                else:
                    assert "could not verify" in result["draft_hi"]
            assert "http" not in result["draft_hi"]


def test_evidence_selection(monkeypatch):
    pool=GeminiPool(["test"],"mock","mock",transport=lambda *a: None)
    ev=CATALOG["S-TS"]["evidence"]
    def verify(prompt,schema,**kw):
        assert "rented house" in prompt and "1234567890" not in prompt
        return {"match":"renter"}
    monkeypatch.setattr(pool,"_call",verify)
    assert retrieve_exact(pool,"my landlord at 1234567890","S-TS",ev,"")=="renter"
    monkeypatch.setattr(pool,"_call",lambda *a,**kw: {"match":"invented"})
    assert retrieve_exact(pool,"test","S-TS",ev,"") is None
