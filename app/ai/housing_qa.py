"""Retrieve scheme-specific evidence first. Render only source-backed passages."""
import re
from app.domain.catalog import CATALOG, mention
from app.domain.states import state_code
from app.ai import rag, scheme_search as search, scheme_faq

CHANGE = {"change scheme","switch scheme","yojana badlo","yojna badlo","योजना बदलें"}
TOPICS = {
    "income":r"income (?:limit|cap|threshold)|salary limit|aay seema|आय सीमा",
    "size":r"how many rooms|kitne kamre|कितने कमरे|floor area|house size",
    "delay":r"delay|\blate\b|stuck|pending payment|not received|nahi (?:aayi|mili)|ruk gay|देरी|किस्त नहीं",
    "list":r"\blist\b|rejected|rejection|appeal|complain|grievance|excluded from|not included|suchi|shikayat|सूची|शिकायत|नाम नहीं",
    "documents":r"document|paper|proof|certificate|kagaz|kaagaz|dastave|दस्तावेज|कागज",
    "apply":r"apply|application|where do i go|visit|contact|register|office|where to go|kahan ja|aavedan|avedan|आवेदन|दफ्तर|कहाँ जाना",
    "amount":r"how much|money|grant|benefit|assistance|subsidy|amount|paisa|paise|kitn[aiye]|rakam|राशि|पैस|कितन|लाभ",
    "payment":r"where .*?(get|from|receive)|where does it come|who (?:will |actually )?(?:send|credit|release|provide|transfer|fund|pay)s?\b|which (?:department|ministry|office) (?:pays|sends|releases)|kaun (?:bhej|dega|deta)|कौन (?:भेज|देगा|देता)|transfer|credited|कहां मिलेगा|who pays|disburs|payment|bank|instal+ment|dbt|kisht|kist|kaha[n]? se|kaise mile|किस्त|खात|कहाँ से|कहां से|कैसे मिले",
    "eligibility":r"why.*(?:suggest|recommend|this scheme|this yojana)|suit me|right for me|mere liye|eligible|eligibility|qualify|criteria|who can|exclusion|kaun|patrata|paatrata|पात्र|योग्य|कौन",
}
COMPARE = r"compare|comparison|difference|versus|\bvs\b|farq|antar|तुलना|अंतर"
ASK = r"[?？]|^(how|when|where|what|can i|why|which|who|is there|tell me|kya|kaise|kab|kitn.|कब|कैसे|क्या|कितन)|batao|chahiye|milega|milenge|मिलेग"
COST = r"construction cost|house cost|build cost|ghar ka kharch|निर्माण खर्च|estimate my"


def topics(q):
    q=q.lower()
    explicit_money=r"how much|amount|money|cash|kitna paisa|kitne paise|rakam|राशि|कितना पैसा"
    requested = [key for key, pattern in TOPICS.items() if re.search(pattern, q)]
    if re.search(r"paatr|patr ho|eligible|hakdar|haqdaar|योग्यता|शर्त|can we avail|do we qualify|who qualifies",q):
        requested.append("eligibility")
    if re.search(r"बैंक|भुगतान|पैसे कहाँ|paise kahan|where will .*receive",q):
        requested.append("payment")
    if re.search(r"gov(?:ernment|t)\.? (?:job|employee)|pucca (?:house|home)|sarkari naukri|सरकारी नौकरी|पक्का घर|can (?:my family|we|i) (?:qualify|avail|get a house)|patra hu|पात्रता",q):
        requested.append("eligibility")
    if re.search(r"\bdocs?\b|aadhaar|passbook|दस्तावेज़|कागज़|kya chahiye",q):
        requested.append("documents")
    if re.search(r"form (?:kaise|kahan)|kahan apply|आवेदन|फॉर्म|how (?:can|do) (?:we|i) (?:enrol|sign up)",q):
        requested.append("apply")
    if re.search(r"plot size|carpet area|square (?:met|yard)|कितने कमरे|कितनी जगह|kitne room",q):
        requested.append("size")
    if re.search(r"how many|kitni (?:kist|kisht)|कितनी किस्त",q) and not re.search(explicit_money,q):
        requested=[t for t in requested if t!="amount"]
    if any(t in requested for t in ("eligibility","documents","apply","list")) and not re.search(explicit_money,q):
        requested=[t for t in requested if t!="amount"]
    if "documents" in requested and not re.search(r"payment|credited|instal|kisht|भुगतान",q):
        requested=[t for t in requested if t!="payment"]
    if "eligibility" in requested and not re.search(r"waiting list|missing|beneficiary list|appeal|शिकायत",q):
        requested=[t for t in requested if t!="list"]
    if "documents" in requested and not re.search(r"eligib|qualif|पात्र|patrat|kaun apply",q):
        requested=[t for t in requested if t!="eligibility"]
    if "apply" in requested and "documents" in requested:
        requested.remove("apply")
        requested.insert(0,"apply")
    requested=list(dict.fromkeys(requested))
    if "amount" in requested and ("size" in requested or "income" in requested):
        requested.remove("amount")
    return requested


