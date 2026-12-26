"""An in-memory stand-in for the search service's management side (ADR-0009f)."""

from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from azure.core.exceptions import HttpResponseError
from azure.search.documents.indexes.models import (
    IndexerExecutionResult,
    SearchIndex,
    SearchIndexer,
    SearchIndexerDataSourceConnection,
    SearchIndexerSkillset,
    SearchIndexerStatus,
)
from azure.search.documents.models import VectorQuery

START = datetime(2026, 12, 25, tzinfo=UTC)


class FakeService:
    """Records what it's told to build, and plays back the runs it's given."""

    def __init__(self) -> None:
        self.built: list[object] = []
        self.fail_with: HttpResponseError | None = None
        # What each request to run says: None to accept it, or a refusal.
        self.replies: list[HttpResponseError | None] = []
        # What each look at the indexer shows. The last one repeats.
        self.looks: list[list[IndexerExecutionResult]] = [[]]
        self.entries = 0
        self.found: list[dict[str, Any]] = []
        self.searches: list[dict[str, Any]] = []

    def _build[T](self, thing: T) -> T:
        if self.fail_with:
            raise self.fail_with
        self.built.append(thing)
        return thing

    def create_or_update_index(self, index: SearchIndex) -> SearchIndex:
        return self._build(index)

    def create_or_update_data_source_connection(
        self, data_source_connection: SearchIndexerDataSourceConnection
    ) -> SearchIndexerDataSourceConnection:
        return self._build(data_source_connection)

    def create_or_update_skillset(
        self, skillset: SearchIndexerSkillset
    ) -> SearchIndexerSkillset:
        return self._build(skillset)

    def create_or_update_indexer(self, indexer: SearchIndexer) -> SearchIndexer:
        return self._build(indexer)

    def get_search_client(self, index_name: str) -> "FakeService":
        assert index_name == "postings"
        return self

    def get_document_count(self) -> int:
        if self.fail_with:
            raise self.fail_with
        return self.entries

    def search(
        self,
        search_text: str | None = None,
        *,
        filter: str | None = None,
        select: list[str] | None = None,
        top: int | None = None,
        vector_queries: Sequence[VectorQuery] | None = None,
    ) -> Iterable[dict[str, Any]]:
        asked = {k: v for k, v in locals().items() if k != "self"}
        self.searches.append(asked)
        # Like the library, fail when the results are read, not when asked for.
        if self.fail_with:
            raise self.fail_with
        yield from self.found

    def run_indexer(self, name: str) -> None:
        assert name == "postings"
        if self.replies and (refusal := self.replies.pop(0)):
            raise refusal

    def get_indexer_status(self, name: str) -> SearchIndexerStatus:
        assert name == "postings"
        history = self.looks.pop(0) if len(self.looks) > 1 else self.looks[0]
        return SearchIndexerStatus(
            {
                "name": name,
                "status": "running",
                "executionHistory": history,
                "lastResult": history[0] if history else None,
            }
        )


def execution(
    minute: int,
    status: str = "success",
    *,
    items: int = 0,
    message: str | None = None,
    errors: dict[str, str] | None = None,
) -> IndexerExecutionResult:
    """One run of the indexer, started some minutes after ``START``."""
    failed = errors or {}
    return IndexerExecutionResult(
        {
            "status": status,
            "startTime": (START + timedelta(minutes=minute)).isoformat(),
            "itemsProcessed": items,
            "itemsFailed": len(failed),
            "errorMessage": message,
            "errors": [{"key": k, "errorMessage": m} for k, m in failed.items()],
            "warnings": [],
        }
    )


def refusal(status: int) -> HttpResponseError:
    error = HttpResponseError(f"refused with {status}")
    error.status_code = status
    return error
