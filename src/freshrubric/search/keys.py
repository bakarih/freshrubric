"""Read the two keys the search service needs, with the user's own sign-in.

The free search tier can't sign in to other services, so it has to hold a key for
each (ADR-0009e). They go straight from Azure to the search service. Never print,
log or save one, and keep them out of error messages.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Final

import httpx
from azure.core.credentials import TokenCredential
from azure.core.exceptions import AzureError

from freshrubric.search.errors import SearchError

_MANAGEMENT: Final = "https://management.azure.com"
_STORAGE: Final = "Microsoft.Storage/storageAccounts"
_OPENAI: Final = "Microsoft.CognitiveServices/accounts"
_API_VERSIONS: Final = {_STORAGE: "2024-01-01", _OPENAI: "2024-10-01"}


@dataclass(frozen=True)
class OpenAIConnection:
    """Where Azure OpenAI is, and the key to use it.

    Attributes:
        url: The account's address.
        key: The account's key. Left out of ``repr``, so it can't reach a log.
    """

    url: str
    key: str = field(repr=False)


def storage_connection_string(
    account_id: str, credential: TokenCredential, client: httpx.Client
) -> str:
    """Build the connection string the indexer reads Blob Storage with.

    Args:
        account_id: The storage account's full Azure resource id.
        credential: Who to sign in as.
        client: The HTTP client to use.

    Returns:
        The connection string. It holds a key.

    Raises:
        SearchError: If the id is wrong, or the key can't be read.
    """
    name, key = _read_key(
        _STORAGE, account_id, credential, client, lambda body: body["keys"][0]["value"]
    )
    return (
        f"DefaultEndpointsProtocol=https;AccountName={name};AccountKey={key};"
        "EndpointSuffix=core.windows.net"
    )


def openai_connection(
    account_id: str, credential: TokenCredential, client: httpx.Client
) -> OpenAIConnection:
    """Find the address and key of an Azure OpenAI account.

    Args:
        account_id: The account's full Azure resource id.
        credential: Who to sign in as.
        client: The HTTP client to use.

    Returns:
        The address and key.

    Raises:
        SearchError: If the id is wrong, or the key can't be read.
    """
    name, key = _read_key(
        _OPENAI, account_id, credential, client, lambda body: body["key1"]
    )
    return OpenAIConnection(url=f"https://{name}.openai.azure.com", key=key)


def _read_key(
    kind: str,
    account_id: str,
    credential: TokenCredential,
    client: httpx.Client,
    pick: Callable[[Any], str],
) -> tuple[str, str]:
    pattern = (
        rf"/subscriptions/[\w-]+/resourceGroups/[\w.()-]+/providers/{kind}/([\w-]+)"
    )
    if not (match := re.fullmatch(pattern, account_id)):
        msg = f"expected the full Azure resource id of a {kind} resource"
        raise SearchError(msg)
    name = match[1]
    try:
        token = credential.get_token(f"{_MANAGEMENT}/.default").token
    except AzureError as error:
        msg = f"couldn't sign in to Azure: {error}"
        raise SearchError(msg) from error
    try:
        response = client.post(
            f"{_MANAGEMENT}{account_id}/listKeys",
            params={"api-version": _API_VERSIONS[kind]},
            headers={"Authorization": f"Bearer {token}"},
        )
    except httpx.HTTPError as error:
        msg = f"couldn't read the key of {name}: {error}"
        raise SearchError(msg) from error
    if response.status_code != httpx.codes.OK:
        msg = f"couldn't read the key of {name}: Azure said {response.status_code}"
        raise SearchError(msg)
    try:
        return name, pick(response.json())
    except (ValueError, LookupError, TypeError):
        # The reply holds keys, so nothing about it goes in the error.
        msg = f"couldn't read the key of {name}: unexpected reply"
        raise SearchError(msg) from None
