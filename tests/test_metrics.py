"""Observability: every AI call and every chat turn is measured, so the operator sees latency, retries,
backup-model use and outages instead of guessing. Nothing about the message itself is recorded."""
import json
from datetime import datetime

from app.ai import llm as llm_mod
from app.ai.llm import GeminiPool
from app.ai.metrics import Metrics


def test_summary_counts_and_percentiles():
    m = Metrics()
    for ms in range(1, 101):
        m.record("understand", ok=ms != 100, ms=ms, tries=1)
    s = m.summary()["ops"]["understand"]
    assert s["calls"] == 100 and s["ok"] == 99 and s["p50_ms"] == 50 and s["p95_ms"] == 95


def test_buffer_keeps_only_recent_calls():
    m = Metrics(size=10)
    for _ in range(25):
        m.record("reply", ok=True, ms=5)
    assert m.summary()["ops"]["reply"]["calls"] == 10


def test_pool_records_retry_on_second_key_and_full_failure():
    tick = iter(range(0, 10000, 1))
    calls = {"n": 0}

    def transport(key, model, contents, cfg):
        calls["n"] += 1
        if key == "bad":
            raise RuntimeError("quota")
        return json.dumps({"intent": "GREETING", "facts": {}, "confidence": 0.9})
    m = Metrics()
    pool = GeminiPool(["bad", "good"], "m", "e", transport=transport, clock=lambda: next(tick) / 1000, metrics=m)
    pool.understand("namaste", "")
    s = m.summary()["ops"]["understand"]
    assert s["calls"] == 1 and s["ok"] == 1 and s["retries"] == 1
    dead = GeminiPool(["bad"], "m", "e", transport=transport, metrics=m)
    dead.write_reply({"kind": "x", "draft_hi": "Namaste"}, "hi", False)
    assert m.summary()["ops"]["reply"]["ok"] == 0
    assert m.summary()["outages"] == 1


def test_backup_model_use_is_counted(monkeypatch):
    m = Metrics()
    monkeypatch.setattr(llm_mod, "METRICS_SINK", m)
    seen = []

    def gen(model):
        seen.append(model)
        if model != llm_mod.FALLBACK_MODEL:
            raise RuntimeError("503 UNAVAILABLE overloaded")
        return "ok"
    assert llm_mod._with_backup_model(gen, "gemini-3.5-flash-lite") == "ok"
    assert m.summary()["backup_model_used"] == 1


def test_turn_latency_is_recorded_and_reported(tmp_path):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.ai.llm import FakeLLM
    from app.config import Settings
    s = Settings(CASE_DB_PATH=str(tmp_path / "o.sqlite3"))
    app = create_app(s, llm=FakeLLM({}), clock=lambda: datetime(2026, 12, 11, 10), upload_root=str(tmp_path / "u"),
                     start_scheduler=False)
    c = TestClient(app)
    c.post("/api/channel/inbound", json={"msg_id": "1", "text": "namaste"}, headers={"X-Session-Id": "s"})
    ops = c.get("/api/ops").json()
    assert ops["ops"]["turn"]["calls"] == 1 and ops["ops"]["turn"]["p50_ms"] >= 0
    assert "namaste" not in json.dumps(ops)


def test_tokens_turn_into_cost_per_turn_at_the_published_price():
    m = Metrics()
    m.tokens(1_000_000, 0)
    m.tokens(0, 1_000_000)
    m.record("turn", True, 10)
    m.record("turn", True, 10)
    s = m.summary()
    assert s["tokens_in"] == 1_000_000 and s["tokens_out"] == 1_000_000
    assert s["cost_usd"] == round(0.30 + 2.50, 6) and s["cost_usd_per_turn"] == round(2.80 / 2, 6)
    assert "ai.google.dev" in s["price_source"]


def test_usage_metadata_is_read_and_missing_metadata_is_ignored(monkeypatch):
    m = Metrics()
    monkeypatch.setattr(llm_mod, "METRICS_SINK", m)

    class U:
        prompt_token_count, candidates_token_count, thoughts_token_count = 120, 30, 5

    class Resp:
        usage_metadata = U()
    llm_mod._record_usage(Resp())
    llm_mod._record_usage(object())
    s = m.summary()
    assert s["tokens_in"] == 120 and s["tokens_out"] == 35  # thinking tokens are billed as output
