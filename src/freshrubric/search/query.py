"""Find the postings that best match a search (ADR-0009a)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

from azure.core.exceptions import AzureError
from azure.search.documents.models import VectorizableTextQuery, VectorQuery

from freshrubric.search.definitions import VECTOR_FIELD
from freshrubric.search.errors import SearchError

# How many matches by meaning are weighed against the matches by words.
_NEIGHBORS: Final = 50
_SHOWN: Final = ("id", "title", "company", "locations", "url")


@dataclass(frozen=True)
class Match:
    """An open job that matches a search.

    Attributes:
        id: The posting's id (ADR-0005b).
        title: The job title.
        company: The company's display name.
        locations: Where the job is, when the board says.
        url: The public posting page.
    """

    id: str
    title: str
    company: str
    locations: tuple[str, ...]
    url: str


class PostingsService(Protocol):
    """The part of ``SearchClient`` that freshrubric uses."""

    def get_document_count(self) -> int:
        """Count the entries."""

    def search(
        self,
        search_text: str | None = None,
        *,
        filter: str | None = None,
        select: list[str] | None = None,
        top: int | None = None,
        vector_queries: Sequence[VectorQuery] | None = None,
    ) -> Iterable[dict[str, Any]]:
        """Search the entries. Nothing is sent until the results are read."""


def search(
    postings: PostingsService,
    text: str,
    *,
    company: str | None = None,
    top: int = 10,
) -> tuple[Match, ...]:
    """Find open jobs by words and by meaning.

    The search service turns the text into a vector with a small Azure OpenAI call.

    Args:
        postings: The index to search.
        text: What to look for.
        company: Only show this company's jobs. It has to match exactly.
        top: How many matches to give at most.

    Returns:
        The best matches, best first.

    Raises:
        SearchError: If the search service refuses or can't be reached.
    """
    by_meaning = VectorizableTextQuery(
        text=text, k_nearest_neighbors=_NEIGHBORS, fields=VECTOR_FIELD
    )
    escaped = company.replace("'", "''") if company else None
    try:
        found = postings.search(
            text,
            filter=f"company eq '{escaped}'" if escaped else None,
            select=list(_SHOWN),
            top=top,
            vector_queries=[by_meaning],
        )
        return tuple(
            Match(
                id=entry["id"],
                title=entry["title"],
                company=entry["company"],
                locations=tuple(entry["locations"]),
                url=entry["url"],
            )
            for entry in found
        )
    except AzureError as error:
        msg = f"couldn't search: {error}"
        raise SearchError(msg) from error
