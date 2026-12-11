from datetime import datetime

from app.domain.models import Blocker, BlockerType, TaskStatus
from app.domain.plan import (BLOCKER_TEMPLATES, TASK_KEYS, clear_blocker, complete, initial_plan, make_blocker,
                             next_task, open_blockers, raise_blocker)

NOW = datetime(2026, 12, 11, 10, 0)


def status(tasks):
    return {t.key: t.status for t in tasks}


def done_through(tasks, last_key):
    for key in TASK_KEYS[: TASK_KEYS.index(last_key) + 1]:
        tasks = complete(tasks, key).tasks
    return tasks


def test_initial_plan_order_and_deps():
    tasks = initial_plan()
    assert [t.key for t in tasks] == TASK_KEYS
    deps = {t.key: t.depends_on for t in tasks}
    assert deps["scheme_screening"] == ["land_details"]
    assert set(deps["choose_scheme"]) == {"scheme_screening", "verify_names"}
    assert deps["cost_plan"] == ["land_details"]
    assert set(deps["funding_plan"]) == {"cost_plan", "choose_scheme"}
    assert {t.owner for t in tasks if t.key.startswith("stage_")} == {"mason"}
    assert next(t for t in tasks if t.key == "apply").owner == "janai_cafe"


def test_mismatch_pauses_dependents_only():
    tasks = done_through(initial_plan(), "collect_documents")
    ch = raise_blocker(tasks, "verify_names", make_blocker(BlockerType.DOCUMENT_MISMATCH, {"a": "Ramesh Kumar", "b": "Ramesh Lal"}), NOW)
    s = status(ch.tasks)
    assert s["verify_names"] == TaskStatus.BLOCKED
    assert s["fix_document_mismatch"] == TaskStatus.TODO
    for key in ["choose_scheme", "funding_plan", "apply", "stage_1", "stage_5"]:
        assert s[key] == TaskStatus.PAUSED, key
    assert s["scheme_screening"] != TaskStatus.PAUSED and s["cost_plan"] != TaskStatus.PAUSED
    assert ch.created == ["fix_document_mismatch"]
    fix = next(t for t in ch.tasks if t.key == "fix_document_mismatch")
    assert fix.corrective_for == "verify_names" and fix.owner == "panchayat"
    assert fix.due_at == datetime(2026, 12, 14, 10, 0)


def test_clear_unpauses_and_describes():
    tasks = done_through(initial_plan(), "collect_documents")
    tasks = raise_blocker(tasks, "verify_names", make_blocker(BlockerType.DOCUMENT_MISMATCH, {}), NOW).tasks
    ch = clear_blocker(tasks, BlockerType.DOCUMENT_MISMATCH, NOW)
    s = status(ch.tasks)
    assert s["fix_document_mismatch"] == TaskStatus.DONE
    assert s["verify_names"] == TaskStatus.TODO
    assert s["choose_scheme"] == TaskStatus.TODO and s["stage_5"] == TaskStatus.TODO
    assert "verify_names" in ch.closed or "fix_document_mismatch" in ch.closed
    assert "Pehle" in ch.diff_hi and "Ab" in ch.diff_hi


def test_double_raise_noop():
    tasks = done_through(initial_plan(), "collect_documents")
    b = make_blocker(BlockerType.DOCUMENT_MISMATCH, {})
    once = raise_blocker(tasks, "verify_names", b, NOW).tasks
    twice = raise_blocker(once, "verify_names", b, NOW)
    assert twice.created == [] and len(twice.tasks) == len(once)


def test_next_task_prefers_corrective():
    tasks = done_through(initial_plan(), "collect_documents")
    tasks = raise_blocker(tasks, "verify_names", make_blocker(BlockerType.DOCUMENT_MISMATCH, {}), NOW).tasks
    assert next_task(tasks).key == "fix_document_mismatch"
    assert [t.key for t in open_blockers(tasks)] == ["verify_names"]


def test_payment_delay_on_stage_3_pauses_4_5():
    tasks = done_through(initial_plan(), "stage_2")
    ch = raise_blocker(tasks, "stage_3", make_blocker(BlockerType.PAYMENT_DELAY, {}), NOW)
    s = status(ch.tasks)
    assert s["stage_4"] == TaskStatus.PAUSED and s["stage_5"] == TaskStatus.PAUSED
    assert s["stage_2"] == TaskStatus.DONE
    assert "fix_payment_delay" in s


def test_templates_cover_all_blockers():
    assert set(BLOCKER_TEMPLATES) == set(BlockerType)
    assert BLOCKER_TEMPLATES[BlockerType.OFFICE_UNAVAILABLE]["owner"] == "janai_cafe"
    assert "malikana tay nahi" in BLOCKER_TEMPLATES[BlockerType.OWNER_NOT_APPLICANT]["fix_hi"]
