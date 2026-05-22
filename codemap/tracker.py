"""Token usage tracker — daily budget + per-agent breakdown."""

import json
import time
from collections import defaultdict
from pathlib import Path
from threading import Lock


class TokenTracker:
    """Tracks MiMo token usage across agents and runs."""

    def __init__(self, daily_budget: int = 10_000_000, persist_path: str | None = None):
        self.daily_budget = daily_budget
        self.persist_path = Path(persist_path) if persist_path else None
        self._lock = Lock()
        self._records: list[dict] = []
        self._by_agent: dict[str, int] = defaultdict(int)
        self._by_run: dict[str, int] = defaultdict(int)
        self._day_start = time.time()
        self._day_total = 0
        if self.persist_path and self.persist_path.exists():
            self._load()

    def record(self, tokens: int, agent: str = "", run_id: str = ""):
        with self._lock:
            self._roll_day()
            self._records.append({
                "ts": time.time(),
                "tokens": tokens,
                "agent": agent,
                "run_id": run_id,
            })
            self._by_agent[agent] += tokens
            self._by_run[run_id] += tokens
            self._day_total += tokens
            self._persist()

    def _roll_day(self):
        if time.time() - self._day_start > 86400:
            self._day_start = time.time()
            self._day_total = 0

    def stats(self) -> dict:
        with self._lock:
            self._roll_day()
            return {
                "daily_budget": self.daily_budget,
                "daily_used": self._day_total,
                "daily_remaining": max(0, self.daily_budget - self._day_total),
                "total_runs": len(self._by_run),
                "by_agent": dict(self._by_agent),
                "recent_runs": list(self._by_run.items())[-10:],
            }

    def _persist(self):
        if not self.persist_path:
            return
        try:
            self.persist_path.parent.mkdir(parents=True, exist_ok=True)
            self.persist_path.write_text(json.dumps({
                "records": self._records[-1000:],
                "by_agent": dict(self._by_agent),
                "by_run": dict(self._by_run),
                "day_start": self._day_start,
                "day_total": self._day_total,
            }))
        except Exception:
            pass

    def _load(self):
        try:
            data = json.loads(self.persist_path.read_text())
            self._records = data.get("records", [])
            self._by_agent = defaultdict(int, data.get("by_agent", {}))
            self._by_run = defaultdict(int, data.get("by_run", {}))
            self._day_start = data.get("day_start", time.time())
            self._day_total = data.get("day_total", 0)
        except Exception:
            pass
