"""Stage-photo checks: reused photos, far-away or old photos, stages out of order. Missing EXIF is not fraud."""
import io
import json
import random
from datetime import datetime

from PIL import Image, ImageDraw

from app.domain.photo_check import (REVIEW, OK, THIN, check_stage_photo, dhash, hamming, read_exif)

NOW = datetime(2026, 12, 11, 10, 0)


def photo(seed=1, gps=None, taken=None, quality=90, size=(320, 240)) -> bytes:
    rnd = random.Random(seed)
    im = Image.new("RGB", size, (rnd.randint(0, 255), rnd.randint(0, 255), rnd.randint(0, 255)))
    d = ImageDraw.Draw(im)
    for _ in range(12):
        x, y = rnd.randint(0, size[0]), rnd.randint(0, size[1])
        d.rectangle([x, y, x + rnd.randint(20, 120), y + rnd.randint(20, 90)],
                    fill=(rnd.randint(0, 255), rnd.randint(0, 255), rnd.randint(0, 255)))
    ex = Image.Exif()
    if gps:
        lat, lon = gps
        g = ex.get_ifd(0x8825)
        g.update({1: "N", 2: (float(int(lat)), float(int((lat % 1) * 60)), round(((lat * 60) % 1) * 60, 2)),
                  3: "E", 4: (float(int(lon)), float(int((lon % 1) * 60)), round(((lon * 60) % 1) * 60, 2))})
    if taken:
        ex.get_ifd(0x8769)[36867] = taken.strftime("%Y:%m:%d %H:%M:%S")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=quality, exif=ex)
    return b.getvalue()


SITE = (23.3441, 85.3096)      # a village near Ranchi (synthetic)
FAR = (28.6139, 77.2090)       # Delhi, about 1,000 km away


def test_same_photo_reencoded_has_close_hash_and_other_photo_does_not():
    a, b, other = photo(1, quality=90), photo(1, quality=40), photo(2)
    assert hamming(dhash(a), dhash(b)) <= 6
    assert hamming(dhash(a), dhash(other)) > 10


def test_exif_gps_and_time_are_read():
    ex = read_exif(photo(1, gps=SITE, taken=datetime(2026, 12, 10, 9, 0)))
    assert abs(ex["gps"][0] - SITE[0]) < 0.001 and abs(ex["gps"][1] - SITE[1]) < 0.001
    assert ex["taken_at"] == datetime(2026, 12, 10, 9, 0)


def test_whatsapp_photo_without_exif_is_thin_evidence_not_fraud():
    r = check_stage_photo(photo(3), read_stage=1, expected_stage=1, prior=[], site=None, now=NOW)
    assert r.verdict == THIN and r.reasons_hi and r.accept


def test_clean_photo_with_gps_and_time_is_ok():
    r = check_stage_photo(photo(3, gps=SITE, taken=NOW), read_stage=1, expected_stage=1, prior=[], site=None, now=NOW)
    assert r.verdict == OK and r.accept and r.gps


def test_photo_already_used_in_another_case_goes_to_review():
    old = photo(5)
    prior = [{"case_id": "case-other", "stage": 2, "phash": dhash(old)}]
    r = check_stage_photo(photo(5, quality=50), read_stage=2, expected_stage=2, prior=prior, site=None, now=NOW)
    assert r.verdict == REVIEW and not r.accept
    assert any("pehle" in x for x in r.reasons_hi)


def test_photo_far_from_the_first_stage_site_goes_to_review():
    r = check_stage_photo(photo(6, gps=FAR, taken=NOW), read_stage=2, expected_stage=2, prior=[], site=SITE, now=NOW)
    assert r.verdict == REVIEW and any("km" in x for x in r.reasons_hi)


def test_old_photo_goes_to_review():
    r = check_stage_photo(photo(7, gps=SITE, taken=datetime(2026, 9, 1)), read_stage=1, expected_stage=1,
                          prior=[], site=SITE, now=NOW)
    assert r.verdict == REVIEW and any("purani" in x for x in r.reasons_hi)


def test_stage_out_of_order_goes_to_review():
    r = check_stage_photo(photo(8), read_stage=4, expected_stage=2, prior=[], site=None, now=NOW)
    assert r.verdict == REVIEW and any("stage" in x.lower() for x in r.reasons_hi)


def test_reasons_never_accuse_the_family():
    r = check_stage_photo(photo(9, gps=FAR, taken=datetime(2026, 1, 1)), read_stage=5, expected_stage=1,
                          prior=[{"case_id": "x", "stage": 1, "phash": dhash(photo(9))}], site=SITE, now=NOW)
    text = json.dumps(r.reasons_hi, ensure_ascii=False).lower()
    for bad in ("fraud", "jhooth", "dhokha", "chori", "fake", "galat kiya"):
        assert bad not in text


def test_unreadable_image_is_thin_evidence_not_a_crash():
    r = check_stage_photo(b"not an image", read_stage=1, expected_stage=1, prior=[], site=None, now=NOW)
    assert r.verdict == THIN and r.phash == ""
