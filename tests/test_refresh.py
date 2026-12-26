from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from freshrubric.refresh import last_check, record_check
from freshrubric.storage import FolderStore, StorageError


def test_the_last_check_is_remembered_in_utc(tmp_path: Path) -> None:
    store = FolderStore(tmp_path)
    eastern = timezone(timedelta(hours=-5))
    record_check(store, datetime(2027, 1, 8, 1, 4, tzinfo=eastern))
    assert last_check(store) == datetime(2027, 1, 8, 6, 4, tzinfo=UTC)
    assert last_check(store).tzinfo == UTC


@pytest.mark.parametrize("content", [None, b"{}", b"not json"])
def test_a_missing_or_broken_record_is_an_error(
    tmp_path: Path, content: bytes | None
) -> None:
    store = FolderStore(tmp_path)
    if content is not None:
        store.write("state/refresh.json", content)
    with pytest.raises(StorageError, match=r"state/refresh\.json"):
        last_check(store)
