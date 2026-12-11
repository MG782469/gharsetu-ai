# GharSetu AI — Round 2 Prototype Design (v2)

**Event:** Tech4Bharat 2026 (GAVS), Theme 1 Real Estate & Land, PS 1.1 "Rural families cannot turn land they own into a home" (Agentic AI track)
**Team:** Manas Girdhar, Tejaswani (BIT Mesra)
**Round 2 deadline:** 15 Dec 2026, 11:59 PM IST. **Finale:** 27 Dec 2026, Bangalore Palace (working prototype demo + pitch)
**Round 2 deliverables:** demo video, GitHub repo, live deployed link, updated PPT/PDF
**Goal:** win Theme 1 and contend for the Grand Prize. No point of the brief is left uncovered.

## 1. What the judges score, and where each point is answered

| Organiser requirement (source: challenge page, PS 1.1 PDF, FAQ) | Where GharSetu answers it |
|---|---|
| Agentic: pursues a goal over many steps, plans | LangGraph turn graph + case task DAG (§4.7) |
| Acts in external systems | Simulated, labelled actions: PMAY-G/AAY application, bank/SHG pack share, Panchayat/JanAI Café booking (§4.8) |
| Keeps memory of the case | Postgres case, tasks, event log across sessions and days (§4.12) |
| Recovers when something fails | Blocker & Recovery agent; fault injection; replan diff (§4.7) |
| Human approval before money, legal or personal-data actions | Versioned approval gate; edit voids approval (§4.8) |
| "Well beyond answering questions" | Proactive follow-ups over time (§4.11), replanning, actions |
| Voice-first, vernacular, mixed languages | Gnani Prisma/Timbre Hindi voice, Hinglish understanding, voice replies by default (§4.10) |
| Low literacy | Voice replies, icons, read-aloud passport, quick-reply chips (§4.13) |
| Entry-level Android, patchy connectivity | Lightweight page, offline message queue with pending ticks (§4.13) |
| Assisted path via JanAI Café | Worker dashboard with assisted mode and consent record (§4.13) |
| Explicit consent, data minimisation | Consent first message; only needed fields stored; private docs (§4.12) |
| Mock integrations clearly labelled | "SIMULATED" on every action receipt and on the chat banner |
| Recommendations cite published scheme rules | Every scheme result shows rule source, title and date (§4.4) |
| Rules vary by state and budget year | Versioned rule-sets: PMAY-G (national, FY 2024-25 to 2028-29) and Jharkhand Abua Awas Yojana (state) (§4.4) |
| Family approves every submission and payment | Approval gate covers all actions (§4.8) |
| Stakeholders: Panchayat/revenue, banks/HFCs, masons/dealers, local agents | Task owners, bank/SHG readiness pack, mason stage checklist, JanAI Café replaces middleman (§4.6, §4.9, §4.13) |
| Field questions 1–6 and "following the money" | Field research kit and real interviews (§9); bank pack answers Q6 (§4.9) |
| Technical: architecture, quality of AI, working prototype, innovation | §3, §7 AI quality evaluation, live link, Recovery USP |
| Entrepreneurial: problem relevance, market, business model, scalability, job creation | §9 field evidence, §10 business model and impact panel |

## 2. Decisions

| Area | Round 1 promise | Round 2 build |
|---|---|---|
| Family channel | Meta WhatsApp Cloud API | (a) WhatsApp-look web chat on the live link, labelled "Simulated WhatsApp channel"; (b) real WhatsApp through a Meta test number for the demo video. One agent behind both, one message format (WhatsApp Cloud API shape). |
| Orchestration | LangGraph | LangGraph |
| LLM | Claude / GPT-class | Gemini (`GEMINI_MODEL`), round-robin over 3 keys |
| Voice | Sarvam / Bhashini | Gnani Prisma STT + Timbre TTS (client code reused from Matri-Kavach); Sarvam/Bhashini pluggable |
| OCR | Google Document AI | Gemini vision structured extraction; Document AI pluggable |
| Backend | FastAPI | FastAPI |
| Data | Supabase Postgres + pgvector, private storage | Same |
| Dashboard | React + Tailwind | HTML/JS + Tailwind (CDN), no build step |
| Reminders | Redis + Celery | In-app scheduler table + "time skip" demo control (§4.11); Redis/Celery on roadmap |
| Deploy | Docker, AWS Mumbai | Dockerfile + Render; AWS on roadmap |

