"""The guided conversation, step by step, in English (default) and Hindi (Roman Hinglish).

Order: consent -> where to build -> monthly income -> savings -> how much can be invested -> scheme suggestions ->
the family picks one -> land papers, Aadhaar, PAN (+ caste certificate when the scheme asks for it) -> every name must
match the Aadhaar, and nothing moves until a corrected document arrives -> how to apply, questions answered ->
house cost for the exact place (address, PIN code, floors) with the reasons -> any other question.
"""
from __future__ import annotations

from app.domain.amounts import format_inr

EN, HI = "en", "hi"
LANGS = (EN, HI)

# fields asked in the intake, in order ("state" only when the place did not name it)
INTAKE = ["build_location", "state", "household_income_month_inr", "savings_inr", "investable_inr"]
COST_FIELDS = ["site_address", "pincode", "desired_floors"]
MONEY_FIELDS = ("household_income_month_inr", "savings_inr", "investable_inr")

DOC_NAMES = {
    EN: {"aadhaar": "Aadhaar card", "land_record": "land ownership papers (registry / khatiyan / jamabandi)",
         "pan_card": "PAN card", "caste_certificate": "caste certificate", "bank_passbook": "bank passbook",
         "stage_photo": "construction photo"},
    HI: {"aadhaar": "Aadhaar card", "land_record": "zameen ke kagaz (registry / khatiyan / jamabandi)",
         "pan_card": "PAN card", "caste_certificate": "jaati praman-patra (caste certificate)",
         "bank_passbook": "bank passbook", "stage_photo": "kaam ki photo"},
}
DOC_SHORT = {EN: {"aadhaar": "Aadhaar", "land_record": "land papers", "pan_card": "PAN card",
                  "caste_certificate": "caste certificate"},
             HI: {"aadhaar": "Aadhaar", "land_record": "zameen ke kagaz", "pan_card": "PAN card",
                  "caste_certificate": "caste certificate"}}

FIELD_LABEL = {
    EN: {"house_condition": "condition of your present house", "rooms": "rooms today",
         "has_motor_vehicle": "motor vehicle", "has_mech_farm_equipment": "tractor / farm machine",
         "kcc_limit_inr": "Kisan Credit Card limit", "govt_employee_in_family": "government job in the family",
         "govt_registered_nonfarm_enterprise": "registered business", "max_member_income_month_inr": "each member's income",
         "pays_income_tax": "income tax", "pays_professional_tax": "professional tax",
         "prior_housing_benefit": "earlier housing help", "land_acres_irrigated": "irrigated land",
         "land_acres_unirrigated": "unirrigated land"},
    HI: {"house_condition": "abhi ke ghar ki halat", "rooms": "abhi ke kamre", "has_motor_vehicle": "motor gaadi",
         "has_mech_farm_equipment": "tractor / kheti mashin", "kcc_limit_inr": "Kisan Credit Card limit",
         "govt_employee_in_family": "parivaar mein sarkari naukri", "govt_registered_nonfarm_enterprise": "registered dhandha",
         "max_member_income_month_inr": "har sadasya ki aay", "pays_income_tax": "income tax",
         "pays_professional_tax": "professional tax", "prior_housing_benefit": "pehle mili awas madad",
         "land_acres_irrigated": "sinchit zameen", "land_acres_unirrigated": "asinchit zameen"},
}

STATUS = {EN: {"POTENTIAL_MATCH": "you may qualify", "UNVERIFIED": "you may qualify (some checks pending)",
               "LIKELY_EXCLUDED": "likely not eligible"},
          HI: {"POTENTIAL_MATCH": "sambhavit match", "UNVERIFIED": "sambhavit (kuch jaanch baaki)",
               "LIKELY_EXCLUDED": "shayad bahar"}}

SCHEME_NAME = {"PMAY-G": "Pradhan Mantri Awas Yojana – Gramin (PMAY-G)", "AAY": "Abua Awas Yojana, Jharkhand (AAY)"}

