"""Build the search index and keep it up to date (ADR-0009d)."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Final, Protocol

from azure.core.exceptions import AzureError, HttpResponseError
from azure.search.documents.indexes.models import (
    IndexerExecutionResult,
    IndexerExecutionStatus,
    SearchIndex,
    SearchIndexer,
    SearchIndexerDataSourceConnection,
    SearchIndexerSkillset,
    SearchIndexerStatus,
)

from freshrubric.search import definitions
from freshrubric.search.errors import SearchError
from freshrubric.search.keys import OpenAIConnection

# One run at a time (409), and on the free tier not too soon after the last (429).
_NOT_YET: Final = frozenset({HTTPStatus.CONFLICT, HTTPStatus.TOO_MANY_REQUESTS})
_SECONDS_BETWEEN_TRIES: Final = 10
_TRIES: Final = 31
_SECONDS_BETWEEN_LOOKS: Final = 5
_LOOKS: Final = 181


@dataclass(frozen=True)
class RunReport:
    """What one run of the indexer did.

    Attributes:
        processed: How many postings it handled, closed ones included.
        failed: How many postings it couldn't index.
        errors: What went wrong, posting by posting. Azure may leave some out.
        stopped: Why the run ended early, or ``None`` if it finished.
    """

    processed: int
    failed: int = 0
    errors: tuple[str, ...] = ()
    stopped: str | None = None


class PostingsService(Protocol):
    """The part of ``SearchClient`` that counting uses."""

    def get_document_count(self) -> int:
        """Count the entries."""


class IndexService(Protocol):
    """The part of ``SearchIndexClient`` that freshrubric uses."""

    def create_or_update_index(self, index: SearchIndex) -> Any:
        """Create the index, or change it to match."""

    def get_search_client(self, index_name: str) -> PostingsService:
        """Open the index for searching."""


class IndexerService(Protocol):
    """The part of ``SearchIndexerClient`` that freshrubric uses."""

    def create_or_update_data_source_connection(
        self, data_source_connection: SearchIndexerDataSourceConnection
    ) -> Any:
        """Create the data source, or change it to match."""

    def create_or_update_skillset(self, skillset: SearchIndexerSkillset) -> Any:
        """Create the skillset, or change it to match."""

    def create_or_update_indexer(self, indexer: SearchIndexer) -> Any:
        """Create the indexer, or change it to match."""

    def run_indexer(self, name: str) -> None:
        """Ask for a run. It carries on after this returns."""

    def get_indexer_status(self, name: str) -> SearchIndexerStatus:
        """Look at the indexer's current and past runs."""


def set_up(
    indexes: IndexService,
    indexers: IndexerService,
    connection_string: str,
    openai: OpenAIConnection,
    *,
    container: str,
) -> None:
    """Create or update everything the search service needs. Safe to repeat.

    Azure starts the indexer as soon as it's created or changed, so it goes last.

    Args:
        indexes: The search service's indexes.
        indexers: The search service's indexers.
        connection_string: How the indexer reads Blob Storage. It holds a key.
        openai: The Azure OpenAI account that makes the vectors.
        container: The container the postings are in.

    Raises:
        SearchError: If the search service refuses or can't be reached.
    """
    try:
        indexes.create_or_update_index(definitions.build_index(openai))
        indexers.create_or_update_data_source_connection(
            definitions.build_data_source(connection_string, container=container)
        )
        indexers.create_or_update_skillset(definitions.build_skillset(openai))
        indexers.create_or_update_indexer(definitions.build_indexer())
    except AzureError as error:
        msg = f"couldn't set up the search index: {error}"
        raise SearchError(msg) from error


def run(
    indexers: IndexerService, *, wait: Callable[[float], object] = time.sleep
) -> RunReport:
    """Index what's new or changed, and wait for it to finish.

    Args:
        indexers: The search service's indexers.
        wait: Waits some seconds. Tests replace it.

    Returns:
        What the run did.

    Raises:
        SearchError: If the run can't be started or followed, or takes too long.
    """
    try:
        before = _start(indexers, wait)
        for look in range(_LOOKS):
            if look:
                wait(_SECONDS_BETWEEN_LOOKS)
            latest = _latest(indexers)
            if (
                latest
                and latest.status != IndexerExecutionStatus.IN_PROGRESS
                and (before is None or latest.start_time != before.start_time)
            ):
                return _report(latest)
    except AzureError as error:
        msg = f"couldn't run the indexer: {error}"
        raise SearchError(msg) from error
    msg = "the indexer is still running, so check on it later"
    raise SearchError(msg)


def count(indexes: IndexService) -> int:
    """Count the postings that can be searched.

    Args:
        indexes: The search service's indexes.

    Returns:
        How many entries the index holds.

    Raises:
        SearchError: If the index is missing or can't be reached.
    """
    try:
        return indexes.get_search_client(definitions.NAME).get_document_count()
    except AzureError as error:
        msg = f"couldn't count the postings: {error}"
        raise SearchError(msg) from error


def _start(
    indexers: IndexerService, wait: Callable[[float], object]
) -> IndexerExecutionResult | None:
    """Start a run, and return the one before it, to tell the two apart."""
    tries = 0
    while True:
        # Look again each time: another run may have ended while this one waited.
        before = _latest(indexers)
        try:
            indexers.run_indexer(definitions.NAME)
        except HttpResponseError as error:
            tries += 1
            if error.status_code not in _NOT_YET or tries == _TRIES:
                raise
            wait(_SECONDS_BETWEEN_TRIES)
        else:
            return before


def _latest(indexers: IndexerService) -> IndexerExecutionResult | None:
    return indexers.get_indexer_status(definitions.NAME).last_result


def _report(result: IndexerExecutionResult) -> RunReport:
    finished = result.status == IndexerExecutionStatus.SUCCESS
    reason = " ".join((result.error_message or "Azure gave no reason").split())
    return RunReport(
        processed=result.item_count,
        failed=result.failed_item_count,
        errors=tuple(f"{e.key}: {e.error_message}" for e in result.errors),
        stopped=None if finished else reason,
    )
