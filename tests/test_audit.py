"""Hash-chained audit log: every case event carries the hash of the one before it, so an edit, a deletion
or a reorder anywhere in the history is caught by re-walking the chain."""
from datetime import datetime, timedelta

import pytest

from app.domain.audit import GENESIS, seal, verify
from app.domain.models import DocFields, Event
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository
from tests.fixtures_facts import RAMESH

T0 = datetime(2026, 12, 11, 10, 0)


def chain(n=4):
    out, prev = [], GENESIS
    for i in range(n):
        e = Event("c1", T0 + timedelta(minutes=i), "agent", f"E{i}", {"i": i, "naam": "Ramesh Lal"})
        e.payload = seal(e, prev)
        prev = e.payload["_hash"]
        out.append(e)
    return out


def test_untouched_chain_verifies():
    r = verify(chain())
    assert r["ok"] and r["sealed"] == 4 and r["legacy"] == 0 and r["broken_at"] is None
    assert r["head"] == chain()[-1].payload["_hash"]


def test_edited_payload_is_caught_at_that_event():
    es = chain()
    es[2].payload["naam"] = "Ramesh Kumar"
    r = verify(es)
    assert not r["ok"] and r["broken_at"] == 2 and r["broken_type"] == "E2"


def test_deleted_event_is_caught():
    es = chain()
    del es[1]
    r = verify(es)
    assert not r["ok"] and r["broken_at"] == 1


def test_swapped_events_are_caught():
    es = chain()
    es[1], es[2] = es[2], es[1]
    assert not verify(es)["ok"]


def test_events_from_before_sealing_count_as_legacy_not_tampering():
    old = [Event("c1", T0 - timedelta(days=1), "agent", "OLD", {"x": 1})]
    r = verify(old + chain())
    assert r["ok"] and r["legacy"] == 1 and r["sealed"] == 4


def test_seal_removed_after_sealing_started_is_tampering():
    es = chain()
    es[2].payload = {k: v for k, v in es[2].payload.items() if not k.startswith("_")}
    assert not verify(es)["ok"]


@pytest.fixture
def svc(tmp_path):
    return CaseService(SqliteRepository(str(tmp_path / "a.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: T0)


def _journey(svc):
    c = svc.get_or_create("web", "s1")
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, RAMESH, "chat")
    svc.add_document(c.id, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "p/a.png")
    svc.add_document(c.id, DocFields("land_record", name="Ramesh Kumar", owner_status="self", confidence=0.9), "p/l.png")
    return c.id


def test_service_seals_every_event_and_verifies(svc):
    cid = _journey(svc)
    r = svc.verify_audit(cid)
    assert r["ok"] and r["sealed"] >= 6 and r["legacy"] == 0


def test_editing_a_stored_event_in_the_database_is_caught(svc):
    cid = _journey(svc)
    db = svc.repo._db
    row = db.execute("select id, payload from events where case_id=? and type='DOCUMENT_ADDED' order by id limit 1",
                     (cid,)).fetchone()
    db.execute("update events set payload=? where id=?", (row[1].replace("0.95", "0.99"), row[0]))
    db.commit()
    r = svc.verify_audit(cid)
    assert not r["ok"] and r["broken_type"] == "DOCUMENT_ADDED"


def test_chains_are_per_case(svc):
    a = _journey(svc)
    b = svc.get_or_create("web", "s2").id
    svc.record_consent(b, "family")
    assert svc.verify_audit(a)["ok"] and svc.verify_audit(b)["ok"]
    assert svc.repo.events_in_order(b)[0].payload["_prev"] == GENESIS
