import httpx

from freshrubric.sources.ashby.client import fetch
from freshrubric.sources.http import build_client


def test_fetches_the_job_board_with_compensation() -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"jobs": [{"id": "a"}]})

    with build_client(httpx.MockTransport(handle)) as client:
        assert fetch(client, "tindercove") == {"jobs": [{"id": "a"}]}

    assert [str(r.url) for r in requests] == [
        "https://api.ashbyhq.com/posting-api/job-board/tindercove"
        "?includeCompensation=true"
    ]
