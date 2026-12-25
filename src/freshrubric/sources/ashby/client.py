"""Fetch a company's job board from the Ashby public posting API."""

from typing import Final

import httpx

from freshrubric.sources.http import get_json

_BASE_URL: Final = "https://api.ashbyhq.com/posting-api/job-board"


def fetch(client: httpx.Client, board_token: str) -> object:
    """Fetch every published job of one Ashby board, in one request.

    Args:
        client: The client from ``build_client``.
        board_token: The Ashby board name, from the seed list.

    Returns:
        The decoded payload, ready for this board's ``normalize``.

    Raises:
        FetchError: If the board gave no usable payload.
    """
    return get_json(
        client,
        f"{_BASE_URL}/{board_token}",
        params={"includeCompensation": "true"},
    )
