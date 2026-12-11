from datetime import datetime, timedelta

import pytest

from app.domain.followups import Followup
from app.domain.models import Approval, Event
from app.storage.repo import VersionConflict
from app.storage.sqlite_repo import SqliteRepository
from tests.fixtures_case import NOW, ramesh_case


@pytest.fixture
def repo(tmp_path):
    return SqliteRepository(str(tmp_path / "t.sqlite3"))


def run_contract(repo):
    c = ramesh_case("mismatch")
    c.phone_hash = "abc"
    repo.save_case(c, expected_version=0)
    got = repo.get_case("ramesh")
    assert got.facts == c.facts and got.tasks == c.tasks and got.documents == c.documents
    assert got.consent_at == c.consent_at and repo.get_case_by_phone("abc").id == "ramesh"
    assert [x.id for x in repo.list_cases()] == ["ramesh"]

    with pytest.raises(VersionConflict):
        repo.save_case(c, expected_version=7)
    c.version = 2
    repo.save_case(c, expected_version=1)
    assert repo.get_case("ramesh").version == 2

    for i in range(3):
        repo.append_event(Event("ramesh", NOW + timedelta(minutes=i), "agent", f"E{i}", {"i": i}))
    assert [e.type for e in repo.events("ramesh")] == ["E2", "E1", "E0"]

    assert repo.seen_message("m1") is False and repo.seen_message("m1") is True

    ap = [Approval("ramesh", "share_readiness_pack", 2, "family", NOW)]
    repo.save_approvals("ramesh", ap)
    assert repo.approvals("ramesh") == ap
    repo.mark_executed("ramesh", "share_readiness_pack", 2)
    assert repo.executed("ramesh") == {("share_readiness_pack", 2)}

    fu = [Followup("ramesh", NOW + timedelta(days=3), "office_visit", {"task": "fix"})]
    repo.save_followups("ramesh", fu)
    assert repo.followups("ramesh") == fu
    assert repo.all_due_followups(NOW + timedelta(days=4)) == fu
    assert repo.all_due_followups(NOW) == []

    repo.upsert_rule_chunks([{"id": "pib-1", "source_url": "https://pib", "title": "PIB", "published_on": "2024",
                              "text": "Households paying professional tax are excluded", "embedding": None},
                             {"id": "aay-1", "source_url": "https://myscheme", "title": "AAY", "published_on": "2026",
                              "text": "Three rooms and a kitchen", "embedding": None}])
    hits = repo.rule_chunks_search(None, "professional tax", 2)
    assert hits[0]["id"] == "pib-1"

    repo.delete_case("ramesh")
    assert repo.get_case("ramesh") is None


def test_sqlite_contract(repo):
    run_contract(repo)
