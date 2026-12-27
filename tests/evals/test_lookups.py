import pytest

from freshrubric.evals import lookups
from freshrubric.search.clients import SearchClients
from freshrubric.search.errors import SearchError
from tests.search.fakes import FakeService

DESIGNER: dict[str, object] = {
    "id": "lever:acme:1",
    "title": "Product Designer",
    "company": "Acme",
    "locations": [],
    "url": "https://jobs.example.com/1",
    "posted_at": None,
    "description_text": "You will design our app.",
}


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> FakeService:
    service = FakeService()
    service.found = [DESIGNER]
    clients = SearchClients(indexes=service, indexers=service)
    monkeypatch.setattr(lookups, "sign_in", lambda url, credential: clients)
    monkeypatch.setenv("AZURE_SEARCH_URL", "https://search.example")
    return service


def expect(monkeypatch: pytest.MonkeyPatch, **roles: bool) -> None:
    expected = tuple(
        lookups.Expected(role=role.replace("_", " "), finds=finds)
        for role, finds in roles.items()
    )
    monkeypatch.setattr(lookups, "load_expected", lambda: expected)


def test_the_list_has_roles_that_should_find_nothing() -> None:
    expected = lookups.load_expected()
    assert len({role.role for role in expected}) == len(expected) == 25
    assert sum(not role.finds for role in expected) == 7


def test_every_role_as_expected_is_a_pass(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    expect(monkeypatch, Product_Designer=True, Registered_Nurse=False)
    assert lookups.main() == 0
    shown = capsys.readouterr().out
    assert "Product Designer at Acme" in shown
    assert "2 of 2 as expected" in shown


def test_finding_too_little_or_too_much_is_a_failure(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    expect(monkeypatch, Product_Designer=False, Data_Scientist=True)
    assert lookups.main() == 1
    shown = capsys.readouterr().out
    assert "! Product Designer" in shown
    assert "! Data Scientist\n      nothing" in shown
    assert "0 of 2 as expected" in shown


def test_it_says_what_is_missing_or_broken(
    service: FakeService,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def refuse(*_: object) -> SearchClients:
        raise SearchError("not signed in")

    monkeypatch.setattr(lookups, "sign_in", refuse)
    assert lookups.main() == 1
    assert "not signed in" in capsys.readouterr().err
    monkeypatch.delenv("AZURE_SEARCH_URL")
    assert lookups.main() == 2
    assert "AZURE_SEARCH_URL" in capsys.readouterr().err
