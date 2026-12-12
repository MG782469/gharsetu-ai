"""Checks on construction-stage photos before a stage counts as done.

PMAY-G releases instalments against geo-tagged stage photos, and audits have found photos tagged far from the
real house (CAG, Bihar, Feb 2026). These checks send doubtful photos to a person; they never decide fraud.
WhatsApp removes EXIF, so a photo without GPS or time is "thin evidence", not a red flag.
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass, field
from datetime import datetime

from PIL import Image

OK, THIN, REVIEW = "ok", "thin_evidence", "needs_review"
SAME_PHOTO_BITS = 6        # dHash Hamming distance at or below this: the same picture, maybe re-encoded or cropped
SITE_RADIUS_KM = 0.5       # later stages should be shot where the first stage was
MAX_AGE_DAYS = 45          # a photo taken earlier than this is not proof of today's progress


@dataclass
class PhotoCheck:
    verdict: str
    reasons_hi: list[str] = field(default_factory=list)
    phash: str = ""
    gps: tuple[float, float] | None = None
    taken_at: datetime | None = None

    @property
    def accept(self) -> bool:
        return self.verdict != REVIEW

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "reasons_hi": self.reasons_hi, "phash": self.phash,
                "gps": list(self.gps) if self.gps else None,
                "taken_at": self.taken_at.isoformat() if self.taken_at else None}


def dhash(image: bytes) -> str:
    """64-bit difference hash: survives re-compression, resizing and small crops."""
    im = Image.open(io.BytesIO(image)).convert("L").resize((9, 8), Image.LANCZOS)
    px = list(im.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _deg(v) -> float:
    d, m, s = (float(x) for x in v)
    return d + m / 60 + s / 3600


def read_exif(image: bytes) -> dict:
    out = {"gps": None, "taken_at": None}
    try:
        ex = Image.open(io.BytesIO(image)).getexif()
    except Exception:
        return out
    g = ex.get_ifd(0x8825)
    try:
        if g.get(2) and g.get(4):
            lat, lon = _deg(g[2]), _deg(g[4])
            out["gps"] = (-lat if g.get(1) == "S" else lat, -lon if g.get(3) == "W" else lon)
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    raw = ex.get_ifd(0x8769).get(36867) or ex.get(306)
    try:
        out["taken_at"] = datetime.strptime(str(raw).strip("\x00 "), "%Y:%m:%d %H:%M:%S") if raw else None
    except ValueError:
        pass
    return out


def km_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def check_stage_photo(image: bytes, *, read_stage: int | None, expected_stage: int | None, prior: list[dict],
                      site: tuple[float, float] | None, now: datetime) -> PhotoCheck:
    """prior: earlier stage photos from every case, as {"case_id", "stage", "phash"}."""
    try:
        h = dhash(image)
    except Exception:
        h = ""  # not a picture Pillow can open: nothing to compare, the other checks still run
    ex = read_exif(image)
    r = PhotoCheck(OK, phash=h, gps=ex["gps"], taken_at=ex["taken_at"])
    review: list[str] = []
    for p in prior:
        if h and p.get("phash") and hamming(h, p["phash"]) <= SAME_PHOTO_BITS:
            review.append(f"Yahi photo pehle bhi aa chuki hai (stage {p.get('stage') or '?'}). "
                          "Is stage ki nayi photo chahiye.")
            break
    if read_stage and expected_stage and read_stage != expected_stage:
        review.append(f"Photo mein stage {read_stage} dikh raha hai, jabki abhi stage {expected_stage} ki baari hai.")
    if r.gps and site:
        km = km_between(r.gps, site)
        if km > SITE_RADIUS_KM:
            review.append(f"Photo pehli stage wali jagah se lagbhag {km:,.0f} km door li gayi lagti hai."
                          if km >= 1 else f"Photo pehli stage wali jagah se {km * 1000:.0f} m door li gayi lagti hai.")
    if r.taken_at and (now - r.taken_at).days > MAX_AGE_DAYS:
        review.append(f"Photo {r.taken_at:%d-%m-%Y} ki hai — kaafi purani. Aaj ki photo chahiye.")
    if review:
        r.verdict, r.reasons_hi = REVIEW, review + ["JanAI Café / Panchayat ek baar dekh kar stage aage badhayenge."]
    elif not r.gps or not r.taken_at:
        r.verdict = THIN
        r.reasons_hi = ["Photo mein jagah/samay ki jaankari nahi mili (WhatsApp ise hata deta hai). "
                        "Stage maan liya gaya; Awaas app ki geo-tagged photo final hogi."]
    return r
