# GharSetu AI Round 2 Prototype Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and deploy GharSetu AI, a Hindi-first agentic housing caseworker (web chat with WhatsApp look + real WhatsApp test number + worker dashboard), that proves every point of Tech4Bharat PS 1.1 by 15 Dec 2026 11:59 PM IST.

**Architecture:** Deterministic, tested domain core (rules, names, cost, cash flow, task DAG, approvals, passport) wrapped by a `CaseService`; a LangGraph turn graph calls Gemini only to understand words, read photos and write replies. One FastAPI app serves the WhatsApp-shaped channel API, Meta webhook, worker API and static pages; storage is a repository interface over Supabase Postgres (prod) and SQLite (dev/tests).

**Tech Stack:** Python 3.11, FastAPI, LangGraph, google-genai (Gemini), psycopg 3 + pgvector, Supabase Storage (REST via httpx), Gnani Prisma/Timbre (REST), ffmpeg, plain HTML/JS + Tailwind CDN, pytest, Docker, Render.

**Spec:** `docs/superpowers/specs/2026-12-11-gharsetu-r2-prototype-design.md` (read it before any task).

## Global Constraints

- Project root: `C:\Users\BIT\OneDrive\Desktop\gharsetu`. Python package `app/`. Tests in `tests/`, run with `py -m pytest -q`.
- Python 3.11 compatible (Render `PYTHON_VERSION=3.11.11`); local 3.13 also passes.
- Git: the user makes their own commits. Each task ends with a **Checkpoint** (full suite green), not a commit. Never add a Co-Authored-By line.
- Secrets only in `.env` (git-ignored) and Render env vars. `.env.example` lists names only. Never log keys, tokens or phone numbers (store `phone_hash` = sha256 hex of E.164 number + `PHONE_SALT`).
- The LLM never decides eligibility, money figures, task status or approval.
- Forbidden words in any user-facing scheme output: "eligible", "sanctioned", "approved for scheme" (and Hindi "पात्र हैं", "स्वीकृत"). Allowed statuses: `POTENTIAL_MATCH`, `UNVERIFIED`, `LIKELY_EXCLUDED`. Always append: "Gram Sabha / official verification final hai."
- Every simulated action receipt contains `SIMULATED — no government, bank or portal system contacted`.
- Chat banner text exactly: `Demo · Simulated WhatsApp channel · Synthetic data only`.
- Every money figure carries a label: `official`, `synthetic`, `indicative`, or `assumption`.
- Passport footnote exactly: `Readiness is a checklist, not eligibility or approval.`
- Demo data is fictional; specimen images carry `SPECIMEN / SYNTHETIC`.
- Public link (`DEMO_PUBLIC=1`): `GNANI_MODE=mock`, `WHATSAPP_MODE=off`, rate limit `RATE_LIMIT_PER_MIN` (default 20) per session.
- Frontend: no framework, total JS under 200 KB, works at 360 px width.

## Review Focus

1. **Devanagari vs Latin names** ("रमेश लाल" vs "Ramesh Lal", "Ramesh Kr." vs "Ramesh Kumar") must give `MATCH`, not a false blocker. Test in Task 3.
2. **Gemini down on all 3 keys or returning malformed JSON** must still complete the turn via fallback and log `LLM_FALLBACK`. Test in Task 11.
3. **Double "Haan" or "Haan" arriving after a replan** must not execute twice or execute on a stale version. Test in Task 7 and Task 13.
4. **Amounts said in Hindi words or with lakh/hazaar** ("chalis hazaar", "1.5 lakh", "₹40,000") must parse to the same integer, and be read back before changing the case. Test in Task 11 (fallback parser) and Task 13 (read-back).
5. **Voice note that is silent, longer than 30 s, or in an unsupported codec** must produce a polite "please type / record shorter" reply, never a guessed transcript. Test in Task 14.

---

## File Structure

```
app/
  config.py                 Settings.from_env()
  domain/
    models.py               dataclasses + enums shared by everything
    names.py                name normalisation and matching
    rules/engine.py         screen(facts, ruleset) and ruleset types
    rules/pmayg_2024.py     PMAY-G FY24-25..28-29 ruleset data
    rules/aay_jh.py         Abua Awas Yojana (Jharkhand) ruleset data
    cost.py                 indicative cost estimate
    cashflow.py             stage cash simulation
    plan.py                 task DAG and blocker/replan ops
    approval.py             versioned approvals + simulated actions
    passport.py             passport computation + text/WhatsApp render
    readiness_pack.py       bank/SHG pack data
    followups.py            follow-up scheduling + demo clock
    amounts.py              Indian amount parsing
  storage/
    repo.py                 Repository protocol
    sqlite_repo.py          dev/test implementation
    pg_repo.py              Supabase Postgres implementation
    schema_sqlite.sql, schema_pg.sql
    files.py                LocalFileStore / SupabaseFileStore
  ai/
    llm.py                  GeminiPool + LLM protocol + FakeLLM
    prompts.py              prompt text and JSON schemas
    fallbacks.py            keyword intent, template replies
    rag.py                  ingest + search (pgvector / keyword)
  service.py                CaseService: the only writer of case state
  agents/graph.py           LangGraph turn graph
  voice/prisma.py, voice/timbre.py   copied from gnani/app, unchanged API
  voice/audio.py            ffmpeg conversion + duration check
  channel/whatsapp.py       parse inbound / build outbound (Cloud API shape)
  channel/meta.py           webhook verify, signature, media fetch, send
  api/main.py               FastAPI app and routes
  api/ratelimit.py          per-session token bucket
  static/                   index.html, chat.html, chat.css, chat.js, voice.js, dashboard.html, dashboard.js, pack.html
data/rag_corpus/            official text excerpts (.md with front-matter source)
demo_assets/                specimen images (generated)
scripts/make_specimens.py, scripts/ingest_rag.py, scripts/seed_demo.py
bench/                      rules.py, mismatch.py, faults.py, ai_quality.py, ai_quality_set.json
docs/field/                 interview kit
docs/BENCHMARK_RESULTS.json, docs/AI_QUALITY.md, docs/VIDEO_SCRIPT.md, docs/PITCH_OUTLINE.md
tests/                      mirrors app/
Dockerfile, render.yaml, requirements.txt, .env.example, .gitignore, README.md
```

---

### Task 1: Project skeleton, config and shared models

**Files:**
- Create: `requirements.txt`, `.gitignore`, `.env.example`, `app/__init__.py`, `app/config.py`, `app/domain/__init__.py`, `app/domain/models.py`, `tests/conftest.py`, `tests/test_models.py`

