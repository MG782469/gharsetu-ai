"""Demo cases for the dashboard: Ramesh (name mismatch) and Sunita (land in late father-in-law's name).

Synthetic people and documents only (see demo_assets/). Consent is recorded as "demo seed".
"""
from __future__ import annotations

from dataclasses import replace

from app.domain.models import DocFields, Facts

BASE = dict(state="JH", district="Ranchi", house_condition="kutcha", rooms=1, has_motor_vehicle=False,
            has_mech_farm_equipment=False, kcc_limit_inr=0, govt_employee_in_family=False,
            govt_registered_nonfarm_enterprise=False, pays_income_tax=False, pays_professional_tax=False,
            prior_housing_benefit=False)
RAMESH = Facts(applicant_name="Ramesh Lal", land_acres_irrigated=2.0, land_acres_unirrigated=0.0,
               savings_inr=40000, max_member_income_month_inr=9000, **BASE)
SUNITA = Facts(applicant_name="Sunita Devi", land_acres_irrigated=0.0, land_acres_unirrigated=1.5,
               savings_inr=15000, max_member_income_month_inr=6000, **BASE)


def _fresh(svc, key: str) -> str:
    if svc.space.get():
        key = svc.space.get() + ":" + key
    c = svc.get_or_create("demo", key)
    if c.facts.applicant_name or c.documents:
        c = svc.reset_demo(c.id)
    return c.id


def seed(svc) -> list[str]:
    """Create (or recreate) the two demo cases. Returns [ramesh_id, sunita_id]."""
    r = _fresh(svc, "seed-ramesh")
    svc.record_consent(r, "demo seed")
    svc.update_facts(r, replace(RAMESH), "seed")
    svc.run_screening(r)
    svc.add_document(r, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "/samples/aadhaar_sample.png")
    svc.add_document(r, DocFields("land_record", name="Ramesh Kumar", khata_no="112", plot_no="457",
                                  area="2.00 acre", village="Sundarpur", owner_status="self", confidence=0.9),
                     "/samples/land_record_mismatch.png")

    s = _fresh(svc, "seed-sunita")
    svc.record_consent(s, "demo seed")
    svc.update_facts(s, replace(SUNITA), "seed")
    svc.run_screening(s)
    svc.add_document(s, DocFields("aadhaar", name="Sunita Devi", confidence=0.95), "/samples/aadhaar_sunita.png")
    svc.add_document(s, DocFields("land_record", name="Late Bhola Mahto", khata_no="87", plot_no="233",
                                  area="1.50 acre", village="Sundarpur", owner_status="deceased_relative", confidence=0.9),
                     "/samples/land_record_sunita.png")
    return [r, s]


def bootstrap(svc, llm) -> dict:
    """On server start: load the scheme source notes, and seed demo cases into an empty store."""
    from app.ai.rag import ingest
    chunks = ingest(svc.repo, llm)
    seeded = 0 if svc.repo.list_cases() else len(seed(svc))
    return {"chunks": chunks, "seeded": seeded}
