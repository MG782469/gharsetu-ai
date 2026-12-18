from app.voice.readout import spoken_turn
from tests.test_graph import env, say


def test_readout_web_turn(env):
    _, g = env
    say(g, button="lang:hi")
    card = say(g, button="consent:yes").replies[0]
    assert card["readout_lang"] == "hi"
    assert "घर" in card["readout"]


def test_readout_cost():
    cards = [{"kind": "cost", "text": "cost", "data": dict(total_inr=500000, low_inr=400000,
              high_inr=600000, gap_inr=30000)}, {"kind": "any_query", "text": "more?"}]
    for hi in (True, False):
        result = spoken_turn(cards, hi)
        assert "more?" not in result
        assert all(str(n) in result for n in cards[0]["data"].values())


def test_readout_text():
    cards = [{"kind":"case_answer", "text":"**EMI** ₹1,20,000. Source: https://test.example/"},
             {"kind":"any_query", "text":"Any questions?"}]
    assert spoken_turn(cards, False) == "E M I 120000 rupees"
    assert spoken_turn([dict(kind="voice_preview", text="Check", data={"heard":"मेरा गाँव"})],True) == "मेरा गाँव"
    assert "40000 रुपये बचत" in spoken_turn([dict(kind="readback",text="Maine likha: ₹40,000 bachat")],True)


def test_readout_pending():
    p = dict(readiness_pct=80, checks=[("item", n != 2) for n in range(5)])
    cards = [dict(kind="passport", text="status", data={"passport":p})]
    assert "80 percent. Still pending: name matching." in spoken_turn(cards,False)
    assert "नाम का मिलान" in spoken_turn(cards,True)


def test_hindi_failure_preview(env):
    from app.agents.graph import build_graph, run_turn
    from app.ai.llm import FakeLLM
    from app.channel.whatsapp import Inbound
    from app.voice.audio import AudioError
    from tests.test_graph import NOW

    def silent(*args):
        raise AudioError("silent")

    svc, _ = env
    g = build_graph(svc, FakeLLM({}), silent, None)
    say(g, button="lang:hi")
    say(g, button="consent:yes")
    result = run_turn(g, Inbound("quiet", "u1", NOW, "audio", media=b"x",
                                 mime="audio/wav", channel="web", preview_voice=True))
    card = result.replies[0]
    assert card["text"].startswith("Awaaz")
    assert "आवाज़ नहीं सुनाई दी" in card["readout"]
    assert card["readout_lang"] == "hi"


def test_spoken_hindi_prompts():
    import re
    from app.voice.readout import VOICE_PROMPTS, QUESTIONS
    for reason in VOICE_PROMPTS:
        card = dict(kind="voice_failed", text="Roman Hindi", data={"voice_reason":reason})
        assert spoken_turn([card], True) == VOICE_PROMPTS[reason]
        assert spoken_turn([card], False) == "Roman Hindi"
    for text in [*QUESTIONS.values(), *VOICE_PROMPTS.values()]:
        assert not re.search("[a-zA-Z]", text)
