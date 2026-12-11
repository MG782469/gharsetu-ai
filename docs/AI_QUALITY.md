# AI quality — live Gemini run

Run 2026-12-11 · model `gemini-3.5-flash-lite` · **synthetic, in-sample set** (written by the team; not field data). The AI only reads and phrases; eligibility, money, task status and approvals are decided by tested code, so an AI miss here asks the family again instead of changing a decision.

History: the first run on 2026-12-11 scored 9/15 on scheme sources — local search was keyword-only and the outdated myScheme PMAY-G exclusion list ranked above the PIB Dec 2024 release. Fixed by vector search in the local store and a short Hinglish summary in each source note. The numbers below are after that fix, on the same questions, so they are in-sample.

## Understanding (intent + facts), 30 Hindi/Hinglish messages: 28/30

Median latency 1229 ms, max 15254 ms.

- ❌ `mera naam Ramesh Lal hai, Ranchi zila, Jharkhand` → state=None (want JH)
- ❌ `PMAY-G mein kitna paisa milta hai?` → intent ASK_COST (want ASK_SCHEME)

## Document reading (Gemini vision), 11 synthetic specimens: 10/11

Median latency 4198 ms, max 15635 ms.

- ❌ `stage_1.png` → doc_type=unavailable (want stage_photo); stage=None (want 1)

## Scheme questions answered from the right official source, top-2 retrieval: 15/15

No misses.

## Model change (11 Dec 2026, evening)

From 11 Dec Gemini rejected `thinking_budget=0` with `400 INVALID_ARGUMENT`, and `gemini-3.1-flash-lite` answered `503 overloaded`
on every key. The app kept working on its fixed-rule fallback, but the AI was not being used. Fixed: Gemini 3 models now get
`thinking_level="minimal"`, a rejected setting is retried without it, an overloaded model is retried on the backup model, and the
default model is `gemini-3.5-flash-lite` (backup `gemini-3.1-flash-lite`). The run above is on the new model.

The two misses above, re-run 3 times each right after: `stage_1.png` read as stage_photo, stage 1, 3/3 (the miss was the
service not answering, shown to the family as "seva vyast", not as a bad photo); the Ranchi message gave state Jharkhand,
district Ranchi, 3/3. They stay counted as misses.
Earlier run on `gemini-3.1-flash-lite` (same day, morning): understanding 29/30, documents 11/11, sources 15/15.

## Devanagari transliteration (11 Dec 2026), 12 real reply texts × 3 live runs: 36/36 passed the guard

Model gemini-3.1-flash-lite, one call per turn, 5.3–12.7 s per call (one 503 retried on another key).
Guard per text: same ASCII numbers, every masked token back exactly once (SIMULATED label, links, SIM- references,
PMAY-G / AAY / POTENTIAL_MATCH), no Devanagari digits, no forbidden word. A text that fails stays in Roman.
Observation: English loan words (Plinth, simulated, Block office) and names inside quotes are often left in Roman;
numbers and labels were never changed.
