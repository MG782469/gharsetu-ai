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


def test_read_document_service_down_is_marked_unavailable():
    d = GeminiPool(["k"], "m", "e", transport=failing_transport([])).read_document(b"img", "image/png")
    assert d.doc_type == "unavailable" and d.confidence == 0.0


def test_overloaded_model_falls_back_to_backup_model():
    from app.ai.llm import FALLBACK_MODEL, _with_backup_model
    tried = []

    def gen(m):
        tried.append(m)
        if m == "primary":
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand")
        return "ok"
    assert _with_backup_model(gen, "primary") == "ok" and tried == ["primary", FALLBACK_MODEL]


def test_bad_request_does_not_fall_back():
    from app.ai.llm import _with_backup_model
    tried = []

    def gen(m):
        tried.append(m)
        raise RuntimeError("400 INVALID_ARGUMENT")
    try:
        _with_backup_model(gen, "primary")
    except RuntimeError:
        pass
    assert tried == ["primary"]


def test_gemini_3_models_use_thinking_level_not_budget():
    from app.ai.llm import _thinking_kwargs
    k = _thinking_kwargs("gemini-3.5-flash-lite")["thinking_config"]
    assert k.thinking_level is not None and str(k.thinking_level).lower().endswith("minimal")
    assert k.thinking_budget is None


def test_rejected_thinking_setting_is_retried_without_it():
    from app.ai.llm import _gen_plain_on_400
    calls = []

    def call(m, thinking):
        calls.append(thinking)
        if thinking:
            raise RuntimeError("400 INVALID_ARGUMENT. Request contains an invalid argument.")
        return "ok"
    assert _gen_plain_on_400(call, "m") == "ok" and calls == [True, False]


def test_default_and_backup_models_are_the_working_pair():
    from app.ai.llm import FALLBACK_MODEL
    from app.config import Settings
    assert Settings.__dataclass_fields__["GEMINI_MODEL"].default == "gemini-3.5-flash-lite"
    assert FALLBACK_MODEL == "gemini-3.1-flash-lite"


def test_voice_and_photo_calls_get_a_longer_deadline_than_text():
    """Hearing audio or reading a photo takes Gemini longer than a text turn; a 10 s cut-off failed every voice note live."""
    seen = {}

    def rec(key, model, contents, cfg):
        seen[len(seen)] = cfg.get("timeout_s")
        raise RuntimeError("503")
    pool = GeminiPool(["k1"], "m", "e", transport=rec, clock=lambda: 0.0)
    pool.understand("haan", "")
    pool.transcribe(b"RIFF", "audio/wav")
    pool.read_document(b"\x89PNG", "image/png")
    assert seen[0] == 10 and seen[1] >= 30 and seen[2] >= 30


def test_a_slow_voice_call_still_reaches_the_second_key():
    now = [0.0]
    calls = []

    def slow(key, model, contents, cfg):
        calls.append(key)
        now[0] += 25
        if key == "k1":
            raise TimeoutError()
        return '{"heard": true, "text": "2 acre zameen"}'
    pool = GeminiPool(["k1", "k2", "k3"], "m", "e", transport=slow, clock=lambda: now[0])
    assert pool.transcribe(b"RIFF", "audio/wav") == ("ok", "2 acre zameen")
    assert calls == ["k1", "k2"]


def test_a_voice_call_that_timed_out_is_not_followed_by_another_full_wait():
    now = [0.0]
    calls = []

    def hung(key, model, contents, cfg):
        calls.append(key)
        now[0] += cfg["timeout_s"]
        raise TimeoutError()
    pool = GeminiPool(["k1", "k2", "k3"], "m", "e", transport=hung, clock=lambda: now[0])
    assert pool.transcribe(b"RIFF", "audio/wav") is None
    assert calls == ["k1"] and now[0] <= 60


def test_untrusted_document_fields():
    for values in ({"confidence": "nan"}, {"confidence": True}, {"confidence": 3},
                   {"name": []}, {"stage": False}, {"doc_type": "unknown"}):
        out = {"doc_type": "land_record", "name": "A Roy", "confidence": .95, **values}
        d = GeminiPool(["k"], "m", "e", transport=lambda *a: json.dumps(out)).read_document(b"x", "image/png")
        assert d.confidence == 0