Core rule: the LLM never decides eligibility, money figures, task status or approval. It (a) turns user words into structured facts and intents, (b) reads document photos into fields, (c) writes the reply from structured results. All decisions come from tested deterministic code.

## 3. Architecture

```
Family: web chat (WhatsApp look)  |  real WhatsApp (Meta test number)     Worker / JanAI Café dashboard
        │ text | voice | photo            │ webhook                          │
        ▼                                  ▼                                  ▼
FastAPI  /api/channel/inbound (WhatsApp Cloud API shape)        /api/cases/*  /api/faults/*  /api/time/*
        │ consent check · session → case · dedupe by message id · rate limit
        ▼
LangGraph turn graph
  load_case → understand (Gemini) → route
     ├─ document_agent   (Gemini vision + deterministic name match)
     ├─ scheme_agent     (rule-sets PMAY-G + AAY; pgvector RAG for citations)
     ├─ cost_agent       (rate table, stage split)
     ├─ finance_agent    (cash-flow simulator, options)
     ├─ readiness_pack   (bank / SHG summary)
     └─ status / small talk
  → recovery_agent (task DAG: blockers, pause, replan, follow-ups)
  → approval_gate (versioned consent)
  → passport
  → respond (Gemini writes Hindi/Hinglish; Timbre voice note)
  → save_case (cases, tasks, events, approvals)
        ▼
Supabase: Postgres (+pgvector) · private Storage bucket
Scheduler tick: due follow-ups → proactive outbound messages
```

## 4. Components

Each unit has one job, typed input/output, and its own tests.

### 4.1 `channel`
- `POST /api/channel/inbound` takes the WhatsApp Cloud API payload (`entry[].changes[].value.messages[]`, types `text`, `audio`, `image`, `interactive`).
- `GET/POST /webhook/whatsapp` for Meta (verify token, signature check with app secret). Outbound through Graph API `/{phone_number_id}/messages` when `WHATSAPP_MODE=live`; otherwise to the web chat.
- The web chat posts the same shape. Outbound: text, audio (Timbre), interactive buttons ("Haan / Nahi"), and passport card (formatted text with emoji status lines on WhatsApp, rich card on web).
- Idempotent on message id. Per-session rate limit on the public link.

### 4.2 `llm`
- Round-robin over `GEMINI_API_KEY`, `_2`, `_3`; next key on 429/5xx; JSON-schema-constrained outputs; per-call timeout.
- `understand(text, case_summary) -> Intent + Facts`, `read_document(image) -> DocFields`, `write_reply(result, language, literacy_mode) -> str`, `embed(text)`.
- Deterministic fallback for each (keyword intent, ask to type, template reply). Fallbacks logged as `LLM_FALLBACK` events.

### 4.3 `document_agent`
- Doc types (synthetic specimens): Aadhaar, land record (khatiyan / jamabandi extract), bank passbook, construction-stage photo.
- Gemini vision returns `{doc_type, name, father_or_husband_name, khata_no, plot_no, area, village, account_no_last4, confidence}`.
- `name_match(a, b)`: normalise case, punctuation, honorifics, Devanagari↔Latin transliteration and common spelling variants; compare given name and surname separately → `MATCH | MISMATCH | UNSURE` with both original strings shown.
- Land record in a deceased grandparent's name → blocker `OWNER_NOT_APPLICANT` with the fix "mutation / varasat at circle office"; we flag it and never decide inheritance (that is PS 1.2's ground).
- Mismatch → `DOCUMENT_MISMATCH`; missing doc → `MISSING_DOCUMENT`; low confidence → ask for a clearer photo, no blocker.
- Never states legal ownership.

### 4.4 `scheme_agent`
- **Rule-sets (decide), each versioned with `scheme`, `jurisdiction`, `fy_from`, `fy_to`, `source_url`, `source_title`, `retrieved_on`:**
  - **PMAY-G, national, FY 2024-25 to 2028-29:** housing deprivation (kutcha; exclude pucca roof and/or pucca wall, or more than two rooms) and ten automatic exclusions: motorised 3/4-wheeler; mechanised 3/4-wheeler farm equipment; KCC limit ≥ ₹50,000; any member a government employee; government-registered non-farm enterprise; any member earning > ₹15,000/month; pays income tax; pays professional tax; ≥ 2.5 acres irrigated; ≥ 5 acres unirrigated. Assistance ₹1.20 lakh (plains).
  - **Abua Awas Yojana, Jharkhand (state):** ₹2 lakh for a three-room pucca house with kitchen; families already covered by PMAY-G/IAY/Birsa Awas excluded; instalments linked to construction stages. Exact criteria and instalment schedule to be confirmed from the official AAY portal / myScheme page during build; any item not confirmed is shown as "unverified".
  - Cross-scheme rule: one housing benefit per household; the agent explains the choice, it never picks one for the family.
