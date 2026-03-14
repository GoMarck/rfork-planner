from __future__ import annotations

from rfork_planner_mock.models import SeedRecord
from rfork_planner_mock.scheduler import Scheduler


def make_seed(identity_idx: int, hb: float, used: int = 0, total: int = 1) -> SeedRecord:
    return SeedRecord(
        seed_key="k",
        seed_ip=f"10.0.0.{identity_idx}",
        seed_port=19000 + identity_idx,
        seed_rank=identity_idx,
        last_heartbeat_ts=hb,
        resource_total=total,
        resource_used=used,
    )


def test_scheduler_fifo_selects_oldest_heartbeat() -> None:
    scheduler = Scheduler("fifo")
    s1 = make_seed(1, hb=100)
    s2 = make_seed(2, hb=200)
    selected = scheduler.choose_seed([s2, s1])
    assert selected == s1


def test_scheduler_lru_selects_latest_heartbeat() -> None:
    scheduler = Scheduler("lru")
    s1 = make_seed(1, hb=100)
    s2 = make_seed(2, hb=200)
    selected = scheduler.choose_seed([s1, s2])
    assert selected == s2


def test_scheduler_skips_fully_used_seed() -> None:
    scheduler = Scheduler("fifo")
    s1 = make_seed(1, hb=100, used=1, total=1)
    s2 = make_seed(2, hb=200, used=0, total=1)
    selected = scheduler.choose_seed([s1, s2])
    assert selected == s2


def test_scheduler_returns_none_if_no_available_points() -> None:
    scheduler = Scheduler("fifo")
    s1 = make_seed(1, hb=100, used=1, total=1)
    assert scheduler.choose_seed([s1]) is None
