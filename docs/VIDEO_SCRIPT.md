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
| 20–45 s | Confirm income 9000, savings 50000 and contribution 40000 separately | Mahine ki aamdani nau hazaar hai. Ghar mein chaalis hazaar laga sakte hain. Har rakam ko family confirm karti hai. |
| 45–65 s | Select PMAY-G and show sources | Yahan PMAY-G ki jaanch dikh rahi hai. Jo baatein abhi pata nahi hain woh bhi dikh rahi hain. Aakhri faisla sarkari jaanch ke baad hoga. |
| 65–95 s | Send the sample Aadhaar, mismatched land record, PAN, then corrected land record. On small screens scroll below the phone. | Aadhaar mein Ramesh Lal aur zameen ke kagaz mein Ramesh Kumar hai. Agent sudhaar ka kaam banata hai. Sahi kagaz aane par naam dobara milaye jaate hain. |
| 95–120 s | Enter Sundarpur, Ranchi, PIN 834006, Village, 250 sq ft per floor and one floor. | Ghar ka andaaza ₹2,97,500 hai. Agar madad manzoor hui tab bhi ₹1,37,500 ki kami hai. Pehli kami neev par hai. |
| 120–145 s | Enter expenses 6000. Compare family labour and the two loan terms. | Apni mazdoori se kul ₹52,100 bachte hain. Alag-alag samay par paisa aane se sabse badi kami ab ₹90,400 hai. EMI ke liye bache paise dekhein. |
| 145–170 s | Show the 12-month request and bank consent with fictional data only. | Is parivaar ke budget mein EMI fit nahi hoti. Yeh sirf bank ke review aur sharing ka demo hai. Family ki haan ke baad hi bank ko summary dikhti hai. |
| 170–195 s | Open the signed QR, show the checklist and explain the simulated bank workflow. | Signature se record ki jaanch hoti hai. Score se loan, paatrata ya manzoori pakki nahi hoti. Kisi asli bank ya portal ko kuch nahi bheja gaya. |

## What the numbers mean

The demo rounds a ₹90,400 peak shortfall up to a ₹91,000 request. At the prototype’s 12% annual flat interest assumption over 12 months, repayment would be about ₹8,493 per month. With ₹9,000 income and ₹6,000 monthly expenses, only ₹3,000 remains. Show the warning. A smaller plan or additional savings would need review before borrowing. The bank action in the automated walkthrough tests a simulated state change only.


## Operational checks

- The public demo recognizes exact bundled family-chat specimens before calling the vision provider. It labels these matches. Unknown images receive no guessed OCR result. Never enter real personal documents.
- Offline chat needs one successful online load. Clearing site data loses unsent messages. Pending role replies survive restarts if the same database persists. The in-memory response cache cannot guarantee exactly-once recovery of an interrupted turn.
- Startup initializes web_replies and an index. PostgreSQL requires schema permissions and a database role with access under row-level security. Test with an isolated TEST_DATABASE_URL before deployment. No live migration was run during this review.
- Public demo separation depends on a cookie. Tabs in one profile share a workspace. This is a walkthrough feature, not production authentication. Older unscoped records remain in storage. Plan retention and cleanup before a long-lived deployment.
- Tested with SQLite, synthetic cases and Chromium at 360 and 1366 CSS pixels. The current run skipped the separate PostgreSQL test. Live integrations and physical microphones require separate checks. Earlier live model results are historical.
- The 40 synthetic name pairs received the expected spelling labels. Of 26 compatible pairs, 4 still required a full document check. All 14 mismatches blocked progress. This is an in-sample test.
