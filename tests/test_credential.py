"""Signed Housing Readiness Passport: a W3C-style Verifiable Credential, signed with Ed25519 as a compact JWS
(VC-JOSE), issuer identified by did:key. A bank or SHG scans the QR and checks it was not altered."""
import base64
import json
from datetime import datetime, timedelta

from app.domain.credential import Issuer, issue, verify

NOW = datetime(2026, 12, 11, 10, 0)
PASS = {"readiness_pct": 80, "checks": [["Zameen ki jaankari", True], ["Naam milaan", True]],
        "scheme_status": [{"scheme": "PMAY-G", "status": "POTENTIAL_MATCH", "status_hi": "x", "assistance_inr": 120000}],
        "open_blockers": [], "max_gap_inr": 35000, "next_step_hi": "Yojana chunna"}


def _parts(jws):
    return jws.split(".")


def test_issuer_did_key_is_ed25519_and_stable_from_the_same_seed():
    a, b = Issuer.from_secret("salt-1"), Issuer.from_secret("salt-1")
    assert a.did == b.did and a.did.startswith("did:key:z6Mk")
    assert Issuer.from_secret("salt-2").did != a.did


def test_explicit_key_overrides_the_derived_one():
    raw = bytes(range(32))
    i = Issuer.from_secret("salt-1", explicit_b64=base64.b64encode(raw).decode())
    assert i.did != Issuer.from_secret("salt-1").did


def test_round_trip_verifies_and_carries_the_passport():
    i = Issuer.from_secret("s")
    jws = issue(i, "case-abc", 7, PASS, NOW)
    r = verify(i, jws, NOW + timedelta(days=1))
    assert r["valid"] and r["case_id"] == "case-abc" and r["case_version"] == 7
    subj = r["credential"]["credentialSubject"]
    assert subj["readinessPercent"] == 80 and subj["schemes"][0]["status"] == "POTENTIAL_MATCH"
    assert "not eligibility" in subj["note"].lower()
    assert "VerifiableCredential" in r["credential"]["type"] and r["credential"]["issuer"] == i.did


def test_changed_payload_fails():
    i = Issuer.from_secret("s")
    h, p, s = _parts(issue(i, "case-abc", 7, PASS, NOW))
    body = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    body["credentialSubject"]["readinessPercent"] = 100
    p2 = base64.urlsafe_b64encode(json.dumps(body).encode()).rstrip(b"=").decode()
    r = verify(i, f"{h}.{p2}.{s}", NOW)
    assert not r["valid"] and "signature" in r["reason"]


def test_other_issuer_fails():
    jws = issue(Issuer.from_secret("other"), "case-abc", 7, PASS, NOW)
    assert not verify(Issuer.from_secret("s"), jws, NOW)["valid"]


def test_expired_credential_fails():
    i = Issuer.from_secret("s")
    r = verify(i, issue(i, "case-abc", 7, PASS, NOW), NOW + timedelta(days=31))
    assert not r["valid"] and "expired" in r["reason"]


def test_garbage_is_invalid_not_an_error():
    i = Issuer.from_secret("s")
    for bad in ("", "abc", "a.b.c", "x" * 5000):
        assert verify(i, bad, NOW)["valid"] is False


def test_credential_holds_no_personal_data():
    i = Issuer.from_secret("s")
    p = dict(PASS, name="Ramesh Lal", phone_hash="abc123", aadhaar="1234")
    text = json.dumps(verify(i, issue(i, "case-abc", 7, p, NOW), NOW)["credential"], ensure_ascii=False)
    for bad in ("Ramesh", "abc123", "1234", "phone"):
        assert bad not in text
