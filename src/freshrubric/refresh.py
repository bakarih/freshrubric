"""Remember when the job boards were last checked (ADR-0012f)."""

from datetime import datetime
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from freshrubric.postings import UtcDatetime
from freshrubric.storage import StorageError, Store

_PATH: Final = "state/refresh.json"


class _Refresh(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    checked_at: UtcDatetime


def record_check(store: Store, when: datetime) -> None:
    """Save when the job boards were checked.

    Args:
        store: Where the postings are saved.
        when: The time of the check, with a timezone.

    Raises:
        StorageError: If it couldn't be saved.
    """
    store.write(_PATH, _Refresh(checked_at=when).model_dump_json().encode())


def last_check(store: Store) -> datetime:
    """Read when the job boards were last checked.

    Args:
        store: Where the postings are saved.

    Returns:
        The time of the check, in UTC.

    Raises:
        StorageError: If there's no record, or it can't be read.
    """
    content = store.read(_PATH)
    if content is None:
        msg = f"{_PATH} is missing, so no refresh has finished yet"
        raise StorageError(msg)
    try:
        return _Refresh.model_validate_json(content).checked_at
    except ValidationError as error:
        msg = f"{_PATH} isn't a record of a refresh"
        raise StorageError(msg) from error
