import pytest

from app.domain.catalog import CATALOG, eligible_choice, housing_cards
from app.domain.models import Facts
from app.domain.rules.engine import screen_all
from tests.test_graph import env, _intake, say, case


@pytest.mark.parametrize("state",sorted({v["state"] for v in CATALOG.values()} - {"IN"}))
def test_local_and_central(state):
    facts=Facts(state=state, build_location="Rural village", household_income_month_inr=35000)
    for en in (True,False):
        cards=housing_cards(facts, screen_all(facts), en)
        assert {x["key"] for x in cards} == {k for k,v in CATALOG.items() if v["state"] in ("IN",state)}
        assert len(cards)==4
        for d in cards:
            assert all(d[k] for k in ("name","region","status","fit","office","source","benefit"))
            assert d["selectable"]==eligible_choice(facts,d["key"])
        assert not next(d["selectable"] for d in cards if d["key"]=="BLC")


def test_single_scheme_menu(env):
    svc,g=env
    result=_intake(g)
    menu,=[r for r in result.replies if r["kind"]=="choose_scheme"]
    assert len(menu["data"]["cards"])==4
    assert not any(b["id"]=="qa:options" for r in result.replies for b in r.get("buttons",[]))
    assert any(b["id"]=="scheme:SELF" and b["title"]=="No Yojna Selected" for b in menu["buttons"])
    say(g, "No Yojna Selected")
    assert case(svc).scheme_choice=="SELF"
