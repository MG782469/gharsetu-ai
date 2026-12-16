import pytest

from app.domain.names import name_match, normalise_name


@pytest.mark.parametrize("a,b,expected", [
    ("Ramesh Kumar", "Ramesh Lal", "MISMATCH"),
    ("Ramesh Lal", "RAMESH LAL", "MATCH"),
    ("Shri Ramesh Lal", "Ramesh Lal", "MATCH"),
    ("रमेश लाल", "Ramesh Lal", "MATCH"),
    ("Ramesh Kr.", "Ramesh Kumar", "MATCH"),
    ("Sunita Devi", "Sunita Kumari", "MISMATCH"),
    ("Ramesh", "Ramesh Lal", "UNSURE"),
    (None, "Ramesh", "UNSURE"),
    ("Rames Lal", "Ramesh Lal", "MATCH"),
    ("सुनीता देवी", "Sunita Devi", "MATCH"),
    ("Mohan Prasad", "Mohan Pd", "MATCH"),
    ("Late Bhola Mahto", "Bhola Mahto", "MATCH"),
    ("Ramesh Lal", "Suresh Lal", "MISMATCH"),
])
def test_name_match(a, b, expected):
    assert name_match(a, b).result == expected


def test_mismatch_reason_mentions_surname_and_keeps_originals():
    m = name_match("Ramesh Kumar", "Ramesh Lal")
    assert "surname" in m.reason
    assert (m.a, m.b) == ("Ramesh Kumar", "Ramesh Lal")


def test_normalise_drops_honorifics():
    assert normalise_name("Smt. Sunita Devi") == ["sunita", "devi"]


@pytest.mark.parametrize("a,b,expected", [
    ("Rajesh Oraon", "Rakesh Oraon", "MISMATCH"),   # one letter apart but a different person: never a silent MATCH
    ("Kavita Devi", "Savita Devi", "MISMATCH"),
    ("Sunita Devi", "Sunita Debi", "MATCH"),      # b/v spelling
    ("Laxmi Devi", "Lakshmi Devi", "MATCH"),      # x / ksh
    ("Ramesh Prasad", "Ramesh Parsad", "MATCH"),  # same consonants
    ("Santosh Yadav", "Santosh Jadav", "MATCH"),  # y / j
    ("Rameshh Lal", "Ramesh Lal", "MATCH"),       # doubled letter
    ("Ramesh Lal", "R. Lal", "MATCH"),            # compatible, still blocked
])
def test_near_names_are_spelling_or_sent_to_a_person(a, b, expected):
    assert name_match(a, b).result == expected


@pytest.mark.parametrize("first,second", [
    ("Rajesh Oraon", "Rakesh Oraon"), ("Ramesh Lal", "R. Lal"),
    ("Manoj Sao", "Manoj Sahu"), ("Anand Dev Singh", "Anand Raj Singh"),
    ("Naina Singh", "Naina Rani Singh"), ("Ravi Lal", "R. Lal"),
])
def test_unsure_names_block_until_a_person_checks(tmp_path, first, second):
    from datetime import datetime
    from app.domain.models import BlockerType, DocFields
    from app.service import CaseService
    from app.storage.files import LocalFileStore
    from app.storage.sqlite_repo import SqliteRepository
    from tests.fixtures_facts import RAMESH
    svc = CaseService(SqliteRepository(str(tmp_path / "s.db")), LocalFileStore(str(tmp_path / "f")),
                      lambda: datetime(2026, 12, 11))
    c = svc.get_or_create("web", "x")
    svc.record_consent(c.id, "family")
    svc.update_facts(c.id, RAMESH, "chat")
    svc.add_document(c.id, DocFields("aadhaar", name=first, confidence=0.9), "a")
    svc.add_document(c.id, DocFields("land_record", name=second, owner_status="self", confidence=0.9), "l")
    t = next(t for t in svc.repo.get_case(c.id).tasks if t.key == "verify_names")
    assert t.blocker and t.blocker.type == BlockerType.DOCUMENT_MISMATCH
    assert not name_match(first, second).can_clear
    svc.add_document(c.id, DocFields("land_record", name=first, owner_status="self", confidence=0.95), "l2")
    assert not svc.name_problems(svc.repo.get_case(c.id))


@pytest.mark.parametrize("a,b", [("Pooja Kumari", "Puja Kumari"), ("Pankaj Tiwari", "Pankaj Tiwary")])
def test_common_spellings_match(a, b):
    assert name_match(a, b).result == "MATCH"
