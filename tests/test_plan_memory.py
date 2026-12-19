import pytest
from app.ai.estimate_input import extract
from app.ai.housing_qa import answer
from app.domain.catalog import CATALOG, mention
from tests.test_graph import env, case, say, texts


def start(g,where):
    say(g,button="consent:yes")
    say(g,where)
    for value in ("9000","50000","40000"):
        say(g,value)
        say(g,button="confirm:yes")
    say(g,button="scheme:SELF")
    for f in (b"AADHAAR",b"LAND2",b"PANCARD"):
        say(g,image=f)
    return say(g,button="cost:start").replies[0]


@pytest.mark.parametrize("where,kind", [("Bero village, Ranchi, Jharkhand 834006","village"),
    ("Ranchi city, Jharkhand 834006","city"),("Bero town, Ranchi, Jharkhand 834006","town")])
def test_collect_once(env,where,kind):
    svc,g=env
    first=start(g,where)
    assert first["data"]["estimate_missing"]==["floor_sqft","desired_floors"],first
    assert case(svc).facts.place_kind==kind
    assert len(say(g,button="status").replies)==1
    say(g,"How much money is given under PM-JANMAN?")
    assert case(svc).facts_pending["_ask"]=="floor_sqft"
    row=say(g,"चार सौ वर्ग फुट, दो मंजिल").replies[0]
    assert row["kind"]=="cost" and row["data"]["area_sqft"]==800,row
    assert say(g,button="cost:start").replies[0]["kind"]=="cost"


def test_combined_form(env):
    svc,g=env
    first=start(g,"Bero, Ranchi, Jharkhand")
    assert first["data"]["estimate_missing"]==["pincode","place_kind","floor_sqft","desired_floors"]
    row=say(g,"PIN 834006, town, 425 sq ft per floor, 2 floors").replies[0]
    assert row["kind"]=="cost" and row["data"]["area_sqft"]==850,row


def test_partial_and_retry(env):
    svc,g=env
    start(g,"Bero, Ranchi, Jharkhand")
    say(g,"834006")
    say(g,"मेरा घर गाँव में है।")
    row=say(g,"2 floors").replies[0]
    assert row["data"]["estimate_missing"]==["floor_sqft"]
    retry=say(g,"total plot 700 sqft").replies[0]
    assert retry["text"]!=row["text"] and not case(svc).facts.floor_sqft
    assert say(g,"three hundred square feet").replies[0]["data"]["area_sqft"]==600


@pytest.mark.parametrize("text",["2 rooms","5 acres","plot area 500 sq ft","700 sq ft total","500 sq ft or 800 sq ft","2 to 3 floors","0 floors","-400 sq ft","how much is 400 sq ft?","6 floors","1.5 floors"])
def test_no_guess(text):
    assert not extract(text,"desired_floors"),text


@pytest.mark.parametrize("k",list(CATALOG))
def test_scope_by_name_and_topic(k,env):
    svc,g=env
    say(g,button="consent:yes")
    name=CATALOG[k]["name"]
    assert mention(name)==[k]
    for q in ["Can I apply if I am a tenant?", "What documents are needed?", "How much will I get?", "Is a phone required?", "Can I apply without land?"]:
        reply=answer(case(svc),name+" "+q,True)
        assert reply["draft_hi"].startswith(name) and "https://" not in reply["draft_hi"]
        assert all(x["title"]==name for x in reply["citations"])


@pytest.mark.parametrize("question,expected",[
    ("Can I apply for PMAY-G if I have no mobile phone?","AwaasSoft"),
    ("Where do I get the PMAY-G sanction order?","QR code"),
    ("PMAY-G without land?","arranging land"),
    ("What if my parents received a house under PMAY-U?","parents"),
    ("Can I build on a small plot under PMAY-U?","committee"),
    ("Can I apply for Basava Vasathi if I am a single woman?","single women"),
    ("How many instalments in MMAY-G?","three direct transfers"),
    ("How long must I live in Maharashtra for Ramai?","15 years"),
    ("What is the income limit under Mukhyamantri Jan Awas Yojana?","2015"),
    ("Mera Ghar Mere Naam without mobile phone?","OTP"),
])
def test_other_cases(env,question,expected):
    _,g=env
    say(g,button="consent:yes")
    t=texts(say(g,question))
    assert expected in t,t


def test_measurements_at_intake(env):
    svc,g=env
    row=start(g,"Bero village, Ranchi, Jharkhand 834006, 350 sq ft per floor, 2 floors")
    assert row["kind"]=="cost",row
    assert row["data"]["area_sqft"]==700
    assert "sq ft" not in case(svc).facts.site_address


def test_bulk_checks_review_and_stale(env):
    from tests.test_graph import _ramesh_until_funding
    svc,g=env
    review=_ramesh_until_funding(svc,g,verified=False)
    say(g,button=review["buttons"][0]["id"])
    row=say(g,button="status:checks").replies[-1]["data"]
    assert len(row["checks"])>=5
    answers=["1" if entry["kind"] in ("house_condition","rooms") else "0" for entry in row["checks"]]
    bid="factset:"+str(row["check_version"])+":"+",".join(answers)
    before=case(svc)
    assert say(g,button=bid+",1").replies[0]["kind"]=="error"
    assert say(g,button=bid).replies[0]["kind"]=="readback"
    assert case(svc).facts==before.facts
    assert say(g,button=bid).replies[0]["kind"]=="error"
    say(g,button="confirm:no")
    assert case(svc).facts==before.facts
    assert say(g,button=bid).replies[0]["kind"]=="readback"
    result=say(g,button="confirm:yes")
    assert result.replies[-1]["kind"]=="approval_request",texts(result)
    assert not svc.done_versions(case(svc).id,"submit_scheme_application")
    assert say(g,button=bid).replies[0]["kind"]=="error"
