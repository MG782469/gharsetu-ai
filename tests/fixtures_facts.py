from dataclasses import replace

from app.domain.models import Facts

RAMESH = Facts(
    applicant_name="Ramesh Lal", state="JH", district="Ranchi", land_acres_irrigated=2.0,
    land_acres_unirrigated=0.0, savings_inr=40000, house_condition="kutcha", rooms=1,
    has_motor_vehicle=False, has_mech_farm_equipment=False, kcc_limit_inr=0,
    govt_employee_in_family=False, govt_registered_nonfarm_enterprise=False,
    max_member_income_month_inr=9000, pays_income_tax=False, pays_professional_tax=False,
    prior_housing_benefit=False,
)


def ramesh(**changes):
    return replace(RAMESH, **changes)