**Interfaces:**
- Produces (in `app/domain/models.py`, all `@dataclass`):
  - `Facts`: `applicant_name: str|None, state: str|None ("JH"), district: str|None, land_acres_irrigated: float|None, land_acres_unirrigated: float|None, savings_inr: int|None, house_condition: str|None ("kutcha"|"pucca_roof"|"pucca_wall"|"pucca"), rooms: int|None, has_motor_vehicle: bool|None, has_mech_farm_equipment: bool|None, kcc_limit_inr: int|None, govt_employee_in_family: bool|None, govt_registered_nonfarm_enterprise: bool|None, max_member_income_month_inr: int|None, pays_income_tax: bool|None, pays_professional_tax: bool|None, prior_housing_benefit: bool|None, desired_house_type: str|None, desired_floors: int|None`. `None` means unknown. Method `merge(other: Facts) -> Facts` (non-None in other wins).
  - `class TaskStatus(str, Enum)`: `TODO, IN_PROGRESS, BLOCKED, DONE, PAUSED`
  - `class BlockerType(str, Enum)`: `DOCUMENT_MISMATCH, MISSING_DOCUMENT, OWNER_NOT_APPLICANT, OFFICE_UNAVAILABLE, PAYMENT_DELAY, FUNDING_GAP, STAGE_STALLED`
  - `Blocker`: `type: BlockerType, reason_hi: str, evidence: dict, fix_hi: str, owner: str`
  - `Task`: `key: str, title_hi: str, status: TaskStatus, owner: str, depends_on: list[str], blocker: Blocker|None = None, due_at: datetime|None = None, corrective_for: str|None = None`
  - `Event`: `case_id: str, ts: datetime, actor: str, type: str, payload: dict`
  - `Approval`: `case_id: str, action: str, case_version: int, by: str, at: datetime, voided_at: datetime|None = None`
  - `DocFields`: `doc_type: str, name: str|None, father_or_husband_name: str|None, khata_no: str|None, plot_no: str|None, area: str|None, village: str|None, account_no_last4: str|None, stage: int|None, confidence: float`
  - `Case`: `id: str, channel: str, phone_hash: str|None, language: str ("hi"), literacy_mode: bool, consent_at: datetime|None, version: int, facts: Facts, scheme_choice: str|None, status: str, demo_clock_days: int, tasks: list[Task], documents: list[DocFields]`
  - `new_case(case_id: str, channel: str, phone_hash: str|None) -> Case` (version 1, no consent, empty tasks)
- Produces (in `app/config.py`): `Settings` frozen dataclass with every env name in spec §8 plus `PHONE_SALT`, `CASE_DB_PATH` (default `gharsetu.sqlite3`); `Settings.from_env() -> Settings`; `settings.storage_backend` = `"pg"` if `DATABASE_URL` set else `"sqlite"`.

- [ ] **Step 1:** `requirements.txt`: `fastapi>=0.115,<1`, `uvicorn[standard]>=0.30,<1`, `python-multipart>=0.0.9`, `httpx>=0.27,<1`, `requests>=2.31,<3`, `langgraph>=0.2,<1`, `google-genai>=1.0`, `psycopg[binary]>=3.2`, `pgvector>=0.3`, `pydantic>=2.7`, `Pillow>=10`, `python-dotenv>=1`, `pytest>=8`. `.gitignore`: `.env`, `*.sqlite3`, `__pycache__/`, `.pytest_cache/`, `uploads/`.
- [ ] **Step 2: Write failing tests** `tests/test_models.py`: `test_facts_merge_keeps_known_values` (merge of `Facts(savings_inr=40000)` with `Facts(rooms=1)` has both; merge with `Facts(savings_inr=None)` keeps 40000); `test_new_case_defaults` (version 1, consent_at None, demo_clock_days 0, language "hi").
- [ ] **Step 3:** Run `py -m pip install -r requirements.txt` then `py -m pytest tests/test_models.py -q`; expect import failure.
- [ ] **Step 4:** Implement `models.py` and `config.py` as specified.
- [ ] **Step 5:** `py -m pytest -q` → all pass. **Checkpoint.**

### Task 2: Indian amount parsing

**Files:** Create `app/domain/amounts.py`, `tests/test_amounts.py`

**Interfaces:** Produces `parse_inr(text: str) -> int|None` and `format_inr(amount: int) -> str` (Indian grouping, "₹1,55,000").

- [ ] **Step 1: Failing tests** with exact cases: `"₹40,000"→40000`, `"40000"→40000`, `"chalis hazaar"→40000`, `"चालीस हज़ार"→40000`, `"1.5 lakh"→150000`, `"डेढ़ लाख"→150000`, `"15 lakh"→1500000`, `"2 lakh 20 hazaar"→220000`, `"kuch nahi"→None`; `format_inr(155000)=="₹1,55,000"`, `format_inr(1500000)=="₹15,00,000"`.
- [ ] **Step 2:** Run, expect fail.
- [ ] **Step 3:** Implement with a Hindi/Hinglish number-word table (ek…sau, dhai, dedh/डेढ़=1.5, sawa=1.25, saadhe=+0.5) and unit multipliers (hazaar/हज़ार=1e3, lakh/लाख=1e5, crore=1e7); sum `number × unit` groups left to right.
- [ ] **Step 4:** Tests pass. **Checkpoint.**

### Task 3: Name matching

**Files:** Create `app/domain/names.py`, `tests/test_names.py`

**Interfaces:** Produces `NameMatch` dataclass `(result: str  # "MATCH"|"MISMATCH"|"UNSURE", a: str, b: str, reason: str)` and `name_match(a: str|None, b: str|None) -> NameMatch`; helper `normalise_name(s: str) -> list[str]` (Latin lowercase tokens).

- [ ] **Step 1: Failing tests:** `("Ramesh Kumar","Ramesh Lal")→MISMATCH` with reason mentioning surname; `("Ramesh Lal","RAMESH LAL")→MATCH`; `("Shri Ramesh Lal","Ramesh Lal")→MATCH` (honorific dropped); `("रमेश लाल","Ramesh Lal")→MATCH`; `("Ramesh Kr.","Ramesh Kumar")→MATCH` (abbreviation); `("Sunita Devi","Sunita Kumari")→MISMATCH`; `("Ramesh", "Ramesh Lal")→UNSURE`; `(None,"Ramesh")→UNSURE`; `("Rames Lal","Ramesh Lal")→MATCH` (edit distance 1 on a token of length ≥5).
- [ ] **Step 2:** Run, expect fail.
- [ ] **Step 3:** Implement: Devanagari→Latin via a static consonant/vowel-sign map (schwa deletion at word end), strip honorifics {shri, sri, smt, shrimati, mr, mrs, late, स्व}, expand {kr→kumar, pd→prasad, md→mohammad}, collapse {ee→i, oo→u, w→v, sh→s, aa→a}; compare first and last tokens; token equal if identical after collapse or Levenshtein ≤1 when both length ≥5. Missing surname on one side → UNSURE.
- [ ] **Step 4:** Tests pass. **Checkpoint.**

### Task 4: Scheme rule-sets and screening engine

**Files:** Create `app/domain/rules/__init__.py`, `engine.py`, `pmayg_2024.py`, `aay_jh.py`, `tests/test_rules.py`

