"""Rank reviewed bilingual passages within a single housing scheme."""
from collections import Counter
import math
import re

DETAIL = {
    "first_release": r"first (?:payment|instal+ment)|pehli ki(?:sh|s)t|पहली किस्त",
    "contractor": r"contractor|thekedaar|ठेकेदार",
    "mason": r"mason|mistri|मिस्त्री",
    "verification": r"building plan|layout plan|naksha|नक्शा",
    "grievance_time": r"(complaint|grievance|shikayat|शिकायत).*(days|time|resolve|long|din|समय|दिन)|(?:long|days|time|din|दिन).*(complaint|grievance|shikayat|शिकायत)",
    "deadline": r"deadline|last date|closing date|अंतिम तिथि|aakhri tarikh|आखिरी तारीख|still open",
    "timeline": r"(?:complete|finish|completion).*(?:house|build|construction|home)|(?:house|build|construction|home).*(?:finish|complet)|built within|ghar.*poora kar|घर.*पूरा कर|बनाने में कितना समय",
    "sale": r"lock[- ]?in|sell|transfer (?:my |the )?house|bech|बेच",
    "ownership": r"jointly|joint name|whose name|wife.s name|kis[ k]+e naam|किसके नाम|ancestral",
    "repair":r"renovat|repairs?|extend|extension|marammat|मरम्मत",
    "geotag":r"geo[ -]?tag|gps|जियो",
    "landless":r"landless|no (?:plot|land)|without (?:a |own )?(?:plot|land)|zameen nahi|भूमिहीन|जमीन नहीं|ज़मीन नहीं",
    "pvtg":r"(?:meaning|full form|stand for|what (?:is|are)|matlab|कितने|how many).*pvtg|pvtg (?:ka |का )?(?:matlab|meaning|full form|stand for|मतलब|kya hai|क्या है)",
    "wages":r"wages?|mgnreg|manrega|mazdoori|मनरेगा|मज़?दूरी",
    "toilet":r"sanitation|toilet|swachh|shauchalay|शौचालय",
    "survey":r"gram sabha|survey process|who (?:selects|verifies|sanctions)|ग्राम सभा",
    "instalments":r"instal+ments?|kisht|kist|किस्त",
}
MORE = r"^(?:tell me more|more details|what else|anything else|aur batao|aur kya|और बताओ|और जानकारी)[?.! ]*$"
STATUS = r"^(?:(?:mera|meri|my|मेरा|मेरी)\s+)(?:status|स्टेटस|स्थिति|progress)(?:\s+(?:batao|bataiye|बताओ|बताइए|बताएं|please|dikhao|दिखाओ|check karo))?[?.! ।]*$"
STOP = set("which what when how some this that for where there under with scheme housing yojana family will can could would should from about janman pmay have need want does home house please tell give more required apply getting kya hai kaise mera kaun mujhe batao".split())


def rank(question, passages, scheme_name, excluded=()):
    """BM25 over short passages. Require two distinctive terms and reject weak matches."""
    def tokens(s):
        return [t for t in re.findall(r"[a-z]{3,}|[\u0900-\u097f]+",s.lower()) if t not in STOP]
    query=set(tokens(question))-set(tokens(scheme_name))
    docs={k:Counter(tokens(p["en"]+" "+p["hi"])) for k,p in passages.items() if k not in excluded}
    if len(query)<2 or not docs:
        return None
    n=len(docs)
    avg=sum(sum(v.values()) for v in docs.values())/n or 1
    idf={w:math.log((n+1)/(0.5+sum(w in d for d in docs.values()))) for w in query}
    scores=[]
    for key,doc in docs.items():
        common=query & doc.keys()
        if len(common)<max(2,len(query)*0.45):
            continue
        score=sum(idf[w]*doc[w]*2.2/(doc[w]+1.2*(0.25+0.75*sum(doc.values())/avg)) for w in common)
        scores.append((score,key))
    return max(scores)[1] if scores else None

