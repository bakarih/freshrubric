"""Normalize an Ashby job board listing into ``JobPosting``s."""

from datetime import datetime
from typing import Final

from freshrubric.postings import (
    CompensationInterval,
    CompensationKind,
    CompensationRange,
    JobPosting,
    NormalizeResult,
    WorkplaceType,
    posting_id,
)
from freshrubric.postings.text import html_to_text, tidy_text
from freshrubric.sources.ashby.wire import (
    AshbyCompensationComponent,
    AshbyJob,
    AshbyJobBoardPayload,
)
from freshrubric.sources.common import (
    PostingSkippedError,
    employment_type_from,
    normalize_each,
)

_WORKPLACE_TYPES: Final[dict[str, WorkplaceType]] = {
    "Remote": "remote",
    "Hybrid": "hybrid",
    "OnSite": "onsite",
}
_KINDS: Final[dict[str, CompensationKind]] = {
    "Salary": "salary",
    "Bonus": "bonus",
    "Commission": "commission",
    "EquityPercentage": "equity",
    "EquityCashValue": "equity",
}
_INTERVALS: Final[dict[str, CompensationInterval]] = {
    "1 YEAR": "year",
    "1 MONTH": "month",
    "1 WEEK": "week",
    "1 DAY": "day",
    "1 HOUR": "hour",
}
# Their min and max are percentages, not amounts of money.
_PERCENTAGE_TYPES: Final = frozenset({"EquityPercentage"})


def normalize(
    payload: object, *, board_token: str, company: str, retrieved_at: datetime
) -> NormalizeResult:
    """Normalize one Ashby job board.

    Ashby's payload has no company name, so ``company`` always comes from the
    caller. Workplace type comes from ``workplaceType``, never ``isRemote``.
    Jobs the board marks as unlisted are skipped.

    Args:
        payload: The decoded JSON of
            ``GET /posting-api/job-board/{board}?includeCompensation=true``.
        board_token: The Ashby board name, from the seed list.
        company: The company's display name.
        retrieved_at: When the payload was fetched.

    Returns:
        The jobs that normalized, plus the ones skipped and why.

    Raises:
        pydantic.ValidationError: If the payload's top level isn't a job board.
    """
    jobs = AshbyJobBoardPayload.model_validate(payload).jobs

    def build(item: object) -> JobPosting:
        return _to_posting(
            AshbyJob.model_validate(item),
            board_token=board_token,
            company=company,
            retrieved_at=retrieved_at,
        )

    return normalize_each(jobs, build)


def _to_posting(
    job: AshbyJob, *, board_token: str, company: str, retrieved_at: datetime
) -> JobPosting:
    if not job.isListed:
        msg = "not listed on the public job board"
        raise PostingSkippedError(msg)
    locations = [job.location] if job.location else []
    locations.extend(
        secondary.location for secondary in job.secondaryLocations if secondary.location
    )
    text = tidy_text(job.descriptionPlain) or html_to_text(job.descriptionHtml)
    compensation: tuple[CompensationRange, ...] = ()
    if job.shouldDisplayCompensationOnJobPostings:
        compensation = tuple(
            _compensation(component) for component in job.compensation.summaryComponents
        )
    return JobPosting(
        id=posting_id("ashby", board_token, job.id),
        board="ashby",
        board_token=board_token,
        source_id=job.id,
        title=job.title,
        company=company,
        url=job.jobUrl,
        apply_url=job.applyUrl,
        department=job.department,
        team=job.team,
        locations=tuple(locations),
        workplace_type=_WORKPLACE_TYPES.get(job.workplaceType or ""),
        employment_type=employment_type_from(job.employmentType),
        posted_at=job.publishedAt,
        description_html=job.descriptionHtml,
        description_text=text,
        compensation=compensation,
        retrieved_at=retrieved_at,
    )


def _compensation(component: AshbyCompensationComponent) -> CompensationRange:
    raw_type = component.compensationType or ""
    is_money = raw_type not in _PERCENTAGE_TYPES
    return CompensationRange(
        kind=_KINDS.get(raw_type, "other"),
        currency=component.currencyCode,
        min_amount=component.minValue if is_money else None,
        max_amount=component.maxValue if is_money else None,
        interval=_INTERVALS.get(component.interval or ""),
    )
