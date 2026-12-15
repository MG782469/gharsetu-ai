"""Role phones: everyone in a family's housing journey talks to one GharSetu number and sees only their part.

Each phone logs in with a synthetic number and a one-time code (shown on screen in this demo). Every view is
built here, on the server, from an allow-list of fields per role; the browser never receives what a role may
not see. Each card also lists what was held back, so the privacy rules are visible. Government, bank and
Panchayat actions are SIMULATED: no real office or system is contacted.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import Counter

from app.domain.amounts import format_inr
from app.domain.approval import SIMULATED_LABEL
from app.domain.models import BlockerType, TaskStatus
from app.domain.plan import open_blockers

ROLES = {
    "family":    {"label": "Family · your phone", "short": "Family", "phone": "90000 10001", "icon": "family",
                  "sees": "Their whole case: details, documents, plan and passport. Everything with their 'Yes'."},
    "operator":  {"label": "JanAI Café operator, Kanke", "short": "JanAI Café", "phone": "90000 10002", "icon": "operator",
                  "sees": "Cases that need help: readiness, problems, next step. No phone numbers."},
    "panchayat": {"label": "Panchayat Secretary, Sundarpur", "short": "Panchayat", "phone": "90000 10003", "icon": "panchayat",
                  "sees": "Only name or succession problems: name, village, papers. No savings, income or phone."},
    "block":     {"label": "Block office (PMAY-G), Kanke", "short": "Block office", "phone": "90000 10004", "icon": "block",
                  "sees": "Scheme status, readiness %, stage and photo checks. No Aadhaar number or phone."},
    "bank":      {"label": "Bank / SHG federation", "short": "Bank / SHG", "phone": "90000 10005", "icon": "bank",
                  "sees": "Before 'Yes' only a request number. After the family's 'Yes' the readiness passport. No Aadhaar, phone or income."},
    "mason":     {"label": "Mason Suresh, Sundarpur", "short": "Mason", "phone": "90000 10006", "icon": "mason",
                  "sees": "Village, house type and stage work. No money, papers or scheme."},
    "district":  {"label": "District officer, Ranchi", "short": "District", "phone": "90000 10007", "icon": "district",
                  "sees": "Counts only: how many cases, which problems. No names or villages."},
}
CHAT_ROLES = {"family"}            # these phones are the chat itself
CODE_TTL, TOKEN_TTL = 300, 8 * 3600
STAGES = {1: "Neev", 2: "Plinth", 3: "Deewar", 4: "Chhat", 5: "Finishing"}
BLOCKER_HI = {
    BlockerType.DOCUMENT_MISMATCH: "Aadhaar aur zameen ke kagaz par naam alag",
    BlockerType.OWNER_NOT_APPLICANT: "Zameen swargiya rishtedaar ke naam par",
    BlockerType.MISSING_DOCUMENT: "Kagaz baaki",
    BlockerType.OFFICE_UNAVAILABLE: "Office band / slot nahi",
    BlockerType.PAYMENT_DELAY: "Kisht der se",
    BlockerType.FUNDING_GAP: "Paison ki kami",
    BlockerType.STAGE_STALLED: "Stage photo jaanch baaki",
}
SHARE = "share_readiness_pack"
# What the bank card shows after the family's "Haan" — the consent text names exactly these.
BANK_SEES_HI = ("naam, case number, taiyaari %, 5 jaanch (zameen, kagaz, naam milaan, yojana, paise ka plan), "
                "khuli rukawaton ki ginti, sabse badi paise ki kami, SHG loan ki rakam, avadhi aur manzoori ki sthiti, aur signed QR mein yojana ki jaanch")
BANK_HIDDEN_HI = "Aadhaar number, phone, aay, gaon, zameen ka khata"
BANK_SEES_EN = ("name, case number, readiness %, the 5 checks (land, documents, name match, scheme, money plan), "
                "the number of open problems, largest money gap, SHG amount and sanction status, repayment term, and scheme screening results on the signed QR")
BANK_HIDDEN_EN = "Aadhaar number, phone, income, village, land khata"


class AuthError(Exception):
    pass


class Forbidden(Exception):
    pass


class RoleAuth:
    """One-time codes and signed, expiring role tokens. Codes live in memory; tokens are HMAC-signed."""

    def __init__(self, secret: str, clock=time.time):
        self._key = hmac.new((secret or "gharsetu-demo").encode(), b"role-token-v1", hashlib.sha256).digest()
        self._codes: dict[str, tuple[str, float]] = {}
        self._clock = clock

    def request_code(self, role: str, space: str = "") -> str:
        if role not in ROLES or role in CHAT_ROLES:
            raise AuthError("unknown role")
        code = f"{secrets.randbelow(10**6):06d}"
        self._codes[space + ":" + role] = (code, self._clock() + CODE_TTL)
        return code

    def verify_code(self, role: str, code: str, space: str = "") -> str:
        saved = self._codes.get(space + ":" + role)
        if not saved or self._clock() > saved[1] or not hmac.compare_digest(saved[0], str(code)):
            raise AuthError("wrong or expired code")
        self._codes.pop(space + ":" + role, None)
        exp = int(self._clock() + TOKEN_TTL)
        return f"{role}.{exp}.{self._sign(role, exp)}"

    def role_of(self, token: str | None) -> str:
        try:
            role, exp, sig = (token or "").split(".")
            ok = hmac.compare_digest(sig, self._sign(role, int(exp))) and int(exp) > self._clock()
        except ValueError:
            ok = False
        if not ok or role not in ROLES:
            raise AuthError("log in again")
        return role

    def _sign(self, role: str, exp: int) -> str:
        return hmac.new(self._key, f"{role}.{exp}".encode(), hashlib.sha256).hexdigest()[:32]


# ---------- what each phone sees ----------
def _doc(c, kind):
    return next((d for d in c.documents if d.doc_type == kind), None)


def _village(c):
    land = _doc(c, "land_record")
    return (land.village if land and land.village else None) or "—"


def _name(c):
    return c.facts.applicant_name or (_doc(c, "aadhaar").name if _doc(c, "aadhaar") else None) or "Naya parivaar"


def _first(c):
    return _name(c).split()[0]


def _done(c, key):
    return any(t.key == key and t.status == TaskStatus.DONE for t in c.tasks)


def _stage(c):
    if not _done(c, "apply"):
        return None
    return next((i for i in range(1, 6) if not _done(c, f"stage_{i}")), 6)


def _blockers(c):
    return [t.blocker for t in open_blockers(c.tasks) if t.blocker]


def _last_photo(c):
    return next((d for d in reversed(c.documents) if d.doc_type == "stage_photo" and d.check), None)


def _shared(svc, c):
    """Shared with the family's "Haan" for the case as it is now; a later change needs a new "Haan"."""
    return c.version in svc.done_versions(c.id, SHARE)