# Detect the constraint independently of the verb ("apply", "qualify", etc.).
MISSED_SURVEY = (r"(?:miss(?:ed|ing)|left out|not (?:in|on|part of|covered)|never|छूट|ch[h]?oot|chhut).{0,35}(?:survey|सर्वे)"
                 r"|(?:survey|सर्वे).{0,40}(?:missed|left out|not done|not conducted|nahi|nhi|ch[h]?oot|chhut|छूट|नहीं)"
                 r"|(?:not|never|wasn.t) surveyed|nobody came.{0,25}survey")

CONDITIONS = {
    "missed_survey": MISSED_SURVEY,
    "disability": r"disabil|disabled|wheelchair|divyang|दिव्यांग|विकलांग",
    "prior": r"(?:previous|earlier|already|prior|once|pehle|पहले).{0,44}(?:got|received|availed|allot|help|benefit|subsid|scheme|yojana|लाभ|योजना|मकान)|(?:another|other) housing scheme",
    "residence": r"(?:years?|saal|साल|वर्ष).{0,25}(?:resid|liv|stay|reh|रह|निवास)|residency|domicile|how long .*liv|निवास अवधि",
    "multistorey": r"multi[ -]?(?:stor|floor)|(?:two|three|four|multiple|2|3|4|do|teen) (?:stor|floor|man[ zj])|build together|small plot|कई मंज़?िल|दो मंज़?िल",
    "death": r"(?:applicant|beneficiary|head of family).{0,20}(?:die[sd]|death|passed away)|legal heir|उत्तराधिकारी|मृत्यु",
    "sanction_copy": r"sanction (?:order|letter|copy)|approval letter|मंजूरी पत्र|स्वीकृति पत्र|sanction ka letter",
    "registration": r"nominee|job card number|नामित व्यक्ति|जॉब कार्ड नंबर",

    "renter": r"\brent(?:s|al|ed|ing|er|ers)?\b|\btenants?\b|kir[aā]y|kiraay|kir[ae]e|kiraye|भाड़े|किरा[यए]|किराये|किराए",
    "mobile": r"\b(?:mobile|cellphone|smartphone|phone|handset|sim card|otp|mobail)\b|मोबाइल|फ़?ोन|ओटीपी",
    "landless": DETAIL["landless"] + r"|(?:don.t|dont|do not|doesn.t|not|no|without|lack).{0,18}\b(?:land|plot|site)\b|(?:jameen|zamin|plot|zameen).{0,10}(?:nahi|nhi)|प्लॉट नहीं",
    "tracking": r"track|application (?:id|number|status|search)|check (?:my |the )?status|आवेदन की स्थिति|status kaise",
    "food_card": r"ration card|food security card|\bfsc\b|राशन कार्ड|खाद्य सुरक्षा कार्ड",
    "women": r"single wom[ae]n|widower|unmarried wom[ae]n|akeli mahila|अकेली महिला|विधुर",
}
CONDITIONAL = r"\b(?:if|without|despite|although|agar|bina|unless|even though)\b|अगर|बिना|यदि"


def constraints(q):
    q = q.lower().replace("’", "'")
    hits = [t for t, pattern in CONDITIONS.items() if re.search(pattern, q)]
    if "tracking" in hits:
        return ["tracking"]
    if re.search(r"rent (?:out|my house)|give .*on rent|किराए पर दे", q):
        return ["letting"]
    if re.search(r"helpline|help line|हेल्पलाइन|customer care|contact (number|no)|office (phone|mobile)|phone number of", q):
        return ["helpline"]
    return hits


# Only refine evidence after entering scheme Q&A. Keep intake and actions untouched.
WIDOW = (r"\b(?:widows?|widowed woman|vidhwa|vidhva|vidhawa|vidwa)\b|विधवा"
         r"|(?:husband|pati|पति).{0,24}(?:passed away|died|expired|is no more|death|dehant|gu[zs]ar|maut|nahi rahe|निधन|मृत्यु|देहांत|गुज़र|गुजर|नहीं रहे)"
         r"|(?:lost my|death of my|late) husband")
CHILDREN = r"\b(?:children|child|kids?|sons?|daughters?|bac+h?c?h?e|bac+h?c?h?on)\b|बच्च"
PROCESS = r"(?:where|how).{0,30}apply|apply (?:online|offline|kaise|kaha)|(?:kaise|kaha).{0,20}apply|आवेदन (?:कैसे|कहाँ)|(?:कैसे|कहाँ) आवेदन"
CAN_APPLY = (r"\b(?:can|could|may) (?:i|we|she|he|my family|they) (?:still |also )?apply|who can apply"
             r"|(?:apply|avedan|aavedan) (?:kar )?sakt|आवेदन कर सक|कौन आवेदन|kaun apply")


