import pytest

from app.ai.housing_qa import answer
from app.domain.catalog import CATALOG
from tests.test_graph import env, say, case, texts


def test_family_question_preserves_plan(env):
    svc, g = env
    say(g, button="consent:yes")
    before = case(svc)
    first = texts(say(g, "Who can apply for Basava Vasathi Yojane?"))
    assert "single women" in first and "work order" not in first, first
    reply = texts(say(g, "My husband passed away, and I have two children. Can I apply for a housing scheme?"))
    assert "husband" in reply and "children" in reply and "own plot" in reply, reply
    assert "http" not in reply and "work order" not in reply
    steps = texts(say(g, "How can I apply?"))
    assert "work order" in steps and "children" not in steps, steps
    after = case(svc)
    assert before.facts == after.facts and before.scheme_choice == after.scheme_choice
    assert before.facts_pending == after.facts_pending


@pytest.mark.parametrize("q,expected", [
    ("I lost my husband. Can I apply?", "widow"),
    ("Mere pati guzar gaye aur mere do bachche hain. Kya apply kar sakti hu?", "children"),
    ("मेरे पति की मृत्यु हो गई। क्या मैं आवेदन कर सकती हूँ?", "widow"),
    ("I am a widower. Can I apply?", "women"),
    ("I am a widow without land. Can I apply?", "landless"),
    ("Can I apply as an ex-serviceman?", "women"),
    ("I have a disability. Can I apply?", "women"),
    ("Can I apply?", "eligibility"),
    ("I am a widow. How do I apply?", "apply"),
])
def test_basava(env, q, expected):
    svc, g = env
    say(g, button="consent:yes")
    result = answer(case(svc), q, False, scope="S-KA")
    assert expected in result["evidence_topics"], result
    if expected != "apply":
        assert "apply" not in result["evidence_topics"]
    assert result["citations"] and "http" not in result["draft_hi"]


def test_scope(env):
    svc, g = env
    say(g, button="consent:yes")
    for key in CATALOG:
        result = answer(case(svc), "My husband passed away. Can I apply?", True, scope=key)
        assert "apply" not in result["evidence_topics"]
        assert all(c["title"] == CATALOG[key]["name"] for c in result["citations"])
        if key != "S-KA":
            assert "Karnataka" not in result["draft_hi"]
    assert "death" in answer(case(svc), "The beneficiary died. What about the legal heir?", True, scope="BLC")["evidence_topics"]
