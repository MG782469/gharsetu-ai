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

from app.domain.approval import SIMULATED_LABEL
from app.domain.models import BlockerType, TaskStatus
from app.domain.plan import open_blockers

ROLES = {
    "family":    {"label": "Ramesh Lal · parivaar", "short": "Family", "phone": "90000 10001", "icon": "family",
                  "sees": "Apna poora case: jaankari, kagaz, plan aur passport. Sab kuch unki 'Haan' se."},
    "operator":  {"label": "JanAI Café operator, Kanke", "short": "JanAI Café", "phone": "90000 10002", "icon": "operator",
                  "sees": "Jin cases ko madad chahiye: taiyaari, rukawat, agla kadam. Phone number nahi."},
    "panchayat": {"label": "Panchayat Sachiv, Sundarpur", "short": "Panchayat", "phone": "90000 10003", "icon": "panchayat",
                  "sees": "Sirf naam ya waris wali rukawat: naam, gaon, kagaz. Bachat, aay, phone nahi."},
    "block":     {"label": "Block office (PMAY-G), Kanke", "short": "Block office", "phone": "90000 10004", "icon": "block",
                  "sees": "Yojana ki sthiti, taiyaari %, stage aur photo jaanch. Aadhaar number, phone nahi."},
    "bank":      {"label": "Bank / SHG federation", "short": "Bank / SHG", "phone": "90000 10005", "icon": "bank",
                  "sees": "Taiyaari passport, sirf family ki 'Haan' ke baad. Aadhaar, phone, aay nahi."},
    "mason":     {"label": "Mistri Suresh, Sundarpur", "short": "Mistri", "phone": "90000 10006", "icon": "mason",
                  "sees": "Gaon, ghar ka prakar aur stage ka kaam. Paisa, kagaz, yojana nahi."},
    "district":  {"label": "District officer, Ranchi", "short": "District", "phone": "90000 10007", "icon": "district",
                  "sees": "Sirf ginti: kitne case, kaun si rukawat kitni. Koi naam ya gaon nahi."},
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

    def request_code(self, role: str) -> str:
        if role not in ROLES or role in CHAT_ROLES:
            raise AuthError("unknown role")
        code = f"{secrets.randbelow(10**6):06d}"
        self._codes[role] = (code, self._clock() + CODE_TTL)
        return code

    def verify_code(self, role: str, code: str) -> str:
        saved = self._codes.get(role)
        if not saved or self._clock() > saved[1] or not hmac.compare_digest(saved[0], str(code)):
            raise AuthError("wrong or expired code")
        self._codes.pop(role, None)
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
    return any(a == SHARE for a, _ in svc.repo.executed(c.id))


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
        return _card(c, f"Naam sudhaar · {_name(c)}", "panchayat",
                     [("Gaon", _village(c)), ("Aadhaar par", aad.name if aad else "—"),
                      ("Zameen par", land.name if land else "—"),
                      ("Khata / plot", f"{land.khata_no or '—'} / {land.plot_no or '—'}" if land else None)],
                     status=("Aapka kaam baaki", "warn"),
                     actions=[_act("fix_names", "✓ Naam sudhaar praman-patra diya")],
                     hidden=["Bachat", "Aay", "Phone", "Aadhaar number", "Yojana"],
                     note="Ek hi vyakti hai, yeh Panchayat pakka karti hai. " + SIMULATED_LABEL)
    if BlockerType.OWNER_NOT_APPLICANT in bl:
        return _card(c, f"Waris praman · {_name(c)}", "panchayat",
                     [("Gaon", _village(c)), ("Zameen par", land.name if land else "—"), ("Aavedak", _name(c))],
                     status=("Aapka kaam baaki", "warn"),
                     actions=[_act("succession", "✓ Waris praman-patra diya")],
                     hidden=["Bachat", "Aay", "Phone", "Aadhaar number", "Yojana"],
                     note="Gram Sabha / Panchayat waris ki pushti karti hai. " + SIMULATED_LABEL)
    if BlockerType.OFFICE_UNAVAILABLE in bl:
        return _card(c, f"Milne ka samay · {_name(c)}", "panchayat", [("Gaon", _village(c))],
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
        rows.append(("Photo jaanch", {"ok": "✓ theek", "needs_review": "⚠ dekhni hogi", "thin": "GPS nahi (thin evidence)",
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


def view_bank(svc, c):
    if not _shared(svc, c):
        return _card(c, f"Parivaar · {_village(c)}", "bank", [("Case", c.id)],
                     status=("Family ki Haan baaki", "neutral"),
                     actions=[_act("request_pack", "Taiyaari summary maango")],
                     hidden=["Naam", "Taiyaari", "Kharcha", "Aadhaar", "Phone", "Aay"],
                     note="Kuch bhi dikhne se pehle family ke phone par Haan / Nahi jaata hai.")
    p = svc.passport(c.id)
    return _card(c, f"{_name(c)} · {c.id}", "bank",
                 [("Readiness", f"{p.readiness_pct}%"),
                  ("Checks", " · ".join(("✓ " if ok else "○ ") + lbl for lbl, ok in p.checks)),
                  ("Sabse badi kami", f"₹{p.max_gap_inr:,}".replace(",", ",") if p.max_gap_inr else "—"),
                  ("Rukawat", str(len(p.open_blockers)))],
                 status=("Family ne share kiya", "ok"),
                 actions=[_act("passport", "🔏 Signed passport QR kholein")],
                 hidden=["Aadhaar number", "Phone", "Aay"],
                 note="Taiyaari summary hai, loan approval nahi.")


def view_mason(svc, c):
    st = _stage(c)
    if not st or st > 5:
        return None
    photo = _last_photo(c)
    return _card(c, f"{_first(c)} ji ka ghar · {_village(c)}", "mason",
                 [("Ghar", (c.house_type or "2 kamre").replace("_", " ")), ("Abhi ka kaam", f"Stage {st}: {STAGES[st]}"),
                  ("Pichhli photo", {"ok": "✓ theek", "needs_review": "⚠ Block office dekh raha hai", "thin": "GPS nahi",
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


def inbox(svc, role: str) -> dict:
    cases = [c for c in svc.repo.list_cases() if c.consent_at]
    if role == "district":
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
        notify(c, {"type": "buttons", "kind": "approval_request",
                   "text": f"🏦 {ROLES['bank']['label']} aapki *taiyaari summary* dekhna chahta hai (loan approval nahi).\n"
                           "Isme naam, taiyaari % aur rukawatein hongi. Aadhaar number, phone aur aay nahi.\n"
                           f"Bhejoon? (case v{c.version})",
                   "buttons": [{"id": f"approve:{SHARE}:{c.version}", "title": "Haan, bhejein"},
                               {"id": f"reject:{SHARE}:{c.version}", "title": "Nahi"}]})
        return {"ok": True, "message": "Family ke phone par Haan / Nahi bheja."}
    if action == "retake":
        notify(c, _text(f"📷 Block office ne stage ki photo dobara maangi hai. Kaam ki saaf photo, din ki roshni mein bhejein."))
        return {"ok": True, "message": "Family aur mistri ko bataya."}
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
        done = "naam sudhaar kar sahi record jaari kiya" if action == "fix_names" else \
            "waris praman ke saath zameen aavedak ke naam darj ki"
        diff = f"\n{ch.diff_hi}" if getattr(ch, "diff_hi", "") else ""
        notify(c, _text(f"✅ {who} ne {done}. Naam ki jaanch dobara hui, rukawat hat gayi.{diff}\n_{SIMULATED_LABEL}_"))
        return {"ok": True, "message": "Sahi record case mein jud gaya. Family ko bata diya."}
    fixes = {"give_slot": (BlockerType.OFFICE_UNAVAILABLE, "kal 11 baje milne ka samay diya"),
             "release_instalment": (BlockerType.PAYMENT_DELAY, "kisht jaari ki")}
    if action.startswith("accept_photo:"):
        ch = svc.accept_photo(c.id, action.split(":", 1)[1], by=role)
        done = "stage ki photo dekh kar maan li"
    elif action in fixes:
        kind, done = fixes[action]
        ch = svc.resolve_blocker(c.id, kind)
    else:
        raise Forbidden(action)
    diff = f"\n{ch.diff_hi}" if getattr(ch, "diff_hi", "") else ""
    notify(c, _text(f"✅ {who} ne {done}. Rukawat hat gayi.{diff}\n_{SIMULATED_LABEL}_"))
    return {"ok": True, "message": f"Ho gaya. Family ko bata diya."}


def _text(t: str) -> dict:
    return {"type": "text", "kind": "role_update", "text": t}


def mason_photo(svc, llm, case_id: str, data: bytes, mime: str, notify) -> dict:
    """The mason sends a stage photo for a family's house; the same photo check as the family's own runs."""
    from app.domain.photo_check import check_stage_photo
    c = svc.repo.get_case(case_id)
    if not c or not view_mason(svc, c):
        raise KeyError(case_id)
    fields = llm.read_document(data, mime)
    if fields.doc_type != "stage_photo" or fields.confidence < 0.5:
        return {"ok": False, "message": "Yeh kaam ki saaf photo nahi lagti. Din ki roshni mein poora kaam dikhate hue dobara bhejein."}
    ctx = svc.photo_context(c.id)
    check = check_stage_photo(data, read_stage=fields.stage, expected_stage=ctx["expected_stage"], prior=ctx["prior"],
                              site=ctx["site"], now=svc.clock())
    path = svc.files.put(c.id, f"stage_photo-mason-{secrets.token_hex(4)}.jpg", data, mime or "image/jpeg")
    svc.add_document(c.id, fields, path, check=check)
    svc._event(c.id, "ROLE_ACTION", {"role": "mason", "action": "photo"}, actor="mason")
    if check.accept:
        notify(c, _text(f"🧱 Mistri ne stage {fields.stage or ctx['expected_stage']} ki photo bheji. Jaanch: theek ✓"))
        return {"ok": True, "message": "Photo mil gayi aur jaanch theek rahi.", "verdict": check.verdict}
    notify(c, _text("🧱 Mistri ne stage ki photo bheji. Block office ise ek baar dekhega:\n"
                    + "\n".join("• " + r for r in check.reasons_hi)))
    return {"ok": True, "message": "Photo mil gayi. Block office ek baar dekhega.", "verdict": check.verdict,
            "reasons": check.reasons_hi}


def roles_public() -> list[dict]:
    return [{"role": k, **v} for k, v in ROLES.items()]
