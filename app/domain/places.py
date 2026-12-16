"""Do not infer a village or merge distinct places based on fuzzy spelling."""
import re
import unicodedata


def place_text(value, previous=None):
    if not isinstance(value, str):
        return value
    def clean(s):
        s = " ".join(unicodedata.normalize("NFC", s).split())
        return re.sub(r"\s*,\s*", ", ", s.replace("，", ",")).strip(", ")
    current = clean(value)
    if previous and clean(previous).casefold() == current.casefold():
        return previous
    return current


def mentions_location(text):
    return bool(re.search(
        r"(?<![\w\u0900-\u097f])(?:village|vill|gaon|gaav|gram|teh?si[l]|tahsil|district|"
        r"khasra|khata|plot|प्लॉट|प्लाट|गांव|गाँव|ग्राम|तहसील|तहसिल|जिला|ज़िला|विलेज|खसरा|खाता)(?![\w\u0900-\u097f])",
        text, re.I))


def possible_typo(previous, proposed):
    """Similar first locality component is a reason to ask, never to auto-correct."""
    from difflib import SequenceMatcher
    if not previous or not proposed:
        return False
    a, b = [place_text(x).split(",")[0].casefold() for x in (previous, proposed)]
    return a != b and min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b).ratio() >= .78


def parcel_request(text):
    """Return None for ordinary answers, '' for a parcel without a clear village."""
    text = place_text(text or "")
    # "Record number" may also refer to an unrelated application.
    # Require a location cue before treating that phrase as a land query.
    record = r"|record|रिकॉर्ड|रिकार्ड|रेकॉर्ड|रेकार्ड" if mentions_location(text) else ""
    parcel = re.search(
        r"(?<![\w\u0900-\u097f])(?:खसरा|खाता|प्लॉट|प्लाट|khasra|khata|plot" + record + r")\s*"
        r"(?:नंबर|नम्बर|नं\.?|number\b|no\b\.?|#|(?=\d))", text, re.I)
    if not parcel:
        return None
    prefix = text[:parcel.start()].rstrip(" ,:-")
    match = re.search(r"(?:^|[ ,])(?:गाँव|गांव|ग्राम|विलेज|village|gaon|gaav|gram)\s+"
                      r"(?:is\s+)?([\w\u0900-\u0963 .'-]{2,64})$", prefix, re.I)
    if not match:
        # Voice queries often end with "village X, tehsil Y". Never use the
        # parcel number or the whole tehsil phrase as the village.
        match = re.search(
            r"(?:^|[ ,।])(?:गाँव|गांव|ग्राम|विलेज|village|gaon|gaav|gram)\s+"
            r"(?:is\s+)?([\w\u0900-\u0963 .'-]{2,64}?)\s*(?=[,।]|\s+(?:तहसील|तहसिल|tehsil|district|जिला)\b|$)",
            text[parcel.end():], re.I)
        if not match:
            return ""
    name = re.sub(r"(?:\s+(?:का|की|के|में|है|hai|ka|ki|ke|and(?:\s+my)?|और|aur))+$", "", match[1].strip(" ."), flags=re.I).strip(" .")
    return name if any(x.isalpha() for x in name) and not any(x.isdigit() for x in name) else ""