def _shared_before(svc, c):
    return bool(svc.done_versions(c.id, SHARE))


def bank_reference(c) -> str:
    """A request number for the bank that says nothing about the family."""
    return "R-" + hashlib.sha256(f"bank-ref:{c.id}".encode()).hexdigest()[:6].upper()


def _card(c, title, icon, rows, *, status=("", "neutral"), actions=(), hidden=(), note=""):
    return {"case_id": c.id, "title": title, "icon": icon, "status": {"label": status[0], "tone": status[1]},
            "rows": [[k, str(v)] for k, v in rows if v not in (None, "")], "actions": list(actions),
            "hidden": list(hidden), "note": note}


def _act(id_, label, tone="primary"):
    return {"id": id_, "label": label, "tone": tone}


def view_operator(svc, c):
    p = svc.passport(c.id)
    bl = _blockers(c)
    return _card(c, f"{_name(c)} · {c.id}", "operator",
                 [("Taiyaari", f"{p.readiness_pct}%"), ("Gaon", _village(c)),
                  ("Rukawat", ", ".join(BLOCKER_HI.get(b.type, b.type.value) for b in bl) or "Koi nahi"),
                  ("Agla kadam", p.next_step_hi)],
                 status=("Madad chahiye", "warn") if bl else ("Chal raha hai", "ok"),
                 actions=[_act("open_dashboard", "Dashboard mein kholein", "link")],
                 hidden=["Phone number", "Aadhaar number"])


