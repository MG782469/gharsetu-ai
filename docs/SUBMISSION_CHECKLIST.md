# Round 2 submission checklist (due 15 Dec 2026, 11:59 PM IST)

Ordered by what costs the most points if missed. **Owner:** M = Manas, T = Tejaswani, C = Claude (once the account exists).

## Must have (the submission is weak or invalid without these)

| # | Item | Owner | By | Done when |
|---|---|---|---|---|
| 1 | Read the HackCulture R2 form and email: exact fields, video length limit, PPT slide/size limit, repo visibility | M | 11 Dec | limits written here |
| 2 | GitHub repo public, first commit pushed (`.env`, `*.sqlite3`, `uploads/` are git-ignored; secret scan is clean) | M | 12 Dec | repo URL opens logged-out |
| 3 | ✅ **Done 11 Dec.** Supabase project (Singapore) + private bucket `gharsetu-docs`; schema applies itself on start | M (account), C (schema) | 12 Dec | `DATABASE_URL` works |
| 4 | ✅ **Done 11 Dec: https://gharsetu-ai.onrender.com** (Singapore). Live: Gemini 3.5 reads documents, files stored and signed in Supabase. A `render.yaml` change waits for **Approve** under Blueprint → Syncs | M (account), C (checks) | 12 Dec | `py scripts/check_deploy.py <url>` → 9/9 |
| 5 | ✅ **Done 11 Dec: UptimeRobot pings `/api/health` every 5 min.** **Keep the link awake.** Render free sleeps after 15 min idle; the first judge then waits about a minute. Free uptime ping on `/api/health` every 10 min, or Render Starter for December | M | 12 Dec | link answers in < 3 s after an hour idle |
| 6 | Demo video from `docs/VIDEO_SCRIPT.md`, recorded on the deployed link | M + T | 14 Dec | uploaded, link works logged-out |
| 7 | Rebuild the deck with links: set `GS_LIVE_URL`, `GS_VIDEO_URL`, `GS_REPO_URL`, run `docs/deck/build_deck.js` | C | 15 Dec | QR codes on slides 1 and 12 |
| 8 | Confirm Grand Finale participation (27 Dec, Bangalore Palace) and travel | M | per email | confirmation sent |

## High value (judges notice these)

| # | Item | Owner | By | Why |
|---|---|---|---|---|
| 9 | ✅ Done 12 Dec: `GNANI_API_KEY` + `GNANI_MODE=live` on Render; live voice note heard in ~5 s, spoken reply MP3 returned | M (key) | 13 Dec | Round 1 promised Hindi voice; voice-first is an organiser condition. Deck status flips to "Running" with `GS_GNANI_LIVE=1` |
| 10 | Meta WhatsApp test number live (`WHATSAPP_MODE=live`) | M (Meta app), C (webhook) | 14 Dec | real WhatsApp in the video is the strongest "acts in external systems" proof |
| 11 | Field calls, 13–14 Dec: aim for 8+ across families, JanAI Café/CSC operator, Panchayat staff, mason, bank BC/SHG. Use `docs/field/interview_guide_hi.md` | M + T | 14 Dec | `docs/deck/field.json` filled from `tally.csv`; field slide appears |
| 12 | `docs/field/FINDINGS.md` filled (counts with denominators, no names) | T | 14 Dec | README links to it |

## Fixed in the 11 Dec audit (claims now match the code)

- Voice notes are no longer sent to speech-to-text before consent.
- A typed "haan" submits only when the AI and the fixed word list agree; otherwise the buttons come back.
- The database now allows each action once per case (`executed_once` index), even under two simultaneous taps.
- `requirements.txt` pinned to the versions the tests pass on.
- Chat can switch to Devanagari (हिंदी लिपि); numbers, links and safety labels are locked. Live: 36/36 transliterations passed the guard.
- After a full Gemini outage, optional AI calls (rephrase, transliteration) pause for 60 s, so a turn never waits twice.