# How to apply, per scheme. Steps follow the cited myScheme / PIB pages; offices are the real ones, actions here are advice.
PROCESS = {
    "PMAY-G": {
        EN: ["Ask the Gram Panchayat secretary whether your family is on the Awaas+ / SECC list for your village.",
             "The Gram Sabha checks and approves the list; be present when it meets.",
             "The block office registers you on the PMAY-G portal (AwaasSoft) with your Aadhaar, MGNREGA job card, "
             "bank account and Swachh Bharat Mission number.",
             "An official takes a geo-tagged photo of your present house / site.",
             "After sanction, money comes in instalments into your Aadhaar-linked bank account as each building "
             "stage is photographed."],
        HI: ["Gram Panchayat sachiv se poochhein ki aapka parivaar gaon ki Awaas+ / SECC list mein hai ya nahi.",
             "Gram Sabha list ki jaanch karke manzoori deti hai; baithak mein maujood rahein.",
             "Block office aapko PMAY-G portal (AwaasSoft) par Aadhaar, MGNREGA job card, bank khata aur "
             "Swachh Bharat Mission number se register karta hai.",
             "Adhikari aapke abhi ke ghar / zameen ki geo-tagged photo leta hai.",
             "Manzoori ke baad paisa kishton mein Aadhaar se jude bank khaate mein aata hai, har stage ki photo ke saath."],
        "source": "https://www.myscheme.gov.in/schemes/pmay-g",
    },
    "AAY": {
        EN: ["Get the Abua Awas form at your Block or District office (or a Panchayat camp).",
             "Attach copies of Aadhaar, bank passbook, MGNREGA job card, address proof and caste certificate.",
             "Submit the form at the Block / District office and keep the receipt.",
             "The block verifies your details; families are selected in phases (phase dates are not confirmed).",
             "Money comes in instalments into your bank account as construction moves ahead."],
        HI: ["Abua Awas ka form Block ya District office (ya Panchayat camp) se lein.",
             "Aadhaar, bank passbook, MGNREGA job card, pate ka saboot aur caste certificate ki copy lagaayein.",
             "Form Block / District office mein jama karein aur receipt rakhein.",
             "Block aapki jaankari jaanchta hai; chayan phases mein hota hai (phase ki tareekh pakki nahi).",
             "Kaam aage badhne par paisa kishton mein bank khaate mein aata hai."],
        "source": "https://www.myscheme.gov.in/schemes/aay",
    },
}

