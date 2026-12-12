"""Live AI quality check (needs GEMINI_API_KEY): understanding, document reading, scheme-answer sources.

Writes docs/AI_QUALITY.md with accuracy and every miss. Synthetic, in-sample set.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ai.llm import GeminiPool  # noqa: E402
from app.ai.rag import search  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.states import STATE_CODES  # noqa: E402
from app.storage.repo import make_repo  # noqa: E402

SET = json.loads((ROOT / "bench" / "ai_quality_set.json").read_text(encoding="utf-8"))


def _norm(k, v):
    if k == "state" and isinstance(v, str):
        return STATE_CODES.get(v.strip().lower(), v.strip().upper())
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def utterances(llm):
    rows = []
    for u in SET["utterances"]:
        t = time.monotonic()
        got = llm.understand(u["text"], "")
        ms = int((time.monotonic() - t) * 1000)
        miss = []
        if got.intent.value != u["intent"]:
            miss.append(f"intent {got.intent.value} (want {u['intent']})")
        for k, want in u.get("facts", {}).items():
            have = _norm(k, getattr(got.facts, k))
            if have != _norm(k, want):
                miss.append(f"{k}={have} (want {want})")
        for k in ("scheme", "house_type"):
            if k in u and getattr(got, k) != u[k]:
                miss.append(f"{k}={getattr(got, k)} (want {u[k]})")
        rows.append({"text": u["text"], "ok": not miss, "miss": miss, "ms": ms, "fallback": got.fallback})
    return rows


def documents(llm):
    rows = []
    for name, want in SET["documents"].items():
        t = time.monotonic()
        got = llm.read_document((ROOT / "demo_assets" / name).read_bytes(), "image/png")
        ms = int((time.monotonic() - t) * 1000)
        miss = [f"{k}={getattr(got, k)} (want {v})" for k, v in want.items() if getattr(got, k) != v]
        rows.append({"text": name, "ok": not miss, "miss": miss, "ms": ms})
    return rows


def scheme(llm, repo):
    rows = []
    for q in SET["scheme_questions"]:
        hits = search(repo, llm, q["q"], k=2)
        urls = [h["source_url"] for h in hits]
        ok = any(q["source"] in u for u in urls)
        rows.append({"text": q["q"], "ok": ok, "miss": [] if ok else [f"got {urls} (want …{q['source']})"]})
    return rows


def _section(title, rows):
    ok = sum(r["ok"] for r in rows)
    lines = [f"## {title}: {ok}/{len(rows)}", ""]
    if "ms" in rows[0]:
        ms = sorted(r["ms"] for r in rows)
        lines.append(f"Median latency {ms[len(ms) // 2]} ms, max {ms[-1]} ms.")
        lines.append("")
    misses = [r for r in rows if not r["ok"]]
    lines += [f"- ❌ `{r['text']}` → {'; '.join(r['miss'])}" for r in misses] or ["No misses."]
    return lines, ok, len(rows)


def main():
    s = Settings.from_env()
    llm = GeminiPool(s.gemini_keys, s.GEMINI_MODEL, s.GEMINI_EMBED_MODEL)
    repo = make_repo(s)
    parts = {"Understanding (intent + facts), 30 Hindi/Hinglish messages": utterances(llm),
             "Document reading (Gemini vision), 11 synthetic specimens": documents(llm),
             "Scheme questions answered from the right official source, top-2 retrieval": scheme(llm, repo)}
    out = ["# AI quality — live Gemini run", "",
           f"Run {date.today().isoformat()} · model `{s.GEMINI_MODEL}` · **synthetic, in-sample set** "
           "(written by the team; not field data). The AI only reads and phrases; eligibility, money, task status "
           "and approvals are decided by tested code, so an AI miss here asks the family again instead of "
           "changing a decision.", "",
           "History: the first run on 2026-12-11 scored 9/15 on scheme sources — local search was keyword-only "
           "and the outdated myScheme PMAY-G exclusion list ranked above the PIB Dec 2024 release. Fixed by "
           "vector search in the local store and a short Hinglish summary in each source note. The numbers "
           "below are after that fix, on the same questions, so they are in-sample.", ""]
    summary = {}
    for title, rows in parts.items():
        lines, ok, n = _section(title, rows)
        out += lines + [""]
        summary[title] = {"passed": ok, "total": n}
    (ROOT / "docs" / "AI_QUALITY.md").write_text("\n".join(out), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    main()
