"""Conversational detours. Retrieval can answer questions but cannot authorise an edit."""
import re
from app.ai import housing_qa as qa, scheme_search as search, scheme_faq
from app.domain.amounts import format_inr as money
from app.domain.catalog import CATALOG, CORE, NAMES, mention
from app.domain.cashflow import labour_saving
from app.domain.cost import building_quote, explain_quote
from app.domain.models import TaskStatus

LOCATION = re.compile(
    r"(?:(?:change|update|edit|replace|switch|move|correct|set)\s+(?:(?:the|my|house|home|building|construction|plot|of)\s+)*(?:location|address|village|state|site)(?: of (?:my |the )?(?:house|home))?"
    r"|(?:location|jagah|gaon|pata|address|जगह|लोकेशन|पता)\s*(?:badal\w*|badlo|change(?: kar\w*)?|बदल\S*)"
    r"|(?:i (?:now )?want to build (?:my |a )?(?:house |home )?in|move (?:my |the )?house to|my (?:new |correct )?(?:location|address) is))"
    r"\s*(?:(?:to|as|hai|please|karo|do|karna hai)\b)?[\s:,-]*(.*?)\s*[.?!]*$",re.I)
SWITCH = r"\b(?:switch|change|replace|choose|select|pick|opt for|go with|instead|prefer|want|badal\w*|badlo|chun\w*|hatao|lena hai|kar do|kardo|shift)\b|बदल|चुन"
SCHEME = r"scheme|yojna|yojana|योजना|subsidy|awas|आवास"
ASK = r"[?？]|^(?:how|what|which|why|where|when|can i|is my|do i|tell me|explain|and |what about|kya|kaise|kitn|mujhe bata|क्या|कैसे|कितन)|batao|kyu|kaise|samjha|बताओ|कैसे|मिलेगा"
READY = r"read[yi]ness|readines|ready(?! to invest)|passport score|why.*[0-9]+\s*%|taiyaari|taiyari|tayari|तैयारी|increase.*(?:score|percent)|100\s*%|improve.*score"
LABOUR = r"family labo[u]?r|own labo[u]?r|khud.*mazdoor|parivaar.*mazdoor|परिवार.*मजदूरी"
LOAN = r"\b(?:loan|emi|shg|repayment|sanctioned loan)\b|karz|लोन|कर्ज"
GAP = r"\bgap\b|shortfall|kami|paise kam|कमी"
COST = r"\bcost\b|estimate|base rate|construction rate|sq ft|kharcha|lagat|लागत|खर्च"
DOCS = r"mismatch|wrong name|names? (?:do not|don.t|not) match|my documents|missing papers|naam.*galat|नाम.*गलत"
LABELS = ("readiness","labour","loan","gap","cost","case_docs","location","budget","list","payment","apply",
          "documents","eligibility","amount","delay","income","size","unknown")


CURRENT = r"(?:what|which).*(?:scheme|yojana).*(?:am i on|selected|did i (?:choose|select)|current|using|have i)|(?:my|meri|current|selected) (?:current |selected )?(?:scheme|yojana|yojna)(?:\s*(?:kya|kaun|konsi|kaunsi|hai|name))*[?.! ]*$|मैंने कौन सी योजना"
SKIP = r"don.t want (?:a |any )?(?:scheme|yojana)|without (?:a |any )?scheme|no scheme|bina (?:yojna|yojana)|yojna nahi|scheme nahi|बिना योजना"
OVERVIEW = r"want to (?:know|learn)|more about|overview|tell me about|explain (?:the |this )?scheme|ke baare|के बारे|kya hai|क्या है"
HOW_EDIT = r"^(?:how (?:do i|can i|to)|what happens if i|what if i).*(?:change|switch|move|select|choose)|kaise (?:badl|badal|change)|(?:change|badal).*kaise"
SAVINGS = r"\b(?:my|meri|mera|mere) (?:total )?(?:savings?|income|investment|bachat|aamdani|salary|nivesh|contribution)|kitna invest|how much (?:can i invest|have i saved|did i save)|मेरी बचत|मेरी आय|कितना निवेश"
QUESTION = r"\bkitn[aiye]|kaha[n]? se|kidr|कितन|कहाँ|क्या|कैसे|kaunsa|kaunsi|konsi|kaun si|kahan|kyun|कब|कौन|kya kar|kaise|बताइए"
SHORT_FOLLOW = r"^(?:where|when|how|who|which|documents?|what papers|apply|eligibility|amount|benefits?|why|kahan|kab|kaise|कहाँ|कब|कैसे)[?!. ]*$"


