# AI quality — live Gemini run

Run 2026-12-11 · model `gemini-3.1-flash-lite` · **synthetic, in-sample set** (written by the team; not field data). The AI only reads and phrases; eligibility, money, task status and approvals are decided by tested code, so an AI miss here asks the family again instead of changing a decision.

History: the first run on 2026-12-11 scored 9/15 on scheme sources — local search was keyword-only and the outdated myScheme PMAY-G exclusion list ranked above the PIB Dec 2024 release. Fixed by vector search in the local store and a short Hinglish summary in each source note. The numbers below are after that fix, on the same questions, so they are in-sample.

## Understanding (intent + facts), 30 Hindi/Hinglish messages: 29/30

Median latency 2078 ms, max 8079 ms.

- ❌ `PMAY-G mein kitna paisa milta hai?` → intent ASK_COST (want ASK_SCHEME)

## Document reading (Gemini vision), 11 synthetic specimens: 11/11

Median latency 3069 ms, max 5043 ms.

No misses.

## Scheme questions answered from the right official source, top-2 retrieval: 15/15

No misses.

## Devanagari transliteration (11 Dec 2026), 12 real reply texts × 3 live runs: 36/36 passed the guard

Model gemini-3.1-flash-lite, one call per turn, 5.3–12.7 s per call (one 503 retried on another key).
Guard per text: same ASCII numbers, every masked token back exactly once (SIMULATED label, links, SIM- references,
PMAY-G / AAY / POTENTIAL_MATCH), no Devanagari digits, no forbidden word. A text that fails stays in Roman.
Observation: English loan words (Plinth, simulated, Block office) and names inside quotes are often left in Roman;
numbers and labels were never changed.
