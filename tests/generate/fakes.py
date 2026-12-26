"""A scripted stand-in for the chat model, behind the real LangChain client."""

import json
from typing import Any

import httpx2

from freshrubric.generate.writer import Writer, connect


class FakeModel:
    """Answers each request with the next reply, and keeps what it was asked.

    A number is an error status, and None is a refusal.
    """

    def __init__(self, *replies: object) -> None:
        self.replies = list(replies)
        self.requests: list[httpx2.Request] = []

    def writer(self) -> Writer:
        return connect(
            "https://oai-acme.openai.azure.com",
            lambda: "a-token",
            http_client=httpx2.Client(transport=httpx2.MockTransport(self._answer)),
        )

    def asked(self, turn: int = 0) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.requests[turn].content)
        return body

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        # The client tries again after some errors, so the last reply repeats.
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx2.Response(reply, json={"error": {"message": "no"}})
        text = reply if isinstance(reply, str) else json.dumps(reply)
        message = {"role": "assistant", "content": text, "refusal": None}
        if reply is None:
            message = {"role": "assistant", "content": None, "refusal": "I can't."}
        return httpx2.Response(
            200,
            json={
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-5.4-mini",
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                "usage": {
                    "prompt_tokens": 1000,
                    "completion_tokens": 100,
                    "total_tokens": 1100,
                },
            },
        )


def line(text: str, quote: str, source: int = 1) -> dict[str, object]:
    return {"text": text, "source": source, "quote": quote}


def draft(**sections: object) -> dict[str, object]:
    empty: dict[str, object] = {
        "summary": "A short summary.",
        "responsibilities": [],
        "requirements": [],
        "nice_to_haves": [],
    }
    return empty | sections
