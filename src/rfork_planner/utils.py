from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


class HeaderError(ValueError):
    pass


@dataclass(frozen=True)
class AddSeedHeaders:
    seed_key: str
    seed_ip: str
    seed_port: int
    seed_rank: int
    seed_refcnt: int


@dataclass(frozen=True)
class GetSeedHeaders:
    seed_key: str


@dataclass(frozen=True)
class PutSeedHeaders:
    seed_ip: str
    seed_port: int
    seed_rank: int
    user_id: str


def _required(headers: Mapping[str, str], key: str) -> str:
    value = headers.get(key)
    if value is None or value == "":
        raise HeaderError(f"missing required header: {key}")
    return value


def _parse_int(value: str, key: str, *, minimum: int = 0) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise HeaderError(f"invalid integer header {key}: {value}") from exc
    if parsed < minimum:
        raise HeaderError(f"header {key} must be >= {minimum}, got {parsed}")
    return parsed


def parse_add_seed_headers(headers: Mapping[str, str]) -> AddSeedHeaders:
    return AddSeedHeaders(
        seed_key=_required(headers, "SEED_KEY"),
        seed_ip=_required(headers, "SEED_IP"),
        seed_port=_parse_int(_required(headers, "SEED_PORT"), "SEED_PORT", minimum=1),
        seed_rank=_parse_int(_required(headers, "SEED_RANK"), "SEED_RANK", minimum=0),
        seed_refcnt=_parse_int(_required(headers, "SEED_REFCNT"), "SEED_REFCNT", minimum=0),
    )


def parse_get_seed_headers(headers: Mapping[str, str]) -> GetSeedHeaders:
    return GetSeedHeaders(seed_key=_required(headers, "SEED_KEY"))


def parse_put_seed_headers(headers: Mapping[str, str]) -> PutSeedHeaders:
    return PutSeedHeaders(
        seed_ip=_required(headers, "SEED_IP"),
        seed_port=_parse_int(_required(headers, "SEED_PORT"), "SEED_PORT", minimum=1),
        seed_rank=_parse_int(_required(headers, "SEED_RANK"), "SEED_RANK", minimum=0),
        user_id=_required(headers, "USER_ID"),
    )
