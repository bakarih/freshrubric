"""Check the job boards every night, and remember when (ADR-0012f)."""

import logging
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Final

import httpx
from pydantic import BaseModel, ConfigDict, NonNegativeInt, ValidationError

from freshrubric.pipeline import BoardReport, run
from freshrubric.postings import UtcDatetime
from freshrubric.seeds import Seed
from freshrubric.storage import StorageError, Store

_PATH: Final = "state/refresh.json"
_NIGHTS_BEFORE_EMAIL: Final = 2

_log: Final = logging.getLogger(__name__)


class RefreshError(Exception):
    """Raised when boards have failed for several nights in a row.

    An alert in ``infra/app.bicep`` turns it into an email.
    """


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    checked_at: UtcDatetime | None = None
    failed_nights: NonNegativeInt = 0


def refresh(
    seeds: Sequence[Seed],
    client: httpx.Client,
    store: Store,
    *,
    now: Callable[[], datetime],
) -> None:
    """Fetch every company, save what changed, and record that it was done.

    A board that fails keeps its last good postings.

    Args:
        seeds: The companies to fetch.
        client: The client from ``build_client``.
        store: Where the postings are saved.
        now: Gives the current time, with a timezone.

    Raises:
        RefreshError: If a board failed, and one did the night before too.
        StorageError: If the store can't be read or written.
    """
    started = now()
    reports = run(seeds, client, store, now=now)
    for report in reports:
        _log_board(report)
    failed = [report.seed.company for report in reports if report.failed]
    before = _read(store) or _Record()
    record = _Record(
        checked_at=before.checked_at if len(failed) == len(reports) else started,
        failed_nights=before.failed_nights + 1 if failed else 0,
    )
    store.write(_PATH, record.model_dump_json().encode())
    if record.failed_nights >= _NIGHTS_BEFORE_EMAIL:
        msg = (
            f"{record.failed_nights} nights in a row had a problem. "
            f"Last night: {', '.join(failed)}"
        )
        raise RefreshError(msg)


def last_check(store: Store) -> datetime:
    """Read when the job boards were last checked.

    Args:
        store: Where the postings are saved.

    Returns:
        The time of the check, in UTC.

    Raises:
        StorageError: If there's no record of one, or the store can't be read.
    """
    record = _read(store)
    if record is None or record.checked_at is None:
        msg = f"{_PATH} doesn't say when the boards were checked"
        raise StorageError(msg)
    return record.checked_at


def _read(store: Store) -> _Record | None:
    """Read the record. One that can't be understood is replaced the next night."""
    content = store.read(_PATH)
    if content is None:
        return None
    try:
        return _Record.model_validate_json(content)
    except ValidationError:
        return None


def _log_board(report: BoardReport) -> None:
    if report.failed:
        _log.warning("%s failed: %s", report.seed.company, report.error)
        return
    _log.info(
        "%s: %d new, %d changed, %d closed, %d reopened",
        report.seed.company,
        report.new,
        report.changed,
        report.closed,
        report.reopened,
    )
