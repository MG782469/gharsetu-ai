# 🏠 GharSetu AI — zameen se pakka ghar tak

**An agentic AI caseworker that walks a rural family from land they own to a pucca home, on WhatsApp, in Hindi, by text or voice.**

Tech4Bharat · Theme: Real Estate & Land · **PS 1.1 "Rural families cannot turn land they own into a home"** · Agentic AI track · Team GharSetu (BIT Mesra)

| | |
|---|---|
| Live demo | _link added after the Render deploy_ |
| Demo video | _link added after recording_ |
| Try it | `/chat` (family, WhatsApp-look) · `/dashboard` (JanAI Café worker) · `/` (60-second tour) |

> Demo · Simulated WhatsApp channel · Synthetic data only.
> Every government, bank or portal action is **SIMULATED — no government, bank or portal system contacted**.

![Landing](docs/screenshots/landing.jpg)

## What it does

Ramesh (2 acres irrigated, ₹40,000 savings, kachcha house, Ranchi) messages GharSetu. The agent:

1. **Understands** Hindi / Hinglish text or a voice note (Gnani Prisma STT) and reads every number back: *"Maine ₹40,000 likha — sahi hai?"* Families who read Hindi script tap **हिंदी लिपि में** (or type "hindi lipi mein likho") and every reply arrives in Devanagari: Gemini transliterates, while numbers, links, references and the SIMULATED label are locked and checked.
2. **Screens schemes with code, not the AI**: PMAY-G (PIB 3 Dec 2024 criteria) and Jharkhand Abua Awas Yojana. The result is *potential match / unverified / likely excluded*, never "eligible", and comes with its source link and *"Gram Sabha / official verification final hai."*
3. **Reads documents** (Gemini vision): Aadhaar says "Ramesh Lal", the khatiyan says "Ramesh Kumar". That becomes a **blocker**. The agent creates a corrective task for the Panchayat, pauses only the work that depends on it, and keeps the rest moving. When the corrected record arrives, it re-plans by itself.
4. **Costs the house and plans the money stage by stage**: two rooms ₹1,55,000 vs three floors ₹15,00,000 (indicative). The **largest gap is ₹35,000 at stage 3**, and it offers three ways forward (move the stage, SHG loan, own labour), each labelled as an assumption.
5. **Asks before acting.** The application is submitted only on the family's **version-bound "Haan"**. If the case changes, the old approval is void. The receipt is marked SIMULATED.
6. **Follows up over time**: stage photos, instalment checks, office visits. "Kisht nahi aayi" re-plans the money; a stalled stage raises a blocker.
7. **Shares a readiness pack** with a bank or SHG: *"Readiness summary — not a loan approval."*

| Family chat (360 px) | Worker dashboard |
|---|---|
| ![Chat passport](docs/screenshots/chat_passport.jpg) | ![Dashboard](docs/screenshots/dashboard.jpg) |

## Why it is agentic, not a chatbot

| Organiser asks for | GharSetu |
|---|---|
| Pursues a goal over many steps, plans | LangGraph turn graph + a 14-task case plan (DAG) with owners (family, Panchayat, circle office, mason, JanAI Café) |
| Acts in external systems | Scheme application (family chat or assisted mode), bank/SHG pack share and Panchayat/JanAI Café booking (assisted mode on the dashboard): all labelled **SIMULATED** |
| Memory | Case, tasks, documents, events and approvals persist across sessions and days (Postgres / SQLite) |
| Recovers from failure | Blockers → corrective tasks → paused dependents → automatic re-plan with a before/after diff. Fault buttons on the dashboard: name mismatch, office closed, instalment late, ⏩ +30 days |
| Human approval for money / legal / data | Version-bound approval gate; edits void approvals; no action runs while an earlier task is blocked, and none runs twice; assisted mode asks the worker to confirm the family's consent |
| Voice-first, low literacy, patchy network | Voice notes in/out, read-aloud passport, quick-reply chips, Roman or Devanagari script, offline queue (🕓 → ✓✓), chat page 29 KB (HTML + CSS + JS). If Gemini fails on every key, optional AI calls pause for 60 s so replies never wait twice |
| Cites published rules | Every scheme answer cites PIB / myScheme with title and date |