def edit(text,c):
    q = (text or "").strip().lower()
    if not q or re.search(r"\b(?:don't|do not|don't want|never|without changing|what if|why|how much)\b|nahi badal",q):
        return None
    if re.search(r"^(can i|what if|what happens|kya).*?(?:no scheme|without (?:a |any )?scheme|bina yojana)",q):
        return None
    if re.search(HOW_EDIT+"|"+OVERVIEW,q) or re.search(r"what is|explain|will i get|if i|can i build without|does it",q):
        return None
    m = LOCATION.search(text)
    if m and (c.facts.build_location or re.search(r"change|badal|badlo|बदल",q)):
        return "place",m[1].strip()
    keys=mention(q)
    if not keys and re.search(r"\baay\b",q) and not re.search("income|seema|mahine|meri aay",q):
        keys=["AAY"]
    if re.search(r"no scheme|self[- ]fund|without (?:a |any )?scheme|bina (?:yojna|yojana)|बिना योजना",q):
        keys=["SELF"]
    if qa.is_question(text,c) and re.search(qa.COMPARE,q):
        return None
    if q in qa.CHANGE or (re.search(SWITCH,q) and (keys or re.search(SCHEME,q))):
        if re.search(r"eligib|benefit|how do i apply|what is|kitna|amount|documents|payment",q):
            return None
        if len(keys)>1 and re.search(r"\bse\b",q):
            dest=mention(re.split(r"\bse\b",q)[-1])
            return "switch",dest[0] if len(dest)==1 else None
        target = re.split(r"\b(?:to|instead of)\b",q)[-1]
        targets = mention(target) if "instead of" not in q else mention(q.split("instead of")[0])
        return "switch", (targets or keys or [None])[0]
    return None


def intercept(text,c):
    q=(text or "").lower().strip()
    if scheme_faq.intent(q):
        return True
    if c.facts_pending.get("_ask")=="build_location":
        from app.ai.estimate_input import plan_at_intake
        if plan_at_intake(q) and not mention(q) and not edit(text,c):
            return False
    if c.facts_pending.get("_stage")=="cost_asked" and c.facts_pending.get("_ask") in ("site_address","place_kind","pincode","desired_floors","floor_sqft"):
        from app.ai.estimate_input import extract
        if not mention(q) and extract(q,c.facts_pending["_ask"]) and not re.search(ASK+"|"+QUESTION+"|"+HOW_EDIT,q) and not edit(text,c):
            return False
    if c.facts_pending.get("_ask") in ("house_condition","rooms","prior_housing_benefit","land_acres_irrigated","land_acres_unirrigated") and not re.search(ASK+"|"+QUESTION,q):
        return False
    if search.constraints(q) and (c.scheme_choice or mention(q) or re.search(r"nahi|nhi|नहीं|without|rent|kiray",q)) and not re.search(r"^(change|switch|select|choose) ",q):
        return True
    if re.search(search.MISSED_SURVEY,q):
        return True
    if q in {"my status","mera status"}:
        return False
    if re.search(search.MORE,q) or re.search(search.STATUS,q) or re.fullmatch(r"(?:docs?|documents[?]|documents needed|eligibility|amount|apply|application process|how to apply|कागज़|पात्रता|आवेदन)[?.! ]*",q):
        return True
    if q.endswith("?") and qa.topics(q):
        return True
    if not q or q.rstrip(" ?") in {"mera status kya hai","what is my status"} or q in {"my status","mera status","status","what next?","what next","documents","house cost","my documents","ghar ka kharch"}:
        return False
    if edit(text,c) or qa.is_question(text,c):
        return True
    if re.search(r"\b(?:help me understand|i am confused|i have a doubt|not sure|want to know|walk me through|need to know|why this|samajh nahi|samjhao|kaun si|pata karna)\b",q):
        return True
    if re.search(ASK+"|"+QUESTION+"|"+CURRENT+"|"+HOW_EDIT+"|"+OVERVIEW,q) or re.search(READY+"|"+LABOUR,q):
        return True
    if c.scheme_choice and re.search(r"^(eligibility|how to apply|loan details|documents needed|amount|payment|kisht|paisa|benefits|explain|details of)",q):
        return True
    return bool(re.search(r"^(?:and |aur |phir |uska |iska |usme |वो |और )",q) or
                (c.scheme_choice and re.search(r"payment status|kisht kab|apply kaise|paisa kaha|documents required|eligibility criteria",q)))


