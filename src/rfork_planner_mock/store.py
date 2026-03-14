from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict
from typing import Callable

from rfork_planner_mock.models import LeaseRecord, SeedRecord
from rfork_planner_mock.scheduler import Scheduler


class Store:
    def __init__(
        self,
        *,
        heartbeat_ttl_sec: int,
        default_resource_points: int,
        scheduler: Scheduler,
        time_fn: Callable[[], float] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._seeds: dict[str, SeedRecord] = {}
        self._seeds_by_key: dict[str, set[str]] = defaultdict(set)
        self._leases: dict[str, LeaseRecord] = {}
        self._heartbeat_ttl_sec = heartbeat_ttl_sec
        self._default_resource_points = default_resource_points
        self._scheduler = scheduler
        self._time = time_fn or time.time

    @staticmethod
    def _seed_identity(seed_ip: str, seed_port: int, seed_rank: int) -> str:
        return f"{seed_ip}:{seed_port}:{seed_rank}"

    def add_seed(
        self,
        *,
        seed_key: str,
        seed_ip: str,
        seed_port: int,
        seed_rank: int,
        resource_total: int | None = None,
    ) -> SeedRecord:
        identity = self._seed_identity(seed_ip, seed_port, seed_rank)
        now = self._time()
        total = self._default_resource_points if resource_total is None else max(resource_total, 1)

        with self._lock:
            current = self._seeds.get(identity)
            if current is None:
                current = SeedRecord(
                    seed_key=seed_key,
                    seed_ip=seed_ip,
                    seed_port=seed_port,
                    seed_rank=seed_rank,
                    last_heartbeat_ts=now,
                    resource_total=total,
                    resource_used=0,
                )
                self._seeds[identity] = current
                self._seeds_by_key[seed_key].add(identity)
                return current

            if current.seed_key != seed_key:
                self._seeds_by_key[current.seed_key].discard(identity)
                self._seeds_by_key[seed_key].add(identity)
                current.seed_key = seed_key
            current.last_heartbeat_ts = now
            if resource_total is not None:
                current.resource_total = max(resource_total, 1)
                if current.resource_used > current.resource_total:
                    current.resource_used = current.resource_total
            return current

    def get_seed(self, *, seed_key: str) -> tuple[SeedRecord, LeaseRecord] | None:
        with self._lock:
            self.gc_stale_seeds_locked()
            seed_identities = self._seeds_by_key.get(seed_key, set())
            seeds = [self._seeds[sid] for sid in seed_identities if sid in self._seeds]
            selected = self._scheduler.choose_seed(seeds)
            if selected is None:
                return None

            selected.resource_used += 1
            user_id = uuid.uuid4().hex
            lease = LeaseRecord(
                user_id=user_id,
                seed_key=seed_key,
                seed_identity=selected.identity,
                allocated_points=1,
                leased_at=self._time(),
            )
            self._leases[user_id] = lease
            return selected, lease

    def put_seed(self, *, seed_ip: str, seed_port: int, seed_rank: int, user_id: str) -> bool:
        identity = self._seed_identity(seed_ip, seed_port, seed_rank)
        with self._lock:
            lease = self._leases.get(user_id)
            if lease is None:
                return False
            if lease.seed_identity != identity:
                return False

            seed = self._seeds.get(identity)
            if seed is not None:
                seed.resource_used = max(0, seed.resource_used - lease.allocated_points)
            del self._leases[user_id]
            return True

    def gc_stale_seeds(self) -> int:
        with self._lock:
            return self.gc_stale_seeds_locked()

    def gc_stale_seeds_locked(self) -> int:
        now = self._time()
        stale_ids = [
            sid for sid, seed in self._seeds.items() if (now - seed.last_heartbeat_ts) > self._heartbeat_ttl_sec
        ]
        if not stale_ids:
            return 0

        stale_set = set(stale_ids)
        for sid in stale_ids:
            seed = self._seeds.pop(sid)
            self._seeds_by_key[seed.seed_key].discard(sid)
            if not self._seeds_by_key[seed.seed_key]:
                del self._seeds_by_key[seed.seed_key]

        lease_ids = [uid for uid, lease in self._leases.items() if lease.seed_identity in stale_set]
        for uid in lease_ids:
            del self._leases[uid]

        return len(stale_ids)

    # White-box helpers for tests
    def debug_snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "seed_count": len(self._seeds),
                "lease_count": len(self._leases),
                "seeds": {
                    sid: {
                        "seed_key": s.seed_key,
                        "resource_total": s.resource_total,
                        "resource_used": s.resource_used,
                        "last_heartbeat_ts": s.last_heartbeat_ts,
                    }
                    for sid, s in self._seeds.items()
                },
                "leases": {
                    uid: {
                        "seed_identity": l.seed_identity,
                        "seed_key": l.seed_key,
                        "allocated_points": l.allocated_points,
                    }
                    for uid, l in self._leases.items()
                },
            }
