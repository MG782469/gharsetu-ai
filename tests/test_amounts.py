import pytest

from app.domain.amounts import format_inr, parse_inr


@pytest.mark.parametrize("text,expected", [
    ("₹40,000", 40000),
    ("40000", 40000),
    ("chalis hazaar", 40000),
    ("चालीस हज़ार", 40000),
    ("1.5 lakh", 150000),
    ("डेढ़ लाख", 150000),
    ("15 lakh", 1500000),
    ("2 lakh 20 hazaar", 220000),
    ("mere paas chalis hazaar hai", 40000),
    ("Rs 1,55,000", 155000),
    ("chalis hazaar hai aur 2 acre zameen", 40000),
    ("40 hazaar aur 3 bachche", 40000),
    ("kuch nahi", None),
    ("", None),
])
def test_parse_inr(text, expected):
    assert parse_inr(text) == expected


def test_format_inr_indian_grouping():
    assert format_inr(155000) == "₹1,55,000"
    assert format_inr(1500000) == "₹15,00,000"
    assert format_inr(999) == "₹999"
    assert format_inr(-35000) == "-₹35,000"
