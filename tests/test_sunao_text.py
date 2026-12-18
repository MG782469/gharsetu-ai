from tests.test_api import make, post_text
from app.voice.readout import speech_parts, spoken_turn


def test_readout_uses_saved_answer_and_session(tmp_path, monkeypatch):
    c, _, _ = make(tmp_path)
    calls = []
    monkeypatch.setattr("app.api.main.speak", lambda line, settings: calls.append(line) or b"RIFFvoice")
    headers = {"X-Session-Id":"family1"}
    def listen(mid, sid="family1", part=0):
        return c.post("/api/channel/readout", headers={"X-Session-Id":sid},
                      json={"msg_id":mid, "part":part, "text":"ignore me"})
    post_text(c,"hello","family1","intro")
    assert listen("intro").status_code == 404
    c.post("/api/channel/inbound",headers=headers,json={"button_id":"consent:yes","msg_id":"begin"})
    first=post_text(c,"How much money will I get under PMAY-G?","family1","one").json()
    second=post_text(c,"How do I increase my housing readiness?","family1","two").json()
    assert first["replies"][0]["readout"] != second["replies"][0]["readout"]
    assert not calls
    assert listen("two","other").status_code == 404
    assert listen("two",part=-1).status_code == 400
    assert listen("one",part=9999).status_code == 404
    assert not calls
    for key,data in (("two",second),("one",first)):
        r=listen(key)
        assert r.status_code==200 and r.content==b"RIFFvoice"
        assert r.headers["content-type"]=="audio/wav"
        assert calls[-1]==data["replies"][0]["readout"]
    monkeypatch.setattr("app.api.main.speak",lambda *args: None)
    assert listen("one").status_code==503


def test_no_slash_and_no_dropped_words():
    msg=spoken_turn([{"kind":"case_answer","text":"Baaki kagaz — registry / khatiyan / jamabandi, Aadhaar card, PAN card. Plot 18/2"}],True)
    assert "रजिस्ट्री, खतियान या जमाबंदी" in msg and "18/2" in msg
    words="पूरी बात पढ़िए। " * 180
    parts=speech_parts(words)
    assert len(parts)>2 and max(map(len,parts))<=880
    assert " ".join(parts)==words.strip()
