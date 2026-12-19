import pytest

from tests.test_graph import env, say, case, texts


@pytest.mark.parametrize("question",["I missed the survey. What can I do now?", "I was not surveyed, how do I apply?", "mera survey nahi hua", "मेरा सर्वे छूट गया है"])
def test_after_payment(env, question):
    svc,g=env
    say(g,button="consent:yes")
    before=case(svc)
    say(g,"How do I apply under PM-JANMAN and which papers will I need?")
    result=texts(say(g,"How much money will I get and who sends it?"))
    assert "₹2,39,000" in result and "Ministry of Rural Development" in result and "bank account" in result,result
    result=texts(say(g,question))
    assert "correction survey" in result and "Tripura" not in result and "http" not in result,result
    assert case(svc).facts_pending==before.facts_pending


def test_change_scope(env):
    _,g=env
    say(g,button="consent:yes")
    assert "objection" in texts(say(g,"I missed the PMAY-G survey. What should I do next?"))
    assert "Telangana State Housing Corporation" in texts(say(g,"Who sends the Indiramma Indlu payments?"))
    assert "Praja Palana" in texts(say(g,"What if I missed the survey?"))
