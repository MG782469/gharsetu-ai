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
