"""The one way freshrubric calls a job board (ADR-0006)."""

import time
from collections.abc import Callable, Mapping
from http import HTTPStatus
from typing import Final

import httpx

_USER_AGENT: Final = "freshrubric (+https://github.com/bakarih/freshrubric)"
_TIMEOUT: Final = httpx.Timeout(30.0, connect=5.0)
_RETRIED_STATUSES: Final = frozenset({429, 500, 502, 503, 504})
# One wait between each pair of attempts, so three waits make four attempts.
_WAITS_SECONDS: Final = (1.0, 2.0, 4.0)
_MAX_RETRY_AFTER_SECONDS: Final = 30.0


class FetchError(Exception):
    """A job board request that gave no usable payload."""


class BoardUnavailableError(FetchError):
    """The board is down, timing out, or rate limiting.

    Attributes:
        retry_after: Seconds the board asked callers to wait, if it said.
    """

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        """Store the message and how long the board asked callers to wait."""
        super().__init__(message)
        self.retry_after = retry_after


class BoardNotFoundError(FetchError):
    """The board doesn't exist, so its token is wrong or retired."""


class BoardResponseError(FetchError):
    """The board answered with something other than the JSON asked for."""


def build_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """Build the HTTP client every board call uses.

    Args:
        transport: Replaces the network in tests.

    Returns:
        A client with timeouts and a ``User-Agent`` that links to this repo. It
        doesn't follow redirects.
    """
    return httpx.Client(
        headers={"User-Agent": _USER_AGENT}, timeout=_TIMEOUT, transport=transport
    )


def get_json(
    client: httpx.Client,
    url: str,
    *,
    params: Mapping[str, str | int] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> object:
    """GET a URL and decode its JSON, retrying temporary failures (ADR-0006b).

    Args:
        client: The client from ``build_client``.
        url: The URL, without a query string.
        params: The query parameters.
        sleep: Waits between attempts. Replaced in tests.

    Returns:
        The decoded JSON.

    Raises:
        BoardUnavailableError: If every attempt failed in a way worth retrying.
        BoardNotFoundError: If the board answered 404.
        BoardResponseError: If the board answered with any other error, a
            redirect, or a body that isn't JSON.
    """
    for wait in _WAITS_SECONDS:
        try:
            return _get_once(client, url, params)
        except BoardUnavailableError as error:
            sleep(wait if error.retry_after is None else error.retry_after)
    return _get_once(client, url, params)


def _get_once(
    client: httpx.Client, url: str, params: Mapping[str, str | int] | None
) -> object:
    try:
        response = client.get(url, params=params)
    except httpx.TransportError as error:
        msg = f"{url} failed: {type(error).__name__}"
        raise BoardUnavailableError(msg) from error
    except httpx.DecodingError as error:
        msg = f"{url} sent a body that can't be decompressed"
        raise BoardResponseError(msg) from error

    status = response.status_code
    if status in _RETRIED_STATUSES:
        msg = f"{url} answered {status}"
        raise BoardUnavailableError(msg, retry_after=_retry_after(response))
    if status == HTTPStatus.NOT_FOUND:
        msg = f"{url} answered {status}"
        raise BoardNotFoundError(msg)
    if not response.is_success:
        msg = f"{url} answered {status}"
        raise BoardResponseError(msg)

    try:
        payload: object = response.json()
    except ValueError as error:
        msg = f"{url} sent a body that isn't JSON"
        raise BoardResponseError(msg) from error
    return payload


def _retry_after(response: httpx.Response) -> float | None:
    """Read ``Retry-After`` in seconds. Its date form is ignored."""
    raw = response.headers.get("Retry-After", "")
    if not (raw.isascii() and raw.isdigit()):
        return None
    return min(float(raw), _MAX_RETRY_AFTER_SECONDS)
