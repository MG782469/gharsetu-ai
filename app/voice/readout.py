"""Speak a single meaningful turn, without links or trailing generic prompts."""
import re

VOICE_PROMPTS = {
    "silent": "मुझे आपकी आवाज़ नहीं सुनाई दी। माइक के पास फिर से बोलिए, या संदेश लिखकर भेजिए।",
    "too_short": "रिकॉर्डिंग बहुत छोटी थी। माइक दबाकर रखिए और पूरी बात बोलिए।",
    "too_long": "कृपया तीस सेकंड से छोटा संदेश भेजिए। एक बार में एक बात बोलिए।",
    "unsupported": "रिकॉर्डिंग खुल नहीं पाई। फिर से रिकॉर्ड कीजिए या लिखकर भेजिए।",
    "mock": "अभी आवाज़ की सुविधा बंद है। कृपया लिखकर भेजिए।",
    "filter": "शोर कम करने की सुविधा अभी उपलब्ध नहीं है। इसे बंद करके फिर से बोलिए।",
    "service": "अभी आवाज़ पहचानने में दिक्कत आ रही है। थोड़ी देर बाद फिर बोलिए या लिखकर भेजिए।",
}

QUESTIONS = {
    "land_acres_irrigated": "आपके पास कितने एकड़ सिंचित ज़मीन है? नहीं है तो शून्य बताइए।",
    "land_acres_unirrigated": "आपके पास कितने एकड़ असिंचित ज़मीन है? नहीं है तो शून्य बताइए।",
    "house_condition": "अभी आप कैसे घर में रहते हैं? घर कच्चा है, छत पक्की है या दीवारें पक्की हैं?",
    "rooms": "अभी आपके घर में कितने कमरे हैं?",
    "has_motor_vehicle": "क्या परिवार के पास मोटर से चलने वाली तीन या चार पहियों की गाड़ी है?",
    "has_mech_farm_equipment": "क्या परिवार के पास तीन या चार पहियों वाली खेती की मशीन है?",
    "kcc_limit_inr": "क्या आपके किसान क्रेडिट कार्ड की सीमा कम से कम पचास हज़ार रुपये है?",
    "govt_employee_in_family": "क्या परिवार में कोई सरकारी नौकरी करता है?",
    "govt_registered_nonfarm_enterprise": "क्या परिवार का खेती के अलावा कोई सरकारी तौर पर पंजीकृत कारोबार है?",
    "max_member_income_month_inr": "क्या परिवार में कोई एक व्यक्ति महीने में पंद्रह हज़ार रुपये से ज़्यादा कमाता है?",
    "pays_income_tax": "क्या परिवार में कोई आयकर देता है?",
    "pays_professional_tax": "क्या परिवार में कोई पेशा कर देता है?",
    "prior_housing_benefit": "क्या परिवार को घर के लिए पहले सरकारी सहायता मिली है?",
    "build_location": "घर कहाँ बनाना चाहते हैं? गाँव या शहर, ज़िला और राज्य बताइए।",
    "state": "आपका राज्य कौन सा है?",
    "household_income_month_inr": "पूरे परिवार की महीने की कमाई कितनी है?",
    "savings_inr": "आपकी कुल बचत कितनी है?",
    "investable_inr": "बचत में से घर के लिए कितने रुपये लगा सकते हैं? कुल बचत से कम रकम बताइए।",
    "site_address": "प्लॉट किस गाँव या शहर में है? ज़िला भी बताइए।",
    "pincode": "वहाँ का छह अंकों वाला पिन कोड बताइए।",
    "place_kind": "प्लॉट गाँव, कस्बे या शहर में है?",
    "floor_sqft": "हर मंज़िल पर कितने वर्ग फुट बनेंगे? दीवारें जोड़ें, खुली जगह नहीं।",
    "desired_floors": "नीचे की मंज़िल मिलाकर कुल कितनी मंज़िलें बनेंगी?",
}


