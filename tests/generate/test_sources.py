from freshrubric.generate.sources import find_sources
from tests.search.fakes import FakeService

ENTRY = {
    "id": "lever:acme:1",
    "title": "Backend Engineer",
    "company": "Acme",
    "locations": ["Oslo"],
    "url": "https://jobs.example.com/1",
    "description_text": "You will build APIs.",
}


def test_sources_are_the_best_postings_with_their_text() -> None:
    service = FakeService()
    repeat = ENTRY | {"id": "lever:acme:2", "description_text": "The same job."}
    others = [ENTRY | {"company": f"Company {n}"} for n in range(9)]
    service.found = [ENTRY, repeat, *others]
    sources = find_sources(service, "backend engineer")
    assert len(sources) == 8
    first = sources[0]
    assert (first.id, first.text) == ("lever:acme:1", "You will build APIs.")
    assert (first.title, first.company) == ("Backend Engineer", "Acme")
    assert "description_text" in service.searches[0]["select"]


def test_postings_without_a_description_are_left_out() -> None:
    service = FakeService()
    service.found = [ENTRY | {"description_text": " "}, ENTRY | {"company": "Globex"}]
    assert [s.company for s in find_sources(service, "engineer")] == ["Globex"]
