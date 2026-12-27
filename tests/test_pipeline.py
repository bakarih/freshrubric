import copy
import gzip
import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest

from freshrubric.pipeline import MOST_PER_BOARD, BoardReport, run
from freshrubric.seeds import Seed
from freshrubric.sources.http import build_client
from freshrubric.storage import StorageError

FIXTURE = Path(__file__).parent / "fixtures/ashby/job_board.json"
JOB = json.loads(FIXTURE.read_text())["jobs"][2]
ACME = Seed(board="ashby", board_token="acme", company="Acme")  # noqa: S106
LEFT_OUT = ACME.model_copy(update={"left_out": True})
BRAVO = Seed(board="ashby", board_token="bravo", company="Bravo")  # noqa: S106
START = datetime(2026, 12, 25, 15, 0, tzinfo=UTC)
STATE = "state/ashby/acme.json"


def job(source_id: str | None, **changes: object) -> dict[str, Any]:
    return {**copy.deepcopy(JOB), "id": source_id, **changes}


def path_of(source_id: str) -> str:
    return f"postings/ashby/acme/{source_id}.json"


class MemoryStore:
    """A store that remembers each write and can fail partway through a run."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.metadata: dict[str, dict[str, str]] = {}
        self.writes: list[str] = []
        self.writes_left: int | None = None

    def _use_a_write(self) -> None:
        if self.writes_left is not None:
            if self.writes_left == 0:
                raise StorageError("disk full")
            self.writes_left -= 1

    def read(self, path: str) -> bytes | None:
        return self.files.get(path)

    def write(
        self, path: str, data: bytes, *, metadata: Mapping[str, str] | None = None
    ) -> None:
        self._use_a_write()
        self.writes.append(path)
        self.files[path] = data
        self.metadata[path] = dict(metadata or {})

    def list_files(self, folder: str) -> tuple[str, ...]:
        return tuple(sorted(p for p in self.files if p.startswith(f"{folder}/")))

    def delete(self, path: str) -> None:
        self._use_a_write()
        self.files.pop(path, None)

    def document(self, path: str) -> dict[str, Any]:
        document = json.loads(self.files[path])
        assert isinstance(document, dict)
        return document


class World:
    """Job boards that can change between runs, one store, and a clock."""

    def __init__(self) -> None:
        self.boards: dict[str, object] = {}
        self.store = MemoryStore()
        self.now = START
        self.requests: list[str] = []

    def respond(self, request: httpx.Request) -> httpx.Response:
        token = request.url.path.rsplit("/", 1)[-1]
        self.requests.append(token)
        if token not in self.boards:
            return httpx.Response(404)
        return httpx.Response(200, json=self.boards[token])

    def run(
        self,
        *jobs: object,
        seeds: tuple[Seed, ...] = (ACME,),
        most: int = MOST_PER_BOARD,
    ) -> BoardReport:
        """Put these jobs on Acme's board, run an hour later, and return its report."""
        self.boards["acme"] = {"jobs": list(jobs)}
        return self.run_as_is(seeds, most)[0]

    def run_as_is(
        self, seeds: tuple[Seed, ...] = (ACME,), most: int = MOST_PER_BOARD
    ) -> tuple[BoardReport, ...]:
        self.now += timedelta(hours=1)
        self.store.writes.clear()
        with build_client(httpx.MockTransport(self.respond)) as client:
            return run(seeds, client, self.store, now=lambda: self.now, most=most)


@pytest.fixture
def world() -> World:
    return World()


def counts(report: BoardReport) -> dict[str, int]:
    names = (
        "new",
        "changed",
        "unchanged",
        "closed",
        "reopened",
        "skipped",
        "deleted",
    )
    return {name: n for name in names if (n := getattr(report, name))}


# Saving


def test_a_first_run_saves_raw_postings_and_state(world: World) -> None:
    report = world.run(job("1"), job("2"))

    assert report.seed == ACME
    assert not report.failed
    assert counts(report) == {"new": 2}
    assert world.store.writes == [
        "raw/ashby/acme/20261225T160000Z.json.gz",
        path_of("1"),
        path_of("2"),
        STATE,
    ]
    saved = world.store.document(path_of("1"))
    assert saved["id"] == "ashby:acme:1"
    assert saved["title"] == "Account Executive"
    assert saved["retrieved_at"] == "2026-12-25T16:00:00Z"
    assert saved["closed_at"] is None
    assert world.store.metadata[path_of("1")] == {"closed": "false"}


