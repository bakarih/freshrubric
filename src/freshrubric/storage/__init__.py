"""Where the pipeline saves its files: a local folder or Azure Blob Storage."""

from freshrubric.storage.base import StorageError, Store
from freshrubric.storage.folder import FolderStore

__all__ = ["FolderStore", "StorageError", "Store"]
