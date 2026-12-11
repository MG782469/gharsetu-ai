from datetime import datetime

from app.domain.models import BlockerType, DocFields, new_case
from app.domain.plan import complete, initial_plan, make_blocker, raise_blocker
from tests.fixtures_facts import ramesh

NOW = datetime(2026, 12, 11, 10, 0)


def ramesh_case(after="mismatch"):
    c = new_case("ramesh", "web", None)
    c.consent_at, c.facts = NOW, ramesh()
    tasks = initial_plan()
    for k in ["consent", "land_details", "collect_documents", "scheme_screening"]:
        tasks = complete(tasks, k).tasks
    c.documents = [DocFields("aadhaar", name="Ramesh Lal", confidence=0.95),
                   DocFields("land_record", name="Ramesh Kumar", khata_no="112", plot_no="457", area="2.00 acre",
                             village="Sundarpur", confidence=0.9)]
    if after == "mismatch":
        tasks = raise_blocker(tasks, "verify_names", make_blocker(BlockerType.DOCUMENT_MISMATCH,
                              {"a": "Ramesh Lal", "b": "Ramesh Kumar"}), NOW).tasks
    else:
        tasks = complete(tasks, "verify_names").tasks
    c.tasks = tasks
    return c
