"""Match a reworded scheme question to one of the 30 listed FAQ topics.

Words are mapped to shared concepts (English, Hinglish and Hindi), then the
question is compared with every listed wording. A topic is returned only for
text that reads as a question and is close to a listed wording, so answers to
the bot's own questions ("2 kamre", "haan") are never taken as an FAQ.
"""
import math
import re
import unicodedata

# concept: words that mean it. Matched on whole words after normalising.
CONCEPTS = {
    "who": "who whom kaun kon kisko kise kis kisse kisi किसे किसको किससे कौन किन",
    "how": "how kaise kese kaisa कैसे",
    "when": "when kab कब",
    "where": "where kahan kaha kidhar kidar कहाँ कहां कहा",
    "qty": "kitna kitni kitne kitnee कितना कितनी कितने",
    "apply": "apply applying applied application applications process procedure prakriya प्रक्रिया aavedan avedan aplai enrol enroll form आवेदन अप्लाई फॉर्म",
    "file": "file lodge register registered darj दर्ज",
    "check": "check see view dekhe dekhu dekhen dekhna dekh देखें देखूँ देखूं देखना चेक",
    "name": "name naam नाम",
    "eligible": "eligible eligibility qualify qualified qualifies paatr patr paatrata पात्र पात्रता योग्य",
    "benefit": "benefit benefits beneficial labh laabh लाभ फायदा fayda",
    "document": "document documents docs doc papers paper kagaz kagaj kagzat dastavez dastavej दस्तावेज कागज कागजात डॉक्यूमेंट",
    "aadhaar": "aadhaar aadhar adhar आधार",
    "need": "mandatory required require requires compulsory necessary need needed needs must zaruri zaroori jaruri jaroori chahiye avashyak आवश्यक आवश्यकता अनिवार्य जरूरी जरुरी चाहिए",
    "income": "income incomes salary earning earnings aay aamdani amdani kamai आय आमदनी कमाई",
    "limit": "limit limits maximum minimum max min ceiling seema सीमा न्यूनतम अधिकतम",
    "certificate": "certificate certificates proof praman pramaan प्रमाण प्रमाणपत्र सर्टिफिकेट",
    "ration": "ration राशन",
    "house": "house houses home ghar makan makaan घर मकान",
    "own": "own owned owner already pehle pahle पहले अपना",
    "assist": "assistance assist aid support sahayata madad मदद सहायता",
    "money": "money paisa paise payment paid pay amount raashi rashi rakam rupees राशि पैसा पैसे रकम रुपये",
    "bank": "bank account accounts khata dbt direct seedha sidha खाते खाता बैंक सीधे",
    "loan": "loan loans emi interest byaj karz karza rin ऋण लोन कर्ज",
    "subsidy": "subsidy grant anudan सब्सिडी अनुदान",
    "instalment": "instalment instalments installment installments kisht kishton kist kiston kisto किस्त किस्तों",
    "time": "long time days samay din समय दिन",
    "approve": "approval approved approve sanction sanctioned manzoor manjoor manzuri manjuri मंजूर मंजूरी स्वीकृत",
    "status": "status track tracking sthiti progress स्टेटस स्थिति",
    "list": "list lists suchi soochi सूची लिस्ट",
    "reject": "reject rejected rejection cancelled radd asvikar रिजेक्ट अस्वीकार रद्द",
    "complaint": "complaint complaints grievance grievances shikayat shikayaat शिकायत",
    "contact": "contact helpline sampark संपर्क",
    "both": "both dono दोनों",
    "online": "online website portal internet ऑनलाइन वेबसाइट पोर्टल",
    "offline": "offline ऑफलाइन",
    "submit": "submit submitted jama जमा",
    "fee": "fee fees charge charges shulk शुल्क फीस",
    "deadline": "deadline last date closing aakhri akhri antim tareekh tarikh आखिरी अंतिम तारीख",
    "department": "department ministry ministries vibhag mantralay manages manage managed run runs runs chalata chalati sanchalan विभाग मंत्रालय संचालन चलाता चलाती",
    "rural": "rural village villages gaon gaav gramin गांव गाँव ग्रामीण",
    "urban": "urban city cities town shehar shahar शहर शहरी",
    "nation": "india nationwide country desh bharat states state rajya भारत राज्य राज्यों देश",
    "objective": "objective objectives purpose aim goal maksad uddeshya मकसद उद्देश्य लक्ष्य",
    "about": "about baare bare बारे",
    "missing": "missing incomplete dont lack without nahi nhi नहीं",
    "other": "another other different doosri dusri doosre दूसरी दूसरे अन्य",
    "get": "get given give provided provide come comes aayega aayegi aayenge aaega aaenge आएगा आएगी आएंगे आयेगा receive received receiving milega milegi milenge mile milta milti mila मिल मिलेगा मिलेगी मिलेंगे मिलता मिलती मिला",
}

