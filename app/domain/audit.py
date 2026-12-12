"""Hash-chained audit log, one chain per case.

Each event's payload carries `_prev` (the hash of the case's previous event) and `_hash`
(SHA-256 over this event's fields plus `_prev`). Changing, deleting or reordering any stored
event breaks the chain from that point. The seal lives inside the payload, so the existing
events tables need no migration; events written before sealing began are reported as legacy.
"""
from __future__ import annotations

import hashlib
import json

GENESIS = "0" * 64


def _body(payload: dict) -> dict:
    return {k: v for k, v in (payload or {}).items() if k not in ("_prev", "_hash")}


def digest(e, prev: str) -> str:
    canon = json.dumps({"case_id": e.case_id, "ts": e.ts.replace(tzinfo=None).isoformat(), "actor": e.actor,
                        "type": e.type, "payload": _body(e.payload), "prev": prev},
                       sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def seal(e, prev: str) -> dict:
    """The event's payload with `_prev` and `_hash` added."""
    return {**_body(e.payload), "_prev": prev, "_hash": digest(e, prev)}


def head_of(events_oldest_first) -> str:
    for e in reversed(events_oldest_first):
        h = (e.payload or {}).get("_hash")
        if h:
            return h
    return GENESIS


def verify(events_oldest_first) -> dict:
    expected, sealed, legacy = GENESIS, 0, 0
    for i, e in enumerate(events_oldest_first):
        p = e.payload or {}
        if "_hash" not in p:
            if sealed:  # a seal was stripped after the chain began
                return {"ok": False, "sealed": sealed, "legacy": legacy, "broken_at": i, "broken_type": e.type,
                        "head": expected}
            legacy += 1
            continue
        if p.get("_prev") != expected or digest(e, expected) != p["_hash"]:
            return {"ok": False, "sealed": sealed, "legacy": legacy, "broken_at": i, "broken_type": e.type,
                    "head": expected}
        expected, sealed = p["_hash"], sealed + 1
    return {"ok": True, "sealed": sealed, "legacy": legacy, "broken_at": None, "broken_type": None, "head": expected}
