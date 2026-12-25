"""Fetch a company's job listing from the Greenhouse Job Board API."""

from typing import Final

import httpx

from freshrubric.sources.http import get_json

_BASE_URL: Final = "https://boards-api.greenhouse.io/v1/boards"


def fetch(client: httpx.Client, board_token: str) -> object:
    """Fetch every published job of one Greenhouse board, in one request.

    ``pay_transparency`` is documented only for single jobs, but the listing
    accepts it too, which saves a request per job (ADR-0006f).

    Args:
        client: The client from ``build_client``.
        board_token: The board's token, from the seed list.

    Returns:
        The decoded payload, ready for this board's ``normalize``.

    Raises:
        FetchError: If the board gave no usable payload.
    """
    return get_json(
        client,
        f"{_BASE_URL}/{board_token}/jobs",
        params={"content": "true", "pay_transparency": "true"},
    )
