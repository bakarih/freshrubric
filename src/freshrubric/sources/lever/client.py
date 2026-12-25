"""Fetch a company's postings from the Lever Postings API."""

from typing import Final

import httpx

from freshrubric.sources.common import raw_source_id
from freshrubric.sources.http import BoardResponseError, get_json

_BASE_URL: Final = "https://api.lever.co/v0/postings"
_PAGE_SIZE: Final = 100
_MAX_PAGES: Final = 100


def fetch(client: httpx.Client, board_token: str) -> object:
    """Fetch every published posting of one Lever site, page by page.

    A posting added while the pages are being read shifts the rest along, so one
    can show up on two pages. The repeat is dropped.

    Args:
        client: The client from ``build_client``.
        board_token: The Lever site name, from the seed list.

    Returns:
        The pages joined into one list, ready for this board's ``normalize``.

    Raises:
        FetchError: If a page gave no usable payload, or the pages never end.
    """
    url = f"{_BASE_URL}/{board_token}"
    postings: list[object] = []
    seen: set[str] = set()
    for page_number in range(_MAX_PAGES):
        page = get_json(
            client,
            url,
            params={
                "mode": "json",
                "skip": page_number * _PAGE_SIZE,
                "limit": _PAGE_SIZE,
            },
        )
        if not isinstance(page, list):
            msg = f"{url} sent a page that isn't a list"
            raise BoardResponseError(msg)
        for posting in page:
            source_id = raw_source_id(posting)
            if source_id is None:
                postings.append(posting)
            elif source_id not in seen:
                seen.add(source_id)
                postings.append(posting)
        if len(page) < _PAGE_SIZE:
            return postings
    msg = f"{url} still had postings after {_MAX_PAGES} pages"
    raise BoardResponseError(msg)
