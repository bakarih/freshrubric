import httpx

from freshrubric.sources.greenhouse.client import fetch
from freshrubric.sources.http import build_client


def test_fetches_the_listing_with_content_and_pay() -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"jobs": [{"id": 1}]})

    with build_client(httpx.MockTransport(handle)) as client:
        assert fetch(client, "quillfeather") == {"jobs": [{"id": 1}]}

    assert [str(r.url) for r in requests] == [
        "https://boards-api.greenhouse.io/v1/boards/quillfeather/jobs"
        "?content=true&pay_transparency=true"
    ]