T: dict[str, dict[str, str]] = {
    "consent": {
        EN: "Namaste 🙏 I am GharSetu, your helper from land to a pucca home.\n"
            "I will keep your details only for your housing case. Nothing is submitted without your 'Yes'. "
            "(Demo: no government or bank system is contacted.)\n"
            "You can type 'delete my data' at any time and everything will be erased.\n"
            "Do you agree?",
        HI: "Namaste 🙏 Main GharSetu hoon — zameen se pakka ghar tak har kadam mein saath dene wala sahayak.\n"
            "Aapki jaankari sirf aapke ghar ke case ke liye rakhi jaayegi. Koi bhi aavedan aapki 'Haan' ke bina "
            "nahi hoga. (Demo: koi sarkari ya bank system se baat nahi hoti.)\n"
            "Kabhi bhi 'mera data mitao' likhein — sab kuch mita diya jaayega.\n"
            "Kya aap sahmati dete hain?"},
    "consent_yes": {EN: "Yes, I agree", HI: "Haan, sahmati"},
    "consent_no": {EN: "No", HI: "Nahi"},
    "consent_declined": {EN: "Okay. None of your details were kept. Type 'hello' whenever you want to start again.",
                         HI: "Theek hai. Aapki koi jaankari nahi rakhi gayi. Jab chahein 'namaste' likh kar dobara shuru karein."},
    "welcome": {EN: "Thank you! Let's plan your house together. You can type or send a voice note.",
                HI: "Dhanyavaad! Ab hum milkar aapke ghar ka plan banayenge. Likh kar ya bol kar (voice note) jawab dein."},
    "q_build_location": {EN: "Where do you want to build your house? (village or town, district, state)",
                         HI: "Ghar kahan banana chahte hain? (gaon ya shahar, zila, rajya)"},
    "q_state": {EN: "Which state is that in?", HI: "Yeh kis rajya mein hai?"},
    "q_household_income_month_inr": {EN: "What is your family's total income per month? (e.g. 12000)",
                                     HI: "Parivaar ki kul mahine ki aamdani kitni hai? (jaise 12000)"},
    "q_savings_inr": {EN: "How much money have you saved? (e.g. 40000, or 0)",
                      HI: "Aapki bachat kitni hai? (jaise 40000, ya 0)"},
    "q_investable_inr": {EN: "How much can you invest in the house in total, from your savings or other sources? "
                             "(e.g. 60000)",
                         HI: "Ghar mein kul kitna paisa laga sakte hain, bachat ya kahin aur se? (jaise 60000)"},
    "q_site_address": {EN: "What is the exact location of the plot? (village / town and district)",
                       HI: "Plot ki sahi jagah kya hai? (gaon / shahar aur zila)"},
    "q_pincode": {EN: "What is the PIN code there? (6 digits)", HI: "Wahan ka PIN code kya hai? (6 ank)"},
    "q_desired_floors": {EN: "How many floors do you want to build? (1, 2 or 3)",
                         HI: "Kitni manzil banana chahte hain? (1, 2 ya 3)"},
    "readback": {EN: "I noted: {parts} — is that right?", HI: "Maine likha: {parts} — sahi hai?"},
    "rb_household_income_month_inr": {EN: "{v} family income a month", HI: "{v} mahine ki parivaar ki aamdani"},
    "rb_savings_inr": {EN: "{v} savings", HI: "{v} bachat"},
    "rb_investable_inr": {EN: "{v} you can invest", HI: "{v} laga sakte hain"},
    "yes_right": {EN: "Yes, correct", HI: "Haan, sahi hai"},
    "no_wrong": {EN: "No, wrong", HI: "Nahi, galat"},
    "stored": {EN: "✅ Noted.", HI: "✅ Note kar liya."},
    "readback_no": {EN: "Okay, I did not save it. Please type the right amount again (e.g. 40000).",
                    HI: "Theek hai, kuch store nahi kiya. Sahi rakam dobara likhein (jaise 40000)."},
    "schemes_intro": {EN: "Based on what you told me, these government housing schemes may help you:",
                      HI: "Aapki jaankari ke hisaab se ye sarkari awas yojanayein madad kar sakti hain:"},
    "assist": {EN: "help of {v} ({label})", HI: "sahayata {v} ({label})"},
    "to_verify": {EN: "Still to be checked by the Gram Sabha / office: {items}",
                  HI: "Gram Sabha / office abhi jaanchega: {items}"},
    "authority": {EN: "The Gram Sabha / official verification is final — this is guidance, not approval.",
                  HI: "Gram Sabha / official verification final hai — yeh salaah hai, manzoori nahi."},
    "choose_scheme": {EN: "Which scheme would you like to try for? (A family can get only one housing scheme.)",
                      HI: "Kaunsi yojana ke liye koshish karna chahte hain? (Ek parivaar ko ek hi awas yojana milti hai.)"},
    "none_fit": {EN: "From what you told me, none of these schemes seems to fit. You can still get a cost estimate.",
                 HI: "Aapki jaankari se koi yojana fit nahi lag rahi. Phir bhi kharche ka andaaza le sakte hain."},
    "scheme_chosen": {EN: "✅ Okay, we will prepare for {s}.", HI: "✅ Theek hai, {s} ke liye taiyaari karenge."},
    "not_available": {EN: "{s} is not available for this case.", HI: "{s} is case ke liye uplabdh nahi hai."},
    "ask_docs": {EN: "📷 Now please send clear photos of: {docs}.\nI will read each one and check that the names match.",
                 HI: "📷 Ab in kagazon ki saaf photo bhejein: {docs}.\nMain har kagaz padh kar naam milaunga."},
    "caste_why": {EN: "({s} asks for a caste certificate.)", HI: "({s} mein caste certificate maanga jaata hai.)"},
    "doc_got": {EN: "✅ Got your {doc}", HI: "✅ {doc} mila"},
    "doc_name": {EN: ": name '{name}'", HI: ": naam '{name}'"},
    "doc_busy": {EN: "The photo-reading service is busy right now — nothing is wrong with your photo. "
                     "Please send the same photo again in 1–2 minutes.",
                 HI: "Abhi photo padhne wali seva vyast hai — aapki photo mein koi kami nahi. "
                     "1–2 minute baad wahi photo dobara bhejein."},
    "retake": {EN: "I could not read the photo clearly. Please take it again in good light, with the whole document flat.",
               HI: "Photo saaf nahi padh paaya. Kripya roshni mein, poora kagaz seedha rakh kar dobara photo bhejein."},
    "review_name": {
        EN: "Please check the full names on {doc} ('{other}') and Aadhaar ('{aadhaar}'). A short form or spelling variant may be involved. Send a clear document showing the same full name, or ask the JanAI Café to review both originals.",
        HI: "Apne {doc} ('{other}') aur Aadhaar ('{aadhaar}') par poora naam milayein. Naam chhota likha ho sakta hai ya spelling alag ho sakti hai. Ek hi poore naam wala saaf kagaz bhejein ya JanAI Café par dono kagaz dikhayein."},
    "fix_name": {EN: "❌ The name on your {doc} ('{other}') does not match your Aadhaar ('{aadhaar}').\n"
                     "👉 Please get the {doc} corrected (Panchayat / circle office or the office that issued it) "
                     "and send a photo of the corrected one.",
                 HI: "❌ Aapke {doc} par naam ('{other}') Aadhaar ('{aadhaar}') se mel nahi khaata.\n"
                     "👉 {doc} mein naam sudhaar karwaayein (Panchayat / circle office ya jisne banaya) aur sahi kagaz "
                     "ki photo bhejein."},
    "fix_owner": {EN: "❌ The land is recorded in the name of '{other}', not '{aadhaar}'.\n"
                      "👉 It must be in your name first (mutation / succession at the circle office). "
                      "Then send a photo of the updated land record.",
                  HI: "❌ Zameen '{other}' ke naam darj hai, '{aadhaar}' ke naam nahi.\n"
                      "👉 Pehle circle office mein mutation / varasat se zameen apne naam karwaayein, phir naye "
                      "kagaz ki photo bhejein."},
    "review_gate": {EN: "We need a document with the full matching name before we can continue.",
                    HI: "Aage badhne ke liye poore milte naam wala kagaz chahiye."},
    "gate": {EN: "⏸ We can't move to the next step until the corrected document is sent.",
             HI: "⏸ Sahi kagaz aane tak hum agle kadam par nahi badh sakte."},
    "verified": {EN: "✅ All your documents are read and the names match.",
                 HI: "✅ Saare kagaz padh liye, naam mel kha gaye."},
    "process_intro": {EN: "📝 How to apply for {s}:", HI: "📝 {s} ke liye aavedan kaise karein:"},
    "process_source": {EN: "Source: {u}", HI: "Source: {u}"},
    "process_ask": {EN: "Ask me any doubt about this process. When you are ready, I can also estimate the cost of "
                        "building your house.",
                    HI: "Is prakriya par koi bhi sawaal poochhein. Taiyaar hon to ghar banane ka kharcha bhi bata sakta hoon."},
    "btn_cost": {EN: "Estimate house cost", HI: "Ghar ka kharcha"},
    "btn_question": {EN: "I have a question", HI: "Sawaal hai"},
    "ask_question": {EN: "Sure — type your question.", HI: "Zaroor — apna sawaal likhein."},
    "offer_cost": {EN: "Would you like an approximate cost for building your house?",
                   HI: "Kya aap ghar banane ka andaazan kharcha jaanna chahte hain?"},
    "cost_title": {EN: "🧱 Approximate cost: *{total}* for {floors} floor(s) at {place} (PIN {pin}).",
                   HI: "🧱 Andaazan kharcha: *{total}* — {floors} manzil, {place} (PIN {pin})."},
    "cost_why": {EN: "Why this number (demo rates, not a quotation):", HI: "Yeh rakam kyun (demo rate, quotation nahi):"},
    "why_area": {EN: "• Size: {area} sq ft ({per} sq ft per floor — two rooms and a kitchen space)",
                 HI: "• Size: {area} sq ft (har manzil {per} sq ft — do kamre aur rasoi ki jagah)"},
    "why_rate": {EN: "• Base rate: ₹{rate} per sq ft for brick-and-cement work in rural Jharkhand",
                 HI: "• Base rate: ₹{rate} prati sq ft, rural Jharkhand mein eent-cement ka kaam"},
    "why_region": {EN: "• PIN {pin}: ×{f} — {why}", HI: "• PIN {pin}: ×{f} — {why}"},
    "why_floors": {EN: "• Extra floors: +{pct}% for columns, beams and the staircase",
                   HI: "• Upar ki manzil: +{pct}% column, beam aur seedhi ke liye"},
    "why_labour": {EN: "• About {pct}% of the cost is labour (~{days} worker-days at ₹{wage}/day)",
                   HI: "• Kharche ka lagbhag {pct}% mazdoori (~{days} din, ₹{wage}/din)"},
    "cost_stages": {EN: "By stage: {stages}", HI: "Stage-wise: {stages}"},
    "cost_funds": {EN: "Your money: {own} you can invest{assist} = {have}. {gap}",
                   HI: "Aapka paisa: {own} laga sakte hain{assist} = {have}. {gap}"},
    "cost_assist": {EN: " + {v} {s} help (if approved)", HI: " + {v} {s} sahayata (manzoori par)"},
    "cost_gap": {EN: "Short by about {v} — we can look at ways to close it.",
                 HI: "Lagbhag {v} kam — ise poora karne ke raaste dekh sakte hain."},
    "cost_ok": {EN: "That covers the estimate.", HI: "Itne mein andaaza poora ho jaata hai."},
    "cost_timing": {EN: "⏳ Timing: scheme money comes in instalments as the work moves, so from stage {st} you may be "
                        "short by up to {v} until the next instalment (assumption).",
                    HI: "⏳ Samay: yojana ka paisa kaam ke saath kishton mein aata hai, isliye stage {st} se agli kisht tak "
                        "{v} tak kam pad sakte hain (assumption)."},
    "appr_ask": {EN: "Shall I *{what}* for you? (case v{v})\nThis is simulated — no government portal or bank system is contacted.",
                 HI: "Kya main aapki taraf se *{what}*? (case v{v})\nYe simulated hai — koi sarkari portal ya bank system se baat nahi hogi."},
    "appr_typed": {EN: "To confirm, tap '{yes}' below or just type 'yes'.",
                   HI: "Pakka karne ke liye neeche '{yes}' dabayein ya sirf 'haan' likhein."},
    "appr_changed": {EN: "🔄 Your case has changed — please look at the new plan and say Yes again.",
                     HI: "🔄 Case badal gaya hai, naya plan dekh kar phir se Haan bolein."},
    "appr_not_now": {EN: "Not now", HI: "Abhi nahi"},
    "already_done": {EN: "This was already done — it will not be done twice. Type 'status' to see your card.",
                     HI: "Ye kaam pehle hi ho chuka hai — dobara nahi hoga. 'status' likh kar passport dekhein."},
    "rejected": {EN: "Okay, nothing was submitted. Type 'status' when you are ready.",
                 HI: "Theek hai, abhi kuch jama nahi kiya. Jab taiyaar hon, 'status' likhein."},
    "not_ready": {EN: "⏳ This cannot be done yet — first:", HI: "⏳ Abhi yeh nahi ho sakta — pehle ye kaam poora karna hai:"},
    "any_query": {EN: "Do you have any other question? Ask about the scheme, documents or the cost.",
                  HI: "Koi aur sawaal hai? Yojana, kagaz ya kharche ke baare mein poochhein."},
    "help": {EN: "I help with each step: scheme suggestions, documents, how to apply and the house cost. "
                 "Type 'status' to see your progress card.",
             HI: "Main har kadam mein madad karta hoon: yojana, kagaz, aavedan ka tareeka aur ghar ka kharcha. "
                 "'status' likh kar apna card dekhein."},
    "lang_set": {EN: "Okay, I will reply in English.", HI: "Theek hai, ab main Hindi mein jawab dunga."},
    "erase_ask": {EN: "Do you want GharSetu to permanently delete all your details, document photos and plan? "
                      "This cannot be undone.",
                  HI: "Kya aap chahte hain ki GharSetu aapki saari jaankari, kagaz ki photo aur plan hamesha ke liye "
                      "mita de? Yeh wapas nahi hoga."},
    "erase_yes": {EN: "Yes, delete everything", HI: "Haan, sab mitao"},
    "erase_no": {EN: "No, keep it", HI: "Nahi, rehne do"},
    "erase_kept": {EN: "Okay, nothing was deleted.", HI: "Theek hai, kuch nahi mitaya."},
    "erased": {EN: "✅ All your data has been deleted — details, documents, photos and plan. Reference: {ref}. "
                   "Only this reference is kept, as proof the request was done. Type 'hello' to start again.",
               HI: "✅ Aapka sara data mita diya gaya — jaankari, kagaz, photo aur plan. Reference: {ref}. "
                   "Sirf yeh reference rakha gaya hai. Dobara shuru karna ho to 'namaste' likhein."},
    "unknown_button": {EN: "🤔 That button no longer works. Please use the options below, or type 'status'.",
                       HI: "🤔 Ye button ab kaam nahi karta. Neeche diye vikalp se aage badhein, ya 'status' likhein."},
    "no_answer": {EN: "I did not find this in the official scheme texts I have.",
                  HI: "Is sawaal par official text mein seedhi jaankari nahi mili."},
    "pending_q": {EN: "Please answer this first:", HI: "Pehle iska jawab dein:"},
}