def test_the_raw_file_is_the_whole_response(world: World) -> None:
    world.run(job("1", brandNewKey="caf\u00e9 \U0001f680"))
    raw = world.store.files["raw/ashby/acme/20261225T160000Z.json.gz"]
    assert json.loads(gzip.decompress(raw)) == world.boards["acme"]


def test_every_run_keeps_its_own_raw_file(world: World) -> None:
    world.run(job("1"))
    world.run(job("1"))
    assert [p for p in world.store.files if p.startswith("raw/")] == [
        "raw/ashby/acme/20261225T160000Z.json.gz",
        "raw/ashby/acme/20261225T170000Z.json.gz",
    ]


def test_an_unchanged_posting_is_not_rewritten(world: World) -> None:
    world.run(job("1"))
    report = world.run(job("1"))
    assert counts(report) == {"unchanged": 1}
    assert path_of("1") not in world.store.writes
    saved = world.store.document(path_of("1"))
    assert saved["retrieved_at"] == "2026-12-25T16:00:00Z"
    assert world.store.document(STATE)["last_fetched_at"] == "2026-12-25T17:00:00Z"


def test_a_changed_posting_is_rewritten(world: World) -> None:
    world.run(job("1"), job("2"))
    report = world.run(job("1", title="Senior Account Executive"), job("2"))
    assert counts(report) == {"changed": 1, "unchanged": 1}
    assert path_of("2") not in world.store.writes
    saved = world.store.document(path_of("1"))
    assert saved["title"] == "Senior Account Executive"
    assert saved["retrieved_at"] == "2026-12-25T17:00:00Z"


def test_a_source_id_cannot_leave_its_folder(world: World) -> None:
    world.run(job("../../x/1"))
    assert path_of("..%2F..%2Fx%2F1") in world.store.files


def test_file_names_and_times_are_utc_whatever_the_clock_says(world: World) -> None:
    world.now = world.now.astimezone(timezone(timedelta(hours=-5)))
    world.run(job("1"))
    assert world.store.writes[0] == "raw/ashby/acme/20261225T160000Z.json.gz"
    saved = world.store.document(path_of("1"))
    assert saved["retrieved_at"] == "2026-12-25T16:00:00Z"


# Keeping the newest postings of a large board


def dated(source_id: str, day: int, department: str | None = "Sales") -> dict[str, Any]:
    when = f"2026-12-{day:02}T12:00:00.000+00:00"
    return job(source_id, department=department, publishedAt=when)


def test_a_large_board_keeps_its_newest_postings(world: World) -> None:
    report = world.run(dated("1", 1), dated("2", 3), dated("3", 2), most=2)
    assert counts(report) == {"new": 2, "skipped": 1}
    assert path_of("1") not in world.store.files


def test_a_large_board_keeps_some_of_every_department(world: World) -> None:
    sales = [dated(f"s{day}", day) for day in (9, 8, 7, 6)]
    others = [dated("law", 1, "Legal"), dated("none", 2, None)]
    report = world.run(*sales, *others, most=4)
    assert counts(report) == {"new": 4, "skipped": 2}
    kept = [path for path in world.store.files if path.startswith("postings/")]
    assert sorted(kept) == [path_of(name) for name in ("law", "none", "s8", "s9")]


def test_a_posting_that_no_longer_makes_the_cut_leaves_search(world: World) -> None:
    world.run(dated("1", 1), dated("2", 2), most=2)
    report = world.run(dated("1", 1), dated("2", 2), dated("3", 3), most=2)
    assert counts(report) == {"new": 1, "unchanged": 1, "closed": 1, "skipped": 1}
    assert world.store.metadata[path_of("1")] == {"closed": "true"}


def test_the_limit_is_250_postings() -> None:
    # What the free search tier has room for (ADR-0007g).
    assert MOST_PER_BOARD == 250


# Closing and reopening


def test_a_job_that_disappears_is_closed_but_kept(world: World) -> None:
    world.run(job("1"), job("2"))
    before = world.store.document(path_of("1"))
    report = world.run(job("2"))

    assert counts(report) == {"closed": 1, "unchanged": 1}
    closed = world.store.document(path_of("1"))
    assert closed == before | {"closed_at": "2026-12-25T17:00:00Z"}
    assert world.store.metadata[path_of("1")] == {"closed": "true"}
    assert world.store.writes[-1] == STATE


