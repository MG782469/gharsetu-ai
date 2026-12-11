import json

from app.ai import fallbacks
from app.ai.llm import FakeLLM, GeminiPool, Intent


class Boom(Exception):
    pass


def failing_transport(calls):
    def t(key, model, contents, config):
        calls.append(key)
        raise Boom("429 RESOURCE_EXHAUSTED")
    return t


def test_all_keys_fail_uses_fallback():
    calls = []
    pool = GeminiPool(["k1", "k2", "k3"], "m", "e", transport=failing_transport(calls))
    u = pool.understand("mera status kya hai", "")
    assert u.fallback is True and u.intent == Intent.ASK_STATUS
    assert calls[:3] == ["k1", "k2", "k3"]


def test_second_key_used_when_first_fails():
    calls = []

    def t(key, model, contents, config):
        calls.append(key)
        if key == "k1":
            raise Boom("503")
        return json.dumps({"intent": "ASK_COST", "facts": {}, "language": "hi", "confidence": 0.9})
    u = GeminiPool(["k1", "k2"], "m", "e", transport=t).understand("kharcha kitna", "")
    assert u.intent == Intent.ASK_COST and u.fallback is False and calls == ["k1", "k2"]


def test_malformed_json_falls_back():
    u = GeminiPool(["k1"], "m", "e", transport=lambda *a: "not json {").understand("kharcha kitna lagega", "")
    assert u.fallback is True and u.intent == Intent.ASK_COST


def test_fallback_amounts_and_land():
    u = fallbacks.understand("mere paas chalis hazaar hai aur 2 acre zameen")
    assert u.facts.savings_inr == 40000
    assert u.facts.land_acres_unirrigated == 2.0 or u.facts.land_acres_irrigated == 2.0
    assert u.intent == Intent.GIVE_FACTS


def test_fallback_house_and_floors():
    u = fallbacks.understand("mujhe teen manzil ka ghar banana hai")
    assert u.floors == 3 and u.house_type == "multi_floor"
    assert fallbacks.understand("do kamre ka ghar chahiye").house_type == "2_room_basic"


def test_fallback_yes_no():
    assert fallbacks.understand("haan").intent == Intent.APPROVE_YES
    assert fallbacks.understand("हाँ जी").intent == Intent.APPROVE_YES
    assert fallbacks.understand("nahi").intent == Intent.APPROVE_NO


def test_reply_guard_rejects_invented_number():
    pool = GeminiPool(["k"], "m", "e", transport=lambda *a: json.dumps({"text": "Aapko ₹99,999 milenge"}))
    result = {"kind": "cost", "draft_hi": "Kharcha ₹1,55,000 (indicative).", "total_inr": 155000}
    assert pool.write_reply(result, "hi", True) == result["draft_hi"]


def test_reply_guard_rejects_forbidden_word():
    pool = GeminiPool(["k"], "m", "e", transport=lambda *a: json.dumps({"text": "Aap eligible hain!"}))
    result = {"kind": "scheme", "draft_hi": "Sambhavit match. Gram Sabha / official verification final hai."}
    assert pool.write_reply(result, "hi", True) == result["draft_hi"]


def test_reply_guard_accepts_good_rephrase():
    good = "Ramesh ji, kharcha lagbhag ₹1,55,000 hoga (indicative)."
    pool = GeminiPool(["k"], "m", "e", transport=lambda *a: json.dumps({"text": good}))
    assert pool.write_reply({"kind": "cost", "draft_hi": "Kharcha ₹1,55,000.", "total_inr": 155000}, "hi", True) == good


def test_read_document_parses_fields():
    out = {"doc_type": "land_record", "name": "Ramesh Kumar", "khata_no": "112", "confidence": 0.9}
    d = GeminiPool(["k"], "m", "e", transport=lambda *a: json.dumps(out)).read_document(b"img", "image/png")
    assert d.doc_type == "land_record" and d.name == "Ramesh Kumar" and d.confidence == 0.9


def test_read_document_failure_is_unreadable():
    d = GeminiPool(["k"], "m", "e", transport=failing_transport([])).read_document(b"img", "image/png")
    assert d.confidence == 0.0


def test_fake_llm_scripts():
    f = FakeLLM({"understand": {"kharcha": {"intent": "ASK_COST"}}})
    assert f.understand("kharcha?", "").intent == Intent.ASK_COST


def test_fallback_savings_after_land():
    u = fallbacks.understand("Mere paas 2 acre zameen hai aur 40 hazaar bachat, kachcha ghar hai")
    assert u.facts.savings_inr == 40000 and u.facts.land_acres_unirrigated == 2.0
    assert u.facts.house_condition == "kutcha"


def test_total_time_budget_stops_trying_more_keys():
    now = [0.0]
    calls = []

    def slow(key, model, contents, config):
        calls.append(key)
        now[0] += 10
        raise TimeoutError()
    pool = GeminiPool(["k1", "k2", "k3"], "m", "e", transport=slow, budget_s=15, clock=lambda: now[0])
    u = pool.understand("kharcha kitna", "")
    assert u.fallback and calls == ["k1", "k2"]


def test_after_a_full_outage_optional_calls_are_skipped_for_a_minute():
    """When every key just failed, rephrasing and transliteration don't add more waiting; understanding still tries."""
    now = [0.0]
    calls = []

    def down(key, model, contents, cfg):
        calls.append(key)
        raise RuntimeError("503")
    pool = GeminiPool(["k1", "k2"], "m", "e", transport=down, clock=lambda: now[0])
    pool.understand("haan", "")  # full outage
    n = len(calls)
    assert pool.write_reply({"draft_hi": "Namaste"}, "hi", True) == "Namaste"
    assert pool.to_devanagari(["namaste"]) is None
    assert len(calls) == n  # no new network calls for optional work
    pool.understand("haan", "")
    assert len(calls) > n  # essential calls still try
    now[0] = 61.0
    pool.write_reply({"draft_hi": "Namaste"}, "hi", True)
    assert len(calls) > n + 2  # after a minute, optional calls try again
