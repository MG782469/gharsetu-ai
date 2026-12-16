"""Rank complete speech alternatives for manual review without editing their content."""
import re

from app.domain.places import parcel_request


def location_hint(mixed, hindi):
    def cues(s):
        return {key for key, pattern in (
            ("village", r"गाँव|गांव|ग्राम|विलेज|\bvillage\b|\bgaon\b"),
            ("plot", r"खसरा|प्लॉट|\bkhasra\b|\bplot\b"),
            ("khata", r"खाता|\bkhata\b"),
            ("record", r"रिकॉर्ड|रिकार्ड|रेकॉर्ड|रेकार्ड|\brecord\b"),
            ("tehsil", r"तहसील|तहसिल|\btehsil\b"),
        ) if re.search(pattern, s, re.I)}
    a, b = cues(mixed), cues(hindi)
    if b > a and (parcel_request(hindi) or "village" in b):
        return "hindi_alternative"
    if a > b and (parcel_request(mixed) or "village" in a):
        return "heard"
    return None


def village_readings(mixed, hindi):
    """Expose the actual place tokens for review. Different scripts may agree."""
    sources = {"heard": mixed, "hindi_alternative": hindi}
    return {key: place for key, text in sources.items() if (place := parcel_request(text))}
