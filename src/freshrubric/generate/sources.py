"""Pick the postings that a job description is based on (ADR-0011b)."""

from typing import Final

from freshrubric.generate.citations import Source
from freshrubric.search.query import PostingsService, search

_MOST_SOURCES: Final = 8


def find_sources(postings: PostingsService, role: str) -> tuple[Source, ...]:
    """Find the best open jobs for a role, one per company and title.

    Args:
        postings: The index to search.
        role: The role to look for.

    Returns:
        Up to 8 postings that have a description, best first.

    Raises:
        SearchError: If the search service refuses or can't be reached.
    """
    matches = search(postings, role, top=_MOST_SOURCES, with_descriptions=True)
    return tuple(
        Source(
            id=match.id,
            title=match.title,
            company=match.company,
            url=match.url,
            text=match.description,
        )
        for match in matches
        if match.description.strip()
    )
