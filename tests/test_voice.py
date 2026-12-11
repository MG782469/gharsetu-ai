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


@pytest.mark.parametrize("reason,word", [("silent", "sunai"), ("too_long", "30"), ("unsupported", "likh")])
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
