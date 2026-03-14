from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SeedRecord:
    seed_key: str
    seed_ip: str
    seed_port: int
    seed_rank: int
    last_heartbeat_ts: float
    resource_total: int
    resource_used: int = 0

    @property
    def identity(self) -> str:
        return f"{self.seed_ip}:{self.seed_port}:{self.seed_rank}"

    @property
    def available_points(self) -> int:
        return max(self.resource_total - self.resource_used, 0)


@dataclass
class LeaseRecord:
    user_id: str
    seed_key: str
    seed_identity: str
    allocated_points: int
    leased_at: float