**Interfaces:**
- `Rule` dataclass: `id: str, text_hi: str, text_en: str, field: str, test: Callable[[Any], bool]` (True means the household is excluded by this rule), `source_url: str`.
- `RuleSet` dataclass: `scheme: str ("PMAY-G"|"AAY"), jurisdiction: str ("IN"|"JH"), fy_from: str, fy_to: str, source_title: str, source_url: str, retrieved_on: str, assistance_inr: int, assistance_label: str, exclusions: list[Rule], deprivation: list[Rule], unverified_fields: list[str]` (fields the team could not confirm from official text; shown as unverified, never as a rule outcome).
- `RuleHit`: `rule_id, text_hi, source_url`
- `ScreeningResult`: `scheme, status ("POTENTIAL_MATCH"|"UNVERIFIED"|"LIKELY_EXCLUDED"), hits: list[RuleHit], unknown_fields: list[str], assistance_inr, assistance_label, citation: str, authority_note: str`
- `screen(facts: Facts, ruleset: RuleSet) -> ScreeningResult`; `screen_all(facts) -> list[ScreeningResult]` (both rule-sets, `AAY` only when `facts.state == "JH"`); `RULESETS: dict[str, RuleSet]`.
- `CROSS_SCHEME_NOTE_HI` constant: one housing benefit per household; the family chooses.

- [ ] **Step 1: Failing tests:**
  - `test_ramesh_potential_match_pmayg`: Ramesh facts (state JH, kutcha, rooms 1, 2.0 irrigated acres, 0 unirrigated, all exclusion booleans False, kcc 0, income 9000, prior_housing_benefit False) → PMAY-G `POTENTIAL_MATCH`, assistance 120000, label `official`.
  - One parametrised test per PMAY-G exclusion (10 cases) flipping one field → `LIKELY_EXCLUDED` with that `rule_id`; thresholds exact: `kcc_limit_inr >= 50000`, `max_member_income_month_inr > 15000`, `land_acres_irrigated >= 2.5`, `land_acres_unirrigated >= 5`.
  - Boundary tests: kcc 49999 not excluded; income 15000 not excluded; irrigated 2.49 not excluded.
  - Deprivation: `house_condition` in {pucca_roof, pucca_wall, pucca} or `rooms > 2` → `LIKELY_EXCLUDED`.
  - Unknown: Ramesh with `kcc_limit_inr=None` → `UNVERIFIED`, `"kcc_limit_inr" in unknown_fields`.
  - AAY: Ramesh → AAY result present with assistance 200000; `prior_housing_benefit=True` → AAY `LIKELY_EXCLUDED`; non-JH state → no AAY result.
  - `test_no_forbidden_words`: for every result of every test fixture, `authority_note + citation + all text_hi` contain none of the forbidden words in Global Constraints.
- [ ] **Step 2:** Run, expect fail.
- [ ] **Step 3:** Implement. PMAY-G data from spec §4.4, `source_url` = `https://www.pib.gov.in/PressReleasePage.aspx?PRID=2080091`, `source_title` = "PIB: PMAY-G revised exclusion criteria (2024)", fy `2024-25`..`2028-29`, assistance 120000 label `official`. AAY: `source_url` = `https://www.myscheme.gov.in/schemes/aay`, assistance 200000 label `official`, exclusion `prior_housing_benefit`, `unverified_fields=["instalment_schedule","income_criteria"]`, `retrieved_on="2026-12-11"`. Status order: any hit → `LIKELY_EXCLUDED`; else any unknown → `UNVERIFIED`; else `POTENTIAL_MATCH`. `authority_note` = "Gram Sabha / official verification final hai."
- [ ] **Step 4:** Before finishing, open the myScheme AAY page in a browser and update `aay_jh.py` with any confirmed criteria (with `retrieved_on`); anything not confirmed stays in `unverified_fields`.
- [ ] **Step 5:** Tests pass. **Checkpoint.**

### Task 5: Cost estimate and cash-flow simulation

**Files:** Create `app/domain/cost.py`, `app/domain/cashflow.py`, `tests/test_cost.py`, `tests/test_cashflow.py`

