from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from azure.storage.blob import BlobServiceClient, ContainerClient

from freshrubric.storage import BlobStore, FolderStore, Store


@pytest.fixture
def container(azurite: str) -> Iterator[ContainerClient]:
    """A container of the test's own, which doesn't exist yet."""
    with BlobServiceClient.from_connection_string(azurite) as service:
        client = service.get_container_client(f"test-{uuid4().hex}")
        yield client
        if client.exists():
            client.delete_container()


@pytest.fixture(params=["folder", "blob"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Store:
    """Every kind of ``Store``, so one set of tests holds for all of them."""
    if request.param == "folder":
        return FolderStore(tmp_path / "data")
    client: ContainerClient = request.getfixturevalue("container")
    connection_string: str = request.getfixturevalue("azurite")
    return BlobStore.connect(connection_string, container=client.container_name)