- **Outputs:** `POTENTIAL_MATCH` (no flags, all known), `UNVERIFIED` (unknowns listed), `LIKELY_EXCLUDED` (rule named). Never "eligible" or "sanctioned". Always: "Gram Sabha / official verification final hai."
- **RAG (explains, cites):** curated official texts (PIB PMAY-G releases, PMAY-G guideline excerpts, myScheme pages for PMAY-G and AAY) chunked into `rule_chunks` with pgvector; answers quote the top chunks with link and date.

### 4.5 `cost_agent`
- Inputs: house type (`2_room_basic`, `aay_3_room_kitchen`, `multi_floor`), carpet area, material (brick/cement, fly-ash, local), district (default Jharkhand rural).
- Indicative rate table (₹/sq ft) with five stages: foundation, plinth, walls, roof, finishing. Mason checklist per stage (materials and labour days).
- Labelled "indicative planning estimate, not a quotation". Ramesh reference: 3 floors about ₹15 lakh; 2-room basic about ₹1.55 lakh with stages 30k / 35k / 30k / 25k / 35k.

### 4.6 `finance_agent`
- `balance_i = savings + Σ inflows≤i − Σ costs≤i`; `shortfall_i = max(0, −balance_i)`.
- Inflows: savings, assumed scheme instalments by stage (labelled assumption, per chosen scheme), optional SHG loan, optional own labour days.
- Output: per-stage table and chart, max shortfall and stage, options to explore with their cost (reschedule a stage, SHG loan interest at an assumed rate, local material). Ramesh reference: max shortfall ₹35,000 at stage 3, final balance ₹5,000.
- `PAYMENT_DELAY` shifts an instalment one stage later and re-runs.

### 4.7 `recovery_agent` (core USP)
- Case plan DAG: `consent → land_details → collect_documents → verify_names → scheme_screening → choose_scheme → cost_plan → funding_plan → apply (action) → stage_tracking[1..5]`.
- Task status `todo | in_progress | blocked | done | paused`, with owner (family, Panchayat/circle office, JanAI Café, bank/SHG, mason) and due date.
- On a blocker: mark blocked with reason and evidence, create a corrective task with owner and due date, pause all dependents, log event, bump case version.
- On clearing evidence: close corrective task, unpause, re-run affected agents, log `REPLANNED` with a human-readable diff ("Pehle: naam mismatch → Ab: naam match; scheme screening phir se shuru").
- Blockers: `DOCUMENT_MISMATCH`, `MISSING_DOCUMENT`, `OWNER_NOT_APPLICANT`, `OFFICE_UNAVAILABLE` (adds `reschedule_visit` via JanAI Café), `PAYMENT_DELAY` (adds `reforecast_cashflow`), `FUNDING_GAP` (adds `choose_funding_option`), `STAGE_STALLED` (no stage photo by due date).

### 4.8 `approval_gate`
- Simulated actions: `submit_scheme_application` (PMAY-G or AAY), `share_readiness_pack` (bank/SHG), `book_office_or_janai_cafe_slot`.
- Runs only with an approval for the exact `case_version` and action. Any edit or replan bumps the version and voids prior approvals.
- Family approves with "Haan" (button, text, or voice). Worker can approve in assisted mode only with a recorded family consent.
- Receipt: `SIMULATED — no government, bank or portal system contacted`, with timestamp and case version.

### 4.9 `readiness_pack` (bank / SHG)
- Answers field question 6: what a lender needs from a family with no salary slip.
- One page (PDF and chat card): verified-vs-unverified documents, land details, chosen scheme status, stage cost plan, cash-flow and gap, repayment sources declared by family (crop, wage days, SHG savings), consent record.
- Shared only via the approval gate; shows exactly which fields are included (data minimisation).