**Interfaces:**
- `Stage`: `index: int (1..5), name_hi: str, cost_inr: int, labour_days: int, materials_hi: list[str]`
- `CostEstimate`: `house_type, area_sqft, material, total_inr, stages: list[Stage], label="indicative"`
- `estimate(house_type: str, area_sqft: int|None = None, material: str = "brick_cement", district: str = "JH_rural", floors: int = 1) -> CostEstimate`
- `RATE_TABLE` (₹/sq ft, label indicative): `2_room_basic`: default area 250, rate 620, stage costs exactly `[30000, 35000, 30000, 25000, 35000]` at the default; `aay_3_room_kitchen`: default area 350, rate 650; `multi_floor`: default 500 sq ft per floor, rate 1000. Stage shares for non-default inputs = Ramesh shares `[30,35,30,25,35]/155`, rounded to ₹100, remainder into stage 5. Material multipliers: `brick_cement 1.0`, `fly_ash 0.93`, `local 0.88`.
- `StageRow`: `stage: int, cost_inr, inflow_inr, balance_inr, shortfall_inr`
- `CashPlan`: `rows: list[StageRow], max_shortfall_inr, max_shortfall_stage: int|None, final_balance_inr, assumptions: list[str]`
- `simulate(savings_inr: int, stage_costs: list[int], inflows: list[int]) -> CashPlan`
- `scheme_inflows(scheme: str, n_stages: int = 5, delay_stage: int|None = None) -> list[int]`: PMAY-G assumption `[0,0,20000,40000,60000]`; AAY assumption `[0,50000,50000,50000,50000]` labelled `assumption — schedule unverified`; `delay_stage=k` moves stage k's inflow to k+1 (last stage's to itself).
- `funding_options(plan: CashPlan) -> list[dict]` each `{key, title_hi, effect_inr, label}`: `reschedule_stage` (move the worst stage's cost after the next inflow), `shg_loan` (amount = max shortfall, interest at assumed 12%/yr for 6 months, label assumption), `own_labour` (labour_days × ₹350 assumed wage saved).

- [ ] **Step 1: Failing tests:** `test_ramesh_two_room`: `estimate("2_room_basic").total_inr == 155000` and stage costs exactly as above; `test_three_floor_ramesh`: `estimate("multi_floor", floors=3).total_inr == 1500000`; `test_ramesh_cashflow`: `simulate(40000, [30000,35000,30000,25000,35000], scheme_inflows("PMAY-G"))` → balances `[10000,-25000,-35000,-20000,5000]`, max shortfall 35000 at stage 3, final 5000; `test_payment_delay_worsens`: with `delay_stage=3` the stage-3 balance is `-55000` and max shortfall ≥ 55000; `test_funding_options_cover_gap`: `shg_loan` effect equals max shortfall; `test_no_gap_no_options` when savings 200000.
- [ ] **Step 2:** Run, expect fail. **Step 3:** Implement. **Step 4:** Pass. **Checkpoint.**

### Task 6: Case plan DAG, blockers and replanning

**Files:** Create `app/domain/plan.py`, `tests/test_plan.py`

**Interfaces:**
- `TASK_KEYS = ["consent","land_details","collect_documents","verify_names","scheme_screening","choose_scheme","cost_plan","funding_plan","apply","stage_1","stage_2","stage_3","stage_4","stage_5"]`, linear `depends_on` in that order except `cost_plan` depends on `land_details` only and `funding_plan` on `cost_plan` and `choose_scheme`.
- `initial_plan() -> list[Task]` (owners: family for most, `janai_cafe` for `apply`, `mason` for stages).
- `PlanChange`: `tasks: list[Task], created: list[str], paused: list[str], unpaused: list[str], closed: list[str], diff_hi: str`
- `raise_blocker(tasks, task_key: str, blocker: Blocker, now: datetime) -> PlanChange`: target `BLOCKED`; adds corrective task `fix_<blocker.type.lower()>` (`corrective_for=task_key`, owner `blocker.owner`, due `now + 3 days`); every transitive dependent not `DONE` → `PAUSED`. Raising the same blocker type on the same task twice is a no-op.
- `clear_blocker(tasks, blocker_type: BlockerType, now) -> PlanChange`: corrective → `DONE`; blocked task → `TODO`; paused dependents whose dependencies are not blocked → `TODO`.
- `complete(tasks, key) -> PlanChange`; `next_task(tasks) -> Task|None` (first `TODO`/`IN_PROGRESS`/`BLOCKED`-corrective in key order, corrective tasks first); `open_blockers(tasks) -> list[Task]`.
- `BLOCKER_TEMPLATES: dict[BlockerType, dict]` with `reason_hi`, `fix_hi`, `owner`, and the corrective task title, e.g. `DOCUMENT_MISMATCH` fix "Panchayat / circle office mein naam sudhaar karwaayein, phir nayi photo bhejein." owner `panchayat`; `OFFICE_UNAVAILABLE` owner `janai_cafe` (reschedule visit); `PAYMENT_DELAY` owner `family` (reforecast cash flow); `OWNER_NOT_APPLICANT` fix "Circle office mein mutation / varasat ki prakriya — GharSetu malikana tay nahi karta." owner `circle_office`.

- [ ] **Step 1: Failing tests:** `test_mismatch_pauses_dependents` (blocker on `verify_names` pauses `scheme_screening`…`stage_5` but not `cost_plan`); `test_clear_unpauses` (after clear, `scheme_screening` is TODO, corrective DONE, `diff_hi` mentions both); `test_double_raise_noop`; `test_next_task_prefers_corrective`; `test_payment_delay_on_stage_3_pauses_4_5`.
- [ ] **Step 2–4:** fail → implement → pass. **Checkpoint.**

### Task 7: Approvals and simulated actions

**Files:** Create `app/domain/approval.py`, `tests/test_approval.py`

**Interfaces:**
- `ACTIONS = {"submit_scheme_application", "share_readiness_pack", "book_office_or_janai_cafe_slot"}`
- Exceptions `ApprovalRequired(action)`, `StaleApproval(action, approved_version, current_version)`, `ConsentMissing()`, `AlreadyExecuted(action, version)`.
- `Receipt`: `action, case_version, at, reference: str ("SIM-" + 8 hex), label: str` where label is the exact SIMULATED text.
- `approve(case: Case, approvals: list[Approval], action: str, by: str ("family"|"worker"), now, assisted_consent: bool = False) -> Approval` — worker requires `assisted_consent=True` else `ConsentMissing`; requires `case.consent_at`.
- `void_all(approvals, now) -> list[Approval]` (sets `voided_at` on open approvals).
- `execute(case, approvals, executed: set[tuple[str,int]], action, now) -> Receipt` — needs a non-voided approval with `case_version == case.version`; otherwise `ApprovalRequired` or `StaleApproval`; same `(action, version)` twice → `AlreadyExecuted`.

- [ ] **Step 1: Failing tests:** happy path receipt label exact; `test_edit_voids` (approve at v3, version becomes 4 + `void_all` → `execute` raises `StaleApproval`); `test_worker_needs_assisted_consent`; `test_no_consent_no_approval`; `test_double_execute_rejected` (Review Focus 3); `test_unknown_action_rejected`.
- [ ] **Step 2–4:** fail → implement → pass. **Checkpoint.**

### Task 8: Passport, readiness pack and follow-ups

**Files:** Create `app/domain/passport.py`, `app/domain/readiness_pack.py`, `app/domain/followups.py`, tests for each

**Interfaces:**
- `Passport`: `readiness_pct: int, checks: list[tuple[str, bool]]` (exact five labels from spec §4.14, Hindi), `next_step_hi: str, open_blockers: list[dict] ({type, reason_hi, owner}), scheme_status: list[dict], max_gap_inr: int|None, recent_events: list[str], footnote: str`
- `build_passport(case: Case, screening: list[ScreeningResult], cash: CashPlan|None, events: list[Event]) -> Passport`; `render_whatsapp(p: Passport) -> str` (✅/⚠️/⏳ lines, ≤ 1024 chars); `render_tts_hi(p) -> str` (≤ 900 chars, for Timbre).
- Check rules: land details = `land_acres_irrigated` or `land_acres_unirrigated` known; documents = Aadhaar and land record present; name check = latest `verify_names` task `DONE`; screening = `scheme_screening` `DONE`; cost & funding = `funding_plan` `DONE`.
- `ReadinessPack`: `case_id, version, documents: list[dict] ({doc_type, verified: bool}), land: dict, scheme: dict, cost: dict, cash: dict, repayment_sources: list[str], consent_at, fields_shared: list[str]`; `build_pack(case, screening, cost, cash) -> ReadinessPack` — never includes phone, Aadhaar number or account number beyond last 4.
- `Followup`: `case_id, due_at, kind ("office_visit"|"stage_photo"|"instalment_check"), payload: dict, sent_at: datetime|None`; `schedule_for(case, now) -> list[Followup]`; `due(followups, now, demo_clock_days) -> list[Followup]` (effective now = now + days); `message_hi(f) -> str`; `stalled_stage(case, followups, now, days) -> int|None` (stage photo follow-up overdue by > 7 days → that stage).

- [ ] **Step 1: Failing tests:** `test_ramesh_after_mismatch_is_60pct` (fixture: land details, documents and scheme screening done; name check blocked; funding not done → `readiness_pct == 60` and `next_step_hi` mentions Panchayat); `test_after_correction_is_80pct` (name check done too → 80); `test_footnote_exact`; `test_whatsapp_render_under_1024`; `test_pack_excludes_sensitive` (no 12-digit number, no full account number in `json.dumps(pack)`); `test_time_skip_makes_followup_due`; `test_stalled_stage_detected`.
- [ ] **Step 2–4:** fail → implement → pass. **Checkpoint.**

### Task 9: Storage (SQLite + Supabase Postgres) and file store

**Files:** Create `app/storage/repo.py`, `sqlite_repo.py`, `pg_repo.py`, `schema_sqlite.sql`, `schema_pg.sql`, `files.py`, `tests/test_storage.py`

**Interfaces:**
- `Repository` protocol: `get_case(case_id) -> Case|None`, `get_case_by_phone(phone_hash) -> Case|None`, `save_case(case: Case, expected_version: int) -> None` (raises `VersionConflict` if stored version ≠ expected), `append_event(e: Event)`, `events(case_id, limit=50) -> list[Event]`, `approvals(case_id) -> list[Approval]`, `save_approvals(case_id, list[Approval])`, `executed(case_id) -> set[tuple[str,int]]`, `mark_executed(case_id, action, version)`, `followups(case_id) -> list[Followup]`, `save_followups(case_id, list[Followup])`, `all_due_followups(now) -> list[Followup]`, `list_cases() -> list[Case]`, `seen_message(msg_id) -> bool` (records and returns whether already seen), `rule_chunks_search(query_embedding: list[float]|None, query_text: str, k: int) -> list[dict]`, `upsert_rule_chunks(chunks: list[dict])`, `delete_case(case_id)`.
- `make_repo(settings) -> Repository`.
- `FileStore` protocol: `put(case_id, name, data: bytes, content_type) -> str (path)`, `signed_url(path, seconds=300) -> str`, `get(path) -> bytes`. `LocalFileStore(root="uploads")`, `SupabaseFileStore(url, key, bucket)` via Storage REST (`/storage/v1/object/{bucket}/{path}`, `/storage/v1/object/sign/{bucket}/{path}`).
- Case, tasks, facts, documents stored as JSON columns in `cases`; events append-only.
- `schema_pg.sql` runs `create extension if not exists vector`; `rule_chunks.embedding vector(768)`.

- [ ] **Step 1: Failing tests (SQLite, tmp path):** round-trip case with tasks and facts; `test_version_conflict`; events ordered newest first; `seen_message` true on second call; executed set round-trip; keyword fallback in `rule_chunks_search` with `query_embedding=None` returns the chunk containing the query word.
- [ ] **Step 2–4:** fail → implement SQLite → pass.
- [ ] **Step 5:** Implement `pg_repo.py` with the same behaviour; add `tests/test_storage_pg.py` running the same test functions, skipped unless `TEST_DATABASE_URL` is set. Run it once against the user's Supabase (`TEST_DATABASE_URL` in `.env`) and confirm pass.
- [ ] **Checkpoint.**

### Task 10: CaseService (the only writer of case state)

**Files:** Create `app/service.py`, `tests/test_service.py`

**Interfaces:**
- `CaseService(repo: Repository, files: FileStore, clock: Callable[[], datetime])`
- `TurnOutcome`: `case: Case, replies: list[dict]` (each `{kind: "text"|"passport"|"approval_request"|"receipt"|"cash_table"|"scheme"|"audio", ...}`), `events: list[Event]`
- Methods (each loads case, mutates, bumps `version` when facts/tasks/documents change, calls `void_all`, appends events, saves with `expected_version`):
  - `get_or_create(channel, phone_hash|session_id) -> Case`
  - `record_consent(case_id, by) -> Case` (completes `consent`, schedules nothing else)
  - `update_facts(case_id, facts: Facts, source: str) -> PlanChange`
  - `add_document(case_id, fields: DocFields, path: str) -> PlanChange` (runs `name_match` between Aadhaar and land record when both present → raise or clear `DOCUMENT_MISMATCH`; land record name ≠ applicant and marked deceased/other relative → `OWNER_NOT_APPLICANT`; both docs present → complete `collect_documents`)
  - `run_screening(case_id) -> list[ScreeningResult]` (completes `scheme_screening` when no unknowns block it; stores results in facts snapshot event)
  - `choose_scheme(case_id, scheme) -> PlanChange`
  - `plan_cost(case_id, house_type, floors=1) -> CostEstimate`; `plan_funding(case_id, delay_stage=None) -> CashPlan` (gap > 0 adds `FUNDING_GAP` corrective task `choose_funding_option`, which does not pause stages before the gap stage)
  - `approve(case_id, action, by, assisted_consent=False)`, `execute(case_id, action) -> Receipt`
  - `inject_fault(case_id, kind: "name_mismatch"|"office_unavailable"|"instalment_late") -> PlanChange`
  - `time_skip(case_id, days: int) -> list[Followup]` (fired follow-ups, and `STAGE_STALLED` if detected)
  - `passport(case_id) -> Passport`, `pack(case_id) -> ReadinessPack`, `impact() -> dict` (`blockers_caught`, `cases_ready`, `avg_days_blocked`, `actions_approved`, `followups_sent`, label `demo data`)
  - `reset_demo(case_id)` reseeds Ramesh.

- [ ] **Step 1: Failing tests (SQLite + fixed clock):** `test_ramesh_journey_engine_only` drives the 10-step Round 1 journey through service methods only and asserts: mismatch blocker after Aadhaar "Ramesh Lal" + land "Ramesh Kumar"; passport 60% with Panchayat next step; corrected land record clears it and logs `REPLANNED`; PMAY-G `POTENTIAL_MATCH`; `2_room_basic` 155000; gap 35000 at stage 3; approval at version v then `inject_fault("instalment_late")` → version v+1 → `execute` raises `StaleApproval`; re-approve → receipt. `test_sunita_owner_not_applicant`. `test_fault_office_unavailable_creates_janai_task`. `test_time_skip_30_days_fires_followups`.
- [ ] **Step 2–4:** fail → implement → pass. **Checkpoint.**

### Task 11: Gemini wrapper, prompts and fallbacks

**Files:** Create `app/ai/llm.py`, `app/ai/prompts.py`, `app/ai/fallbacks.py`, `tests/test_llm.py`

**Interfaces:**
- `Intent` enum: `GREETING, CONSENT_YES, CONSENT_NO, GIVE_FACTS, ASK_STATUS, ASK_SCHEME, ASK_COST, ASK_FUNDING, SEND_DOCUMENT, APPROVE_YES, APPROVE_NO, CHOOSE_SCHEME, CHOOSE_HOUSE, ASK_HELP, OTHER`
- `Understanding`: `intent: Intent, facts: Facts, scheme: str|None, house_type: str|None, floors: int|None, amounts: dict[str,int], language: str, confidence: float, fallback: bool`
- `LLM` protocol: `understand(text, case_summary: str) -> Understanding`, `read_document(image: bytes, mime: str) -> DocFields`, `write_reply(result: dict, language: str, literacy_mode: bool) -> str`, `embed(texts: list[str]) -> list[list[float]]|None`
- `GeminiPool(keys: list[str], model: str, embed_model: str, timeout_s: float = 20)` implements `LLM` with `google-genai`, `response_mime_type="application/json"` + `response_schema` from `prompts.py`; on 429/5xx/timeout/JSON error tries the next key; after all keys fail returns the fallback with `fallback=True`.
- `FakeLLM(script: dict)` for tests (maps input text or image hash to canned outputs).
- `fallbacks.understand(text) -> Understanding` (keyword + `parse_inr`), `fallbacks.reply(result) -> str` (Hindi templates per reply kind).
- `write_reply` prompt pins: Hindi in Devanagari when `language=="hi"`, ≤ 3 short sentences when `literacy_mode`, never adds numbers not present in `result`, never uses forbidden words; the wrapper post-checks forbidden words and numbers (every digit sequence in the reply must appear in `result`) and falls back to the template if violated.
- Model names: default `GEMINI_MODEL=gemini-2.5-flash`, `GEMINI_EMBED_MODEL=gemini-embedding-001` with `output_dimensionality=768`. Step 4 verifies these names exist with the user's key (list models) and updates defaults if not.

- [ ] **Step 1: Failing tests (no network):** `test_all_keys_fail_uses_fallback` (transport raising 429 for every key → `fallback=True`, intent from keywords) (Review Focus 2); `test_malformed_json_falls_back`; `test_fallback_amounts` (`"mere paas chalis hazaar hai"` → `savings_inr == 40000`) (Review Focus 4); `test_reply_guard_rejects_invented_number`; `test_reply_guard_rejects_forbidden_word`.
- [ ] **Step 2–3:** fail → implement.
- [ ] **Step 4:** Manual live check: `py -c "from app.ai.llm import ...; print(pool.understand('Mere paas 2 acre zameen hai aur 40 hazaar bachat', ''))"` with keys from `.env`; expect `GIVE_FACTS`, savings 40000, irrigated or unirrigated 2.0.
- [ ] **Step 5:** Tests pass. **Checkpoint.**

### Task 12: RAG corpus with citations

**Files:** Create `data/rag_corpus/*.md`, `app/ai/rag.py`, `scripts/ingest_rag.py`, `tests/test_rag.py`

**Interfaces:**
- Corpus file front-matter: `source_url`, `title`, `publisher`, `published_on`, `retrieved_on`, `scheme`, `jurisdiction`. Content: short official excerpts (PIB PMAY-G 2024 exclusion release; PIB PMAY-G transparency release 18 Mar 2025; PMAY-G 2.0 approval release; myScheme PMAY-G; myScheme AAY). Fetch and excerpt them during this task; quote only the scheme facts needed (no long copying).
- `chunk(md_text) -> list[dict]` (~600 chars, keeps front-matter on each chunk); `ingest(repo, llm)`; `search(repo, llm, query, k=3) -> list[Citation]` where `Citation = {text, title, source_url, published_on}`; uses embeddings when `llm.embed` works, else keyword search.
- `scheme_answer(question, citations) -> dict` result for `write_reply` containing the citation lines.

- [ ] **Step 1: Failing tests:** chunk keeps metadata; keyword search for "professional tax" returns the PIB exclusion chunk; result always has ≥1 citation with `source_url`.
- [ ] **Step 2–4:** fail → implement → pass. Run `py scripts/ingest_rag.py` against Supabase once. **Checkpoint.**

### Task 13: LangGraph turn graph and channel adapter

**Files:** Create `app/agents/graph.py`, `app/channel/whatsapp.py`, `tests/test_graph.py`, `tests/test_channel.py`, `tests/fixtures/ramesh_llm.json`

**Interfaces:**
- `Inbound`: `msg_id, from_id, ts, kind ("text"|"audio"|"image"|"button"), text: str|None, media: bytes|None, mime: str|None, button_id: str|None`
- `parse_inbound(payload: dict) -> list[Inbound]` (WhatsApp Cloud API shape: `entry[0].changes[0].value.messages[]`; `interactive.button_reply.id` → button); `build_outbound(to: str, reply: dict) -> dict` (text → `{"type":"text"}`, approval_request → `interactive` buttons `approve:<action>:<version>` / `reject:<action>:<version>`, audio → `{"type":"audio","audio":{"link":...}}`).
- `TurnState` TypedDict: `case_id, inbound, understanding, results: list[dict], replies: list[dict], events: list[str]`.
- `build_graph(service: CaseService, llm: LLM, transcribe: Callable|None, tts: Callable|None) -> CompiledGraph` with nodes `load_case → understand → route → {consent, facts, document, scheme, cost, funding, approval, status, help} → recover → passport → respond → END`. `route` is deterministic on `Intent` and `inbound.kind`. Consent node blocks every other node until `consent_at` is set (only the consent question is replied).
- Amount/number read-back: when `understand` changes `savings_inr`, land acres or house size, the reply asks "Maine ₹40,000 bachat likha — sahi hai?" with Haan/Nahi buttons; the fact is stored only after Haan (pending facts kept in state `facts.pending`).
- Button `approve:<action>:<version>` with version ≠ current → reply "Case badal gaya hai, naya plan dekh kar phir se Haan bolein" and a fresh approval request (Review Focus 3).
- `run_turn(graph, inbound) -> TurnOutcome`; dedupe through `repo.seen_message`.

- [ ] **Step 1: Failing tests (FakeLLM from `ramesh_llm.json`, SQLite):** `test_parse_whatsapp_text_audio_image_button`; `test_build_outbound_buttons`; `test_consent_gate` (first message "namaste" → only the consent question; nothing stored before yes); `test_full_ramesh_chat` (scripted messages incl. two image uploads drive the passport to 60% after the mismatch, 80% after the corrected land record, 100% after the funding plan, and end with a SIMULATED receipt); `test_stale_button` ; `test_duplicate_msg_ignored`; `test_amount_readback_before_store`.
- [ ] **Step 2–4:** fail → implement → pass. **Checkpoint.**

### Task 14: Voice in/out and document vision path

**Files:** Copy `C:\Users\BIT\OneDrive\Desktop\gnani\app\prisma.py` → `app/voice/prisma.py` and `timbre.py` → `app/voice/timbre.py` unchanged; create `app/voice/audio.py`, `tests/test_voice.py`

**Interfaces:**
- `to_wav16k(data: bytes, mime: str) -> tuple[bytes, float]` (ffmpeg via subprocess; returns WAV and seconds; raises `AudioError("unsupported")` on ffmpeg failure, `AudioError("too_long")` when > 30 s, `AudioError("too_short")` when < 0.3 s).
- `transcribe_audio(data, mime, settings) -> str` — mock mode returns `AudioError("mock")`-safe message; live calls `prisma.transcribe(..., max_chars=500)`; `NothingHeard` → `AudioError("silent")`.
- `speak(text, settings) -> bytes|None` (Timbre; mock → None).
- Graph `document` node: `llm.read_document` → `service.add_document`; confidence < 0.6 → ask for a clearer photo, no blocker.

- [ ] **Step 1: Failing tests:** silent/too-long/unsupported each yield the polite Hindi reply in a graph turn (Review Focus 5) — use small generated WAVs (`wave` module) and a junk byte payload; `test_low_confidence_doc_no_blocker`.
- [ ] **Step 2–4:** fail → implement → pass. Verify `ffmpeg -version` exists locally; if not, `winget install Gyan.FFmpeg` (ask the user first). **Checkpoint.**

### Task 15: FastAPI app, rate limit and Meta WhatsApp connector

**Files:** Create `app/api/main.py`, `app/api/ratelimit.py`, `app/channel/meta.py`, `tests/test_api.py`, `tests/test_meta.py`

**Interfaces / routes:**
- `GET /api/health` → `{"ok": true, "storage": ..., "llm_keys": n}` (no secrets)
- `POST /api/channel/inbound` (web chat; body = WhatsApp-shaped JSON or multipart with `file` for audio/image; header `X-Session-Id`) → `{"replies": [...]}`
- `GET /webhook/whatsapp` (verify `hub.mode`, `hub.verify_token`, return `hub.challenge`); `POST /webhook/whatsapp` (check `X-Hub-Signature-256` = `sha256=` HMAC of raw body with `WHATSAPP_APP_SECRET`, else 403; download media via Graph `GET /v21.0/{media_id}` → URL → bytes; run turn; send each reply with `POST /v21.0/{WHATSAPP_PHONE_NUMBER_ID}/messages`). Only when `WHATSAPP_MODE=live`.
- Worker API: `GET /api/cases`, `GET /api/cases/{id}` (case, passport, tasks, events, approvals, documents with signed URLs), `POST /api/cases/{id}/assisted` (`{consent: true}` recorded as event), `POST /api/cases/{id}/approve` (`{action, assisted_consent}`), `POST /api/cases/{id}/execute`, `POST /api/faults/{id}/{kind}`, `POST /api/time/{id}/skip?days=30`, `POST /api/demo/reset/{id}`, `GET /api/impact`, `GET /pack/{id}` (printable HTML pack).
- `GET /api/media/{token}` serves Timbre audio stored in the file store.
- Scheduler: FastAPI lifespan starts an asyncio task every 60 s → `service.all_due` → send follow-ups (web: stored as pending replies fetched by `GET /api/channel/poll?session=`; WhatsApp: Graph send).
- `RateLimiter(per_min)`: `allow(key) -> bool`; exceeding → 429 with Hindi message.
- Static: `/` → `static/index.html`, `/chat`, `/dashboard`.

- [ ] **Step 1: Failing tests (TestClient, SQLite, FakeLLM):** health has no secret values; inbound text round-trip; rate limit 21st call → 429; webhook verify ok/wrong token 403; bad signature 403; good signature with a text message → Graph send called with the reply (mock transport); fault + time-skip endpoints change passport.
- [ ] **Step 2–4:** fail → implement → pass. **Checkpoint.**

### Task 16: Family chat UI (WhatsApp look, voice, offline queue)

**Files:** Create `app/static/chat.html`, `chat.css`, `chat.js`; copy `gnani/app/static/voice.js` → `app/static/voice.js`

**Requirements (spec §4.13):** green header (`#075E54`) with avatar, "GharSetu AI" and "online"; wallpaper `#ECE5DD` pattern; outgoing bubbles `#DCF8C6`, incoming white; timestamps; ticks: 🕓 pending (offline queue), ✓ sent, ✓✓ delivered (reply received); hold-to-record mic using `voice.js` `toWav16k`; attach (camera + gallery, `accept="image/*" capture="environment"`); quick-reply chips "📋 Mera status", "📄 Documents", "🏠 Kharcha kitna?", "🔊 Sunao"; interactive cards for approval (Haan / Nahi), passport (progress bar, ✅/⚠️ lines, footnote, 🔊 read-aloud), cash table, scheme card with citation link, receipt card with SIMULATED label; banner with exact text; session id in `localStorage`; offline queue in `localStorage` flushed on `online` event; poll `/api/channel/poll` every 10 s for follow-ups.

- [ ] **Step 1:** Build page; start server `py -m uvicorn app.api.main:app --port 8000` via a `.claude/launch.json` config named `gharsetu`.
- [ ] **Step 2:** Verify in the browser pane at 360×800: full Ramesh journey with typed text and the specimen images; DevTools offline → send → 🕓 → online → ✓✓; screenshot.
- [ ] **Step 3:** Check JS total < 200 KB. **Checkpoint.**

### Task 17: Worker / JanAI Café dashboard and landing page

**Files:** Create `app/static/dashboard.html`, `dashboard.js`, `index.html`, `pack.html`

**Requirements:** case list (name, readiness %, blocker badges, last update); case view: passport, task DAG as a vertical list with status colours and owners, documents (thumbnails via signed URLs), audit timeline, approvals with version; "Assisted mode" toggle that first asks "Family ki consent li?" and records it; buttons: "Naam mismatch dobara", "Office band", "Kisht late", "⏩ +30 din", "Reset demo"; impact panel tiles with label "demo data"; "Readiness pack" opens `/pack/{id}` (print-to-PDF ready). Landing: one screen, "Try as family" / "Worker dashboard", 60-second guided tour (5 steps overlay).

- [ ] **Step 1:** Build pages.
- [ ] **Step 2:** Verify in browser pane: each fault shows a new corrective task, paused tasks, a `REPLANNED` diff after clearing, and an approval voided; time-skip fires follow-ups that appear in the chat; screenshots. **Checkpoint.**

### Task 18: Specimen documents and demo seed

**Files:** Create `scripts/make_specimens.py`, `scripts/seed_demo.py`, `demo_assets/*.png`

- [ ] **Step 1:** Generate with Pillow (Latin script, diagonal "SPECIMEN / SYNTHETIC" watermark): `aadhaar_ramesh_lal.png` (name Ramesh Lal, fake 12-digit shown as `XXXX XXXX 0000`), `land_ramesh_kumar.png` (khatiyan-style table: Khata 112, Plot 457, 2.00 acre, Village Sundarpur, raiyat Ramesh Kumar), `land_ramesh_lal_corrected.png`, `passbook_ramesh_lal.png` (account ending 4321), `land_sunita_fil.png` (raiyat "Late Bhola Mahto", applicant Sunita Devi), `stage_1..5.png` (simple construction-stage photos or drawings labelled).
- [ ] **Step 2:** `seed_demo.py` creates cases Ramesh and Sunita through `CaseService` (consent recorded as demo).
- [ ] **Step 3:** Live check: upload each specimen through the chat with real Gemini; record extracted fields in `docs/AI_QUALITY.md`. **Checkpoint.**

### Task 19: Benchmarks and AI quality evaluation

**Files:** Create `bench/rules.py`, `bench/mismatch.py`, `bench/faults.py`, `bench/ai_quality.py`, `bench/ai_quality_set.json`, output `docs/BENCHMARK_RESULTS.json`, `docs/AI_QUALITY.md`

- [ ] **Step 1:** `rules.py`: 47 scenarios (Ramesh baseline; each of 10 PMAY-G exclusions; 4 deprivation variants; boundary values; unknown fields; AAY cases incl. prior benefit and non-JH) with expected status per scheme; prints `passed/total`.
- [ ] **Step 2:** `mismatch.py`: 10 Round 1 pairs (5 match/5 mismatch) plus 30 transliteration/abbreviation pairs; prints confusion matrix.
- [ ] **Step 3:** `faults.py`: 30 injected faults (10 × 3 kinds) at random points of the Ramesh journey (seeded); checks blocker created, dependents paused, recovery after clearing, and zero executions without a current-version approval.
- [ ] **Step 4:** `ai_quality.py` (live Gemini, needs keys): 30 Hindi/Hinglish utterances with expected intent and facts, the specimen images with expected fields, 15 scheme questions with expected source; writes accuracy and every miss to `docs/AI_QUALITY.md`.
- [ ] **Step 5:** Run all; write `docs/BENCHMARK_RESULTS.json` with date, commit-less run id, results, and the label "synthetic, in-sample". **Checkpoint.**

### Task 20: Deploy (Supabase, Render) and Meta test number

**Files:** Create `Dockerfile`, `render.yaml`, `.env.example` (final), `scripts/check_deploy.py`

- [ ] **Step 1:** `Dockerfile`: `python:3.11-slim`, `apt-get install -y ffmpeg`, `pip install -r requirements.txt`, `CMD uvicorn app.api.main:app --host 0.0.0.0 --port $PORT`. `render.yaml`: web service `gharsetu-ai`, runtime docker, free plan, health `/api/health`, env `DEMO_PUBLIC=1`, `GNANI_MODE=mock`, `WHATSAPP_MODE=off`, secrets `sync: false`.
- [ ] **Step 2:** User creates the Supabase project and Storage bucket `gharsetu-docs` (private); apply `schema_pg.sql`; run `scripts/ingest_rag.py` and `scripts/seed_demo.py` against it.
- [ ] **Step 3:** User connects the GitHub repo to Render and sets secrets in the Render dashboard; deploy.
- [ ] **Step 4:** `scripts/check_deploy.py <url>`: health ok, chat turn ok, rate limit active, no secret in `/api/health`, `/webhook/whatsapp` 403 without signature.
- [ ] **Step 5:** Meta: user creates the developer app, adds WhatsApp, adds their phone as test recipient, gives token/ids via `.env` on a local run; run locally with `WHATSAPP_MODE=live` behind a tunnel (`cloudflared tunnel --url http://localhost:8000`, ask before installing) or set the Render env for a recording window; complete the Ramesh journey on the phone; turn `WHATSAPP_MODE` back to `off` on the public service after recording. **Checkpoint.**

### Task 21: Field research kit

**Files:** Create `docs/field/interview_guide_hi.md`, `docs/field/consent_script_hi.md`, `docs/field/notes_template.md`, `docs/field/tally.csv`, `docs/field/FINDINGS.md`

- [ ] **Step 1:** Guide: warm-up; the six PS 1.1 questions verbatim in Hindi and English; "Kaun aur chhat ka intezaar kar raha hai?"; role-specific add-ons (family, mason/dealer, CSC/JanAI/bank mitra, Panchayat); neutral wording (no pitching before the end); last question shows the passport mock and asks what is confusing.
- [ ] **Step 2:** Consent script (verbal, no names/IDs recorded), notes template (role, district, date, quotes, blocker stories, costs, what moved them), tally columns (role, stuck_at, mismatch_after_apply y/n, bridge_method, bridge_cost, agent_role, worst_office_days, bank_needs).
- [ ] **Step 3:** `FINDINGS.md` stays empty with headings until the user's calls are done; then fill counts, quotes and a "We heard → We changed" table, and apply any product change found. **Checkpoint.**

### Task 22: README, video script, pitch deck

**Files:** Create `README.md`, `docs/VIDEO_SCRIPT.md`, `docs/PITCH_OUTLINE.md`; deck as `docs/GharSetu_AI_R2.pptx` (use the `anthropic-skills:pptx` skill) and PDF export

- [ ] **Step 1:** README: one-line pitch, live link, demo video link, screenshots (chat, passport, dashboard, fault replan), architecture diagram, judge map table (spec §1), how to run (`py -m pip install -r requirements.txt`, `.env`, `py -m uvicorn app.api.main:app`), tests and benchmark commands with latest numbers and labels, what is simulated, limitations, roadmap, team.
- [ ] **Step 2:** Video script (≤ 4 min unless the HackCulture form says otherwise): hook; Ramesh on real WhatsApp (voice note, photos, mismatch, fix, scheme with citation, cost, gap, approval); dashboard faults + replan + time-skip; bank pack; tests/benchmarks; field findings; business model; close.
- [ ] **Step 3:** Deck (Round 1 visual language): problem + field evidence, solution, live architecture, agentic loop, demo screenshots, trust/claims, proof (tests, benchmarks, AI quality), business model + job creation, roadmap, ask. Every number labelled.
- [ ] **Step 4:** Final checks: run full test suite, benchmarks, `check_deploy.py`; open the live link on a phone-sized viewport; read every screen for forbidden words. **Checkpoint.**

---

## Spec coverage check

| Spec section | Task |
|---|---|
| §1 judge map | 22 (README table) + all |
| §2 decisions | 1, 11, 14, 15, 20 |
| §4.1 channel | 13, 15 |
| §4.2 llm | 11 |
| §4.3 document agent | 3, 10, 14, 18 |
| §4.4 scheme agent + RAG | 4, 12 |
| §4.5 cost | 5 |
| §4.6 finance | 5, 10 |
| §4.7 recovery | 6, 10 |
| §4.8 approval | 7, 10, 13 |
| §4.9 readiness pack | 8, 15, 17 |
| §4.10 voice | 14, 16 |
| §4.11 follow-ups / time skip | 8, 10, 15, 17 |
| §4.12 storage | 9 |
| §4.13 screens, offline, assisted | 16, 17 |
| §4.14 passport | 8 |
| §5 demo data | 18 |
| §6 error handling | 11, 13, 14, 15 |
| §7 testing and AI quality | every task, 19 |
| §8 deployment | 20 |
| §9 field research | 21 |
| §10 business + impact | 10, 17, 22 |
| §11 schedule | task order below |
| §12 claims | Global Constraints, 4, 11, 22 |

**Schedule:** 11 Dec → Tasks 1–8, 21. 12 Dec → 9–13. 13 Dec → 14–18. 14 Dec → 19–20. 15 Dec → 22 and submit.
