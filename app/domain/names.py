"""Compare names across documents. Flags differences for a human; never decides who owns land."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_HONORIFICS = {"shri", "sri", "shree", "smt", "shrimati", "mr", "mrs", "ms", "late", "kumari_title", "स्व", "स्वर्गीय", "श्री", "श्रीमती"}
_ABBREV = {"kr": "kumar", "pd": "prasad", "md": "mohammad", "mohd": "mohammad", "sk": "shaikh"}

_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ड़": "r", "ढ़": "rh", "क़": "k", "ख़": "kh", "ग़": "g", "ज़": "z", "फ़": "f",
}
_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri"}
_SIGNS = {"ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ृ": "ri"}
_VIRAMA = "्"
_NASAL = {"ं": "n", "ँ": "n"}


def _devanagari_word(word: str) -> str:
    word = unicodedata.normalize("NFC", word)
    out: list[str] = []
    i = 0
    while i < len(word):
        ch = word[i]
        # combine nukta forms
        if i + 1 < len(word) and word[i + 1] == "़":
            ch = ch + "़"
            i += 1
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            nxt = word[i + 1] if i + 1 < len(word) else ""
            if nxt in _SIGNS:
                out.append(_SIGNS[nxt])
                i += 1
            elif nxt == _VIRAMA:
                i += 1
            elif nxt and (nxt in _CONSONANTS or nxt in _NASAL):
                out.append("a")
            # word-final consonant: schwa deleted
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _NASAL:
            out.append(_NASAL[ch])
        i += 1
    return "".join(out)


def _collapse(token: str) -> str:
    token = token.replace("x", "ks").replace("ee", "i").replace("oo", "u")
    token = re.sub(r"y$", "i", token)  # Tiwary -> Tiwari
    token = re.sub(r"(.)\1+", r"\1", token)  # doubled letters: Rameshh -> Ramesh
    for a, b in (("sh", "s"), ("w", "v"), ("ph", "f"), ("v", "b"), ("y", "j")):
        token = token.replace(a, b)
    return token


def _skeleton(token: str) -> str:
    return re.sub(r"[aeiouh]", "", token)


def normalise_name(s: str) -> list[str]:
    tokens: list[str] = []
    for raw in re.split(r"[\s.,\-/]+", s or ""):
        if not raw:
            continue
        if any("ऀ" <= c <= "ॿ" for c in raw):
            if raw in _HONORIFICS:
                continue
            raw = _devanagari_word(raw)
        tok = re.sub(r"[^a-z]", "", raw.lower())
        if not tok or tok in _HONORIFICS:
            continue
        tokens.append(_ABBREV.get(tok, tok))
    return tokens


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _compare(a: str, b: str) -> str:
    """same | near | diff. 'near' = one letter apart or an initial: could be a typo or a different person."""
    a, b = _collapse(a), _collapse(b)
    if a == b or (len(_skeleton(a)) >= 3 and _skeleton(a) == _skeleton(b) and a[0] == b[0]):
        return "same"
    if (len(a) == 1 or len(b) == 1) and a[0] == b[0]:
        return "near"
    if min(len(a), len(b)) >= 4 and _lev(a, b) <= 1:
        return "near"
    return "diff"


@dataclass
class NameMatch:
    result: str  # MATCH | MISMATCH | UNSURE
    a: str | None
    b: str | None
    reason: str


def name_match(a: str | None, b: str | None) -> NameMatch:
    if not a or not b:
        return NameMatch("UNSURE", a, b, "one of the names is missing")
    ta, tb = normalise_name(a), normalise_name(b)
    if not ta or not tb:
        return NameMatch("UNSURE", a, b, "could not read one of the names")
    first = _compare(ta[0], tb[0])
    if first == "diff":
        return NameMatch("MISMATCH", a, b, "given name differs")
    if len(ta) < 2 or len(tb) < 2:
        return NameMatch("UNSURE", a, b, "surname missing on one document")
    last = _compare(ta[-1], tb[-1])
    if last == "diff":
        return NameMatch("MISMATCH", a, b, "surname differs")
    if "near" in (first, last):
        return NameMatch("UNSURE", a, b, "names differ by one letter or an initial — a person must check")
    return NameMatch("MATCH", a, b, "given name and surname agree")
