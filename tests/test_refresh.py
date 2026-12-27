import logging
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from freshrubric import refresh as nightly
from freshrubric.pipeline import BoardReport
from freshrubric.refresh import RefreshError, last_check, refresh
from freshrubric.seeds import load_seeds
from freshrubric.storage import FolderStore, StorageError

FIRST = datetime(2027, 1, 8, 1, 0, tzinfo=timezone(timedelta(hours=-5)))
SEEDS = load_seeds()[:2]
ONE, TWO = (seed.company for seed in SEEDS)


class Nights:
    """Runs the refresh once a night, with boards that fail when told to."""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.store = FolderStore(folder)
        self.now = FIRST - timedelta(days=1)
        self.down: set[str] = set()
        monkeypatch.setattr(nightly, "run", self._run)

    def _run(self, seeds: object, *_: object, **__: object) -> tuple[BoardReport, ...]:
        assert seeds == SEEDS
        return tuple(
            BoardReport(seed=seed, error="down" if seed.company in self.down else None)
            for seed in SEEDS
        )

    def sleep(self, *, down: tuple[str, ...] = ()) -> None:
        self.now += timedelta(days=1)
        self.down = set(down)
        with httpx.Client() as client:
            refresh(SEEDS, client, self.store, now=lambda: self.now)


@pytest.fixture
def nights(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Nights:
    return Nights(tmp_path, monkeypatch)


def test_a_night_is_remembered_in_utc(nights: Nights) -> None:
    nights.sleep()
    checked = last_check(nights.store)
    assert checked == datetime(2027, 1, 8, 6, 0, tzinfo=UTC)
    assert checked.tzinfo == UTC


def test_one_bad_night_is_not_worth_an_email(nights: Nights) -> None:
    nights.sleep()
    nights.sleep(down=(ONE,))
    assert last_check(nights.store) == FIRST + timedelta(days=1)
    nights.sleep()
    nights.sleep(down=(ONE,))


def test_every_bad_night_from_the_second_is(nights: Nights) -> None:
    nights.sleep(down=(ONE,))
    with pytest.raises(RefreshError, match=f"2 nights in a row.*{TWO}"):
        nights.sleep(down=(TWO,))
    with pytest.raises(RefreshError, match="3 nights in a row"):
        nights.sleep(down=(TWO,))
    nights.sleep()


def test_a_night_when_every_board_fails_does_not_count_as_a_check(
    nights: Nights,
) -> None:
    nights.sleep(down=(ONE, TWO))
    with pytest.raises(StorageError, match="when the boards were checked"):
        last_check(nights.store)
    nights.sleep()
    with_a_check = last_check(nights.store)
    nights.sleep(down=(ONE, TWO))
    assert last_check(nights.store) == with_a_check


@pytest.mark.parametrize("content", [None, b"not json", b'{"checked_at": 1, "a": 2}'])
def test_a_missing_or_broken_record_is_replaced_the_next_night(
    nights: Nights, content: bytes | None
) -> None:
    if content is not None:
        nights.store.write("state/refresh.json", content)
    with pytest.raises(StorageError):
        last_check(nights.store)
    nights.sleep()
    assert last_check(nights.store) == FIRST


def test_the_log_says_what_happened_at_each_board(
    nights: Nights, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    nights.sleep(down=(TWO,))
    good, bad = caplog.records
    assert good.message == f"{ONE}: 0 new, 0 changed, 0 closed, 0 reopened"
    assert (bad.levelname, bad.message) == ("WARNING", f"{TWO} failed: down")