ACTION_ASK = {EN: {"submit_scheme_application": "submit the scheme application",
                  "share_readiness_pack": "send the readiness summary to the Bank / SHG",
                  "book_office_or_janai_cafe_slot": "book a Panchayat / JanAI Café slot"},
              HI: {"submit_scheme_application": "yojana ka aavedan jama karoon",
                  "share_readiness_pack": "Bank / SHG ko taiyaari summary bhejoon",
                  "book_office_or_janai_cafe_slot": "Panchayat / JanAI Café ka samay book karoon"}}
ACTION_YES = {EN: {"submit_scheme_application": "Yes, submit", "share_readiness_pack": "Yes, send",
                  "book_office_or_janai_cafe_slot": "Yes, book"},
              HI: {"submit_scheme_application": "Haan, jama karein", "share_readiness_pack": "Haan, bhejein",
                  "book_office_or_janai_cafe_slot": "Haan, book karein"}}
ACTION_DONE = {EN: {"submit_scheme_application": "Scheme application submitted", "share_readiness_pack": "Readiness summary sent",
                   "book_office_or_janai_cafe_slot": "Slot booked"},
               HI: {"submit_scheme_application": "Yojana ka aavedan jama ho gaya",
                   "share_readiness_pack": "Taiyaari summary bhej di gayi", "book_office_or_janai_cafe_slot": "Samay book ho gaya"}}
RECEIPT_NOTE = {EN: {"submit_scheme_application": "The real application happens only at the Panchayat / Block office or a JanAI Café.",
                    "share_readiness_pack": "This is a readiness summary, not a loan approval.",
                    "book_office_or_janai_cafe_slot": "The JanAI Café will confirm the real time by phone."},
                HI: {"submit_scheme_application": "Asli aavedan Panchayat / Block office ya JanAI Café par hi hoga.",
                    "share_readiness_pack": "Yeh taiyaari summary hai, loan approval nahi.",
                    "book_office_or_janai_cafe_slot": "Asli samay JanAI Café phone par pakka karega."}}


def lang_of(case) -> str:
    v = (case.facts_pending or {}).get("_lang")
    return v if v in LANGS else EN


def t(lang: str, key: str, **kw) -> str:
    row = T[key]
    return row.get(lang, row[EN]).format(**kw)


def doc_name(lang: str, doc: str) -> str:
    return DOC_NAMES[lang].get(doc, doc)


def money(v: int | None) -> str:
    return format_inr(v or 0)
