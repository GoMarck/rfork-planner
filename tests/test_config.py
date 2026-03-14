from __future__ import annotations

import pytest

from rfork_planner_mock.config import Settings


def test_settings_reject_invalid_values() -> None:
    with pytest.raises(ValueError):
        Settings(port=0)
    with pytest.raises(ValueError):
        Settings(heartbeat_ttl_sec=0)
    with pytest.raises(ValueError):
        Settings(heartbeat_sweep_sec=0)
    with pytest.raises(ValueError):
        Settings(default_resource_points=0)
    with pytest.raises(ValueError):
        Settings(alloc_policy="random")


def test_settings_accepts_uppercase_env_normalization() -> None:
    cfg = Settings(alloc_policy="lru")
    assert cfg.alloc_policy == "lru"
