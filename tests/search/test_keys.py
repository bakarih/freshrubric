import httpx
import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError

from freshrubric.search.errors import SearchError
from freshrubric.search.keys import openai_connection, storage_connection_string

GROUP = "/subscriptions/0000/resourceGroups/rg-acme/providers"
STORAGE_ID = f"{GROUP}/Microsoft.Storage/storageAccounts/stacme"
OPENAI_ID = f"{GROUP}/Microsoft.CognitiveServices/accounts/oai-acme"


class SignedIn:
    def get_token(self, *scopes: str, **_: object) -> AccessToken:
        assert scopes == ("https://management.azure.com/.default",)
        return AccessToken("a-token", 0)


class SignedOut:
    def get_token(self, *_: str, **__: object) -> AccessToken:
        raise ClientAuthenticationError("Please run 'az login'")


def azure(status: int, body: object, seen: list[httpx.Request]) -> httpx.Client:
    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(respond))


def test_storage_connection_string_holds_the_first_key() -> None:
    seen: list[httpx.Request] = []
    body = {"keys": [{"value": "first=="}, {"value": "second=="}]}
    with azure(200, body, seen) as client:
        text = storage_connection_string(STORAGE_ID, SignedIn(), client)
    assert text == (
        "DefaultEndpointsProtocol=https;AccountName=stacme;AccountKey=first==;"
        "EndpointSuffix=core.windows.net"
    )
    [request] = seen
    assert request.method == "POST"
    assert request.url.host == "management.azure.com"
    assert request.url.path == f"{STORAGE_ID}/listKeys"
    assert request.headers["authorization"] == "Bearer a-token"


def test_openai_connection_has_the_address_and_the_key() -> None:
    seen: list[httpx.Request] = []
    with azure(200, {"key1": "k-one", "key2": "k-two"}, seen) as client:
        connection = openai_connection(OPENAI_ID, SignedIn(), client)
    assert connection.url == "https://oai-acme.openai.azure.com"
    assert connection.key == "k-one"
    assert "k-one" not in repr(connection)
    assert seen[0].url.path == f"{OPENAI_ID}/listKeys"


@pytest.mark.parametrize("bad", ["", "stacme", OPENAI_ID, f"{STORAGE_ID}/../x"])
def test_an_id_of_the_wrong_kind_is_refused_before_any_request(bad: str) -> None:
    seen: list[httpx.Request] = []
    with azure(200, {}, seen) as client, pytest.raises(SearchError, match="Storage"):
        storage_connection_string(bad, SignedIn(), client)
    assert seen == []


def test_a_missing_sign_in_is_a_search_error() -> None:
    with (
        azure(200, {}, []) as client,
        pytest.raises(SearchError, match=r"couldn't sign in to Azure: .*az login"),
    ):
        openai_connection(OPENAI_ID, SignedOut(), client)


def test_a_refusal_names_the_account_and_status_but_not_the_reply() -> None:
    with (
        azure(403, {"error": "private detail"}, []) as client,
        pytest.raises(SearchError) as raised,
    ):
        openai_connection(OPENAI_ID, SignedIn(), client)
    assert str(raised.value) == "couldn't read the key of oai-acme: Azure said 403"


def test_an_unexpected_reply_never_shows_what_was_in_it() -> None:
    with (
        azure(200, {"keys": [{"secret": "k-one"}]}, []) as client,
        pytest.raises(SearchError) as raised,
    ):
        storage_connection_string(STORAGE_ID, SignedIn(), client)
    assert str(raised.value) == "couldn't read the key of stacme: unexpected reply"
    assert raised.value.__suppress_context__


def test_an_unreachable_azure_is_a_search_error() -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no network")

    with (
        httpx.Client(transport=httpx.MockTransport(fail)) as client,
        pytest.raises(SearchError, match="stacme: no network"),
    ):
        storage_connection_string(STORAGE_ID, SignedIn(), client)
