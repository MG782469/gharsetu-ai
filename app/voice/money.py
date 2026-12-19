"""Speak Indian currency amounts without changing the displayed answer."""
import re
from decimal import Decimal

_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
_HINDI = """
शून्य एक दो तीन चार पाँच छह सात आठ नौ
दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस
बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस
तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस
चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास
पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ
साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर
सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी
अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सतासी अट्ठासी नवासी
नब्बे इक्यानवे बानवे तिरानवे चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे
""".split()
_GROUPS = [(10000000, "crore", "करोड़"), (100000, "lakh", "लाख"),
           (1000, "thousand", "हज़ार"), (100, "hundred", "सौ")]


def _words(n, hi):
    for size, en, hindi in _GROUPS:
        if n >= size:
            count, rest = divmod(n, size)
            return _words(count, hi) + " " + (hindi if hi else en) + (" " + _words(rest, hi) if rest else "")
    if hi:
        return _HINDI[n]
    if n < 20:
        return _SMALL[n]
    return _TENS[n // 10] + (" " + _SMALL[n % 10] if n % 10 else "")


_AMOUNT = re.compile(
    r"(?<![\w.,])([0-9][0-9,]{0,17}(?:\.\d{1,7})?)"
    r"(?:\s+(lakh|crore|लाख|करोड़))?\s+(?:rupees?|रुपये|रुपए)(?![a-z])", re.I)


def verbalize_rupees(text, hi):
    def expand(match):
        amount = Decimal(match[1].replace(",", ""))
        scale = (match[2] or "").lower()
        amount *= {"lakh": 100000, "लाख": 100000, "crore": 10000000, "करोड़": 10000000}.get(scale, 1)
        if amount * 100 != int(amount * 100):
            return match[0]
        whole, paise = divmod(int(amount * 100), 100)
        unit = ("रुपया" if whole == 1 else "रुपये") if hi else ("rupee" if whole == 1 else "rupees")
        result = _words(whole, hi) + " " + unit
        if paise:
            result += (" और " if hi else " and ") + _words(paise, hi)
            result += (" पैसा" if hi else " paisa") if paise == 1 else (" पैसे" if hi else " paise")
        return result

    return _AMOUNT.sub(expand, text)
