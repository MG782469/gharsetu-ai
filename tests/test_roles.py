"""Role phones: each person in a family's housing journey sees only their part, enforced on the server."""
import json

from app.demo_seed import seed
from app.domain.models import BlockerType, DocFields
from app.domain.plan import open_blockers
from tests.test_api import make


def login(c, role):
    code = c.post("/api/role/login", json={"role": role}).json()["demo_code"]
    tok = c.post("/api/role/verify", json={"role": role, "code": code}).json()["token"]
    return {"X-Role-Token": tok}


def inbox(c, role):
    return c.get("/api/role/inbox", headers=login(c, role)).json()


def web_case_with_mismatch(c, app, sid="fam-1"):
    """A family chatting on the web whose Aadhaar and land record names differ."""
    c.post("/api/channel/inbound", json={"msg_id": "c1", "button_id": "consent:yes"}, headers={"X-Session-Id": sid})
    svc = app.state.service
    cid = svc.repo.get_case_by_phone(svc.case_key("web", sid)).id
    svc.add_document(cid, DocFields("aadhaar", name="Ramesh Lal", confidence=0.95), "a.png")
    svc.add_document(cid, DocFields("land_record", name="Ramesh Kumar", village="Sundarpur", owner_status="self",
                                    confidence=0.9), "l.png")
    return cid


def test_roles_list_names_every_phone_and_what_it_sees(tmp_path):
    c, _, _ = make(tmp_path)
    r = c.get("/api/roles").json()
    keys = {x["role"] for x in r["roles"]}
    assert {"family", "operator", "panchayat", "block", "bank", "mason", "district"} <= keys
    assert all(x["phone"] and x["sees"] and x["label"] for x in r["roles"])


def test_a_role_phone_needs_its_one_time_code(tmp_path):
    c, _, _ = make(tmp_path)
    assert c.get("/api/role/inbox").status_code == 401
    assert c.get("/api/role/inbox", headers={"X-Role-Token": "panchayat.9999999999.bad"}).status_code == 401
    c.post("/api/role/login", json={"role": "panchayat"})
    assert c.post("/api/role/verify", json={"role": "panchayat", "code": "000000x"}).status_code == 401
    assert c.post("/api/role/login", json={"role": "nobody"}).status_code == 400
    assert c.get("/api/role/inbox", headers=login(c, "panchayat")).status_code == 200


def test_panchayat_sees_the_name_problem_but_not_money_or_phone(tmp_path):
    c, _, app = make(tmp_path)
    seed(app.state.service)
    x = inbox(c, "panchayat")
    text = json.dumps(x, ensure_ascii=False)
    assert "Ramesh Kumar" in text and "Sundarpur" in text and "Sunita Devi" in text
    assert "40000" not in text and "40,000" not in text and "phone_hash" not in text and "9000" not in text
    card = next(k for k in x["cards"] if "Ramesh" in k["title"])
    assert any(a["id"] == "fix_names" for a in card["actions"]) and card["hidden"]