def classify(q):
    if re.search(search.STATUS,q):
        return "readiness"
    if re.search(r"mere paas kya kami|kya (?:baaki|baki|missing)|what.*(?:still missing|left to do)|क्या बाकी|क्या कमी",q):
        return "readiness"
    if re.search(SAVINGS,q) and not re.search(r"eligib|limit|qualify|eligible|criteria|paatrata",q):
        return "budget"
    for name,pattern in (("readiness",READY),("labour",LABOUR),("case_docs",DOCS),
                         ("location",r"my (?:address|location|village)|meri location|mera gaon"),
                         ("gap",GAP),("loan",LOAN),("cost",COST)):
        if re.search(pattern,q):
            return name
    return None


def guidance(c,svc,topic,en,missing):
    def tr(a,b):
        return a if en else b
    p=svc.passport(c.id)
    f=c.facts
    est=svc.cost(c)
    plan=svc.cash(c)
    funds=svc.funding_state(c)
    gap=funds["pending_gap_inr"] if funds["pending_gap_inr"] is not None else funds["gap_inr"]
    if topic=="location":
        return tr("Current building location","Ghar ki jagah")+" — "+(f.build_location or "—")+tr(". Type ‘change location to village, district, state’ to update it.",". Badalne ke liye ‘change location to gaon, zila, rajya’ likhein.")
    if topic=="budget":
        values=[money(x) if x is not None else "—" for x in (f.household_income_month_inr,f.savings_inr,f.investable_inr)]
        return "\n".join(a+" · "+b for a,b in zip(tr(["Monthly income","Savings","Investment"],["Mahine ki aay","Bachat","Yogdaan"]),values))+tr("\nInvest less than your savings. Keep a reserve.","\nBachat se kam lagaayein. Kuch bachat rakhein.")
    if topic=="labour":
        note=tr("Family labour means doing part of the work yourselves. The demo assumes half the labour at each stage. Paid work still needs a local quote.","Parivaar har stage ki aadhi mazdoori khud kare, yeh demo ka andaaza hai. Baaki ka local bhaav lein.")
        if est:
            note+="\n"+tr("Estimated total saving ","Kul bachat ")+money(sum(labour_saving(s.cost_inr) for s in est.stages))
            opt=next((o for o in svc.funding_options(c.id) if o["key"]=="own_labour"),None)
            if opt:
                note+="\n"+tr("Remaining gap after family labour ","Mazdoori ke baad kami ")+money(opt["remaining_gap_inr"])
            elif gap is not None:
                note+="\n"+tr("Current gap ","Abhi kami ")+money(gap)
        return note
    if topic=="cost":
        if not est:
            return tr("Use House cost to enter the plot address, PIN, place type, built-up area per floor and floors. We multiply total built-up area by a state-adjusted rate and add 8% per extra floor. The PIN is for the address only. Land is excluded.","House cost mein jagah, PIN, gaon/kasba/shehar, area aur manzil dein. Kul area × rajya ki dar, phir har extra manzil par 8% jodte hain. PIN se rate nahi badalta. Zameen ki keemat alag hai.")
        if c.house_type=="g_plus" and f.place_kind and f.floor_sqft:
            q = building_quote(f,c.floors)
            return explain_quote(q,en) + ("\nThe PIN identifies the plot. Land cost and subsidies do not set the building rate." if en else "\nPIN sirf pata hai. Zameen aur subsidy se dar nahi badalti.")
        return tr("Previous demo estimate · ","Purana andaaza · ")+money(est.total_inr)+tr(". Use House cost to update it.",". House cost se dobara jaanchein.")
    if topic in {"gap","loan"}:
        if plan is None:
            return tr("First create a cost plan. A funding gap is the most money missing at any construction stage. Loan selection requires a separate sanction.","Pehle lagat nikalein. Kisi bhi stage par sabse badi kami funding gap hai. Loan ki alag manzoori chahiye.")
        lines=[tr("Funding gap ","Paise ki kami ")+money(gap or 0)]
        if funds["loan_inr"]:
            lines.append(tr("Simulated sanction","Demo manzoori") if funds["loan_sanctioned"] else tr("Pending. Bank/SHG must request the summary. Approve sharing on Family, then review at Bank.","Manzoori baaki. Bank se summary maangein, Family par share karne ki haan dein, phir Bank mein review karein."))
            lines.append(f"{money(plan.loan_inr)} · EMI {money(plan.loan_emi_inr)} × {plan.loan_months}")
        elif gap:
            lines.append(tr("Compare family labour, saving and an SHG request. A request needs bank approval.","Parivaar ki mazdoori, bachat aur SHG loan ki tulna karein. Bank ki manzoori zaroori hai."))
        return "\n".join(lines)
    lines=[tr("Housing readiness","Ghar ki taiyaari")+f" · {p.readiness_pct}%"]
    done=[x[1] for x in p.checks]
    if not done[0]:
        lines.append(tr("Add the land record for this plot or confirm land details.","Is plot ka zameen ka kagaz dein ya zameen ki jaankari poori karein."))
    if not done[3] and c.scheme_choice in CORE:
        lines.append(tr("Open My status and complete the pending scheme checks.","My status mein baaki yojana jaanch poori karein."))
    if not c.scheme_choice:
        lines.append(tr("Complete the budget and select a scheme or No scheme.","Budget bharein aur yojana ya Bina yojana chunein."))
    if missing:
        lines.append(tr("Missing documents","Baaki kagaz")+" — "+", ".join(missing))
    if svc.name_problems(c):
        lines.append(tr("Correct the mismatched name with the issuing office and resend the paper.","Galat naam daftar se sudharwa kar kagaz dobara bhejein."))
    if c.scheme_choice in CATALOG and c.scheme_choice not in CORE:
        d=CATALOG[c.scheme_choice]
        lines.append(d["name"]+tr(" needs external verification at "," ki jaanch yahan hogi — ")+d["office"]+tr(". The demo cannot complete that check.",". Demo mein yeh check poora nahi hota."))
    if not done[4] and topic!="case_docs":
        if not est:
            lines.append(tr("Get a house estimate, then check the stage-wise funding gap.","Lagat nikal kar har stage ki kami jaanchein."))
        elif funds["loan_inr"] and not funds["loan_sanctioned"]:
            lines.append(tr("Bank/SHG approval pending. Review the sharing request on Family.","Bank ki manzoori baaki hai. Family mein sharing request dekhein."))
        elif gap:
            lines.append(tr("Close the funding gap of ","Paise ki kami poori karein ")+money(gap)+tr(" using savings, family labour or approved funds."," bachat, mazdoori ya manzoor rakam se."))
        else:
            lines.append(tr("Review and confirm your funding plan.","Paise ka plan jaanchein."))
    if all(done):
        lines.append(tr("All five readiness checks are complete.","Paanch taiyaari check poore hain."))
    lines.append(tr("Readiness does not guarantee approval.","Taiyaari se manzoori ki guarantee nahi hai."))
    return "\n".join(lines)


