import pytest

from freshrubric.contract import Lookup
from freshrubric.retrieve.lookup import look_up
from freshrubric.search.errors import SearchError
from tests.search.fakes import FakeService, refusal


def job(number: int, title: str, **change: object) -> dict[str, object]:
    return {
        "id": f"lever:acme:{number}",
        "title": title,
        "company": "Acme",
        "locations": ["Oslo"],
        "url": f"https://jobs.example.com/{number}",
        "posted_at": "2026-12-02T15:00:00Z",
        "description_text": "You will help customers renew.",
        **change,
    }


def ids(service: FakeService, **request: object) -> list[str]:
    asked = Lookup.model_validate({"role": "Customer Success Manager", **request})
    return [found.id.rsplit(":")[-1] for found in look_up(service, asked)]


def test_a_lookup_returns_what_the_contract_promises() -> None:
    service = FakeService()
    title = "Customer Success Manager"
    service.found = [job(1, title), job(2, title, locations=["Bergen"])]
    [found] = look_up(service, Lookup(role=title))
    assert found.model_dump(mode="json", by_alias=True) == {
        "id": "lever:acme:1",
        "title": "Customer Success Manager",
        "company": "Acme",
        "locations": ["Oslo", "Bergen"],
        "board": "lever",
        "url": "https://jobs.example.com/1",
        "postedAt": "2026-12-02T15:00:00Z",
        "excerpt": "You will help customers renew.",
    }


def test_only_postings_that_fit_are_returned() -> None:
    service = FakeService()
    service.found = [job(1, "Chef"), job(2, "Customer Success Lead")]
    assert ids(service) == ["2"]
    assert ids(service, role="Registered Nurse") == []


def test_the_same_level_comes_first_and_then_more_shared_skills() -> None:
    service = FakeService()
    service.found = [
        job(1, "Customer Success Manager, Retail"),
        job(2, "Customer Success Manager, Banks", description_text="Use SQL."),
        job(3, "Director of Customer Success"),
    ]
    assert ids(service) == ["1", "2", "3"]
    assert ids(service, skills=["SQL"]) == ["2", "1", "3"]
    assert ids(service, skills=["SQL"], level="director") == ["3", "2", "1"]


def test_no_more_than_the_limit_is_returned() -> None:
    service = FakeService()
    service.found = [job(n, f"Customer Success Manager, Team {n}") for n in range(9)]
    assert ids(service, limit=2) == ["0", "1"]
    assert len(ids(service, limit=8)) == 8


def test_a_posting_that_cannot_be_sent_is_left_out() -> None:
    service = FakeService()
    title = "Customer Success Manager"
    service.found = [
        job(1, f"{title}, A", description_text=None),
        job(2, f"{title}, B", description_text=" \n "),
        job(3, f"{title}, C", url="not a link"),
        job(4, f"{title}, D", posted_at=None),
    ]
    assert ids(service) == ["4"]


def test_only_the_role_is_searched_for() -> None:
    service = FakeService()
    ids(service, level="senior", skills=["SQL"])
    [asked] = service.searches
    assert asked["search_text"] == "Customer Success Manager"


def test_a_search_that_fails_is_reported() -> None:
    service = FakeService()
    service.fail_with = refusal(403)
    with pytest.raises(SearchError):
        look_up(service, Lookup(role="Customer Success Manager"))
