"""High precision bilingual FAQs. Leave personal and compound questions to the dialogue engine."""
import json
import re
import unicodedata
from pathlib import Path

from app.ai.faq_match import Matcher
from app.domain.catalog import CATALOG, mention
from app.domain.states import state_code

DATA = Path(__file__).resolve().parents[2] / "data"
QUESTIONS = json.loads((DATA / "scheme_questions.json").read_text(encoding="utf-8"))
FACTS = json.loads((DATA / "scheme_faq.json").read_text(encoding="utf-8"))


def normalize(q):
    q = unicodedata.normalize("NFC", q.casefold()).replace("’", "'").replace("don't", "do not")
    q = q.replace("ज़रूरी", "जरूरी").replace("दस्तावेज़", "दस्तावेज").replace("आधारकार्ड","आधार कार्ड")
    q = re.sub(r"[^a-z0-9ऀ-ॣ०-ॿ]+", " ", q).strip()
    return re.sub(r"^(please |please tell me |कृपया )| please$", "", q)


INDEX = {normalize(q): name for name, variants in QUESTIONS.items() for q in variants}
# Reworded questions, used only when no other answer is found: close in meaning to a listed one, in English, Hinglish or Hindi.
SIMILAR = Matcher(QUESTIONS, [d["name"] for d in CATALOG.values()] + [
    "pmay g", "pmay gramin", "pmay u", "pmay u 2 0", "blc", "janman", "pm janman", "basava vasathi", "basava",
    "abua", "abua awas", "aay", "indiramma", "life mission", "ramai", "banglar bari", "cmhap", "mmay g", "mmgay"])


def similar(question):
    """The listed topic a reworded question asks about, or None. Exact wordings go through intent()."""
    return None if len(mention(question)) > 1 else SIMILAR.match(question)


def intent(question):
    q = normalize(question)
    if q in INDEX:
        return INDEX[q]
    keys = mention(question)
    if len(keys) != 1:
        return None
    # Accept a named programme at the start, at the end, or in place of 'this scheme'.
    names = [CATALOG[keys[0]]["name"], keys[0] if not keys[0].startswith("S-") else ""]
    names += {"BLC":["PMAY-U 2.0","PMAY-U"], "S-KA":["Basava Vasathi"],
              "S-TS":["Indiramma"], "JANMAN":["PM JANMAN"]}.get(keys[0], [])
    for name in sorted(names, key=len, reverse=True):
        token = normalize(name)
        if not token or " "+token+" " not in " "+q+" ":
            continue
        left, right = (s.strip() for s in (" "+q+" ").split(" "+token+" ", 1))
        for replacement in ("", "this scheme", "this government scheme", "इस योजना"):
            hit = INDEX.get(" ".join(filter(None, (left, replacement, right))))
            if hit:
                return hit
        if not right:
            return INDEX.get(re.sub(r" (?:for|in|under|of)$", "", left))
    return None


