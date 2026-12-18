# GharSetu finale build

## Demo in five minutes

Start the app using the README. Use a fresh browser session with demo data only. Do not upload personal ID documents. Open /chat and consent.

1. Enter Sundarpur, Ranchi, Jharkhand. Confirm monthly income 9000, savings 50000 and contribution 40000 one by one.
2. Use Compare for PMAY-G and Abua. More options opens conditional alternatives. Select one route at a time. Type "change scheme" before submission to go back. A pending approval or readback must be resolved first.
3. Select PMAY-G. Use the sample Aadhaar, mismatched land record, PAN and corrected land record. Ask "What should I do if my name is not included in the PMAY-G beneficiary list?" Then ask "How much money will I avail through this yojna, and where will I get it from?" Look for cited text, then resume the estimate.
4. Use Sundarpur, Ranchi and PIN 834006, Village, 250 sq ft per floor, one floor. Compare the funding gap with a separate No scheme run. A fully covered private budget can start construction tracking without sending an application.
5. Open My status, Get latest passport QR and Verify. Save QR downloads an SVG. Share link uses the device share sheet or copies a URL. The URL grants access to the signed snapshot. Use a trusted HTTPS PUBLIC_BASE_URL and a stable private signing key outside local demos. A signature checks integrity, not identity or eligibility. This does not approve the bank's separate request for the readiness pack.
6. For a state example start a fresh case with Kochi city, Ernakulam, Kerala. Try income 15000, savings 50000 and contribution 40000. Open More options, compare LIFE Mission and select it. Ask about the amount. Where a figure is unverified, check the indicated office.

## Coverage and limits

The source directory in data/housing.json has 31 records. There is one state entry per state and three central routes. PM-JANMAN housing is a targeted rural intervention. PMAY-U 2.0 BLC is an urban construction route. These options do not create additional grants on a PMAY-G case. State coverage includes historical references, plots, repairs, title and disaster relief. An entry does not imply a currently open grant. This directory is neither exhaustive nor a live government feed. Verify each record against current department orders before field use.

PMAY-G and Jharkhand Abua retain rule screening and the simulated application journey. Only these two have modelled grant schedules and those dates are illustrative. All other entries are for discovery and local verification, with zero subsidy assumed. The general home planning document checklist is separate from official requirements. No scheme means no government application and may still involve a loan. Construction rates remain illustrative.

app/domain/catalog.py filters known contradictions and localises the directory. Explicit rural or urban words are used where available. An unknown location type leaves conditional options visible. Estimated annual income uses monthly household income times twelve. Seasonal income, survey status and special-category qualification need verification.

app/ai/housing_qa.py uses scheme-scoped passage retrieval and deterministic answer assembly. It uses topic matches over bilingual evidence and lexical fallback over the existing Markdown corpus. It does not send the family profile to a generative service for these questions. Unsupported details need office confirmation. Hindi responses include Roman Hindi. Add curated passages with en, hi and source fields to extend coverage. Recheck links, benefit limits and application windows whenever guidance changes.

## Reproduce the checks

Use Python 3.12 and install requirements.txt plus pytest and playwright. Run python -m playwright install chromium for the browser checks. Use an isolated local demo with no provider keys, a disposable database and DEMO_PUBLIC=true. Do not run the automated approval journey on real cases.

    python -m pytest -q -rs
    python -m uvicorn app.api.main:create_app --factory --port 8000

In another terminal run the following commands.

    python scripts/check_judge_browser.py http://127.0.0.1:8000
    python scripts/check_judge_browser.py http://127.0.0.1:8000 --desktop --test-retry

PostgreSQL integration requires TEST_DATABASE_URL. Automated browser runs use sample documents and simulated approvals. They do not establish performance on Render, real voice or third-party OCR accuracy, physical QR scanning or real lender and government integrations. WhatsApp setup is unchanged.
