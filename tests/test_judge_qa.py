"""Reproducible offline checks. No production secrets, transcripts or photos."""
import json

import pytest
from fastapi.testclient import TestClient

from app.ai.llm import GeminiPool
from app.api.main import create_app
from app.config import Settings
from app.domain.models import DocFields, Facts
from app.domain.places import mentions_location, place_text, possible_typo
from app.voice.audio import AudioError
from tests.test_api import make
from tests.test_media_release import page
from tests.test_voice import make_wav


@pytest.mark.parametrize("line", ["My village is Kanke", "खसरा नंबर १२", "Mera gaon Rampur", "तहसील रामपुर"])
def test_location_cues(line):
    assert mentions_location(line)
    assert not mentions_location("show my application status")


def test_place_normalization():
    assert place_text("  Bero  ,Ranchi， Jharkhand") == "Bero, Ranchi, Jharkhand"
    assert place_text("BERO,  ranchi", "Bero, Ranchi") == "Bero, Ranchi"
    assert possible_typo("Sundarpur, Ranchi", "Sunderpur, Ranchi")
    assert not possible_typo("Bero, Ranchi", "Ratu, Ranchi")


def test_formatting_does_not_invalidate_pin(tmp_path):
    c, _, app = make(tmp_path)
    cid = c.post("/api/channel/inbound", headers={"X-Session-Id": "test"},
                 json={"button_id": "consent:yes"}).json()["case_id"]
    svc = app.state.service
    svc.update_facts(cid, Facts(build_location="Ratu, Ranchi", site_address="Ratu, Ranchi", pincode="835222"), "test")
    svc.update_facts(cid, Facts(build_location="RATU ,ranchi"), "test")
    assert svc.repo.get_case(cid).facts.pincode == "835222"


@pytest.mark.parametrize("fails", [True, False])
def test_alternate_voice_is_optional(tmp_path, monkeypatch, fails):
    c, _, _ = make(tmp_path, GNANI_MODE="live", GNANI_API_KEY="test")
    calls = []
    def reader(*args, **kw):
        calls.append(kw["profile"])
        if kw["profile"] == "codemix":
            return "village Ramu"
        assert kw["timeout"] == 4
        if fails:
            raise AudioError("service")
        return "गाँव रामू"
    monkeypatch.setattr("app.api.main.transcribe_audio", reader)
    r = c.post("/api/voice/check", data={"consent": "1", "voice_profile": "codemix"},
               files={"file": ("mic.wav", make_wav(1, 16000), "audio/wav")}).json()
    assert r["heard"] == "village Ramu"
    assert calls == ["codemix", "hindi"]
    assert r.get("hindi_alternative") == (None if fails else "गाँव रामू")


def test_pending_scan_is_reused_only_in_current_case(tmp_path):
    calls = []
    def read(key, model, contents, cfg):
        calls.append(model)
        return json.dumps(dict(doc_type="land_record", name="Anita Roy", village="Ratu",
                               khata_no="002", plot_no="39", confidence=.96))
    app = create_app(Settings(CASE_DB_PATH=str(tmp_path / "db")), llm=GeminiPool(["test"], "test", "test", transport=read),
                     upload_root=str(tmp_path / "up"), start_scheduler=False)
    c = TestClient(app)
    def send(sid, **kw):
        return c.post("/api/channel/inbound", headers={"X-Session-Id": sid}, **kw).json()["replies"][0]
    for sid in ("one", "two"):
        send(sid, json={"button_id": "consent:yes"})
        def scan():
            return send(sid, files={"file": ("new.png", page(), "image/png")})
        first, second = scan(), scan()
        assert first["kind"] == second["kind"] == "scan_review"
        assert first["buttons"] != second["buttons"]
        assert send(sid, json={"button_id": first["buttons"][0]["id"]})["kind"] == "retake"
        assert send(sid, json={"button_id": second["buttons"][0]["id"]})["kind"] == "document"
    assert len(calls) == 2


def test_slow_document_failure_does_not_multiply(tmp_path):
    calls = []
    def slow(key, model, contents, cfg):
        calls.append(key)
        raise TimeoutError
    pool = GeminiPool(["a", "b"], "test", "test", transport=slow, clock=lambda: len(calls)*30)
    assert pool.read_document(page(), "image/png").doc_type == "unavailable"
    assert len(calls) == 1


