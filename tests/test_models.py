from app.domain.models import Facts, new_case


def test_facts_merge_keeps_known_values():
    merged = Facts(savings_inr=40000).merge(Facts(rooms=1))
    assert merged.savings_inr == 40000 and merged.rooms == 1
    assert merged.merge(Facts(savings_inr=None)).savings_inr == 40000


def test_new_case_defaults():
    c = new_case("c1", "web", None)
    assert c.version == 1 and c.consent_at is None
    assert c.demo_clock_days == 0 and c.language == "hi"
    assert c.facts_pending == {}
