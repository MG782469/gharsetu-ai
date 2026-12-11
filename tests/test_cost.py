from app.domain.cost import RATE_TABLE, estimate


def test_ramesh_two_room():
    e = estimate("2_room_basic")
    assert e.total_inr == 155000
    assert [s.cost_inr for s in e.stages] == [30000, 35000, 30000, 25000, 35000]
    assert e.label == "indicative"
    assert [s.index for s in e.stages] == [1, 2, 3, 4, 5]


def test_three_floor_ramesh():
    assert estimate("multi_floor", floors=3).total_inr == 1500000


def test_aay_default_is_31_sq_m():
    e = estimate("aay_3_room_kitchen")
    assert e.area_sqft == 334
    assert sum(s.cost_inr for s in e.stages) == e.total_inr


def test_material_multiplier_and_rounding():
    e = estimate("2_room_basic", material="fly_ash")
    assert e.total_inr == round(155000 * 0.93 / 100) * 100
    assert sum(s.cost_inr for s in e.stages) == e.total_inr
    assert all(s.cost_inr % 100 == 0 for s in e.stages[:-1])


def test_stages_have_labour_and_materials():
    for s in estimate("2_room_basic").stages:
        assert s.labour_days > 0 and s.materials_hi and s.name_hi


def test_rate_table_labelled_indicative():
    assert all(v["label"] == "indicative" for v in RATE_TABLE.values())