## Architecture

```
 WhatsApp (Meta test number) ─┐                       ┌─ Gemini 3.5 flash-lite (3.1 backup): understand, read documents, phrase replies
 WhatsApp-look web chat ──────┼─► FastAPI ─► LangGraph ┼─ Gnani Prisma (STT) / Timbre (TTS)
 JanAI Café dashboard ────────┘     │        turn graph └─ RAG over official notes (pgvector / local vectors)
                                    ▼
                    CaseService (deterministic, tested)
     rules engine · name match · cost · cash flow · task DAG + recovery · approval gate · follow-ups
                                    ▼
                    Supabase Postgres + Storage  (SQLite + local files offline)
```

**The AI never decides eligibility, money, task status or approval.** It only reads and phrases. A reply that adds a new number or a forbidden word ("eligible", "sanctioned", "pakka milega"…) is replaced by the deterministic draft. With no Gemini key, a rule-based Hindi parser takes over.

## Proof

| Check | Result (synthetic, in-sample) |
|---|---|
| Unit + integration tests | `py -m pytest -q` → **230 passed**, 1 skipped (Postgres test runs when `TEST_DATABASE_URL` is set) |
| Scheme rules benchmark | **43/43** scenarios (every PMAY-G exclusion, deprivation, boundaries, unknown fields, AAY, non-JH) |
| Name match | 34/40 exact; **0 real mismatches passed as a match** (near names go to a person) |
| Fault injection | **30/30** (10 × 3 kinds at seeded random points); **0** actions executed without a current approval |
| Live Gemini | Understanding 28/30 · document reading 10/11 · scheme answers from the right source 15/15 — misses and history in [docs/AI_QUALITY.md](docs/AI_QUALITY.md) |

Run them: `py bench/run_all.py` (offline) or `py bench/run_all.py --live` (needs a Gemini key). Results: [docs/BENCHMARK_RESULTS.json](docs/BENCHMARK_RESULTS.json).

## Run it locally

```bash
py -m pip install -r requirements.txt
copy .env.example .env        # add GEMINI_API_KEY; everything else is optional
py scripts/serve.py 8420      # http://localhost:8420  (loads sources + demo cases on first start)
py -m pytest -q
```

Deploy: `Dockerfile` + `render.yaml` (Render free web service; set secrets in the Render dashboard). Optional Supabase: apply `app/storage/schema_pg.sql`, create the private bucket `gharsetu-docs`, set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`. Smoke test: `py scripts/check_deploy.py <url>`.

Sample documents (synthetic, watermarked): [demo_assets/](demo_assets/). Regenerate with `py scripts/make_specimens.py`.

## What is real and what is simulated

- **Real:** Gemini understanding and vision, scheme rules from official sources, cost and cash-flow maths, the agent's planning and recovery, approvals, follow-ups, voice (when `GNANI_MODE=live`), WhatsApp test-number connector (when `WHATSAPP_MODE=live`).
- **Simulated and labelled:** every government, bank or portal action; the web channel stands in for WhatsApp; all people and documents are synthetic.
- **Figures:** official (with source and date), indicative (costs), or assumption (instalment timing, SHG interest). Impact tiles are labelled "demo data".

## Privacy and safety

Consent comes first, and nothing reaches the AI before it. Phone numbers are stored only as a salted hash. Documents go to a private bucket and are served through signed, expiring links. Secrets live only in environment variables. Chat and WhatsApp messages are rate-limited per sender. The WhatsApp webhook checks the Meta signature.

## Limitations and roadmap

Rule-sets cover PMAY-G and Jharkhand AAY only, and AAY phase dates are unverified. Costs are indicative block-level estimates, not quotations. No real portal integration (by design for this round). Next: a one-block pilot in Jharkhand with JanAI Café operators ("Ghar Saathi"), more state rule-sets as config, and more languages through Gnani / Bhashini.

## Team

Manas Girdhar · Tejaswani — BIT Mesra
