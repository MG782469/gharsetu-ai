# GharSetu conversation checks

Use a fresh demo case with fictional information. Choose English or Hindi and give consent. The web chat menu includes Change scheme, Change location and Update savings and investment. Dashboard opens the main site. JanAI Cafe Dashboard opens the monitoring and simulation view.

## Try these turns

1. Enter Sundarpur, Ranchi, Jharkhand, then confirm income 9000 and savings 50000. Try investing 50000. Expect an error, then re-enter 50000 savings and 40000 investment. Whole rupees only. With no savings, the readback includes a zero contribution automatically.
2. While a readback is pending, ask “How much money is available through PMAY-G and where does it come from?” Check the sources, then answer the original confirmation.
3. Select PMAY-G. Ask “What should I do in order to increase the housing readiness?” Check the missing documents against My status. The checklist score cannot guarantee eligibility, sanction or disbursement.
4. Ask “How much assistance does Abua Awas provide?” and “And where do I apply for it?” The selected scheme stays PMAY-G. Say “Switch to Abua Awas” and cancel. Repeat and confirm to change the plan.
5. Complete a sample estimate with a shortfall. Choose Family labour. Check the total estimated saving and the before/after gap. The demo assumes that half the labour at each stage is contributed by the family. Each stage saving is rounded to the nearest ₹100. A later saving cannot pay an earlier bill. The largest cash shortfall is recalculated after the savings, with a minimum gap of zero.
6. Ask “Change location to Kochi city, Ernakulam, Kerala”. Verify the preview. On confirmation, recheck scheme options, land papers, cost and funding. The previous land document no longer counts towards this plot. Reusing an old funding offer should fail. Start a new case after simulated submission.

## How it works

The router separates plan edits, case questions and scheme research. It uses the current checklist, funding plan and confirmed facts for personal answers. Explicit commands trigger an edit preview. Pending edits use a case version and a single-use token. The topic memory uses recent CHAT_TOPIC events in the current case version. Eligibility and availability filters still apply.

Scheme questions retrieve the selected or explicitly named scheme's evidence from data/housing.json, with a scheme-scoped text search for additional passages. If the local rules cannot resolve a question, the configured Gemini model can classify the topic using the query with digits masked, previous topic and scheme identifier. It cannot edit the plan, invent a grant or approve an action. If classification is unavailable, local retrieval still works. When evidence is missing, users may see a clarification or a referral to the responsible office. Coverage depends on the stored evidence. There is no live government lookup.

## Guided house costs

Choose a place type, enter the built-up area of one floor in square feet, then enter the number of equal floors including the ground floor. PIN is an address field only. Rates are indicative for a basic build. Obtain a local itemised quotation for the actual site. Land, approvals and special works are outside the estimate.

