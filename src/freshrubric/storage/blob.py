"""A ``Store`` in Azure Blob Storage, or in Azurite, its local emulator."""

from collections.abc import Mapping
from typing import Any, Final, Self
from urllib.parse import urlsplit

from azure.core.credentials import TokenCredential
from azure.core.exceptions import AzureError, ResourceExistsError
from azure.storage.blob import (
    BlobServiceClient,
    ContainerClient,
    ContentSettings,
    StorageErrorCode,
)

from freshrubric.storage.base import StorageError, check_path

DEFAULT_CONTAINER: Final = "freshrubric"
_TOKEN_SCOPE: Final = "https://storage.azure.com/.default"  # noqa: S105 - an address
# Three retries, waiting about 15 seconds in total. The library's own waits add up to
# more than 80 seconds. Each try gives up on connecting after 5 seconds.
_PATIENCE: Final[Mapping[str, Any]] = {
    "connection_timeout": 5,
    "retry_total": 3,
    "initial_backoff": 0,
    "increment_base": 2,
    "random_jitter_range": 1,
}


class BlobStore:
    """Keeps each file as one blob in a container, named by its path."""

    def __init__(self, container: ContainerClient) -> None:
        """Use an existing container as the store.

        Args:
            container: A client for the container.
        """
        self._container = container

    @classmethod
    def connect(
        cls, connection_string: str, *, container: str = DEFAULT_CONTAINER
    ) -> Self:
        """Open a container by connection string, creating it if it's missing.

        Args:
            connection_string: The storage account's connection string. It holds a
                key, so it's never repeated in an error message.
            container: The container's name.

        Returns:
            A store that writes to the container.

        Raises:
            StorageError: If the string is malformed or the account can't be used.
        """
        try:
            service = BlobServiceClient.from_connection_string(
                connection_string, **_PATIENCE
            )
        except ValueError as error:
            msg = "the storage connection string is blank or malformed"
            raise StorageError(msg) from error
        return cls._open(service, container)

    @classmethod
    def sign_in(
        cls,
        account_url: str,
        credential: TokenCredential,
        *,
        container: str = DEFAULT_CONTAINER,
        create: bool = True,
    ) -> Self:
        """Open a container with an Azure sign-in instead of a key (ADR-0008c).

        Args:
            account_url: The storage account's address, such as
                ``https://<account>.blob.core.windows.net``.
            credential: Who to sign in as.
            container: The container's name.
            create: Whether to create the container if it's missing. Leave it out for
                a sign-in that may only use the files in one.

        Returns:
            A store that writes to the container.

        Raises:
            StorageError: If the address isn't an https one, or the sign-in or the
                account can't be used.
        """
        address = urlsplit(account_url)
        if address.scheme != "https" or not address.hostname:
            msg = "the storage account address has to start with https://"
            raise StorageError(msg)
        try:
            # The library would retry a missing sign-in as if it were a bad connection.
            credential.get_token(_TOKEN_SCOPE)
        except AzureError as error:
            msg = f"couldn't sign in to Azure: {error}"
            raise StorageError(msg) from error
        service = BlobServiceClient(account_url, credential=credential, **_PATIENCE)
        if not create:
            return cls(service.get_container_client(container))
        return cls._open(service, container)

    @classmethod
    def _open(cls, service: BlobServiceClient, container: str) -> Self:
        client = service.get_container_client(container)
        try:
            client.create_container()
        except ResourceExistsError:
            pass
        except AzureError as error:
            msg = f"couldn't open container {container}: {error}"
            raise StorageError(msg) from error
        return cls(client)

    def read(self, path: str) -> bytes | None:
        """Read one blob. See ``Store.read``."""
        check_path(path)
        try:
            return self._container.download_blob(path).readall()
        except AzureError as error:
            if _is_missing_blob(error):
                return None
            msg = f"couldn't read {path}: {error}"
            raise StorageError(msg) from error

    def write(
        self, path: str, data: bytes, *, metadata: Mapping[str, str] | None = None
    ) -> None:
        """Write one blob. See ``Store.write``."""
        check_path(path)
        content_type = (
            "application/gzip" if path.endswith(".gz") else "application/json"
        )
        try:
            self._container.upload_blob(
                path,
                data,
                overwrite=True,
                metadata=dict(metadata or {}),
                content_settings=ContentSettings(content_type=content_type),
            )
        except AzureError as error:
            msg = f"couldn't write {path}: {error}"
            raise StorageError(msg) from error

    def list_files(self, folder: str) -> tuple[str, ...]:
        """List a folder's blobs. See ``Store.list_files``."""
        check_path(folder)
        try:
            names = self._container.list_blob_names(name_starts_with=f"{folder}/")
            return tuple(sorted(names))
        except AzureError as error:
            msg = f"couldn't list {folder}: {error}"
            raise StorageError(msg) from error

    def delete(self, path: str) -> None:
        """Delete one blob. See ``Store.delete``."""
        check_path(path)
        try:
            self._container.delete_blob(path)
        except AzureError as error:
            if _is_missing_blob(error):
                return
            msg = f"couldn't delete {path}: {error}"
            raise StorageError(msg) from error


def _is_missing_blob(error: AzureError) -> bool:
    """Tell a missing blob from a missing container, which means a broken setup."""
    # The library sets error_code without declaring it.
    code: object = getattr(error, "error_code", None)
    return code == StorageErrorCode.BLOB_NOT_FOUND
