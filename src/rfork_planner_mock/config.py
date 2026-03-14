from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 18080
    heartbeat_ttl_sec: int = 60
    heartbeat_sweep_sec: int = 5
    default_resource_points: int = 1
    alloc_policy: str = "fifo"

    def __post_init__(self) -> None:
        if self.port <= 0:
            raise ValueError("port must be > 0")
        if self.heartbeat_ttl_sec <= 0:
            raise ValueError("heartbeat_ttl_sec must be > 0")
        if self.heartbeat_sweep_sec <= 0:
            raise ValueError("heartbeat_sweep_sec must be > 0")
        if self.default_resource_points <= 0:
            raise ValueError("default_resource_points must be > 0")
        if self.alloc_policy not in {"fifo", "lru"}:
            raise ValueError("alloc_policy must be one of: fifo, lru")

    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            host=os.getenv("RFORK_MOCK_HOST", "0.0.0.0"),
            port=int(os.getenv("RFORK_MOCK_PORT", "18080")),
            heartbeat_ttl_sec=int(os.getenv("RFORK_MOCK_HEARTBEAT_TTL_SEC", "60")),
            heartbeat_sweep_sec=int(os.getenv("RFORK_MOCK_HEARTBEAT_SWEEP_SEC", "5")),
            default_resource_points=int(os.getenv("RFORK_MOCK_DEFAULT_RESOURCE_POINTS", "1")),
            alloc_policy=os.getenv("RFORK_MOCK_ALLOC_POLICY", "fifo").lower(),
        )
