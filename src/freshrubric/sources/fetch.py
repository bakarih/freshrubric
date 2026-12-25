"""Fetch one company's job board and normalize it."""

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Final, NamedTuple, Protocol

import httpx

from freshrubric.postings import Board, NormalizeResult
from freshrubric.seeds import Seed
from freshrubric.sources import ashby, greenhouse, lever


class _Normalize(Protocol):
    def __call__(
        self, payload: object, *, board_token: str, company: str, retrieved_at: datetime
    ) -> NormalizeResult: ...


class _Source(NamedTuple):
    fetch: Callable[[httpx.Client, str], object]
    normalize: _Normalize


_SOURCES: Final[Mapping[Board, _Source]] = {
    "greenhouse": _Source(greenhouse.fetch, greenhouse.normalize),
    "lever": _Source(lever.fetch, lever.normalize),
    "ashby": _Source(ashby.fetch, ashby.normalize),
}


def fetch_payload(seed: Seed, client: httpx.Client) -> object:
    """Fetch one seed's board, without normalizing it.

    Args:
        seed: The company to fetch.
        client: The client from ``build_client``.

    Returns:
        The decoded payload, ready for ``normalize_payload``.

    Raises:
        FetchError: If the board gave no usable payload.
    """
    return _SOURCES[seed.board].fetch(client, seed.board_token)


def normalize_payload(
    seed: Seed, payload: object, *, retrieved_at: datetime
) -> NormalizeResult:
    """Normalize a payload from ``fetch_payload``.

    Args:
        seed: The company the payload came from.
        payload: The board's decoded payload.
        retrieved_at: When the fetch happened, stored on every posting.

    Returns:
        The postings that normalized, plus the ones skipped and why.

    Raises:
        pydantic.ValidationError: If the payload's top level isn't what the
            board normally sends.
    """
    return _SOURCES[seed.board].normalize(
        payload,
        board_token=seed.board_token,
        company=seed.company,
        retrieved_at=retrieved_at,
    )


def fetch_board(
    seed: Seed, client: httpx.Client, *, retrieved_at: datetime
) -> NormalizeResult:
    """Fetch every published posting of one seed's board and normalize them.

    Args:
        seed: The company to fetch.
        client: The client from ``build_client``.
        retrieved_at: When the fetch happened, stored on every posting.

    Returns:
        The postings that normalized, plus the ones skipped and why.

    Raises:
        FetchError: If the board gave no usable payload.
        pydantic.ValidationError: If the payload's top level isn't what the
            board normally sends.
    """
    payload = fetch_payload(seed, client)
    return normalize_payload(seed, payload, retrieved_at=retrieved_at)
