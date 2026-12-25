from collections.abc import Callable

import httpx
import pytest

from freshrubric.sources.http import BoardResponseError, build_client
from freshrubric.sources.lever.client import fetch

type Handler = Callable[[httpx.Request], httpx.Response]


def jobs(start: int, stop: int) -> list[object]:
    return [{"id": f"job-{n}"} for n in range(start, stop)]


def board_of(postings: list[object], seen: list[httpx.Request]) -> Handler:
    """Serve ``postings`` the way Lever does, by ``skip`` and ``limit``."""

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        skip = int(request.url.params["skip"])
        limit = int(request.url.params["limit"])
        return httpx.Response(200, json=postings[skip : skip + limit])

    return handle


def run(handler: Handler) -> object:
    with build_client(httpx.MockTransport(handler)) as client:
        return fetch(client, "harborlight")


def test_a_small_board_takes_one_request() -> None:
    seen: list[httpx.Request] = []
    assert run(board_of(jobs(0, 3), seen)) == jobs(0, 3)
    assert [str(r.url) for r in seen] == [
        "https://api.lever.co/v0/postings/harborlight?mode=json&skip=0&limit=100"
    ]


@pytest.mark.parametrize(
    ("total", "skips"),
    [(0, [0]), (99, [0]), (100, [0, 100]), (101, [0, 100]), (250, [0, 100, 200])],
)
def test_pages_are_joined_in_order(total: int, skips: list[int]) -> None:
    seen: list[httpx.Request] = []
    assert run(board_of(jobs(0, total), seen)) == jobs(0, total)
    assert [int(r.url.params["skip"]) for r in seen] == skips


def test_a_posting_repeated_across_pages_is_kept_once() -> None:
    # A job added between two requests pushes the last one onto the next page.
    pages = {"0": jobs(0, 100), "100": jobs(99, 120)}

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=pages[request.url.params["skip"]])

    assert run(handle) == jobs(0, 120)


def test_postings_without_an_id_are_all_kept() -> None:
    # The normalizer reports them as skipped, so they must reach it.
    odd: list[object] = [{"text": "no id"}, "not an object", {"text": "no id"}]
    assert run(board_of(odd, [])) == odd


@pytest.mark.parametrize("body", [b'{"ok": false}', b"null", b'"nope"'])
def test_a_page_that_is_not_a_list_is_rejected(body: bytes) -> None:
    with pytest.raises(BoardResponseError, match="list"):
        run(lambda _: httpx.Response(200, content=body))


def test_a_board_that_never_ends_is_rejected() -> None:
    seen: list[httpx.Request] = []
    with pytest.raises(BoardResponseError, match="100 pages"):
        run(board_of(jobs(0, 10_100), seen))
    assert len(seen) == 100