def test_public_health_while_rule_index_warms(tmp_path, monkeypatch):
    from threading import Event
    entered, release = Event(), Event()
    def blocked(repo, llm):
        entered.set()
        release.wait(5)
        return lambda: 0
    monkeypatch.setattr("app.ai.rag.prepare_public", blocked)
    app = create_app(Settings(CASE_DB_PATH=str(tmp_path / "db"), DEMO_PUBLIC=True),
                     upload_root=str(tmp_path / "up"))
    import time
    start = time.monotonic()
    with TestClient(app) as client:
        try:
            assert entered.is_set()
            assert client.get("/api/health").json()["ok"]
            assert time.monotonic() - start < 4
        finally:
            release.set()


@pytest.mark.parametrize("line", ["गाँव रामपुर, खसरा नंबर ५६ देखो।", "भाई गांव रामपुर का खाता number तेईस check कर",
                                  "Village रामपुर, plot number fifty six", "विलेज रामपुर, प्लॉट नंबर १००"])
def test_confirm_village_without_parcel(tmp_path, line):
    client, _, app = make(tmp_path)
    def turn(**data):
        return client.post("/api/channel/inbound", headers={"X-Session-Id": "land"}, json=data).json()
    cid = turn(button_id="consent:yes")["case_id"]
    assert turn(text=line, reviewed_voice=True)["replies"][0]["kind"] == "readback"
    get = app.state.service.repo.get_case
    assert not get(cid).facts.build_location
    turn(button_id="confirm:yes")
    assert get(cid).facts.build_location == "रामपुर"
    assert get(cid).facts.household_income_month_inr is None


@pytest.mark.parametrize("phrase,expected", [
    ("मेरा गांव रामपुर है और खसरा नंबर चौबीस है", "रामपुर"),
    ("Mera village Rampur hai aur plot number 24 hai", "Rampur"),
    ("My plot number is 24, village is Rampur.", "Rampur"),
    ("My village is North Rampur and my plot number is 24", "North Rampur"),
    ("Gaon Bada Gaon ka khata number 42", "Bada Gaon"),
    ("Plot number 35, village Ward 8", ""),
])
def test_voice_practice_location(phrase, expected):
    from app.domain.places import parcel_request
    assert parcel_request(phrase) == expected


@pytest.mark.parametrize("phrase,village", [
    ("Bhai gaon Devpur ka record number 45 nikal do.", "Devpur"),
    ("भाई गाँव देवपुर का रिकॉर्ड नंबर पैंतालीस निकाल दो।", "देवपुर"),
    ("Check plot number 207 in village Basantpur.", "Basantpur"),
    ("Check plot number two zero seven in village Basantpur", "Basantpur"),
    ("गाँव बिशनपुर, खसरा नंबर १५ और खाता नंबर ३९ की डिटेल चाहिए।", "बिशनपुर"),
    ("Gaon Bishanpur, khasra number 15 aur khata number 39 ki detail chahiye", "Bishanpur"),
])
def test_voice_record_query_confirms_only_the_village(tmp_path, phrase, village):
    client, _, app = make(tmp_path)
    def send(**body):
        return client.post("/api/channel/inbound", headers={"X-Session-Id": "spoken"}, json=body).json()
    cid = send(button_id="consent:yes")["case_id"]
    answer = send(text=phrase, reviewed_voice=True)["replies"][0]
    assert answer["kind"] == "readback" and village in answer["text"]
    get = app.state.service.repo.get_case
    assert not get(cid).facts.build_location
    send(button_id="confirm:yes")
    assert get(cid).facts.build_location == village
    assert get(cid).facts.household_income_month_inr is None


def test_unrelated_record_is_not_a_land_parcel():
    from app.domain.places import parcel_request
    assert parcel_request("Check my hospital record number 72") is None
    assert parcel_request("I own a plot near a park") is None


def test_voice_review_keeps_conflicting_villages_separate(tmp_path, monkeypatch):
    client, _, _ = make(tmp_path, GNANI_MODE="live", GNANI_API_KEY="test")
    clips = {"codemix": "Check plot number 91 in village Patipur.",
             "hindi": "चेक प्लॉट नंबर ९१ इन विलेज फतेहपुर"}
    monkeypatch.setattr("app.api.main.transcribe_audio", lambda *a, **kw: clips[kw["profile"]])
    record = client.post("/api/voice/check", data={"consent": "1", "voice_profile": "codemix"},
                         files={"file": ("mic.wav", make_wav(1, 16000), "audio/wav")}).json()
    assert record["villages"] == {"heard": "Patipur", "hindi_alternative": "फतेहपुर"}
    assert record["heard"] == clips["codemix"]
    assert record["hindi_alternative"] == clips["hindi"]


def test_do_not_invent_a_village_if_one_recording_lacks_it():
    from app.voice.review import village_readings
    assert village_readings("plot number 14", "गांव देवपुर प्लॉट नंबर १४") == {"hindi_alternative": "देवपुर"}
