import pytest

from freshrubric.search.errors import SearchError
from freshrubric.search.query import Match, search
from tests.search.fakes import FakeService, refusal

ENTRY = {
    "id": "lever:acme:1",
    "title": "Backend Engineer",
    "company": "Acme",
    "locations": ["Oslo", "Remote"],
    "url": "https://jobs.example.com/1",
    "@search.score": 0.03,
}


def test_search_gives_the_best_matches_in_order() -> None:
    service = FakeService()
    service.found = [ENTRY, ENTRY | {"id": "lever:acme:2", "locations": []}]
    first, second = search(service, "server developer")
    assert first == Match(
        id="lever:acme:1",
        title="Backend Engineer",
        company="Acme",
        locations=("Oslo", "Remote"),
        url="https://jobs.example.com/1",
    )
    assert second.locations == ()


def test_search_looks_for_words_and_meaning() -> None:
    service = FakeService()
    search(service, "server developer", top=3)
    [asked] = service.searches
    assert asked["search_text"] == "server developer"
    assert asked["top"] == 3
    [vector] = asked["vector_queries"]
    assert vector.text == "server developer"
    assert vector.fields == "vector"
    # Only what's shown is fetched, not every description.
    assert set(asked["select"]) == {"id", "title", "company", "locations", "url"}


@pytest.mark.parametrize(
    ("company", "rule"),
    [
        (None, None),
        ("Acme", "company eq 'Acme'"),
        ("O'Acme' or true", "company eq 'O''Acme'' or true'"),
    ],
)
def test_company_narrows_the_search(company: str | None, rule: str | None) -> None:
    service = FakeService()
    search(service, "engineer", company=company)
    assert service.searches[0]["filter"] == rule


def test_a_failed_search_is_a_search_error() -> None:
    service = FakeService()
    service.fail_with = refusal(403)
    with pytest.raises(SearchError, match="couldn't search: refused with 403"):
        search(service, "engineer")
