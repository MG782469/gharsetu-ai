from app.voice.money import verbalize_rupees
from app.voice.readout import spoken_card


def test_amounts():
    assert verbalize_rupees("239000 rupees", False) == "two lakh thirty nine thousand rupees"
    assert verbalize_rupees("239000 रुपये", True) == "दो लाख उनतालीस हज़ार रुपये"
    assert verbalize_rupees("PIN 800056, 27000 rupees", False) == "PIN 800056, twenty seven thousand rupees"
    assert verbalize_rupees("1.50 rupees", False) == "one rupee and fifty paise"
    for hi, raw, expected in [(True, "₹1.50 लाख", "एक लाख पचास हज़ार रुपये"),
                              (False, "₹2.5 lakh", "two lakh fifty thousand rupees")]:
        card = {"text": raw, "kind": "scheme_info"}
        assert verbalize_rupees(spoken_card(card, hi), hi) == expected
