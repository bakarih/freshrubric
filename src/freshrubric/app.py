"""The web service that Azure Functions runs (ADR-0012a)."""

import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final

import azure.functions as func
from azure.identity import ManagedIdentityCredential

from freshrubric.refresh import refresh
from freshrubric.retrieve.answer import Backend, Desk, Reply
from freshrubric.search.clients import sign_in
from freshrubric.search.definitions import NAME as INDEX_NAME
from freshrubric.seeds import load_seeds
from freshrubric.sources.http import build_client
from freshrubric.storage import BlobStore

_SEARCH_URL: Final = "AZURE_SEARCH_URL"
_STORAGE_URL: Final = "AZURE_STORAGE_ACCOUNT_URL"
# 06:00 UTC. The search indexer follows an hour later (ADR-0012f).
_EVERY_NIGHT: Final = "0 0 6 * * *"

# At their usual level these log every address they call, resource names included.
logging.getLogger("azure").setLevel(logging.WARNING)


def connect() -> Backend:
    """Sign in to the search index and the storage account as the app itself.

    Returns:
        What answering a lookup needs.

    Raises:
        KeyError: If an address isn't set.
        SearchError: If the search service can't be signed in to.
        StorageError: If the storage account can't be used.
    """
    credential = ManagedIdentityCredential()
    clients = sign_in(os.environ[_SEARCH_URL], credential)
    return Backend(
        postings=clients.indexes.get_search_client(INDEX_NAME),
        store=BlobStore.sign_in(os.environ[_STORAGE_URL], credential, create=False),
    )


def check_boards() -> None:
    """Fetch every company in the seed list and save what changed.

    Raises:
        KeyError: If the storage account's address isn't set.
        RefreshError: If boards have failed two nights in a row.
        StorageError: If the storage account can't be used.
    """
    credential = ManagedIdentityCredential()
    store = BlobStore.sign_in(os.environ[_STORAGE_URL], credential, create=False)
    with build_client() as client:
        refresh(load_seeds(), client, store, now=lambda: datetime.now(UTC))


def build_app(desk: Desk, check: Callable[[], None]) -> func.FunctionApp:
    """Put the contract's two addresses in front of a desk, and set the nightly timer.

    Args:
        desk: Answers the calls.
        check: Refreshes the postings. An error it raises reaches Azure's logs, where
            an alert watches for one.

    Returns:
        The app. Azure checks the access key before it runs anything here.
    """
    app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

    @app.function_name("retrieve")
    @app.route(route="v1/retrieve", methods=[func.HttpMethod.POST])
    def retrieve(req: func.HttpRequest) -> func.HttpResponse:
        return _send(desk.look_up(req.get_body()))

    @app.function_name("health")
    @app.route(route="v1/health", methods=[func.HttpMethod.GET])
    def health(req: func.HttpRequest) -> func.HttpResponse:
        return _send(desk.wake_up())

    @app.function_name("refresh")
    @app.timer_trigger(arg_name="timer", schedule=_EVERY_NIGHT)
    def nightly(timer: func.TimerRequest) -> None:
        check()

    return app


def _send(reply: Reply) -> func.HttpResponse:
    return func.HttpResponse(
        reply.body,
        status_code=reply.status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )


app: Final = build_app(Desk(connect), check_boards)