def test_a_closed_job_is_closed_only_once(world: World) -> None:
    world.run(job("1"), job("2"))
    world.run(job("2"))
    report = world.run(job("2"))
    assert counts(report) == {"unchanged": 1}
    assert world.store.document(path_of("1"))["closed_at"] == "2026-12-25T17:00:00Z"


def test_a_job_that_comes_back_is_reopened(world: World) -> None:
    world.run(job("1"), job("2"))
    world.run(job("2"))
    report = world.run(job("1"), job("2"))

    assert counts(report) == {"reopened": 1, "unchanged": 1}
    assert world.store.document(path_of("1"))["closed_at"] is None
    assert world.store.metadata[path_of("1")] == {"closed": "false"}
    assert counts(world.run(job("1"), job("2"))) == {"unchanged": 2}


def test_a_job_that_becomes_unlisted_is_closed(world: World) -> None:
    world.run(job("1"), job("2"))
    report = world.run(job("1", isListed=False), job("2"))
    assert counts(report) == {"closed": 1, "unchanged": 1, "skipped": 1}


def test_a_job_that_cannot_be_read_is_not_closed(world: World) -> None:
    world.run(job("1"), job("2"), job("3"))
    report = world.run(job("1", jobUrl="not a url"), job("2"))
    assert counts(report) == {"closed": 1, "unchanged": 1, "skipped": 1}
    assert world.store.document(path_of("1"))["closed_at"] is None
    assert world.store.document(path_of("3"))["closed_at"] is not None


def test_nothing_is_closed_when_an_unreadable_job_has_no_id(world: World) -> None:
    world.run(job("1"), job("2"))
    report = world.run(job(None), job("2"))
    assert counts(report) == {"unchanged": 1, "skipped": 1}
    assert world.store.document(path_of("1"))["closed_at"] is None


# Failures


def assert_failed_and_untouched(world: World, report: BoardReport, error: str) -> None:
    assert report.failed
    assert error in (report.error or "")
    assert counts(report) == {}
    assert [p for p in world.store.writes if not p.startswith("raw/")] == []


def test_a_board_that_suddenly_empties_fails(world: World) -> None:
    world.run(job("1"))
    assert_failed_and_untouched(world, world.run(), "no readable postings")


def test_a_board_where_every_job_is_unreadable_fails(world: World) -> None:
    report = world.run(job("1", jobUrl="not a url"), job("2", title=None))
    assert_failed_and_untouched(world, report, "jobUrl")


def test_a_board_that_was_always_empty_is_fine(world: World) -> None:
    report = world.run()
    assert not report.failed
    assert counts(report) == {}


def test_a_failed_fetch_touches_nothing(world: World) -> None:
    world.run(job("1"))
    del world.boards["acme"]
    (report,) = world.run_as_is()
    assert_failed_and_untouched(world, report, "404")
    assert world.store.writes == []


def test_an_unreadable_response_is_kept_but_changes_nothing(world: World) -> None:
    world.run(job("1"))
    world.boards["acme"] = {"postings": []}
    (report,) = world.run_as_is()
    assert_failed_and_untouched(world, report, "jobs: Field required")
    assert world.store.writes == ["raw/ashby/acme/20261225T170000Z.json.gz"]


def test_one_failed_board_does_not_stop_the_next(world: World) -> None:
    world.boards["bravo"] = {"jobs": [job("9")]}
    acme, bravo = world.run_as_is((ACME, BRAVO))
    assert acme.failed
    assert counts(bravo) == {"new": 1}
    assert "postings/ashby/bravo/9.json" in world.store.files


@pytest.mark.parametrize("bad", [b"{", b"[]", b'{"postings": 1}'])
def test_an_unreadable_state_file_stops_the_run(world: World, bad: bytes) -> None:
    world.store.files[STATE] = bad
    with pytest.raises(StorageError, match=STATE):
        world.run(job("1"))


def test_a_saved_posting_that_has_gone_missing_stops_the_run(world: World) -> None:
    world.run(job("1"), job("2"))
    del world.store.files[path_of("1")]
    with pytest.raises(StorageError, match=path_of("1")):
        world.run(job("2"))


