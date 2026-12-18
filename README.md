# 🏠 GharSetu AI — zameen se pakka ghar tak

[Finale demo, scheme coverage and verification steps](docs/FINALE.md)

**An agentic AI caseworker that walks a rural family from land they own to a pucca home, in a WhatsApp-style chat in English or Hindi. Voice and live WhatsApp need provider configuration.**

Tech4Bharat · Theme: Real Estate & Land · **PS 1.1 "Rural families cannot turn land they own into a home"** · Agentic AI track · Team GharSetu (BIT Mesra)

| | |
|---|---|
| Live demo | **https://gharsetu-ai.onrender.com** (chat: [/chat](https://gharsetu-ai.onrender.com/chat) · worker: [/dashboard](https://gharsetu-ai.onrender.com/dashboard)) |
| Walkthrough | [Tested family journey](docs/VIDEO_SCRIPT.md) |
| Try it | `/chat` (family, WhatsApp-look) · `/dashboard` (JanAI Café worker) · `/` (60-second tour) |

> Demo · Simulated WhatsApp channel · Synthetic data only.

[Browser walkthrough, voice review, startup measurement and WhatsApp setup](docs/DEMO_CHECKS.md)
> Every government, bank or portal action is **SIMULATED — no government, bank or portal system contacted**.

![Landing](docs/screenshots/landing.jpg)

## What it does

**The family chat, step by step** (English by default; **हिं** in the chat header switches to Hindi):
consent → *where do you want to build?* → monthly income, savings and how much you can invest (each amount read back)
→ scheme suggestions from the official rules, with sources → the family picks one → land papers, Aadhaar, PAN
(and a caste certificate when the scheme asks for it), read by OCR for new uploads (exact public demo specimens use labelled fixture data) → every name must match the Aadhaar, and the case
does not move until a corrected document arrives → how to apply for that scheme, with doubts answered from the cited
texts → house cost for the exact place (address, PIN code, floors) with the reasons behind the number → any other question.


Ramesh (2 acres irrigated, ₹40,000 savings, kachcha house, Ranchi) messages GharSetu. The agent:

