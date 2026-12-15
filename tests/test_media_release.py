"""Offline test fixtures only. No user recordings, pages or provider credentials."""
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from app.ai.llm import GeminiPool
from app.ai.rag import prepare_public
from app.api.main import create_app
from app.config import Settings
from app.domain.models import DocFields
from app.domain.scan_review import ScanReviews, quality_issue
from app.storage.sqlite_repo import SqliteRepository
from app.voice.audio import reduce_background, to_wav16k
from tests.test_api import make
from tests.test_voice import make_wav


def page():
    buf = io.BytesIO()
    im = Image.new("RGB", (640, 430), "white")
    ImageDraw.Draw(im).multiline_text((60, 60), "TEST LAND RECORD\nOwner Anita Roy\nPlot 39", fill="black")
    im.save(buf, "PNG")
    return buf.getvalue()


def test_capture_retake():
    assert quality_issue(page()) is None
    assert quality_issue(b"not a photo") == "format"
    for fill, result in [("white", "contrast"), (None, "blur")]:
        buf = io.BytesIO()
        im = Image.new("L", (640, 430), fill or 0)
        if not fill:
            for i in range(640):
                ImageDraw.Draw(im).line((i, 0, i, 429), fill=i // 3)
        im.save(buf, "PNG")
        assert quality_issue(buf.getvalue()) == result


def test_scan_case_binding_timeout_budget_and_replacement():
    now = [0]
    reviews = ScanReviews(lambda: now[0], limit=8)
    a = SimpleNamespace(id="a", version=2)
    b = SimpleNamespace(id="b", version=2)
    def put(c):
        return reviews.offer(c, DocFields("land_record"), b"12345", "image/png")
    first = put(a)
    assert reviews.take(b, first) is None
    another = put(a)
    assert reviews.take(a, first) is None
    assert reviews.take(a, another) and reviews.take(a, another) is None
    first = put(a)
    a.version += 1
    assert reviews.take(a, first) is None
    first = put(a)
    second = put(b)
    assert reviews.take(a, first) is None
    now[0] = 301
    assert reviews.take(b, second) is None


@pytest.mark.parametrize("conflict", [False, True])
def test_new_land_photo_review(tmp_path, conflict):
    calls = []
    def reader(key, model, contents, config):
        calls.append(contents)
        if len(calls) % 2:
            return json.dumps({"doc_type": "land_record", "name": "Anita Roy", "plot_no": "39", "confidence": .95})
        return json.dumps({"name": "Anita Roy", "plot_no": "89" if conflict else "39",
                           "khata_no": "002", "area": "2 ha", "land_type": "Agricultural"})
    llm = GeminiPool(["test"], "mock", "test", transport=reader)
    app = create_app(Settings(CASE_DB_PATH=str(tmp_path / "db")), llm=llm,
                     upload_root=str(tmp_path / "up"), start_scheduler=False)
    c = TestClient(app)
    def turn(**kw):
        return c.post("/api/channel/inbound", headers={"X-Session-Id": "fresh"}, **kw).json()
    def photo():
        return turn(files={"file": ("new.png", page(), "image/png")})["replies"][0]
    cid = turn(json={"button_id": "consent:yes"})["case_id"]
    repo = app.state.service.repo
    r = photo()
    assert not repo.get_case(cid).documents
    if conflict:
        assert r["kind"] == "retake"
        return
    assert r["kind"] == "scan_review" and "002" in r["text"] and "2 ha" in r["text"]
    yes, no = [b["id"] for b in r["buttons"]]
    assert turn(json={"button_id": no})["replies"][0]["kind"] == "retake"
    assert turn(json={"button_id": yes})["replies"][0]["kind"] == "retake"
    assert not repo.get_case(cid).documents
    yes = photo()["buttons"][0]["id"]
    assert turn(json={"button_id": yes})["replies"][0]["kind"] == "document"
    assert len(calls) == 4
    doc = repo.get_case(cid).documents[0]
    assert (doc.khata_no, doc.plot_no, doc.land_type) == ("002", "39", "Agricultural")
    assert turn(json={"button_id": yes})["replies"][0]["kind"] == "retake"


def test_device_check_does_not_create_case(tmp_path, monkeypatch):
    c, _, app = make(tmp_path, GNANI_MODE="live", GNANI_API_KEY="unit")
    calls = []
    def check(*args, **kwargs):
        calls.append(kwargs)
        return "sample phrase"
    monkeypatch.setattr("app.api.main.transcribe_audio", check)
    def submit(**opts):
        return c.post("/api/voice/check", data=opts, files={"file": ("mic.wav", make_wav(1, 16000), "audio/wav")})
    assert submit(voice_profile="hindi").status_code == 400
    assert submit(consent="1", voice_profile="invalid").status_code == 400
    assert not calls
    for profile in ("hindi", "codemix", "gemini"):
        result = submit(consent="1", voice_profile=profile, denoise="1")
        assert result.json()["heard"] == "sample phrase"
        assert result.headers["cache-control"] == "no-store"
        assert calls[-1]["profile"] == profile and calls[-1]["denoise"]
    assert not app.state.service.repo.list_cases()
    assert c.get("/mic-check").is_success
    assert int(c.get("/api/health").headers["x-app-uptime-seconds"]) >= 0


def test_noise_filter_output_valid():
    wav = reduce_background(make_wav(.8, 16000))
    assert .8 <= to_wav16k(wav, "audio/wav")[1] <= 1.6


def test_startup_keywords_then_reused_vectors(tmp_path):
    repo = SqliteRepository(str(tmp_path / "rules"))
    calls = []
    llm = SimpleNamespace(embed_model="test", embed=lambda texts: calls.append(texts) or [[.5, .5]] * len(texts))
    finish = prepare_public(repo, llm)
    assert not calls and repo.rule_chunks_search(None, "PMAY-G", 1)
    assert finish() > 0
    assert prepare_public(repo, llm)() == 0 and len(calls) == 1
    llm.embed_model = "changed"
    assert prepare_public(repo, llm)() > 0 and len(calls) == 2
