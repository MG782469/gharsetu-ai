import io
import math
import struct
import wave

import pytest

from app.agents.graph import build_graph, run_turn
from app.ai.llm import FakeLLM
from app.channel.whatsapp import Inbound
from app.config import Settings
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository
from app.voice.audio import AudioError, speak, to_wav16k, transcribe_audio
from tests.test_graph import NOW


def make_wav(seconds: float, rate: int = 8000, tone: bool = True) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        n = int(seconds * rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 8)) if tone else 0) for i in range(n)))
    return buf.getvalue()


def test_wav_is_resampled_to_16k():
    out, secs = to_wav16k(make_wav(1.0), "audio/wav")
    with wave.open(io.BytesIO(out)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
    assert 0.9 < secs < 1.1


@pytest.mark.parametrize("data,mime,reason", [
    (make_wav(31, tone=False), "audio/wav", "too_long"),
    (make_wav(0.1), "audio/wav", "too_short"),
    (b"not audio at all" * 10, "audio/ogg", "unsupported"),
], ids=["too_long", "too_short", "unsupported"])
def test_bad_audio_reasons(data, mime, reason):
    with pytest.raises(AudioError) as e:
        to_wav16k(data, mime)
    assert e.value.reason == reason


def test_silent_transcript_is_audio_error():
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"transcript": "  "}
    s = Settings(GNANI_MODE="live", GNANI_API_KEY="k")
    with pytest.raises(AudioError) as e:
        transcribe_audio(make_wav(1.0), "audio/wav", s, transport=lambda *a, **k: R())
    assert e.value.reason == "silent"


def test_mock_mode_never_calls_network():
    with pytest.raises(AudioError) as e:
        transcribe_audio(make_wav(1.0), "audio/wav", Settings(GNANI_MODE="mock"))
    assert e.value.reason == "mock"
    assert speak("namaste", Settings(GNANI_MODE="mock")) is None


