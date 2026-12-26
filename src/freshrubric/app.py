"""The web service that Azure Functions runs (ADR-0012a)."""

import logging
import os
from typing import Final

import azure.functions as func
from azure.identity import ManagedIdentityCredential

from freshrubric.retrieve.answer import Backend, Desk, Reply
from freshrubric.search.clients import sign_in
from freshrubric.search.definitions import NAME as INDEX_NAME
from freshrubric.storage import BlobStore

_SEARCH_URL: Final = "AZURE_SEARCH_URL"
_STORAGE_URL: Final = "AZURE_STORAGE_ACCOUNT_URL"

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


def build_app(desk: Desk) -> func.FunctionApp:
    """Put the contract's two addresses in front of a desk.

    Args:
        desk: Answers the calls.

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

    return app


def _send(reply: Reply) -> func.HttpResponse:
    return func.HttpResponse(
        reply.body,
        status_code=reply.status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )


app: Final = build_app(Desk(connect))
