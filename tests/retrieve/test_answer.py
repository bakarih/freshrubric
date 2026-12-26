import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from freshrubric.contract import Awake, Failure, Found
from freshrubric.retrieve.answer import Backend, Desk
from freshrubric.search.errors import SearchError
from freshrubric.storage import FolderStore, StorageError
from tests.search.fakes import FakeService, refusal

CHECKED = datetime(2027, 1, 8, 6, 4, tzinfo=UTC)
ROLE = "Zookeeper Success Manager"
SKILL = "Penguin feeding"
JOB = {
    "id": "lever:acme:1",
    "title": ROLE,
    "company": "Acme",
    "locations": ["Oslo"],
    "url": "https://jobs.example.com/1",
    "posted_at": None,
    "description_text": "You will feed penguins.",
}


class World:
    """A desk with a fake index, a store in a folder, and a count of sign-ins."""

    def __init__(self, folder: Path) -> None:
        self.service = FakeService()
        self.service.found = [JOB]
        self.store = FolderStore(folder)
        self.sign_ins = 0
        self.sign_in_fails: Exception | None = None
        self.desk = Desk(self.connect)
        record = json.dumps({"checked_at": CHECKED.isoformat()})
        self.store.write("state/refresh.json", record.encode())

    def connect(self) -> Backend:
        self.sign_ins += 1
        if self.sign_in_fails:
            raise self.sign_in_fails
        return Backend(postings=self.service, store=self.store)

    def ask(self, **request: object) -> tuple[int, dict[str, Any]]:
        reply = self.desk.look_up(json.dumps(request).encode())
        return reply.status, json.loads(reply.body)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_a_lookup_is_answered_as_the_contract_says(world: World) -> None:
    status, body = world.ask(role=ROLE)
    assert status == 200
    found = Found.model_validate(body)
    assert [posting.id for posting in found.postings] == ["lever:acme:1"]
    assert found.checked_at == CHECKED


def test_no_matches_is_a_normal_answer(world: World) -> None:
    status, body = world.ask(role="Registered Nurse")
    assert (status, body["postings"]) == (200, [])


def test_every_answer_has_its_own_request_id(world: World) -> None:
    ids = {world.ask(role=ROLE)[1]["requestId"], world.ask(role="x")[1]["requestId"]}
    assert len(ids) == 2


@pytest.mark.parametrize(
    "sent", [b"", b"not json", b"[]", b'{"role": "x"}', b'{"role": "Chef", "job": 1}']
)
def test_a_request_that_breaks_a_rule_is_refused(world: World, sent: bytes) -> None:
    reply = world.desk.look_up(sent)
    assert reply.status == 400
    assert Failure.model_validate_json(reply.body).error == "bad_request"
    assert world.service.searches == []


def break_search(world: World) -> None:
    world.service.fail_with = refusal(403)


def break_sign_in(world: World) -> None:
    world.sign_in_fails = SearchError("no")


def break_storage(world: World) -> None:
    world.sign_in_fails = StorageError("no")


def never_checked(world: World) -> None:
    world.store.write("state/refresh.json", b"{}")


def surprise(world: World) -> None:
    world.sign_in_fails = RuntimeError(f"unexpected {ROLE} and {SKILL}")


BREAKS = [break_search, break_sign_in, break_storage, never_checked, surprise]


@pytest.mark.parametrize("breaks", BREAKS)
def test_a_lookup_that_cannot_be_answered_says_so(
    world: World, breaks: Callable[[World], None]
) -> None:
    breaks(world)
    status, body = world.ask(role=ROLE)
    assert status == 503
    assert Failure.model_validate(body).error == "unavailable"


@pytest.mark.parametrize("breaks", [None, *BREAKS])
def test_a_role_or_a_skill_is_never_logged_or_sent_back_in_a_failure(
    world: World,
    caplog: pytest.LogCaptureFixture,
    breaks: Callable[[World], None] | None,
) -> None:
    caplog.set_level(logging.DEBUG)
    if breaks:
        breaks(world)
    _, body = world.ask(role=ROLE, skills=[SKILL])
    refused, refusal_body = world.ask(role=ROLE, skills=[SKILL], limit=99)
    assert refused == 400
    kept = caplog.text + json.dumps(refusal_body) + (json.dumps(body) if breaks else "")
    for word in ("Zookeeper", "Penguin", "feeding"):
        assert word not in kept


def test_the_log_says_how_a_lookup_went(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    _, body = world.ask(role=ROLE)
    break_search(world)
    world.ask(role=ROLE)
    good, bad = caplog.messages
    assert body["requestId"] in good
    assert "status=200 postings=1" in good
    assert "status=503" in bad
    assert "SearchError from HttpResponseError 403" in bad


def test_signing_in_happens_once_unless_it_fails(world: World) -> None:
    break_sign_in(world)
    world.ask(role=ROLE)
    world.sign_in_fails = None
    assert [world.ask(role=ROLE)[0] for _ in range(2)] == [200, 200]
    assert world.sign_ins == 2


def test_a_wake_up_call_gets_everything_ready_without_searching(world: World) -> None:
    reply = world.desk.wake_up()
    assert reply.status == 200
    Awake.model_validate_json(reply.body)
    assert world.sign_ins == 1
    assert world.service.searches == []


@pytest.mark.parametrize("breaks", BREAKS)
def test_a_wake_up_call_says_when_lookups_will_not_work(
    world: World, breaks: Callable[[World], None]
) -> None:
    breaks(world)
    reply = world.desk.wake_up()
    assert reply.status == 503
    assert Failure.model_validate_json(reply.body).error == "unavailable"
