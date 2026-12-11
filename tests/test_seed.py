from datetime import datetime

from app.demo_seed import seed
from app.domain.models import BlockerType
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository

NOW = datetime(2026, 12, 11, 10, 0)


def _blockers(case):
    return {t.blocker.type for t in case.tasks if t.blocker}


def test_seed_creates_ramesh_and_sunita_with_their_blockers(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "s.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    ids = seed(svc)
    ramesh, sunita = (svc.repo.get_case(i) for i in ids)
    assert ramesh.facts.applicant_name == "Ramesh Lal" and ramesh.consent_at
    assert BlockerType.DOCUMENT_MISMATCH in _blockers(ramesh)
    assert sunita.facts.applicant_name == "Sunita Devi"
    assert BlockerType.OWNER_NOT_APPLICANT in _blockers(sunita)


def test_seed_is_repeatable(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "s.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    first = seed(svc)
    again = seed(svc)
    assert first == again
    assert len(svc.repo.get_case(again[0]).documents) == 2


def test_bootstrap_loads_sources_and_demo_cases_once(tmp_path):
    from app.ai.llm import FakeLLM
    from app.demo_seed import bootstrap
    svc = CaseService(SqliteRepository(str(tmp_path / "s.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    first = bootstrap(svc, FakeLLM({}))
    assert first == {"chunks": first["chunks"], "seeded": 2} and first["chunks"] >= 4
    assert svc.repo.rule_chunks_search(None, "PMAY-G exclusion", 1)
    again = bootstrap(svc, FakeLLM({}))
    assert again["seeded"] == 0 and len(svc.repo.list_cases()) == 2
