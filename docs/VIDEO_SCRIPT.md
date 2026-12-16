# GharSetu AI walkthrough and demo script

This walkthrough uses the family and bank demo. Use synthetic data. The Render URL can still point to an older build.

## Run locally in PowerShell

Start in the project root with Python 3.12. Use a clean folder without a live .env file or production environment variables.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
$env:DEMO_PUBLIC = "1"
.\.venv\Scripts\python.exe scripts/serve.py 8420
~~~

Open [family chat](http://127.0.0.1:8420/chat) and [dashboard](http://127.0.0.1:8420/dashboard) in the same browser profile. A second profile or a private window gets a separate demo. A second tab uses the original workspace. A demo login code is visible on screen.

## Record the tested journey

Keep the simulation notice visible. Identify the sample match as a demonstration using known files.

| Time | Screen and input | Narration |
|---|---|---|
| 0–20 s | Family chat, Start, consent and Sundarpur, Ranchi, Jharkhand | Ramesh ji apni zameen par ghar banana chahte hain. GharSetu pehle unki sahmati leta hai aur poochhta hai ki ghar kahaan banana hai. |
| 20–45 s | Confirm income 9000, savings 40000 and contribution 40000 separately | Mahine ki aamdani nau hazaar hai. Ghar mein chaalis hazaar laga sakte hain. Har rakam ko family confirm karti hai. |
| 45–65 s | Select PMAY-G and show sources | Yahan PMAY-G ki jaanch dikh rahi hai. Jo baatein abhi pata nahi hain woh bhi dikh rahi hain. Aakhri faisla sarkari jaanch ke baad hoga. |
| 65–95 s | Send the sample Aadhaar, mismatched land record, PAN, then corrected land record. On small screens scroll below the phone. | Aadhaar mein Ramesh Lal aur zameen ke kagaz mein Ramesh Kumar hai. Agent sudhaar ka kaam banata hai. Sahi kagaz aane par naam dobara milaye jaate hain. |
| 95–120 s | Start the estimate. Enter Sundarpur, Ranchi, then 834006 and 1 floor. Show ₹1,55,000 estimated cost. | Is andaaze mein doosre stage par hi pachchees hazaar kam padte hain. Sabse badi kami teesre stage par paintees hazaar ki hai. |
| 120–145 s | Family labour, then compare terms and select 6 months | Apni mazdoori ke baad bhi athaarah hazaar paanch sau ki kami hai. Unnees hazaar ka loan chuna gaya hai. Abhi manzoori baaki hai, isliye taiyaari assi pratishat hai. |
| 145–170 s | Match the R- number on the bank phone. Request summary, approve sharing on Family, switch back for simulated sanction. | Bank ko pehle sirf request number dikhta hai. Family ki Haan par summary khulti hai. Loan manzoori demo mein simulate ki gayi hai. |
| 170–195 s | Family, My status, Request review, then Answer checks. Only complete screening permits a separate simulated application. Select the web case on the dashboard and verify the signed QR. | Ab plan mein kami nahi hai. Paatrata ki jaanch abhi baaki hai. Yeh sirf jaanch ki receipt hai. Aavedan abhi nahi hua. Kisi asli bank ya portal ko kuch nahi bheja gaya. |

## What the numbers mean

The model rounds the illustrative loan up to a ₹1,000 increment. With a six-month term and assumed flat annual interest of 12%, the monthly payment is about ₹3,357. Comparing this to 40% of stated income only flags a possible burden. Try "expenses 6000" before sharing to compare the six-month plan with an illustrative twelve-month term after costs. Choosing 12 months instead gives an estimated ₹1,773 EMI, with ₹2,280 total interest. These are estimates, not lender offers. The checklist does not establish eligibility, land title, disbursement or government approval.

## Operational checks

- The public demo recognizes exact bundled family-chat specimens before calling the vision provider. It labels these matches. Unknown images receive no guessed OCR result. Never enter real personal documents.
- Offline chat needs one successful online load. Clearing site data loses unsent messages. Pending role replies survive restarts if the same database persists. The in-memory response cache cannot guarantee exactly-once recovery of an interrupted turn.
- Startup initializes web_replies and an index. PostgreSQL requires schema permissions and a database role with access under row-level security. Test with an isolated TEST_DATABASE_URL before deployment. No live migration was run during this review.
- Public demo separation depends on a cookie. Tabs in one profile share a workspace. This is a walkthrough feature, not production authentication. Older unscoped records remain in storage. Plan retention and cleanup before a long-lived deployment.
- Tested with SQLite, synthetic cases and Chromium at 360 and 1366 CSS pixels. The storage contract passed against isolated PostgreSQL with pgvector. Live integrations and physical microphones require separate checks. Earlier live model results are historical.
- The 40 synthetic name pairs received the expected spelling labels. Of 26 compatible pairs, 4 still required a full document check. All 14 mismatches blocked progress. This is an in-sample test.
