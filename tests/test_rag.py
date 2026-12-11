from app.ai import rag
from app.ai.llm import FakeLLM
from app.storage.sqlite_repo import SqliteRepository

MD = """---
source_url: https://x.gov.in/a
title: T
publisher: P
published_on: 2024-12-03
retrieved_on: 2026-12-11
scheme: PMAY-G
jurisdiction: India
---
""" + ("Para one about income tax. " * 20) + "\n\n" + ("Para two about professional tax. " * 20)


def test_chunk_keeps_metadata():
    chunks = rag.chunk(MD)
    assert len(chunks) >= 2
    for c in chunks:
        assert c["source_url"] == "https://x.gov.in/a" and c["scheme"] == "PMAY-G"
        assert len(c["text"]) <= 700 and c["id"]


def test_keyword_search_finds_pib_exclusion(tmp_path):
    repo = SqliteRepository(str(tmp_path / "r.sqlite3"))
    rag.ingest(repo, FakeLLM({}))
    cites = rag.search(repo, FakeLLM({}), "professional tax dene wale ko milega?", k=3)
    assert cites and "PRID=2080091" in cites[0]["source_url"]


def test_scheme_answer_always_cites(tmp_path):
    repo = SqliteRepository(str(tmp_path / "r.sqlite3"))
    rag.ingest(repo, FakeLLM({}))
    res = rag.scheme_answer("Abua awas mein kitna paisa milta hai", rag.search(repo, FakeLLM({}), "Abua awas paisa", 3))
    assert res["citations"] and all(c["source_url"].startswith("https://") for c in res["citations"])
    assert "Source:" in res["draft_hi"] and "verification" in res["draft_hi"]


def test_scheme_answer_without_hits_still_cites_official():
    res = rag.scheme_answer("kuch bhi", [])
    assert res["citations"] and res["citations"][0]["source_url"].startswith("https://")


def test_sqlite_search_uses_embeddings_when_present(tmp_path):
    from app.storage.sqlite_repo import SqliteRepository
    repo = SqliteRepository(str(tmp_path / "r.db"))
    repo.upsert_rule_chunks([
        {"id": "a", "text": "alpha words here", "source_url": "https://a", "embedding": [1.0, 0.0]},
        {"id": "b", "text": "beta words here", "source_url": "https://b", "embedding": [0.0, 1.0]},
    ])
    got = repo.rule_chunks_search([0.1, 0.9], "kuch bhi hinglish", 1)
    assert got[0]["id"] == "b" and "embedding" not in got[0]