def render(c, key, topic, en, question):
    d = CATALOG[key]
    facts = {**d.get("evidence", {}), **FACTS[key]}
    if key == "S-KL":
        for specific in ("documents", "apply", "list"):
            facts.pop(specific, None)  # SC-only material is not universal.
    lang = "en" if en else "hi"
    lines, refs, used = [d["name"]], [], []

    def say(a, b):
        lines.append(a if en else b)

    def include(t):
        p = facts.get(t)
        if not p:
            return False
        if p[lang] not in lines:
            lines.append(p[lang])
            used.append(t)
            for url in [p["source"], *p.get("references", [])]:
                refs.append(dict(title=d["name"], text=p[lang], source_url=url))
        return True

    def contact():
        if not include("helpline"):
            say("Contact " + d["office"] + ".", "संपर्क करें — " + facts["office"]["hi"] + "।")

    if d["state"] != "IN" and state_code(c.facts.state) not in (None, d["state"]):
        say("This programme is for " + d["region"] + ".", "यह योजना " + d["hindi"] + " की है।")
    if d["kind"] == "legacy":
        say("Historical record. New applications are unconfirmed.", "पुराना रिकॉर्ड है। नए आवेदन खुले होने की पुष्टि नहीं है।")

    if topic in ("about", "objective"):
        include("purpose") or include("objective")
        if topic == "about":
            include("target")
    elif topic == "coverage" and not include(topic):
        if d["state"] == "IN":
            say("A central programme for eligible " + d["kind"] + " areas across India. Local selection applies.",
                "यह पूरे भारत के पात्र " + ("शहरी" if key == "BLC" else "ग्रामीण") + " क्षेत्रों की केंद्रीय योजना है। चयन स्थानीय स्तर पर होता है।")
        else:
            say("This is a state programme for " + d["region"] + ", not a nationwide scheme.",
                "यह " + d["hindi"] + " की राज्य योजना है। यह पूरे देश में लागू नहीं है।")
    elif topic == "area":
        if key in ("S-MH", "S-GA", "S-TS"):
            say("Both rural and urban routes are described. Local conditions apply.", "ग्रामीण और शहरी दोनों क्षेत्रों का प्रावधान है। स्थानीय शर्तें लागू होंगी।")
            include({"S-MH":"income","S-GA":"apply","S-TS":"survey"}[key])
        elif d["kind"] in ("rural","urban") or key in ("JANMAN","S-MP","S-HR","S-CG","S-AP","S-MZ","S-HP","S-BR"):
            rural = d["kind"] != "urban"
            say("This entry covers rural households." if rural else "This entry covers urban households.",
                "यह प्रावधान ग्रामीण परिवारों के लिए है।" if rural else "यह प्रावधान शहरी परिवारों के लिए है।")
        else:
            say("Coverage of both rural and urban areas is unconfirmed.", "ग्रामीण और शहरी दोनों क्षेत्रों का कवरेज स्पष्ट नहीं है।")
        include("target")
    elif topic == "eligibility":
        if key == "S-KA":
            include("women")
        if key in ("PMAY-G","AAY") or "eligibility" not in facts:
            include("target")
        include("eligibility")
    elif topic == "income":
        if not include("income"):
            say("I have no verified minimum or maximum income figure for this programme.", "इस योजना की न्यूनतम या अधिकतम आय की पुष्टि नहीं है।")
            include("target")
        elif key not in ("JANMAN","S-TS","S-ML","S-KA"):
            say("No separate minimum is confirmed here.", "अलग न्यूनतम आय की पुष्टि नहीं है।")
    elif topic == "house":
        if not include("house"):
            if key not in ("BLC","JANMAN","S-KA","AAY","S-TS","S-MP","S-MH","S-TN","S-OD","S-UK","S-PB","S-BR","S-MN","S-NL","S-TR","S-GA"):
                say("I cannot confirm whether ownership by itself disqualifies you.", "सिर्फ घर के मालिक होने से अपात्रता की पुष्टि नहीं है।")
            include("eligibility") or include("target")
    elif topic == "prior":
        say("The relevant check is earlier housing support. A different welfare benefit alone does not establish ineligibility.",
            "यहाँ पहले मिली आवास सहायता की जाँच ज़रूरी है। किसी अन्य कल्याण लाभ से अपने आप अपात्रता साबित नहीं होती।")
        if not include("prior"):
            if key in ("AAY", "S-UK","S-BR"):
                include("eligibility") or include("target")
            else:
                say("I cannot confirm the repeat-benefit rule. Keep the earlier scheme name, year and sanction letter for review.",
                    "दोबारा लाभ का नियम स्पष्ट नहीं है। जाँच के लिए पुरानी योजना का नाम, वर्ष और मंज़ूरी पत्र रखें।")
    elif topic == "missing_docs":
        say("List the missing papers. Request duplicates from their issuers and confirm accepted alternatives before filing. Keep your receipt if you already applied.",
            "जो कागज़ नहीं हैं उनकी सूची बनाएँ। जारी करने वाले विभाग से दूसरी प्रति लें और जमा करने से पहले मान्य विकल्प जाँचें। पहले आवेदन किया है तो रसीद रखें।")
        include("documents")
    elif topic in ("aadhaar","income_proof","food_card") and not include(topic):
        if topic == "aadhaar" and key in ("PMAY-G","JANMAN","S-UK","AAY"):
            say("Aadhaar is listed. An exemption or substitute is not confirmed.", "सूची में आधार है। छूट या विकल्प की पुष्टि नहीं है।")
            include("documents")
        else:
            label = {"aadhaar":("Aadhaar","आधार"),"income_proof":("an income certificate","आय प्रमाणपत्र"),"food_card":("a ration card","राशन कार्ड")}[topic]
            say("I cannot confirm that " + label[0] + " is mandatory. A missing mention does not mean exemption.",
                label[1] + " अनिवार्य होने की पुष्टि नहीं है। सूची में ज़िक्र न होने का मतलब छूट नहीं है।")
            include("income" if topic=="income_proof" else "documents")
    elif topic == "fee" and not include(topic):
        say("No official application fee amount is confirmed here. Do not assume it is free. Check the published fee schedule and get an official receipt before paying.",
            "आवेदन शुल्क की आधिकारिक राशि स्पष्ट नहीं है। इसे मुफ्त न मानें। भुगतान से पहले शुल्क सूची देखें और सरकारी रसीद लें।")
    elif topic == "deadline" and not include(topic):
        say("No current closing date is verified. Check the dated intake notice for your district and phase before submitting.",
            "मौजूदा अंतिम तारीख की पुष्टि नहीं है। आवेदन से पहले अपने ज़िले और चरण की तारीख वाली सूचना देखें।")
    elif topic == "amount":
        if not include(topic):
            include("objective")
            if key not in ("PMAY-G","BLC","AAY","S-BR","S-UK","S-TN"):
                say("No fixed cash payout is confirmed here.", "निश्चित नकद भुगतान की पुष्टि नहीं है।")
    elif topic == "type" and not include(topic):
        include("objective")
        if d["kind"] not in ("title","plot") and key != "S-MZ":
            say("I cannot verify the repayment terms. Check the sanction letter before treating it as a grant.",
                "वापसी की शर्तें स्पष्ट नहीं हैं। अनुदान मानने से पहले मंज़ूरी पत्र देखें।")
    elif topic in ("payment","release","instalments"):
        if key in ("S-PB","S-HR","S-MP","S-MZ"):
            include("objective")
            say("This benefit is not a schedule of cash transfers.", "इस लाभ के लिए नकद किस्तों का कार्यक्रम लागू नहीं है।")
        elif topic == "release":
            if key != "PMAY-G":
                say("No fixed number of days after approval is confirmed.", "मंज़ूरी के बाद दिनों की निश्चित संख्या की पुष्टि नहीं है।")
            include("first_release") or include("payment") or include("instalments")
        elif not include(topic):
            if topic == "payment":
                say("Direct bank transfer is unconfirmed for this entry.", "सीधे बैंक भुगतान की पुष्टि नहीं है।")
            else:
                say("A fixed instalment count is unconfirmed. Check the stage schedule on your sanction letter.",
                    "किस्तों की संख्या स्पष्ट नहीं है। मंज़ूरी पत्र में चरणवार भुगतान देखें।")
    elif topic == "contact":
        contact()
    elif topic == "rejection":
        say("Get the written reason and appeal deadline. Correct any record error, attach proof and keep a dated acknowledgement of your objection.",
            "लिखित कारण और अपील की समय सीमा लें। रिकॉर्ड की गलती सुधारकर प्रमाण लगाएँ और आपत्ति की तारीख वाली रसीद रखें।")
        include("complaint") or contact()
    elif topic == "complaint" and not include(topic):
        say("I have no verified dedicated complaint channel. Request a grievance reference with your application ID, issue and dates. Keep a copy.",
            "अलग शिकायत चैनल की पुष्टि नहीं है। आवेदन आईडी, समस्या और तारीखें देकर शिकायत संख्या लें। प्रति सँभालें।")
        contact()
    elif not include(topic):
        if topic == "agency":
            say("I cannot verify the managing department. The listed service contact is below.", "संचालन विभाग की पुष्टि नहीं है। उपलब्ध सेवा संपर्क नीचे है।")
        elif topic == "documents":
            say("A complete document checklist is not verified. Obtain the current form’s attachment list before collecting certificates.",
                "पूरी दस्तावेज़ सूची की पुष्टि नहीं है। प्रमाणपत्र जुटाने से पहले मौजूदा फॉर्म की संलग्नक सूची लें।")
        elif topic == "tracking":
            say("No online tracker is verified. Use the receipt number to request the current stage and any pending verification.",
                "ऑनलाइन ट्रैकर की पुष्टि नहीं है। रसीद संख्या से मौजूदा चरण और बाकी जाँच का विवरण माँगें।")
        elif topic == "list":
            say("Request the latest published beneficiary list for your village or ward. Match your application number and check whether the list is provisional or final.",
                "गाँव या वार्ड की नवीनतम लाभार्थी सूची में आवेदन संख्या मिलाएँ। देखें कि सूची प्रारंभिक है या अंतिम।")
        elif topic in ("online","offline"):
            if topic == "online":
                say("I cannot confirm an online submission route.", "ऑनलाइन आवेदन जमा करने की पुष्टि नहीं है।")
            else:
                say("A separate offline submission counter is unconfirmed.", "अलग ऑफलाइन जमा केंद्र की पुष्टि नहीं है।")
            if include("apply"):
                return finish(lines, refs, used, question, topic)
        elif topic == "apply":
            say("The current form and submission route are unconfirmed. Request the current intake notice and keep the acknowledgement when you apply.",
                "मौजूदा फॉर्म और जमा प्रक्रिया की पुष्टि नहीं है। आवेदन की सूचना लें और जमा करने पर रसीद रखें।")
        contact()
    return finish(lines, refs, used, question, topic)


def finish(lines, refs, used, question, topic):
    return {"kind":"scheme_info", "draft_hi":"\n".join(dict.fromkeys(lines)), "question":question,
            "citations":refs, "evidence_topics":[topic, *[x for x in used if x != topic]]}
