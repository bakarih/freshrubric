import pytest
from azure.core.exceptions import HttpResponseError
from azure.search.documents.indexes.models import (
    SearchIndex,
    SearchIndexer,
    SearchIndexerDataSourceConnection,
    SearchIndexerSkillset,
)

from freshrubric.search.errors import SearchError
from freshrubric.search.index import RunReport, count, run, set_up
from freshrubric.search.keys import OpenAIConnection
from tests.search.fakes import FakeService, execution, refusal

OPENAI = OpenAIConnection(url="https://oai-acme.openai.azure.com", key="k-one")


def test_set_up_builds_the_indexer_last() -> None:
    # Azure starts an indexer as soon as it's created, so everything it reads,
    # the closed-job rule included, has to be there first (ADR-0007b).
    service = FakeService()
    set_up(service, service, "a-connection", OPENAI, container="acme")
    assert [type(thing) for thing in service.built] == [
        SearchIndex,
        SearchIndexerDataSourceConnection,
        SearchIndexerSkillset,
        SearchIndexer,
    ]
    source = service.built[1]
    assert isinstance(source, SearchIndexerDataSourceConnection)
    assert source.container.name == "acme"
    assert source.data_deletion_detection_policy is not None


def test_a_refused_set_up_is_a_search_error_without_the_keys() -> None:
    service = FakeService()
    service.fail_with = HttpResponseError("not allowed")
    with pytest.raises(SearchError) as raised:
        set_up(service, service, "a-connection", OPENAI, container="acme")
    assert str(raised.value) == "couldn't set up the search index: not allowed"


def test_count_is_how_many_postings_can_be_found() -> None:
    service = FakeService()
    service.entries = 1567
    assert count(service) == 1567


def test_a_failed_count_is_a_search_error() -> None:
    service = FakeService()
    service.fail_with = refusal(404)
    with pytest.raises(SearchError, match="couldn't count the postings: refused"):
        count(service)


def test_run_waits_for_its_own_run_and_reports_it() -> None:
    service = FakeService()
    old, running, done = execution(1), execution(2, "inProgress"), execution(2, items=5)
    service.looks = [[old], [old], [running, old], [done, old]]
    waits: list[float] = []
    assert run(service, wait=waits.append) == RunReport(processed=5)
    assert len(waits) == 2


def test_the_first_ever_run_has_nothing_to_compare_with() -> None:
    service = FakeService()
    service.looks = [[], [], [execution(1, items=3)]]
    assert run(service, wait=lambda _: None).processed == 3


def test_run_lists_the_postings_that_failed() -> None:
    service = FakeService()
    failures = {"key-1": "too long", "key-2": "not JSON"}
    service.looks = [[], [execution(1, items=9, errors=failures)]]
    report = run(service, wait=lambda _: None)
    assert report == RunReport(
        processed=9, failed=2, errors=("key-1: too long", "key-2: not JSON")
    )


@pytest.mark.parametrize("status", [409, 429])
def test_run_waits_its_turn(status: int) -> None:
    # Azure allows one run at a time, and the free tier wants a gap between them.
    service = FakeService()
    service.replies = [refusal(status), refusal(status), None]
    service.looks = [[], [], [], [execution(1, items=1)]]
    waits: list[float] = []
    assert run(service, wait=waits.append).processed == 1
    assert len(waits) == 2


def test_run_never_reports_the_run_it_waited_for() -> None:
    service = FakeService()
    service.replies = [refusal(409), None]
    other, own = execution(1, items=99), execution(2, items=1)
    service.looks = [[], [other], [other], [own, other]]
    assert run(service, wait=lambda _: None) == RunReport(processed=1)


def test_run_gives_up_when_its_turn_never_comes() -> None:
    service = FakeService()
    service.replies = [refusal(429)] * 1000
    waits: list[float] = []
    with pytest.raises(SearchError, match="refused with 429"):
        run(service, wait=waits.append)
    # The first fill takes up to 10 minutes a run, and then there's the gap.
    assert 13 * 60 < sum(waits) < 30 * 60


def test_run_stops_at_once_on_any_other_refusal() -> None:
    service = FakeService()
    service.replies = [refusal(403)]
    waits: list[float] = []
    with pytest.raises(SearchError, match="couldn't run the indexer: refused"):
        run(service, wait=waits.append)
    assert waits == []


def test_a_run_that_never_ends_is_a_search_error() -> None:
    service = FakeService()
    service.looks = [[], [execution(1, "inProgress")]]
    with pytest.raises(SearchError, match="still running"):
        run(service, wait=lambda _: None)


def test_a_run_that_stopped_early_says_why() -> None:
    service = FakeService()
    stopped = execution(1, "transientFailure", items=2, message="quota\nreached")
    service.looks = [[], [stopped]]
    report = run(service, wait=lambda _: None)
    assert report == RunReport(processed=2, stopped="quota reached")


def test_a_run_that_stopped_without_a_reason_still_says_so() -> None:
    service = FakeService()
    service.looks = [[], [execution(1, "transientFailure")]]
    assert run(service, wait=lambda _: None).stopped == "Azure gave no reason"
