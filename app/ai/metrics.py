"""In-memory measurements of AI calls and chat turns for the operator dashboard.

Only the operation name, outcome, latency and number of keys tried are kept — never message text,
names or numbers from a case. The buffer holds the most recent calls per operation, so memory stays flat.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

# Gemini 3.5 Flash-Lite, standard paid tier, USD per 1M tokens (thinking tokens bill as output). Checked 11 Dec 2026.
PRICE_IN_PER_M, PRICE_OUT_PER_M = 0.30, 2.50
PRICE_SOURCE = "https://ai.google.dev/gemini-api/docs/pricing (Gemini 3.5 Flash-Lite, checked 11 Dec 2026)"


class Metrics:
    def __init__(self, size: int = 500):
        self._size = size
        self._ops: dict[str, deque] = defaultdict(lambda: deque(maxlen=self._size))
        self._lock = threading.Lock()
        self.backup_model_used = 0
        self.outages = 0
        self.tokens_in = self.tokens_out = 0
        self.started = time.time()

    def tokens(self, tokens_in: int, tokens_out: int) -> None:
        with self._lock:
            self.tokens_in += int(tokens_in or 0)
            self.tokens_out += int(tokens_out or 0)

    def record(self, op: str, ok: bool, ms: float, tries: int = 1) -> None:
        with self._lock:
            self._ops[op].append((bool(ok), float(ms), int(tries)))

    def backup(self) -> None:
        with self._lock:
            self.backup_model_used += 1

    def outage(self) -> None:
        with self._lock:
            self.outages += 1

    @staticmethod
    def _pct(sorted_ms: list[float], p: int) -> int:
        if not sorted_ms:
            return 0
        i = max(0, min(len(sorted_ms) - 1, -(-p * len(sorted_ms) // 100) - 1))  # nearest-rank
        return round(sorted_ms[i])

    def summary(self) -> dict:
        with self._lock:
            ops = {}
            for op, rows in self._ops.items():
                ms = sorted(r[1] for r in rows)
                ops[op] = {"calls": len(rows), "ok": sum(r[0] for r in rows), "retries": sum(r[2] - 1 for r in rows),
                           "p50_ms": self._pct(ms, 50), "p95_ms": self._pct(ms, 95)}
            cost = round(self.tokens_in * PRICE_IN_PER_M / 1e6 + self.tokens_out * PRICE_OUT_PER_M / 1e6, 6)
            turns = len(self._ops.get("turn", ()))
            return {"ops": ops, "backup_model_used": self.backup_model_used, "outages": self.outages,
                    "tokens_in": self.tokens_in, "tokens_out": self.tokens_out, "cost_usd": cost,
                    "cost_usd_per_turn": round(cost / turns, 6) if turns else None, "price_source": PRICE_SOURCE,
                    "since": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.started))}
