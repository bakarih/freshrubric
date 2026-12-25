"""A ``Store`` in a local folder."""

from collections.abc import Mapping
from pathlib import Path

from freshrubric.storage.base import StorageError, check_path


class FolderStore:
    """Keeps each file under one root folder, which is created when needed."""

    def __init__(self, root: Path) -> None:
        """Use a folder as the store.

        Args:
            root: The folder every path is relative to.
        """
        self._root = root

    def read(self, path: str) -> bytes | None:
        """Read one file. See ``Store.read``."""
        check_path(path)
        try:
            return (self._root / path).read_bytes()
        except FileNotFoundError:
            return None
        except OSError as error:
            msg = f"couldn't read {path}: {error}"
            raise StorageError(msg) from error

    def write(
        self, path: str, data: bytes, *, metadata: Mapping[str, str] | None = None
    ) -> None:
        """Write one file. See ``Store.write``.

        The content goes to a temporary file first, so an interrupted write never
        leaves half a file. A folder has no place for ``metadata``, so it's dropped.
        """
        check_path(path)
        target = self._root / path
        partial = target.with_name(f".{target.name}.partial")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            partial.write_bytes(data)
            partial.replace(target)
        except OSError as error:
            msg = f"couldn't write {path}: {error}"
            raise StorageError(msg) from error
