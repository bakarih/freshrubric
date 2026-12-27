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
    service.found = [ENTRY, ENTRY | {"title": "Data Engineer", "locations": []}]
    first, second = search(service, "server developer")
    assert first == Match(
        id="lever:acme:1",
        title="Backend Engineer",
        company="Acme",
        locations=("Oslo", "Remote"),
        url="https://jobs.example.com/1",
    )
    assert second.locations == ()


def test_repeats_of_a_job_are_grouped_under_the_best_match() -> None:
    service = FakeService()
    service.found = [
        ENTRY,
        ENTRY | {"id": "lever:acme:2", "locations": ["Bergen", "Remote"]},
        ENTRY | {"title": "Data Engineer"},
        ENTRY | {"title": " backend ENGINEER", "locations": ["Bergen", "Tromsø"]},
        ENTRY | {"company": "Globex", "locations": ["Paris"]},
    ]
    best, data, other_company = search(service, "engineer")
    assert (best.id, best.locations) == ("lever:acme:1", ("Oslo", "Remote"))
    assert best.more_locations == ("Bergen", "Tromsø")
    assert (data.title, data.more_locations) == ("Data Engineer", ())
    assert other_company.company == "Globex"


def test_grouping_still_fills_the_list() -> None:
    service = FakeService()
    repeats = [ENTRY | {"id": f"lever:acme:{n}"} for n in range(8)]
    others = [ENTRY | {"title": f"Job {n}"} for n in range(4)]
    service.found = repeats + others
    titles = [match.title for match in search(service, "engineer", top=3)]
    assert titles == ["Backend Engineer", "Job 0", "Job 1"]


def test_search_looks_for_words_and_meaning() -> None:
    service = FakeService()
    search(service, "server developer", top=3)
    [asked] = service.searches
    assert asked["search_text"] == "server developer"
    # More than three, because repeats are grouped.
    assert asked["top"] == 15
    [vector] = asked["vector_queries"]
    assert vector.text == "server developer"
    assert vector.fields == "vector"
    # Only what's shown is fetched, not every description.
    assert set(asked["select"]) == {
        *("id", "title", "company", "locations", "url", "posted_at")
    }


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