@pytest.mark.parametrize("writes", range(5))
def test_an_interrupted_run_is_finished_by_the_next(writes: int) -> None:
    """Stop at each write in turn; the next run must match a clean one."""
    interrupted, clean = World(), World()
    for world in (interrupted, clean):
        world.run(job("1"), job("2"), job("3"))
    after = (job("1", title="Changed"), job("2"), job("4"))

    interrupted.store.writes_left = writes
    with pytest.raises(StorageError, match="disk full"):
        interrupted.run(*after)
    interrupted.store.writes_left = None
    interrupted.run(*after)
    clean.now = interrupted.now - timedelta(hours=1)
    clean.run(*after)

    def kept(world: World) -> dict[str, bytes]:
        return {p: d for p, d in world.store.files.items() if not p.startswith("raw/")}

    assert kept(interrupted) == kept(clean)


# Leaving a company out


def leave_out(world: World, *, later: timedelta) -> BoardReport:
    """Run with Acme left out, this long after the last run."""
    world.now += later - timedelta(hours=1)
    return world.run_as_is((LEFT_OUT,))[0]


def test_a_left_out_company_is_closed_and_not_fetched(world: World) -> None:
    world.run(job("1"), job("2"))
    world.requests.clear()
    report = leave_out(world, later=timedelta(hours=1))

    assert not report.failed
    assert counts(report) == {"closed": 2}
    assert world.requests == []
    for path in (path_of("1"), path_of("2")):
        assert world.store.document(path)["closed_at"] == "2026-12-25T17:00:00Z"
        assert world.store.metadata[path] == {"closed": "true"}


def test_its_files_wait_until_search_has_dropped_them(world: World) -> None:
    world.run(job("1"))
    leave_out(world, later=timedelta(hours=1))
    before = dict(world.store.files)
    assert counts(leave_out(world, later=timedelta(hours=22, minutes=59))) == {}
    assert world.store.files == before


def test_its_files_are_deleted_the_next_night(world: World) -> None:
    world.boards["bravo"] = {"jobs": [job("9")]}
    world.run(job("1"), job("2"), seeds=(ACME, BRAVO))
    kept = {p: d for p, d in world.store.files.items() if "/bravo" in p}
    leave_out(world, later=timedelta(hours=1))
    report = leave_out(world, later=timedelta(hours=23))

    assert counts(report) == {"deleted": 3}
    assert world.store.files == kept
    assert counts(leave_out(world, later=timedelta(hours=24))) == {}


def test_the_wait_starts_from_the_last_posting_closed(world: World) -> None:
    world.run(job("1"), job("2"))
    world.run(job("2"))
    assert counts(leave_out(world, later=timedelta(hours=23))) == {"closed": 1}
    assert counts(leave_out(world, later=timedelta(hours=1))) == {}
    assert counts(leave_out(world, later=timedelta(hours=22))) == {"deleted": 4}


def test_a_posting_the_state_file_never_listed_is_closed_too(world: World) -> None:
    world.store.writes_left = 2
    with pytest.raises(StorageError):
        world.run(job("1"))
    world.store.writes_left = None
    assert STATE not in world.store.files
    assert counts(leave_out(world, later=timedelta(hours=1))) == {"closed": 1}


@pytest.mark.parametrize(
    ("night", "writes"), [*((1, n) for n in range(3)), *((2, n) for n in range(4))]
)
def test_leaving_out_can_be_interrupted(world: World, night: int, writes: int) -> None:
    """Stop at each step of each night; later runs must still finish."""
    world.run(job("1"), job("2"))
    if night == 2:
        leave_out(world, later=timedelta(hours=24))
    world.store.writes_left = writes
    with pytest.raises(StorageError, match="disk full"):
        leave_out(world, later=timedelta(hours=24))
    world.store.writes_left = None
    for _ in range(3):
        leave_out(world, later=timedelta(hours=24))
    assert world.store.files == {}


@pytest.mark.parametrize("nights", [1, 2])
def test_a_company_that_is_put_back_is_open_again(world: World, nights: int) -> None:
    world.run(job("1"))
    for _ in range(nights):
        leave_out(world, later=timedelta(hours=24))
    assert counts(world.run(job("1"))) == {"new": 1}
    assert world.store.document(path_of("1"))["closed_at"] is None
    assert world.store.metadata[path_of("1")] == {"closed": "false"}


def test_leaving_out_a_company_that_was_never_fetched_is_fine(world: World) -> None:
    assert counts(leave_out(world, later=timedelta(hours=1))) == {}
