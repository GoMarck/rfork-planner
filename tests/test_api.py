from __future__ import annotations

import time

from fastapi.testclient import TestClient

from rfork_planner_mock.app import create_app
from rfork_planner_mock.config import Settings


def build_client(
    *,
    ttl: int = 60,
    sweep: int = 1,
    points: int = 1,
    alloc_policy: str = "fifo",
) -> TestClient:
    app = create_app(
        Settings(
            host="127.0.0.1",
            port=18080,
            heartbeat_ttl_sec=ttl,
            heartbeat_sweep_sec=sweep,
            default_resource_points=points,
            alloc_policy=alloc_policy,
        )
    )
    return TestClient(app)


def add_seed(client: TestClient, seed_key: str = "k", ip: str = "1.1.1.1", port: str = "19000", rank: str = "0"):
    return client.post(
        "/add_seed",
        headers={
            "SEED_KEY": seed_key,
            "SEED_IP": ip,
            "SEED_PORT": port,
            "SEED_RANK": rank,
            "SEED_REFCNT": "0",
        },
    )


def test_api_add_get_put_happy_path() -> None:
    with build_client() as client:
        assert add_seed(client).status_code == 200

        get_resp = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert get_resp.status_code == 200
        assert get_resp.headers["SEED_IP"] == "1.1.1.1"
        assert get_resp.headers["SEED_PORT"] == "19000"
        assert get_resp.headers["SEED_RANK"] == "0"
        assert get_resp.headers["USER_ID"]

        put_resp = client.post(
            "/put_seed",
            headers={
                "SEED_IP": get_resp.headers["SEED_IP"],
                "SEED_PORT": get_resp.headers["SEED_PORT"],
                "SEED_RANK": get_resp.headers["SEED_RANK"],
                "USER_ID": get_resp.headers["USER_ID"],
            },
        )
        assert put_resp.status_code == 200


def test_api_get_seed_returns_404_when_capacity_full_until_put() -> None:
    with build_client(points=1) as client:
        add_seed(client)

        first = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert first.status_code == 200

        second = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert second.status_code == 404

        release = client.post(
            "/put_seed",
            headers={
                "SEED_IP": first.headers["SEED_IP"],
                "SEED_PORT": first.headers["SEED_PORT"],
                "SEED_RANK": first.headers["SEED_RANK"],
                "USER_ID": first.headers["USER_ID"],
            },
        )
        assert release.status_code == 200

        third = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert third.status_code == 200


def test_api_get_seed_returns_404_without_any_seed() -> None:
    with build_client() as client:
        resp = client.get("/get_seed", headers={"SEED_KEY": "missing"})
        assert resp.status_code == 404


def test_api_put_seed_returns_404_for_unknown_user_id() -> None:
    with build_client() as client:
        add_seed(client)
        resp = client.post(
            "/put_seed",
            headers={
                "SEED_IP": "1.1.1.1",
                "SEED_PORT": "19000",
                "SEED_RANK": "0",
                "USER_ID": "unknown",
            },
        )
        assert resp.status_code == 404


def test_api_header_validation_missing_or_invalid() -> None:
    with build_client() as client:
        bad_add = client.post(
            "/add_seed",
            headers={
                "SEED_KEY": "k",
                "SEED_IP": "1.1.1.1",
                "SEED_PORT": "x",
                "SEED_RANK": "0",
                "SEED_REFCNT": "0",
            },
        )
        assert bad_add.status_code == 400

        bad_get = client.get("/get_seed", headers={})
        assert bad_get.status_code == 400

        bad_put = client.post(
            "/put_seed",
            headers={
                "SEED_IP": "1.1.1.1",
                "SEED_PORT": "19000",
                "SEED_RANK": "0",
            },
        )
        assert bad_put.status_code == 400


def test_api_heartbeat_timeout_removes_seed_after_60s_semantics() -> None:
    with build_client(ttl=1, sweep=1) as client:
        assert add_seed(client).status_code == 200
        first = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert first.status_code == 200

        # Release to avoid capacity effect; then wait for heartbeat timeout gc.
        release = client.post(
            "/put_seed",
            headers={
                "SEED_IP": first.headers["SEED_IP"],
                "SEED_PORT": first.headers["SEED_PORT"],
                "SEED_RANK": first.headers["SEED_RANK"],
                "USER_ID": first.headers["USER_ID"],
            },
        )
        assert release.status_code == 200

        time.sleep(2.2)
        after_gc = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert after_gc.status_code == 404


def test_api_refresh_heartbeat_keeps_seed_alive() -> None:
    with build_client(ttl=2, sweep=1) as client:
        assert add_seed(client).status_code == 200
        time.sleep(1.0)
        assert add_seed(client).status_code == 200
        time.sleep(1.2)

        resp = client.get("/get_seed", headers={"SEED_KEY": "k"})
        assert resp.status_code == 200
