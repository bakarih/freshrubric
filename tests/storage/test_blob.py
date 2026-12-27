import json
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ServiceRequestError
from azure.core.pipeline.transport import HttpRequest
from azure.identity import CredentialUnavailableError
from azure.storage.blob import BlobServiceClient, ContainerClient

from freshrubric.storage import BlobStore, StorageError, blob
from tests.conftest import AZURITE_FOLDER

ACCOUNT = "https://acme.blob.core.windows.net/"
PATH = "postings/lever/acme/1.json"
CI = Path(__file__).parents[2] / ".github/workflows/ci.yml"


def connect(azurite: str, container: ContainerClient) -> BlobStore:
    return BlobStore.connect(azurite, container=container.container_name)


def test_connecting_creates_the_container_once(
    azurite: str, container: ContainerClient
) -> None:
    connect(azurite, container).write(PATH, b"{}")
    assert connect(azurite, container).read(PATH) == b"{}"


def test_metadata_is_stored_on_the_blob_and_replaced(
    azurite: str, container: ContainerClient
) -> None:
    store = connect(azurite, container)
    blob = container.get_blob_client(PATH)
    store.write(PATH, b"{}", metadata={"closed": "true"})
    assert blob.get_blob_properties().metadata == {"closed": "true"}
    store.write(PATH, b"{}", metadata={"closed": "false"})
    assert blob.get_blob_properties().metadata == {"closed": "false"}


@pytest.mark.parametrize(
    ("path", "content_type"),
    [(PATH, "application/json"), ("raw/lever/a.json.gz", "application/gzip")],
)
def test_blobs_say_what_they_contain(
    azurite: str, container: ContainerClient, path: str, content_type: str
) -> None:
    connect(azurite, container).write(path, b"x")
    settings = container.get_blob_client(path).get_blob_properties().content_settings
    assert settings.content_type == content_type


def test_a_missing_container_is_an_error_not_a_missing_file(
    azurite: str, container: ContainerClient
) -> None:
    store = connect(azurite, container)
    container.delete_container()
    with pytest.raises(StorageError, match="ContainerNotFound"):
        store.read(PATH)
    with pytest.raises(StorageError, match="ContainerNotFound"):
        store.write(PATH, b"{}")
    with pytest.raises(StorageError, match="ContainerNotFound"):
        store.list_files("postings")
    with pytest.raises(StorageError, match="ContainerNotFound"):
        store.delete(PATH)


def test_a_refused_key_is_an_error(container: ContainerClient) -> None:
    refused = (
        "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=d3Jvbmc=;"
        "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
    )
    with pytest.raises(StorageError) as caught:
        BlobStore.connect(refused, container=container.container_name)
    assert "d3Jvbmc=" not in str(caught.value)


@pytest.mark.parametrize("bad", ["", "not a connection string"])
def test_a_malformed_connection_string_is_an_error(bad: str) -> None:
    with pytest.raises(StorageError, match="connection string") as caught:
        BlobStore.connect(bad)
    assert "not a connection string" not in str(caught.value)


class SignedIn:
    """Stands in for an Azure sign-in."""

    def get_token(self, *scopes: str, **_: Any) -> AccessToken:
        assert scopes == ("https://storage.azure.com/.default",)
        return AccessToken("a-token", 4102444800)


class SignedOut:
    def get_token(self, *_: str, **__: Any) -> AccessToken:
        raise CredentialUnavailableError(message="Please run 'az login'")


class Unreachable:
    """A network that's down. Records requests and waits, without waiting."""

    def __init__(self) -> None:
        self.requests: list[HttpRequest] = []
        self.waits: list[float] = []

    def send(self, request: HttpRequest, **_: Any) -> Any:
        self.requests.append(request)
        raise ServiceRequestError("no route to host")


@pytest.fixture
def unreachable(monkeypatch: pytest.MonkeyPatch) -> Unreachable:
    transport = Unreachable()
    client = partial(BlobServiceClient, transport=transport)
    monkeypatch.setattr(blob, "BlobServiceClient", client)
    monkeypatch.setattr("time.sleep", transport.waits.append)
    return transport


def test_signing_in_sends_a_token_and_no_key(unreachable: Unreachable) -> None:
    with pytest.raises(StorageError, match="no route to host") as caught:
        BlobStore.sign_in(ACCOUNT, SignedIn())
    request = unreachable.requests[0]
    assert request.url.startswith(f"{ACCOUNT}freshrubric?")
    assert request.headers["Authorization"] == "Bearer a-token"
    assert "a-token" not in str(caught.value)


def test_a_container_is_only_created_when_asked_to(unreachable: Unreachable) -> None:
    store = BlobStore.sign_in(ACCOUNT, SignedIn(), create=False)
    assert unreachable.requests == []
    with pytest.raises(StorageError, match="no route to host"):
        store.read("a.json")
    assert {request.method for request in unreachable.requests} == {"GET"}


def test_unreachable_storage_is_retried_for_about_15_seconds(
    unreachable: Unreachable,
) -> None:
    with pytest.raises(StorageError):
        BlobStore.sign_in(ACCOUNT, SignedIn())
    assert len(unreachable.waits) == 3
    assert 10 < sum(unreachable.waits) < 18


def test_not_being_signed_in_is_an_error_straight_away(
    unreachable: Unreachable,
) -> None:
    with pytest.raises(StorageError, match="az login"):
        BlobStore.sign_in(ACCOUNT, SignedOut())
    assert unreachable.requests == []
    assert unreachable.waits == []


@pytest.mark.parametrize(
    "bad", ["", "acme", "http://acme.blob.core.windows.net", "https://"]
)
def test_an_account_address_has_to_be_https(bad: str) -> None:
    with pytest.raises(StorageError, match="storage account address"):
        BlobStore.sign_in(bad, SignedIn())


def test_ci_runs_the_same_azurite_version() -> None:
    package = json.loads((AZURITE_FOLDER / "package.json").read_text())
    version = package["dependencies"]["azurite"]
    assert f"azure-storage/azurite:{version}@sha256:" in CI.read_text()