def retrieve_exact(llm, raw, key, evidence, previous):
    if key == "S-KL" and not re.search(r"\bsc\b|scheduled caste|अनुसूचित जाति",raw):
        evidence={k:v for k,v in evidence.items() if k not in ("documents","apply","list")}
    if not evidence:
        return None
    try:
        match = llm.select_evidence(raw, previous, key, evidence)
        if match is not None:
            return match if match in evidence else None
    except Exception:
        pass
    return search.rank(raw,evidence,CATALOG[key]["name"])


def respond(c,svc,llm,q,en,missing):
    raw=q.lower().strip()
    previous=next((e.payload for e in svc.repo.events(c.id,12) if e.type=="CHAT_TOPIC" and e.payload.get("version")==c.version),{})
    ids=mention(raw)
    key=ids[0] if len(ids)==1 else c.scheme_choice
    faq = scheme_faq.intent(raw)
    if faq:
        if not ids and previous.get("scheme") in CATALOG:
            key = previous["scheme"]
        if key in CATALOG:
            info = scheme_faq.render(c, key, faq, en, q)
            used = info.pop("evidence_topics")
            seen = previous.get("seen", []) if key == previous.get("scheme") else []
            svc.log(c.id, "CHAT_TOPIC", {"topic":faq, "scheme":key, "version":c.version,
                                       "seen":list(dict.fromkeys(seen + used))})
            return info
        if c.scheme_choice != "SELF":
            return {"kind":"clarify", "draft_hi":("Which housing scheme do you mean? Please type its name."
                    if en else "किस आवास योजना के बारे में पूछ रहे हैं? उसका नाम लिखें।")}
    follow=re.search(r"^(and |aur |what about|how about|iska|uska|usme|what else|और |फिर )|\b(it|that one|this one|there|that scheme)\b",raw)
    explicit_current=re.search(CURRENT,raw) or re.search(r"my (?:selected )?scheme|selected scheme|meri yojana|मेरी योजना",raw)
    detail=bool(search.constraints(raw)) or any(re.search(pattern,raw) for pattern in search.DETAIL.values())
    if not ids and not explicit_current and previous.get("scheme") in CATALOG and (
            follow or detail or qa.topics(raw) or re.search(SHORT_FOLLOW,raw) or (not key and re.search(ASK,raw))):
        key=previous["scheme"]
    more=bool(re.search(search.MORE,raw))
    if more and previous.get("scheme") in CATALOG:
        key=previous["scheme"]
    if not ids and re.search(search.DETAIL["pvtg"],raw):
        key="JANMAN"
    topic=classify(raw)
    if re.search(r"what.*(?:next step|should i do next)|how.*(?:move forward|proceed)|ab kya kar|aage kya|अगला कदम",raw) and not ids and not detail and not qa.topics(raw):
        topic="readiness"
    topics=qa.topics(raw)
    if re.search(r"^(where|kahan|कहाँ)[?!. ]*$",raw):
        topics=["payment" if previous.get("topic") in ("amount","payment") else "apply"]
    if re.search(r"^(when|kab|कब)[?!. ]*$",raw):
        topics=["payment"]
    if re.search(r"^(?:why|kyun|क्यों)[?!. ]*$",raw) and previous.get("topic") in LABELS[:8]:
        topic=previous["topic"]
    def direct(a,b,tag="general"):
        svc.log(c.id,"CHAT_TOPIC",{"topic":tag,"scheme":c.scheme_choice,"version":c.version})
        return {"kind":"case_answer","draft_hi":a if en else b}
    if re.search(HOW_EDIT,raw):
        if re.search(r"location|address|jagah|gaon|site|plot|village",raw):
            return direct("Open the chat menu → Change location. Enter village or town, district and state. Confirm only after checking the preview. Recheck land papers, schemes and costs for the new site.",
                          "Menu → Change location mein gaon ya shehar, zila aur rajya likhein. Jagah jaanch kar pushti karein. Naye plot ke kagaz, yojana aur lagat phir jaanchein.")
        return direct("Use Change scheme or type ‘switch to’ and the scheme name. Check the new option before confirming. The old funding plan will need review.",
                      "Change scheme chunein ya ‘switch to’ ke baad yojana ka naam likhein. Pushti se pehle vikalp jaanchein. Paise ka plan phir dekhna hoga.")
    if re.search(SKIP,raw) and not ids and not re.search(qa.COMPARE,raw):
        return direct("You can plan without a scheme. Choose Change scheme → No scheme. The estimate will count ₹0 in grants. Compare your own contribution, family labour and the remaining gap before starting.",
                      "Bina yojana bhi plan bana sakte hain. Change scheme → No scheme chunein. Sarkari madad ₹0 maani jaayegi. Apna yogdaan, parivaar ki mazdoori aur baaki kami dekhein.")
    if re.search(CURRENT,raw) and not topics and not topic and not ids:
        name=NAMES.get(c.scheme_choice)
        return direct("Current choice · "+name+". Use Change scheme to explore alternatives." if name else "No selection yet. Complete your location and budget to see options.",
                      "Abhi chuna hai · "+name+". Doosre vikalp Change scheme mein dekhein." if name else "Abhi kuch nahi chuna. Pehle jagah aur budget bataayein.")
    if re.search(r"guaranteed|guarantee|pakka milega|पक्का मिलेगा",raw) and not topic:
        return direct("No. A recommendation or readiness score cannot guarantee payment. Check selection and sanction with the responsible office before counting the money.",
                      "Nahi. Sujhaav ya taiyaari score se paisa pakka nahi hota. Daftar se chayan aur manzoori ki pushti karein.")
    if re.search(r"(?:reduce|lower|cut|save on).*(?:budget|cost|expense)|(?:budget|kharcha|lagat).*kam|खर्च.*कम",raw):
        return direct("Compare a smaller floor area, phased work and local itemised quotes. Family labour can reduce paid work. Check the remaining gap at each stage before committing.",
                      "Kam area, charanon mein kaam aur alag-alag local quotation dekhein. Parivaar ki mazdoori se kharch kam ho sakta hai. Har charan ki kami pehle jaanchein.")
    grant_question=bool(re.search(LOAN,raw) and re.search(r"grant|subsidy|assistance|yojana|scheme|अनुदान",raw) and not re.search(r"emi|my loan",raw))
    if grant_question:
        topic=None
        topics=["amount","payment"]
    if re.search(OVERVIEW,raw) and not topic and not topics:
        topics=["fit","amount"]
    if re.search(r"why.*(?:recommend|suggest)|suit me|mere liye ky",raw) and not topic:
        topics=["fit","eligibility"]

    if re.search(qa.COMPARE,raw) or re.search(r"last date|deadline|closing date|अंतिम तिथि", raw):
        topics=[]
        topic=None
    elif not topic and not topics and follow and not ids and previous.get("topic") in LABELS[:8]:
        topic=previous["topic"]
    elif not topic and not topics and follow and ids and previous.get("topic") in LABELS[8:-1]:
        topics=[previous["topic"]]
    if key in CATALOG and (detail or more) and not re.search(qa.COMPARE,raw):
        if not topic or ids or more or topic=="case_docs":
            topic=None
            if more:
                available=list(CATALOG[key].get("evidence",{}))
                if key=="S-KL":
                    available=[item for item in available if item not in ("documents","apply","list")]
                if "amount" not in available:
                    available.append("amount")
                if "eligibility" not in available:
                    available.append("eligibility")
                seen=set(previous.get("seen",[]))
                remaining=[k for k in available if k not in seen and k!="deadline"]
                if not remaining:
                    return {"kind":"clarify","draft_hi":("All verified topics for this scheme have been shown. Ask about a specific rule or contact " if en else "Is yojana ke sabhi verified vishay dikha diye hain. Koi khaas sawaal poochhein ya sampark karein — ")+CATALOG[key]["office"]}
                topics=remaining[:1]
    comparing = re.search(qa.COMPARE+"|"+search.DETAIL["deadline"],raw)
    if key in CATALOG and not comparing and not more:
        focused = search.focused(raw,key,topics)
        if not ids and key=="S-TS" and previous.get("topic")=="mobile" and re.search(
                r"how .*check|how .*find|where .*check|check kaise|कैसे देख",raw):
            focused=["tracking"]
        if focused and topic not in ("readiness","labour","gap","case_docs"):
            topic, topics, detail = None, focused, True
        elif not topic and not detail and re.search(search.CONDITIONAL,raw) and set(topics) <= {"apply","eligibility","documents"}:
            # An application procedure cannot establish eligibility for a specific circumstance.
            evidence = CATALOG[key].get("evidence",{})
            eligible = {k:v for k,v in evidence.items() if k not in ("apply","amount","payment","documents")}
            hit = retrieve_exact(llm,raw,key,eligible,previous.get("topic",""))
            if not hit:
                svc.log(c.id,"CHAT_TOPIC",{"topic":"unverified","scheme":key,"version":c.version,"seen":previous.get("seen",[])})
                office = CATALOG[key]["office"]
                return {"kind":"scheme_info","draft_hi":CATALOG[key]["name"]+"\n"+(
                    f"I could not verify that exception. Ask {office} whether it affects eligibility before applying."
                    if en else f"इस खास स्थिति का नियम स्पष्ट नहीं मिला। आवेदन से पहले {office} से पात्रता की पुष्टि करें।")}
            topics=[hit]
    if not topic and not topics and not detail and not re.search(qa.COMPARE+"|deadline|last date|closing date|अंतिम तिथि",raw):
        available=CATALOG.get(key,{}).get("evidence",{})
        hit=retrieve_exact(llm,raw,key,available,previous.get("topic","")) if available else None
        reworded=None if hit else scheme_faq.similar(raw)
        if hit:
            topics=[hit]
        elif reworded and key in CATALOG:
            # Not found in the evidence: a reworded form of one of the listed questions.
            info = scheme_faq.render(c, key, reworded, en, q)
            used = info.pop("evidence_topics")
            svc.log(c.id, "CHAT_TOPIC", {"topic":reworded, "scheme":key, "version":c.version,
                                       "seen":list(dict.fromkeys((previous.get("seen", []) if key == previous.get("scheme") else []) + used))})
            return info
        elif available and not re.search(OVERVIEW, raw):
            svc.log(c.id,"CHAT_TOPIC",{"topic":"unverified","scheme":key,"version":c.version,
                                       "seen":previous.get("seen",[]) if previous.get("scheme")==key else []})
            return {"kind":"clarify","draft_hi":(
                "I couldn't verify that detail for " + CATALOG[key]["name"] + ". Try asking about " +
                ", ".join(t.replace("_"," ") for t in list(available)[:3]) + "." if en else
                CATALOG[key]["name"] + " में इस बात की पुष्टि नहीं मिली। आप पात्रता या सहायता के बारे में पूछ सकते हैं।")}
        labels=LABELS[:-1]+tuple(k for k in available if k not in LABELS)+("unknown",)
        resolve=None if hit or available else getattr(llm,"resolve_topic",None)
        if resolve:
            try:
                match=resolve(q,previous.get("topic",""),key,labels)
                if match in labels and match!="unknown":
                    if match in LABELS[:8]:
                        topic=match
                    else:
                        topics=[match]
            except Exception:
                pass  # Local retrieval remains available.
    if topic:
        key=c.scheme_choice
        info={"kind":"case_answer","draft_hi":guidance(c,svc,topic,en,missing)}
        if topic=="readiness" and re.search(r"(?:and|aur|और).*(?:how much money|amount|subsidy|kitna paisa|grant|कितना पैसा)",raw) and key in CATALOG:
            extra=qa.answer(c,q,en,scope=key,requested_topics=["amount"])
            info["draft_hi"]+="\n\n"+extra["draft_hi"]
            info["citations"]=extra.get("citations",[])
    else:
        info=qa.answer(c,q,en,scope=key,requested_topics=topics)
        if grant_question:
            info["draft_hi"]+=("\nGharSetu keeps scheme assistance separate from a repayable SHG loan. Choosing a scheme does not create a loan. Confirm the exact terms with the office." if en else "\nYojana ki madad aur chukane wala SHG loan alag hain. Yojana chunne se loan nahi liya jaata. Shartein daftar se jaanchein.")
        if not topics and not detail and not info.get("citations") and not re.search(qa.COMPARE+"|deadline|last date|अंतिम तिथि",raw):
            info={"kind":"clarify","draft_hi":("I couldn't verify that point. Do you mean eligibility, payment timing, documents or the next step in your plan?" if en else "Is baat ki pushti nahi hui. Aap paatrata, kisht, kagaz ya apna agla kadam poochh rahe hain?")}
        if not ids and key not in CATALOG and not re.search(SCHEME+"|pmay|"+qa.COMPARE,raw) and not topics:
            info={"kind":"clarify","draft_hi":"I can help with readiness, documents, schemes, costs and loans. Which part should we look at?" if en else "Taiyaari, kagaz, yojana, lagat ya loan mein kis baat par madad chahiye?"}
    if info.get("kind")=="clarify":
        # Not answered above: a reworded form of one of the listed questions, for the scheme in context.
        reworded=scheme_faq.similar(raw)
        talked=next((e.payload["scheme"] for e in svc.repo.events(c.id,200) if e.type=="CHAT_TOPIC"
                     and e.payload.get("version")==c.version and e.payload.get("scheme") in CATALOG),None)
        scheme=key if key in CATALOG else ids[0] if len(ids)==1 else talked
        if reworded and scheme in CATALOG:
            info=scheme_faq.render(c, scheme, reworded, en, q)
            used=info.pop("evidence_topics")
            seen=previous.get("seen",[]) if scheme==previous.get("scheme") else []
            svc.log(c.id,"CHAT_TOPIC",{"topic":reworded,"scheme":scheme,"version":c.version,"seen":list(dict.fromkeys(seen+used))})
            return info
    used=info.pop("evidence_topics",[])
    seen=previous.get("seen",[]) if key==previous.get("scheme") else []
    svc.log(c.id,"CHAT_TOPIC",{"topic":topic or (used or topics or ["general"])[0],"scheme":key,"version":c.version,
                                "seen":list(dict.fromkeys(seen+used))})
    return info
