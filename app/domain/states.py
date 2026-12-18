"""State names as people write them (English, Hindi, codes) → two-letter codes the rules use."""
from __future__ import annotations

from app.domain.catalog import CATALOG

STATE_CODES = {"jharkhand": "JH", "झारखंड": "JH", "झारखण्ड": "JH", "jh": "JH", "bihar": "BR", "बिहार": "BR",
               "odisha": "OD", "orissa": "OD", "ओडिशा": "OD", "chhattisgarh": "CG", "छत्तीसगढ़": "CG",
               "uttar pradesh": "UP", "उत्तर प्रदेश": "UP", "madhya pradesh": "MP", "मध्य प्रदेश": "MP",
               "west bengal": "WB", "पश्चिम बंगाल": "WB", "rajasthan": "RJ", "राजस्थान": "RJ"}


def state_code(state: str | None) -> str | None:
    """Known names become codes, two-letter text is upper-cased, anything else is kept as written."""
    if state is None:
        return None
    s = state.strip()
    if not s:
        return None
    code = STATE_CODES.get(s.lower())
    if code:
        return code
    return s.upper() if len(s) == 2 else s


for item in CATALOG.values():
    if item["state"] != "IN":
        STATE_CODES[item["region"].lower()] = STATE_CODES[item["hindi"]] = item["state"]
STATE_CODES.update({"uttaranchal":"UK", "ua":"UK", "ut":"UK", "tg":"TS", "तामिल नाडु":"TN",
                    "छत्तीसगढ":"CG", "uttar pradesh":"UP", "पश्चिम बंगाल":"WB"})