def test_panchayat_fix_clears_the_blocker_and_tells_the_family(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    svc = app.state.service
    assert any(t.blocker.type == BlockerType.DOCUMENT_MISMATCH for t in open_blockers(svc.repo.get_case(cid).tasks))
    r = c.post(f"/api/role/cases/{cid}/act", json={"action": "fix_names"}, headers=login(c, "panchayat"))
    assert r.status_code == 200 and r.json()["ok"]
    assert not open_blockers(svc.repo.get_case(cid).tasks)
    msgs = c.get("/api/channel/poll", headers={"X-Session-Id": "fam-1"}).json()["replies"]
    assert any("Panchayat" in m["text"] and "SIMULATED" in m["text"] for m in msgs)
    assert any(e.type == "ROLE_ACTION" and e.actor == "panchayat" for e in svc.repo.events(cid, 50))


def test_a_role_cannot_take_another_roles_action(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    r = c.post(f"/api/role/cases/{cid}/act", json={"action": "fix_names"}, headers=login(c, "mason"))
    assert r.status_code == 403
    assert open_blockers(app.state.service.repo.get_case(cid).tasks)


def test_bank_sees_the_passport_only_after_the_family_says_haan(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    bank = login(c, "bank")
    card = next(k for k in c.get("/api/role/inbox", headers=bank).json()["cards"] if k["case_id"] == cid)
    assert "readiness" not in json.dumps(card).lower() and [a["id"] for a in card["actions"]] == ["request_pack"]
    assert c.post(f"/api/role/cases/{cid}/act", json={"action": "request_pack"}, headers=bank).status_code == 200
    asks = c.get("/api/channel/poll", headers={"X-Session-Id": "fam-1"}).json()["replies"]
    btn = next(b["id"] for m in asks for b in m.get("buttons", []) if b["id"].startswith("approve:share_readiness_pack"))
    c.post("/api/channel/inbound", json={"msg_id": "y1", "button_id": btn}, headers={"X-Session-Id": "fam-1"})
    card = next(k for k in c.get("/api/role/inbox", headers=bank).json()["cards"] if k["case_id"] == cid)
    assert any(r[0] == "Readiness" for r in card["rows"]) and any(a["id"] == "passport" for a in card["actions"])
    p = c.post(f"/api/role/cases/{cid}/act", json={"action": "passport"}, headers=bank).json()
    assert "/v/" in p["short_url"]


def test_district_sees_counts_and_no_names(tmp_path):
    c, _, app = make(tmp_path)
    seed(app.state.service)
    x = inbox(c, "district")
    text = json.dumps(x, ensure_ascii=False)
    assert "Ramesh" not in text and "Sunita" not in text and "Sundarpur" not in text
    assert any(r[0] == "Cases" and r[1] == "2" for r in x["cards"][0]["rows"])


def test_mason_sends_a_stage_photo_that_is_checked(tmp_path):
    c, _, app = make(tmp_path)
    cid = web_case_with_mismatch(c, app)
    svc = app.state.service
    c.post(f"/api/role/cases/{cid}/act", json={"action": "fix_names"}, headers=login(c, "panchayat"))
    case = svc.repo.get_case(cid)
    from app.domain.models import TaskStatus
    for t in case.tasks:  # construction has started for this family
        if not t.key.startswith("stage_"):
            t.status = TaskStatus.DONE
    svc.repo.save_case(case, case.version)
    mason = login(c, "mason")
    assert any(k["case_id"] == cid for k in c.get("/api/role/inbox", headers=mason).json()["cards"])
    r = c.post(f"/api/role/cases/{cid}/photo", files={"file": ("s.png", b"not-a-photo", "image/png")}, headers=mason)
    assert r.status_code == 200 and r.json()["ok"] is False  # unreadable photo: asked again, nothing recorded
    assert c.post(f"/api/role/cases/{cid}/photo", files={"file": ("s.png", b"x", "image/png")},
                  headers=login(c, "bank")).status_code == 403


def test_demo_reset_restores_the_demo_families_and_my_chat_but_not_other_visitors(tmp_path):
    c, _, app = make(tmp_path)
    svc = app.state.service
    mine = web_case_with_mismatch(c, app, sid="me")
    other = web_case_with_mismatch(c, app, sid="another-judge")
    seed(svc)
    r = c.post("/api/demo/reset-all", headers={"X-Session-Id": "me"})
    assert r.status_code == 200 and r.json()["erased"] == 3  # Ramesh, Sunita and my own chat
    left = {x.id for x in svc.repo.list_cases()}
    assert mine not in left and other in left
    names = sorted(x.facts.applicant_name for x in svc.repo.list_cases() if x.channel == "demo")
    assert names == ["Ramesh Lal", "Sunita Devi"]
    assert c.post("/api/demo/reset-all").status_code == 429  # once a minute


def test_panchayat_succession_clears_sunitas_owner_blocker(tmp_path):
    c, _, app = make(tmp_path)
    _, sunita = seed(app.state.service)
    svc = app.state.service
    assert any(t.blocker.type == BlockerType.OWNER_NOT_APPLICANT for t in open_blockers(svc.repo.get_case(sunita).tasks))
    r = c.post(f"/api/role/cases/{sunita}/act", json={"action": "succession"}, headers=login(c, "panchayat"))
    assert r.status_code == 200
    assert not open_blockers(svc.repo.get_case(sunita).tasks)
    assert not any(k["case_id"] == sunita for k in inbox(c, "panchayat")["cards"])  # nothing left for the Panchayat
