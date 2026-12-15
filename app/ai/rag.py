"""Small cited corpus of official scheme texts. Answers always carry a source link."""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.domain.rules.engine import AUTHORITY_NOTE

CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "rag_corpus"
MAX_CHARS = 600
META_KEYS = ("source_url", "title", "publisher", "published_on", "retrieved_on", "scheme", "jurisdiction")
DEFAULT_CITATION = {"text": "", "title": "PMAY-G exclusion criteria (PIB, 3 Dec 2024)",
                    "source_url": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2080091",
                    "published_on": "2024-12-03"}


def _front_matter(md_text: str) -> tuple[dict, str]:
    meta: dict = {}
    if md_text.startswith("---"):
        head, _, body = md_text[3:].partition("\n---")
        for line in head.strip().splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
        return meta, body.strip()
    return meta, md_text.strip()


def chunk(md_text: str) -> list[dict]:
    meta, body = _front_matter(md_text)
    pieces: list[str] = []
    for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
        while len(para) > MAX_CHARS:
            cut = para.rfind(". ", 0, MAX_CHARS)
            cut = cut + 1 if cut > 100 else MAX_CHARS
            pieces.append(para[:cut].strip())
            para = para[cut:].strip()
        if pieces and len(pieces[-1]) + len(para) + 1 <= MAX_CHARS:
            pieces[-1] = pieces[-1] + "\n" + para
        else:
            pieces.append(para)
    out = []
    for i, text in enumerate(pieces):
        cid = hashlib.sha1(f"{meta.get('source_url', '')}#{i}".encode()).hexdigest()[:16]
        out.append({"id": cid, "text": text, **{k: meta.get(k, "") for k in META_KEYS}})
    return out


def load_corpus(directory: Path = CORPUS_DIR) -> list[dict]:
    chunks: list[dict] = []
    for f in sorted(directory.glob("*.md")):
        chunks.extend(chunk(f.read_text(encoding="utf-8")))
    return chunks


def prepare_public(repo, llm):
    """Install changed keyword sources first. Never wait for remote vectors to serve the chat."""
    existing = repo.indexed_rules()
    changed, pending = [], []
    model = getattr(llm, "embed_model", None)
    for chunk in load_corpus():
        previous, has_vector = existing.get(chunk["id"], ({}, False))
        if any(previous.get(k) != v for k, v in chunk.items()):
            changed.append(chunk)
        elif has_vector and previous.get("_embed_model") == model:
            continue
        pending.append(chunk)
    if changed:
        repo.upsert_rule_chunks(changed)

    def finish():
        if not pending:
            return 0
        vectors = llm.embed([x["title"] + "\n" + x["text"] for x in pending])
        if not vectors or len(vectors) != len(pending):
            return 0
        repo.upsert_rule_chunks([dict(chunk, embedding=vector, _embed_model=model)
                                 for chunk, vector in zip(pending, vectors)])
        return len(pending)
    return finish


def ingest(repo, llm) -> int:
    chunks = load_corpus()
    vectors = llm.embed([c["title"] + "\n" + c["text"] for c in chunks]) if chunks else None
    if vectors and len(vectors) == len(chunks):
        for c, v in zip(chunks, vectors):
            c["embedding"] = v
            c["_embed_model"] = getattr(llm, "embed_model", None)
    repo.upsert_rule_chunks(chunks)
    return len(chunks)


def _citation(c: dict) -> dict:
    return {"text": c.get("text", ""), "title": c.get("title", ""), "source_url": c.get("source_url", ""),
            "published_on": c.get("published_on", "")}


def search(repo, llm, query: str, k: int = 3) -> list[dict]:
    vec = llm.embed([query])
    hits = repo.rule_chunks_search(vec[0] if vec else None, query, k)
    return [_citation(h) for h in hits]


def scheme_answer(question: str, citations: list[dict]) -> dict:
    cites = [c for c in citations if c.get("source_url", "").startswith("https://")] or [DEFAULT_CITATION]
    lines = []
    for c in cites[:2]:
        if c["text"]:
            lines.append(c["text"].split("\n")[0][:300])
    sources = "\n".join(f"Source: {c['title']} — {c['source_url']}" for c in cites[:2])
    body = "\n\n".join(lines) if lines else "Is sawaal par official text mein seedhi jaankari nahi mili."
    draft = f"{body}\n\n{sources}\n\n{AUTHORITY_NOTE}"
    return {"kind": "scheme_info", "question": question, "citations": cites[:2], "draft_hi": draft}
