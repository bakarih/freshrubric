"""Normalize a Greenhouse job board listing into ``JobPosting``s."""

from datetime import datetime
from decimal import Decimal
from html import unescape

from freshrubric.postings import (
    CompensationRange,
    JobPosting,
    NormalizeResult,
    posting_id,
)
from freshrubric.postings.text import html_to_text
from freshrubric.sources.common import normalize_each
from freshrubric.sources.greenhouse.wire import (
    GreenhouseJob,
    GreenhouseJobsPayload,
    GreenhousePayRange,
)


def normalize(
    payload: object, *, board_token: str, company: str, retrieved_at: datetime
) -> NormalizeResult:
    """Normalize one Greenhouse board's job listing.

    Greenhouse's listing has no workplace type, employment type, or separate
    "About the company" field, so those stay empty here (ADR-0005). Pay is there
    when the company publishes it, but never says yearly or hourly (ADR-0006f).

    Args:
        payload: The decoded JSON of
            ``GET /v1/boards/{token}/jobs?content=true&pay_transparency=true``.
        board_token: The board's token, from the seed list.
        company: The company's display name, used when a job has no
            ``company_name``.
        retrieved_at: When the payload was fetched.

    Returns:
        The jobs that normalized, plus the ones skipped and why.

    Raises:
        pydantic.ValidationError: If the payload's top level isn't a listing.
    """
    jobs = GreenhouseJobsPayload.model_validate(payload).jobs

    def build(item: object) -> JobPosting:
        return _to_posting(
            GreenhouseJob.model_validate(item),
            board_token=board_token,
            company=company,
            retrieved_at=retrieved_at,
        )

    return normalize_each(jobs, build)


def _to_posting(
    job: GreenhouseJob, *, board_token: str, company: str, retrieved_at: datetime
) -> JobPosting:
    # The JSON-decoded content is still HTML-escaped once.
    html = unescape(job.content)
    source_id = str(job.id)
    locations = [job.location.name] if job.location and job.location.name else []
    locations.extend(office.location for office in job.offices if office.location)
    has_own_name = job.company_name is not None and job.company_name.strip()
    return JobPosting(
        id=posting_id("greenhouse", board_token, source_id),
        board="greenhouse",
        board_token=board_token,
        source_id=source_id,
        title=job.title,
        company=job.company_name if has_own_name and job.company_name else company,
        url=job.absolute_url,
        department=job.departments[0].name if job.departments else None,
        locations=tuple(locations),
        posted_at=job.first_published,
        updated_at=job.updated_at,
        description_html=html,
        description_text=html_to_text(html),
        compensation=tuple(_compensation(pay) for pay in job.pay_input_ranges or ()),
        retrieved_at=retrieved_at,
    )


def _compensation(pay: GreenhousePayRange) -> CompensationRange:
    return CompensationRange(
        kind="salary",
        currency=pay.currency_type,
        min_amount=_from_cents(pay.min_cents),
        max_amount=_from_cents(pay.max_cents),
        summary=pay.title,
    )


def _from_cents(cents: int | None) -> Decimal | None:
    return None if cents is None else Decimal(cents) / 100
