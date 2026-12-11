"""Parse rupee amounts the way rural users say them: digits, lakh/hazaar, Hindi or Hinglish words."""
from __future__ import annotations

import re

_WORDS = {
    # Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "pandrah": 15, "bees": 20,
    "pachis": 25, "pachees": 25, "tees": 30, "chalis": 40, "chaalis": 40, "pachas": 50, "pachaas": 50,
    "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90, "sau": 100,
    "dedh": 1.5, "dhai": 2.5, "sawa": 1.25,
    # Devanagari
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "बीस": 20, "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70,
    "अस्सी": 80, "नब्बे": 90, "सौ": 100, "डेढ़": 1.5, "डेढ": 1.5, "ढाई": 2.5, "सवा": 1.25,
}
_UNITS = {
    "hazaar": 1_000, "hazar": 1_000, "hajar": 1_000, "thousand": 1_000, "k": 1_000,
    "हज़ार": 1_000, "हजार": 1_000,
    "lakh": 100_000, "lac": 100_000, "lakhs": 100_000, "लाख": 100_000,
    "crore": 10_000_000, "करोड़": 10_000_000, "करोड": 10_000_000,
}
_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|[^\s\d₹,.]+")


def parse_inr(text: str) -> int | None:
    """Return the first amount in the text as rupees, or None if there is none."""
    if not text:
        return None
    tokens = _TOKEN.findall(text.lower().replace("rs.", " ").replace("rs", " ").replace("₹", " "))
    total = 0.0
    pending: float | None = None
    found = False
    ended = False  # an unrelated word came after a complete amount: the amount is over
    for tok in tokens:
        if ended and (tok[0].isdigit() or tok in _WORDS):
            break
        if tok[0].isdigit():
            if pending is not None and found:
                break  # a second, separate number: stop at the first amount
            pending = float(tok.replace(",", ""))
            continue
        if tok in _WORDS:
            value = _WORDS[tok]
            if tok in ("sau", "सौ") and pending is not None:
                pending *= 100
            else:
                pending = (pending or 0) + value if pending is not None and pending >= 10 and value < 10 else value
            continue
        if tok in _UNITS:
            if pending is None:
                pending = 1
            total += pending * _UNITS[tok]
            pending = None
            found = True
            continue
        if pending is not None:
            break  # number followed by an unrelated word ends the amount
        if found:
            ended = True
    if pending is not None:
        total += pending
        found = True
    return int(round(total)) if found else None


def format_inr(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    s = str(abs(int(amount)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return f"{sign}₹{s}"
