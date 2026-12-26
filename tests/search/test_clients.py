import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError

from freshrubric.search.clients import sign_in
from freshrubric.search.errors import SearchError


class SignedIn:
    def get_token(self, *scopes: str, **_: object) -> AccessToken:
        assert scopes == ("https://search.azure.com/.default",)
        return AccessToken("a-token", 0)


class SignedOut:
    def get_token(self, *_: str, **__: object) -> AccessToken:
        raise ClientAuthenticationError("Please run 'az login'")


def test_sign_in_gives_both_clients() -> None:
    clients = sign_in("https://srch-acme.search.windows.net", SignedIn())
    assert callable(clients.indexes.create_or_update_index)
    assert callable(clients.indexers.run_indexer)


@pytest.mark.parametrize("url", ["", "srch-acme", "http://srch-acme", "https://"])
def test_only_an_https_address_is_accepted(url: str) -> None:
    with pytest.raises(SearchError, match="https://"):
        sign_in(url, SignedIn())


def test_a_missing_sign_in_is_found_before_any_request() -> None:
    with pytest.raises(SearchError, match="couldn't sign in to Azure: "):
        sign_in("https://srch-acme.search.windows.net", SignedOut())
