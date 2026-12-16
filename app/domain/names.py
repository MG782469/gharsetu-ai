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
        if any("ऀ" <= c <= "ॿ" for c in raw) and re.search("[a-zA-Z]", raw):
            return []  # Never discard half of a mixed-script token.
        if any("ऀ" <= c <= "ॿ" for c in raw):
            if raw in _HONORIFICS:
                continue
            raw = _devanagari_word(raw)
        raw = unicodedata.normalize("NFKD", raw.casefold())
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


def _schwa_pair(a: str, b: str) -> bool:
    """A single unstressed 'a' at a consonant cluster, e.g. Mahato / Mahto."""
    short, long = sorted((a, b), key=len)
    if len(short) < 5 or len(long) != len(short) + 1:
        return False
    return any(long[:i] + long[i+1:] == short for i in range(2, len(long)-1)
               if long[i] == "a" and long[i-1] not in "aeiou" and long[i+1] not in "aeiou")


def _compare(left: str, right: str, *, surname=False) -> str:
    if min(len(left), len(right)) == 1:
        return "initial" if left[0] == right[0] else "diff"
    a, b = _collapse(left), _collapse(right)
    if a == b:
        return "same"
    if surname and {a, b} == {"sao", "sahu"}:
        return "variant"
    if _schwa_pair(a, b):
        return "schwa"
    # Only allow a single adjacent transposition, not arbitrary vowel changes.
    if len(a) == len(b) and len(a) >= 5 and _skeleton(a) == _skeleton(b):
        for i in range(1, len(a)-1):
            if a[:i] + a[i:i+2][::-1] + a[i+2:] == b:
                return "variant"
    if min(len(a), len(b)) >= 4 and _lev(a, b) <= 1:
        if len(a) == len(b) and _skeleton(a) != _skeleton(b):
            return "diff"
        return "near"
    return "diff"


@dataclass(frozen=True)
class NameMatch:
    # result describes spelling compatibility, never authorization or identity.
    result: str
    a: str | None
    b: str | None
    reason: str
    review_required: bool = True

    @property
    def can_clear(self) -> bool:
        return self.result == "MATCH" and not self.review_required


def name_match(a: str | None, b: str | None) -> NameMatch:
    if not isinstance(a, str) or not isinstance(b, str) or not a or not b:
        return NameMatch("UNSURE", a, b, "one of the names is missing")
    if max(len(a), len(b)) > 200:
        return NameMatch("UNSURE", a, b, "unexpectedly long name")
    a_clean, b_clean = (unicodedata.normalize("NFC", n) for n in (a, b))
    if any(re.search(r"[^a-zA-Z\u0900-\u0963\s.,/'’\-\u200c\u200d]", s) for s in (a_clean, b_clean)):
        return NameMatch("UNSURE", a, b, "unrecognized characters in a name")
    ta, tb = normalise_name(a_clean), normalise_name(b_clean)
    if not ta or not tb:
        return NameMatch("UNSURE", a, b, "could not read one of the names")
    first = _compare(ta[0], tb[0])
    if first == "diff":
        return NameMatch("MISMATCH", a, b, "given name differs")
    if len(ta) < 2 or len(tb) < 2:
        return NameMatch("UNSURE", a, b, "surname missing on one document")
    last = _compare(ta[-1], tb[-1], surname=True)
    if last == "diff":
        return NameMatch("MISMATCH", a, b, "surname differs")
    if "near" in (first, last) or last == "initial":
        return NameMatch("UNSURE", a, b, "incomplete or uncertain spelling")
    if ta[1:-1] != tb[1:-1]:
        if ta[1:-1] and tb[1:-1]:
            return NameMatch("UNSURE", a, b, "conflicting middle names")
        if first != "same" or last != "same":
            return NameMatch("UNSURE", a, b, "multiple incomplete fields")
        return NameMatch("MATCH", a, b, "middle name omitted; confirm full name")
    if first == "initial":
        if ta[-1] != tb[-1] or min(len(ta[-1]), len(tb[-1])) < 3 or len(ta[0]) == len(tb[0]):
            return NameMatch("UNSURE", a, b, "insufficient full name evidence")
        return NameMatch("MATCH", a, b, "compatible initial only; confirm full given name")
    if "variant" in (first, last):
        return NameMatch("MATCH", a, b, "possible spelling variant; check original documents")
    if any(len(token) == 1 for token in ta[1:-1]):
        return NameMatch("UNSURE", a, b, "incomplete middle name")
    # Avoid silently accepting unrelated names that collapse to the same sound.
    if ta[0][0] != tb[0][0]:
        return NameMatch("MATCH", a, b, "different initial spelling; confirm full name")
    if "schwa" in (first, last) and bool(re.search("[अ-ह]", a)) == bool(re.search("[अ-ह]", b)):
        return NameMatch("MATCH", a, b, "possible omitted vowel; check original documents")
    return NameMatch("MATCH", a, b, "given name and surname agree", review_required=False)
