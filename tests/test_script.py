"""Devanagari option: replies may switch script, but numbers and safety labels never change."""
import json
from datetime import datetime
from pathlib import Path

from app.agents.graph import build_graph, run_turn
from app.ai.llm import FakeLLM, GeminiPool
from app.ai.script import convert, deva_is_safe, mask, unmask
from app.channel.whatsapp import Inbound
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository

NOW = datetime(2026, 12, 11, 10, 0)
SCRIPT = json.loads((Path(__file__).parent / "fixtures" / "ramesh_llm.json").read_text(encoding="utf-8"))
SIM = "SIMULATED — no government, bank or portal system contacted"


class DevaLLM(FakeLLM):
    """Pretends to transliterate: tags every text and turns English 'no government' into Hindi."""

    def __init__(self, script, fn=None):
        super().__init__(script)
        self.fn = fn or (lambda t: "[देव] " + t.replace("no government", "कोई सरकार नहीं"))
        self.calls = 0

    def to_devanagari(self, texts):
        self.calls += 1
        return [self.fn(t) for t in texts]


def make(tmp_path, llm):
    svc = CaseService(SqliteRepository(str(tmp_path / "s.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    return svc, build_graph(svc, llm, None, None)


_n = [0]


def say(g, text=None, button=None, who="u1"):
    _n[0] += 1
    kind = "button" if button else "text"
    return run_turn(g, Inbound(f"s{_n[0]}", who, NOW, kind, text, None, None, button, channel="web"))


def case(svc, who="u1"):
    return svc.repo.get_case_by_phone(svc.case_key("web", who))


def test_mask_keeps_protected_text_links_and_references():
    src = f"🧾 Reference: SIM-7BE7112B\n*{SIM}*\nsource: https://pib.gov.in/x?a=1"
    masked, tokens = mask(src)
    assert SIM not in masked and "https://" not in masked and "SIM-7BE7112B" not in masked
    assert unmask(masked, tokens) == src


def test_guard_rejects_changed_or_hindi_digits_and_forbidden_words():
    assert deva_is_safe("₹35,000 kam", "₹35,000 कम")
    assert not deva_is_safe("₹35,000 kam", "₹53,000 कम")
    assert not deva_is_safe("₹35,000 kam", "₹३५,००० कम")
    assert not deva_is_safe("sambhavit", "आप पात्र हैं")
    assert not deva_is_safe("⟦0⟧ dekhein", "देखें")  # a protected token went missing


def test_convert_falls_back_per_text():
    out = convert(DevaLLM({}, lambda t: t.replace("35,000", "36,000")), ["₹35,000 kam", "theek hai"])
    assert out == ["₹35,000 kam", "theek hai"]  # first changed a number; second came back unchanged anyway
    assert convert(FakeLLM({}), ["theek hai"]) == ["theek hai"]  # no transliterator: Roman stays


def test_script_button_sets_preference_without_new_version(tmp_path):
    svc, g = make(tmp_path, DevaLLM(SCRIPT))
    say(g, "namaste")
    say(g, button="consent:yes")
    v = case(svc).version
    out = say(g, button="script:deva")
    c = case(svc)
    assert c.facts_pending.get("_script") == "deva" and c.version == v
    assert out.replies[0]["text"].startswith("[देव]")
    say(g, button="script:latn")
    assert case(svc).facts_pending.get("_script") == "latn"


def test_typed_request_switches_script(tmp_path):
    svc, g = make(tmp_path, DevaLLM(SCRIPT))
    say(g, "namaste")
    say(g, button="consent:yes")
    say(g, "hindi lipi mein likho")
    assert case(svc).facts_pending.get("_script") == "deva"
    say(g, "english letters mein likho")
    assert case(svc).facts_pending.get("_script") == "latn"


def test_devanagari_turn_keeps_numbers_buttons_and_simulated_label(tmp_path):
    llm = DevaLLM(SCRIPT)
    svc, g = make(tmp_path, llm)
    say(g, "namaste")
    say(g, button="consent:yes")
    say(g, button="script:deva")
    out = say(g, "Mera naam Ramesh Lal, Jharkhand. 2 acre sinchit zameen, 40 hazaar bachat")
    assert all(r["text"].startswith("[देव]") for r in out.replies)
    assert "40,000" in json.dumps(out.replies, ensure_ascii=False)
    assert all(b["id"].startswith("confirm:") for b in out.replies[-1]["buttons"])  # ids never change
    assert out.replies[-1]["buttons"][0]["title"].startswith("[देव]")
    # the exact English label survives a transliterator that rewrites English
    from app.agents.graph import _apply_script
    rep = [{"type": "text", "text": f"*{SIM}*\nReference: SIM-1"}]
    assert SIM in _apply_script(llm, rep)[0]["text"]


def test_roman_is_default_and_costs_no_call(tmp_path):
    llm = DevaLLM(SCRIPT)
    svc, g = make(tmp_path, llm)
    say(g, "namaste")
    out = say(g, button="consent:yes")
    assert llm.calls == 0 and not out.replies[0]["text"].startswith("[देव]")
    assert out.replies[0]["text"].startswith("Thank you")  # English by default; Hindi via the language switch


def test_gemini_to_devanagari_checks_length():
    ok = GeminiPool(["k"], "m", "e", transport=lambda k, m, c, cfg: json.dumps({"texts": ["क", "ख"]}))
    assert ok.to_devanagari(["ka", "kha"]) == ["क", "ख"]
    short = GeminiPool(["k"], "m", "e", transport=lambda k, m, c, cfg: json.dumps({"texts": ["क"]}))
    assert short.to_devanagari(["ka", "kha"]) is None
    assert GeminiPool([], "m", "e", transport=lambda *a: "{}").to_devanagari(["ka"]) is None


def test_script_choice_before_consent_is_kept_and_consent_still_asked(tmp_path):
    svc, g = make(tmp_path, DevaLLM(SCRIPT))
    out = say(g, button="script:deva", who="u7")
    c = case(svc, "u7")
    assert c.consent_at is None and c.facts_pending.get("_script") == "deva"
    assert any(b["id"] == "consent:yes" for b in out.replies[-1]["buttons"])
    assert out.replies[-1]["text"].startswith("[देव]")


def test_devanagari_mode_skips_the_rephrase_call(tmp_path):
    """Hindi script must not cost an extra AI call per turn: transliteration replaces rephrasing."""
    class Counting(DevaLLM):
        polished = 0

        def write_reply(self, result, language, literacy_mode):
            Counting.polished += 1
            return result.get("draft_hi", "")
    llm = Counting(SCRIPT)
    svc, g = make(tmp_path, llm)
    say(g, "namaste")
    say(g, button="script:deva")
    before = Counting.polished
    say(g, button="consent:yes")  # the welcome reply is marked for rephrasing
    assert Counting.polished == before and llm.calls >= 2


def test_switch_back_button_stays_readable_in_roman(tmp_path):
    svc, g = make(tmp_path, DevaLLM(SCRIPT, lambda t: "देव" if len(t) < 20 else "[देव] " + t))
    say(g, "namaste")
    say(g, button="consent:yes")
    out = say(g, button="script:deva")
    back = [b for r in out.replies for b in r.get("buttons", []) if b["id"] == "script:latn"]
    assert back and back[0]["title"] == "English letters"
