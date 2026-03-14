from __future__ import annotations

import pytest

from rfork_planner.utils import (
    HeaderError,
    parse_add_seed_headers,
    parse_get_seed_headers,
    parse_put_seed_headers,
)


def test_parse_get_seed_requires_seed_key() -> None:
    with pytest.raises(HeaderError):
        parse_get_seed_headers({})


def test_parse_add_seed_valid() -> None:
    parsed = parse_add_seed_headers(
        {
                "SEED_KEY": "k",
                "SEED_IP": "1.2.3.4",
                "SEED_PORT": "1223",
                "SEED_RANK": "0",
                "SEED_REFCNT": "0",
            }
        )
    assert parsed.seed_key == "k"
    assert parsed.seed_port == 1223
    assert parsed.seed_rank == 0


def test_parse_add_seed_rejects_negative_or_invalid_ints() -> None:
    with pytest.raises(HeaderError):
        parse_add_seed_headers(
            {
                "SEED_KEY": "k",
                "SEED_IP": "1.2.3.4",
                "SEED_PORT": "0",
                "SEED_RANK": "0",
                "SEED_REFCNT": "0",
            }
        )

    with pytest.raises(HeaderError):
        parse_add_seed_headers(
            {
                "SEED_KEY": "k",
                "SEED_IP": "1.2.3.4",
                "SEED_PORT": "x",
                "SEED_RANK": "0",
                "SEED_REFCNT": "0",
            }
        )


def test_parse_put_seed_valid_and_invalid() -> None:
    parsed = parse_put_seed_headers(
        {
            "SEED_IP": "1.2.3.4",
            "SEED_PORT": "19000",
            "SEED_RANK": "1",
            "USER_ID": "u1",
        }
    )
    assert parsed.seed_port == 19000
    assert parsed.seed_rank == 1

    with pytest.raises(HeaderError):
        parse_put_seed_headers(
            {
                "SEED_IP": "1.2.3.4",
                "SEED_PORT": "-1",
                "SEED_RANK": "1",
                "USER_ID": "u1",
            }
        )
