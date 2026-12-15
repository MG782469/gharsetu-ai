from app.domain.cashflow import funding_options, scheme_inflows, simulate

RAMESH_COSTS = [30000, 35000, 30000, 25000, 35000]


def test_ramesh_cashflow():
    p = simulate(40000, RAMESH_COSTS, scheme_inflows("PMAY-G"))
    assert [r.balance_inr for r in p.rows] == [10000, -25000, -35000, -20000, 5000]
    assert [r.shortfall_inr for r in p.rows] == [0, 25000, 35000, 20000, 0]
    assert p.max_shortfall_inr == 35000 and p.max_shortfall_stage == 3
    assert p.final_balance_inr == 5000
    assert any("assumption" in a for a in p.assumptions)


def test_payment_delay_worsens():
    p = simulate(40000, RAMESH_COSTS, scheme_inflows("PMAY-G", delay_stage=3))
    assert p.rows[2].balance_inr == -55000
    assert p.max_shortfall_inr >= 55000


def test_delay_of_the_last_instalment_is_money_missing_at_the_end():
    # it used to be ignored, so a late final payment never showed up as a gap
    assert scheme_inflows("PMAY-G", delay_stage=5) == [0, 0, 20000, 40000, 0]
    assert simulate(40000, RAMESH_COSTS, scheme_inflows("PMAY-G", delay_stage=5)).rows[-1].shortfall_inr == 55000


def test_aay_inflows_total_two_lakh():
    assert sum(scheme_inflows("AAY")) == 200000


def test_funding_options_cover_gap():
    opts = {o["key"]: o for o in funding_options(simulate(40000, RAMESH_COSTS, scheme_inflows("PMAY-G")))}
    assert opts["shg_loan"]["effect_inr"] == 35000
    assert {"reschedule_stage", "shg_loan", "own_labour"} <= set(opts)
    assert all(o["label"] == "assumption" for o in opts.values())


def test_no_gap_no_options():
    p = simulate(200000, RAMESH_COSTS, scheme_inflows("PMAY-G"))
    assert p.max_shortfall_inr == 0 and p.max_shortfall_stage is None
    assert funding_options(p) == []
