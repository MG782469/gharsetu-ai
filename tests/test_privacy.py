"""DPDP: consent is recorded with its notice and purposes; a family can erase everything from the chat.
The consent ledger keeps only proof that consent was given and that erasure was done — no personal data."""
import json
from datetime import datetime

import pytest

from app.agents.graph import CONSENT_TEXT, build_graph, run_turn
from app.ai.llm import FakeLLM
from app.channel.whatsapp import Inbound
from app.domain.models import DocFields
from app.service import NOTICE_VERSION, CaseService
from app.storage.files import LocalFileStore, SupabaseFileStore
from app.storage.sqlite_repo import SqliteRepository
from tests.fixtures_facts import RAMESH

NOW = datetime(2026, 12, 11, 10, 0)


@pytest.fixture
def svc(tmp_path):
    return CaseService(SqliteRepository(str(tmp_path / "p.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)


def _full_case(svc):
    c = svc.get_or_create("web", svc.case_key("web", "sender-77x"))
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, RAMESH, "chat")
    path = svc.files.put(c.id, "aadhaar-1.jpg", b"img", "image/jpeg")
    svc.add_document(c.id, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), path)
    svc.repo.save_credential("code1", c.id, "a.b.c")
    return c.id, path


def test_consent_is_ledgered_with_notice_and_purposes(svc):
    cid, _ = _full_case(svc)
    led = svc.consent_ledger(cid)
    assert led[0]["action"] == "GIVEN" and led[0]["notice_version"] == NOTICE_VERSION
    assert "housing_case" in led[0]["purposes"]


def test_erase_removes_case_events_files_and_codes_but_keeps_proof(svc, tmp_path):
    cid, path = _full_case(svc)
    r = svc.erase_case(cid, by="family")
    assert svc.repo.get_case(cid) is None and svc.repo.events_in_order(cid) == []
    assert svc.repo.get_credential("code1") is None
    assert not (tmp_path / "f" / path).exists()
    assert r["files_deleted"] == 1 and r["reference"].startswith("ERASE-")
    led = svc.consent_ledger(cid)
    assert [x["action"] for x in led] == ["GIVEN", "ERASED"]
    text = json.dumps(led, ensure_ascii=False)
    for personal in ("Ramesh", "Lal", "sender-77x", svc.case_key("web", "sender-77x")):
        assert personal not in text


def test_consent_notice_tells_how_to_erase():
    assert "mitao" in CONSENT_TEXT.lower()


def _say(g, text=None, button=None, mid=[0]):
    mid[0] += 1
    kind = "button" if button else "text"
    return run_turn(g, Inbound(f"e{mid[0]}", "sender-77x", NOW, kind, text, None, None, button, channel="web"))


def test_family_erases_from_chat_after_confirming(svc):
    g = build_graph(svc, FakeLLM({}), None, None)
    cid, _ = _full_case(svc)
    out = _say(g, "mera data mitao")
    ids = [b["id"] for r in out.replies for b in r.get("buttons", [])]
    assert "erase:yes" in ids and "erase:no" in ids and svc.repo.get_case(cid) is not None
    _say(g, button="erase:no")
    assert svc.repo.get_case(cid) is not None
    _say(g, "delete my data")
    out = _say(g, button="erase:yes")
    assert svc.repo.get_case(cid) is None
    assert "deleted" in " ".join(r["text"] for r in out.replies).lower()
    again = _say(g, "namaste")
    assert again.case_id != cid and "do you agree" in " ".join(r["text"] for r in again.replies).lower()


def test_supabase_store_deletes_every_object_of_the_case(monkeypatch):
    calls = []

    class R:
        def __init__(self, data=None):
            self._d = data

        def raise_for_status(self):
            pass

        def json(self):
            return self._d

    def post(url, **kw):
        calls.append(("post", url, kw.get("json")))
        return R([{"name": "a.jpg"}, {"name": "b.jpg"}])

    def request(method, url, **kw):
        calls.append((method, url, kw.get("json")))
        return R({})
    import app.storage.files as f
    monkeypatch.setattr(f.httpx, "post", post)
    monkeypatch.setattr(f.httpx, "request", request)
    n = SupabaseFileStore("https://x.supabase.co", "k", "docs").delete_case("case-1")
    assert n == 2
    assert calls[0][1].endswith("/storage/v1/object/list/docs") and calls[0][2]["prefix"] == "case-1/"
    assert calls[1][0] == "DELETE" and calls[1][2] == {"prefixes": ["case-1/a.jpg", "case-1/b.jpg"]}
