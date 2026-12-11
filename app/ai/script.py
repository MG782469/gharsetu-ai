"""Optional Devanagari script for replies.

The agent writes in Roman Hinglish. A family can ask for Hindi script (हिंदी लिपि). The AI only
transliterates; it never sees the safety labels, links or references (they are masked first), and a
reply whose numbers change in any way is sent in Roman instead.
"""
from __future__ import annotations

import re

from app.ai.llm import FORBIDDEN

# Exact strings that must reach the family word for word, in any script.
PROTECTED = [
    "SIMULATED — no government, bank or portal system contacted",
    "Readiness is a checklist, not eligibility or approval.",
    "Readiness summary — not a loan approval.",
]
_MASK_RE = re.compile(
    "|".join(map(re.escape, PROTECTED))
    + r"|https?://\S+|/[a-z]+/\S*|\bSIM-[A-Z0-9]+\b|\b[A-Z][A-Z0-9_-]{2,}\b")
_TOKEN_RE = re.compile(r"⟦\d+⟧")
_ASCII_NUM = re.compile(r"[0-9][0-9,.]*")
_DEVA_DIGIT = re.compile(r"[०-९]")

DEVA, LATN = "deva", "latn"


def mask(text: str) -> tuple[str, list[str]]:
    tokens: list[str] = []

    def keep(m: re.Match) -> str:
        tokens.append(m.group(0))
        return f"⟦{len(tokens) - 1}⟧"
    return _MASK_RE.sub(keep, text), tokens


def unmask(text: str, tokens: list[str]) -> str:
    return _TOKEN_RE.sub(lambda m: tokens[int(m.group(0)[1:-1])], text)


def _nums(s: str) -> list[str]:
    return sorted(n.rstrip(",.") for n in _ASCII_NUM.findall(_TOKEN_RE.sub("", s)))


def deva_is_safe(src: str, out: str) -> bool:
    """Same numbers (ASCII digits, same order-free multiset), same masked tokens, no forbidden words."""
    if not out.strip() or _DEVA_DIGIT.search(out):
        return False
    if sorted(_TOKEN_RE.findall(src)) != sorted(_TOKEN_RE.findall(out)):
        return False
    if _nums(src) != _nums(out):
        return False
    low = out.lower()
    return not any(w.lower() in low for w in FORBIDDEN)


def convert(llm, texts: list[str]) -> list[str]:
    """Transliterate texts in one call; any text that fails the guard stays as it was."""
    fn = getattr(llm, "to_devanagari", None)
    if fn is None or not texts:
        return list(texts)
    masked = [mask(t) for t in texts]
    try:
        out = fn([m for m, _ in masked])
    except Exception:
        out = None
    if not out or len(out) != len(texts):
        return list(texts)
    return [unmask(o, toks) if isinstance(o, str) and deva_is_safe(m, o) else t
            for t, (m, toks), o in zip(texts, masked, out)]


_WANT_DEVA = re.compile(r"(hindi|हिंदी|हिन्दी)\s*(lipi|लिपि|script|akshar|अक्षर|(me|mein|में)\s*(likh|लिख))|devanagari|देवनागरी",
                        re.I)
_WANT_LATN = re.compile(r"(english|angrezi|अंग्रेज़ी|अंग्रेजी|roman|रोमन)\s*(letters?|akshar|अक्षर|lipi|लिपि|script|(me|mein|में)\s*(likh|लिख))",
                        re.I)


def requested_script(text: str | None) -> str | None:
    """Deterministic: did the family ask to switch script? Checked before any AI reading."""
    if not text:
        return None
    if _WANT_LATN.search(text):
        return LATN
    if _WANT_DEVA.search(text):
        return DEVA
    return None
