"""Small in-process operational metrics with bounded memory."""

from __future__ import annotations

import math
import threading
from collections import defaultdict, deque


class AppMetrics:
    def __init__(self, sample_limit: int = 500) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, int] = defaultdict(int)
        self._durations: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=sample_limit)
        )

    def increment(self, key: str, amount: int = 1) -> None:
        with self._lock:
            self._counts[key] += amount

    def observe(self, key: str, milliseconds: float) -> None:
        with self._lock:
            self._durations[key].append(float(milliseconds))

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            counts = dict(self._counts)
            durations = {key: list(values) for key, values in self._durations.items()}
        latency: dict[str, dict[str, float | int]] = {}
        for key, values in durations.items():
            if not values:
                continue
            ordered = sorted(values)
            position = max(0, math.ceil(0.95 * len(ordered)) - 1)
            latency[key] = {
                "count": len(values),
                "average_ms": round(sum(values) / len(values), 3),
                "p95_ms": round(ordered[position], 3),
                "max_ms": round(ordered[-1], 3),
            }
        return {"counts": counts, "latency": latency}