[Habitat for Humanity, Annexure 1](https://www.habitat.org/sites/default/files/documents/Deepening_Access_to_Low_Income_Housing_Finance%20_Nov_2025.pdf#page=16) groups villages and small towns at ₹1,000–1,500 per sq ft, and large cities at ₹1,500–2,500. The planning points of ₹1,200, ₹1,400 and ₹2,000 within those bands are explicit modelling choices. The city band is also used where the city size is unknown. The high and low values are scenarios, not statistical confidence limits.

The state adjustment uses [RBI Table 112](https://www.rbi.org.in/scripts/PublicationsView.aspx?id=23561) FY 2024–25 rural construction wages for 19 states, indexed to ₹441.10 nationally. For the other nine, the fallback is the [MoRD notified FY 2024–25 wage](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2146874) divided by the median of 28 state values (₹254). Ordinary area rates are used. This fallback is a proxy, not a contractor wage. Unlisted areas use the unadjusted range.

Clamp the ratio between 0.75 and 1.50. Multiply each band value by 0.65 + 0.35 × ratio. Round the resulting rate to the nearest ₹10. Multiply it by built-up area per floor × floors × (1 + 0.08 × additional floors) and round to ₹100. The cap, 35% labour share and 8% structural allowance are assumptions. Split the central total using the five existing stage weights, with the residual in finishing. Savings, conditional grants and family labour affect the funding plan separately. No PIN surcharge is applied. Legacy saved estimates without area and locality retain the earlier model to avoid silently changing the family's budget.

| State | Wage input | Village ₹/sq ft | Town ₹/sq ft | City ₹/sq ft |
|---|---|---:|---:|---:|
| Andhra Pradesh | RBI Table 112 | 1310 | 1530 | 2180 |
| Arunachal Pradesh | MGNREGS proxy | 1170 | 1360 | 1940 |
| Assam | RBI Table 112 | 1180 | 1380 | 1970 |
| Bihar | RBI Table 112 | 1150 | 1340 | 1920 |
| Chhattisgarh | MGNREGS proxy | 1180 | 1380 | 1970 |
| Goa | MGNREGS proxy | 1370 | 1600 | 2280 |
| Gujarat | RBI Table 112 | 1120 | 1300 | 1860 |
| Haryana | RBI Table 112 | 1290 | 1500 | 2150 |
| Himachal Pradesh | RBI Table 112 | 1310 | 1530 | 2190 |
| Jharkhand | MGNREGS proxy | 1190 | 1380 | 1980 |
| Karnataka | RBI Table 112 | 1240 | 1450 | 2070 |
| Kerala | RBI Table 112 | 1410 | 1640 | 2350 |
| Madhya Pradesh | RBI Table 112 | 1100 | 1280 | 1820 |
| Maharashtra | RBI Table 112 | 1170 | 1360 | 1950 |
| Manipur | RBI Table 112 | 1110 | 1300 | 1860 |
| Meghalaya | RBI Table 112 | 1170 | 1360 | 1950 |
| Mizoram | MGNREGS proxy | 1220 | 1420 | 2030 |
| Nagaland | MGNREGS proxy | 1170 | 1360 | 1940 |
| Odisha | RBI Table 112 | 1150 | 1350 | 1920 |
| Punjab | RBI Table 112 | 1200 | 1400 | 1990 |
| Rajasthan | RBI Table 112 | 1230 | 1430 | 2050 |
| Sikkim | MGNREGS proxy | 1190 | 1390 | 1990 |
| Tamil Nadu | RBI Table 112 | 1340 | 1560 | 2230 |
| Telangana | MGNREGS proxy | 1280 | 1490 | 2130 |
| Tripura | RBI Table 112 | 1140 | 1330 | 1900 |
| Uttar Pradesh | RBI Table 112 | 1150 | 1340 | 1920 |
| Uttarakhand | MGNREGS proxy | 1170 | 1370 | 1950 |
| West Bengal | RBI Table 112 | 1140 | 1330 | 1890 |

## Follow-up checks in v2

- With PMAY-G selected, ask for Abua Awas assistance, then “Where should I apply?” and “Documents?” The next two answers should use Abua Awas. Ask “What scheme am I on?” to see the selected option again.
- Try “Meri savings kitni hain?” while the contribution is pending. The response should report the family's confirmed budget without filling in the pending amount.
- “How do I change location?” explains the steps. “Change location to Kochi city, Ernakulam, Kerala” requests confirmation.
- If the catalogue lacks a document checklist, ask the named office to confirm the current list. The assistant will avoid borrowing the PMAY-G checklist.

## Scheme answers and automatic reading

[Source register](SCHEME_SOURCES.md) lists topics and PDF references by scheme. The bilingual evidence in `data/housing.json` is curated. Coverage varies by scheme. Some records document older budgets, a specific district or a particular category. Confirm current intake and local conditions. No live crawl, eligibility approval or payment happens on a question.

An explicit scheme sets the discussion context without changing the plan. The last discussed scheme is available to related follow-ups at the same case version. “My selected scheme” returns to the actual selection. Multi-part questions can retrieve more than one topic. After a scheme answer, “tell me more” advances to a different available topic. Repeating an identical factual question can return the same verified fact.

The router uses explicit topics, bilingual BM25 matching within the chosen scheme and an optional Gemini topic selector for ambiguous prompts. Answers use stored passages and original citations. The older curated corpus is also searched for open English questions. Never infer a current deadline from the programme target or treat the toilet and wage components as unconditional cash.

### Updating sources

Run `python scripts/scheme_sources.py` for an offline audit. To stage an additional local PDF, use Poppler's pdftotext with the following command, replacing the path, key and official URL.

```sh
python scripts/scheme_sources.py --scheme JANMAN --pdf local.pdf --source https://rhodisha.gov.in/guidelines/PM_JANMAN_Guidelines.pdf > review.jsonl
```

Review each page against the original, especially scans, encoded fonts, tables, amendments and geographical scope. Only promote reviewed facts with English and Hindi text and a page URL into the appropriate evidence topic. Regenerate the register and rerun the tests. Keep staging files outside the published tree.

### Sunao

Dark green means automatic reading is enabled. It starts enabled for a new browser. Tap once to stop and mute upcoming replies, tap again to enable and hear the latest answer. The choice survives reload. A new foreground family message may trigger speech after the reply arrives. Polls, saved history, consent prompts, document previews and unconfirmed voice transcripts do not start automatic reading. Explicit media controls still work while muted. Device speech, browser autoplay permissions and server voice availability affect playback. Use fictional information and mute before entering sensitive details in shared spaces.
