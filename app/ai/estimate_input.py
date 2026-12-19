"""Extract explicitly given building details, independent of the order of questions."""
import re
from app.domain.states import state_code

KINDS = {
    "village":r"village|rural|gaon|gaaon|gaav|ga[vw]|gram|गाँव|गांव|ग्राम|ग्रामीण|विलेज",
    "town":r"town|kasb[ae]|कस्ब[ेा]|टाउन",
    "city":r"city|shehar|shahar|shahr|metro|शहर|सिटी",
}
DIGITS = str.maketrans("०१२३४५६७८९","0123456789")
NUM = {w:i for i,words in enumerate(("zero शून्य","one ek एक single","two do दो double","three teen तीन",
    "four char chaar चार","five panch paanch पांच पाँच","six chhe छह","seven saat सात","eight aath आठ","nine nau नौ"))
    for w in words.split()}
WORDS = "|".join(NUM)
UNIT = r"(?:sq\.?\s*(?:ft\.?|feet|foot)|square\s*(?:feet|foot|ft)|ft²|वर्ग\s*(?:फीट|फुट)|स्क्वायर\s*(?:फीट|फुट))"
FLOOR = r"(?:floors?|storeys?|stories|manzile?n?|manjile?n?|मंज़?िल(?:ें)?|फ्लोर|तल)"
QUESTION = r"[?？]|^(?:why|how|can |what|is this|which|where|kya|kitn|kaise|क्या|कैसे|कितन)|\b(?:scheme|apply|eligible|cost|loan|subsidy|compare|yojna|yojana|pmay|change location|switch|income|savings?|invest)\b|योजना|कितना"
PIN = r"(?<!\d)([1-9]\d{5})(?!\d)"


def one(values):
    values=set(values)
    return next(iter(values)) if len(values)==1 else None


def kind(text):
    if re.search(r"\b(?:not|near|outside|nahi|nhi)\b|नहीं",text):
        return None
    return one(k for k,p in KINDS.items() if re.search(r"(?<![\wऀ-ॿ])(?:"+p+r")(?![\wऀ-ॿ])",text))


def extract(text, asked=None):
    t=" ".join((text or "").lower().translate(DIGITS).split()).strip(" .।!")
    if not t or len(t)>350 or re.search(QUESTION,t):
        return {}
    out={}
    place=kind(t)
    if place:
        out["place_kind"]=place
    pin=one(re.findall(PIN,t))
    if pin and (asked in ("site_address","pincode") or re.search(r"\bpin|पिन|,|"+UNIT,t)):
        out["pincode"]=pin
    t=re.sub(r"(?<=,)(?=\d{3,5}\s*"+UNIT+r")", " ",t) if not re.search(r"\b\d{1,2},\d{3}\s*"+UNIT,t) else t
    t=re.sub(r"(?<![\wऀ-ॿ])("+WORDS+r")\s+(?:hundred|sau|सौ)(?![\wऀ-ॿ])",lambda m:str(100*NUM[m[1]]),t)
    area_pattern=r"(?<![\d\w.,+−-])(\d{3,5}|\d{1,2},\d{3})\s*"+UNIT
    sizes=re.findall(area_pattern,t)
    if asked=="floor_sqft" and re.fullmatch(r"\d{3,5}|\d{1,2},\d{3}",t):
        sizes=[t]
    if not sizes and asked=="floor_sqft":
        sizes=re.findall(r"(?:area|क्षेत्रफल|एरिया)\s*(?:is|hai|है|:)?\s*(\d{3,5})(?![\d.])(?:\s+(?:hai|है))?$",t)
    size=one(int(n.replace(",","")) for n in sizes)
    ambiguous=r"\b(?:total|combined|plot|land|acre|sqm|minus|negative)\b|कुल|प्लॉट|जमीन|\d\s*[x×*–-]\s*\d"
    if size and 100<=size<=10000 and (not re.search(ambiguous,t) or re.search(r"per floor|each floor|har manzil|हर मंज़?िल",t)):
        out["floor_sqft"]=size
    floors=[]
    for v in re.findall(r"(?<![\wऀ-ॿ.−-])([0-9]+|"+WORDS+r")\s*[- ]?"+FLOOR+r"(?![\wऀ-ॿ])",t):
        floors.append(int(v) if v.isdigit() else NUM[v])
    floors.extend(int(n)+1 for n in re.findall(r"\b(?:g|ground)\s*\+\s*(\d+)\b",t))
    if re.fullmatch(r"(?:only )?(?:ground|ground floor|ground only|ground floor only|सिर्फ ग्राउंड फ्लोर)",t):
        floors.append(1)
    if asked=="desired_floors" and (t in NUM or re.fullmatch("[1-5]",t)):
        floors.append(NUM[t] if t in NUM else int(t))
    count=one(floors)
    if count and 1<=count<=5 and not re.search(r"\b(?:above|additional|extra|another|more|minus)\b|ऊपर|\d\s*(?:or|to|-)\s*\d",t):
        out["desired_floors"]=count
    return out


def known_site(facts):
    """Reuse the stated construction locality only, never a state alone or an inferred city."""
    text=(facts.build_location or "").strip()
    if not text or (state_code(text)==facts.state and "," not in text and not kind(text.lower())):
        return {}
    if not ("," in text or kind(text.lower()) or re.search(r"district|जिला|ज़िला", text.lower()) or one(re.findall(PIN,text))):
        return {}
    if not re.search(r"[a-zA-Zऀ-ॿ]{2}",text):
        return {}
    out={"site_address":text}
    place=kind(text.lower())
    if place:
        out["place_kind"]=place
    pin=one(re.findall(PIN,text.translate(DIGITS)))
    if pin:
        out["pincode"]=pin
    return {k:v for k,v in out.items() if not getattr(facts,k)}


def hint(field,en):
    return {
        "site_address":("Enter the village or town and district together.", "Gaon ya shehar aur zila saath likhein."),
        "pincode":("Only the 6-digit PIN is missing here. Example: 834006.", "Is jagah ka 6 ankon ka PIN likhein, jaise 834006."),
        "place_kind":("Choose one type for the construction site below.", "Neeche plot ke liye ek jagah ka type chunein."),
        "floor_sqft":("I need the built-up area of one floor, not the whole plot. For example, enter 400 sq ft.", "Ek manzil ka banne wala area likhein, jaise 400 sq ft. Poore plot ka area nahi."),
        "desired_floors":("Count the ground floor too. Ground only = 1, ground plus one = 2.", "Ground bhi ginein. Sirf ground = 1, ground aur ek upar = 2."),
    }[field][0 if en else 1]


def plan_at_intake(text):
    """Separate explicit plan measurements from the first location, never financial figures."""
    raw=(text or "").strip()
    if len(raw)>240 or re.search(QUESTION,raw.lower()) or re.search(r"₹|\b(?:earn|salary|invest|money|balance|room|budget|plot area|present|current|existing|rent|old house)\w*\b",raw,re.I):
        return None
    # A delimited final clause keeps numbers in street names and PINs intact.
    m=re.search(r"[,;।.]\s*(?=(?:area|built.up|per floor|each floor|ground\b|g\s*\+|हर मंजिल|[0-9०-९]+\s*(?:"+UNIT+"|"+FLOOR+")))",raw,re.I)
    if not m:
        return None
    address,measurements=raw[:m.start()],raw[m.end():]
    if not re.search(r"[a-zA-Zऀ-ॿ]{2}",address):
        return None
    fields=extract(measurements)
    if not (fields.keys() & {"desired_floors","floor_sqft"}):
        return None
    return address,fields