def view_panchayat(svc, c):
    bl = {b.type: b for b in _blockers(c)}
    aad, land = _doc(c, "aadhaar"), _doc(c, "land_record")
    if BlockerType.DOCUMENT_MISMATCH in bl:
        if not aad or not aad.name or not land or not land.name or not any(
                x["doc"] == "land_record" for x in svc.name_problems(c)):
            return None  # the Panchayat cannot correct a PAN card or invent a missing name
        return _card(c, f"Naam sudhaar · {_name(c)} · {c.id}", "panchayat",
                     [("Gaon", _village(c)), ("Aadhaar par", aad.name if aad else "—"),
                      ("Zameen par", land.name if land else "—"),
                      ("Khata / plot", f"{land.khata_no or '—'} / {land.plot_no or '—'}" if land else None)],
                     status=("Aapka kaam baaki", "warn"),
                     actions=[_act("fix_names", "✓ Naam sudhaar praman-patra diya")],
                     hidden=["Bachat", "Aay", "Phone", "Aadhaar number", "Yojana"],
                     note="Ek hi vyakti hai, yeh Panchayat pakka karti hai. " + SIMULATED_LABEL)
    if BlockerType.OWNER_NOT_APPLICANT in bl:
        return _card(c, f"Waris praman · {_name(c)} · {c.id}", "panchayat",
                     [("Gaon", _village(c)), ("Zameen par", land.name if land else "—"), ("Aavedak", _name(c))],
                     status=("Aapka kaam baaki", "warn"),
                     actions=[_act("succession", "✓ Waris praman-patra diya")],
                     hidden=["Bachat", "Aay", "Phone", "Aadhaar number", "Yojana"],
                     note="Gram Sabha / Panchayat waris ki pushti karti hai. " + SIMULATED_LABEL)
    if BlockerType.OFFICE_UNAVAILABLE in bl:
        return _card(c, f"Milne ka samay · {_name(c)} · {c.id}", "panchayat", [("Gaon", _village(c))],
                     status=("Slot chahiye", "warn"), actions=[_act("give_slot", "✓ Kal 11 baje ka slot diya")],
                     hidden=["Bachat", "Aay", "Phone", "Aadhaar number"], note=SIMULATED_LABEL)
    return None


def view_block(svc, c):
    p = svc.passport(c.id)
    st = _stage(c)
    photo = _last_photo(c)
    rows = [("Aavedak", _name(c)), ("Gaon", _village(c)), ("Taiyaari", f"{p.readiness_pct}%"),
            ("Yojana", ", ".join(f"{s['scheme']}: {s['status'].replace('_', ' ').lower()}" for s in p.scheme_status) or "—"),
            ("Stage", f"{st} · {STAGES.get(st, 'Poora')}" if st else "Aavedan se pehle")]
    actions, status = [], ("Dekh rahe hain", "neutral")
    if photo:
        v = photo.check.get("verdict")
        rows.append(("Photo jaanch", {"ok": "✓ theek", "needs_review": "⚠ dekhni hogi", "thin_evidence": "GPS nahi (thin evidence)",
                                      "accepted_by_person": "✓ vyakti ne maani"}.get(v, v)))
        if v == "needs_review":
            rows.append(("Kyun", "; ".join(photo.check.get("reasons_hi") or [])))
            actions += [_act(f"accept_photo:{photo.check.get('phash')}", "✓ Dekh liya, stage maanein"),
                        _act("retake", "📷 Photo dobara maango", "secondary")]
            status = ("Aapka kaam baaki", "warn")
    if any(b.type == BlockerType.PAYMENT_DELAY for b in _blockers(c)):
        actions.append(_act("release_instalment", f"✓ Stage {c.delay_stage or st} ki kisht jaari"))
        status = ("Kisht ruki", "warn")
    return _card(c, f"{_name(c)} · {c.id}", "block", rows, status=status, actions=actions,
                 hidden=["Aadhaar number", "Phone", "Bank account"], note=SIMULATED_LABEL if actions else "")


