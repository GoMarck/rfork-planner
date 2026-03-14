#!/usr/bin/env python3
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass

import requests


@dataclass
class ServerHandle:
    proc: subprocess.Popen
    base_url: str


def _wait_healthz(base_url: str, timeout_sec: float = 15.0) -> None:
    deadline = time.time() + timeout_sec
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            resp = requests.get(f"{base_url}/healthz", timeout=1.0)
            if resp.status_code == 200:
                return
        except Exception as exc:  # pragma: no cover
            last_err = exc
        time.sleep(0.1)
    raise RuntimeError(f"planner healthz not ready in {timeout_sec}s, last_err={last_err}")


def _start_server(port: int, ttl_sec: int, sweep_sec: int, default_points: int) -> ServerHandle:
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    env = os.environ.copy()
    env["PYTHONPATH"] = os.path.join(root, "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["RFORK_MOCK_HOST"] = "127.0.0.1"
    env["RFORK_MOCK_PORT"] = str(port)
    env["RFORK_MOCK_HEARTBEAT_TTL_SEC"] = str(ttl_sec)
    env["RFORK_MOCK_HEARTBEAT_SWEEP_SEC"] = str(sweep_sec)
    env["RFORK_MOCK_DEFAULT_RESOURCE_POINTS"] = str(default_points)

    proc = subprocess.Popen(
        [sys.executable, "-m", "rfork_planner_mock.server"],
        cwd=root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    _wait_healthz(base_url)
    return ServerHandle(proc=proc, base_url=base_url)


def _stop_server(handle: ServerHandle) -> None:
    if handle.proc.poll() is not None:
        return
    handle.proc.send_signal(signal.SIGTERM)
    try:
        handle.proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        handle.proc.kill()


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _header(resp: requests.Response, key: str) -> str:
    value = resp.headers.get(key)
    _assert(value is not None and value != "", f"missing response header: {key}")
    return value


def run_protocol_check(base_url: str) -> None:
    seed_key = "modelA$strategyA$kv_both$0$0"
    seed_ip = "10.10.10.10"
    seed_port = "19000"
    seed_rank = "0"

    # 1) seed heartbeat/report (vLLM report_seed -> POST /add_seed)
    add_headers = {
        "SEED_KEY": seed_key,
        "SEED_IP": seed_ip,
        "SEED_PORT": seed_port,
        "SEED_RANK": seed_rank,
        "SEED_REFCNT": "0",
    }
    r = requests.post(f"{base_url}/add_seed", headers=add_headers, timeout=3.0)
    _assert(r.status_code == 200, f"add_seed should be 200, got {r.status_code}")

    # 2) vLLM get_seed should receive required headers.
    r1 = requests.get(f"{base_url}/get_seed", headers={"SEED_KEY": seed_key}, timeout=3.0)
    _assert(r1.status_code == 200, f"first get_seed should be 200, got {r1.status_code}")
    _assert(_header(r1, "SEED_IP") == seed_ip, "SEED_IP mismatch")
    _assert(_header(r1, "SEED_PORT") == seed_port, "SEED_PORT mismatch")
    _assert(_header(r1, "SEED_RANK") == seed_rank, "SEED_RANK mismatch")
    user_id = _header(r1, "USER_ID")

    # 3) resource point is occupied, second get_seed should be 404.
    r2 = requests.get(f"{base_url}/get_seed", headers={"SEED_KEY": seed_key}, timeout=3.0)
    _assert(r2.status_code == 404, f"second get_seed should be 404, got {r2.status_code}")

    # 4) release resource by put_seed, then get_seed works again.
    put_headers = {
        "SEED_IP": seed_ip,
        "SEED_PORT": seed_port,
        "SEED_RANK": seed_rank,
        "USER_ID": user_id,
    }
    r3 = requests.post(f"{base_url}/put_seed", headers=put_headers, timeout=3.0)
    _assert(r3.status_code == 200, f"put_seed should be 200, got {r3.status_code}")

    r4 = requests.get(f"{base_url}/get_seed", headers={"SEED_KEY": seed_key}, timeout=3.0)
    _assert(r4.status_code == 200, f"get_seed after put_seed should be 200, got {r4.status_code}")

    # 5) wrong USER_ID should fail with 404.
    bad_put = requests.post(
        f"{base_url}/put_seed",
        headers={
            "SEED_IP": seed_ip,
            "SEED_PORT": seed_port,
            "SEED_RANK": seed_rank,
            "USER_ID": "wrong-user-id",
        },
        timeout=3.0,
    )
    _assert(bad_put.status_code == 404, f"put_seed with wrong USER_ID should be 404, got {bad_put.status_code}")


def run_heartbeat_timeout_check(base_url: str) -> None:
    seed_key = "modelB$strategyB$kv_both$0$1"
    headers = {
        "SEED_KEY": seed_key,
        "SEED_IP": "10.10.10.11",
        "SEED_PORT": "19001",
        "SEED_RANK": "1",
        "SEED_REFCNT": "0",
    }
    r = requests.post(f"{base_url}/add_seed", headers=headers, timeout=3.0)
    _assert(r.status_code == 200, f"add_seed for ttl check should be 200, got {r.status_code}")

    # TTL=1s in this script. Sleep enough for sweep thread to evict stale seed.
    time.sleep(2.2)
    r2 = requests.get(f"{base_url}/get_seed", headers={"SEED_KEY": seed_key}, timeout=3.0)
    _assert(r2.status_code == 404, f"stale seed should be evicted and return 404, got {r2.status_code}")


def main() -> int:
    port = 18081
    handle = _start_server(port=port, ttl_sec=1, sweep_sec=1, default_points=1)
    try:
        run_protocol_check(handle.base_url)
        run_heartbeat_timeout_check(handle.base_url)
    finally:
        _stop_server(handle)

    print("[PASS] rfork-planner local protocol e2e checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
