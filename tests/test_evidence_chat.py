import pytest
from app.ai.housing_qa import answer
from app.domain.catalog import CATALOG, eligible_choice
from app.domain.models import Facts
from tests.test_graph import env, say, case, texts, _intake

QUESTIONS=[
    "How can I check whether my family is eligible for benefits under PM-JANMAN?",
    "How can I apply for a house under PM-JANMAN, and what documents are required?",
    "How much financial assistance does the government provide for building a house under PM-JANMAN?",
]

@pytest.mark.parametrize("stage",["start","selected","other"])
def test_real_turns(env,stage):
    svc,g=env
    if stage=="start":
        say(g,button="consent:yes")
    else:
        _intake(g)
        say(g,button="scheme:"+("JANMAN" if stage=="selected" else "PMAY-G"))
    before=case(svc)
    for q,expected in zip(QUESTIONS,[["PVTG","pucca","government employee","Awaas+"],["Gram Panchayat","Aadhaar","passbook","certificate"],["₹2,00,000","₹27,000","₹12,000","₹2,39,000"]]):
        out=say(g,q)
        t=texts(out)
        assert all(a in t for a in expected),t
        assert "https://" not in t and out.replies[0]["data"]["citations"][0]["source_url"].startswith("https://")
        if q!=QUESTIONS[2]:
            assert "₹" not in t
    assert "bank account" in texts(say(g,"Where will I receive it?"))
    assert "PVTG" in texts(say(g,"What is PVTG?"))
    assert case(svc).scheme_choice==before.scheme_choice
    assert case(svc).facts_pending==before.facts_pending

def test_hindi_and_more(env):
    svc,g=env
    say(g,button="lang:hi")
    say(g,button="consent:yes")
    assert "तैयारी" in texts(say(g,"मेरा स्टेटस बताओ")) or "taiyaari" in texts(say(g,"mera status batao"))
    t=texts(say(g,"पीएम जनमन में कौन पात्र है?"))
    assert "सरकारी नौकरी" in t and "₹" not in t,t
    assert "आधार" in texts(say(g,"और आवेदन के लिए क्या कागज़ चाहिए?"))
    assert "₹2,39,000" in texts(say(g,"kitna paisa milega?"))
    a=texts(say(g,"aur batao"))
    b=texts(say(g,"aur batao"))
    assert a!=b and "https://" not in a+b,(a,b)

def test_verified_pages(env):
    svc,g=env
    say(g,button="consent:yes")
    assert not eligible_choice(Facts(govt_employee_in_family=True),"JANMAN")
    for key,question,word in [
        ("BLC","Can I sell the house?","five years"),
        ("PMAY-G","How long to complete construction?","12 months"),
        ("S-HR","What is the plot size?","50 square yards"),
        ("JANMAN","How much is for the toilet?","₹12,000"),
        ("JANMAN","What is the income limit?","salary cutoff"),
    ]:
        result=answer(case(svc),question,True,scope=key)
        assert word in result["draft_hi"],result
        assert "#page=" in result["citations"][0]["source_url"]
    for key,d in CATALOG.items():
        assert d["evidence"],key
        for p in d["evidence"].values():
            assert p["en"] and p["hi"] and p["source"].startswith("https://")


@pytest.mark.parametrize("key",list(CATALOG))
def test_every_scheme_has_page_evidence(env,key):
    svc,g=env
    say(g,button="consent:yes")
    record=CATALOG[key]
    topics=[t for t,x in record["evidence"].items() if ".pdf" in x["source"] and "#page=" in x["source"]]
    assert topics
    for topic in topics:
        for english in (True,False):
            result=answer(case(svc),"SC" if key=="S-KL" else "",english,scope=key,requested_topics=[topic])
            item=record["evidence"][topic]
            assert item["en" if english else "hi"] in result["draft_hi"]
            assert item["source"] in [c["source_url"] for c in result["citations"]]


def test_pm_short_followups(env):
    svc,g=env
    say(g,button="consent:yes")
    say(g,QUESTIONS[0])
    for question,needle in [("Documents?","passbook"),("What if I am landless?","Landlessness"),
                            ("How many instalments?","local schedule"),
                            ("What about the toilet?","₹12,000"),("What about wages?","₹27,000")]:
        t=texts(say(g,question))
        assert needle in t and "PM-JANMAN" in t,t


def test_retrieval_with_distinctive_terms():
    from app.ai.scheme_search import rank
    d=CATALOG["JANMAN"]
    assert rank("bank passbook",d["evidence"],d["name"])=="documents"
    assert rank("purple umbrella",d["evidence"],d["name"]) is None


def test_readout_financial_numbers():
    from app.voice.readout import spoken_card
    spoken=spoken_card(dict(kind="scheme_info",text="PM-JANMAN housing\n₹2 lakh (₹2,00,000).\n₹27,000 MGNREGS.\nSource: https://example.org"),False)
    assert "2 lakh rupees" in spoken and "200000" not in spoken
    assert "27000 rupees" in spoken and ".." not in spoken and "https" not in spoken
