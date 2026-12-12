# 🏠 GharSetu AI — zameen se pakka ghar tak

**An agentic AI caseworker that walks a rural family from land they own to a pucca home, on WhatsApp, in Hindi, by text or voice.**

Tech4Bharat · Theme: Real Estate & Land · **PS 1.1 "Rural families cannot turn land they own into a home"** · Agentic AI track · Team GharSetu (BIT Mesra)

| | |
|---|---|
| Live demo | **https://gharsetu-ai.onrender.com** (chat: [/chat](https://gharsetu-ai.onrender.com/chat) · worker: [/dashboard](https://gharsetu-ai.onrender.com/dashboard)) |
| Demo video | _link added after recording_ |
| Try it | `/chat` (family, WhatsApp-look) · `/dashboard` (JanAI Café worker) · `/` (60-second tour) |

> Demo · Simulated WhatsApp channel · Synthetic data only.
> Every government, bank or portal action is **SIMULATED — no government, bank or portal system contacted**.

![Landing](docs/screenshots/landing.jpg)

## What it does

Ramesh (2 acres irrigated, ₹40,000 savings, kachcha house, Ranchi) messages GharSetu. The agent:

1. **Understands** Hindi / Hinglish text or a voice note (Gnani Prisma STT live, about 5 s per note; Gemini listens if Gnani is unavailable) and reads every number back: *"Maine ₹40,000 likha — sahi hai?"* Families who read Hindi script tap **हिंदी लिपि में** (or type "hindi lipi mein likho") and every reply arrives in Devanagari: Gemini transliterates, while numbers, links, references and the SIMULATED label are locked and checked.
2. **Screens schemes with code, not the AI**: PMAY-G (PIB 3 Dec 2024 criteria) and Jharkhand Abua Awas Yojana. The result is *potential match / unverified / likely excluded*, never "eligible", and comes with its source link and *"Gram Sabha / official verification final hai."*
3. **Reads documents** (Gemini vision): Aadhaar says "Ramesh Lal", the khatiyan says "Ramesh Kumar". That becomes a **blocker**. The agent creates a corrective task for the Panchayat, pauses only the work that depends on it, and keeps the rest moving. When the corrected record arrives, it re-plans by itself.
4. **Costs the house and plans the money stage by stage**: two rooms ₹1,55,000 vs three floors ₹15,00,000 (indicative). The **largest gap is ₹35,000 at stage 3**, and it offers three ways forward (move the stage, SHG loan, own labour), each labelled as an assumption.
5. **Asks before acting.** The application is submitted only on the family's **version-bound "Haan"**. If the case changes, the old approval is void. The receipt is marked SIMULATED.
6. **Follows up over time**: stage photos, instalment checks, office visits. "Kisht nahi aayi" re-plans the money; a stalled stage raises a blocker.
   **Checks every stage photo** before the stage counts: a photo already used in any case (perceptual hash), GPS far from the first stage's spot, a date more than 45 days old, or the wrong stage goes to a JanAI Café worker, never to an accusation. A photo without GPS or time (WhatsApp strips it) is accepted and marked "thin evidence"; the Awaas app's geo-tagged photo stays the official proof. (Why: CAG found PMAY-G stage photos geo-tagged 51–915 km from the house in Bihar.)
7. **Shares a readiness pack** with a bank or SHG: *"Readiness summary — not a loan approval."*
8. **Signs the passport.** The dashboard issues the Housing Readiness Passport as a W3C-style Verifiable Credential, signed with Ed25519 (compact JWS, issuer `did:key`), behind a small QR. A bank or SHG scans it and the `/verify` page shows whether it is genuine, unchanged and still current. It carries readiness facts only: no name, phone or ID.

9. **One case, seven phones.** The family, the JanAI Café operator, the Panchayat Sachiv, the Block office, the bank / SHG, the mason and the district officer each get their own phone on the same GharSetu number (**Switch phone ▾** in the chat header). The server decides what each phone sees, and each card lists what that phone is *not* shown: the Panchayat sees the name problem but not savings, income or phone; the bank sees nothing until the family taps **Haan**, then gets the signed QR passport; the district sees counts only. Logins use a one-time code (shown on screen in the demo) and an HMAC-signed role token. A role action reaches the family's chat at once. A name problem clears only through a corrected record (issued, simulated, by the Panchayat), never through a bare button.
10. **Demo reset.** One button on the home page, chat menu and dashboard erases every case and re-seeds Ramesh and Sunita, so a demo always starts from zero (once a minute at most).

| Family chat (360 px) | Worker dashboard |
|---|---|
| ![Chat passport](docs/screenshots/chat_passport.jpg) | ![Dashboard](docs/screenshots/dashboard.jpg) |

## Why it is agentic, not a chatbot