### 4.10 `voice`
- Inbound audio (web `webm`/`ogg`, WhatsApp `ogg/opus`) → ffmpeg to 16 kHz WAV → Gnani Prisma (Hindi profile) → same pipeline; transcript shown under the bubble.
- Outbound: Timbre voice note for each reply (default on for low-literacy mode).
- Numbers and amounts are read back for confirmation before they change the case.
- `GNANI_MODE=mock` on the public link protects credits; live for the recorded video.

### 4.11 `followups` (long-running case)
- `followups(case_id, due_at, kind, payload, sent_at)`; a scheduler tick (every minute in-process) sends due items: "Panchayat visit kal hai", "Chhat stage ki photo bhejein", "Kisht aayi kya?".
- Dashboard "⏩ +30 din" time-skip control advances the case clock in demo mode so judges see proactive behaviour and `STAGE_STALLED` / `PAYMENT_DELAY` handling.
- Stage photo upload → document agent checks it is a construction photo of the expected stage (Gemini vision, labelled advisory) → marks stage done and triggers the next instalment expectation.

### 4.12 `storage`
- Tables: `cases(id, channel, phone_hash, language, literacy_mode, consent_at, version, facts jsonb, scheme_choice, status, demo_clock)`, `tasks`, `events` (append-only audit), `approvals`, `documents(case_id, doc_type, storage_path, extracted jsonb)`, `followups`, `rule_sets`, `rule_chunks(vector)`.
- Phone numbers stored hashed; documents in a private bucket, served to the dashboard via short-lived signed URLs.
- Same repository interface over SQLite for local dev and tests.

### 4.13 Screens
- **`/chat` (family):** WhatsApp look: green header with avatar and "online", wallpaper, green outgoing / white incoming bubbles, ticks (pending clock when offline, single, double), timestamps, mic button with hold-to-record, attach (camera/gallery), quick-reply chips with icons ("📋 Mera status", "📄 Documents", "🏠 Kharcha kitna?", "🔊 Sunao"), interactive "Haan / Nahi" cards, passport card with read-aloud. Banner: "Demo · Simulated WhatsApp channel · Synthetic data only".
- **Offline queue:** messages typed or recorded offline are saved in the browser and sent when back online; ticks update.
- **Entry-level Android:** under 200 KB JS, no framework; tested at 360 px width and slow-3G throttling.
- **`/dashboard` (worker / JanAI Café):** case list with readiness and blocker badges; case view with passport, task DAG, documents, audit timeline, approvals, readiness pack; "Assisted mode" (needs consent record); fault buttons (name mismatch, office unavailable, instalment late); "⏩ +30 din"; "Reset demo case"; impact panel (§10).
- **`/` landing:** one screen: what GharSetu is, "Try as family" and "Open worker dashboard", 60-second guided tour for judges.
- **Consent first:** first chat message asks consent in Hindi before storing anything.

### 4.14 `passport`
- Five checks: land details captured; required documents uploaded; name check passed; scheme screening done; cost and funding plan ready.
- `readiness = done / 5` as a percentage, plus next step, open blockers with owner, chosen scheme status, max cash gap, and the last 5 events.
- Footnote: "Readiness is a checklist, not eligibility or approval."
- Rendered as a chat card (read-aloud in Hindi) and on the dashboard; regenerated after every case update.

## 5. Demo case and seed data

- "Ramesh (fictional)": Jharkhand rural, 2 acres, ₹40,000 savings, kutcha house.
- Synthetic images in `demo_assets/`: land record "Ramesh Kumar", Aadhaar "Ramesh Lal", corrected land record "Ramesh Lal", passbook, five stage photos. All marked "SPECIMEN / SYNTHETIC".
- Second seed case "Sunita (fictional)": land still in her late father-in-law's name → `OWNER_NOT_APPLICANT`, shows the inheritance boundary.
- Video follows the 10-step Round 1 journey, then faults, time-skip and the bank pack.

## 6. Error handling

- LLM failure → next key → deterministic fallback; turn still completes.
- Unreadable photo → ask again; no blocker from `UNSURE`.
- Voice failure → ask to type; never guess numbers.
- Stale approval → refused with message; new approval requested.
- Duplicate message id → ignored. Rate limit hit → polite wait message.
- WhatsApp webhook signature invalid → 403, logged.
- DB down → health check fails; Render restarts.