def view_bank(svc, c, lang=None):
    en = lang == "en"  # callers without a UI language keep the original Hindi response
    if en and not _shared(svc, c):
        return _card(c, f"Request · {bank_reference(c)}", "bank", [("Request no.", bank_reference(c))],
                     status=("New consent needed" if _shared_before(svc, c) else "Waiting for consent", "neutral"),
                     actions=[_act("request_pack", "Request readiness summary")],
                     hidden=["Name", "Village", "Readiness", "Cost", "Aadhaar", "Phone", "Income"],
                     note="Only the request number is visible until the family agrees.")
    if not _shared(svc, c):
        again = _shared_before(svc, c)
        return _card(c, f"Request · {bank_reference(c)}", "bank", [("Request no.", bank_reference(c))],
                     status=("Case badla — nayi Haan chahiye" if again else "Family ki Haan baaki", "neutral"),
                     actions=[_act("request_pack", "Taiyaari summary maango")],
                     hidden=["Naam", "Gaon", "Taiyaari", "Kharcha", "Aadhaar", "Phone", "Aay"],
                     note=("Family ka case share ke baad badla. Purani Haan naye case par laagu nahi; nayi Haan maangein."
                           if again else "Haan se pehle sirf yeh request number dikhta hai: naam, gaon, paisa kuch nahi."))
    p = svc.passport(c.id)
    money = svc.funding_state(c)
    if en:
        from app.domain.passport import CHECK_EN
        actions = [_act("passport", "Open signed passport QR")]
        loan = money["loan_inr"]
        pending = loan and not money["loan_sanctioned"]
        if pending and money["gap_inr"] == 0:
            actions.append(_act("sanction_loan", f"Approve SHG loan {format_inr(loan)} (simulated)"))
        return _card(c, f"{_name(c)} · {c.id}", "bank",
                     [("Readiness", f"{p.readiness_pct}%"),
                      ("Checks", " · ".join(("✓ " if ok else "○ ") + CHECK_EN[label] for label, ok in p.checks)),
                      ("Gap without pending loan" if pending else "Largest gap",
                       format_inr(p.max_gap_inr) if p.max_gap_inr is not None else "Unknown"),
                      ("Pending decision", "SHG loan approval") if pending else ("Open problems", str(len(p.open_blockers))),
                      ("Other open problems", str(len(p.open_blockers)) if pending and p.open_blockers else None),
                      ("SHG loan", (format_inr(loan) + f" · {c.loan_months} months" + (" · pending" if pending else " · sanctioned")) if loan else None)],
                     status=("Shared by family", "ok"), actions=actions,
                     hidden=["Aadhaar number", "Phone", "Income", "Village", "Land account"],
                     note="This summary does not grant a loan.")
    loan_actions = []
    if money["loan_inr"] and money["gap_inr"] == 0 and not money["loan_sanctioned"]:
        loan_actions = [_act("sanction_loan", f"✓ SHG loan {format_inr(money['loan_inr'])} manzoor (simulated)")]
    return _card(c, f"{_name(c)} · {c.id}", "bank",
                 [("Readiness", f"{p.readiness_pct}%"),
                  ("Checks", " · ".join(("✓ " if ok else "○ ") + lbl for lbl, ok in p.checks)),
                  ("Sabse badi kami", format_inr(p.max_gap_inr) if p.max_gap_inr is not None else "—"),
                  ("Faisla baaki", "SHG loan ki manzoori") if money["loan_inr"] and not money["loan_sanctioned"] else ("Rukawat", str(len(p.open_blockers))),
                  ("Anya rukawat", str(len(p.open_blockers)) if money["loan_inr"] and not money["loan_sanctioned"] and p.open_blockers else None),
                  ("SHG loan", (f"{format_inr(money['loan_inr'])} · {c.loan_months} mahine · " + ("manzoor" if money["loan_sanctioned"] else "maanga gaya, manzoori baaki"))
                   if money["loan_inr"] else None)],
                 status=("Family ne share kiya", "ok"),
                 actions=[_act("passport", "🔏 Signed passport QR kholein")] + loan_actions,
                 hidden=["Aadhaar number", "Phone", "Aay", "Gaon", "Khata"],
                 note="Taiyaari summary hai, loan approval nahi.")


