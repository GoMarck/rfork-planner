from __future__ import annotations

from typing import Iterable

from rfork_planner_mock.models import SeedRecord


class Scheduler:
    def __init__(self, alloc_policy: str = "fifo") -> None:
        if alloc_policy not in {"fifo", "lru"}:
            raise ValueError(f"unsupported alloc policy: {alloc_policy}")
        self.alloc_policy = alloc_policy

    def choose_seed(self, seeds: Iterable[SeedRecord]) -> SeedRecord | None:
        candidates = [seed for seed in seeds if seed.available_points > 0]
        if not candidates:
            return None

        if self.alloc_policy == "fifo":
            return min(candidates, key=lambda s: (s.last_heartbeat_ts, s.identity))

        return max(candidates, key=lambda s: (s.last_heartbeat_ts, s.identity))
