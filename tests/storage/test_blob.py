import json
from pathlib import Path

import pytest
from azure.storage.blob import ContainerClient

from freshrubric.storage import BlobStore, StorageError
from tests.conftest import AZURITE_FOLDER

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


def test_ci_runs_the_same_azurite_version() -> None:
    package = json.loads((AZURITE_FOLDER / "package.json").read_text())
    version = package["dependencies"]["azurite"]
    assert f"azure-storage/azurite:{version}@sha256:" in CI.read_text()
