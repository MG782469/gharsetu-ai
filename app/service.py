"""CaseService: the only writer of case state. Every change is versioned, audited and voids stale approvals."""
from __future__ import annotations

import hashlib
from contextvars import ContextVar
import json
import uuid
from copy import deepcopy
from dataclasses import fields as dc_fields
from datetime import datetime
from typing import Callable

from app.domain import approval as appr
from app.domain import audit
from app.domain.amounts import format_inr
from app.domain.cashflow import (FUNDING_KEYS, CashPlan, format_choices, funding_options, loan_needed, loan_sanctioned, money_arranged, parse_choices,
                                   plan_with, scheme_inflows, simulate)
from app.domain.cost import CostEstimate, estimate, guided_estimate
from app.domain.followups import Followup, due, schedule_for, stalled_stage
from app.domain.models import BlockerType, Case, DocFields, Event, Facts, TaskStatus, new_case
from app.domain.names import name_match
from app.domain.passport import Passport, build_passport
from app.domain.plan import PlanChange, clear_blocker, complete, initial_plan, make_blocker, raise_blocker
from app.domain.readiness_pack import ReadinessPack, build_pack
from app.domain.catalog import eligible_choice, selected_results, CORE, HILLS
from app.domain.states import state_code
from app.domain.rules.engine import ScreeningResult, screen_all
from app.domain.states import STATE_CODES, state_code  # noqa: F401  (STATE_CODES re-exported)
from app.storage.repo import dumps

FAULTS = {"name_mismatch", "office_unavailable", "instalment_late"}
_SCREEN_FIELDS = {f.name for f in dc_fields(Facts)} - {"applicant_name", "district", "savings_inr",
                                                         "desired_house_type", "desired_floors", "floor_sqft", "place_kind", "pincode", "site_address"}


APPLY = "submit_scheme_application"
SHARE = "share_readiness_pack"
NAMED_DOCS = {"aadhaar", "land_record", "pan_card", "caste_certificate"}  # documents that carry the applicant's name
REVIEW = "request_eligibility_review"
REPEATABLE = {SHARE, REVIEW}  # done again, with a fresh "Haan", each time the case changes


class NotReady(ValueError):
    """The action's task still waits on unfinished or blocked work."""


NOTICE_VERSION = "2026-12-11"  # the consent text version a family agreed to
PURPOSES = ["housing_case", "scheme_screening", "document_check", "follow_up"]


