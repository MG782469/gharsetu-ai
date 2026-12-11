"""Load data/rag_corpus into the configured store (Supabase pgvector if DATABASE_URL is set)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.llm import GeminiPool  # noqa: E402
from app.ai.rag import ingest  # noqa: E402
from app.config import Settings  # noqa: E402
from app.storage.repo import make_repo  # noqa: E402

if __name__ == "__main__":
    s = Settings.from_env()
    n = ingest(make_repo(s), GeminiPool(s.gemini_keys, s.GEMINI_MODEL, s.GEMINI_EMBED_MODEL))
    print(f"ingested {n} chunks into {s.storage_backend}")
