from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from rfork_planner_mock.api import build_router
from rfork_planner_mock.config import Settings
from rfork_planner_mock.gc import HeartbeatGc
from rfork_planner_mock.scheduler import Scheduler
from rfork_planner_mock.store import Store


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()
    scheduler = Scheduler(cfg.alloc_policy)
    store = Store(
        heartbeat_ttl_sec=cfg.heartbeat_ttl_sec,
        default_resource_points=cfg.default_resource_points,
        scheduler=scheduler,
    )
    gc_runner = HeartbeatGc(store, cfg.heartbeat_sweep_sec)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        gc_runner.start()
        try:
            yield
        finally:
            gc_runner.stop()

    app = FastAPI(title="rfork planner mock", version="0.1.0", lifespan=lifespan)
    app.include_router(build_router(store))

    app.state.settings = cfg
    app.state.store = store
    app.state.gc_runner = gc_runner
    return app