1. **Understands** Hindi / Hinglish text or a voice note (Gnani Prisma STT live, about 5 s per note; Gemini listens if Gnani is unavailable) and reads every number back: *"Maine ₹40,000 likha — sahi hai?"* Families who read Hindi script tap **हिंदी लिपि में** (or type "hindi lipi mein likho") and every reply arrives in Devanagari: Gemini transliterates, while numbers, links, references and the SIMULATED label are locked and checked.
2. **Screens schemes with code, not the AI**: PMAY-G (PIB 3 Dec 2024 criteria) and Jharkhand Abua Awas Yojana. The result is *potential match / unverified / likely excluded*, never "eligible", and comes with its source link and *"Gram Sabha / official verification final hai."*
3. **Reads documents** (Gemini vision): Aadhaar says "Ramesh Lal", the khatiyan says "Ramesh Kumar". That becomes a **blocker**. The agent creates a corrective task for the Panchayat, pauses only the work that depends on it, and keeps the rest moving. When the corrected record arrives, it re-plans by itself.
4. **Costs the house and plans the money stage by stage**: two rooms ₹1,55,000 vs three floors ₹15,00,000 (indicative). The money **runs out at stage 2**, and the **largest gap is ₹35,000 at stage 3**. It offers three ways forward (own labour, an SHG loan sized to the gap with its EMI checked against the family's stated income, or pausing to save), each labelled as an assumption, and re-runs the plan with the family's choice: the blocker clears only when no projected gap is left (own labour alone still leaves ₹18,500, so it asks for a second step). Simulated submission also requires any selected loan to be sanctioned and the family to approve the current version. No scheme is assumed before the family picks one, and the readiness pack lists only repayment sources the family itself gave.
5. **Asks before acting.** With incomplete scheme checks the family can request a simulated review only. Choose **Answer checks** to complete the missing fields. After screening and funding, the simulated application requires the family's **version-bound "Haan"**. If the case changes, the old approval is void. The receipt is marked SIMULATED.
6. **Follows up over time**: stage photos, instalment checks, office visits. "Kisht nahi aayi" re-plans the money; a stalled stage raises a blocker.
   **Checks every stage photo** before the stage counts: a photo already used in any case (perceptual hash), GPS far from the first stage's spot, a date more than 45 days old, or the wrong stage goes to a JanAI Café worker, never to an accusation. A photo without GPS or time (WhatsApp strips it) is accepted and marked "thin evidence"; the Awaas app's geo-tagged photo stays the official proof. (Why: CAG found PMAY-G stage photos geo-tagged 51–915 km from the house in Bihar.)
7. **Shares a version-specific readiness summary** with a bank or SHG: *"Readiness summary — not a loan approval."*
8. **Signs the passport.** The dashboard issues the Housing Readiness Passport as a W3C-style Verifiable Credential, signed with Ed25519 (compact JWS, issuer `did:key`), behind a small QR. A bank or SHG scans it and the `/verify` page shows whether it is genuine, unchanged and still current. It carries readiness facts only: a case reference and readiness checks without a personal ID number, phone or name.

9. **One case, seven phones.** The family, the JanAI Café operator, the Panchayat Sachiv, the Block office, the bank / SHG, the mason and the district officer each get their own phone on the same GharSetu number (**Switch phone ▾** in the chat header). The server decides what each phone sees, and each card lists what that phone is *not* shown: the Panchayat sees the name problem but not savings, income or phone; before the family taps **Haan** the bank sees only an anonymous request number, then gets the signed QR passport, and a case that changes after sharing needs a fresh **Haan**; the district sees counts only. Logins use a one-time code (shown on screen in the demo) and an HMAC-signed role token. A role action reaches the family's chat at once. A name problem clears only through a corrected record (issued, simulated, by the Panchayat), never through a bare button.
10. **Demo reset.** One button on the home page, chat menu and dashboard resets the current chat and both synthetic families in this public demo workspace. Other browser profiles keep their records.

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
| Unit + integration tests | `py -m pytest -q` → **476 passed** with isolated PostgreSQL 16 and pgvector (one skips if `TEST_DATABASE_URL` is unset) |
| Scheme rules benchmark | **48/48** scenarios (every PMAY-G exclusion, deprivation, boundaries, unknown fields, AAY, non-JH, state written as "Jharkhand" / "झारखंड" / missing) |
| Name match | **40/40** synthetic compatibility labels. 22 cleared the name check, 4 compatible pairs required review and all 14 mismatches were blocked. [How to interpret the scores](docs/DEMO_CHECKS.md#name-comparison-and-document-clearance) |
| Fault injection | **30/30** (10 × 3 kinds at seeded random points); **0** actions executed without a current approval |
| Cost per case (measured) | One full 11-turn journey on Gemini 3.5 Flash-Lite: 5,792 tokens in, 451 out = **$0.0029** at the published price ([docs/UNIT_COST.json](docs/UNIT_COST.json)) |
| Earlier live Gemini run | Understanding 28/30 · document reading 10/11 · scheme answers from the right source 15/15 — misses and history in [docs/AI_QUALITY.md](docs/AI_QUALITY.md) |

Run them: `py bench/run_all.py` (offline) or `py bench/run_all.py --live` (needs a Gemini key). Results: [docs/BENCHMARK_RESULTS.json](docs/BENCHMARK_RESULTS.json).

## Run it locally

```powershell
py -m pip install -r requirements.txt
$env:DEMO_PUBLIC = "1"        # PowerShell, synthetic demo only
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

### Voice, document and response checks

The public web demo labels exact specimen matches and skips live OCR for those files. A new image needs a vision response. OCR checks readability and consistency, and cannot establish authenticity. Status shortcuts and simple guided numerical answers can skip model interpretation. Remote speech, vision, database access and cold starts can still add delay.

Compare 6 and 12 months before choosing an SHG term. The rate is an illustrative flat 12% per year. Only simulated sanction closes the pending gap. A new monthly term is stored in case JSON, with six months as the default for older cases.

For an optional provider test, install the project requirements and record your own short WAV saying “my status”. Use a test environment you control. This creates a fresh session, consents to processing, and uploads the recording, a generated fictional land record and a blank page. Configured providers may receive the data and charge for calls. Use no personal details. The script measures elapsed requests and fails on an unexpected transcript, name, type, fixture match or blank-page result.

```powershell
py -3.12 scripts/check_live_media.py https://gharsetu-ai.onrender.com .\status.wav --send-test-data
```

For device testing open /chat on HTTPS, grant consent, hold the microphone, say “my status” and release. Check the editable transcript, correct it if needed, press Send, then play the reply if available. English web previews use the Gnani mixed Hindi/English profile when Gnani is enabled. Hindi uses the configured profile. A draft alone does not answer a question or approve a request. Repeat in Hindi with “mera status”. Check permission denial, a short tap and sliding left to cancel. A file upload alone cannot test hardware capture, permissions or speaker output.


### Demo startup and pending requests

On repeat visits the service worker can show a cached chat shell after 1.5 seconds while a network request continues. The first visit still needs the host. API responses are never served from this cache. Before a presentation, open /chat and check /api/health once. A healthy response does not test media providers.

Funding choices carry the case version. Older messages remain readable, but obsolete buttons are disabled. If the server rejects an older quote, use My status to request the current options. A shared bank card lists pending loan approval separately from unrelated blockers.

### Validate a release on a phone

Open `/mic-check` over HTTPS. Record a practice phrase in Hindi, English or Hinglish, play it back and consent before sending. Compare Hindi and mixed recognition on the same clip with the filter off and on. Save the clearest setting for chat. Repeat with different speakers in quiet and noisy rooms. Check names, numbers and negations manually. A phrase match measures one clip only.

For a web scan use a fictional document outside the sample set. Confirm the extracted fields before saving. Check an obscured name and a defocused image separately. A pending review expires after five minutes and can be lost on a restart or memory eviction. Retake incomplete or incorrect records. OCR does not authenticate ownership.

Close demo tabs and leave the service idle, then run `py scripts/measure_startup.py` once. Compare the first request with both repeats and check the process uptime against Render events. A slow response alone cannot prove an idle wake-up. Cached pages can open before the server is ready. The first visit still needs a working connection.

### Judge walkthrough and release checks

1. In a fresh browser session choose Start, consent, then enter the demo household's village, income and savings. Confirm the contribution and select PMAY-G.
2. Use the sample Aadhaar, mismatching land record, PAN and corrected record. These exact samples bypass OCR. Separately try a new fictional photo, inspect the preview and choose Retake if anything is missing. Uploading the same bytes during a pending review in the same case rotates the review token and reuses the reading. Missing area alone no longer triggers a second provider call.
3. Complete plot details and expenses. Select family labour and a 12-month loan. Reload and verify the old offers are disabled. In the bank view request the summary. Return to the family to approve sharing. Only then simulate loan approval in the bank view.
4. Check the family passport. A complete checklist still requires eligibility checks. Request review, answer the remaining questions, confirm simulated submission and inspect the receipt.
5. On /mic-check try both practice tasks in Hindi, English and Hinglish. Select the background before recording. Use separate clips from consenting speakers. The score counts exact matches per setting on this page only. Rechecking the same clip under identical settings replaces its score. In mixed mode, location cues may trigger a second call to Gnani Hindi. Check the spelling and figures in both versions before sending.
6. Run scripts/measure_startup.py after idle. Compare uptime with Render events. Public mode may briefly serve before keyword indexing completes. The cached shell needs one prior successful online visit.

Local QA covers a 360×800 and a 1366×860 browser with synthetic records. Live provider timings and voice quality should be rechecked after deployment.