def is_question(text, case):
    q = (text or "").lower().strip()
    if not q or re.search(COST,q) or q.rstrip(" ?") in {"what next","my status","what is my status","ab kya","what is next"}:
        return False
    if q in CHANGE or re.search(COMPARE,q):
        return True
    context = case.scheme_choice or mention(q) or re.search(r"yojana|yojna|scheme|pmay|योजना|beneficiar",q)
    if context and topics(q) and not any(ch.isdigit() for ch in q) and q not in {"documents","my documents","bank","paper"}:
        if re.search(r"kab|kaise|kaha|kya|नहीं|कब|कहाँ|कैसे|payment status|beneficiary list|apply online|documents needed",q):
            return True
    return bool(context and (re.search(ASK,q) or re.search(r"beneficiary list|documents required|amount of|income limit|eligibility criteria|kisht kab",q)))


def answer(c, question, english, *, scope=None, requested_topics=None):
    q = question.strip().lower()
    ids = mention(q)
    compare = re.search(COMPARE,q)
    if not ids and re.search(r"\bpmay\b",q):
        ids = ["BLC" if c.scheme_choice == "BLC" else "PMAY-G"]
    if compare and len(ids) < 2:
        local = "AAY" if state_code(c.facts.state) == "JH" else "S-" + str(state_code(c.facts.state))
        for k in (c.scheme_choice,"PMAY-G",local):
            if k in CATALOG and k not in ids and len(ids)<2:
                ids.append(k)
    if not ids and scope in CATALOG:
        ids=[scope]
    if not ids and c.scheme_choice in CATALOG:
        ids = [c.scheme_choice]
    if not ids and c.scheme_choice=="SELF":
        return {"kind":"scheme_info","draft_hi":"No scheme selected. Your budget includes ₹0 grant. Type change scheme to explore options." if english else "Bina yojana budget mein ₹0 madad hai. Vikalp dekhne ke liye yojana badlo likhein.","citations":[]}
    if not ids:
        return {"kind":"scheme_info", "draft_hi":"Which scheme do you mean? Please use its name." if english else "Kaunsi yojana? Kripya naam likhein.", "citations":[]}
    faq = scheme_faq.intent(q)
    if faq and len(ids) == 1 and not compare:
        return scheme_faq.render(c, ids[0], faq, english, question)
    parts, citations, used = [], [], []
    for key in ids[:2]:
        d = CATALOG[key]
        lang = "en" if english else "hi"
        passages = dict(d.get("evidence",{}))
        if key=="S-KL" and not re.search(r"\bsc\b|scheduled caste|अनुसूचित जाति",q):
            # A category-specific checklist must not become a universal requirement.
            for restricted in ("documents","apply","list"):
                passages.pop(restricted,None)
        passages.setdefault("amount",dict(en=d["benefit"],hi=d["hiBenefit"],source=d["source"]))
        passages["fit"] = dict(en=d["fit"],hi=d["hi"],source=d["source"])
        if "eligibility" not in passages:
            passages["eligibility"] = passages["fit"]
        requested = ["fit","amount"] if compare else list(requested_topics or topics(q))
        if re.search(r"last date|deadline|closing date|अंतिम तिथि|aakhri tarikh",q):
            requested=["deadline"]
        if "eligibility" in requested and "amount" in requested and re.search("income|salary|आय",q):
            requested.remove("amount")
        if "income" in requested and "income" not in passages and key in {"BLC","S-UK","S-GJ"}:
            passages["income"]=passages["fit"]
        if not compare:
            details=[t for t,pattern in search.DETAIL.items() if re.search(pattern,q)]
            if "first_release" in details and "first_release" not in passages:
                details.remove("first_release")
            if "instalments" not in passages or "delay" in requested or "first_release" in details:
                details=[t for t in details if t!="instalments"]
            if "documents" in requested:
                details=[t for t in details if t!="wages"]
            if "survey" in details and "survey" not in passages and "list" in requested:
                details.remove("survey")
            if details and "deadline" not in requested:
                keep={"documents","apply"}
                if re.search(r"and |aur |और ",q):
                    keep.update(("eligibility","payment","amount"))
                requested=details+[t for t in requested if t in keep and t not in details]
            if "amount" in requested and "payment" not in requested and re.search(r"where|how .*receive|kahan|कहाँ",q):
                requested.append("payment")
            if not requested:
                hit=search.rank(q,passages,d["name"])
                if hit:
                    requested=[hit]
        if not requested and re.search(r"^(what is this scheme|what is pmay|what is abua)|kya hai$|क्या है$|overview",q):
            requested = ["fit","amount"]
        if not compare and "deadline" not in requested:
            requested = search.focused(q, key, requested) or requested
        # When there is no category-specific rule, still give the known criteria.
        if "women" in requested and "women" not in passages and "eligibility" in d.get("evidence", {}):
            requested = [*requested, "eligibility"]
        found = []
        for topic in requested:
            if topic in passages and passages[topic] not in found:
                found.append(passages[topic])
                used.append(topic)
        # For open questions require lexical evidence beyond the scheme name.
        if not requested and english:
            tokens = set(re.findall(r"[a-z]{4,}",q)) - set("what where does this pmay under scheme yojana about when will have from with that name tell more eligibility abua awas housing".split())
            scored = []
            for p in rag.load_corpus():
                if p["scheme"] != key or "older 13" in p["text"]:
                    continue
                score = len(tokens & set(re.findall(r"[a-z]{4,}",p["text"].lower())))
                if score >= 2:
                    scored.append((score,p))
            if scored:
                p = max(scored,key=lambda x:x[0])[1]
                found.append(dict(en=p["text"],hi=p["text"],source=p["source_url"]))
        lines = [d["name"]]
        if d["state"]!="IN" and state_code(c.facts.state) not in (None,d["state"]):
            lines.append(("Different state: " if english else "Doosra rajya: ")+d["region"])
        if d["kind"]=="legacy":
            lines.append("Historical listing. Confirm intake." if english else "Purani listing. Abhi jaanchein.")
        if compare:
            from app.domain.rules.engine import screen_all
            for result in screen_all(c.facts):
                if result.scheme==key and result.hits:
                    lines.extend(h.text_en if english else h.text_hi for h in result.hits[:2])
        for p in found:
            lines.append(p[lang])
            for ref in p.get("references", []):
                citations.append({"title":d["name"],"text":p[lang],"source_url":ref})
            citations.append({"title":d["name"],"text":p[lang],"source_url":p["source"]})
        unknown_amount = "amount" in requested and "amount" not in d.get("evidence",{}) and not compare
        if unknown_amount:
            lines.append("No verified cash amount for this case." if english else "Is case ki nakad rakam ki pushti nahi hai.")
        missing = [t for t in requested if t not in passages]
        unresolved = {
            "missed_survey": ("a correction procedure for a missed survey", "सर्वे छूटने पर सुधार कैसे होगा"),
            "disability": ("a disability-related exception or preference", "दिव्यांगता के लिए क्या छूट है"),
            "prior": ("the effect of an earlier housing benefit", "पहले मिली सहायता का क्या असर है"),
            "residence": ("a minimum period of residence", "कितने साल का निवास चाहिए"),
            "multistorey": ("the rules for multiple floors", "कई मंज़िल बनाने का क्या नियम है"),
            "death": ("the succession procedure", "उत्तराधिकारी के लिए क्या प्रक्रिया है"),
            "sanction_copy": ("how to obtain the sanction letter", "मंज़ूरी पत्र कैसे मिलेगा"),
            "registration": ("the registration details required", "पंजीकरण में क्या जानकारी देनी है"),
            "mobile": ("whether a personal mobile number is required", "क्या अपना मोबाइल नंबर ज़रूरी है"),
            "renter": ("whether tenants qualify", "क्या किराएदार पात्र हैं"),
            "letting": ("whether you may rent out the completed home", "क्या बना हुआ घर किराए पर दे सकते हैं"),
            "tracking": ("how to track an application", "आवेदन की स्थिति कैसे देखें"),
            "landless": ("whether a family without land can get a site", "क्या बिना ज़मीन वाले परिवार को प्लॉट मिलेगा"),
            "food_card": ("whether another document can replace the food card", "क्या राशन कार्ड की जगह दूसरा प्रमाण चलेगा"),
            "women": ("which rules apply to single applicants", "अकेले आवेदक के लिए क्या नियम हैं"),
            "helpline": ("the current helpline number", "सही हेल्पलाइन नंबर"),
        }
        for t in missing:
            if t == "women":
                lines.append("I could not verify a separate eligibility rule for this family situation." if english
                             else "इस पारिवारिक स्थिति के लिए अलग पात्रता नियम की पुष्टि नहीं मिली।")
                continue
            if t in unresolved:
                en_point, hi_point = unresolved[t]
                lines.append(f"I could not verify {en_point}. Please confirm this with {d['office']}." if english
                             else f"इसकी पुष्टि नहीं मिली। {d['office']} से पूछें कि {hi_point}।")
        missing = [t for t in missing if t not in unresolved]
        if (not found and not requested) or unknown_amount or missing:
            if missing and missing[0] in search.DETAIL:
                lines.append(("No verified rule here for " if english else "Is vishay ka niyam verify nahi hua — ")+missing[0].replace("_"," ")+".")
            prompts = {
                "documents": ("Ask for the current document checklist and accepted alternatives.", "Kagazon ki nayi list aur maanya vikalp poochhein."),
                "apply": ("Ask whether applications are open and where to submit the form.", "Aavedan khule hain ya nahi aur form kahan dena hai, poochhein."),
                "payment": ("Ask for the approved amount, payment method and stage schedule.", "Manzoor rakam, bhugtaan ka tareeka aur kishton ka samay poochhein."),
                "delay": ("Ask which verification or payment step is pending. Keep the reference number.", "Kaunsi jaanch ya kisht baaki hai, poochhein. Reference number rakhein."),
                "list": ("Request a list check and ask how to file an objection.", "Suchi jaanchne aur aapatti darj karne ka tareeka poochhein."),
                "deadline": ("Check the latest dated notice before applying.", "Aavedan se pehle sabse naya notice dekhein."),
                "size": ("Ask for the minimum built-up area and any plot-size condition.", "Ghar ke area aur plot ki shart poochhein."),
                "income": ("Confirm the income limit and whether it applies per person or household.", "Aay seema vyakti ki hai ya poore parivaar ki, jaanchein."),
            }
            lines.append(("I cannot confirm all these details. Check with " if english else "Saari jaankari verify nahi hui. Yahan poochhein — ")+d["office"]+".")
            lines.extend(prompts[t][0 if english else 1] for t in missing if t in prompts)
        if ("amount" in requested and "₹" in passages["amount"][lang]) or compare:
            lines.append("Check eligibility and current sanction before budgeting." if english else "Budget se pehle eligibility aur manzoori jaanchein.")
        parts.append("\n".join(lines))
    return {"kind":"scheme_info","draft_hi":"\n\n".join(parts),"citations":citations,"question":question,"evidence_topics":used}
