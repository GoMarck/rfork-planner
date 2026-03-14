from __future__ import annotations

from rfork_planner_mock.scheduler import Scheduler
from rfork_planner_mock.store import Store


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def time(self) -> float:
        return self.now

    def tick(self, seconds: float) -> None:
        self.now += seconds


def build_store(clock: FakeClock, default_points: int = 1, ttl: int = 60) -> Store:
    return Store(
        heartbeat_ttl_sec=ttl,
        default_resource_points=default_points,
        scheduler=Scheduler("fifo"),
        time_fn=clock.time,
    )


def test_store_capacity_occupy_and_release() -> None:
    clock = FakeClock()
    store = build_store(clock, default_points=1)
    store.add_seed(seed_key="k", seed_ip="1.1.1.1", seed_port=19000, seed_rank=0)

    first = store.get_seed(seed_key="k")
    assert first is not None

    second = store.get_seed(seed_key="k")
    assert second is None

    seed, lease = first
    assert store.put_seed(
        seed_ip=seed.seed_ip,
        seed_port=seed.seed_port,
        seed_rank=seed.seed_rank,
        user_id=lease.user_id,
    )

    third = store.get_seed(seed_key="k")
    assert third is not None


def test_store_rejects_release_for_wrong_identity() -> None:
    clock = FakeClock()
    store = build_store(clock)
    store.add_seed(seed_key="k", seed_ip="1.1.1.1", seed_port=19000, seed_rank=0)

    assigned = store.get_seed(seed_key="k")
    assert assigned is not None
    _, lease = assigned

    assert not store.put_seed(
        seed_ip="2.2.2.2",
        seed_port=19000,
        seed_rank=0,
        user_id=lease.user_id,
    )


def test_store_gc_removes_stale_seeds_and_leases() -> None:
    clock = FakeClock()
    store = build_store(clock, ttl=60)
    store.add_seed(seed_key="k", seed_ip="1.1.1.1", seed_port=19000, seed_rank=0)

    assigned = store.get_seed(seed_key="k")
    assert assigned is not None

    clock.tick(61)
    removed = store.gc_stale_seeds()
    assert removed == 1

    snapshot = store.debug_snapshot()
    assert snapshot["seed_count"] == 0
    assert snapshot["lease_count"] == 0


def test_store_heartbeat_refresh_prevents_gc() -> None:
    clock = FakeClock()
    store = build_store(clock, ttl=60)
    store.add_seed(seed_key="k", seed_ip="1.1.1.1", seed_port=19000, seed_rank=0)

    clock.tick(40)
    store.add_seed(seed_key="k", seed_ip="1.1.1.1", seed_port=19000, seed_rank=0)

    clock.tick(30)
    removed = store.gc_stale_seeds()
    assert removed == 0


def test_store_can_allocate_multiple_points_per_seed() -> None:
    clock = FakeClock()
    store = build_store(clock, default_points=2)
    store.add_seed(seed_key="k", seed_ip="1.1.1.1", seed_port=19000, seed_rank=0)

    a = store.get_seed(seed_key="k")
    b = store.get_seed(seed_key="k")
    c = store.get_seed(seed_key="k")

    assert a is not None
    assert b is not None
    assert c is None
