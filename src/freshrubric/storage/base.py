"""The interface the pipeline writes through (ADR-0007d)."""

from collections.abc import Mapping
from typing import Protocol


class StorageError(Exception):
    """Raised when a file can't be read or written."""


class Store(Protocol):
    """Reads, writes, lists and deletes whole files by path.

    Paths are relative, with ``/`` between parts, on every kind of store.
    """

    def read(self, path: str) -> bytes | None:
        """Read one file.

        Args:
            path: The file's path.

        Returns:
            The content, or ``None`` if there's no such file.

        Raises:
            StorageError: If the file may exist but couldn't be read.
            ValueError: If ``path`` isn't a plain relative path.
        """
        ...

    def write(
        self, path: str, data: bytes, *, metadata: Mapping[str, str] | None = None
    ) -> None:
        """Write one file, replacing any earlier version of it.

        Args:
            path: The file's path.
            data: The new content.
            metadata: Labels to keep next to the content, where the store has a
                place for them. They replace any earlier labels.

        Raises:
            StorageError: If the file couldn't be written.
            ValueError: If ``path`` isn't a plain relative path.
        """
        ...

    def list_files(self, folder: str) -> tuple[str, ...]:
        """List every file in a folder and in the folders inside it.

        Args:
            folder: The folder's path, with no ``/`` at the end.

        Returns:
            Each file's whole path, in order. Empty if there's no such folder.

        Raises:
            StorageError: If the files couldn't be listed.
            ValueError: If ``folder`` isn't a plain relative path.
        """
        ...

    def delete(self, path: str) -> None:
        """Delete one file. A file that's already gone is fine.

        Only a company that's been left out loses its files (ADR-0007h).

        Args:
            path: The file's path.

        Raises:
            StorageError: If the file may still be there.
            ValueError: If ``path`` isn't a plain relative path.
        """
        ...


def check_path(path: str) -> None:
    """Refuse a path that could reach outside the store or mean two things.

    Args:
        path: The path to check.

    Raises:
        ValueError: If it's empty or absolute, or has an empty, ``.`` or ``..``
            part, or a backslash.
    """
    if "\\" in path or any(part in {"", ".", ".."} for part in path.split("/")):
        msg = f"not a plain relative path: {path!r}"
        raise ValueError(msg)
