"""Name-match benchmark. MATCH means the names agree; MISMATCH means a person should fix the record."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.names import name_match  # noqa: E402

# (aadhaar name, land record name, truth). Round 1 style pairs first, then spelling/script variants.
PAIRS = [
    ("Ramesh Lal", "Ramesh Kumar", "MISMATCH"), ("Sunita Devi", "Sunita Kumari", "MISMATCH"),
    ("Mahesh Mahto", "Ganesh Mahto", "MISMATCH"), ("Rajesh Oraon", "Rakesh Oraon", "MISMATCH"),
    ("Kavita Devi", "Savita Devi", "MISMATCH"),
    ("Ramesh Lal", "Ramesh Lal", "MATCH"), ("Sunita Devi", "SUNITA DEVI", "MATCH"),
    ("Mahesh Mahto", "Mahesh  Mahto", "MATCH"), ("Birsa Munda", "Birsa Munda", "MATCH"),
    ("Phulmani Kujur", "Phulmani Kujur", "MATCH"),
    ("Ramesh Lal", "रमेश लाल", "MATCH"), ("Sunita Devi", "सुनीता देवी", "MATCH"),
    ("Mahesh Mahto", "महेश महतो", "MATCH"), ("Birsa Munda", "बिरसा मुंडा", "MATCH"),
    ("Ramesh Lal", "Rameshh Lal", "MATCH"), ("Mahesh Mahto", "Mahes Mahto", "MATCH"),
    ("Sunita Devi", "Sunita Debi", "MATCH"), ("Laxmi Devi", "Lakshmi Devi", "MATCH"),
    ("Shyam Sundar", "Syam Sundar", "MATCH"), ("Ramesh Prasad", "Ramesh Parsad", "MATCH"),
    ("Mohd Salim", "Mohammad Salim", "MATCH"), ("Md. Salim Ansari", "Mohammad Salim Ansari", "MATCH"),
    ("Ram Kumar Singh", "Ram Kumar Singh", "MATCH"), ("Ram Kumar Singh", "Ram Singh", "MATCH"),
    ("Ramesh Lal", "Suresh Lal", "MISMATCH"), ("Ramesh Lal", "रमेश कुमार", "MISMATCH"),
    ("Sunita Devi", "Anita Devi", "MISMATCH"), ("Bhola Mahto", "Late Bhola Mahto", "MATCH"),
    ("Ramesh Lal", "Ramesh Lal Mahto", "MISMATCH"), ("Ganesh Oraon", "Ganesh Munda", "MISMATCH"),
    ("Sita Devi", "Gita Devi", "MISMATCH"), ("Rajesh Kumar", "Rajesh Kr.", "MATCH"),
    ("Ajay Kumar", "Vijay Kumar", "MISMATCH"), ("Ramesh Lal", "R. Lal", "MATCH"),
    ("Pankaj Tiwari", "Pankaj Tiwary", "MATCH"), ("Santosh Yadav", "Santosh Jadav", "MATCH"),
    ("Anil Kumar", "Sunil Kumar", "MISMATCH"), ("Manoj Sahu", "Manoj Sao", "MATCH"),
    ("Rekha Devi", "Rekha Kumari", "MISMATCH"), ("Pooja Kumari", "Puja Kumari", "MATCH"),
]


def run() -> dict:
    m = {t: {"MATCH": 0, "MISMATCH": 0, "UNSURE": 0} for t in ("MATCH", "MISMATCH")}
    misses = []
    for a, b, truth in PAIRS:
        got = name_match(a, b).result
        m[truth][got] += 1
        if got != truth:
            misses.append({"a": a, "b": b, "truth": truth, "got": got})
    false_ok = m["MISMATCH"]["MATCH"]  # the dangerous error: a real mismatch passed as a match
    return {"total": len(PAIRS), "correct": m["MATCH"]["MATCH"] + m["MISMATCH"]["MISMATCH"],
            "matrix": m, "missed_mismatches": false_ok, "misses": misses}


if __name__ == "__main__":
    r = run()
    print(f"names: {r['correct']}/{r['total']} correct; real mismatches passed as match: {r['missed_mismatches']}")
    print("  truth→got", r["matrix"])
    for x in r["misses"]:
        print("  MISS", x)