def spoken_card(r, hi):
    d = r.get("data") or {}
    kind = r.get("kind")
    if hi and kind in {"voice_failed", "voice_off"}:
        reason = "mock" if kind == "voice_off" else d.get("voice_reason")
        return VOICE_PROMPTS.get(reason, VOICE_PROMPTS["service"])
    if hi and kind == "question" and not d.get("text_hint") and d.get("field") in QUESTIONS:
        return QUESTIONS[d["field"]]
    if kind == "cost" and "low_inr" in d:
        total, low, high, gap = (d[k] for k in ("total_inr","low_inr","high_inr","gap_inr"))
        if hi:
            line = f"घर की अनुमानित लागत {total} रुपये है। खर्च {low} से {high} रुपये के बीच हो सकता है।"
            if gap:
                line += f" इस अनुमान में {gap} रुपये और चाहिए।"
            return line+" सरकारी मदद मंज़ूरी पर निर्भर है। स्थानीय भाव ज़रूर लें।"
        line = f"Estimated building cost is {total} rupees. The range is {low} to {high} rupees."
        if gap:
            line += f" The estimated budget gap is {gap} rupees."
        return line+" Any grant needs approval. Get a local quote."
    if kind == "passport" and d.get("passport"):
        p = d["passport"]
        score = p["readiness_pct"]
        labels = (["ज़मीन की जानकारी","कागज़ात","नाम का मिलान","योजना की जाँच","पैसों का इंतज़ाम"] if hi else
                  ["land details","documents","name matching","scheme checks","funding"])
        pending = [name for name,(_,done) in zip(labels,p["checks"]) if not done]
        if hi:
            return f"आपकी तैयारी {score} प्रतिशत है। "+("बाकी हैं, "+", ".join(pending)+"। " if pending else "")+"यह मंज़ूरी नहीं है।"
        return f"Your readiness is {score} percent. "+("Still pending: "+", ".join(pending)+". " if pending else "")+"This is not an approval."
    if kind == "invalid_budget" and hi:
        return "रकम सही नहीं है। पहले बचत बताइए। फिर उससे कम रकम घर के लिए चुनिए।"
    if kind == "offer_cost" and hi:
        return "क्या आप घर की अनुमानित लागत जानना चाहेंगे?"
    if kind == "voice_preview":
        return d.get("heard","")
    text = re.sub(r"(?i)(?:source\s*[:：]?\s*)?https?://\S+", "", r.get("text",""))
    text = re.sub(r"(?<=[^\W\d_])\s*/\s*(?=[^\W\d_])", " या " if hi else " or ", text)
    if hi and kind == "case_answer":
        for before, after in (
            ("Ghar ki taiyaari", "घर की तैयारी"),
            ("Is plot ka zameen ka kagaz dein ya zameen ki jaankari poori karein.", "ज़मीन के कागज़ दें या ज़मीन की जानकारी पूरी करें।"),
            ("Budget bharein aur yojana ya Bina yojana chunein.", "बजट भरें। योजना चुनें या बिना योजना के आगे बढ़ें।"),
            ("Baaki kagaz", "बाकी कागज़"), ("zameen ke kagaz", "ज़मीन के कागज़"),
            ("registry या khatiyan या jamabandi", "रजिस्ट्री, खतियान या जमाबंदी"),
            ("Aadhaar card", "आधार कार्ड"), ("PAN card", "पैन कार्ड"),
            ("Paanch taiyaari check poore hain.", "तैयारी की पाँचों जाँच पूरी हैं।"),
            ("Taiyaari se manzoori ki guarantee nahi hai.", "तैयारी से मंज़ूरी की गारंटी नहीं मिलती।"),
        ):
            text = text.replace(before, after)
    if hi and kind == "readback":
        for before, after in (("Maine likha:", "मैंने लिखा,"),
                              ("mahine ki parivaar ki aamdani", "परिवार की मासिक कमाई"),
                              ("bachat", "बचत"), ("laga sakte hain", "लगा सकते हैं"),
                              ("sahi hai?", "क्या यह सही है?")):
            text = text.replace(before, after)
    text = re.sub(r"[*_•✅📋🧱👉⚠⏳🔊🙏📷]", " ", text)
    if kind=="scheme_info":
        text = text.replace("₹2 lakh (₹2,00,000)", "₹2 lakh")
        text = re.sub(r"([.!?।])\s*\n+",r"\1 ",text)
        text = text.replace("PM-JANMAN housing", "पी एम जनमन आवास" if hi else "P M Janman housing")
        text = text.replace("MGNREGS", "मनरेगा" if hi else "M G N R E G S")
    text = re.sub(r"₹\s*(\d[\d,]*\d|\d)(\.\d+)?(?:\s+(lakh|crore|लाख|करोड़)(?![A-Za-z]))?",
                  lambda m: m[1].replace(",", "") + (m[2] or "") +
                  (" " + m[3] if m[3] else "") + (" रुपये" if hi else " rupees"), text)
    text = text.replace("%", " प्रतिशत" if hi else " percent").replace("sq ft","वर्ग फुट" if hi else "square feet")
    text = re.sub(r"\bPM-JANMAN\b", "पी एम जनमन" if hi else "P M Janman", text)
    text = re.sub(r"\bPVTG\b", "पी वी टी जी" if hi else "P V T G", text)
    text = re.sub(r"\bPMAY-G\b","पी एम आवास योजना ग्रामीण" if hi else "P M A Y Gramin",text)
    text = re.sub(r"\bEMI\b","ई एम आई" if hi else "E M I",text)
    return re.sub(r"\s+", " ", re.sub(r"\n+", ". ", text)).strip(" .")


def spoken_turn(replies, hi):
    cards_data = next((r["data"]["cards"] for r in replies if r.get("kind")=="choose_scheme" and
                       r.get("data", {}).get("cards")), None)
    if cards_data:
        names = ", ".join(d["name"] for d in cards_data if d["selectable"])
        if hi:
            return (("इन योजनाओं की जाँच करें। " + names + "। ") if names else "") + "आप तुलना कर सकते हैं या बिना योजना आगे बढ़ सकते हैं। सहायता के लिए मंज़ूरी ज़रूरी है।"
        return (("Options to check include " + names + ". ") if names else "") + "Compare options or continue without a scheme. Assistance requires approval."
    skip = {"sample_match","any_query","stored","lang","welcome","transcript"}
    cards = [r for r in replies if r.get("text") and r.get("kind") not in skip] or replies
    if not cards:
        return ""
    important = {"blocker","invalid_budget","funding_chosen","cost","scheme_info","case_answer","passport","readback","approval_request"}
    primary = next((r for r in cards if r.get("kind") in important),cards[0])
    text = spoken_card(primary,hi)
    last = cards[-1]
    if last is not primary and last.get("kind") in {"question","ask_document","loan_pending","offer_cost"}:
        text += "। " if hi else ". "
        text += spoken_card(last,hi)
    return text.strip()


def speech_parts(text):
    """Keep provider requests below the per-call limit without dropping a long answer."""
    parts = []
    text = text.strip()
    while len(text) > 880:
        end = max(text.rfind(sep, 0, 879) for sep in ("। ", ". ", "? ", "! ")) + 1
        if end < 440:
            end = text.rfind(" ", 0, 880)
            if end <= 0:
                end = 880
        parts.append(text[:end].strip())
        text = text[end:].strip()
    if text:
        parts.append(text)
    return parts