def view_mason(svc, c):
    st = _stage(c)
    if not st or st > 5:
        return None
    photo = _last_photo(c)
    return _card(c, f"{_first(c)} ji ka ghar · {_village(c)}", "mason",
                 [("Ghar", (c.house_type or "2 kamre").replace("_", " ")), ("Abhi ka kaam", f"Stage {st}: {STAGES[st]}"),
                  ("Pichhli photo", {"ok": "✓ theek", "needs_review": "⚠ Block office dekh raha hai", "thin_evidence": "GPS nahi",
                                     "accepted_by_person": "✓ maan li gayi"}.get(photo.check.get("verdict"), "—") if photo else "Abhi nahi")],
                 status=(f"Stage {st}", "neutral"), actions=[_act("photo", f"📷 Stage {st} ki photo bhejein")],
                 hidden=["Paisa", "Kagaz", "Yojana", "Phone", "Poora naam"])


def view_district(svc, cases):
    blk = Counter(b.type for c in cases for b in _blockers(c))
    stages = Counter(_stage(c) for c in cases if _stage(c))
    rows = [("Cases", str(len(cases))), ("Rukawat wale", str(sum(1 for c in cases if _blockers(c))))]
    rows += [(BLOCKER_HI.get(k, k.value), str(v)) for k, v in blk.most_common()]
    rows += [(f"Stage {k}", str(v)) for k, v in sorted(stages.items()) if k <= 5]
    return {"case_id": "", "title": "Zila saransh · Ranchi", "icon": "district", "status": {"label": "Live", "tone": "ok"},
            "rows": rows, "actions": [], "hidden": ["Naam", "Gaon", "Phone", "Kagaz"],
            "note": "Sirf ginti. Kisi parivaar ki pehchaan nahi."}


VIEWS = {"operator": view_operator, "panchayat": view_panchayat, "block": view_block, "bank": view_bank,
         "mason": view_mason}


def inbox(svc, role: str, lang=None) -> dict:
    cases = [c for c in svc.visible_cases() if c.consent_at]
    if role == "bank":
        cards = [view_bank(svc, c, lang) for c in cases]
    elif role == "district":
        cards = [view_district(svc, cases)]
    else:
        cards = [k for k in (VIEWS[role](svc, c) for c in cases) if k]
    return {"role": role, "label": ROLES[role]["label"], "cards": cards}