def applicant_topics(q, key, hits, requested):
    # Succession on an existing sanction is different from a new application.
    if re.search(r"legal heir|succession|उत्तराधिकारी|(?:applicant|beneficiary).{0,22}(?:died|passed away)|after sanction", q):
        return hits
    widow = re.search(WIDOW, q)
    if widow:
        hits = [t for t in hits if t not in ("death", "women")]
        hits.insert(0, "widow" if key == "S-KA" else "women")
    if key == "S-KA":
        if re.search(r"senior citizen|ex[ -]?serviceman|married wom[ae]n|वरिष्ठ नागरिक|पूर्व सैनिक", q) or "disability" in hits:
            hits = ["women" if t == "disability" else t for t in hits] + ["women"]
        if re.search(CHILDREN, q) and (widow or re.search(CAN_APPLY, q) or "eligibility" in requested):
            hits.append("children")
        if hits and set(hits) <= {"women", "widow", "children"} and not re.search(PROCESS, q):
            hits.append("eligibility")
        if not hits and "eligibility" in requested and not re.search(CONDITIONAL, q) and set(requested) <= {"eligibility","apply"} and not re.search(r"why|recommend|suggest", q):
            hits = ["women", "eligibility"]
    if hits:
        if "income" in requested:
            hits.append("income")
        return hits
    if (re.search(CAN_APPLY, q) and not re.search(PROCESS, q)
            and not re.search(CONDITIONAL + r"|online|offline|last date|deadline|कहाँ|kaise|kahan", q)):
        return ["eligibility"] + [t for t in requested if t != "apply"]
    return []


def focused(q, key, requested):
    hits = constraints(q)
    if "missed_survey" in hits:
        return ["list"] if key in ("JANMAN","PMAY-G") else ["apply"] if key=="S-TS" else ["missed_survey"]
    if key=="BLC" and re.search(r"parents?|mother|father|माता|पिता",q) and re.search(r"benefit|received|scheme|allot|मिला|योजना|लाभ",q):
        hits=["parents"]
    if key=="BLC" and re.search(r"aadhaa?r|aadhar|आधार|virtual id",q) and re.search(CONDITIONAL+"|missing|no |nahi|नहीं",q):
        hits=["aadhaar"]
    if key=="BLC" and re.search(r"\bwidow\b|विधवा",q):
        hits=["women"]
    if key=="PMAY-G" and "tracking" in hits and re.search("sanction|approval",q):
        hits=["sanction_copy"]
    if key == "JANMAN" and not hits and re.search(r"gov(?:ernment|t)\.? (?:job|employee)|pucca (?:house|home)|sarkari naukri|सरकारी नौकरी|पक्का घर",q):
        hits=["eligibility"]
    if key == "S-TS" and not hits:
        for topic, pattern in (
            ("survey", r"who .*?(approve|sanction|verify|check|select)|ward sabha|kaun.*(manzoor|check)|कौन.*मंज़ूर"),
            ("documents", r"papers|documents|checklist|kagaz|कागज|दस्तावेज"),
            ("ownership",r"whose name|wife.s name|किसके नाम"),
            ("size", r"minimum area|square feet|sq ?ft|kitchen|rcc|design|toilet|रसोई|शौचालय"),
            ("instalments", r"stage.?wise|stages|roof casting|second instal|third instal|चरण"),
        ):
            if re.search(pattern, q):
                hits = [topic]
                break
    hits = applicant_topics(q, key, hits, requested)
    if not hits:
        return []
    if re.search(PROCESS, q):
        hits.append("apply")
    if re.search(r"\band\b|\baur\b|और|[?].+|how (?:can|do|to)|kaise|कैसे", q):
        hits.extend(t for t in requested if t in ("apply","documents","payment","amount") and
                    (t != "apply" or re.search(r"how (?:can|do|to).*apply|where .*apply|apply kaise|आवेदन कैसे", q)))
    return list(dict.fromkeys(hits))
