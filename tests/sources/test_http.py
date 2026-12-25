from collections.abc import Callable

import httpx
import pytest

from freshrubric.sources.http import (
    BoardNotFoundError,
    BoardResponseError,
    BoardUnavailableError,
    FetchError,
    build_client,
    get_json,
)

URL = "https://boards.example/v1/jobs"

type Step = httpx.Response | Exception


class FakeBoard:
    """Plays back one scripted step per request and records what was sent."""

    def __init__(self, *steps: Step) -> None:
        self._steps = list(steps)
        self.requests: list[httpx.Request] = []
        self.waits: list[float] = []

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        step = self._steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    def get(self, **params: str | int) -> object:
        with build_client(httpx.MockTransport(self._handle)) as client:
            return get_json(client, URL, params=params, sleep=self.waits.append)


def ok() -> httpx.Response:
    return httpx.Response(200, json={"jobs": []})


def test_returns_the_decoded_json() -> None:
    board = FakeBoard(ok())
    assert board.get() == {"jobs": []}
    assert board.waits == []


def test_sends_the_params() -> None:
    board = FakeBoard(ok())
    board.get(content="true", skip=100)
    assert dict(board.requests[0].url.params) == {"content": "true", "skip": "100"}


def test_identifies_itself_with_a_link_to_the_repo() -> None:
    board = FakeBoard(ok())
    board.get()
    agent = board.requests[0].headers["User-Agent"]
    assert agent == "freshrubric (+https://github.com/bakarih/freshrubric)"


def test_client_timeouts() -> None:
    with build_client() as client:
        assert client.timeout.connect == 5
        assert client.timeout.read == 30


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retries_a_temporary_status(status: int) -> None:
    board = FakeBoard(httpx.Response(status), ok())
    assert board.get() == {"jobs": []}
    assert board.waits == [1]


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectTimeout("slow"),
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("refused"),
        httpx.RemoteProtocolError("dropped"),
    ],
)
def test_retries_a_failed_connection(error: Exception) -> None:
    board = FakeBoard(error, ok())
    assert board.get() == {"jobs": []}
    assert board.waits == [1]


def test_gives_up_after_four_attempts_with_growing_waits() -> None:
    board = FakeBoard(*(httpx.Response(503) for _ in range(4)))
    with pytest.raises(BoardUnavailableError, match="503"):
        board.get()
    assert len(board.requests) == 4
    assert board.waits == [1, 2, 4]


def test_gives_up_on_repeated_timeouts() -> None:
    board = FakeBoard(*(httpx.ReadTimeout("slow") for _ in range(4)))
    with pytest.raises(BoardUnavailableError, match="ReadTimeout"):
        board.get()
    assert len(board.requests) == 4


@pytest.mark.parametrize(
    ("header", "wait"),
    [
        ("7", 7),
        ("0", 0),
        ("30", 30),
        ("3600", 30),
        ("Fri, 25 Dec 2026 18:00:00 GMT", 1),
        ("-5", 1),
        ("", 1),
    ],
)
def test_retry_after_replaces_the_wait(header: str, wait: float) -> None:
    board = FakeBoard(httpx.Response(429, headers={"Retry-After": header}), ok())
    board.get()
    assert board.waits == [wait]


def test_a_missing_board_is_not_retried() -> None:
    board = FakeBoard(httpx.Response(404))
    with pytest.raises(BoardNotFoundError, match="404"):
        board.get()
    assert len(board.requests) == 1


@pytest.mark.parametrize("status", [301, 302, 400, 401, 403, 501])
def test_any_other_status_is_not_retried(status: int) -> None:
    response = httpx.Response(status, headers={"Location": "https://other.example/"})
    board = FakeBoard(response)
    with pytest.raises(BoardResponseError, match=str(status)):
        board.get()
    assert len(board.requests) == 1


@pytest.mark.parametrize("body", [b"", b"<html>Sorry</html>", b'{"jobs": [', b"\xff"])
def test_a_body_that_is_not_json_is_rejected(body: bytes) -> None:
    board = FakeBoard(httpx.Response(200, content=body))
    with pytest.raises(BoardResponseError, match="JSON"):
        board.get()
    assert len(board.requests) == 1


def test_a_corrupt_compressed_body_is_rejected() -> None:
    corrupt = httpx.Response(
        200,
        headers={"Content-Encoding": "gzip"},
        stream=httpx.ByteStream(b"this is not gzip"),
    )
    board = FakeBoard(corrupt)
    with pytest.raises(BoardResponseError, match="decompressed"):
        board.get()
    assert len(board.requests) == 1


@pytest.mark.parametrize(
    "error", [BoardUnavailableError, BoardNotFoundError, BoardResponseError]
)
def test_every_error_is_a_fetch_error(error: Callable[[str], Exception]) -> None:
    assert isinstance(error("x"), FetchError)


def test_errors_name_the_url_that_failed() -> None:
    board = FakeBoard(httpx.Response(403))
    with pytest.raises(BoardResponseError, match=URL):
        board.get()
