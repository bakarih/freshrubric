import json
import logging
import runpy
from pathlib import Path

import azure.functions as func
import pytest
from azure.core.credentials import TokenCredential

from freshrubric import app as hosted
from freshrubric.retrieve.answer import Backend, Desk
from freshrubric.search.clients import SearchClients
from freshrubric.search.errors import SearchError
from freshrubric.storage import BlobStore, FolderStore
from tests.search.fakes import FakeService

ROOT = Path(__file__).parents[1]
HOST = json.loads((ROOT / "functions/host.json").read_text())


def nothing_works() -> Backend:
    raise SearchError("no")


def functions() -> dict[str, func.decorators.function_app.Function]:
    app = hosted.build_app(Desk(nothing_works))
    return {str(f.get_function_name()): f for f in app.get_functions()}


def test_the_addresses_are_the_ones_in_the_contract() -> None:
    prefix = HOST["extensions"]["http"]["routePrefix"]
    found = set()
    for function in functions().values():
        trigger = function.get_trigger()
        assert trigger is not None
        details = trigger.get_dict_repr()
        found.add((details["methods"][0].value, f"{prefix}/{details['route']}"))
    assert found == {("POST", "/v1/retrieve"), ("GET", "/v1/health")}


def test_every_address_needs_a_key() -> None:
    for function in functions().values():
        trigger = function.get_trigger()
        assert trigger is not None
        assert trigger.get_dict_repr()["authLevel"] == func.AuthLevel.FUNCTION


def test_answers_are_sent_as_json_that_is_not_cached() -> None:
    request = func.HttpRequest("POST", "/v1/retrieve", body=b'{"role": "x"}')
    reply = functions()["retrieve"].get_user_function()(request)
    assert reply.status_code == 400
    assert json.loads(reply.get_body())["error"] == "bad_request"
    assert reply.mimetype == "application/json"
    assert reply.headers["Cache-Control"] == "no-store"
    awake = functions()["health"].get_user_function()(
        func.HttpRequest("GET", "/v1/health", body=b"")
    )
    assert awake.status_code == 503


def test_too_many_requests_at_once_are_turned_away() -> None:
    http = HOST["extensions"]["http"]
    assert 0 < http["maxConcurrentRequests"] <= http["maxOutstandingRequests"] <= 50


def test_the_hosted_file_offers_the_app() -> None:
    offered = runpy.run_path(str(ROOT / "functions/function_app.py"))
    assert offered["app"] is hosted.app


def test_azure_libraries_only_log_warnings() -> None:
    assert logging.getLogger("azure").level == logging.WARNING


def test_the_app_signs_in_as_itself(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    service = FakeService()
    asked: list[tuple[str, TokenCredential]] = []

    def search(url: str, credential: TokenCredential) -> SearchClients:
        asked.append((url, credential))
        return SearchClients(indexes=service, indexers=service)

    def storage(url: str, credential: TokenCredential, *, create: bool) -> FolderStore:
        assert not create
        asked.append((url, credential))
        return FolderStore(tmp_path)

    identity = object()
    monkeypatch.setattr(hosted, "ManagedIdentityCredential", lambda: identity)
    monkeypatch.setattr(hosted, "sign_in", search)
    monkeypatch.setattr(BlobStore, "sign_in", storage)
    monkeypatch.setenv("AZURE_SEARCH_URL", "https://search.example")
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_URL", "https://storage.example")
    backend = hosted.connect()
    assert backend.postings is service
    assert asked == [
        ("https://search.example", identity),
        ("https://storage.example", identity),
    ]


def test_azure_sends_a_copy_as_many_requests_as_it_takes() -> None:
    template = (ROOT / "infra/app.bicep").read_text()
    most = HOST["extensions"]["http"]["maxConcurrentRequests"]
    assert f"perInstanceConcurrency: {most}\n" in template
