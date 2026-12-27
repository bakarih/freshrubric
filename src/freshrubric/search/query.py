"""Find the postings that best match a search (ADR-0009a)."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

from azure.core.exceptions import AzureError
from azure.search.documents.models import VectorizableTextQuery, VectorQuery

from freshrubric.search.definitions import VECTOR_FIELD
from freshrubric.search.errors import SearchError

# How many matches by meaning are weighed against the matches by words.
_NEIGHBORS: Final = 50
# How many entries to read for each result, so grouping repeats leaves enough.
_ENTRIES_PER_MATCH: Final = 5
_SHOWN: Final = ("id", "title", "company", "locations", "url", "posted_at")


@dataclass(frozen=True)
class Match:
    """An open job that matches a search, with its repeats grouped (ADR-0011e).

    Attributes:
        id: The posting's id (ADR-0005b).
        title: The job title.
        company: The company's display name.
        locations: Where the job is, when the board says.
        url: The public posting page.
        more_locations: Where the company's other postings with this title are, among
            the entries that were read.
        description: The description as plain text, when it was asked for.
        posted_at: When the posting was first published, as the index gives it.
    """

    id: str
    title: str
    company: str
    locations: tuple[str, ...]
    url: str
    more_locations: tuple[str, ...] = ()
    description: str = ""
    posted_at: str | None = None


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
    with_descriptions: bool = False,
) -> tuple[Match, ...]:
    """Find open jobs by words and by meaning.

    The search service turns the text into a vector with a small Azure OpenAI call.

    Args:
        postings: The index to search.
        text: What to look for.
        company: Only show this company's jobs. It has to match exactly.
        top: How many matches to give at most.
        with_descriptions: Fetch the descriptions too, which are much larger.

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
            select=[*_SHOWN, *(["description_text"] if with_descriptions else [])],
            top=top * _ENTRIES_PER_MATCH,
            vector_queries=[by_meaning],
        )
        return tuple(_group(found))[:top]
    except AzureError as error:
        msg = f"couldn't search: {error}"
        raise SearchError(msg) from error


def _group(found: Iterable[dict[str, Any]]) -> Iterator[Match]:
    """Join the postings that share a company and a title, under the best one."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for entry in found:
        key = (entry["company"], entry["title"].strip().casefold())
        groups.setdefault(key, []).append(entry)
    for best, *repeats in groups.values():
        # A dict keeps the order and drops locations that were already seen.
        others = dict.fromkeys(
            place for entry in repeats for place in entry["locations"]
        )
        yield Match(
            id=best["id"],
            title=best["title"],
            company=best["company"],
            locations=tuple(best["locations"]),
            url=best["url"],
            more_locations=tuple(p for p in others if p not in best["locations"]),
            description=best.get("description_text") or "",
            posted_at=best.get("posted_at"),
        )