@pytest.mark.parametrize("reason,word", [("silent", "hear"), ("too_long", "30"), ("unsupported", "type")])
def test_voice_failures_reply_politely(tmp_path, reason, word):
    svc = CaseService(SqliteRepository(str(tmp_path / "v.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)

    def bad(data, mime):
        raise AudioError(reason)
    g = build_graph(svc, FakeLLM({}), bad, None)
    run_turn(g, Inbound("c1", "u", NOW, "button", button_id="consent:yes", channel="web"))
    out = run_turn(g, Inbound("a1", "u", NOW, "audio", media=b"x", mime="audio/ogg", channel="web"))
    assert len(out.replies) == 1 and word in out.replies[0]["text"]


def test_voice_turn_uses_transcript_and_speaks(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "v.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    spoken = []
    g = build_graph(svc, FakeLLM({}), lambda d, m: "mera status kya hai",
                    lambda cid, text: spoken.append(text) or "/api/media?x")
    run_turn(g, Inbound("c1", "u", NOW, "button", button_id="consent:yes", channel="web"))
    out = run_turn(g, Inbound("a1", "u", NOW, "audio", media=b"x", mime="audio/ogg", channel="web"))
    assert "Passport" in out.replies[0]["text"] and out.replies[-1]["type"] == "audio" and spoken


class EarLLM:
    """Stands in for Gemini listening to a voice note."""
    def __init__(self, result):
        self.result, self.calls = result, 0

    def transcribe(self, audio, mime):
        self.calls += 1
        return self.result


def test_without_gnani_key_gemini_listens():
    ear = EarLLM(("ok", "do acre zameen, chalis hazaar bachat"))
    text = transcribe_audio(make_wav(1.0, rate=16000), "audio/wav", Settings(GNANI_MODE="mock"), llm=ear)
    assert text == "do acre zameen, chalis hazaar bachat" and ear.calls == 1


def test_gemini_hears_nothing_is_silent():
    with pytest.raises(AudioError) as e:
        transcribe_audio(make_wav(1.0, rate=16000), "audio/wav", Settings(GNANI_MODE="mock"), llm=EarLLM(("silent", "")))
    assert e.value.reason == "silent"


def test_gemini_down_is_service_error():
    with pytest.raises(AudioError) as e:
        transcribe_audio(make_wav(1.0, rate=16000), "audio/wav", Settings(GNANI_MODE="mock"), llm=EarLLM(None))
    assert e.value.reason == "service"


def test_too_long_note_never_reaches_gemini():
    ear = EarLLM(("ok", "x"))
    with pytest.raises(AudioError) as e:
        transcribe_audio(make_wav(31, rate=16000, tone=False), "audio/wav", Settings(GNANI_MODE="mock"), llm=ear)
    assert e.value.reason == "too_long" and ear.calls == 0


def test_gnani_live_is_preferred_over_gemini():
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"transcript": "namaste"}
    ear = EarLLM(("ok", "from gemini"))
    s = Settings(GNANI_MODE="live", GNANI_API_KEY="k")
    assert transcribe_audio(make_wav(1.0), "audio/wav", s, transport=lambda *a, **k: R(), llm=ear) == "namaste"
    assert ear.calls == 0


def test_gemini_pool_transcribe_parses_answer():
    import json as _j
    from app.ai.llm import GeminiPool
    pool = GeminiPool(["k"], "m", "e", transport=lambda *a: _j.dumps({"heard": True, "text": " do acre "}))
    assert pool.transcribe(b"wav", "audio/wav") == ("ok", "do acre")
    pool = GeminiPool(["k"], "m", "e", transport=lambda *a: _j.dumps({"heard": False, "text": ""}))
    assert pool.transcribe(b"wav", "audio/wav") == ("silent", "")
    assert GeminiPool([], "m", "e").transcribe(b"wav", "audio/wav") is None


def test_health_reports_which_ear_is_listening(tmp_path):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    s = Settings(CASE_DB_PATH=str(tmp_path / "h.sqlite3"), GEMINI_API_KEY="k")
    app = create_app(s, llm=FakeLLM({}), clock=lambda: NOW, upload_root=str(tmp_path / "u"), start_scheduler=False)
    assert TestClient(app).get("/api/health").json()["voice"] == "gemini"


def test_silence_before_recognition():
    with pytest.raises(AudioError, match="silent"):
        to_wav16k(make_wav(2, rate=16000, tone=False), "audio/wav")


def test_web_voice_draft_does_not_act_on_a_misheard_yes(tmp_path):
    from tests.test_api import make
    from unittest.mock import patch
    client, _, app = make(tmp_path)
    headers = {"X-Session-Id": "preview-family"}
    def send(**kwargs):
        return client.post("/api/channel/inbound", headers=headers, **kwargs).json()
    def record():
        return send(files={"file": ("clip.wav", make_wav(1, 16000), "audio/wav")}, data={"preview": "1"})
    with patch("app.api.main.transcribe_audio", return_value="हाँ") as speech:
        record()
        speech.assert_not_called()
        send(json={"button_id": "consent:yes"})
        cid = send(json={"text": "Ranchi, Jharkhand"})["case_id"]
        repo = app.state.service.repo
        before = repo.get_case(cid)
        reply = record()["replies"][0]
        assert reply["kind"] == "voice_preview" and reply["data"]["heard"] == "हाँ"
        assert speech.call_args.kwargs["profile"] == "codemix"
        assert before.version == repo.get_case(cid).version
        assert before.facts_pending == repo.get_case(cid).facts_pending
        with patch("app.api.main.speak", return_value=None) as tts:
            send(json={"text": "my status", "reviewed_voice": True})
            tts.assert_called_once()


def test_mixed_recording_uses_both_languages():
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"transcript": "my status"}

    def transport(*args, **kwargs):
        assert kwargs["data"]["language_code"] == "hi-IN,en-IN"
        return R()

    s = Settings(GNANI_MODE="live", GNANI_API_KEY="test")
    assert transcribe_audio(make_wav(1, 16000), "audio/wav", s, transport, profile="codemix") == "my status"