## 7. Testing, evaluation and proof

- **Unit (pytest):** name matcher, both rule-sets (every exclusion and cross-scheme rule), cost, cash flow, recovery transitions (every blocker), approval versioning, passport, readiness pack fields, follow-up scheduling, channel parsing, webhook signature.
- **Integration:** full Ramesh and Sunita journeys with recorded LLM responses; asserts tasks, events, approvals and final passport.
- **Benchmarks (re-run Round 1 claims on this code):** 47 synthetic screening scenarios (extended to cover AAY); 10 name pairs plus a transliteration set; 30 injected faults (10 per type) with zero unapproved actions. Saved to `docs/BENCHMARK_RESULTS.json`, labelled "synthetic, in-sample".
- **AI quality (live Gemini):** 30 Hinglish/Hindi utterances for intent and fact extraction; specimen photos for document extraction; 15 scheme questions checked for correct citation. Accuracy reported honestly with the test set in the repo.
- **Device check:** 360 px, slow 3G, offline queue.

## 8. Deployment and config

- `Dockerfile` (Python 3.11, ffmpeg) + `render.yaml`; health `/api/health`.
- Env: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_BUCKET`, `GEMINI_API_KEY`, `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`, `GEMINI_MODEL`, `GEMINI_EMBED_MODEL`, `GNANI_MODE`, `GNANI_API_KEY`, `GNANI_STT_PROFILE`, `GNANI_TIMBRE_MODEL`, `GNANI_TIMBRE_VOICE`, `WHATSAPP_MODE`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `DEMO_PUBLIC`, `RATE_LIMIT_PER_MIN`.
- Secrets only in `.env` (git-ignored) and Render env vars; `.env.example` has names only.
- Public link: synthetic data only, live Gnani and WhatsApp off, per-session demo cases.

## 9. Field research (real, not claimed until done)

- Kit in `docs/field/`: interview guide in Hindi built on the six PS questions plus "who else is waiting for the roof"; consent script; note template; tally sheet.
- Target before 15 Dec: 8+ short conversations across rural families who built or tried to build, a mason or material dealer, a CSC/JanAI-type operator or bank mitra, and a Panchayat/block contact where reachable. Phone calls count.
- Findings go into the PPT as counts and short quotes with role and district only (no names, no IDs). Any product change driven by a finding is shown as "We heard → We changed".
- Nothing is reported that was not actually heard.

## 10. Business model and impact (entrepreneurial dimension)

- Free for families. Operators: JanAI Café / CSC / NGO caseworkers (job creation: a trained "Ghar Saathi" operator role per cluster).
- Payers (hypotheses to validate in field): CSR housing programmes and NGOs (per-operator subscription), banks/HFCs/SHG federations (fee per complete readiness pack, since prepared cases cut their cost), material dealers (verified-demand listings, opt-in only).
- Dashboard impact panel (demo data, labelled): blockers caught before submission, cases ready, average days blocked, actions approved, follow-ups sent.
- Scale path: one Jharkhand block pilot → state rule-sets as config → more languages via Gnani/Bhashini.

## 11. Build order (everything ships; this is sequence, not a cut list)

| Date | Work |
|---|---|
| 11 Dec | Spec, plan; core engine: rule-sets, name match, cost, cash flow, recovery DAG, approval gate, passport, readiness pack, with unit tests. Field kit ready; first calls start. |
| 12 Dec | Storage (Supabase + SQLite), LangGraph graph, Gemini wrapper with fallbacks, channel API, WhatsApp-look chat with offline queue. |
| 13 Dec | Document vision, RAG corpus with citations, Gnani voice in/out, follow-ups + time-skip, worker dashboard with faults and impact panel. |
| 14 Dec | Render deploy, Meta WhatsApp test-number connector, benchmarks and AI quality eval, README with screenshots, landing tour, device checks. |
| 15 Dec | Demo video (real WhatsApp + web), updated PPT with field findings, final checks, submit on HackCulture before 11:59 PM. |

Main branch stays demo-ready at every step; each feature merges only when it works end to end.

## 12. Claims discipline

- "Potential match / unverified", never "eligible" or "sanctioned".
- Every figure labelled official (with source and date), synthetic, indicative, assumption or target.
- Simulated actions and the simulated web channel are labelled on screen, in README and in the video.
- Field findings only from conversations that actually happened.
