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
    source = _SOURCES[seed.board]
    return source.normalize(
        source.fetch(client, seed.board_token),
        board_token=seed.board_token,
        company=seed.company,
        retrieved_at=retrieved_at,
    )
