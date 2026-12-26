"""Connect to the search service with an Azure sign-in (ADR-0008c)."""

from dataclasses import dataclass
from typing import Final
from urllib.parse import urlsplit

from azure.core.credentials import TokenCredential
from azure.core.exceptions import AzureError
from azure.search.documents.indexes import SearchIndexClient, SearchIndexerClient

from freshrubric.search.errors import SearchError
from freshrubric.search.index import IndexerService, IndexService

_TOKEN_SCOPE: Final = "https://search.azure.com/.default"  # noqa: S105 - an address


@dataclass(frozen=True)
class SearchClients:
    """The clients that build the index and keep it up to date.

    Attributes:
        indexes: Manages the index itself.
        indexers: Manages the indexer and what it reads.
    """

    indexes: IndexService
    indexers: IndexerService


def sign_in(url: str, credential: TokenCredential) -> SearchClients:
    """Connect to the search service.

    Args:
        url: The search service's address.
        credential: Who to sign in as.

    Returns:
        The clients to use.

    Raises:
        SearchError: If the address isn't an https one, or the sign-in fails.
    """
    address = urlsplit(url)
    if address.scheme != "https" or not address.hostname:
        msg = "the search service address has to start with https://"
        raise SearchError(msg)
    try:
        # The library would retry a missing sign-in as if it were a bad connection.
        credential.get_token(_TOKEN_SCOPE)
    except AzureError as error:
        msg = f"couldn't sign in to Azure: {error}"
        raise SearchError(msg) from error
    return SearchClients(
        indexes=SearchIndexClient(url, credential, retry_total=3),
        indexers=SearchIndexerClient(url, credential, retry_total=3),
    )
