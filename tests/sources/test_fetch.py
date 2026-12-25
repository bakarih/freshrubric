from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from freshrubric.postings import Board
from freshrubric.seeds import Seed
from freshrubric.sources.fetch import fetch_board
from freshrubric.sources.http import BoardNotFoundError, build_client

FIXTURES = Path(__file__).parents[1] / "fixtures"
SITE = "acme"
RETRIEVED = datetime(2026, 12, 25, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("board", "host", "fixture"),
    [
        ("greenhouse", "boards-api.greenhouse.io", "greenhouse/jobs.json"),
        ("lever", "api.lever.co", "lever/postings.json"),
        ("ashby", "api.ashbyhq.com", "ashby/job_board.json"),
    ],
)
def test_fetches_and_normalizes_with_the_right_board(
    board: Board, host: str, fixture: str
) -> None:
    body = (FIXTURES / fixture).read_bytes()

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.host == host
        assert f"/{SITE}" in request.url.path
        return httpx.Response(200, content=body)

    seed = Seed(board=board, board_token=SITE, company="Acme")
    with build_client(httpx.MockTransport(handle)) as client:
        result = fetch_board(seed, client, retrieved_at=RETRIEVED)

    assert result.postings
    for posting in result.postings:
        assert posting.id.startswith(f"{board}:{SITE}:")
        assert posting.retrieved_at == RETRIEVED
    if board != "greenhouse":  # Greenhouse payloads carry their own company name.
        assert {p.company for p in result.postings} == {"Acme"}


def test_a_fetch_error_reaches_the_caller() -> None:
    seed = Seed(board="lever", board_token=SITE, company="Gone")
    transport = httpx.MockTransport(lambda _: httpx.Response(404))
    with build_client(transport) as client, pytest.raises(BoardNotFoundError):
        fetch_board(seed, client, retrieved_at=RETRIEVED)
