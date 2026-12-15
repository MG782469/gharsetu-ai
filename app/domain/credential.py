"""Signed Housing Readiness Passport.

The passport becomes a W3C Verifiable Credential (data model 2.0 shape) secured as a compact JWS with
EdDSA / Ed25519 (the VC-JOSE pattern). The issuer is a did:key, so anyone holding the credential can see
which key signed it. A bank or SHG scans the QR, the verify page checks the signature, the expiry and
whether the case has moved on since. The credential carries readiness facts only: no name, phone or ID.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

VALID_DAYS = 30
NOTE = "Readiness checklist — not eligibility, sanction or loan approval. Gram Sabha / official verification is final."
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58(data: bytes) -> str:
    n, out = int.from_bytes(data, "big"), ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


@dataclass
class Issuer:
    key: Ed25519PrivateKey

    @classmethod
    def from_secret(cls, secret: str, explicit_b64: str = "") -> "Issuer":
        """PASSPORT_SIGNING_KEY (base64 of 32 bytes) if set; else a key derived from the server secret (HKDF)."""
        if explicit_b64:
            seed = base64.b64decode(explicit_b64)
        else:
            seed = HKDF(hashes.SHA256(), 32, salt=b"gharsetu", info=b"passport-signing-v1").derive(secret.encode())
        return cls(Ed25519PrivateKey.from_private_bytes(seed))

    @property
    def public_bytes(self) -> bytes:
        return self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    @property
    def did(self) -> str:
        return "did:key:z" + _b58(b"\xed\x01" + self.public_bytes)  # multicodec ed25519-pub, base58btc

    @property
    def kid(self) -> str:
        return f"{self.did}#{self.did.split(':')[-1]}"


def issue(issuer: Issuer, case_id: str, case_version: int, passport: dict, now: datetime) -> str:
    vc = {
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "type": ["VerifiableCredential", "HousingReadinessCredential"],
        "id": "urn:uuid:" + hashlib.sha256(f"{case_id}:{case_version}:{now.isoformat()}".encode()).hexdigest()[:32],
        "issuer": issuer.did,
        "validFrom": now.replace(microsecond=0).isoformat() + "Z",
        "validUntil": (now + timedelta(days=VALID_DAYS)).replace(microsecond=0).isoformat() + "Z",
        "credentialSubject": {
            "id": f"urn:gharsetu:case:{case_id}",
            "caseVersion": case_version,
            "readinessPercent": passport.get("readiness_pct"),
            "checks": [{"check": c[0], "done": bool(c[1])} for c in passport.get("checks", [])],
            "schemes": [{"scheme": s.get("scheme"), "status": s.get("status")} for s in passport.get("scheme_status", [])],
            "openBlockers": len(passport.get("open_blockers", [])),
            "largestStageGapInr": passport.get("max_gap_inr"),
            "note": NOTE,
        },
    }
    header = {"alg": "EdDSA", "typ": "vc+jwt", "kid": issuer.kid}
    signing_input = _b64u(json.dumps(header, separators=(",", ":")).encode()) + "." + \
        _b64u(json.dumps(vc, separators=(",", ":"), ensure_ascii=False).encode())
    return signing_input + "." + _b64u(issuer.key.sign(signing_input.encode()))


REASON_HI = {
    "not a GharSetu passport code": "Yeh GharSetu passport ka code nahi hai. QR scan karein, ya poora link / code chipkaayein.",
    "signed by a different issuer": "Yeh passport kisi aur ne sign kiya hai — GharSetu ka nahi.",
    "signature does not match — the passport was changed": "Signature mel nahi khaata — passport mein kuch badla gaya hai.",
    "no expiry": "Passport mein samay-seema nahi hai.",
    "expired": "Passport ki samay-seema khatam ho gayi. Family se naya passport maangein.",
}


def verify(issuer: Issuer, jws: str, now: datetime) -> dict:
    def bad(why: str) -> dict:
        return {"valid": False, "reason": why, "reason_hi": REASON_HI.get(why.split(" on ")[0], why)}
    parts = (jws or "").strip().split(".")
    if len(parts) != 3 or len(jws) > 4000:
        return bad("not a GharSetu passport code")
    try:
        header, vc, sig = json.loads(_unb64u(parts[0])), json.loads(_unb64u(parts[1])), _unb64u(parts[2])
    except (ValueError, UnicodeDecodeError):
        return bad("not a GharSetu passport code")
    if header.get("alg") != "EdDSA" or vc.get("issuer") != issuer.did:
        return bad("signed by a different issuer")
    try:
        Ed25519PublicKey.from_public_bytes(issuer.public_bytes).verify(sig, f"{parts[0]}.{parts[1]}".encode())
    except InvalidSignature:
        return bad("signature does not match — the passport was changed")
    try:
        until = datetime.fromisoformat(vc["validUntil"].rstrip("Z"))
    except (KeyError, ValueError):
        return bad("no expiry")
    if now > until:
        r = bad(f"expired on {until:%d-%m-%Y}")
        r["reason_hi"] = f"Passport {until:%d-%m-%Y} ko khatam ho gaya. Family se naya passport maangein."
        return r
    subj = vc.get("credentialSubject", {})
    return {"valid": True, "reason": "signature valid", "credential": vc,
            "case_id": subj.get("id", "").rsplit(":", 1)[-1], "case_version": subj.get("caseVersion")}