| Organiser asks for | GharSetu |
|---|---|
| Pursues a goal over many steps, plans | LangGraph turn graph + a 14-task case plan (DAG) with owners (family, Panchayat, circle office, mason, JanAI Café) |
| Named agents | A Case Supervisor routes each turn to five agents: **Document Verification, Scheme Discovery, Cost Estimation, Financial Planning, Blocker & Recovery**. The turn trace names the agent that ran; the dashboard shows what each one has done on the case |
| Acts in external systems | Scheme application (family chat or assisted mode), bank/SHG pack share and Panchayat/JanAI Café booking (assisted mode on the dashboard): all labelled **SIMULATED** |
| Memory | Case, tasks, documents, events and approvals persist across sessions and days (Postgres / SQLite) |
| Observability | Every AI call and chat turn is measured: latency p50/p95 per step, key retries, backup-model use, outages, tokens and cost from Gemini's own usage data. Shown live on the dashboard; no message text is kept |
| Tamper-evident record | Every case event carries the SHA-256 hash of the one before it (a per-case hash chain). **🔗 Chain verify** on the dashboard re-walks it; an edited, deleted or reordered event breaks it at that point |
| Recovers from failure | Blockers → corrective tasks → paused dependents → automatic re-plan with a before/after diff. Fault buttons on the dashboard: name mismatch, office closed, instalment late, ⏩ +30 days |
| Human approval for money / legal / data | Version-bound approval gate; edits void approvals; no action runs while an earlier task is blocked, and none runs twice; assisted mode asks the worker to confirm the family's consent |
| Voice-first, low literacy, patchy network | Voice notes heard by Gnani Prisma (Gemini as backup), replies spoken back by Gnani Timbre as MP3, read-aloud passport, quick-reply chips, Roman or Devanagari script, offline queue (🕓 → ✓✓), chat page 29 KB (HTML + CSS + JS). If Gemini fails on every key, optional AI calls pause for 60 s so replies never wait twice |
| Cites published rules | Every scheme answer cites PIB / myScheme with title and date |

## Architecture

```
 WhatsApp (Meta test number) ─┐                       ┌─ Gemini 3.5 flash-lite (3.1 backup): understand, read documents, phrase replies
 WhatsApp-look web chat ──────┼─► FastAPI ─► LangGraph ┼─ Gemini audio / Gnani Prisma (STT), Timbre (TTS)
 JanAI Café dashboard ────────┘     │        turn graph └─ RAG over official notes (pgvector / local vectors)
                                    ▼
                    CaseService (deterministic, tested)
     rules engine · name match · photo check · cost · cash flow · task DAG + recovery · approval gate · follow-ups
     · hash-chained audit log
                                    ▼
                    Supabase Postgres + Storage  (SQLite + local files offline)
```

**The AI never decides eligibility, money, task status or approval.** It only reads and phrases. A reply that adds a new number or a forbidden word ("eligible", "sanctioned", "pakka milega"…) is replaced by the deterministic draft. With no Gemini key, a rule-based Hindi parser takes over.

## Proof

| Check | Result (synthetic, in-sample) |
|---|---|
| Unit + integration tests | `py -m pytest -q` → **309 passed**, 1 skipped (Postgres test runs when `TEST_DATABASE_URL` is set) |
| Scheme rules benchmark | **48/48** scenarios (every PMAY-G exclusion, deprivation, boundaries, unknown fields, AAY, non-JH, state written as "Jharkhand" / "झारखंड" / missing) |
| Name match | 34/40 exact; **0 real mismatches passed as a match** (near names go to a person) |
| Fault injection | **30/30** (10 × 3 kinds at seeded random points); **0** actions executed without a current approval |
| Cost per case (measured) | One full 11-turn journey on Gemini 3.5 Flash-Lite: 5,792 tokens in, 451 out = **$0.0029** at the published price ([docs/UNIT_COST.json](docs/UNIT_COST.json)) |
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

- **Real:** Gemini understanding and vision, scheme rules from official sources, cost and cash-flow maths, the agent's planning and recovery, approvals, follow-ups, stage-photo checks, the hash-chained audit log, voice notes heard by Gnani Prisma and replies spoken by Gnani Timbre (live on the public link; Gemini as backup ear), WhatsApp test-number connector (when `WHATSAPP_MODE=live`).
- **Simulated and labelled:** every government, bank or portal action, including what the Panchayat, Block office and bank do from their role phones; the web channel stands in for WhatsApp; all people and documents are synthetic.
- **Figures:** official (with source and date), indicative (costs), or assumption (instalment timing, SHG interest). Impact tiles are labelled "demo data".

## Privacy and safety

Consent comes first, and nothing reaches the AI before it. Each consent is written to a consent ledger with the notice version and purposes (DPDP). A family can type **"mera data mitao"** at any time: after one confirmation the case, events, documents (including the storage bucket) and passport codes are deleted, and only an erasure reference stays in the ledger. Phone numbers are stored only as a salted hash. Documents go to a private bucket and are served through signed, expiring links. Secrets live only in environment variables. Chat and WhatsApp messages are rate-limited per sender. The WhatsApp webhook checks the Meta signature.

## Limitations and roadmap

Rule-sets cover PMAY-G and Jharkhand AAY only, and AAY phase dates are unverified. Costs are indicative block-level estimates, not quotations. No real portal integration (by design for this round). Next: a one-block pilot in Jharkhand with JanAI Café operators ("Ghar Saathi"), more state rule-sets as config, and more languages through Gnani / Bhashini.

## Team

Manas Girdhar · Tejaswani — BIT Mesra
