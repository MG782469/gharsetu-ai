"""Offline release checks. No provider credentials or outgoing messages."""
import hashlib
import hmac
import json

import pytest

from app.api.ratelimit import RateLimiter
from app.channel.whatsapp import outbound_parts
from app.domain.places import parcel_request
from app.voice.review import location_hint
from tests.test_api import make, post_text


def test_rate_window_reports_remaining_seconds():
    now = [0.0]
    limiter = RateLimiter(1, clock=lambda: now[0])
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") == 60
    now[0] = 58.4
    assert limiter.retry_after("a") == 2
    assert limiter.allow("b")
    now[0] = 60
    assert limiter.allow("a")


def test_fast_family_can_answer_41st_turn(tmp_path):
    client, _, _ = make(tmp_path)
    def post(body):
        return client.post("/api/channel/inbound", headers={"X-Session-Id": "sess-1"}, json=body)
    assert post({"button_id": "consent:yes"}).status_code == 200
    for i in range(39):
        assert post_text(client, "status", mid=f"status{i}").status_code == 200
    assert post_text(client, "status", mid="turn41").status_code == 200
    r = post_text(client, "status", mid="turn42")
    assert r.status_code == 429 and 1 <= int(r.headers["Retry-After"]) <= 60
    assert post({"button_id": "fact:not_a_question:no"}).status_code == 429
    assert post({"button_id": "confirm:yes", "text": "hi"}).status_code == 429
    assert post({"button_id": "confirm:no"}).status_code == 200


def test_guided_requests_are_limited_too(tmp_path):
    client, _, _ = make(tmp_path, RATE_LIMIT_PER_MIN=2)
    statuses = [client.post("/api/channel/inbound", headers={"X-Session-Id":"sess-1"},
                           json={"button_id": "confirm:no"}).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]


@pytest.mark.parametrize("line", [
    "खसरा नंबर ११ और खाता नंबर ४, विलेज नयापुर तहसील रामनगर",
    "plot number eleven. Village नयापुर, tehsil Ramnagar",
    "गाँव नयापुर, खसरा नंबर ११",
])
def test_village_before_or_after_parcel(line):
    assert parcel_request(line) == "नयापुर"


def test_speech_selection_is_only_a_hint():
    clear = "खसरा नंबर ११ खाता नंबर ४ विलेज नयापुर तहसील रामनगर"
    partial = "खाता number eleven, खाता number four, believe नया, तहसील रामनगर"
    assert location_hint(partial, clear) == "hindi_alternative"
    assert location_hint(clear, partial) == "heard"
    assert location_hint(clear, clear.replace("नयापुर", "नगरपुर")) is None
    assert location_hint("status", "मेरी स्थिति") is None


def test_all_whatsapp_choices_and_message_parts_survive():
    text = "Complete terms and conditions. " * 100
    choices = [{"id": f"choice{i}", "title": f"Choice {i}"} for i in range(14)]
    parts = list(outbound_parts("demo", {"text": text, "buttons": choices}))
    plain = "".join(p["text"]["body"] for p in parts if p["type"] == "text")
    menus = [p["interactive"] for p in parts if p["type"] == "interactive"]
    assert plain + menus[0]["body"]["text"] == text
    assert all(len(m["body"]["text"]) <= 1024 for m in menus)
    ids = [r["id"] for m in menus for r in m["action"]["sections"][0]["rows"]]
    assert ids == [item["id"] for item in choices]


def test_missing_wa_config_cannot_silently_consume_messages(tmp_path):
    client, http, _ = make(tmp_path, WHATSAPP_MODE="live")
    assert client.get("/api/health").json()["whatsapp_config"] == "incomplete"
    assert client.post("/webhook/whatsapp", json={}).status_code == 503
    assert not http.calls


def test_whatsapp_signed_handshake_choice_and_backpressure(tmp_path):
    client, http, _ = make(tmp_path, WHATSAPP_MODE="live", WHATSAPP_TOKEN="unit-token",
        WHATSAPP_PHONE_NUMBER_ID="test-id", WHATSAPP_VERIFY_TOKEN="verify", WHATSAPP_APP_SECRET="secret",
        RATE_LIMIT_PER_MIN=2)
    url = "/webhook/whatsapp"
    assert client.get("/api/health").json()["whatsapp_config"] == "configured"
    assert client.get(url, params={"hub.mode":"subscribe","hub.verify_token":"verify","hub.challenge":"abc"}).text=="abc"
    def inbound(n, payload):
        message = {"id": f"wamid.test{n}", "from":"demo", "timestamp":"123", **payload}
        obj = {"entry":[{"changes":[{"value":{"messages":[message]}}]}]}
        raw = json.dumps(obj).encode()
        sig = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
        return client.post(url, content=raw, headers={"X-Hub-Signature-256":"sha256="+sig})
    assert inbound(1, {"type":"text","text":{"body":"hello"}}).status_code == 200
    sent = http.calls[-1][2]["interactive"]["action"]["buttons"]
    assert any(b["reply"]["id"] == "consent:yes" for b in sent)
    choice = {"type":"interactive","interactive":{"list_reply":{"id":"consent:yes","title":"Yes"}}}
    assert inbound(2, choice).status_code == 200
    assert "where" in http.calls[-1][2]["text"]["body"].lower()
    count = len(http.calls)
    limited = inbound(3, choice)
    assert limited.status_code == 429 and "Retry-After" in limited.headers
    assert len(http.calls) == count


def test_whatsapp_config_check_never_prints_credentials(capsys):
    from app.config import Settings
    from scripts.check_whatsapp import check
    from types import SimpleNamespace
    settings = Settings(WHATSAPP_APP_SECRET="dummy-secret", WHATSAPP_VERIFY_TOKEN="dummy-verify",
                        WHATSAPP_PHONE_NUMBER_ID="98765", WHATSAPP_TOKEN="dummy-access", WHATSAPP_GRAPH_VERSION="v23.0")
    def read(url, **kwargs):
        assert url == "https://graph.facebook.com/v23.0/98765"
        assert kwargs["headers"]["Authorization"] == "Bearer dummy-access"
        return SimpleNamespace(status_code=200, json=lambda: {"id":"98765"})
    assert check(settings, online=True, get=read) == 0
    assert check(Settings(), online=False) == 1
    output = capsys.readouterr().out
    assert "dummy-" not in output and "98765" not in output


def test_failed_delivery_stops_multipart_without_exposing_credentials(caplog):
    from app.channel.meta import MetaClient

    calls = []

    class Offline:
        def post(self, *args, **kwargs):
            calls.append(1)
            raise TimeoutError("sensitive-detail")

    client = MetaClient("private-token", "12345", http=Offline())
    assert client.send("private-recipient", {"text": "a" * 9000}) is False
    assert len(calls) == 1
    assert "TimeoutError" in caplog.text
    assert all(x not in caplog.text for x in ("private-recipient", "private-token", "sensitive-detail"))