STOP = set("""
a an the is are am was were be been this that these those it its of for to in on at by with from as and or
i me my mine we our you your he she they them can could will would shall should do does did please tell
scheme schemes yojana yojna yojane plan programme program government govt sarkari any all some there what
which kya ye yeh is iske isme iska iski ke ka ki ko me mein se par aur ya mai main mujhe mera mere meri
liye toh to bhi kar karna karu karoon karun karein sakta sakti sakte hu hoon hun ho hai hain hoga hogi
ab jaye jaaye jata jati wala wali wale de dena batao bataye bataiye bata chal chalega under
kare kre karen karein karoon kru gaya gayi gaye now then got still also only just available across selected
people log logo area areas kshetra sare saare sab sabhi poore pure kuch lagu applicable have has had
much many ok okay sir madam ji made through number numbers housing awas aawas
करें करूँ करूं करू गया गई गए अब लोग लोगों क्षेत्र क्षेत्रों सारे सब पूरे केवल कुछ लागू जी about
यह ये इस इसके इसमें इसका इसकी योजना सरकारी है हैं का की के को में से पर और या मैं मुझे मेरा मेरे मेरी
लिए तो भी कर करना करने सकता सकती सकते हूँ हूं हो होगा होगी होना जाए वाली वाले देना क्या कोई सभी
""".split())

QUESTION = re.compile(
    r"[?？]|^(?:how|what|who|which|when|where|why|can|could|is|are|do|does|will|should|tell|explain)\b|"
    r"\b(?:kya|kaise|kese|kaun|kon|kab|kahan|kaha|kisse|kisko|kitn\w*|batao|bataye|bataiye|chahiye|milega|milenge)\b|\bhai ya\b|"
    r"क्या|कैसे|कौन|कब|कहाँ|कहां|कितन|किससे|बताओ|बताइए|चाहिए|मिलेगा|है या")

LOOKUP = {w: concept for concept, words in CONCEPTS.items() for w in words.split()}
THRESHOLD = 0.55
GENERIC = {"who", "how", "when", "where", "qty", "get", "apply", "need", "money", "assist", "check", "own", "other", "missing"}
MARGIN = 0.06


PHRASES = (("don't", "dont"), ("do not", "dont"), ("last date", "deadline"), ("how much", "kitna"),
           ("how many", "kitne"), ("how long", "time"), ("kis se", "kisse"), ("praman patra", "praman"),
           ("प्रमाण पत्र", "प्रमाणपत्र"), ("aay praman", "income praman"))


def _clean(text):
    text = unicodedata.normalize("NFC", text.casefold()).replace("\u093c", "")  # nukta: ज़ == ज
    text = text.replace("’", "'")
    text = re.sub(r"[^a-z0-9'\u0900-\u0963\u0966-\u097f]+", " ", text)
    for before, after in PHRASES:
        text = text.replace(before, after)
    return re.sub(r"[^a-z0-9\u0900-\u0963\u0966-\u097f]+", " ", text).strip()


def concepts(text, names=()):
    q = " " + _clean(text) + " "
    for name in names:
        q = q.replace(" " + name + " ", " ")
    out = []
    for word in q.split():
        if word in STOP or word.isdigit():
            continue
        tok = LOOKUP.get(word) or LOOKUP.get(word.rstrip("s")) or word
        if tok not in out:
            out.append(tok)
    return out


class Matcher:
    def __init__(self, questions, names):
        self.names = sorted({_clean(n) for n in names if _clean(n)}, key=len, reverse=True)
        self.rows = [(topic, set(concepts(q, self.names))) for topic, qs in questions.items() for q in qs]
        df = {}
        for _, toks in self.rows:
            for t in toks:
                df[t] = df.get(t, 0) + 1
        n = len(self.rows)
        self.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        self.unknown = math.log(1 + n)  # a word no listed question uses weighs the most
        self.topic_words = {}
        for topic, toks in self.rows:
            self.topic_words.setdefault(topic, set()).update(toks)

    def weight(self, tokens):
        return sum(self.idf.get(t, self.unknown) for t in tokens)

    def score(self, text):
        q = set(concepts(text, self.names))
        best = {}
        for topic, v in self.rows:
            if not v:
                continue
            s = 2 * self.weight(q & v) / (self.weight(q) + self.weight(v))
            best[topic] = max(best.get(topic, 0.0), s)
        return sorted(best.items(), key=lambda kv: kv[1], reverse=True)

    def match(self, text):
        if not text or not QUESTION.search(_clean(text) + ("?" if "?" in text else "")):
            return None
        q = set(concepts(text, self.names))
        ranked = self.score(text)
        if not q or not ranked or ranked[0][1] < THRESHOLD:
            return None
        if len(ranked) > 1 and ranked[0][1] - ranked[1][1] < MARGIN:
            return None
        topic = ranked[0][0]
        # A word that belongs to another topic ("loan", "fee") means a different question.
        if any(t in self.idf and t not in GENERIC and t not in self.topic_words[topic] for t in q):
            return None
        # "My status" asks about this case. Only an application status is the FAQ.
        if topic == "tracking" and "apply" not in q:
            return None
        return topic
