import pytest
from app.ai import scheme_faq as faq
from app.ai.housing_qa import answer
from app.domain.catalog import CATALOG
from tests.test_graph import case, env, say, texts


@pytest.mark.parametrize("language", ["en", "hi"])
def test_conversation(env, language):
    svc,g = env
    say(g, button="consent:yes")
    if language == "hi":
        say(g, button="lang:hi")
    before = case(svc)
    say(g,"Who is eligible to apply for PM-JANMAN?")
    problems = []
    for topic, variants in faq.QUESTIONS.items():
        q = variants[int(language=="hi")]
        r = say(g,q)
        expected = faq.render(before, "JANMAN", topic, language=="en", q)["draft_hi"]
        if expected not in texts(r):
            problems.append((topic, texts(r)[:90]))
    assert not problems, str(problems)
    after=case(svc)
    assert before.facts==after.facts and before.facts_pending==after.facts_pending
    assert before.scheme_choice==after.scheme_choice


@pytest.mark.parametrize("key", CATALOG)
def test_both_languages(env,key):
    svc,g=env
    say(g,button="consent:yes")
    c=case(svc)
    assert len(faq.QUESTIONS)==30
    for topic, variants in faq.QUESTIONS.items():
        for i,q in enumerate(variants[:2]):
            assert faq.intent(q)==topic
            result=answer(c,q,i==0,scope=key)
            body=result["draft_hi"]
            assert body.startswith(CATALOG[key]["name"]+"\n") and "http" not in body
            assert result["evidence_topics"][0]==topic
            assert all(ref["title"]==CATALOG[key]["name"] for ref in result["citations"])
            assert len(body.split("\n",1)[1])>10


@pytest.mark.parametrize("key,topic,expected",[
    ("PMAY-G","release","seven working days"),("S-TS","release","basement"),
    ("PMAY-G","income","15,000"),("BLC","income","3 lakh"),("S-TS","payment","direct benefit"),
    ("S-KA","agency","RGHCL"),("JANMAN","coverage","75"),("S-UK","income_proof","Yes"),
    ("S-HR","fee","allotment"),("S-KA","fee","No official"),("S-AR","type","repay"),
    ("BLC","tracking","application ID"),("S-TS","list","Ward Sabha"),("BLC","prior","20 years"),
    ("S-KL","documents","not verified"),("S-MH","amount","No fixed"),
])
def test_specifics(env,key,topic,expected):
    svc,g=env
    say(g,button="consent:yes")
    assert expected in answer(case(svc),faq.QUESTIONS[topic][0],True,scope=key)["draft_hi"]


def test_does_not_capture_personal_details():
    for question in ("My husband passed away. Can I apply?", "Can I apply without a phone?",
                     "Change scheme", "Why is my readiness low?", "My status", "I earn 25000"):
        assert faq.intent(question) is None
    assert faq.intent("PMAY-G: Can I apply online?") == "online"
    assert faq.intent("Do I need an income certificate for Basava Vasathi?") == "income_proof"
    assert faq.intent("अधिक जानकारी या सहायता के लिए मुझे किससे संपर्क करना चाहिए?") == "contact"


def test_no_guessed_scheme(env):
    svc,g=env
    say(g,button="consent:yes")
    assert "Which housing scheme" in texts(say(g,"Is there any application fee?"))
    assert case(svc).scheme_choice is None


def test_distinguish_objective_and_assistance(env):
    svc,g = env
    say(g, button="consent:yes")
    c = case(svc)
    for key in CATALOG:
        for i in range(2):
            purpose = answer(c, faq.QUESTIONS["objective"][i], i == 0, scope=key)
            assert "₹" not in purpose["draft_hi"]
    for key in ("PMAY-G", "BLC", "AAY"):
        assert "₹" in answer(c, faq.QUESTIONS["amount"][0], True, scope=key)["draft_hi"]
