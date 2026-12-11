"""Normalize a Lever postings listing into ``JobPosting``s."""

from datetime import UTC, datetime
from html import escape
from typing import Final

from freshrubric.postings import (
    CompensationInterval,
    CompensationRange,
    JobPosting,
    NormalizeResult,
    WorkplaceType,
    posting_id,
)
from freshrubric.postings.text import html_to_text, tidy_text
from freshrubric.sources.common import employment_type_from, normalize_each
from freshrubric.sources.lever.wire import (
    LeverPosting,
    LeverPostingsPayload,
    LeverSalaryRange,
)

_WORKPLACE_TYPES: Final[dict[str, WorkplaceType]] = {
    "remote": "remote",
    "hybrid": "hybrid",
    "onsite": "onsite",
}
_INTERVALS: Final[dict[str, CompensationInterval]] = {
    "per-year-salary": "year",
    "per-month-salary": "month",
    "per-week-salary": "week",
    "per-day-wage": "day",
    "per-hour-wage": "hour",
    "one-time": "one_time",
}


def normalize(
    payload: object, *, board_token: str, company: str, retrieved_at: datetime
) -> NormalizeResult:
    """Normalize one Lever site's postings.

    Lever's payload has no company name, so ``company`` always comes from the
    caller. It has no "last updated" time either.

    Args:
        payload: The decoded JSON of ``GET /v0/postings/{site}?mode=json``.
        board_token: The Lever site name, from the seed list.
        company: The company's display name.
        retrieved_at: When the payload was fetched.

    Returns:
        The postings that normalized, plus the ones skipped and why.

    Raises:
        pydantic.ValidationError: If the payload isn't an array.
    """
    items = LeverPostingsPayload.model_validate(payload).root

    def build(item: object) -> JobPosting:
        return _to_posting(
            LeverPosting.model_validate(item),
            board_token=board_token,
            company=company,
            retrieved_at=retrieved_at,
        )

    return normalize_each(items, build)


def _to_posting(
    posting: LeverPosting, *, board_token: str, company: str, retrieved_at: datetime
) -> JobPosting:
    categories = posting.categories
    html = _description_html(posting)
    locations = [categories.location] if categories.location else []
    locations.extend(categories.allLocations)
    posted_at = None
    if posting.createdAt is not None:
        posted_at = datetime.fromtimestamp(posting.createdAt / 1000, tz=UTC)
    compensation: tuple[CompensationRange, ...] = ()
    if posting.salaryRange is not None:
        compensation = (_compensation(posting.salaryRange),)
    return JobPosting(
        id=posting_id("lever", board_token, posting.id),
        board="lever",
        board_token=board_token,
        source_id=posting.id,
        title=posting.text,
        company=company,
        url=posting.hostedUrl,
        apply_url=posting.applyUrl,
        department=categories.department,
        team=categories.team,
        locations=tuple(locations),
        workplace_type=_WORKPLACE_TYPES.get(posting.workplaceType or ""),
        employment_type=employment_type_from(categories.commitment),
        posted_at=posted_at,
        description_html=html,
        description_text=html_to_text(html),
        company_about=tidy_text(posting.openingPlain),
        compensation=compensation,
        retrieved_at=retrieved_at,
    )


def _description_html(posting: LeverPosting) -> str:
    """Join the description, its titled lists, and the closing section."""
    parts = [posting.description]
    parts.extend(
        f"<h3>{escape(section.text)}</h3><ul>{section.content}</ul>"
        for section in posting.lists
    )
    parts.append(posting.additional)
    return "\n".join(part for part in parts if part.strip())


def _compensation(salary: LeverSalaryRange) -> CompensationRange:
    return CompensationRange(
        kind="salary",
        currency=salary.currency.upper() if salary.currency else None,
        min_amount=salary.min,
        max_amount=salary.max,
        interval=_INTERVALS.get(salary.interval or ""),
    )