# ---------- what each phone can do ----------
def act(svc, role: str, case_id: str, action: str, notify, credential) -> dict:
    """Run one role action on one case. notify(case, reply) reaches the family; credential(case_id) signs."""
    c = svc.repo.get_case(case_id)
    if not c or not c.consent_at:
        raise KeyError(case_id)
    card = VIEWS.get(role, lambda *_: None)(svc, c)
    allowed = {a["id"] for a in card["actions"]} if card else set()
    if action not in allowed:
        raise Forbidden(action)
    who = ROLES[role]["short"]
    svc._event(c.id, "ROLE_ACTION", {"role": role, "action": action.split(":")[0]}, actor=role)
    if action == "open_dashboard":
        return {"ok": True, "open": f"/dashboard?case={c.id}"}
    if action == "passport":
        return {"ok": True, **credential(c.id)}
    if action == "request_pack":
        svc.set_pending(c.id, _await={"action": SHARE, "version": c.version})
        if _en(c):
            text = (f"🏦 {ROLES['bank']['label']} wants to see your *readiness summary* (not a loan approval).\n"
                    f"The bank will see: {BANK_SEES_EN}.\nIt will not see: {BANK_HIDDEN_EN}.\n"
                    f"This 'Yes' is only for your case as it is now (v{c.version}); if it changes, I will ask again. Send it?")
            yes, no = "Yes, send", "No"
        else:
            text = (f"🏦 {ROLES['bank']['label']} aapki *taiyaari summary* dekhna chahta hai (loan approval nahi).\n"
                    f"Bank ko dikhega: {BANK_SEES_HI}.\nNahi dikhega: {BANK_HIDDEN_HI}.\n"
                    f"Yeh Haan sirf abhi ke case (v{c.version}) ke liye hai; case badla to dobara poochhenge. Bhejoon?")
            yes, no = "Haan, bhejein", "Nahi"
        notify(c, {"type": "buttons", "kind": "approval_request", "text": text,
                   "buttons": [{"id": f"approve:{SHARE}:{c.version}", "title": yes},
                               {"id": f"reject:{SHARE}:{c.version}", "title": no}]})
        return {"ok": True, "message": "Yes / No sent to the family's phone."}
    if action == "sanction_loan":
        svc.sanction_loan(c.id, by=role, expected_version=c.version)
        amt = format_inr(svc.funding_state(svc.repo.get_case(c.id))["loan_inr"])
        notify(c, _text(f"✅ The SHG has sanctioned your loan of {amt} for {c.loan_months} months. The projected gap is zero. Check My status to review your next step.\n_{SIMULATED_LABEL}_"
                        if _en(c) else
                        f"✅ SHG ne aapka {amt} ka loan {c.loan_months} mahine ke liye manzoor kiya. Plan mein kami ab ₹0 hai. Agle kadam ke liye Mera status dekhein.\n_{SIMULATED_LABEL}_"))
        return {"ok": True, "message": "Loan sanctioned (simulated). Family informed."}
    if action == "retake":
        notify(c, _text("📷 The Block office asked for the stage photo again. Send a clear photo of the work in daylight."
                        if _en(c) else
                        "📷 Block office ne stage ki photo dobara maangi hai. Kaam ki saaf photo, din ki roshni mein bhejein."))
        return {"ok": True, "message": "Family and mason informed."}
    if action in ("fix_names", "succession"):
        # A name problem clears only through a corrected record, never a bare button: the Panchayat issues one
        # (simulated) and the same name check that runs on a family's photo runs on it.
        from app.domain.models import DocFields
        land, aad = _doc(c, "land_record"), _doc(c, "aadhaar")
        fixed = DocFields("land_record", name=(aad.name if aad and aad.name else _name(c)),
                          father_or_husband_name=land.father_or_husband_name if land else None,
                          khata_no=land.khata_no if land else None, plot_no=land.plot_no if land else None,
                          area=land.area if land else None, village=land.village if land else None,
                          owner_status="self", confidence=1.0)
        ch = svc.add_document(c.id, fixed, f"simulated:{role}-{action}")
        still = svc.name_problems(svc.repo.get_case(c.id))  # e.g. the PAN card may still carry the old name
        if _en(c):
            done = ("issued a corrected land record" if action == "fix_names"
                    else "recorded the land in the applicant's name with a succession certificate")
            after = ("Names checked again: they match now." if not still else
                     "Names checked again: the land record matches, but another document still needs correcting.")
        else:
            done = ("naam sudhaar kar sahi record jaari kiya" if action == "fix_names"
                    else "waris praman ke saath zameen aavedak ke naam darj ki")
            after = "Naam ki jaanch dobara hui, rukawat hat gayi." if not still else \
                "Naam ki jaanch dobara hui: zameen ka kagaz theek, lekin ek aur kagaz mein sudhaar baaki."
        notify(c, _text(f"✅ {who} {'has ' if _en(c) else 'ne '}{done}. {after}\n_{SIMULATED_LABEL}_"))
        return {"ok": True, "message": "Corrected record added to the case. Family informed."}
    en = _en(c)
    fixes = {"give_slot": (BlockerType.OFFICE_UNAVAILABLE, "gave a meeting slot for tomorrow 11 am" if en
                           else "kal 11 baje milne ka samay diya"),
             "release_instalment": (BlockerType.PAYMENT_DELAY, "released the instalment" if en else "kisht jaari ki")}
    if action.startswith("accept_photo:"):
        ch = svc.accept_photo(c.id, action.split(":", 1)[1], by=role)
        done = "checked and accepted the stage photo" if en else "stage ki photo dekh kar maan li"
    elif action in fixes:
        kind, done = fixes[action]
        ch = svc.resolve_blocker(c.id, kind)
    else:
        raise Forbidden(action)
    notify(c, _text(f"✅ {who} has {done}. The problem is cleared.\n_{SIMULATED_LABEL}_" if en else
                    f"✅ {who} ne {done}. Rukawat hat gayi.\n_{SIMULATED_LABEL}_"))
    return {"ok": True, "message": "Done. Family informed."}