class CaseService:
    def __init__(self, repo, files, clock: Callable[[], datetime] = datetime.now, salt: str = ""):
        self.repo, self.files, self.clock, self._salt = repo, files, clock, salt
        self.space = ContextVar("demo_space", default="")

    def visible_cases(self):
        return self.repo.list_cases(space=self.space.get())

    def case_key(self, channel: str, sender: str) -> str:
        """Stable, non-reversible key for a sender; the raw phone number is never stored."""
        return hashlib.sha256(f"{channel}:{sender}:{self._salt}".encode()).hexdigest()

    def log(self, case_id: str, type_: str, payload: dict | None = None) -> None:
        self._event(case_id, type_, payload)

    def set_pending(self, case_id: str, **items) -> Case:
        """Conversation state (read-back facts, awaited approval, last question). Not a case change: no version bump."""
        c = self._load(case_id)
        for k, v in items.items():
            if v is None:
                c.facts_pending.pop(k, None)
            else:
                c.facts_pending[k] = v
        self.repo.save_case(c, c.version)
        return c

    # ---------- internals ----------
    def _load(self, case_id: str) -> Case:
        c = self.repo.get_case(case_id)
        if c is None:
            raise KeyError(case_id)
        return c

    def _event(self, case_id: str, type_: str, payload: dict | None = None, actor: str = "agent") -> Event:
        e = Event(case_id, self.clock(), actor, type_, json.loads(dumps(payload or {})))  # as it will read back
        e.payload = audit.seal(e, audit.head_of(self.repo.events_in_order(case_id, last_only=True)))
        self.repo.append_event(e)
        return e

    def verify_audit(self, case_id: str) -> dict:
        return audit.verify(self.repo.events_in_order(case_id))

    def _settle(self, case: Case) -> None:
        """Finish tasks whose decision was taken earlier while they were waiting on a dependency (in DAG order)."""
        types = {d.doc_type for d in case.documents}
        if "land_record" in types or case.facts.build_location:
            self._complete_if_ready(case, "land_details")
        if {"aadhaar", "land_record"} <= types:
            self._complete_if_ready(case, "collect_documents")
        if self._status(case, "scheme_screening") != TaskStatus.DONE and case.scheme_choice and any(
                e.type == "SCREENED" for e in self.repo.events(case.id, 200)):
            self._complete_if_ready(case, "scheme_screening")  # the family was shown the result and chose
        if {"aadhaar", "land_record"} <= types and self._status(case, "verify_names") == TaskStatus.TODO:
            self._check_names(case)  # a blocker was just cleared: names decide again
        if case.scheme_choice:
            self._complete_if_ready(case, "choose_scheme")
        if case.house_type:
            self._complete_if_ready(case, "cost_plan")
        if case.house_type and case.funding_choice:
            self._complete_if_ready(case, "funding_plan")  # money option chosen while names were blocked
        if any(a == APPLY for a, _ in self.repo.executed(case.id)):
            self._complete_if_ready(case, "apply")

    def _commit(self, case: Case, before_version: int, changed: bool = True) -> Case:
        self._settle(case)
        if changed and self._status(case, "funding_plan") == TaskStatus.DONE and self._status(case, "apply") != TaskStatus.DONE:
            self._sync_funding_gap(case)
        if changed:
            case.version = before_version + 1
            approvals = self.repo.approvals(case.id)
            if any(a.voided_at is None for a in approvals):
                self.repo.save_approvals(case.id, appr.void_all(approvals, self.clock()))
                self._event(case.id, "APPROVALS_VOIDED", {"new_version": case.version})
        self.repo.save_case(case, before_version)
        self._refresh_followups(case)
        return case

    def _refresh_followups(self, case: Case) -> None:
        existing = self.repo.followups(case.id)
        sent = [f for f in existing if f.sent_at]
        sent_keys = {(f.kind, f.payload.get("task"), f.payload.get("stage")) for f in sent}
        fresh = [f for f in schedule_for(case, self.clock())
                 if (f.kind, f.payload.get("task"), f.payload.get("stage")) not in sent_keys]
        self.repo.save_followups(case.id, sent + fresh)

    def _status(self, case: Case, key: str):
        return next((t.status for t in case.tasks if t.key == key), None)

    def _apply_ready(self, case: Case) -> bool:
        return self.review_ready(case) and any(
            r.scheme == case.scheme_choice and r.status == "POTENTIAL_MATCH" and not r.unknown_fields
            for r in screen_all(case.facts))

    def review_ready(self, case: Case) -> bool:
        idx = {t.key: t for t in case.tasks}
        t = idx.get("apply")
        return (self.funding_state(case)["arranged"] and self._status(case, "verify_names") == TaskStatus.DONE
                and self._status(case, "scheme_screening") == TaskStatus.DONE
                and bool(t) and t.status == TaskStatus.TODO and all(
            idx[d].status == TaskStatus.DONE for d in t.depends_on if d in idx))

    def done_versions(self, case_id: str, action: str) -> set[int]:
        """Case versions at which an action was carried out (from the audit log, so repeats are seen too)."""
        return {e.payload.get("version") for e in self.repo.events_in_order(case_id)
                if e.type == "ACTION_SIMULATED" and e.payload.get("action") == action} | {
            v for a, v in self.repo.executed(case_id) if a == action}

    def _guard(self, case: Case, action: str) -> None:
        if action in REPEATABLE:  # sharing is consent for what the case says now: a changed case asks again
            if case.version in self.done_versions(case.id, action):
                raise appr.AlreadyExecuted(action, case.version)
        elif self.done_versions(case.id, action):
            raise appr.AlreadyExecuted(action, case.version)
        if action == REVIEW and (case.scheme_choice not in CORE or not self.review_ready(case) or self._apply_ready(case)):
            raise NotReady(action)
        if action == APPLY and not self._apply_ready(case):
            raise NotReady(action)

    def _complete_if_ready(self, case: Case, key: str) -> bool:
        idx = {t.key: t for t in case.tasks}
        t = idx.get(key)
        if not t or t.status in (TaskStatus.DONE, TaskStatus.BLOCKED):
            return False
        if all(idx[d].status == TaskStatus.DONE for d in t.depends_on if d in idx):
            case.tasks = complete(case.tasks, key).tasks
            return True
        return False

    def _apply_change(self, case: Case, ch: PlanChange) -> None:
        case.tasks = ch.tasks
        if ch.created or ch.paused:
            self._event(case.id, "BLOCKER_RAISED", {"created": ch.created, "paused": ch.paused, "diff_hi": ch.diff_hi})
        if ch.closed and ch.diff_hi:
            self._event(case.id, "REPLANNED", {"closed": ch.closed, "unpaused": ch.unpaused, "diff_hi": ch.diff_hi})

    # ---------- case lifecycle ----------
    def get_or_create(self, channel: str, key: str) -> Case:
        c = self.repo.get_case_by_phone(key)
        if c:
            return c
        c = new_case("case-" + uuid.uuid4().hex[:10], channel, key)
        c.demo_space = self.space.get()
        c.tasks = initial_plan()
        self.repo.save_case(c, 0)
        self._event(c.id, "CASE_OPENED", {"channel": channel})
        return c

    def record_consent(self, case_id: str, by: str) -> Case:
        c = self._load(case_id)
        v = c.version
        c.consent_at = self.clock()
        c.tasks = complete(c.tasks, "consent").tasks
        self._event(c.id, "CONSENT", {"by": by}, actor=by)
        self.repo.add_consent_entry(c.id, c.consent_at, "GIVEN",
                                    {"by": by, "notice_version": NOTICE_VERSION, "purposes": PURPOSES, "channel": c.channel})
        return self._commit(c, v)

    def consent_ledger(self, case_id: str) -> list[dict]:
        return self.repo.consent_entries(case_id)

    def erase_case(self, case_id: str, by: str = "family") -> dict:
        """DPDP erasure: the case, its events, approvals, follow-ups, documents and passport codes are deleted.
        Only a ledger line with counts and a reference remains, as proof the request was honoured."""
        c = self.repo.get_case(case_id)
        if c is None:
            raise KeyError(case_id)
        n_files = self.files.delete_case(case_id)
        n_events = len(self.repo.events_in_order(case_id))
        self.repo.delete_case(case_id)
        ref = "ERASE-" + hashlib.sha256(f"{case_id}:{self.clock().isoformat()}".encode()).hexdigest()[:8].upper()
        out = {"reference": ref, "by": by, "files_deleted": n_files, "events_deleted": n_events,
               "documents_deleted": len(c.documents)}
        self.repo.add_consent_entry(case_id, self.clock(), "ERASED", out)
        return out

    def update_facts(self, case_id: str, facts: Facts, source: str) -> PlanChange:
        c = self._load(case_id)
        v = c.version
        old = c.facts
        if facts.state:
            facts.state = state_code(facts.state)
        from app.domain.places import place_text
        for key in ("build_location", "site_address", "district"):
            value = getattr(facts, key)
            if value is not None:
                setattr(facts, key, place_text(value, getattr(old, key)) or None)
        c.facts = c.facts.merge(facts)
        changed_fields = [k for k, val in facts.to_dict().items() if val is not None and getattr(old, k) != val]
        if not changed_fields:
            return PlanChange(c.tasks)
        if source=="confirmed_move":
            # Keep the original file in case storage, but don't count it for the new plot.
            c.documents=[d for d in c.documents if d.doc_type!="land_record"]
            for blocker in (BlockerType.DOCUMENT_MISMATCH,BlockerType.OWNER_NOT_APPLICANT):
                c.tasks=clear_blocker(c.tasks,blocker,self.clock()).tasks
            for task in c.tasks:
                if task.key in ("verify_names","collect_documents"):
                    task.status=TaskStatus.TODO
            if self.name_problems(c):
                self._check_names(c)
            c.scheme_choice=None
            c.funding_choice=None
            c.house_type=None
            c.delay_stage=None
            c.facts.site_address=None
            c.facts.district=facts.district
            c.facts.pincode=None
            c.facts.desired_floors=None
            c.facts.place_kind=None
            c.facts.floor_sqft=None
            for key in ("_stage","_process","_checking","_await","_ask"):
                c.facts_pending.pop(key,None)
            for task in c.tasks:
                if task.key in ("scheme_screening","choose_scheme","cost_plan","funding_plan") and task.status==TaskStatus.DONE:
                    task.status=TaskStatus.TODO
            self._sync_funding_gap(c)
        if (c.facts.land_acres_irrigated is not None or c.facts.land_acres_unirrigated is not None
                or c.facts.build_location):
            self._complete_if_ready(c, "land_details")
        f = c.facts
        if f.household_income_month_inr is not None and f.max_member_income_month_inr is None \
                and f.household_income_month_inr <= 15000:
            # no member can earn more than the whole family: under the PMAY-G ₹15,000 line by arithmetic, not a guess
            c.facts = f.merge(Facts(max_member_income_month_inr=f.household_income_month_inr))
        if self._status(c, "scheme_screening") == TaskStatus.DONE and set(changed_fields) & _SCREEN_FIELDS:
            for t in c.tasks:
                if t.key == "scheme_screening":
                    t.status = TaskStatus.TODO
        if c.scheme_choice and not eligible_choice(c.facts, c.scheme_choice):
            for k in ("_stage","_process","_checking","_await"):
                c.facts_pending.pop(k,None)
            c.scheme_choice = None
            c.funding_choice = None
            for task in c.tasks:
                if task.key == "choose_scheme":
                    task.status = TaskStatus.TODO
        if "savings_inr" in changed_fields and facts.investable_inr is None and old.investable_inr is not None:
            # The previous contribution can include outside funds. Ask again instead of assuming it still holds.
            c.facts.investable_inr = None
            c.facts_pending["_reconfirm_contribution"] = True
        if facts.investable_inr is not None:
            c.facts_pending.pop("_reconfirm_contribution", None)
        if "build_location" in changed_fields and old.build_location:
            c.facts.place_kind = facts.place_kind
            c.facts.floor_sqft = facts.floor_sqft
            c.facts.site_address = facts.site_address
            c.facts.district = facts.district
            c.facts.pincode = facts.pincode
        if "site_address" in changed_fields and old.site_address and not facts.pincode:
            c.facts.pincode = None
        if set(changed_fields) & {"site_address", "build_location", "pincode", "desired_floors", "floor_sqft", "place_kind"} and c.house_type == "g_plus":
            c.facts_pending["_stage"] = "cost_asked"
            c.house_type = None
        if {"savings_inr", "investable_inr", "pincode", "build_location", "site_address", "desired_floors", "floor_sqft", "place_kind"} & set(changed_fields):
            # A changed budget needs a new quote. Never silently resize an approved loan.
            if not loan_sanctioned(c.funding_choice):
                choices = parse_choices(c.funding_choice)
                choices.pop("shg_loan", None)
                c.funding_choice = format_choices(choices) or None
        self._event(c.id, "FACTS_UPDATED", {"fields": changed_fields, "source": source})
        self._commit(c, v)
        return PlanChange(c.tasks)

    def photo_context(self, case_id: str) -> dict:
        """What the stage-photo check needs: the stage due next, earlier photo hashes, and the first site GPS."""
        c = self._load(case_id)
        done = {t.key for t in c.tasks if t.status == TaskStatus.DONE}
        expected = next((i for i in range(1, 6) if f"stage_{i}" not in done), None)
        prior = []
        for other in self.visible_cases():
            for d in other.documents:
                if d.doc_type == "stage_photo" and d.check and d.check.get("phash"):
                    prior.append({"case_id": other.id, "stage": d.stage, "phash": d.check["phash"]})
        site = next((tuple(d.check["gps"]) for d in c.documents if d.doc_type == "stage_photo" and d.check
                     and d.check.get("gps") and d.check.get("verdict") != "needs_review"), None)
        return {"expected_stage": expected, "prior": prior, "site": site}

    def accept_photo(self, case_id: str, phash: str, by: str = "worker") -> PlanChange:
        """A person looked at a flagged stage photo and accepts it: the stage counts as done."""
        c = self._load(case_id)
        v = c.version
        doc = next((d for d in c.documents if d.doc_type == "stage_photo" and d.check
                    and d.check.get("phash") == phash and d.check.get("verdict") == "needs_review"), None)
        if doc is None:
            raise KeyError(phash)
        doc.check = dict(doc.check, verdict="accepted_by_person", accepted_by=by)
        ch = clear_blocker(c.tasks, BlockerType.STAGE_STALLED, self.clock())
        self._apply_change(c, ch)
        self._complete_if_ready(c, f"stage_{doc.stage}")
        self._event(c.id, "PHOTO_ACCEPTED", {"stage": doc.stage, "by": by}, actor=by)
        self._commit(c, v)
        return ch

    def add_document(self, case_id: str, fields: DocFields, path: str, check=None, *, expected_version=None) -> PlanChange:
        c = self._load(case_id)
        if expected_version is not None and c.version != expected_version:
            raise ValueError("Photo review expired")
        v = c.version
        fields.path = path
        if check is not None:
            fields.check = check.to_dict()
        if fields.doc_type == "stage_photo" and fields.stage and check is not None and not check.accept:
            c.documents.append(fields)  # kept as evidence; the stage waits for a person
            self._event(c.id, "PHOTO_FLAGGED", {"stage": fields.stage, "reasons_hi": check.reasons_hi})
            self._commit(c, v)
            return PlanChange(c.tasks)
        if fields.doc_type == "stage_photo" and fields.stage:
            c.documents.append(fields)
            key = f"stage_{fields.stage}"
            ch = clear_blocker(c.tasks, BlockerType.STAGE_STALLED, self.clock())
            self._apply_change(c, ch)
            self._complete_if_ready(c, key)
            self._event(c.id, "DOCUMENT_ADDED", {"doc_type": "stage_photo", "stage": fields.stage})
            self._commit(c, v)
            return ch
        # A newer Aadhaar / land record replaces the old one; stage photos are evidence and are never replaced.
        c.documents = [d for d in c.documents if d.doc_type != fields.doc_type or d.doc_type == "stage_photo"] + [fields]
        self._event(c.id, "DOCUMENT_ADDED", {"doc_type": fields.doc_type, "confidence": fields.confidence})
        types = {d.doc_type for d in c.documents}
        change = PlanChange(c.tasks)
        if {"aadhaar", "land_record"} <= types:
            self._complete_if_ready(c, "collect_documents")
        if "aadhaar" in types and types & (NAMED_DOCS - {"aadhaar"}):
            change = self._check_names(c)
        self._commit(c, v)
        return change

    def name_problems(self, c: Case) -> list[dict]:
        """Every document whose name does not match the Aadhaar, with what to fix. Empty when all agree."""
        aad = next((d for d in c.documents if d.doc_type == "aadhaar"), None)
        if aad is None:
            return []
        out = []
        for d in c.documents:
            if d.doc_type not in NAMED_DOCS or d.doc_type == "aadhaar":
                continue
            if d.doc_type == "land_record" and d.owner_status in ("deceased_relative", "other"):
                out.append({"doc": d.doc_type, "kind": "owner", "aadhaar": aad.name, "other": d.name})
                continue
            m = name_match(aad.name, d.name)
            if not m.can_clear:
                out.append({"doc": d.doc_type, "kind": "name", "aadhaar": m.a, "other": m.b, "reason": m.reason, "review": m.result != "MISMATCH"})
        return out

    def _check_names(self, c: Case) -> PlanChange:
        """Aadhaar is the reference: the land record, PAN and caste certificate must carry the same name."""
        now = self.clock()
        problems = self.name_problems(c)
        owner = next((p for p in problems if p["kind"] == "owner"), None)
        if owner:
            ch = raise_blocker(c.tasks, "verify_names", make_blocker(
                BlockerType.OWNER_NOT_APPLICANT, {"land_owner": owner["other"], "applicant": owner["aadhaar"]}), now)
            self._apply_change(c, ch)
            return ch
        if problems:
            first = problems[0]
            ch = raise_blocker(c.tasks, "verify_names", make_blocker(
                BlockerType.DOCUMENT_MISMATCH, {"aadhaar": first["aadhaar"], first["doc"]: first["other"],
                                                "land_record": first["other"] if first["doc"] == "land_record" else None,
                                                "docs": [p["doc"] for p in problems], "reason": first.get("reason")}), now)
            self._apply_change(c, ch)
            return ch
        types = {d.doc_type for d in c.documents}
        if {"aadhaar", "land_record"} <= types:
            ch = clear_blocker(c.tasks, BlockerType.DOCUMENT_MISMATCH, now)
            ch2 = clear_blocker(ch.tasks, BlockerType.OWNER_NOT_APPLICANT, now)
            merged = PlanChange(ch2.tasks, closed=ch.closed + ch2.closed, unpaused=ch.unpaused + ch2.unpaused,
                                diff_hi=ch.diff_hi or ch2.diff_hi)
            self._apply_change(c, merged)
            self._complete_if_ready(c, "verify_names")
            return merged
        return PlanChange(c.tasks)

    # ---------- agents' decisions ----------
    def run_screening(self, case_id: str, final: bool = False) -> list[ScreeningResult]:
        """final: the family has been shown the result; facts still unknown are left to the Gram Sabha's check."""
        c = self._load(case_id)
        v = c.version
        results = screen_all(c.facts)
        changed = False
        if final or all(not r.unknown_fields for r in results):
            changed = self._complete_if_ready(c, "scheme_screening")
        self._event(c.id, "SCREENED", {r.scheme: r.status for r in results})
        self._commit(c, v, changed)
        return results

    def screening(self, case_id: str) -> list[ScreeningResult]:
        return screen_all(self._load(case_id).facts)

    def choose_scheme(self, case_id: str, scheme: str) -> PlanChange:
        c = self._load(case_id)
        v = c.version
        if not eligible_choice(c.facts, scheme):
            raise ValueError(f"scheme {scheme} not available for this case")
        if c.scheme_choice != scheme:
            if self._status(c, "apply") == TaskStatus.DONE:
                raise ValueError("Start a new case after submission")
            for k in ("_stage","_process","_checking","_await"):
                c.facts_pending.pop(k,None)
            c.delay_stage = None
            for t in c.tasks:
                if t.key == "funding_plan" and t.status == TaskStatus.DONE:
                    t.status = TaskStatus.TODO
            c.funding_choice = None  # other instalments: the money choices are made again
            if c.scheme_choice:
                c.house_type=None
                self._sync_funding_gap(c)
                for task in c.tasks:
                    if task.key=="cost_plan" and task.status==TaskStatus.DONE:
                        task.status=TaskStatus.TODO
        c.scheme_choice = scheme
        self._complete_if_ready(c, "choose_scheme")
        self._event(c.id, "SCHEME_CHOSEN", {"scheme": scheme}, actor="family")
        self._commit(c, v)
        return PlanChange(c.tasks)

    def plan_cost(self, case_id: str, house_type: str, floors: int = 1) -> CostEstimate:
        c = self._load(case_id)
        v = c.version
        est = guided_estimate(c.facts, floors) if house_type == "g_plus" \
            else estimate(house_type, floors=floors)
        if (c.house_type, c.floors) != (house_type, floors):
            c.funding_choice = None  # a loan sized for another house no longer fits
        c.house_type, c.floors = house_type, floors
        self._complete_if_ready(c, "cost_plan")
        self._event(c.id, "COST_PLANNED", {"house_type": house_type, "floors": floors, "total_inr": est.total_inr})
        self._commit(c, v)
        return est

    def cost(self, case: Case) -> CostEstimate | None:
        if not case.house_type:
            return None
        if case.house_type == "g_plus":
            return guided_estimate(case.facts, case.floors)
        return estimate(case.house_type, floors=case.floors)

    def _cash_inputs(self, case: Case):
        """Savings, stage costs and scheme instalments, or None. No scheme is assumed before the family picks one."""
        est = self.cost(case)
        own = case.facts.investable_inr if case.facts.investable_inr is not None else case.facts.savings_inr
        if case.facts_pending.get("_reconfirm_contribution") or not est or own is None or not eligible_choice(case.facts, case.scheme_choice):
            return None
        return (own, [s.cost_inr for s in est.stages],
                scheme_inflows(case.scheme_choice, delay_stage=case.delay_stage, high_region=state_code(case.facts.state) in HILLS))

    def base_cash(self, case: Case) -> CashPlan | None:
        """The plan before any funding choice: where the family's own money runs out."""
        inp = self._cash_inputs(case)
        return simulate(*inp) if inp else None

    def cash(self, case: Case) -> CashPlan | None:
        """The plan with the family's funding choices applied: this is the gap that is really left."""
        inp = self._cash_inputs(case)
        return plan_with(*inp, parse_choices(case.funding_choice),
                         sanctioned=loan_sanctioned(case.funding_choice), months=case.loan_months) if inp else None

    def _sync_funding_gap(self, c: Case) -> PlanChange:
        """The FUNDING_GAP blocker sits on the stage where the money first runs out, and only while it does."""
        plan, now = self.cash(c), self.clock()
        current = next((t for t in c.tasks if t.status == TaskStatus.BLOCKED and t.blocker
                        and t.blocker.type == BlockerType.FUNDING_GAP), None)
        if plan is None or not plan.first_shortfall_stage:
            if current is None:
                return PlanChange(c.tasks)
            ch = clear_blocker(c.tasks, BlockerType.FUNDING_GAP, now)
            self._apply_change(c, ch)
            return ch
        target = f"stage_{plan.first_shortfall_stage}"
        if self._status(c, target) in (TaskStatus.DONE, TaskStatus.BLOCKED) and not (current and current.key == target):
            return PlanChange(c.tasks)  # preserve independent delays and completed construction
        evidence = {"stage": plan.first_shortfall_stage, "shortfall_inr": plan.max_shortfall_inr,
                    "max_gap_stage": plan.max_shortfall_stage}
        if current is not None and current.key == target:
            current.blocker.evidence = evidence  # same stage, new amount
            return PlanChange(c.tasks)
        if current is not None:
            c.tasks = clear_blocker(c.tasks, BlockerType.FUNDING_GAP, now).tasks
        ch = raise_blocker(c.tasks, target, make_blocker(BlockerType.FUNDING_GAP, evidence), now)
        self._apply_change(c, ch)
        return ch

    def begin_private_build(self, case_id, version):
        c = self._load(case_id)
        if c.scheme_choice != "SELF" or version != c.version or not self.review_ready(c):
            return False
        self._complete_if_ready(c, "apply")
        self._event(c.id, "PRIVATE_BUILD_STARTED", {"version": version}, actor="family")
        self._commit(c, version)
        return True

    def plan_funding(self, case_id: str) -> CashPlan:
        c = self._load(case_id)
        v = c.version
        if not c.scheme_choice and self.cost(c) and (c.facts.savings_inr is not None or c.facts.investable_inr is not None):
            raise ValueError("choose a scheme first")
        plan = self.cash(c)
        if plan is None:
            raise ValueError("cost plan and savings needed first")
        self._sync_funding_gap(c)
        self._complete_if_ready(c, "funding_plan")
        self._event(c.id, "FUNDING_PLANNED", {"max_shortfall_inr": plan.max_shortfall_inr,
                                              "stage": plan.max_shortfall_stage,
                                              "first_shortfall_stage": plan.first_shortfall_stage})
        self._commit(c, v)
        return plan

    def funding_options(self, case_id: str) -> list[dict]:
        c = self._load(case_id)
        inp, plan = self._cash_inputs(c), self.cash(c)
        if not plan:
            return []
        return funding_options(plan, *inp, choices=parse_choices(c.funding_choice),
                               income_month_inr=self.repay_income(c))

    @staticmethod
    def repay_income(c: Case) -> int | None:
        """What a loan is repaid from: the whole family's monthly income, else the top earner's."""
        income = c.facts.household_income_month_inr
        return income if income is not None else c.facts.max_member_income_month_inr

    def funding_state(self, c: Case) -> dict:
        """Where the money stands: gap left in the plan, and whether a chosen SHG loan is only planned or sanctioned."""
        plan = self.cash(c)
        choices = parse_choices(c.funding_choice)
        loan = choices.get("shg_loan", 0)
        return {"pending_gap_inr": plan.pending_gap_inr if plan else None, "gap_inr": plan.max_shortfall_inr if plan else None, "loan_inr": loan,
                "loan_months": c.loan_months if loan else None,
                "loan_sanctioned": bool(loan) and loan_sanctioned(c.funding_choice),
                "arranged": money_arranged(plan, c.funding_choice)}

    def sanction_loan(self, case_id: str, by: str = "shg", *, expected_version: int | None = None) -> PlanChange:
        """The SHG / bank confirms the loan the family chose (simulated). Only then is the money arranged."""
        c = self._load(case_id)
        v = c.version
        choices = parse_choices(c.funding_choice)
        plan = self.cash(c)
        if expected_version is not None and (v != expected_version or v not in self.done_versions(c.id, SHARE)):
            raise ValueError("The case changed. Request fresh consent.")
        if not plan or plan.max_shortfall_inr:
            raise ValueError("review the revised funding plan before sanction")
        if not choices.get("shg_loan") or loan_sanctioned(c.funding_choice):
            raise ValueError("no SHG loan waiting for sanction")
        c.funding_choice = format_choices(choices, sanctioned=True)
        self._event(c.id, "LOAN_SANCTIONED", {"loan_inr": choices["shg_loan"], "months": c.loan_months, "by": by, "simulated": True}, actor=by)
        self._commit(c, v)
        return PlanChange(c.tasks)

    def choose_funding(self, case_id: str, option_key: str, *, months: int = 6, expected_version: int | None = None) -> PlanChange:
        """Add a money choice, re-run the plan with it, and keep the blocker unless no gap is left."""
        if months not in (6, 12) or (months == 12 and option_key != "shg_loan"):
            raise ValueError("Unsupported repayment term")
        if option_key not in FUNDING_KEYS:
            raise ValueError(f"unknown funding option {option_key!r}")
        c = self._load(case_id)
        v = c.version
        if expected_version is not None and v != expected_version:
            raise ValueError("Offer expired")
        inp = self._cash_inputs(c)
        if inp is None:
            raise ValueError("cost plan, savings and scheme needed first")
        choices = parse_choices(c.funding_choice)
        before = plan_with(*inp, choices)
        if not before.max_shortfall_inr or option_key in choices:
            raise ValueError("funding option is no longer available")
        if option_key == "shg_loan":
            c.loan_months = months
            choices["shg_loan"] = loan_needed(*inp, choices)
        else:
            choices.setdefault(option_key, 0)
        c.funding_choice = format_choices(choices, sanctioned=loan_sanctioned(c.funding_choice))
        after = plan_with(*inp, choices, months=c.loan_months)
        ch = self._sync_funding_gap(c)
        if after.max_shortfall_inr == 0 and "shg_loan" in choices:
            diff = (f"Pehle: kami {format_inr(before.max_shortfall_inr)} → plan mein kami nahi, lekin SHG loan "
                    f"{format_inr(choices['shg_loan'])} abhi sirf chuna gaya hai; SHG ki manzoori baaki.")
        elif after.max_shortfall_inr == 0:
            diff = f"Pehle: sabse badi kami {format_inr(before.max_shortfall_inr)} → Ab: koi kami nahi (assumption)."
        else:
            diff = (f"Pehle: kami {format_inr(before.max_shortfall_inr)} → Ab bhi kami {format_inr(after.max_shortfall_inr)}; "
                    f"stage {after.first_shortfall_stage} par paise khatam honge. Ek aur raasta chunna hoga.")
        ch.diff_hi = diff
        self._event(c.id, "FUNDING_CHOSEN", {"option": option_key, "remaining_gap_inr": after.max_shortfall_inr,
                                             "loan_inr": choices.get("shg_loan"), "months": c.loan_months if "shg_loan" in choices else None}, actor="family")
        self._commit(c, v)
        return ch

    def resolve_blocker(self, case_id: str, kind: BlockerType) -> PlanChange:
        c = self._load(case_id)
        v = c.version
        ch = clear_blocker(c.tasks, kind, self.clock())
        self._apply_change(c, ch)
        if kind == BlockerType.PAYMENT_DELAY:
            c.delay_stage = None
        self._commit(c, v, bool(ch.closed))
        return ch

    # ---------- approvals and actions ----------
    def approve(self, case_id: str, action: str, by: str, assisted_consent: bool = False):
        c = self._load(case_id)
        self._guard(c, action)
        a = appr.approve(c, self.repo.approvals(case_id), action, by, self.clock(), assisted_consent)
        self.repo.save_approvals(case_id, self.repo.approvals(case_id) + [a])
        self._event(case_id, "APPROVED", {"action": action, "version": c.version, "assisted": by == "worker"}, actor=by)
        return a

    def execute(self, case_id: str, action: str) -> appr.Receipt:
        c = self._load(case_id)
        v = c.version
        self._guard(c, action)
        executed = self.repo.executed(case_id)
        receipt = appr.execute(c, self.repo.approvals(case_id), executed, action, self.clock())
        first_time = not any(a == action for a, _ in executed)
        if not self.repo.mark_executed(case_id, action, receipt.case_version) and (first_time or action not in REPEATABLE):
            raise appr.AlreadyExecuted(action, receipt.case_version)  # another request won the race
        self._event(case_id, "ACTION_SIMULATED", {"action": action, "reference": receipt.reference,
                                                  "version": receipt.case_version, "label": receipt.label})
        changed = action == "submit_scheme_application" and self._complete_if_ready(c, "apply")
        self._commit(c, v, changed)
        return receipt

    def report_instalment(self, case_id: str, stage: int, received: bool) -> PlanChange:
        """Family's answer to the instalment follow-up. A late instalment re-plans the money."""
        c = self._load(case_id)
        v = c.version
        now = self.clock()
        self._event(c.id, "INSTALMENT_REPORTED", {"stage": stage, "received": received}, actor="family")
        if received:
            c.delay_stage = None
            ch = clear_blocker(c.tasks, BlockerType.PAYMENT_DELAY, now)
        else:
            c.delay_stage = stage
            ch = raise_blocker(c.tasks, f"stage_{stage}", make_blocker(BlockerType.PAYMENT_DELAY, {"stage": stage}), now)
        self._apply_change(c, ch)
        self._commit(c, v)
        return ch

    # ---------- demo controls ----------
    def inject_fault(self, case_id: str, kind: str) -> PlanChange:
        if kind not in FAULTS:
            raise ValueError(kind)
        c = self._load(case_id)
        v = c.version
        now = self.clock()
        before_tasks, before_delay = deepcopy(c.tasks), c.delay_stage
        if kind == "name_mismatch":
            ch = raise_blocker(c.tasks, "verify_names", make_blocker(BlockerType.DOCUMENT_MISMATCH, {"demo": True}), now)
        elif kind == "office_unavailable":
            target = "apply" if self._status(c, "apply") != TaskStatus.DONE else next(
                (f"stage_{i}" for i in range(1, 6) if self._status(c, f"stage_{i}") != TaskStatus.DONE), "stage_5")
            ch = raise_blocker(c.tasks, target, make_blocker(BlockerType.OFFICE_UNAVAILABLE, {"demo": True}), now)
        else:
            if self._status(c, "apply") == TaskStatus.DONE:
                stage = next((i for i in range(1, 6) if self._status(c, f"stage_{i}") != TaskStatus.DONE), 5)
            else:
                stage = 3
            c.delay_stage = stage
            ch = raise_blocker(c.tasks, f"stage_{stage}", make_blocker(BlockerType.PAYMENT_DELAY, {"stage": stage}), now)
        self._apply_change(c, ch)
        # The same blocker again changes nothing: no new version, so the family's current "Haan" stays valid.
        changed = c.tasks != before_tasks or c.delay_stage != before_delay
        self._event(c.id, "FAULT_INJECTED", {"kind": kind, "changed": changed}, actor="demo")
        self._commit(c, v, changed)
        return ch

    def time_skip(self, case_id: str, days: int) -> list[Followup]:
        c = self._load(case_id)
        v = c.version
        c.demo_clock_days += days
        self._event(c.id, "TIME_SKIP", {"days": days, "total": c.demo_clock_days}, actor="demo")
        self.repo.save_case(c, v)
        c.version = v
        self._refresh_followups(c)
        followups = self.repo.followups(c.id)
        fired = due(followups, self.clock(), c.demo_clock_days)
        for f in fired:
            f.sent_at = self.clock()
            self._event(c.id, "FOLLOWUP_SENT", {"kind": f.kind, **f.payload})
        self.repo.save_followups(c.id, followups)
        stage = stalled_stage(c, followups, self.clock(), c.demo_clock_days)
        if stage:
            ch = raise_blocker(c.tasks, f"stage_{stage}", make_blocker(BlockerType.STAGE_STALLED, {"stage": stage}),
                               self.clock())
            if ch.created or ch.paused:
                self._apply_change(c, ch)
                self._commit(c, v)
        return fired

    def due_followups(self) -> list[tuple[Case, Followup]]:
        out = []
        for c in self.repo.list_cases():
            fus = self.repo.followups(c.id)
            fired = due(fus, self.clock(), c.demo_clock_days)
            if fired:
                for f in fired:
                    f.sent_at = self.clock()
                    self._event(c.id, "FOLLOWUP_SENT", {"kind": f.kind, **f.payload})
                    out.append((c, f))
                self.repo.save_followups(c.id, fus)
        return out

    def reset_demo(self, case_id: str) -> Case:
        old = self.repo.get_case(case_id)
        self.repo.delete_case(case_id)
        c = new_case(case_id, old.channel if old else "web", old.phone_hash if old else None)
        c.demo_space = self.space.get()
        c.tasks = initial_plan()
        self.repo.save_case(c, 0)
        self._event(c.id, "CASE_OPENED", {"reset": True}, actor="demo")
        return c

    # ---------- views ----------
    def passport(self, case_id: str) -> Passport:
        c = self._load(case_id)
        return build_passport(c, selected_results(c,screen_all(c.facts)), self.cash(c), self.repo.events(case_id, 30))

    def pack(self, case_id: str) -> ReadinessPack:
        c = self._load(case_id)
        return build_pack(c, selected_results(c,screen_all(c.facts)), self.cost(c), self.cash(c))

    def impact(self) -> dict:
        cases = self.visible_cases()
        blockers = actions = followups = approvals = 0
        blocked_days = []
        for c in cases:
            evs = self.repo.events(c.id, 500)
            blockers += sum(1 for e in evs if e.type == "BLOCKER_RAISED")
            actions += sum(1 for e in evs if e.type == "ACTION_SIMULATED")
            followups += sum(1 for e in evs if e.type == "FOLLOWUP_SENT")
            approvals += sum(1 for e in evs if e.type == "APPROVED")
            raised = [e.ts for e in evs if e.type == "BLOCKER_RAISED"]
            cleared = [e.ts for e in evs if e.type == "REPLANNED"]
            if raised and cleared:
                blocked_days.append(max(0.0, (max(cleared) - min(raised)).total_seconds() / 86400))
        ready = sum(1 for c in cases if self._status(c, "funding_plan") == TaskStatus.DONE)
        return {"cases": len(cases), "blockers_caught": blockers, "cases_ready": ready,
                "avg_days_blocked": round(sum(blocked_days) / len(blocked_days), 1) if blocked_days else 0,
                "actions_approved": approvals, "actions_simulated": actions, "followups_sent": followups,
                "label": "demo data"}
