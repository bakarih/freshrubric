"""Turn a request into the contract's answer, whatever goes wrong (ADR-0012)."""

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Final

from pydantic import BaseModel, ValidationError

from freshrubric.contract import Awake, Failure, FailureCode, Found, Lookup
from freshrubric.refresh import last_check
from freshrubric.retrieve.lookup import look_up
from freshrubric.search.query import PostingsService
from freshrubric.storage import Store

_log: Final = logging.getLogger(__name__)


@dataclass(frozen=True)
class Backend:
    """What answering a lookup needs.

    Attributes:
        postings: The index to search.
        store: Where the record of the last refresh is.
    """

    postings: PostingsService
    store: Store


@dataclass(frozen=True)
class Reply:
    """An answer that's ready to send.

    Attributes:
        status: The HTTP status.
        body: The body, as JSON.
    """

    status: HTTPStatus
    body: bytes


class Desk:
    """Answers every call, and signs in to Azure the first time it has to.

    Nothing here logs an error's message or a traceback, because either could repeat
    the role or a skill (ADR-0012d).
    """

    def __init__(self, connect: Callable[[], Backend]) -> None:
        """Get ready to answer, without signing in yet.

        Args:
            connect: Signs in. It's called again after it fails, and otherwise once.
        """
        self._connect = connect
        self._backend: Backend | None = None

    def look_up(self, sent: bytes) -> Reply:
        """Answer a lookup.

        Args:
            sent: The request's body.

        Returns:
            The postings that fit, or why there's no answer.
        """
        started = time.monotonic()
        request_id = str(uuid.uuid4())
        try:
            lookup = Lookup.model_validate_json(sent)
        except ValidationError:
            _log.info("lookup %s status=400", request_id)
            return _failed(HTTPStatus.BAD_REQUEST, request_id, "bad_request")
        try:
            backend = self._ready()
            found = Found(
                request_id=request_id,
                checked_at=last_check(backend.store),
                postings=look_up(backend.postings, lookup),
            )
        except Exception as error:  # Anything uncaught would be logged by Azure.
            return _unavailable("lookup", request_id, error)
        _log.info(
            "lookup %s status=200 postings=%d ms=%d",
            request_id,
            len(found.postings),
            (time.monotonic() - started) * 1000,
        )
        return _reply(HTTPStatus.OK, found)

    def wake_up(self) -> Reply:
        """Sign in and open the connections that a lookup needs.

        Returns:
            Whether lookups should work.
        """
        try:
            backend = self._ready()
            last_check(backend.store)
            backend.postings.get_document_count()
        except Exception as error:
            return _unavailable("wake-up", str(uuid.uuid4()), error)
        return _reply(HTTPStatus.OK, Awake())

    def _ready(self) -> Backend:
        if self._backend is None:
            self._backend = self._connect()
        return self._backend


def _unavailable(call: str, request_id: str, error: Exception) -> Reply:
    reason = type(error).__name__
    if cause := error.__cause__:
        status = getattr(cause, "status_code", None)
        reason += f" from {type(cause).__name__}" + (f" {status}" if status else "")
    _log.warning("%s %s status=503 error=%s", call, request_id, reason)
    return _failed(HTTPStatus.SERVICE_UNAVAILABLE, request_id, "unavailable")


def _failed(status: HTTPStatus, request_id: str, error: FailureCode) -> Reply:
    return _reply(status, Failure(request_id=request_id, error=error))


def _reply(status: HTTPStatus, answer: BaseModel) -> Reply:
    return Reply(status, answer.model_dump_json(by_alias=True).encode())
