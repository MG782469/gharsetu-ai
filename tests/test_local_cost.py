from dataclasses import replace
from itertools import product

import pytest
from app.domain.models import Facts
from app.domain.cost import WAGE_INDEX, CONSTRUCTION_WAGE, BANDS, building_quote, guided_estimate
from app.ai.fallbacks import answer_for
from tests.test_graph import env, case, say, _intake, texts


@pytest.mark.parametrize("state,place", list(product(WAGE_INDEX, BANDS)))
def test_guided_price_and_range(state,place):
    f=Facts(state=state,place_kind=place,floor_sqft=425,pincode="400053")
    q=building_quote(f,2)
    assert q.low < q.total < q.high and q.total == round(850*q.rate*1.08/100)*100
    assert q.source == ("RBI Table 112" if state in CONSTRUCTION_WAGE else "MGNREGS proxy")
    assert q==building_quote(replace(f,pincode="834006",investable_inr=20000),2)
    e=guided_estimate(f,2)
    assert e.area_sqft==850 and e.total_inr==q.total==sum(st.cost_inr for st in e.stages)
    assert len(e.stages)==5 and min(st.cost_inr for st in e.stages)>0


def test_reference_examples():
    f=Facts(state="Jharkhand",floor_sqft=250)
    assert [building_quote(replace(f,place_kind=k),1).total for k in BANDS]==[297500,345000,495000]
    assert building_quote(replace(f,state="Unknown",place_kind="city"),1).source=="India baseline"


@pytest.mark.parametrize("area",["0","-100","300.5","10,001","125 sqm","3 acres","300 x 500","5e3","20000"])
def test_reject_bad_areas(area):
    assert not answer_for("floor_sqft",area)


def test_cost_flow(env):
    svc,g=env
    _intake(g)
    say(g,button="scheme:SELF")
    for sample in [b"AADHAAR",b"LAND2",b"PANCARD"]:
        say(g,image=sample)
    say(g,button="cost:start")
    say(g,"Ranchi")
    say(g,"834006")
    say(g,"kasba")
    assert case(svc).facts_pending["_ask"]=="floor_sqft"
    say(g,"-100")
    assert not case(svc).facts.floor_sqft
    say(g,"How is house cost being approximated?")
    assert case(svc).facts_pending["_ask"]=="floor_sqft"
    say(g,"375 sq ft")
    out=say(g,"2")
    c=case(svc)
    data=out.replies[0]["data"]
    assert data["place_kind"]=="town" and data["area_sqft"]==750
    assert svc.cost(c).total_inr==data["total_inr"]==sum(r.cost_inr for r in svc.cash(c).rows)
    assert "Jharkhand" in texts(say(g,"How is house cost being approximated?"))
    assert "₹620" not in texts(out)
    assert say(g,button="cost:city").replies[0]["kind"]=="error"
    say(g,"change location to Kochi city, Ernakulam, Kerala")
    say(g,"yes")
    c=case(svc)
    assert not (c.facts.place_kind or c.facts.floor_sqft or svc.cost(c))
