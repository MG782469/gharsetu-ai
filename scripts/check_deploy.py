"""Smoke-check a running GharSetu deployment.

    py scripts/check_deploy.py https://gharsetu-ai.onrender.com

Checks: health ok and no secret values; a chat turn works; rate limit is active; the
WhatsApp webhook refuses unsigned posts (403, or 404 when WhatsApp is off); landing,
chat and dashboard pages load; sample documents are served.
"""
from __future__ import annotations

import os
import sys
import uuid

import httpx


def main(base: str) -> int:
    base = base.rstrip("/")
    c = httpx.Client(timeout=40, follow_redirects=True)
    results: list[tuple[str, bool, str]] = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    h = c.get(f"{base}/api/health")
    check("health 200", h.status_code == 200, h.text[:120])
    secrets = [v for k, v in os.environ.items() if k.endswith(("_KEY", "_TOKEN", "_SECRET")) and len(v) > 8]
    check("health has no secret values", not any(s in h.text for s in secrets))

    sid = "check-" + uuid.uuid4().hex[:8]
    r = c.post(f"{base}/api/channel/inbound", json={"msg_id": "m1", "text": "namaste"}, headers={"X-Session-Id": sid})
    ok = r.status_code == 200 and r.json().get("replies")
    check("chat turn replies", ok, r.text[:120])

    codes = [c.post(f"{base}/api/channel/inbound", json={"msg_id": f"r{i}", "text": "status"},
                    headers={"X-Session-Id": sid}).status_code for i in range(30)]
    check("rate limit active (429 seen)", 429 in codes, str(sorted(set(codes))))

    w = c.post(f"{base}/webhook/whatsapp", json={"entry": []})
    check("webhook refuses unsigned post", w.status_code in (403, 404), str(w.status_code))

    for path in ("/", "/chat", "/dashboard", "/samples/aadhaar_sample.png"):
        p = c.get(base + path)
        check(f"GET {path}", p.status_code == 200, str(p.status_code))

    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok and detail else ""))
    failed = sum(not ok for _, ok, _ in results)
    print(f"{len(results) - failed}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8420"))
