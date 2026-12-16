# Rehearse the demo

Use fictional data and a disposable local database. Run these commands in the project environment with the normal dependencies installed. Leave external provider credentials unset for a local run.

## Family and bank

In a PowerShell terminal at the repository root, start the demo.

```powershell
$env:DEMO_PUBLIC="1"
$env:CASE_DB_PATH="judge-check.sqlite3"
py -m uvicorn app.api.main:create_app --factory --port 8000
```

In a second terminal, run both walkthroughs. Playwright is optional and only needed on the test machine.

```powershell
py -m pip install playwright
py -m playwright install chromium
py scripts/check_judge_browser.py http://127.0.0.1:8000 --test-retry
py scripts/check_judge_browser.py http://127.0.0.1:8000 --desktop
```

Each run creates a case and submits a simulated application. The mobile retry check injects a single 429 response, reloads the chat and verifies the same message ID is used for the retry. The desktop run uses the normal service worker. Confirm that sharing requires consent, readiness stays at 80% while approval is pending and reaches 100% after simulated sanction.

The default web limits are 40 regular requests per minute plus up to 24 short guided answers per minute per session. Media uses the regular allowance. The limiter is per process. A queued message needs available browser storage to survive reload. Clearing site data removes the local queue.

## Speech

Use the microphone check with a fictional village, plot and account number. Repeat in quiet and with background noise. Compare the actual names and digits in both readings. The cue label counts additional kinds of location information, so it cannot establish that a particular spelling or number is correct. Confirm or edit before sending.

## Idle start

Close other demo tabs and pause your own demo traffic. Run once from a client with access to the deployment.

```powershell
py scripts/measure_startup.py https://gharsetu-ai.onrender.com --idle 1000
```

Compare the first request with both repeats. Correlate application uptime with Render events to distinguish a wake from a restart or deploy. Other visitors can keep the service warm. A returning browser can load the cached chat while waiting. A new visitor still needs a successful first load.

## Optional Meta test number

Keep WHATSAPP_MODE=off until a Meta test number is available. The web demo runs independently.

1. In the Meta app, obtain the test phone number ID, an access token, the app secret and a supported Graph API version. Choose your own private webhook verification token.
2. Set WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_TOKEN, WHATSAPP_APP_SECRET, WHATSAPP_GRAPH_VERSION and WHATSAPP_VERIFY_TOKEN in Render's environment. Keep values out of Git, logs, screenshots and chat.
3. If testing in a local environment containing those same settings, run `py scripts/check_whatsapp.py`. Add `--online` to read the phone ID from Meta. The script cannot read remote Render settings or prove delivery.
4. Set WHATSAPP_MODE=live on the test deployment. Check /api/health for whatsapp_config configured. This indicates configuration presence only.
5. Configure the callback at https://gharsetu-ai.onrender.com/webhook/whatsapp for this deployment, use the same verification token and subscribe to messages. Use your own URL if testing elsewhere.
6. From an authorized test recipient, initiate a chat and verify consent, an interactive list choice and a reply. Use fictional data. Check delivery in Meta before claiming success. Set WHATSAPP_MODE=off to disconnect the app integration.

An acknowledged webhook does not guarantee delivery. An outbound failure stops the remaining parts of a reply. There is no durable outbound retry worker.
