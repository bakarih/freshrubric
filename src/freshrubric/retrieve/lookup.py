"""Answer a lookup with the postings that fit (ADR-0012b)."""

from typing import Final

from pydantic import ValidationError

from freshrubric.contract import LONGEST_EXCERPT, Lookup, PostingExcerpt
from freshrubric.retrieve.excerpt import choose_excerpt, count_skills
from freshrubric.retrieve.fit import fits, seniority
from freshrubric.search.query import Match, PostingsService, search

# How many jobs to weigh. Search ranks by closeness, and many near ones don't fit.
_CANDIDATES: Final = 16


def look_up(postings: PostingsService, lookup: Lookup) -> tuple[PostingExcerpt, ...]:
    """Find the open jobs that fit a role, each with an excerpt to quote.

    Jobs at the level that was asked for come first, then those that name more of
    the skills. A job that can't be sent as the contract promises is left out.

    Args:
        postings: The index to search.
        lookup: What a caller asked for.

    Returns:
        Up to ``lookup.limit`` postings, best first. Empty when nothing fits.

    Raises:
        SearchError: If the search service refuses or can't be reached.
    """
    found = search(postings, lookup.role, top=_CANDIDATES, with_descriptions=True)
    fitting = [match for match in found if fits(lookup.role, match.title)]
    fitting.sort(
        key=lambda match: (
            seniority(match.title) != lookup.level,
            -count_skills(match.description, lookup.skills),
        )
    )
    sent = (_excerpt(match, lookup.skills) for match in fitting)
    return tuple(posting for posting in sent if posting)[: lookup.limit]


def _excerpt(match: Match, skills: tuple[str, ...]) -> PostingExcerpt | None:
    if not match.description.strip():
        return None
    try:
        return PostingExcerpt.model_validate(
            {
                "id": match.id,
                "title": match.title,
                "company": match.company,
                "locations": match.locations + match.more_locations,
                "board": match.id.partition(":")[0],
                "url": match.url,
                "posted_at": match.posted_at,
                "excerpt": choose_excerpt(
                    match.description, skills, longest=LONGEST_EXCERPT
                ),
            }
        )
    except ValidationError:
        return None
