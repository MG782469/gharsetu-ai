"""Run the offline benchmarks (and the live AI one with --live); write docs/BENCHMARK_RESULTS.json."""
from __future__ import annotations

import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bench import faults, mismatch, rules  # noqa: E402


def clearance_counts():
    """Report which compatible names still require human review."""
    from app.domain.names import name_match
    counts = {"clear": 0, "review_compatible": 0, "blocked_other": 0, "wrongly_cleared": 0}
    for a, b, expected in mismatch.PAIRS:
        verdict = name_match(a, b)
        if verdict.can_clear:
            counts["clear"] += 1
            if expected != "MATCH":
                counts["wrongly_cleared"] += 1
        elif verdict.result == "MATCH":
            counts["review_compatible"] += 1
        else:
            counts["blocked_other"] += 1
    return counts


if __name__ == "__main__":
    out = {"run_id": uuid.uuid4().hex[:8], "run_at": datetime.now().isoformat(timespec="seconds"),
           "label": "synthetic, in-sample",
           "rules": rules.run(), "names": mismatch.run(), "faults": faults.run()}
    out["name_document_gate"] = clearance_counts()
    print("Name document gate", out["name_document_gate"])
    if "--live" in sys.argv:
        from bench import ai_quality
        out["ai_quality"] = ai_quality.main()
    (ROOT / "docs" / "BENCHMARK_RESULTS.json").write_text(json.dumps(out, indent=1, ensure_ascii=False),
                                                          encoding="utf-8")
    print(f"rules {out['rules']['passed']}/{out['rules']['total']} · names {out['names']['correct']}/"
          f"{out['names']['total']} (real mismatches passed: {out['names']['missed_mismatches']}) · faults "
          f"{out['faults']['passed']}/{out['faults']['total']} (unsafe executions: {out['faults']['unsafe_executions']})")
