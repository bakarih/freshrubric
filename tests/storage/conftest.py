from pathlib import Path

import pytest

from freshrubric.storage import FolderStore, Store


@pytest.fixture(params=["folder"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Store:
    """Every kind of ``Store``, so one set of tests holds for all of them."""
    return FolderStore(tmp_path / "data")
