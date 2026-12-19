"""Reworded forms of the 30 listed scheme questions, in English, Hinglish and Hindi."""
import pytest

from app.ai import scheme_faq as faq
from tests.test_graph import case, env, say, texts

REWORDED = [
    ("objective", "What is the aim of PMAY-G?"), ("objective", "is yojana ka uddeshya kya hai"),
    ("agency", "Which ministry runs PMAY-G?"), ("agency", "इस योजना को कौन सा मंत्रालय चलाता है?"),
    ("target", "Who will get benefit from this yojana?"), ("target", "इसका फायदा किसे मिलेगा?"),
    ("coverage", "kya ye yojana poore bharat mein hai"),
    ("eligibility", "who qualifies for BLC?"), ("eligibility", "इस योजना के लिए पात्र कौन है?"),
    ("income", "income ki seema kitni hai"), ("income", "आय की सीमा कितनी है?"),
    ("area", "Can village and city people both apply?"),
    ("house", "If I already have a house can I still apply?"),
    ("documents", "What papers do I need for PMAY-G?"), ("documents", "आवेदन के लिए कौन से कागज चाहिए?"),
    ("aadhaar", "kya aadhar card zaroori hai"), ("income_proof", "क्या आय प्रमाणपत्र चाहिए?"),
    ("food_card", "Do I need a ration card?"), ("missing_docs", "I don't have all documents, what should I do?"),
    ("apply", "aavedan kaise kare"), ("online", "Can I apply through the website?"),
    ("offline", "offline aavedan kahan jama kare"), ("fee", "Do I have to pay any fee to apply?"),
    ("deadline", "aakhri tareekh kab hai"), ("amount", "How much money will I get?"),
    ("payment", "क्या पैसा बैंक खाते में आएगा?"), ("type", "ye loan hai ya anudan"),
    ("instalments", "paisa kitni kist mein milega"), ("release", "मंजूरी के बाद पैसा कब मिलेगा?"),
    ("tracking", "How do I check the status of my application?"), ("list", "suchi mein naam kaise dekhe"),
    ("rejection", "My application got rejected, what now?"), ("complaint", "Where do I file a grievance?"),
    ("contact", "मदद के लिए किससे संपर्क करें?"),
]

NOT_FAQ = ["My husband passed away. Can I apply?", "Can I apply without a phone?", "Why is my readiness low?",
           "My status", "mera status kya hai", "What is my status?", "I earn 25000", "2", "haan", "kaccha ghar",
           "2 kamre", "Ranchi, Jharkhand", "how much will my house cost?", "ghar ka kharcha kitna aayega",
           "How much loan can I get?", "how much emi will I pay?", "compare PMAY-G and BLC", "Can I change my scheme?",
           "what is the interest rate on the loan?", "show my documents", "kitne kamre banenge"]


@pytest.mark.parametrize("topic,question", REWORDED)
def test_reworded_matches_topic(topic, question):
    assert faq.intent(question) is None or faq.intent(question) == topic  # not one of the exact wordings
    assert faq.similar(question) == topic


@pytest.mark.parametrize("text", NOT_FAQ)
def test_answers_and_other_questions_are_not_taken(text):
    assert faq.similar(text) is None


def test_listed_wordings_still_exact():
    for topic, variants in faq.QUESTIONS.items():
        for q in variants:
            assert faq.intent(q) == topic


def test_reworded_answered_in_conversation(env):
    svc, g = env
    say(g, button="consent:yes")
    say(g, "Who is eligible to apply for PM-JANMAN?")
    before = case(svc)
    for question in ("Which ministry runs this?", "income ki seema kitni hai", "Who should I contact for help?"):
        reply = texts(say(g, question))
        assert "couldn't verify" not in reply and "Which housing scheme" not in reply, (question, reply)
    after = case(svc)
    assert after.facts == before.facts and after.scheme_choice == before.scheme_choice
