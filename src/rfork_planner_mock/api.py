from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from rfork_planner_mock.store import Store
from rfork_planner_mock.utils import (
    HeaderError,
    parse_add_seed_headers,
    parse_get_seed_headers,
    parse_put_seed_headers,
)


def build_router(store: Store) -> APIRouter:
    router = APIRouter()

    @router.post("/add_seed")
    def add_seed(request: Request) -> Response:
        try:
            parsed = parse_add_seed_headers(request.headers)
        except HeaderError as err:
            return Response(content=str(err), status_code=status.HTTP_400_BAD_REQUEST)

        store.add_seed(
            seed_key=parsed.seed_key,
            seed_ip=parsed.seed_ip,
            seed_port=parsed.seed_port,
            seed_rank=parsed.seed_rank,
            # vLLM currently sends SEED_REFCNT=0 as heartbeat metadata.
            # Capacity is controlled by planner config, not by this field.
            resource_total=None,
        )
        return Response(status_code=status.HTTP_200_OK)

    @router.get("/get_seed")
    def get_seed(request: Request) -> Response:
        try:
            parsed = parse_get_seed_headers(request.headers)
        except HeaderError as err:
            return Response(content=str(err), status_code=status.HTTP_400_BAD_REQUEST)

        result = store.get_seed(seed_key=parsed.seed_key)
        if result is None:
            return Response(content="no available seed", status_code=status.HTTP_404_NOT_FOUND)

        seed, lease = result
        response = Response(status_code=status.HTTP_200_OK)
        response.headers["SEED_IP"] = seed.seed_ip
        response.headers["SEED_PORT"] = str(seed.seed_port)
        response.headers["SEED_RANK"] = str(seed.seed_rank)
        response.headers["USER_ID"] = lease.user_id
        return response

    @router.post("/put_seed")
    def put_seed(request: Request) -> Response:
        try:
            parsed = parse_put_seed_headers(request.headers)
        except HeaderError as err:
            return Response(content=str(err), status_code=status.HTTP_400_BAD_REQUEST)

        released = store.put_seed(
            seed_ip=parsed.seed_ip,
            seed_port=parsed.seed_port,
            seed_rank=parsed.seed_rank,
            user_id=parsed.user_id,
        )
        if not released:
            return Response(content="lease not found", status_code=status.HTTP_404_NOT_FOUND)

        return Response(status_code=status.HTTP_200_OK)

    @router.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/debug/snapshot")
    def debug_snapshot() -> dict[str, object]:
        return store.debug_snapshot()

    return router