def _en(c) -> bool:
    """The family's chosen language: English unless they switched to Hindi."""
    return (c.facts_pending or {}).get("_lang") != "hi"


def _text(t: str) -> dict:
    return {"type": "text", "kind": "role_update", "text": t}


def mason_photo(svc, llm, case_id: str, data: bytes, mime: str, notify, demo_samples=False) -> dict:
    """The mason sends a stage photo for a family's house; the same photo check as the family's own runs."""
    from app.domain.photo_check import check_stage_photo
    c = svc.repo.get_case(case_id)
    if not c or not view_mason(svc, c):
        raise KeyError(case_id)
    fields = llm.read_document(data, mime)
    sample = None
    if demo_samples and fields.doc_type == "unavailable":
        from app.demo_samples import sample_fields
        sample = sample_fields(data)
        fields = sample or fields
    label = "Synthetic sample · live OCR unavailable. " if sample else ""
    if fields.doc_type != "stage_photo" or fields.confidence < 0.5:
        return {"ok": False, "message": "Yeh kaam ki saaf photo nahi lagti. Din ki roshni mein poora kaam dikhate hue dobara bhejein."}
    ctx = svc.photo_context(c.id)
    read_stage = fields.stage
    fields.stage = fields.stage or ctx["expected_stage"]  # unread stage: the one due now (never a bare document)
    check = check_stage_photo(data, read_stage=read_stage, expected_stage=ctx["expected_stage"], prior=ctx["prior"],
                              site=ctx["site"], now=svc.clock())
    path = svc.files.put(c.id, f"stage_photo-mason-{secrets.token_hex(4)}.jpg", data, mime or "image/jpeg")
    svc.add_document(c.id, fields, path, check=check)
    svc._event(c.id, "ROLE_ACTION", {"role": "mason", "action": "photo"}, actor="mason")
    if check.accept:
        st = fields.stage or ctx['expected_stage']
        notify(c, _text(f"🧱 The mason sent the stage {st} photo. Check: OK ✓" if _en(c) else
                        f"🧱 Mistri ne stage {st} ki photo bheji. Jaanch: theek ✓"))
        return {"ok": True, "message": label + "Photo mil gayi aur jaanch theek rahi.", "verdict": check.verdict}
    notify(c, _text(("🧱 The mason sent a stage photo. The Block office will look at it once:\n" if _en(c) else
                     "🧱 Mistri ne stage ki photo bheji. Block office ise ek baar dekhega:\n")
                    + "\n".join("• " + r for r in check.reasons_hi)))
    return {"ok": True, "message": label + "Photo mil gayi. Block office ek baar dekhega.", "verdict": check.verdict,
            "reasons": check.reasons_hi}


def roles_public() -> list[dict]:
    return [{"role": k, **v} for k, v in ROLES.items()]
