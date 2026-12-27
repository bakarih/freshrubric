from pathlib import Path

import pytest

from freshrubric.storage import FolderStore, StorageError

PATH = "state/lever/acme.json"


def test_files_land_under_the_root(tmp_path: Path) -> None:
    FolderStore(tmp_path / "data").write(PATH, b"{}")
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert files == [tmp_path / "data/state/lever/acme.json"]


def test_an_interrupted_write_leaves_the_old_file_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FolderStore(tmp_path)
    store.write(PATH, b"old")

    def fail(self: Path, target: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(StorageError, match="disk full"):
        store.write(PATH, b"new")
    assert store.read(PATH) == b"old"


def test_a_file_that_cannot_be_read_is_an_error_not_a_missing_file(
    tmp_path: Path,
) -> None:
    (tmp_path / PATH).mkdir(parents=True)
    with pytest.raises(StorageError, match=r"acme\.json"):
        FolderStore(tmp_path).read(PATH)


def test_a_file_that_cannot_be_deleted_is_an_error(tmp_path: Path) -> None:
    (tmp_path / PATH).mkdir(parents=True)
    with pytest.raises(StorageError, match=r"couldn't delete .*acme\.json"):
        FolderStore(tmp_path).delete(PATH)


def test_half_a_file_is_not_listed(tmp_path: Path) -> None:
    store = FolderStore(tmp_path)
    store.write(PATH, b"{}")
    (tmp_path / "state/lever/.other.json.partial").write_bytes(b"{")
    assert store.list_files("state") == (PATH,)
