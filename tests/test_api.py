import hashlib
import hmac
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.ai.llm import FakeLLM
from app.api.main import create_app
from app.config import Settings
from app.storage.sqlite_repo import SqliteRepository
from tests.test_meta import FakeHttp

NOW = datetime(2026, 12, 11, 10, 0)


def make(tmp_path, **kw):
    s = Settings(CASE_DB_PATH=str(tmp_path / "a.sqlite3"), GEMINI_API_KEY="secret-key-value", **kw)
    http = FakeHttp()
    app = create_app(s, llm=FakeLLM({}), clock=lambda: NOW, http=http, upload_root=str(tmp_path / "up"),
                     start_scheduler=False)
    return TestClient(app), http, app


def post_text(c, text, sid="sess-1", mid=None):
    return c.post("/api/channel/inbound", json={"msg_id": mid or text, "text": text}, headers={"X-Session-Id": sid})


def test_health_has_no_secret_values(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.get("/api/health")
    assert r.status_code == 200 and r.json()["llm_keys"] == 1
    assert "secret-key-value" not in r.text


def test_inbound_text_round_trip(tmp_path):
    c, _, _ = make(tmp_path)
    r = post_text(c, "namaste")
    assert r.status_code == 200
    assert r.json()["replies"][0]["buttons"][0]["id"] == "consent:yes"
    r = c.post("/api/channel/inbound", json={"msg_id": "b1", "button_id": "consent:yes"}, headers={"X-Session-Id": "sess-1"})
    assert "Thank you" in r.json()["replies"][0]["text"]  # English by default


def test_inbound_requires_session(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.post("/api/channel/inbound", json={"text": "hi"}).status_code == 400


def test_image_upload_multipart(tmp_path):
    c, _, _ = make(tmp_path)
    c.post("/api/channel/inbound", json={"msg_id": "b1", "button_id": "consent:yes"}, headers={"X-Session-Id": "s"})
    r = c.post("/api/channel/inbound", data={"msg_id": "i1", "kind": "image"},
               files={"file": ("x.jpg", b"junk", "image/jpeg")}, headers={"X-Session-Id": "s"})
    assert r.status_code == 200 and "again" in r.json()["replies"][0]["text"].lower()


def test_rate_limit(tmp_path):
    c, _, _ = make(tmp_path, RATE_LIMIT_PER_MIN=20)
    codes = [post_text(c, f"hi {i}", mid=f"m{i}").status_code for i in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429


def test_webhook_verify(tmp_path):
    c, _, _ = make(tmp_path, WHATSAPP_MODE="live", WHATSAPP_VERIFY_TOKEN="vt")
    ok = c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"})
    assert bad.status_code == 403


def _wa_body(text):
    return json.dumps({"entry": [{"changes": [{"value": {"messages": [
        {"id": "wamid.in1", "from": "919999999999", "timestamp": "1765440000", "type": "text", "text": {"body": text}}]}}]}]}).encode()


def test_webhook_bad_signature(tmp_path):
    c, _, _ = make(tmp_path, WHATSAPP_MODE="live", WHATSAPP_APP_SECRET="sec", WHATSAPP_TOKEN="t", WHATSAPP_PHONE_NUMBER_ID="P")
    r = c.post("/webhook/whatsapp", content=_wa_body("namaste"), headers={"X-Hub-Signature-256": "sha256=00",
                                                                          "Content-Type": "application/json"})
    assert r.status_code == 403


def test_webhook_good_signature_sends_reply(tmp_path):
    c, http, _ = make(tmp_path, WHATSAPP_MODE="live", WHATSAPP_APP_SECRET="sec", WHATSAPP_TOKEN="t",
                      WHATSAPP_PHONE_NUMBER_ID="P")
    body = _wa_body("namaste")
    sig = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    r = c.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})
    assert r.status_code == 200
    sent = [x for x in http.calls if x[0] == "POST" and x[1].endswith("/P/messages")]
    assert sent and sent[0][2]["to"] == "919999999999" and sent[0][2]["type"] == "interactive"


def test_webhook_off_when_mode_off(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.post("/webhook/whatsapp", content=b"{}").status_code == 404


def _consented_case(c):
    c.post("/api/channel/inbound", json={"msg_id": "b1", "button_id": "consent:yes"}, headers={"X-Session-Id": "s"})
    return c.get("/api/cases").json()["cases"][0]["id"]


def test_fault_and_time_skip_change_passport(tmp_path):
    c, _, _ = make(tmp_path, DEMO_PUBLIC=True)
    cid = _consented_case(c)
    before = c.get(f"/api/cases/{cid}").json()
    r = c.post(f"/api/faults/{cid}/office_unavailable")
    assert r.status_code == 200
    after = c.get(f"/api/cases/{cid}").json()
    assert after["case"]["version"] == before["case"]["version"] + 1
    assert any(b["type"] == "OFFICE_UNAVAILABLE" for b in after["passport"]["open_blockers"])
    r = c.post(f"/api/time/{cid}/skip", params={"days": 30})
    assert r.status_code == 200 and r.json()["fired"]
    polled = c.get("/api/channel/poll", headers={"X-Session-Id": "s"}).json()["replies"]
    assert polled and polled[0]["kind"] == "followup"
    assert c.get("/api/impact").json()["label"] == "demo data"


def test_worker_api_needs_token_unless_public(tmp_path):
    c, _, _ = make(tmp_path, WORKER_TOKEN="w")
    assert c.get("/api/cases").status_code == 401
    assert c.get("/api/cases", headers={"X-Worker-Token": "w"}).status_code == 200


def test_unknown_fault_is_400(tmp_path):
    c, _, _ = make(tmp_path, DEMO_PUBLIC=True)
    cid = _consented_case(c)
    assert c.post(f"/api/faults/{cid}/meteor").status_code == 400


def test_pack_is_html_and_labelled(tmp_path):
    c, _, _ = make(tmp_path, DEMO_PUBLIC=True)
    cid = _consented_case(c)
    r = c.get(f"/pack/{cid}")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"] and "not a loan approval" in r.text.lower()


def test_instalment_followup_has_buttons(tmp_path):
    from app.api.main import followup_reply
    from app.domain.followups import Followup
    r = followup_reply(Followup("c", NOW, "instalment_check", {"stage": 2}))
    assert [b["id"] for b in r["buttons"]] == ["progress:instalment:2:yes", "progress:instalment:2:no"]


def test_seeded_sample_documents_link_to_public_samples(tmp_path):
    from app.demo_seed import seed
    c, _, app = make(tmp_path, DEMO_PUBLIC=True)
    rid, _ = seed(app.state.service)
    docs = c.get(f"/api/cases/{rid}").json()["case"]["documents"]
    assert docs[0]["url"] == "/samples/aadhaar_sample.png"
    assert c.get(docs[0]["url"]).status_code == 200


def test_name_blockers_cannot_be_ticked_away(tmp_path):
    from app.demo_seed import seed
    c, _, app = make(tmp_path, DEMO_PUBLIC=True)
    rid, sid = seed(app.state.service)
    assert c.post(f"/api/cases/{rid}/resolve/DOCUMENT_MISMATCH").status_code == 409
    assert c.post(f"/api/cases/{sid}/resolve/OWNER_NOT_APPLICANT").status_code == 409


def test_assisted_apply_refused_when_case_not_ready(tmp_path):
    from app.demo_seed import seed
    c, _, app = make(tmp_path, DEMO_PUBLIC=True)
    rid, _ = seed(app.state.service)
    r = c.post(f"/api/cases/{rid}/approve", json={"action": "submit_scheme_application", "assisted_consent": True})
    assert r.status_code == 409


@pytest.mark.parametrize("body", [b"{not json", b"[1,2]", b'{"text": 5}', b'{"button_id": 7}'],
                         ids=["bad-json", "list", "text-int", "button-int"])
def test_bad_inbound_body_is_400(tmp_path, body):
    c, _, _ = make(tmp_path)
    r = c.post("/api/channel/inbound", content=body, headers={"X-Session-Id": "s", "Content-Type": "application/json"})
    assert r.status_code == 400


def test_multipart_without_file_is_400(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post("/api/channel/inbound", data={"msg_id": "m"}, files={"other": ("x.txt", b"x")},
               headers={"X-Session-Id": "s"})
    assert r.status_code == 400


def test_oversized_upload_refused_before_parsing(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.post("/api/channel/inbound", content=b"x", headers={"X-Session-Id": "s", "Content-Length": str(20 * 1024 * 1024),
                                                             "Content-Type": "multipart/form-data; boundary=b"})
    assert r.status_code == 413


def test_worker_routes_reject_non_object_body(tmp_path):
    c, _, app = make(tmp_path, DEMO_PUBLIC=True)
    post_text(c, "namaste")
    cid = app.state.service.repo.list_cases()[0].id
    r = c.post(f"/api/cases/{cid}/approve", content=b"[1]", headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_media_traversal_and_missing_file_are_not_500(tmp_path):
    c, _, app = make(tmp_path)
    from app.storage.files import LocalFileStore
    fs = LocalFileStore(str(tmp_path / "up"), Settings().PHONE_SALT)
    for path, code in (("../../etc/passwd", 403), ("cases/nope.jpg", 404)):
        url = fs.signed_url(path, 600)
        assert c.get(url).status_code == code


def test_resent_message_gets_its_original_replies(tmp_path):
    c, _, _ = make(tmp_path)
    first = post_text(c, "namaste", mid="m-1").json()
    again = post_text(c, "namaste", mid="m-1").json()
    assert again["duplicate"] is True and again["replies"] == first["replies"] and again["replies"]


def test_same_msg_id_from_two_people_is_not_a_duplicate(tmp_path):
    c, _, _ = make(tmp_path)
    post_text(c, "namaste", sid="person-a", mid="m1")
    r = post_text(c, "namaste", sid="person-b", mid="m1").json()
    assert r["duplicate"] is False and r["replies"]


def test_case_detail_shows_the_five_agents_at_work(tmp_path):
    from app.demo_seed import seed
    c, _, app = make(tmp_path, DEMO_PUBLIC=True)
    rid, _ = seed(app.state.service)
    agents = c.get(f"/api/cases/{rid}").json()["agents"]
    by = {a["key"]: a for a in agents}
    assert {"document", "scheme", "cost", "finance", "recovery", "supervisor"} <= set(by)
    assert by["document"]["count"] >= 1 and by["recovery"]["count"] >= 1


def test_worker_accepts_a_flagged_stage_photo(tmp_path):
    from app.domain.models import DocFields
    from app.domain.photo_check import PhotoCheck, REVIEW
    c, _, app = make(tmp_path)
    cid = _consented_case(c)
    svc = app.state.service
    svc.add_document(cid, DocFields("stage_photo", stage=1, confidence=0.9), "p/s.jpg",
                     check=PhotoCheck(REVIEW, ["Yahi photo pehle bhi aa chuki hai (stage 1)."], phash="0f0f0f0f0f0f0f0f"))
    docs = c.get(f"/api/cases/{cid}").json()["case"]["documents"]
    assert docs[-1]["check"]["verdict"] == REVIEW
    assert c.post(f"/api/cases/{cid}/photo/ffffffffffffffff/accept").status_code == 404
    assert c.post(f"/api/cases/{cid}/photo/0f0f0f0f0f0f0f0f/accept").status_code == 200
    detail = c.get(f"/api/cases/{cid}").json()
    assert detail["case"]["documents"][-1]["check"]["verdict"] == "accepted_by_person"
    assert any(e["type"] == "PHOTO_ACCEPTED" for e in detail["events"])


def test_audit_chain_verify_endpoint(tmp_path):
    c, _, app = make(tmp_path)
    cid = _consented_case(c)
    r = c.get(f"/api/cases/{cid}/audit/verify").json()
    assert r["ok"] and r["sealed"] >= 2 and len(r["head"]) == 64
    db = app.state.service.repo._db
    db.execute("update events set actor='someone' where case_id=? and type='CONSENT'", (cid,))
    db.commit()
    r = c.get(f"/api/cases/{cid}/audit/verify").json()
    assert not r["ok"] and r["broken_type"] == "CONSENT"
    assert c.get("/api/cases/nope/audit/verify").status_code == 404


def test_signed_passport_qr_verifies_publicly_and_flags_a_newer_case(tmp_path):
    c, _, app = make(tmp_path, WORKER_TOKEN="w")
    W = {"X-Worker-Token": "w"}
    c.post("/api/channel/inbound", json={"msg_id": "b1", "button_id": "consent:yes"}, headers={"X-Session-Id": "s"})
    cid = c.get("/api/cases", headers=W).json()["cases"][0]["id"]
    assert c.get(f"/api/cases/{cid}/credential").status_code == 401
    cred = c.get(f"/api/cases/{cid}/credential", headers=W).json()
    assert cred["qr_svg"].startswith("<svg") and "/verify#" in cred["verify_url"] and cred["did"].startswith("did:key:")
    import segno
    assert "/v/" in cred["short_url"] and segno.make(cred["short_url"], error="m").version <= 6  # phone-scannable
    code = cred["short_url"].rsplit("/", 1)[-1]
    assert c.get(f"/api/credential/{code}").json()["jws"] == cred["jws"]       # public lookup
    assert c.get(f"/v/{code}").status_code == 200
    assert c.get("/api/credential/doesnotexist").status_code == 404
    r = c.post("/api/credential/verify", json={"jws": cred["jws"]}).json()   # public: no worker token
    assert r["valid"] and r["current"] is True and r["credential"]["issuer"] == cred["did"]
    v = app.state.service.repo.get_case(cid).version
    assert c.post(f"/api/faults/{cid}/office_unavailable", headers=W).status_code == 200
    assert app.state.service.repo.get_case(cid).version > v
    r = c.post("/api/credential/verify", json={"jws": cred["jws"]}).json()
    assert r["valid"] and r["current"] is False
    assert c.post("/api/credential/verify", json={"jws": "nonsense"}).json()["valid"] is False
    page = c.get("/verify")
    assert page.status_code == 200 and "credential/verify" in page.text
    assert c.get("/api/credential/issuer").json()["did"] == cred["did"]


def test_case_detail_shows_the_consent_ledger(tmp_path):
    c, _, _ = make(tmp_path)
    cid = _consented_case(c)
    led = c.get(f"/api/cases/{cid}").json()["consent"]
    assert led[0]["action"] == "GIVEN" and led[0]["notice_version"] and "housing_case" in led[0]["purposes"]


def test_pages_are_revalidated_so_a_redeploy_shows_at_once(tmp_path):
    c, _, _ = make(tmp_path)
    for path in ("/", "/chat", "/dashboard", "/verify"):
        r = c.get(path)
        assert r.status_code == 200 and "no-cache" in r.headers.get("cache-control", ""), path


def test_health_supports_head_probes(tmp_path):
    client, _, _ = make(tmp_path)
    result = client.head("/api/health")
    assert result.status_code == 200
    assert result.content == b""
    assert result.headers["cache-control"] == "no-store"
    assert int(result.headers["x-app-uptime-seconds"]) >= 0
    assert client.get("/api/health").json()["ok"] is True
