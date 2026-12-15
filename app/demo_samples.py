"""Exact-byte recognition for bundled synthetic specimens during a vision outage."""
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from app.domain.models import DocFields


@lru_cache(maxsize=1)
def _index():
    root = Path(__file__).resolve().parents[1] / "demo_assets"
    files = {
        "aadhaar_sample": DocFields("aadhaar", name="Ramesh Lal"),
        "pan_sample": DocFields("pan_card", name="Ramesh Lal"),
        "pan_mismatch": DocFields("pan_card", name="Ramesh Kumar"),
        "caste_sample": DocFields("caste_certificate", name="Ramesh Lal", category="ST"),
        "aadhaar_sunita": DocFields("aadhaar", name="Sunita Devi"),
        "land_record_sunita": DocFields("land_record", name="Late Bhola Mahto", village="Sundarpur",
                                        khata_no="87", plot_no="233", area="1.50 acre", owner_status="deceased_relative"),
    }
    for variant, name in [("mismatch", "Ramesh Kumar"), ("corrected", "Ramesh Lal")]:
        files["land_record_" + variant] = DocFields("land_record", name=name, village="Sundarpur",
                                                    khata_no="112", plot_no="457", area="2.00 acre", owner_status="self")
    for n in range(1, 6):
        files[f"stage_{n}"] = DocFields("stage_photo", stage=n)
    return {sha256(p.read_bytes()).digest(): doc for key, doc in files.items() if (p := root / (key + ".png")).is_file()}


def sample_fields(data):
    doc = _index().get(sha256(data).digest())
    return replace(doc, confidence=1.0) if doc else None
